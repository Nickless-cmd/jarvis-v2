"""Process-local timing and bounded live-output state for visible tool calls.

The final tool result remains authoritative.  This module only measures its
journey to the UI and carries a lossy, ephemeral output projection while the
call is running.
"""
from __future__ import annotations

from collections import deque
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
import logging
import os
import threading
import time
from typing import Any, Iterator


@dataclass(frozen=True, slots=True)
class OutputDelta:
    tool_use_id: str
    stream: str
    seq: int
    chunk: str
    truncated: bool = False


class BoundedOutputBuffer:
    """Thread-safe non-blocking queue that drops oldest output under pressure."""

    def __init__(self, max_frames: int = 128, max_pending_chars: int = 64 * 1024):
        if max_frames < 1 or max_pending_chars < 1:
            raise ValueError("output buffer limits must be positive")
        self._max_frames = int(max_frames)
        self._max_pending_chars = int(max_pending_chars)
        self._frames: deque[OutputDelta] = deque()
        self._pending_chars = 0
        self._lock = threading.Lock()

    def put(self, delta: OutputDelta) -> None:
        chunk = str(delta.chunk)
        truncated = bool(delta.truncated)
        if len(chunk) > self._max_pending_chars:
            chunk = chunk[-self._max_pending_chars :]
            truncated = True
        item = replace(delta, chunk=chunk, truncated=truncated)
        with self._lock:
            dropped = False
            while self._frames and (
                len(self._frames) >= self._max_frames
                or self._pending_chars + len(item.chunk) > self._max_pending_chars
            ):
                old = self._frames.popleft()
                self._pending_chars -= len(old.chunk)
                dropped = True
            if dropped and not item.truncated:
                item = replace(item, truncated=True)
            self._frames.append(item)
            self._pending_chars += len(item.chunk)

    def drain(self) -> list[OutputDelta]:
        with self._lock:
            items = list(self._frames)
            self._frames.clear()
            self._pending_chars = 0
        return items


@dataclass(slots=True)
class _ExecutionBinding:
    tool_use_id: str
    output_buffer: BoundedOutputBuffer | None
    run_id: str = ""
    session_id: str = ""
    tool_name: str = ""
    trace: _CallTrace | None = field(default=None, repr=False)
    next_seq: int = 1
    lock: threading.Lock = field(default_factory=threading.Lock)


@dataclass(slots=True)
class _CallTrace:
    tool_use_id: str
    tool: str
    run_id: str
    session_id: str
    announced_at: float
    title: str = ""
    command: str = ""
    dispatched_at: float | None = None
    execution_completed_at: float | None = None
    approval_wait_started_at: float | None = None
    approved_dispatched_at: float | None = None
    native_ptc: bool = False
    bash_counts: dict[str, int | bool] = field(default_factory=dict)
    executor_timing: dict[str, Any] = field(default_factory=dict)


_CURRENT_EXECUTION: ContextVar[_ExecutionBinding | None] = ContextVar(
    "tool_execution_binding", default=None
)
_TRACES: dict[str, _CallTrace] = {}
_TRACES_LOCK = threading.Lock()
logger = logging.getLogger(__name__)


def current_execution_scope() -> tuple[str, str, str, str] | None:
    """Return the server-bound call identity, never requester-supplied arguments."""
    binding = _CURRENT_EXECUTION.get()
    if binding is None:
        return None
    return binding.run_id, binding.session_id, binding.tool_use_id, binding.tool_name


def _timing_enabled() -> bool:
    from core.runtime.settings import load_settings

    try:
        enabled = load_settings().tool_execution_timing_enabled
    except Exception as exc:
        logger.warning("tool timing settings unavailable; keeping timing on: %s", exc)
        return True
    return bool(enabled)


def _milliseconds(start: float | None, end: float | None) -> int | None:
    if start is None or end is None:
        return None
    return max(0, round((end - start) * 1000))


def start_call(
    tool_use_id: str,
    *,
    tool: str,
    run_id: str,
    session_id: str = "",
    title: str = "",
    command: str = "",
    announced_at: float | None = None,
) -> None:
    if not tool_use_id:
        return
    from core.services.visible_ptc_progress import is_native_child
    item = _CallTrace(
        native_ptc=tool == "bash" and is_native_child(str(tool_use_id)),
        tool_use_id=str(tool_use_id),
        tool=str(tool),
        run_id=str(run_id),
        session_id=str(session_id or ""),
        title=str(title or ""),
        command=str(command or ""),
        announced_at=time.monotonic() if announced_at is None else announced_at,
    )
    with _TRACES_LOCK:
        _TRACES[item.tool_use_id] = item
    _publish_job_event(
        "job_started",
        item,
        {
            "run_id": item.run_id,
            "tool_use_id": item.tool_use_id,
            "tool": item.tool,
            "title": item.title,
            "command": item.command,
        },
    )


def _tool_source(tool_name: str) -> str:
    return "tool_operator" if str(tool_name).startswith("operator_") else "tool"


