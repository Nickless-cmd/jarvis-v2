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
import math
import os
import queue
import re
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
#: Hårdt loft på indgående linjebuffer i ``run_bridge`` (forhindrer OOM uden newline).
MAX_BUFFER_BYTES = MAX_FRAME_BYTES
#: Højeste heltal der kan overføres tabsfrit mellem Python og JavaScript (2^53 - 1).
MAX_SAFE_INTEGER = (1 << 53) - 1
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
_CALL_ID_PREFIX_RE = re.compile(rb'^\s*\{\s*"call"\s*:\s*([1-9][0-9]{0,9})\s*(?:,|})')
_LEAVE = object()

#: Selector-nøgler. ``None`` betyder «denne fd er svar-kanalen».
_WAKE = object()
_WRITE = object()


class FrameError(ValueError):
    """En ramme der ikke kan genbygges. Bærer den navngivne grund."""

    def __init__(self, message: str, *, call_id: int | None = None) -> None:
        super().__init__(message)
        self.call_id = call_id


class _LosslessViolation:
    """Markør for en værdi som ``json.loads`` så, men som ikke er tabsfri JSON."""

    __slots__ = ("reason",)

    def __init__(self, reason: str) -> None:
        self.reason = reason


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


def _extract_call_id_prefix(data: bytes) -> int | None:
    """Udtræk et gyldigt call-id fra starten af en afvist/for stor ramme."""
    match = _CALL_ID_PREFIX_RE.match(data[:64])
    if not match:
        return None
    return _finite_int(int(match.group(1)))


def _parse_json_int(raw_num: str) -> int | _LosslessViolation:
    """Afvis ``-0`` og heltal uden for JS' sikre heltalsområde under parsing."""
    if raw_num == "-0":
        return _LosslessViolation("negativt nul (-0) er ikke tilladt i tabsfri JSON")
    value = int(raw_num)
    if abs(value) > MAX_SAFE_INTEGER:
        return _LosslessViolation(
            f"heltal uden for JS-sikkert område (±{MAX_SAFE_INTEGER})"
        )
    return value


def _parse_json_float(raw_num: str) -> float | _LosslessViolation:
    """Afvis ikke-endelige kommatal og ``-0.0`` under parsing."""
    value = float(raw_num)
    if not math.isfinite(value):
        return _LosslessViolation(
            "ikke-endeligt tal (NaN/Infinity) er ikke tilladt i tabsfri JSON"
        )
    if value == 0.0 and math.copysign(1.0, value) < 0.0:
        return _LosslessViolation("negativt nul (-0.0) er ikke tilladt i tabsfri JSON")
    return value


def _parse_json_constant(raw_const: str) -> _LosslessViolation:
    """Afvis ikke-standard JSON-konstanter som ``NaN`` og ``Infinity``."""
    return _LosslessViolation(
        f"ikke-endeligt tal ({raw_const}) er ikke tilladt i tabsfri JSON"
    )


def _validate_lossless_value(root: Any) -> str | None:
    """Validér iterativt at ``root`` kan overføres tabsfrit som JSON til/fra JS."""
    stack: list[Any] = [root]
    active: set[int] = set()
    while stack:
        item = stack.pop()
        if item is _LEAVE:
            active.discard(stack.pop())
            continue
        if item is None or isinstance(item, bool):
            continue
        if isinstance(item, _LosslessViolation):
            return item.reason
        if isinstance(item, int):
            if abs(item) > MAX_SAFE_INTEGER:
                return f"heltal uden for JS-sikkert område (±{MAX_SAFE_INTEGER})"
            continue
        if isinstance(item, float):
            if not math.isfinite(item):
                return "ikke-endeligt tal (NaN/Infinity)"
            if item == 0.0 and math.copysign(1.0, item) < 0.0:
                return "negativt nul (-0.0)"
            continue
        if isinstance(item, str):
            try:
                item.encode("utf-8")
            except UnicodeEncodeError:  # enlig UTF-16-surrogat kan ikke kodes som UTF-8
                return "streng indeholder ugyldig UTF-8/surrogat"
            continue
        if isinstance(item, (list, tuple)):
            obj_id = id(item)
            if obj_id in active:
                return "cirkulær reference"
            active.add(obj_id)
            stack.append(obj_id)
            stack.append(_LEAVE)
            stack.extend(reversed(item))
            continue
        if isinstance(item, dict):
            obj_id = id(item)
            if obj_id in active:
                return "cirkulær reference"
            active.add(obj_id)
            stack.append(obj_id)
            stack.append(_LEAVE)
            for key, val in item.items():
                if not isinstance(key, str):
                    return f"objektnøgle skal være tekst, ikke {type(key).__name__}"
                try:
                    key.encode("utf-8")
                except UnicodeEncodeError:  # enlig UTF-16-surrogat i nøgle kan ikke kodes som UTF-8
                    return "objektnøgle indeholder ugyldig UTF-8/surrogat"
                stack.append(val)
            continue
        return f"værditype kan ikke serialiseres tabsfrit: {type(item).__name__}"
    return None


