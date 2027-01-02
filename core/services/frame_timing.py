"""Content-free prompt-frame timings, one worker record and one wait per build.

Each calls row is [fixed helper label, elapsed ms, thread CPU ms]. Keep repeats
in order (owner invalidation can cause a second build). The worker can finish
after the caller times out, so emit independently under a shared build id.
"""
from __future__ import annotations

from concurrent.futures import TimeoutError
from contextlib import contextmanager
from contextvars import ContextVar
import hashlib
import json
import secrets
import sys
import time

from core.services import cheap_lane_timing

_build: ContextVar[dict | None] = ContextVar("prompt_frame_build", default=None)
_origin: ContextVar[tuple | None] = ContextVar("prompt_frame_origin", default=None)
_worker: ContextVar[dict | None] = ContextVar("prompt_frame_worker", default=None)
_knowledge: ContextVar[list | None] = ContextVar("self_knowledge_groups", default=None)
_inner_life: ContextVar[list | None] = ContextVar("blocking_inner_life", default=None)


def _clock():
    try:
        return time.perf_counter_ns(), time.thread_time_ns()
    except Exception:  # Telemetry must not interrupt frame generation.
        return None


def _duration(start, end):
    if start is None or end is None:
        return None, None
    return (round((end[0] - start[0]) / 1e6, 3), round((end[1] - start[1]) / 1e6, 3))


def _elapsed(start):
    return _duration(start, _clock())


def _interval(start, end):
    # One monotonic origin, copied to the worker. Use wall time only across
    # threads. This describes work and blocking, not time queued before work.
    origin = _origin.get()
    return {
        "start_ms": round((start[0] - origin[0]) / 1e6, 3) if start and origin else None,
        "end_ms": round((end[0] - origin[0]) / 1e6, 3) if end and origin else None,
    }


def _emit(fields, prefix="prompt-frame-timing"):
    try:
        data = json.dumps({**_build.get(), **fields}, separators=(",", ":"))
        print(prefix + " " + data, file=sys.stderr, flush=True)
    except Exception:  # A closed journal must not replace the result or exception.
        pass


_SECTION_NAMES = frozenset({
    "style_owner", "style_hint", "inbox", "arc", "model_pools",
    "tail_guard", "tail_env", "tail_workflow", "tail_surface", "tail_predictive",
    "tail_evaluation", "tail_lessons", "tail_learned", "tail_profile", "tail_user_model",
    "tail_hensyn", "tail_candidates", "tail_morning", "tail_decision", "tail_wonder",
})


@contextmanager
def blocking_inner_life():
    """Measure only synchronous builds. Background refresh copies the caller context."""
    if _build.get() is None:
        yield
        return
    calls = []
    token = _inner_life.set(calls)
    start = _clock()
    try:
        yield
    finally:
        end = _clock()
        _inner_life.reset(token)
        wall, cpu = _duration(start, end)
        _emit({"calls": calls, "wall_ms": wall, "cpu_ms": cpu, **_interval(start, end)},
              "prompt-inner-life-timing")


_INNER_SOURCES = frozenset({
    "mood", "somatic", "hardware_body", "emotional", "self_narrative", "file_awareness",
    "governance", "pulse", "mc_whisper", "recall_hints", "visible_continuity", "room",
    "network", "voice", "surfaces", "world_model", "longing", "identity_drift",
    "experiment", "finitude", "surprise", "self_model",
})


def inner_line(label, read, /, *args, **kwargs):
    """Time one known source without retaining its arguments, output or error."""
    calls = _inner_life.get()
    if calls is None or label not in _INNER_SOURCES or len(calls) >= len(_INNER_SOURCES):
        return read(*args, **kwargs)
    start = _clock()
    try:
        return read(*args, **kwargs)
    finally:
        calls.append((label, *_elapsed(start)))


@contextmanager
def section(source: str):
    """Time one named prompt builder, excluding preceding work and prompt text."""
    if _build.get() is None or source not in _SECTION_NAMES:
        yield
        return
    start = _clock()
    try:
        yield
    finally:
        end = _clock()
        wall, cpu = _duration(start, end)
        _emit({"source": source, "wall_ms": wall, "cpu_ms": cpu, **_interval(start, end)},
              "prompt-section-timing")


@contextmanager
def assembly(phase: str):
    """The executor copies this context. Never use session or message as a label."""
    try:
        from core.services.run_autonomy_context import current_run_id
        run = current_run_id()
        fields = {
            "build": secrets.token_hex(8),
            "phase": phase if phase in ("initial", "post_tool", "delivery", "first_pass_recovery") else "other",
            "run_hash": hashlib.sha256(run.encode()).hexdigest()[:16] if run else None,
        }
    except Exception:  # Skip measurement if a correlation id is unavailable.
        fields = None
    token = _build.set(fields)
    origin = _origin.set(_clock())
    try:
        yield
    finally:
        _origin.reset(origin)
        _build.reset(token)


