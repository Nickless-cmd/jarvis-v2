"""PT-004: broen mellem den indhegnede runtime og hostens værktøjs-gateway.

## Referencen

DeepSeek Harness' fd3-protokol (``docs/subsystems/ptc-runtime.md`` og noten
``2026-07-31-ptc-runtime-python-fd3-protocol.md``) samt deres
``ptc-runtime-node``, hvor kanalen er en RPC hvis svar ankommer asynkront.
Den bærer fire beslutninger som dette modul arver:

1. **Frames er JSON-lines på en dedikeret fd**, ét objekt pr. linje, så
   stdout/stderr forbliver programmets eget output. Vi bruger fd 3 ud og fd 4
   ind, fordi vores runtime i forvejen ejer fd 3 til ``ready``/``inspect``.
2. **Kanalen er fjendtlig.** Modelkode har fuld adgang til fd 3 og kan
   forfalske enhver ramme. Hver indgående ramme valideres og GENBYGGES felt
   for felt: forfalskede ekstrafelter følger aldrig med, og en ikke-endelig
   ``call``-id kan aldrig blive ekkoet tilbage i et svar.
3. **Svar er ikke ordnede.** Programmet matcher svar på ``call``-id, ikke på
   rækkefølge, så værten må svare i den rækkefølge kaldene bliver færdige.
   Det er dét der gør ``Promise.all`` til faktisk parallelisme.
4. **Bindings er værtsfunktioner som program-globaler.** Programmet ser dem som
   kaldbare medlemmer af ét namespace; argumenter og svar er lossless JSON.

## Hvorfor dispatch kører i en trådpulje

Den første version kaldte ``dispatch`` SYNKRONT inde i select-løkken. Det gav
to fejl, begge målt:

* **Deadline kunne ikke håndhæves.** Fristen blev kontrolleret øverst i
  ``while``-løkken, så et blokerende værktøjskald flyttede kontrollen ud af
  spil indtil kaldet selv vendte tilbage — og en målekørsel hang i 300 s.
* **Ingen parallelisme.** Programmet kunne sende flere rammer, men værten
  behandlede dem serielt, så ``Promise.all`` var syntaks uden virkning.

Nu afleverer læseløkken hvert kald til en pulje og bliver ved med at læse.
Svar går gennem én kø og skrives af ÉN skriver (læseløkken), så bytes fra to
tråde aldrig kan blive flettet sammen midt i en ramme.

## Hvad modulet ikke gør

Det kalder ikke selv værktøjer og kender hverken run-identitet eller mandat.
``dispatch`` er en callback som ejeren (``ptc_run_code``) giver, og som selv
håndhæver scope, budget, cancellation og mutationsbarrierer gennem den
eksisterende gateway. Broen ejer kun transporten og dens grænser.
"""
from __future__ import annotations

import json
import os
import queue
import selectors
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Callable

#: Programmet skriver her (samme kanal som ``ready``/``value``-rammerne).
PROTOCOL_FD_OUT = 3
#: Værten skriver svar her. Programmet læser ikke-blokerende.
PROTOCOL_FD_IN = 4

#: Én ramme må ikke kunne fylde hukommelsen. Grænsen gælder FØR parsing.
MAX_FRAME_BYTES = 1 << 20
#: Antal værktøjskald ét program må gøre. Uafhængig af rundens dispatch-budget.
MAX_CALLS = 64
#: Samlet byte-budget for ét svar ind i sandkassen.
MAX_REPLY_BYTES = 8 << 20
#: Hvor mange subkald værten må køre SAMTIDIGT.
#:
#: Loftet er bevidst lavt og lig rundens eget concurrency-loft: flere samtidige
#: kald end det ville bare flytte køen fra programmet til budget-ledgeren, hvor
#: hver reservation er en ``BEGIN IMMEDIATE`` mod samme SQLite-fil.
MAX_PARALLEL = 8
#: Hvor længe et værtskald der ALLEREDE er inde i gatewayen må løbe
#: videre efter fristen, før det rapporteres som efterladt. Vi kan ikke
#: dræbe en Python-tråd, så kontrakten er: nye kald afvises straks, og
#: igangværende kald tælles og navngives i udfaldet — aldrig tavst.
ABANDON_GRACE_S = 2.0

_ERROR_KINDS = frozenset({"exception", "invalid-output", "output-limit", "timeout", "abort"})

#: Selector-nøgler. ``None`` betyder «denne fd er svar-kanalen».
_WAKE = object()
_WRITE = object()


class FrameError(ValueError):
    """En ramme der ikke kan genbygges. Bærer den navngivne grund."""


@dataclass(frozen=True)
class Call:
    """Ét værktøjskald som programmet har bedt om."""

    call_id: int
    tool: str
    arguments: dict[str, Any]