def parse_frame(line: bytes) -> dict[str, Any] | None:
    """Validér og GENBYG én ramme. Kaster ``FrameError`` ved ugyldig ramme.

    Kasseres af kalderen i stedet for at dræbe kørslen: en forfalsket ramme er
    netop hvad kanalen kan indeholde, og én dårlig linje må ikke vælte et
    ellers gyldigt program. Årsagen registreres altid i ``dropped``.
    """
    if not line:
        raise FrameError("ramme over budget eller tom")
    if len(line) > MAX_FRAME_BYTES:
        raise FrameError("ramme over budget eller tom", call_id=_extract_call_id_prefix(line))
    try:
        raw = json.loads(
            line.decode("utf-8"),
            parse_int=_parse_json_int,
            parse_float=_parse_json_float,
            parse_constant=_parse_json_constant,
        )
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise FrameError(
            f"ugyldig JSON: {type(exc).__name__}",
            call_id=_extract_call_id_prefix(line),
        ) from exc
    if not isinstance(raw, dict):
        raise FrameError("rammen er ikke et objekt")

    raw_call_id = _finite_int(raw.get("call")) if "call" in raw else None
    violation = _validate_lossless_value(raw)
    if violation is not None:
        raise FrameError(violation, call_id=raw_call_id)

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
        if raw_call_id is None:
            raise FrameError("call-id er ikke et positivt heltal")
        tool = raw.get("tool")
        if not isinstance(tool, str) or not tool.strip() or len(tool) > 128:
            raise FrameError("værktøjsnavn mangler eller er for langt", call_id=raw_call_id)
        arguments = raw.get("arguments", {})
        if not isinstance(arguments, dict):
            raise FrameError("argumenter er ikke et objekt", call_id=raw_call_id)
        return {"kind": "call", "call_id": raw_call_id, "tool": tool, "arguments": arguments}
    if "value" in raw and len(raw) == 1:
        return {"kind": "value", "value": raw["value"]}
    raise FrameError("ukendt rammetype")


def _safe_error_text(text: Any) -> str:
    """Gør en fejltekst garanteret gyldig UTF-8 så fejlsvar aldrig kan kaste."""
    raw = str(text or "kaldet blev afvist")
    try:
        raw.encode("utf-8")
    except UnicodeEncodeError:  # enlig surrogat i fejltekst erstattes så fejlsvar altid er gyldig UTF-8
        return raw.encode("utf-8", errors="replace").decode("utf-8")
    return raw


def _encode_error_reply(call_id: int, message: str) -> tuple[DispatchResult, bytes]:
    """Byg et garanteret gyldigt JSON-fejlsvar inden for ``MAX_REPLY_BYTES``."""
    clean = _safe_error_text(message)
    err_result = DispatchResult(False, error=clean)
    data = json.dumps(
        {"reply": int(call_id), "ok": False, "error": clean},
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    ).encode("utf-8") + b"\n"
    if len(data) > MAX_REPLY_BYTES:
        short = f"svaret er over {MAX_REPLY_BYTES} bytes"
        err_result = DispatchResult(False, error=short)
        data = json.dumps(
            {"reply": int(call_id), "ok": False, "error": short},
            ensure_ascii=True,
            allow_nan=False,
            separators=(",", ":"),
        ).encode("utf-8") + b"\n"
    return err_result, data


def _serialize_reply(call_id: int, result: DispatchResult) -> tuple[DispatchResult, bytes]:
    """Serialisér ét svar tabsfrit før kølægning; returnerer altid gyldig JSON-line."""
    if not result.ok:
        return _encode_error_reply(call_id, result.error or "kaldet blev afvist")

    reason = _validate_lossless_value(result.value)
    if reason is not None:
        return _encode_error_reply(
            call_id, f"svaret kan ikke serialiseres tabsfrit: {reason}"
        )

    frame: dict[str, Any] = {"reply": int(call_id), "ok": True, "value": result.value}
    try:
        data = json.dumps(
            frame,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        ).encode("utf-8") + b"\n"
    except (TypeError, ValueError, OverflowError, RecursionError, UnicodeEncodeError) as exc:  # serialiseringsfejl omsættes til deterministisk fejlsvar
        return _encode_error_reply(
            call_id, f"svaret kan ikke serialiseres tabsfrit: {type(exc).__name__}"
        )

    if len(data) > MAX_REPLY_BYTES:
        return _encode_error_reply(call_id, f"svaret er over {MAX_REPLY_BYTES} bytes")
    return result, data


