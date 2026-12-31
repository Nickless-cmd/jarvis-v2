"""Centralen prepares model dependencies and computes only the live Desk view.

No prompt, prior answer or personal state is kept here. The full mirror still
builds the whole model. A visible report needs only its awareness producers.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
import os

from core.services import frame_timing as ft

_trace = ContextVar("visible_self_report_times", default=None)


def enabled():
    """Allow live projection unless the full-model fallback has been requested."""
    return os.getenv("JARVIS_CENTRAL_SELF_REPORT") != "0"


def _emit(fields):
    try:
        ft._emit(fields, "prompt-self-report-timing")
    except Exception:  # Telemetry must not change the report or mask a failure.
        pass


@contextmanager
def timing():
    """Record one visible build without user text, model output or state values."""
    calls = []
    token = _trace.set(calls)
    started = ft._clock()
    try:
        yield
    finally:
        _trace.reset(token)
        end = ft._clock()
        wall, cpu = ft._duration(started, end)
        _emit({"calls": calls, "wall_ms": wall, "cpu_ms": cpu, **ft._interval(started, end)})


def measure(name, fn, *args, **kwargs):
    """Time a producer inside a report and leave its value or exception untouched."""
    calls = _trace.get()
    if calls is None:
        return fn(*args, **kwargs)
    start = ft._clock()
    ok = False
    try:
        result = fn(*args, **kwargs)
        ok = True
        return result
    finally:
        calls.append([name, *ft._elapsed(start), ok])


def resolve(future, timeout):
    """Measure only the blocking wait using the caller’s existing deadline."""
    started = ft._clock()
    outcome = "error"
    try:
        result = future.result(timeout=timeout)
        outcome = "ready" if result else "empty"
        return result
    except TimeoutError:
        outcome = "timeout"
        raise
    finally:
        end = ft._clock()
        _emit({"wait_ms": ft._duration(started, end)[0], "result": outcome, **ft._interval(started, end)})


def visible_lines():
    """Fresh values in the assembly worker's existing user and workspace scope."""
    from core.services import runtime_self_model as model, runtime_self_model_builder as builder
    from core.services.runtime_surface_cache import runtime_surface_cache
    from core.services.prompt_sections import central_self_source

    with runtime_surface_cache(), central_self_source.visible():
        fields = builder.build_awareness_fields()
        return model.awareness_prompt_lines(fields)