@dataclass
class DispatchResult:
    """Hvad værten svarede. ``ok=False`` bliver en rejection i programmet."""

    ok: bool
    value: Any = None
    error: str = ""


@dataclass
class BridgeOutcome:
    """Resultatet af én bro-kørsel, uafhængigt af programmets eget udfald."""

    calls: list[Call] = field(default_factory=list)
    replies: list[DispatchResult] = field(default_factory=list)
    refused: int = 0
    timed_out: bool = False
    cancelled: bool = False
    #: Navngivne grunde til at rammer blev kasseret — aldrig tavst.
    dropped: list[str] = field(default_factory=list)
    #: Hvor mange kald der faktisk var i gang samtidigt på noget tidspunkt.
    #: 1 betyder serialiseret; >1 er bevis på parallel execution.
    peak_concurrency: int = 0
    #: Kald der var inde i værten da fristen ramte. Deres resultat blev
    #: kasseret, men sideeffekten kan være sket — derfor tælles de.
    abandoned_inflight: int = 0

    @property
    def call_count(self) -> int:
        return len(self.calls)


def _finite_int(value: Any) -> int | None:
    """Kun ægte heltal. ``True``/``1.0``/``nan`` er ikke en call-id."""
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    if value <= 0 or value > 2**31 - 1:
        return None
    return value