def encode_reply(call_id: int, result: DispatchResult) -> bytes:
    """Byg ét svar. Felterne er eksplicitte, så intet fra et kald lækker med."""
    return _serialize_reply(call_id, result)[1]


def _reject_oversized_line(head: bytes, outcome: BridgeOutcome, limit: int) -> bytes:
    """Registrér en linje over buffer-loftet og svar deterministisk ved gyldigt id."""
    reason = f"ramme over buffer-loftet ({limit} bytes)"
    outcome.dropped.append(reason)
    call_id = _extract_call_id_prefix(head)
    if call_id is None:
        return b""
    outcome.refused += 1
    return encode_reply(call_id, DispatchResult(False, error=f"ugyldig ramme: {reason}"))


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
        if exc.call_id is not None:
            outcome.refused += 1
            _, reply = _serialize_reply(
                exc.call_id, DispatchResult(False, error=f"ugyldig ramme: {exc}")
            )
            return False, None, reply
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
    effective, encoded = _serialize_reply(call.call_id, result)
    outcome.replies.append(effective)
    return keep, encoded


def _drain_replies(
    replies: "queue.Queue[tuple[DispatchResult, bytes]]",
    outcome: BridgeOutcome,
) -> bytes:
    """Tøm svar-køen i LÆSER-tråden, så kun én tråd rører ``outcome``."""
    pending = bytearray()
    while True:
        try:
            result, encoded = replies.get_nowait()
        except queue.Empty:  # køen er tømt; det er den normale udgang, ikke en fejl
            break
        outcome.replies.append(result)
        pending += encoded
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
    discarding_line = False
    max_buf = MAX_BUFFER_BYTES
    pending = bytearray()
    timed_out = False
    stop = threading.Event()
    from core.services.ptc_native_bash import HostWait
    host = getattr(dispatch, "native_wait", None)
    if isinstance(host, HostWait):
        host.bridge_stop = stop
    else:
        host = None
    replies: "queue.Queue[tuple[DispatchResult, bytes]]" = queue.Queue()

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
        effective, encoded = _serialize_reply(call.call_id, result)
        replies.put((effective, encoded))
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
                if not outcome.cancelled and ((host and host.uncertain.is_set())
                                              or (er_afbrudt is not None and er_afbrudt())):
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
                if host and not timed_out and not outcome.cancelled:
                    remaining += host.elapsed()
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
                        pos = 0
                        chunk_len = len(chunk)
                        while pos < chunk_len:
                            nl = chunk.find(b"\n", pos)
                            if discarding_line:
                                if nl < 0:
                                    break
                                discarding_line = False
                                pos = nl + 1
                                continue
                            if nl >= 0:
                                segment = chunk[pos:nl]
                                pos = nl + 1
                                if len(buffer) + len(segment) > max_buf:
                                    head = bytes(buffer[:64]) + segment[:max(0, 64 - len(buffer))]
                                    buffer.clear()
                                    pending += _reject_oversized_line(head, outcome, max_buf)
                                    continue
                                if buffer:
                                    buffer += segment
                                    line = bytes(buffer)
                                    buffer.clear()
                                else:
                                    line = segment
                                keep, call, reply = accept_frame(line, outcome, er_afbrudt)
                                if keep:
                                    key.data.feed(line + b"\n")
                                pending += reply
                                if call is not None:
                                    submitted[executor.submit(_work, call)] = call
                            else:
                                segment = chunk[pos:]
                                pos = chunk_len
                                if len(buffer) + len(segment) > max_buf:
                                    head = bytes(buffer[:64]) + segment[:max(0, 64 - len(buffer))]
                                    buffer.clear()
                                    discarding_line = True
                                    pending += _reject_oversized_line(head, outcome, max_buf)
                                else:
                                    buffer += segment
                    else:
                        key.data.feed(chunk)

            if writing:
                try:
                    selector.unregister(in_fd)
                except (KeyError, ValueError):  # allerede afmeldt i sloejfen; at afmelde igen er en no-op
                    pass
    finally:
        stop.set()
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
