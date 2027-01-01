"""One content-free record per inbox read on the prompt path.

Each source reports [wall, current thread CPU, entire process CPU] in ms.
Job detail is included in jobs. Process time can overlap across threads.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
import hashlib
import json
import logging
import time

from core.services import frame_timing

_log = logging.getLogger("uvicorn.error")
_round = ContextVar("inbox_refresh_clock", default=None)
_calls = ContextVar("inbox_source_durations", default=None)
_NAMES = frozenset({
    "scope", "poster", "attention", "agent_results", "side_opgaver", "vaekninger",
    "jobs", "jobs_supervisor", "jobs_scout", "jobs_tool", "godkendelser",
    "planlagte", "gentagende", "render",
})


def _clock():
    try:
        return time.perf_counter_ns(), time.thread_time_ns(), time.process_time_ns()
    except Exception:  # Telemetry is optional even when one clock is missing.
        return None


def _elapsed(start):
    end = _clock()
    if start and end:
        return [round((b - a) / 1e6, 3) for a, b in zip(start, end)]
    return None


@contextmanager
def refresh(run, number):
    """Pass only a one-way correlation id and clock across asyncio.to_thread."""
    try:
        info = (hashlib.sha256(run.run_id.encode()).hexdigest()[:16], int(number), time.perf_counter_ns())
    except Exception:
        info = None
    token = _round.set(info)
    try:
        yield
    finally:
        _round.reset(token)


@contextmanager
def capture():
    """Track only visible assembly or an explicit tool-round refresh."""
    current = _round.get()
    build = frame_timing._build.get()
    if current is None and build is None:
        yield
        return
    start = _clock()
    calls = {}
    token = _calls.set(calls)
    try:
        yield
    finally:
        _calls.reset(token)
        try:
            elapsed = _elapsed(start)
            if elapsed:
                if current is not None:
                    # Includes scheduling and work before entering the collector.
                    fields = dict(phase="refresh", run_hash=current[0], round=current[1],
                                  before_ms=round((start[0] - current[2]) / 1e6, 3))
                else:
                    fields = {k: build[k] for k in ("build", "phase", "run_hash")}
                fields.update(wall_ms=elapsed[0], cpu_ms=elapsed[1], process_ms=elapsed[2], calls=calls)
                _log.info("prompt-inbox-sources %s", json.dumps(fields, separators=(",", ":")))
        except Exception:  # A closed journal cannot change a result or hide a reader failure.
            pass


def read(name, fn, /, *args, **kwargs):
    """Call one source once. No parameters, values or errors enter the log."""
    calls = _calls.get()
    if calls is None or name not in _NAMES:
        return fn(*args, **kwargs)
    start = _clock()
    try:
        return fn(*args, **kwargs)
    finally:
        if (elapsed := _elapsed(start)) is not None:
            calls[name] = elapsed
