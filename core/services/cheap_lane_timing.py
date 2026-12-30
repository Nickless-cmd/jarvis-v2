"""Bounded, content-free counters for one prompt's cheap-lane readiness check.

Only frame_timing opens a scope. No per-candidate output. A step row contains
[name, calls, inclusive wall ms, inclusive thread CPU ms, own wall ms,
own thread CPU ms, largest wall ms, raised calls]. Add only the own columns.
Counts describe real calls, including any rechecks by the live selector.
"""
from __future__ import annotations

from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from dataclasses import dataclass, field
import time


@dataclass
class _Step:
    calls: int = 0
    wall: int = 0
    cpu: int = 0
    own_wall: int = 0
    own_cpu: int = 0
    peak: int = 0
    errors: int = 0


@dataclass
class _Sample:
    steps: dict[str, _Step] = field(default_factory=dict)
    counts: dict[str, int] = field(default_factory=dict)
    accounted_wall: int = 0
    accounted_cpu: int = 0

    def rows(self):
        """Round once after aggregation, outside the frame stopwatch."""
        return [
            [label, step.calls, *(round(ns / 1e6, 3) for ns in (
                step.wall, step.cpu, step.own_wall, step.own_cpu, step.peak
            )), step.errors]
            for label, step in self.steps.items()
        ]


_current: ContextVar[_Sample | None] = ContextVar("prompt_cheap_lane_sample", default=None)
_disabled = nullcontext()


def begin():
    """Open a sample only for the existing cheap_lane_can_execute read."""
    return _current.set(_Sample())


def finish(token):
    """Detach all counts before other prompt reads or the next epoch attempt."""
    sample = _current.get()
    _current.reset(token)
    return sample


def count(label: str, amount: int = 1):
    """Use only fixed labels, never model, profile or provider names."""
    if (sample := _current.get()) is not None:
        sample.counts[label] = sample.counts.get(label, 0) + amount


def _start(sample):
    try:
        return (time.perf_counter_ns(), time.thread_time_ns(),
                sample.accounted_wall, sample.accounted_cpu)
    except Exception:  # A clock failure must not prevent the original read.
        return None


def _record(sample, name, start, ok):
    if start is None:
        count("clock_errors")
        return
    try:
        wall = time.perf_counter_ns() - start[0]
        cpu = time.thread_time_ns() - start[1]
        # Calls on the measuring thread are synchronous and nested. All
        # self-time charged since entry belongs to children of this call.
        own_wall = max(0, wall - (sample.accounted_wall - start[2]))
        own_cpu = max(0, cpu - (sample.accounted_cpu - start[3]))
        sample.accounted_wall += own_wall
        sample.accounted_cpu += own_cpu
        if name not in sample.steps:
            sample.steps[name] = _Step()
        row = sample.steps[name]
        row.calls += 1
        row.wall += wall
        row.cpu += cpu
        row.own_wall += own_wall
        row.own_cpu += own_cpu
        row.peak = max(row.peak, wall)
        row.errors += int(not ok)
    except Exception:  # Preserve the result or the original exception.
        count("clock_errors")


def call(name, fn, /, *args, **kwargs):
    """Invoke once. The normal route outside a prompt reads no clock."""
    sample = _current.get()
    if sample is None:
        return fn(*args, **kwargs)
    start = _start(sample)
    ok = False
    try:
        value = fn(*args, **kwargs)
        ok = True
        return value
    finally:
        _record(sample, name, start, ok)


def span(name):
    """Time one block such as ranking, including any measured children."""
    sample = _current.get()
    return _disabled if sample is None else _span(sample, name)


@contextmanager
def _span(sample, name):
    start = _start(sample)
    ok = False
    try:
        yield
        ok = True
    finally:
        _record(sample, name, start, ok)