def _publish_job_event(event_type: str, item: _CallTrace, payload: dict[str, Any]) -> None:
    try:
        from core.services.live_job_events import publish

        publish(
            event_type,
            job_key=item.tool_use_id,
            session_id=item.session_id,
            source=_tool_source(item.tool),
            payload=payload,
        )
    except Exception as exc:
        logger.debug("live job event could not be published: %s", exc)


def mark_dispatch(tool_use_id: str, *, now: float | None = None) -> None:
    with _TRACES_LOCK:
        item = _TRACES.get(str(tool_use_id))
        if item is not None and item.dispatched_at is None:
            item.dispatched_at = time.monotonic() if now is None else now


def mark_execution_complete(tool_use_id: str, *, now: float | None = None) -> None:
    with _TRACES_LOCK:
        item = _TRACES.get(str(tool_use_id))
        if item is not None and item.execution_completed_at is None:
            item.execution_completed_at = time.monotonic() if now is None else now


def mark_approval_wait(tool_use_id: str, *, now: float | None = None) -> None:
    with _TRACES_LOCK:
        item = _TRACES.get(str(tool_use_id))
        if item is not None and item.approval_wait_started_at is None:
            item.approval_wait_started_at = time.monotonic() if now is None else now


def mark_approved_dispatch(tool_use_id: str, *, now: float | None = None) -> None:
    with _TRACES_LOCK:
        item = _TRACES.get(str(tool_use_id))
        if item is not None and item.approved_dispatched_at is None:
            item.approved_dispatched_at = time.monotonic() if now is None else now


def note_executor_timing(tool_use_id: str, timing: dict[str, Any] | None) -> None:
    if not timing:
        return
    allowed = {
        "route",
        "dispatch_to_lock_ms",
        "dispatch_to_spawn_ms",
        "first_output_ms",
        "process_ms",
        "had_output",
    }
    with _TRACES_LOCK:
        item = _TRACES.get(str(tool_use_id))
        if item is not None:
            item.executor_timing.update({key: timing[key] for key in allowed if key in timing})


# Direct Bash requests can overlap within a run. PTC workers instead share
# one parent trace. Keep these pools separate and discard each on last exit.
_SHELLS: dict[tuple[str, str, int], dict[object, tuple[_CallTrace, Any]]] = {}


def _live_child(process: Any) -> bool:
    # Non-reaping checks only. Popen.poll() can return None while another
    # thread holds its wait lock, even after the child has exited.
    try:
        return (os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None
                and process.returncode is None)
    except (AttributeError, OSError, TypeError, ValueError, OverflowError):  # Unsupported or reaped children cannot prove overlap.
        return False


@contextmanager
def observe_bash_execution(process: Any = None) -> Iterator[None]:
    """Record concurrent server requests separately from proven live children.

    The persistent PTY is remote to this process. Its RPC can include lock
    wait and never counts as a live subprocess. At every new registration all
    children sampled live must have coexisted at the start of that sample.
    This is a lower bound. An unsampled short-lived process is not evidence
    of serial execution.
    """
    binding = _CURRENT_EXECUTION.get()
    item = binding.trace if binding else None
    # The visible announcement can be the transport. Use the already
    # resolved executor binding and never parse names from caller arguments.
    resolved = binding.tool_name if binding else ""
    if not (item and item.run_id and item.session_id and resolved in ("bash", "run_code")
            and item.tool in (resolved, "call_loaded_tool")
            and current_execution_scope() == (item.run_id, item.session_id, item.tool_use_id, resolved)):
        yield
        return
    ptc = resolved == "run_code"
    if ptc:
        from core.services.ptc_bash_read import active
        if not active.get():
            yield
            return
    else:
        ptc = item.native_ptc
    key = (item.run_id, item.session_id, id(item) if ptc else 0)
    ticket = object()
    with _TRACES_LOCK:
        group = _SHELLS.setdefault(key, {})
        group[ticket] = (item, process)
        if not item.bash_counts:
            item.bash_counts.update(bash_via_ptc=ptc, bash_oneshots=0, bash_pty_requests=0,
                                    bash_inflight_peak=0, bash_live_oneshot_peak=0)
        item.bash_counts["bash_oneshots" if process is not None else "bash_pty_requests"] += 1
        live = [trace for trace, proc in group.values() if proc is not None and _live_child(proc)]
        for trace, _ in group.values():
            counts = trace.bash_counts
            counts["bash_inflight_peak"] = max(counts["bash_inflight_peak"], len(group))
        for trace in live:
            counts = trace.bash_counts
            counts["bash_live_oneshot_peak"] = max(counts["bash_live_oneshot_peak"], len(live))
    try:
        yield
    finally:
        with _TRACES_LOCK:
            del group[ticket]
            if not group:
                del _SHELLS[key]


