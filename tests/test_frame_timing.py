"""Only numeric, request-scoped diagnostics. The frame and fallback stay intact."""
from concurrent.futures import Future, ThreadPoolExecutor
from contextvars import copy_context
import hashlib
import json
import time

import pytest

from core.services import frame_timing as timing
from core.services import prompt_assembly_runtime as runtime
from core.services import runtime_cognitive_conductor as conductor
from core.services.prompt_future_resolution import resolve_future
from core.services.prompt_sections import attention_frame as attention


def test_inner_life_timing_only_on_blocking_build_and_no_text(monkeypatch, capsys):
    from core.services import prompt_section_stale_cache as snap
    from core.services import visible_inner_life as life

    labels = ("mood somatic hardware_body emotional self_narrative file_awareness governance "
              "pulse mc_whisper recall_hints visible_continuity room network voice surfaces "
              "world_model longing identity_drift experiment finitude surprise self_model").split()
    calls = []

    def value(label):
        calls.append(label)
        return "PRIVATE-" + label

    for label in labels:
        if label not in ("network", "surfaces", "self_model"):
            monkeypatch.setattr(life, "_" + label + "_line", lambda key=label: value(key))
    monkeypatch.setattr("core.services.signal_network_visualizer.describe_inner_network",
                        lambda: value("network"))
    monkeypatch.setattr("core.services.self_model_signal_tracking.build_self_model_signal_prompt_section",
                        lambda limit: "- " + value("self_model"))
    monkeypatch.setattr(life, "_build_active_surfaces", lambda: [value("surfaces")])
    key = ("inner_life", "PRIVATE-workspace", "PRIVATE-user", "PRIVATE-role", "PRIVATE-session", "")
    snap.clear()
    scheduled = []
    try:
        direct = life.build_inner_life_section()
        assert calls == labels and "PRIVATE-mood" in direct and "PRIVATE-self_model" in direct
        with timing.assembly("initial"):
            for now in (1, 2, 60):
                assert snap.get_or_refresh(key, life.build_inner_life_section, now=now,
                                           spawn=scheduled.append) == direct
            assert calls == labels * 2 and len(scheduled) == 1
            scheduled[0]()
            assert calls == labels * 3
        data = [json.loads(l.split(" ", 1)[1]) for l in capsys.readouterr().err.splitlines()
                if l.startswith("prompt-inner-life-timing ")]
        assert len(data) == 1 and "PRIVATE" not in str(data)
        assert [row[0] for row in data[0]["calls"]] == labels
        assert all(wall >= 0 and cpu >= 0 for _, wall, cpu in data[0]["calls"])
        assert data[0]["end_ms"] >= data[0]["start_ms"] and data[0]["phase"] == "initial"
    finally:
        snap.clear()


def test_inner_life_timing_preserves_errors_and_resets(monkeypatch, capsys):
    def broken():
        raise ValueError("PRIVATE-error")

    with timing.assembly("post_tool"):
        monkeypatch.setattr(timing.time, "thread_time_ns", broken)
        with pytest.raises(ValueError, match="PRIVATE-error"), timing.blocking_inner_life():
            assert timing.inner_line("PRIVATE-label", str, "ok") == "ok"
            timing.inner_line("surfaces", broken)
        assert timing._inner_life.get() is None
    records = [json.loads(line.split(" ", 1)[1]) for line in capsys.readouterr().err.splitlines()
               if line.startswith("prompt-inner-life-timing ")]
    assert len(records) == 1 and "PRIVATE" not in str(records)
    assert records[0]["calls"] == [["surfaces", None, None]]