def parse_frame(line: bytes) -> dict[str, Any] | None:
    """Validér og GENBYG én ramme. Kaster ``FrameError`` ved ugyldig ramme.

    Kasseres af kalderen i stedet for at dræbe kørslen: en forfalsket ramme er
    netop hvad kanalen kan indeholde, og én dårlig linje må ikke vælte et
    ellers gyldigt program. Årsagen registreres altid i ``dropped``.
    """
    if not line or len(line) > MAX_FRAME_BYTES:
        raise FrameError("ramme over budget eller tom")
    try:
        raw = json.loads(line.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise FrameError(f"ugyldig JSON: {type(exc).__name__}") from exc
    if not isinstance(raw, dict):
        raise FrameError("rammen er ikke et objekt")

    if raw.get("ready") is True and len(raw) == 1:
        return {"kind": "ready"}
    if raw.get("done") is True:
        error = raw.get("error")
        kind = ""
        if isinstance(error, dict):
            candidate = error.get("kind")
            if isinstance(candidate, str) and candidate in _ERROR_KINDS:
                kind = candidate
        return {"kind": "done", "error_kind": kind}
    if "call" in raw:
        call_id = _finite_int(raw.get("call"))
        if call_id is None:
            raise FrameError("call-id er ikke et positivt heltal")
        tool = raw.get("tool")
        if not isinstance(tool, str) or not tool.strip() or len(tool) > 128:
            raise FrameError("værktøjsnavn mangler eller er for langt")
        arguments = raw.get("arguments", {})
        if not isinstance(arguments, dict):
            raise FrameError("argumenter er ikke et objekt")
        return {"kind": "call", "call_id": call_id, "tool": tool, "arguments": arguments}
    if "value" in raw and len(raw) == 1:
        return {"kind": "value", "value": raw["value"]}
    raise FrameError("ukendt rammetype")


def encode_reply(call_id: int, result: DispatchResult) -> bytes:
    """Byg ét svar. Felterne er eksplicitte, så intet fra et kald lækker med."""
    frame: dict[str, Any] = {"reply": int(call_id), "ok": bool(result.ok)}
    if result.ok:
        frame["value"] = result.value
    else:
        frame["error"] = str(result.error or "kaldet blev afvist")
    data = json.dumps(frame, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"
    if len(data) > MAX_REPLY_BYTES:
        data = json.dumps(
            {"reply": int(call_id), "ok": False,
             "error": f"svaret er over {MAX_REPLY_BYTES} bytes"},
            separators=(",", ":"),
        ).encode("utf-8") + b"\n"
    return data


def accept_frame(
    line: bytes,
    outcome: BridgeOutcome,
    er_afbrudt: Callable[[], bool] | None,
) -> tuple[bool, Call | None, bytes]:
    """Tolk én linje: ``(behold, kald, øjeblikkeligt svar)``.

    ``behold`` er False for ``call``-rammer, som ikke må indgå i den capture der
    afgør om node startede og hvad der blev inspiceret. ``kald`` er None når
    rammen ikke skal dispatches — så bærer ``svar`` enten en afvisning eller
    ingen bytes.
    """
    if not line.strip():
        return True, None, b""
    try:
        frame = parse_frame(line)
    except FrameError as exc:
        outcome.dropped.append(str(exc))
        return True, None, b""
    if frame is None or frame["kind"] != "call":
        return True, None, b""
    call_id = frame["call_id"]
    if len(outcome.calls) >= MAX_CALLS:
        outcome.refused += 1
        outcome.dropped.append(f"kald over loftet ({MAX_CALLS})")
        return False, None, encode_reply(call_id, DispatchResult(
            False, error=f"programmet har nået loftet på {MAX_CALLS} værktøjskald"))
    if er_afbrudt is not None and er_afbrudt():
        outcome.cancelled = True
        return False, None, encode_reply(call_id, DispatchResult(
            False, error="kørslen blev afbrudt"))
    call = Call(call_id, frame["tool"], frame["arguments"])
    outcome.calls.append(call)
    return False, call, b""


def _handle_line(
    line: bytes,
    dispatch: Callable[[Call], DispatchResult],
    outcome: BridgeOutcome,
    er_afbrudt: Callable[[], bool] | None,
) -> tuple[bool, bytes]:
    """Synkron variant af én linje — bruges af tests og som serialiseret sti."""
    keep, call, reply = accept_frame(line, outcome, er_afbrudt)
    if call is None:
        return keep, reply
    result = dispatch(call)
    outcome.replies.append(result)
    return keep, encode_reply(call.call_id, result)


def _drain_replies(
    replies: "queue.Queue[tuple[int, DispatchResult]]",
    outcome: BridgeOutcome,
) -> bytes:
    """Tøm svar-køen i LÆSER-tråden, så kun én tråd rører ``outcome``."""
    pending = bytearray()
    while True:
        try:
            call_id, result = replies.get_nowait()
        except queue.Empty:  # køen er tømt; det er den normale udgang, ikke en fejl
            break
        outcome.replies.append(result)
        pending += encode_reply(call_id, result)
    return bytes(pending)


def run_bridge(
    proc,
    sinks: dict[int, Any],
    *,
    control_fd: int,
    in_fd: int,
    dispatch: Callable[[Call], DispatchResult],
    deadline: float,
    er_afbrudt: Callable[[], bool] | None = None,
    max_parallel: int = MAX_PARALLEL,
) -> BridgeOutcome:
    """Kør den interaktive transport indtil processen er færdig eller fristen ramt.

    ``sinks[control_fd]`` får kontrolkanalens bytes; de øvrige sinks er
    ``_Capture``-objekter der får rå tekst. Hvert kald dispatches i en pulje, så
    fristen kan håndhæves mens et kald kører. Svar skrives non-blokerende af én
    skriver, så en sandkasse der ikke læser ikke kan omgå deadline-håndhævelsen.
    """
    outcome = BridgeOutcome()
    buffer = bytearray()
    pending = bytearray()
    timed_out = False
    stop = threading.Event()
    replies: "queue.Queue[tuple[int, DispatchResult]]" = queue.Queue()

    wake_r, wake_w = os.pipe()
    os.set_blocking(wake_r, False)
    os.set_blocking(wake_w, False)
    os.set_blocking(in_fd, False)

    active = 0
    active_lock = threading.Lock()
    #: Bestilte kald pr. future. Et kald der aldrig starter maa ikke
    #: forsvinde tavst i ``cancel_futures`` — programmet venter paa et svar.
    submitted: dict[Any, Call] = {}

    def _work(call: Call) -> None:
        nonlocal active
        with active_lock:
            active += 1
            if active > outcome.peak_concurrency:
                outcome.peak_concurrency = active
        try:
            if stop.is_set():
                # Fristen ramte mens dette kald ventede i puljen. Det må ikke
                # nå værten: et værktøjskald efter fristen er netop hvad
                # deadline-kontrakten forbyder.
                result = DispatchResult(
                    False, error="fristen er ramt; kaldet blev aldrig sendt til værten")
            else:
                result = dispatch(call)
        except BaseException as exc:  # dispatch-ejerens kontrakt: den kaster ikke; gør den, er udfaldet ukendt
            result = DispatchResult(
                False, error=f"værten kunne ikke afgøre kaldet: {type(exc).__name__}")
        finally:
            with active_lock:
                active -= 1
        replies.put((call.call_id, result))
        try:
            os.write(wake_w, b"\x01")
        except OSError:  # wake-røret er fuldt eller lukket; læseløkken poller alligevel
            pass

    executor = ThreadPoolExecutor(max_workers=max(1, int(max_parallel)),
                                 thread_name_prefix="ptc-dispatch")
    open_read = set(sinks)
    writing = False
    try:
        with selectors.DefaultSelector() as selector:
            for fd, sink in sinks.items():
                selector.register(fd, selectors.EVENT_READ, sink)
            selector.register(wake_r, selectors.EVENT_READ, _WAKE)

            while open_read or pending:
                if not outcome.cancelled and er_afbrudt is not None and er_afbrudt():
                    outcome.cancelled = True
                    stop.set()
                    try:
                        os.killpg(proc.pid, 9)
                    except (ProcessLookupError, PermissionError):
                        pass  # gruppen kan allerede vaere vaek; at draebe igen er en no-op
                    deadline = min(deadline, time.monotonic() + 2.0)
                pending += _drain_replies(replies, outcome)
                if pending and not writing:
                    selector.register(in_fd, selectors.EVENT_WRITE, _WRITE)
                    writing = True

                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    if timed_out:
                        break
                    timed_out = True
                    outcome.timed_out = True
                    stop.set()
                    try:
                        os.killpg(proc.pid, 9)
                    except (ProcessLookupError, PermissionError):
                        pass  # gruppen kan allerede vaere vaek; at draebe igen er en no-op
                    deadline = time.monotonic() + 2.0
                    continue

                for key, _ in selector.select(min(remaining, 0.05)):
                    if key.data is _WAKE:
                        try:
                            os.read(wake_r, 4096)
                        except OSError:  # røret er tømt af et tidligere wake; intet at læse
                            pass
                        continue
                    if key.data is _WRITE:
                        try:
                            written = os.write(in_fd, pending[:65536])
                        except BlockingIOError:
                            written = 0  # roeret er fuldt; proev igen naar det kan skrive
                        except OSError:
                            # Svar-kanalen er lukket (EPIPE/EBADF). Bytes kan aldrig
                            # leveres, saa loekken maa ikke vente paa dem til fristen.
                            outcome.dropped.append("svar-kanalen blev lukket")
                            pending.clear()
                            written = 0
                        if written > 0:
                            del pending[:written]
                        if not pending and writing:
                            selector.unregister(in_fd)
                            writing = False
                        continue

                    try:
                        chunk = os.read(key.fd, 65536)
                    except OSError:
                        chunk = b""
                    if not chunk:
                        selector.unregister(key.fd)
                        open_read.discard(key.fd)
                        continue
                    if key.fd == control_fd:
                        buffer += chunk
                        while b"\n" in buffer:
                            line, _, rest = buffer.partition(b"\n")
                            buffer = bytearray(rest)
                            keep, call, reply = accept_frame(line, outcome, er_afbrudt)
                            if keep:
                                key.data.feed(line + b"\n")
                            pending += reply
                            if call is not None:
                                submitted[executor.submit(_work, call)] = call
                    else:
                        key.data.feed(chunk)

            if writing:
                try:
                    selector.unregister(in_fd)
                except (KeyError, ValueError):  # allerede afmeldt i sloejfen; at afmelde igen er en no-op
                    pass
    finally:
        # Fristen skal håndhæves gennem HELE kæden, ikke kun ved at returnere
        # en status: nye kald er allerede afvist af ``stop``, og her ventes
        # afgrænset på dem der var inde i værten. Vi kan ikke dræbe en
        # Python-tråd, så et kald der ikke når at vende tilbage navngives i
        # ``dropped`` frem for at forsvinde — en tavs efterladt mutation er
        # værre end en rapporteret.
        # Kald der aldrig nåede at starte afvises EKSPLICIT. Uden dette ville
        # ``cancel_futures`` fjerne dem tavst, og programmet ville vente på et
        # svar der aldrig kom — en hæng forklædt som en timeout.
        for future, _call in list(submitted.items()):
            if future.cancel():
                outcome.replies.append(DispatchResult(
                    False, error="fristen er ramt; kaldet blev aldrig sendt til værten"))
        executor.shutdown(wait=False)
        drain_until = time.monotonic() + ABANDON_GRACE_S
        while time.monotonic() < drain_until:
            with active_lock:
                still = active
            if still <= 0:
                break
            time.sleep(0.01)
        with active_lock:
            outcome.abandoned_inflight = max(0, active)
        if outcome.abandoned_inflight:
            outcome.dropped.append(
                f"{outcome.abandoned_inflight} værtskald kørte stadig "
                f"{ABANDON_GRACE_S:g}s efter fristen; deres svar blev kasseret")
        for fd in (wake_r, wake_w):
            try:
                os.close(fd)
            except OSError:  # fd er allerede lukket i denne sti; at lukke igen er en no-op
                pass

    pending += _drain_replies(replies, outcome)
    if buffer.strip():
        outcome.dropped.append("uafsluttet ramme ved EOF")
    try:
        proc.wait(timeout=2.0)
    except Exception:  # processen kan vaere draebt af fristen; en ventefejl her aendrer ikke udfaldet
        pass
    return outcome