def _finish(
    tool_use_id: str,
    *,
    status: str,
    exit_code: int | None,
    now: float | None,
    result_text: str = "",
    raw_result: object = None,
    timeout_s: float | None = None,
) -> None:
    ended_at = time.monotonic() if now is None else now
    with _TRACES_LOCK:
        item = _TRACES.pop(str(tool_use_id), None)
        bash_counts = dict(item.bash_counts) if item else {}
    if item is None:
        return
    measured = item.executor_timing
    payload = {
        "tool": item.tool,
        "run_id": item.run_id,
        "tool_use_id": item.tool_use_id,
        "route": measured.get("route"),
        **bash_counts,
        "status": str(status),
        "exit_code": exit_code,
        # Maalt 4/11-2026: paa cancel-stien skrives eventet mens processen
        # stadig koerer, saa route/process_ms/first_output_ms er null — ikke
        # fordi kallet aldrig blev dispatchet, men fordi det ikke er maalt
        # endnu. 5 af 5 cancelled kald fik senere en `tool.completed` med en
        # aegte exit-kode. Uden disse to felter laeses null som negativ-bevis
        # for at kommandoen ikke koerte, og saa antages der ingen side-effekt.
        "dispatched": item.dispatched_at is not None,
        "timing_final": str(status) != "cancelled",
        "had_output": measured.get("had_output"),
        "announced_to_dispatch_ms": _milliseconds(item.announced_at, item.dispatched_at),
        "dispatch_to_lock_ms": measured.get("dispatch_to_lock_ms"),
        "dispatch_to_spawn_ms": measured.get("dispatch_to_spawn_ms"),
        "first_output_ms": measured.get("first_output_ms"),
        "process_ms": measured.get("process_ms"),
        "process_exit_to_result_emit_ms": _milliseconds(item.execution_completed_at, ended_at),
        "approval_wait_ms": _milliseconds(
            item.approval_wait_started_at, item.approved_dispatched_at
        ),
        "approved_dispatch_to_result_ms": _milliseconds(
            item.approved_dispatched_at, ended_at
        ),
        "total_visible_ms": _milliseconds(item.announced_at, ended_at),
    }
    from core.services.tool_failure_surface import normalise_tool_failure

    concrete_text = normalise_tool_failure(
        status, result_text, raw_result, timeout_s=timeout_s,
    )
    _publish_job_event(
        "job_finished",
        item,
        {
            "run_id": item.run_id,
            "tool_use_id": item.tool_use_id,
            "tool": item.tool,
            "status": str(status),
            "exit_code": exit_code,
            "result_text": concrete_text,
        },
    )
    if not _timing_enabled():
        return
    from core.tools.tool_call_telemetry import udgiv_execution_timing

    udgiv_execution_timing(payload)


def surface_result(
    tool_use_id: str,
    *,
    status: str,
    exit_code: int | None = None,
    now: float | None = None,
    result_text: str = "",
    raw_result: object = None,
    timeout_s: float | None = None,
) -> None:
    _finish(
        tool_use_id,
        status=status,
        exit_code=exit_code,
        now=now,
        result_text=result_text,
        raw_result=raw_result,
        timeout_s=timeout_s,
    )


def cancel_call(tool_use_id: str, *, now: float | None = None) -> None:
    _finish(tool_use_id, status="cancelled", exit_code=None, now=now)


@contextmanager
def bind_execution(
    tool_use_id: str,
    output_buffer: BoundedOutputBuffer | None,
    *,
    run_id: str = "",
    session_id: str = "",
    tool_name: str = "",
) -> Iterator[None]:
    with _TRACES_LOCK:
        traced = _TRACES.get(str(tool_use_id))
    token = _CURRENT_EXECUTION.set(_ExecutionBinding(
        str(tool_use_id),
        output_buffer,
        str(run_id or (traced.run_id if traced else "")),
        str(session_id or (traced.session_id if traced else "")),
        str(tool_name or (traced.tool if traced else "")),
        trace=traced,
    ))
    try:
        yield
    finally:
        _CURRENT_EXECUTION.reset(token)


def emit_current_output(
    stream: str,
    chunk: str,
    seq: int | None = None,
    truncated: bool = False,
) -> None:
    binding = _CURRENT_EXECUTION.get()
    if binding is None or not chunk:
        return
    if binding.tool_name == "run_code":
        from core.services.ptc_bash_read import active as ptc_read
        if ptc_read.get():
            return  # Only inspect() may surface the result of a PTC read.
    with binding.lock:
        actual_seq = binding.next_seq if seq is None else int(seq)
        if seq is None:
            binding.next_seq += 1
        else:
            binding.next_seq = max(binding.next_seq, actual_seq + 1)
    delta = OutputDelta(
        binding.tool_use_id, str(stream), actual_seq, str(chunk), bool(truncated)
    )
    if binding.output_buffer is not None:
        binding.output_buffer.put(delta)
    try:
        from core.services.live_job_events import publish

        publish(
            "job_output",
            job_key=binding.tool_use_id,
            session_id=binding.session_id,
            source=_tool_source(binding.tool_name),
            payload={
                "run_id": binding.run_id,
                "tool_use_id": binding.tool_use_id,
                "tool": binding.tool_name,
                "stream": delta.stream,
                "seq": delta.seq,
                "chunk": delta.chunk,
                "truncated": delta.truncated,
            },
        )
    except Exception as exc:
        logger.debug("live tool output could not be published: %s", exc)