def test_prompt_section_durations_not_gaps(monkeypatch, isolated_runtime, capsys):
    from core.context import output_style
    from core.services import inbox_prompt_section as inbox
    from core.services.prompt_sections import cross_session_arc as arc
    from core.services.prompt_sections import pool_status_section as pool
    from core.services import cheap_provider_runtime_selection as providers

    monkeypatch.setattr(arc, "_fetch_recent_arc", lambda: ([], 0))
    monkeypatch.setattr(arc, "_cached_rows", None)
    monkeypatch.setattr(inbox, "_bruger_id", lambda: "")
    monkeypatch.setattr(output_style, "hent_stil", lambda room: "technical")
    monkeypatch.setattr("core.services.agent_pool_router.route_agent_task", lambda **kw: {})
    monkeypatch.setattr("core.services.provider_health_check.build_provider_health_surface", lambda: {})
    monkeypatch.setattr(providers, "cheap_lane_provider_count", lambda: 5)

    def render():
        return (output_style.rum_for_tur("SECRET-SESSION"), output_style.hint_for_bruger("SECRET"),
                inbox.inbox_prompt_section(), arc.cross_session_arc_section(), pool.pool_status_line())

    ordinary = render()
    assert "prompt-section-timing " not in capsys.readouterr().err
    with timing.assembly("post_tool"):
        assert render() == ordinary
    data = [json.loads(line.split(" ", 1)[1]) for line in capsys.readouterr().err.splitlines()
            if line.startswith("prompt-section-timing ")]
    assert [r["source"] for r in data] == ["style_owner", "style_hint", "inbox", "arc", "model_pools"]
    assert "SECRET" not in repr(data)
    assert all(r["phase"] == "post_tool" and r["wall_ms"] >= 0 and r["cpu_ms"] >= 0 for r in data)


def _records(capsys):
    lines = capsys.readouterr().err.splitlines()
    return [json.loads(line.removeprefix("prompt-frame-timing "))
            for line in lines if line.startswith("prompt-frame-timing ")]


def _resolve(future, name="frame", timeout=5):
    return resolve_future(future, name, started=time.monotonic(),
                          phase_timeout=lambda *a, **k: timeout, default="fallback")


@pytest.fixture
def reads(monkeypatch, isolated_runtime):
    calls = []
    def stub(label):
        def read(**kwargs):
            calls.append((label, kwargs))
            return {"private": "SECRET"}
        return read

    for name in vars(conductor):
        if name.startswith("_safe_"):
            monkeypatch.setattr(conductor, name, stub(name.removeprefix("_safe_")))
    monkeypatch.setattr("core.identity.workspace_context.current_user_id", lambda: "SECRET-owner")
    monkeypatch.setattr("core.identity.workspace_context.current_workspace_name", lambda: "SECRET-space")
    monkeypatch.setattr("core.services.prompt_owner_cache_epoch.owner_prompt_cache_epoch", lambda _: "e")
    monkeypatch.setattr("core.services.run_autonomy_context.current_run_id", lambda: "SECRET-run")
    monkeypatch.setattr(attention, "_frame_cache", {})
    monkeypatch.setattr(attention, "_frame_cache_at", 0.0)
    monkeypatch.setattr(conductor, "_FRAME_CACHE", {})
    return calls


def test_all_inputs_in_order_and_cache_paths_without_content(reads, capsys):
    expected = conductor.build_cognitive_frame_prompt_section()
    assert expected and len(reads) == 31
    baseline = reads[:]
    reads.clear()
    conductor._FRAME_CACHE.clear()
    assert not _records(capsys)
    def builder(**kwargs):
        with ThreadPoolExecutor(1) as pool:
            return _resolve(pool.submit(copy_context().run, attention._cognitive_frame_section))

    got = runtime.build_with_turn_cache(
        builder=builder, latest_message_id=0, provider="local", model="test",
        name="default", user_message="SECRET-question", session_id="SECRET-session",
        runtime_self_report_context=None, caller_phase="initial",
    )
    from core.services.chat_question_policy import filter_cognitive_frame
    assert got == filter_cognitive_frame(expected)
    assert reads == baseline
    frame, wait = _records(capsys)
    assert frame["build"] == wait["build"]
    assert frame["phase"] == "initial" and frame["mode"] == "full"
    assert frame["run_hash"] == hashlib.sha256(b"SECRET-run").hexdigest()[:16]
    assert frame["outer"] == "miss" and frame["inner"] == ["miss"]
    assert frame["lock_ms"] >= 0 and frame["wall_ms"] >= 0 and frame["cpu_ms"] >= 0
    assert wait["wait_ms"] >= 0 and wait["result"] == "ready"
    assert "SECRET" not in str([frame, wait])
    assert [row[0] for row in frame["calls"]] == [name for name, _ in reads]
    assert len(set(row[0] for row in frame["calls"])) == 31
    assert all(wall >= 0 and cpu >= 0 for _, wall, cpu in frame["calls"])
    with timing.assembly("post_tool"):
        assert attention._cognitive_frame_section() == got
        attention._frame_cache.clear()
        assert attention._cognitive_frame_section() == got
        attention._micro_cognitive_frame_section()
    outer, inner, micro = _records(capsys)
    assert outer["outer"] == "hit" and outer["inner"] == []
    assert inner["outer"] == "miss" and inner["inner"] == ["hit"]
    assert micro["mode"] == "micro" and micro["inner"] == ["hit"]
    assert all(not row["calls"] and row["phase"] == "post_tool" for row in (outer, inner, micro))
    assert reads == baseline
    attention._cognitive_frame_section()
    assert not _records(capsys)


