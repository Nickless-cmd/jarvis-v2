"""Matrix times share the frame's build id and monotonic origin.

Each calls row is [fixed label, start ms, wall ms, thread CPU ms, ok].
Nested times are inclusive. Queue time runs from submit to worker entry.
Emit independently so a late worker cannot hide a deadline or delay a fallback.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
import hashlib

from core.services import frame_timing as frame

_calls: ContextVar[list | None] = ContextVar("matrix_timing_calls", default=None)
_limit = 96


def submitted():
    """Capture only the clock reading, never the arguments or returned data."""
    return frame._clock() if frame._build.get() is not None else None


def _emit(stage, start, end, calls, **extra):
    try:
        wall, cpu = frame._duration(start, end)
        data = dict(stage=stage, calls=calls, wall_ms=wall, cpu_ms=cpu,
                    **frame._interval(start, end), **extra)
        # Some post-tool contexts have only the request, not the inner run.
        from core.services.turn_timeline import current_request
        trace = getattr(current_request(), "trace_id", "")
        if trace:
            data["trace_hash"] = hashlib.sha256(trace.encode()).hexdigest()[:16]
        frame._emit(data, "prompt-matrix-timing")
    except Exception:  # Telemetry must not override a prompt result or exception.
        pass


@contextmanager
def stage(name, *, queued=None):
    """Measure observation in its worker or rendering in the assembly thread."""
    if frame._build.get() is None:
        yield
        return
    start = frame._clock()
    calls = []
    token = _calls.set(calls)
    ok = False
    try:
        yield
        ok = True
    finally:
        end = frame._clock()
        _calls.reset(token)
        # Only the monotonic wall clock is comparable across threads.
        queue = round((start[0] - queued[0]) / 1e6, 3) if start and queued else None
        _emit(name, start, end, calls, queue_ms=queue, ok=ok)


def measure(label, fn, /, *args, **kwargs):
    """Time one call. Record only labels from the static Matrix registry."""
    calls = _calls.get()
    if calls is None or len(calls) >= _limit:
        return fn(*args, **kwargs)
    start = frame._clock()
    row = [label, None, None, None, False]
    calls.append(row)
    try:
        value = fn(*args, **kwargs)
        row[4] = True
        return value
    finally:
        end = frame._clock()
        row[1] = frame._interval(start, end)["start_ms"]
        row[2], row[3] = frame._duration(start, end)


def wait(future, timeout):
    """Observe exactly one blocking read using the caller's existing deadline."""
    if frame._build.get() is None:
        return future.result(timeout=timeout)
    start = frame._clock()
    outcome = "error"
    try:
        value = future.result(timeout=timeout)
        outcome = "ready"
        return value
    except TimeoutError:
        outcome = "timeout"
        raise
    finally:
        end = frame._clock()
        _emit("wait", start, end, [], result=outcome, wait_ms=frame._duration(start, end)[0])