@contextmanager
def worker(mode: str):
    """Measure a full or micro frame on the thread doing the work."""
    if _build.get() is None:
        yield
        return
    fields = {"mode": mode, "outer": "skipped", "inner": [], "calls": []}
    token = _worker.set(fields)
    start = _clock()
    try:
        yield
    finally:
        _worker.reset(token)
        end = _clock()
        fields["wall_ms"], fields["cpu_ms"] = _duration(start, end)
        fields.update(_interval(start, end))
        details = fields.pop("_knowledge", ())
        lanes = fields.pop("_lanes", ())
        _emit(fields)
        for detail in details:
            _emit(detail, "prompt-self-knowledge-timing")
        for parent, sample in lanes:
            try:
                _emit({**parent, "steps": sample.rows(), "counts": sample.counts},
                      "prompt-cheap-lane-timing")
            except Exception:  # Telemetry conversion must never override the frame.
                continue


def outer(outcome: str) -> None:
    """Record the prompt section cache decision, including hits after locking."""
    if (fields := _worker.get()) is not None:
        fields["outer"] = outcome


def inner(outcome: str) -> None:
    """Keep the conductor cache decision for each owner epoch attempt."""
    if (fields := _worker.get()) is not None:
        fields["inner"].append(outcome)


def before_lock():
    """Start the lock timer only when measuring a prompt frame."""
    return _clock() if _worker.get() is not None else None


def acquired(start) -> None:
    """Record contention separately from the time spent reading inputs."""
    if (fields := _worker.get()) is not None:
        fields["lock_ms"] = _elapsed(start)[0]


def timed(label, read, /, **kwargs):
    """Call one input reader exactly once, recording only its fixed label and times."""
    fields = _worker.get()
    if fields is None:
        return read(**kwargs)
    token = _knowledge.set([]) if label == "self_knowledge" else None
    start = _clock()
    try:
        return read(**kwargs)
    finally:
        wall, cpu = _elapsed(start)
        fields["calls"].append((label, wall, cpu))
        if token is not None:
            groups = _knowledge.get()
            _knowledge.reset(token)
            if groups:
                # Emit outside the frame stopwatch. Epoch retries share a build,
                # so identify the parent via its zero-based index in calls.
                fields.setdefault("_knowledge", []).append({
                    "call_index": len(fields["calls"]) - 1, "wall_ms": wall,
                    "cpu_ms": cpu, "groups": groups,
                })


@contextmanager
def knowledge_step(label: str, *, group: bool = False):
    """Measure fixed map groups and their real reads inside the frame only.

    Group times include their reads. A row is [label, wall ms, thread CPU ms,
    completed normally]. Never record inputs, results or exception details.
    """
    groups = _knowledge.get()
    if groups is None or (not group and not groups):
        yield
        return
    if group:
        groups.append({"name": label, "reads": []})
    current = groups[-1]
    start = _clock()
    lane = cheap_lane_timing.begin() if not group and label == "cheap_lane_can_execute" else None
    ok = False
    try:
        yield
        ok = True
    finally:
        end = _clock()
        wall, cpu = _duration(start, end)
        if group:
            current.update(wall_ms=wall, cpu_ms=cpu, ok=ok)
        else:
            if lane is not None:
                sample = cheap_lane_timing.finish(lane)
                fields = _worker.get()
                parent = {
                    **_interval(start, end),
                    "call_index": len(fields["calls"]), "group_index": len(groups) - 1,
                    "read_index": len(current["reads"]), "wall_ms": wall, "cpu_ms": cpu, "ok": ok,
                }
                fields.setdefault("_lanes", []).append((parent, sample))
            current["reads"].append((label, wall, cpu, ok))


def wait_for_frame(future, timeout):
    """Keep the original prompt-frame wait event and deadline."""
    return wait_for_producer(future, timeout, "prompt-frame-timing")


def wait_for_producer(future, timeout, prefix):
    """Measure just the blocking result call, preserving its original deadline."""
    if _build.get() is None:
        return future.result(timeout=timeout)
    start = _clock()
    outcome = "error"
    try:
        result = future.result(timeout=timeout)
        outcome = "ready"
        return result
    except TimeoutError:
        outcome = "timeout"
        raise
    finally:
        end = _clock()
        _emit({**_interval(start, end), "wait_ms": _duration(start, end)[0], "result": outcome}, prefix)
