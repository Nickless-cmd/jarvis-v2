"""Local-tool broker (Path B — server-owned transcript, client-local execution).

The server owns the code-lane transcript and drives the agentic loop. When the loop
hits a tool_call, instead of executing server-side (or via the operator bridge), it
PAUSES: it emits the tool_call to the local jarvis-code client on the SSE stream and
waits here for the client to execute it locally and POST the result back to
``/chat/tool_results``. Correlated strictly by ``call_id`` (never position).

Coordination uses ``threading.Event`` so it works whether the visible run is a sync
generator running in a worker thread or an async coroutine (an async caller waits via
``asyncio.to_thread``). The endpoint's ``resolve`` is a fast, thread-safe set().

Durable-ish: the canonical transcript lives server-side in ``chat_sessions``, so a
dropped SSE / client disconnect times out the pending call (the run surfaces a typed
tool error and can be resumed from the transcript) — it never wedges the loop forever.

This module is intentionally standalone (no imports from ``visible_runs``) so it can be
unit-tested and wired in without touching the 7k-line run file.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field

# Default: how long the server waits for the client to run one tool before giving up.
# Local coding tools are <5ms, but bash/pytest/large reads + approval prompts can take
# a while — generous, but bounded so a vanished client never wedges the run.
DEFAULT_TOOL_TIMEOUT_S = 300.0


@dataclass
class _Pending:
    event: threading.Event = field(default_factory=threading.Event)
    result: str | None = None
    is_error: bool = False
    session_id: str = ""
    name: str = ""
    created_at: float = field(default_factory=time.time)
    #: Hvordan kaldet blev afsluttet: "" (uafgjort), "ok", "error",
    #: "timeout", "unknown_id" eller "disconnected". Skelnen er ikke kosmetisk:
    #: et disconnect og et timeout er IKKE en klient-rapporteret fejl — vi ved
    #: ikke om klienten koerte kaldet, saa udfaldet er UKENDT, ikke delvist.
    #: Uden den blev begge behandlet som «fejlet -> proev igen» oven paa en
    #: mulig mutation (Bjoern 7/12-2026).
    kind: str = ""


# call_id -> _Pending. Module-level, single-process (CT105 runs one uvicorn worker).
_pending: dict[str, _Pending] = {}
_lock = threading.Lock()


def register(call_id: str, *, session_id: str, name: str = "") -> _Pending:
    """Register a tool_call the server is about to hand to the local client.
    Returns the _Pending whose event the run will wait on."""
    p = _Pending(session_id=str(session_id or ""), name=str(name or ""))
    with _lock:
        _pending[str(call_id)] = p
    return p


def wait(call_id: str, timeout: float = DEFAULT_TOOL_TIMEOUT_S) -> tuple[str | None, bool, str]:
    """Block until the client resolves ``call_id`` (must be register()'d first) or
    ``timeout`` elapses. Internal lookup so callers don't thread _Pending around.

    Returns ``(result, is_error, kind)``. ``kind`` skelner de tilstande der
    ellers smeltede sammen i ``(None, True)``:

      * ``ok``           — klienten svarede uden fejl
      * ``error``        — klienten rapporterede en fejl (kan vaere delvis virkning)
      * ``timeout``      — vi ventede og hoerte intet; udfaldet er UKENDT
      * ``unknown_id``   — kaldet var aldrig registeret; intet blev sendt
      * ``disconnected`` — klienten forsvandt; udfaldet er UKENDT

    Uden denne skelnen blev et disconnect og et timeout behandlet som en
    klient-rapporteret fejl, hvilket for en mutation betyder «proev igen» oven
    paa en mulig virkning. Cleans up either way."""
    cid = str(call_id)
    with _lock:
        p = _pending.get(cid)
    if p is None:
        return None, True, "unknown_id"
    got = p.event.wait(timeout)
    with _lock:
        _pending.pop(cid, None)
    if not got:
        return None, True, "timeout"
    return p.result, p.is_error, (p.kind or ("error" if p.is_error else "ok"))


def collect_results(call_ids: list[str], timeout: float = DEFAULT_TOOL_TIMEOUT_S) -> dict[str, tuple[str | None, bool, str]]:
    """Wait on several already-register()'d call_ids (one client turn's tool batch) and
    return {call_id: (result, is_error, kind)}. Waits sequentially but the client executes
    them concurrently and posts as they finish, so wall-clock is the slowest tool, not the
    sum. Standalone (no visible_runs import) so it can run inside the run's executor
    thread. ``kind`` carries HOW the call ended — see :func:`wait`."""
    out: dict[str, tuple[str | None, bool, str]] = {}
    for cid in call_ids:
        out[str(cid)] = wait(str(cid), timeout=timeout)
    return out


def resolve(call_id: str, content: str, *, is_error: bool = False,
            session_id: str = "", kind: str = "") -> bool:
    """Called by POST /chat/tool_results. Deliver the client's result to the waiting run.
    Returns True if a live pending call was resolved, False if unknown/already-done.

    ``session_id`` (7/12-2026): naar den er angivet, maa svaret kun afgoere et
    kald der blev registeret for SAMME session. Uden tjekket kunne enhver der
    kendte et call_id afgoere en anden sessions kald — identiteten bandt
    resultatet til den forkerte ejer."""
    with _lock:
        p = _pending.get(str(call_id))
        if p is None or p.event.is_set():
            return False
        if session_id and p.session_id and str(session_id) != p.session_id:
            return False
        p.result = str(content or "")
        p.is_error = bool(is_error)
        if kind:
            p.kind = str(kind).strip()
        p.event.set()
        return True


def pending_call_ids(session_id: str) -> list[str]:
    """The call_ids currently awaiting a client result for a session (diagnostics)."""
    sid = str(session_id or "")
    with _lock:
        return [cid for cid, p in _pending.items() if p.session_id == sid and not p.event.is_set()]


def cancel_session(session_id: str) -> int:
    """Fail all pending calls for a session (e.g. client disconnected). Returns count.
    Sets an error result so the waiting run unblocks with a typed failure, not a hang."""
    sid = str(session_id or "")
    n = 0
    with _lock:
        for cid, p in list(_pending.items()):
            if p.session_id == sid and not p.event.is_set():
                p.result = "[local tool aborted: client disconnected]"
                p.is_error = True
                # Disconnect er ikke en fejl klienten RAPPORTEREDE — den
                # forsvandt. Vi ved ikke om kaldet naaede at koere, saa
                # udfaldet er UKENDT og maa ikke automatisk gentages.
                p.kind = "disconnected"
                p.event.set()
                n += 1
    return n