def test_epoch_retry_and_actual_clock_units(reads, capsys, monkeypatch):
    epochs = iter(["a", "b", "b", "b", "b"])
    monkeypatch.setattr("core.services.prompt_owner_cache_epoch.owner_prompt_cache_epoch", lambda _: next(epochs))
    from itertools import count
    tick = count()
    monkeypatch.setattr(timing, "_clock", lambda: (n := next(tick) * 2_500_000, n // 5))
    with timing.assembly("initial"):
        attention._micro_cognitive_frame_section()
    frame, = _records(capsys)
    assert frame["inner"] == ["miss", "miss"]
    assert len(frame["calls"]) == len(reads) == 62
    assert all((wall, cpu) == (2.5, 0.5) for _, wall, cpu in frame["calls"])


def test_timeout_late_result_isolation_and_failure(reads, capsys, monkeypatch):
    monkeypatch.setattr("core.services.central_core.central", lambda: None)
    with timing.assembly("initial"):
        late = copy_context()
        assert _resolve(Future(), timeout=0) == "fallback"
    with timing.assembly("SECRET-phase"):
        done = Future()
        done.set_exception(ValueError("SECRET-error"))
        with pytest.raises(ValueError):
            _resolve(done)
        late.run(attention._micro_cognitive_frame_section)
        with pytest.raises(ValueError):
            _resolve(done, name="other")
    timeout, error, worker = _records(capsys)
    assert timeout["result"] == "timeout" and error["result"] == "error"
    assert timeout["build"] == worker["build"] != error["build"]
    assert "SECRET" not in str([timeout, error, worker])


def test_telemetry_failure_does_not_change_results(reads, capsys, monkeypatch):
    def broken(*args, **kwargs):
        raise OSError("unavailable")
    monkeypatch.setattr(timing, "print", broken, raising=False)
    with timing.assembly("initial"):
        first = attention._cognitive_frame_section()
        assert first
        done = Future()
        done.set_result(first)
        assert _resolve(done) is first
    assert len(reads) == 31 and not _records(capsys)


def test_concurrent_builds_distinguish_lock_wait_from_input_reads(reads, capsys, monkeypatch):
    from threading import Barrier, Lock
    barrier = Barrier(2, timeout=5)

    class ContendedLock:
        lock = Lock()

        def __enter__(self):
            barrier.wait()
            self.lock.acquire()

        def __exit__(self, *exc):
            self.lock.release()

    monkeypatch.setattr(attention, "_frame_cache_lock", ContendedLock())
    with ThreadPoolExecutor(2) as pool:
        futures = []
        for phase in ("initial", "post_tool"):
            with timing.assembly(phase):
                futures.append(pool.submit(copy_context().run, attention._cognitive_frame_section))
        assert futures[0].result() == futures[1].result()
    frames = _records(capsys)
    assert len({f["build"] for f in frames}) == 2
    assert {f["phase"] for f in frames} == {"initial", "post_tool"}
    by_cache = {f["outer"]: f for f in frames}
    assert by_cache["hit_after_lock"]["calls"] == []
    assert by_cache["hit_after_lock"]["lock_ms"] >= 0
    assert len(by_cache["miss"]["calls"]) == len(reads) == 31
