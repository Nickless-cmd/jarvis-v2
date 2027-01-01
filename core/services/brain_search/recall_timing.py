"""Aggregate monotonic spans in one visible recall worker, without source data.

Provider time is a subset of embedding time. Entry reading happens after
ranking. Concurrent sources each have their own wall and thread CPU clocks.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
import time

_active = ContextVar("brain_recall_detail", default=None)
_decision = ContextVar("decision_recall_timing", default=False)


@contextmanager
def decision():
    """Keep the caller identifiable even when the index proof fails."""
    token = _decision.set(True)
    try:
        yield
    finally:
        _decision.reset(token)


def _clock():
    try:
        return time.perf_counter_ns(), time.thread_time_ns()
    except Exception:  # Skip a measurement if a clock is unavailable.
        return None


def _add(fields, name, start):
    end = _clock()
    if start and end:
        for i, suffix in enumerate(("_ms", "_cpu_ms")):
            key = name + suffix
            fields[key] = round(fields.get(key, 0) + (end[i] - start[i]) / 1e6, 3)


@contextmanager
def source(name):
    """Emit one record per measured source, including on an exceptional exit."""
    from core.services import frame_timing
    if name not in ("brain", "private_brain", "workspace", "prompt_facts", "fact_vector") or frame_timing._build.get() is None:
        yield
        return
    fields = {"source": name}
    if _decision.get():
        fields["consumer"] = "decision_current_recall"
    token = _active.set(fields)
    start = _clock()
    try:
        yield
    finally:
        _active.reset(token)
        try:
            _add(fields, "wall", start)
            frame_timing._emit(fields, "prompt-facts-timing" if name in ("prompt_facts", "fact_vector") else "prompt-recall-detail")
        except Exception:
            pass  # Diagnostics must not override the source result or its error.


def measured(label):
    """Accumulate one fixed stage, never the arguments or returned values."""
    def decorate(fn):
        @wraps(fn)
        def timed(*args, **kwargs):
            fields = _active.get()
            if fields is None:
                return fn(*args, **kwargs)
            start = _clock()
            try:
                return fn(*args, **kwargs)
            finally:
                _add(fields, label, start)
        return timed
    return decorate


def index_source(origin):
    """Report where the raw rows came from, without a key or row count."""
    fields = _active.get()
    if fields is not None and origin in ("fresh", "assembly", "central", "central_facts"):
        fields["index"] = origin
