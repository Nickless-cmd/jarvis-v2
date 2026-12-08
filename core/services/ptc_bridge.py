"""PT-004: broen mellem den indhegnede runtime og hostens værktøjs-gateway.

## Referencen

DeepSeek Harness' fd3-protokol (``docs/subsystems/ptc-runtime.md`` og noten
``2026-07-31-ptc-runtime-python-fd3-protocol.md``). Den bærer tre beslutninger
som dette modul arver:

1. **Frames er JSON-lines på en dedikeret fd**, ét objekt pr. linje, så
   stdout/stderr forbliver programmets eget output. Vi bruger fd 3 ud og fd 4
   ind, fordi vores runtime i forvejen ejer fd 3 til ``ready``/``inspect``.
2. **Kanalen er fjendtlig.** Modelkode har fuld adgang til fd 3 og kan
   forfalske enhver ramme. Hver indgående ramme valideres og GENBYGGES felt
   for felt: forfalskede ekstrafelter følger aldrig med, og en ikke-endelig
   ``call``-id kan aldrig blive ekkoet tilbage i et svar.
3. **Bindings er værtsfunktioner som program-globaler.** Programmet ser dem som
   kaldbare medlemmer af ét namespace; argumenter og svar er lossless JSON.

## Hvad modulet ikke gør

Det kalder ikke selv værktøjer og kender hverken run-identitet eller mandat.
``dispatch`` er en callback som ejeren (``ptc_run_code``) giver, og som selv
håndhæver scope, budget, cancellation og mutationsbarrierer gennem den
eksisterende gateway. Broen ejer kun transporten og dens grænser.
"""
from __future__ import annotations

import json
import os
import selectors
import time
from dataclasses import dataclass, field
from typing import Any, Callable

#: Programmet skriver her (samme kanal som ``ready``/``value``-rammerne).
PROTOCOL_FD_OUT = 3
#: Værten skriver svar her. Programmet læser blokerende.
PROTOCOL_FD_IN = 4

#: Én ramme må ikke kunne fylde hukommelsen. Grænsen gælder FØR parsing.
MAX_FRAME_BYTES = 1 << 20
#: Antal værktøjskald ét program må gøre. Uafhængig af rundens dispatch-budget.
MAX_CALLS = 64
#: Samlet byte-budget for ét svar ind i sandkassen.
MAX_REPLY_BYTES = 8 << 20

_ERROR_KINDS = frozenset({"exception", "invalid-output", "output-limit", "timeout", "abort"})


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


def _handle_line(
    line: bytes,
    dispatch: Callable[[Call], DispatchResult],
    outcome: BridgeOutcome,
    er_afbrudt: Callable[[], bool] | None,
) -> tuple[bool, bytes]:
    """Tolk én linje.

    Returnerer ``(behold, svar)``. ``behold`` er False for ``call``-rammer, som
    ikke må indgå i den capture der afgør om node startede og hvad der blev
    inspiceret. ``svar`` er de bytes der skal tilbage til programmet.
    """
    if not line.strip():
        return True, b""
    try:
        frame = parse_frame(line)
    except FrameError as exc:
        outcome.dropped.append(str(exc))
        return True, b""
    if frame is None:
        return True, b""
    if frame["kind"] != "call":
        return True, b""
    call_id = frame["call_id"]
    if len(outcome.calls) >= MAX_CALLS:
        outcome.refused += 1
        outcome.dropped.append(f"kald over loftet ({MAX_CALLS})")
        return False, encode_reply(call_id, DispatchResult(
            False, error=f"programmet har nået loftet på {MAX_CALLS} værktøjskald"))
    if er_afbrudt is not None and er_afbrudt():
        outcome.cancelled = True
        return False, encode_reply(call_id, DispatchResult(False, error="kørslen blev afbrudt"))
    call = Call(call_id, frame["tool"], frame["arguments"])
    outcome.calls.append(call)
    result = dispatch(call)
    outcome.replies.append(result)
    return False, encode_reply(call_id, result)


def run_bridge(
    proc,
    sinks: dict[int, Any],
    *,
    control_fd: int,
    in_fd: int,
    dispatch: Callable[[Call], DispatchResult],
    deadline: float,
    er_afbrudt: Callable[[], bool] | None = None,
) -> BridgeOutcome:
    """Kør den interaktive transport indtil processen er færdig eller fristen ramt.

    ``sinks[control_fd]`` får kontrolkanalens bytes; de øvrige sinks er
    ``_Capture``-objekter der får rå tekst. Svar skrives non-blokerende, så en
    sandkasse der ikke læser ikke kan omgå deadline-håndhævelsen.
    """
    outcome = BridgeOutcome()
    buffer = bytearray()
    pending = bytearray()
    timed_out = False
    os.set_blocking(in_fd, False)

    with selectors.DefaultSelector() as selector:
        for fd, sink in sinks.items():
            selector.register(fd, selectors.EVENT_READ, sink)
        writing = False

        while selector.get_map():
            if pending and not writing:
                selector.register(in_fd, selectors.EVENT_WRITE, None)
                writing = True

            remaining = deadline - time.monotonic()
            if remaining <= 0:
                if timed_out:
                    break
                timed_out = True
                outcome.timed_out = True
                try:
                    os.killpg(proc.pid, 9)
                except (ProcessLookupError, PermissionError):
                    pass  # gruppen kan allerede vaere vaek; at draebe igen er en no-op
                deadline = time.monotonic() + 2.0
                continue

            for key, _ in selector.select(min(remaining, 0.2)):
                if key.data is None and key.fd == in_fd:
                    try:
                        written = os.write(in_fd, pending[:65536])
                    except (BlockingIOError, OSError):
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
                    continue
                if key.fd == control_fd:
                    buffer += chunk
                    while b"\n" in buffer:
                        line, _, rest = buffer.partition(b"\n")
                        buffer = bytearray(rest)
                        keep, reply = _handle_line(line, dispatch, outcome, er_afbrudt)
                        if keep:
                            key.data.feed(line + b"\n")
                        pending += reply
                else:
                    key.data.feed(chunk)

        if writing:
            try:
                selector.unregister(in_fd)
            except (KeyError, ValueError):  # allerede afmeldt i sløjfen; at afmelde igen er en no-op
                pass

    if buffer.strip():
        outcome.dropped.append("uafsluttet ramme ved EOF")
    try:
        proc.wait(timeout=2.0)
    except Exception:  # processen kan vaere draebt af fristen; en ventefejl her aendrer ikke udfaldet
        pass
    return outcome
