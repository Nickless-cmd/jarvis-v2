"""Exercise the actual cheap-lane choice and its records in a frame worker."""
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
import json
from unittest.mock import Mock

import pytest

from core.runtime.db import connect
from core.services import cheap_provider_runtime_selection as selection
from core.services import frame_timing as frame
from core.services import non_visible_lane_execution as lane
from core.services import runtime_self_knowledge as knowledge


def _records(capsys):
    lines = capsys.readouterr().err.splitlines()

    def read(prefix):
        return [json.loads(s[len(prefix):]) for s in lines if s.startswith(prefix)]

    return read("prompt-frame-timing "), read("prompt-self-knowledge-timing "), read("prompt-cheap-lane-timing ")


@pytest.fixture
def pool(isolated_runtime, monkeypatch):
    from core.services import central_route

    registry = Mock(return_value={
        "providers": [{"provider": "SECRET", "auth_profile": "PRIVATE"}],
        "models": [{"provider": "SECRET", "model": name, "lane": "cheap"}
                   for name in ("MODEL-A", "MODEL-B")],
    })
    monkeypatch.setattr(selection, "load_provider_router_registry", registry)
    monkeypatch.setattr(selection, "CHEAP_PROVIDER_DEFAULTS", {})
    monkeypatch.setattr(selection, "provider_auth_ready", lambda **kw: True)
    monkeypatch.setattr(selection, "provider_runtime_defaults", lambda p: {"priority": 1})
    monkeypatch.setattr(selection, "_central_route_live", lambda: True)
    monkeypatch.setattr(selection, "_central_route_shadow", lambda: True)
    monkeypatch.setattr(selection, "_flag_multiprofile", lambda: False)
    monkeypatch.setattr(selection, "_flag_profile_roundrobin", lambda: False)
    monkeypatch.setattr(central_route, "_flag_cheap_provider_spread", lambda: False)
    monkeypatch.setattr(selection, "_record_route_divergence", lambda *args: None)
    return registry


def _map():
    return frame.timed("self_knowledge", knowledge.build_runtime_self_knowledge_map)


def _assert_link(parent, detail):
    for k in ("build", "phase", "run_hash", "call_index"):
        assert parent[k] == detail[k]
    row = parent["groups"][detail["group_index"]]["reads"][detail["read_index"]]
    assert row == ["cheap_lane_can_execute", detail["wall_ms"], detail["cpu_ms"], detail["ok"]]
    assert not any(word in json.dumps(detail) for word in ("SECRET", "PRIVATE", "MODEL-", "message"))
    assert len(json.dumps(detail, separators=(",", ":"))) < 4000
    assert len({r[0] for r in detail["steps"]}) == len(detail["steps"])
    for name, calls, wall, cpu, own_wall, own_cpu, maximum, failures in detail["steps"]:
        assert 0 < calls and 0 <= failures <= calls
        assert 0 <= maximum <= wall and 0 <= own_wall <= wall and 0 <= own_cpu <= cpu
    assert sum(r[4] for r in detail["steps"]) <= detail["wall_ms"] + .05
    assert sum(r[5] for r in detail["steps"]) <= detail["cpu_ms"] + .05


def test_real_choices_cold_and_warm_count_calls_once_and_keep_parent_shape(pool, capsys, monkeypatch):
    monkeypatch.setattr(selection, "_QUOTA_SNAPSHOT_TTL_SECONDS", 60)
    with frame.assembly("initial"), frame.worker("full"):
        frame.timed("other", lambda: 1)
        first = _map()
        second = _map()
    frames, parents, details = _records(capsys)
    assert len(frames) == 1 and len(parents) == len(details) == 2
    assert pool.call_count == 6
    assert first["active_capabilities"] == second["active_capabilities"]
    assert any(v["id"] == "internal-fallback-lane" for v in first["active_capabilities"]["items"])
    for i, (parent, detail) in enumerate(zip(parents, details), start=1):
        _assert_link(parent, detail)
        assert frames[0]["calls"][i][0] == "self_knowledge" and detail["call_index"] == i
        assert len(parent["groups"]) == 6 and sum(len(g["reads"]) for g in parent["groups"]) == 25
        assert detail["ok"] is True
        assert detail["counts"]["candidates"] == detail["counts"]["eligible"] == 2
        steps = {step[0]: step[1] for step in detail["steps"]}
        for k in ("lane_import", "select_target", "filter", "runtime_states", "evaluate", "rank",
                  "shadow", "live", "shadow_route", "live_route", "target_ready"):
            assert steps[k] == 1
        for k in ("candidates", "registry", "auth_ready", "sort_states", "sort_candidates"):
            assert steps[k] == 3
        assert steps["quota"] == steps["quota_read"] == 3
        assert steps["adaptive"] == 2
        misses = 2 if i == 1 else 0
        assert detail["counts"].get("quota_miss", 0) == misses
        assert detail["counts"]["quota_hit"] == 3 - misses
        for k in ("quota_state", "quota_metadata", "account_block", "count_minute", "count_day",
                  "quota_write", "quota_upsert", "quota_commit"):
            assert steps.get(k, 0) == misses
    with connect() as db:
        db.execute("UPDATE shared_cache SET expires_at=1 WHERE cache_key GLOB 'cheap_lane:quota:*'")
    with frame.assembly("post_tool"), frame.worker("full"):
        _map()
    detail, = _records(capsys)[2]
    assert detail["counts"]["quota_expired"] == 2 and detail["counts"]["quota_miss"] == 2
    assert detail["phase"] == "post_tool"


def test_warm_frame_other_callers_and_no_auth(pool, capsys, monkeypatch):
    assert lane.cheap_lane_can_execute() is True
    with frame.assembly("initial"), frame.worker("full"):
        frame.outer("hit")
    assert _records(capsys)[2] == []
    monkeypatch.setattr(selection, "provider_auth_ready", lambda **kw: False)
    with frame.assembly("initial"), frame.worker("full"):
        result = _map()
    assert not any(v["id"] == "internal-fallback-lane" for v in result["active_capabilities"]["items"])
    detail, = _records(capsys)[2]
    assert detail["counts"]["no_auth"] == 2 and detail["ok"]
    assert not {"live", "shadow", "quota"} & {row[0] for row in detail["steps"]}


def test_one_schema_check_per_live_selection_unchanged_quota_reads(pool):
    # Migrate the fixture's invocation table before measuring a stable schema.
    # The first quota read would otherwise add columns and invalidate the proof.
    selection.count_cheap_provider_invocations(provider="SECRET", since="2000-01-01")
    seen = []
    with connect() as db:
        db.set_trace_callback(seen.append)
        try:
            for expected_writes in (2, 0):
                seen.clear()
                assert lane.cheap_lane_can_execute()
                sql = [" ".join(s.lower().split()) for s in seen]
                assert sum("select value_json, expires_at from shared_cache" in q for q in sql) == 3
                assert sum(q.startswith("insert into shared_cache") for q in sql) == expected_writes
                assert sum("create table if not exists shared_cache" in q for q in sql) == 1
                assert sum("create index if not exists idx_shared_cache_expires" in q for q in sql) == 1
        finally:
            db.set_trace_callback(None)


def test_late_workers_errors_and_non_frame_routes_are_isolated(pool, capsys, monkeypatch):
    failed = Mock(side_effect=RuntimeError("SECRET-exception"))
    monkeypatch.setattr(selection, "load_provider_router_registry", failed)

    def read():
        with frame.knowledge_step("active_capabilities", group=True):
            with frame.knowledge_step("cheap_lane_can_execute"):
                return lane.cheap_lane_can_execute()

    def build():
        with frame.worker("full"), pytest.raises(RuntimeError, match="SECRET-exception"):
            frame.timed("self_knowledge", read)

    with frame.assembly("initial"):
        late = copy_context()
    with frame.assembly("post_tool"), ThreadPoolExecutor(1) as executor:
        executor.submit(late.run, build).result()
        build()
    frames, parents, details = _records(capsys)
    assert len(frames) == len(parents) == len(details) == 2
    assert [r["phase"] for r in details] == ["initial", "post_tool"]
    assert frames[0]["build"] != frames[1]["build"]
    for parent, detail in zip(parents, details):
        _assert_link(parent, detail)
        assert not detail["ok"]
        assert any(row[0] == "registry" and row[-1] == 1 for row in detail["steps"])
    with pytest.raises(RuntimeError, match="SECRET-exception"):
        read()
    assert failed.call_count == 3 and _records(capsys) == ([], [], [])


def test_offsets_capture_actual_wait_overlap_on_the_same_clock(capsys, monkeypatch):
    from concurrent.futures import Future

    ticks = iter(range(0, 100, 2))
    monkeypatch.setattr(frame, "_clock", lambda: (next(ticks) * 1_000_000, 0))

    def read():
        with frame.knowledge_step("active_capabilities", group=True):
            with frame.knowledge_step("cheap_lane_can_execute"):
                return True

    with frame.assembly("initial"):
        with frame.worker("full"):
            result = frame.timed("self_knowledge", read)
        done = Future()
        done.set_result(result)
        assert frame.wait_for_frame(done, timeout=1) is True
    (worker, wait), _, (lane_record,) = _records(capsys)
    assert worker["start_ms"] == 2 and worker["end_ms"] == 16
    assert (lane_record["start_ms"], lane_record["end_ms"]) == (8, 10)
    assert (wait["start_ms"], wait["end_ms"]) == (18, 20)
    assert wait["wait_ms"] == 2 and lane_record["wall_ms"] == 2
    assert worker["build"] == wait["build"] == lane_record["build"]


def test_nested_totals_no_double_count_and_time_source_failure(monkeypatch):
    from core.services import cheap_lane_timing as probe

    times = iter((0, 1, 4, 5, 6, 9))
    monkeypatch.setattr(probe, "time", Mock(
        perf_counter_ns=lambda: next(times) * 1_000_000, thread_time_ns=lambda: 0,
    ))
    token = probe.begin()
    try:
        with probe.span("parent"):
            assert probe.call("child", lambda: True)
            assert probe.call("child", lambda: True)
    finally:
        rows = probe.finish(token).rows()
    assert rows == [["child", 2, 4, 0, 4, 0, 3, 0], ["parent", 1, 9, 0, 5, 0, 9, 0]]
    # The exhausted fake clock raises. The actual calls must still run once.
    token = probe.begin()
    fn = Mock(return_value=4)
    try:
        assert probe.call("child", fn) == 4
    finally:
        sample = probe.finish(token)
    fn.assert_called_once_with()
    assert sample.counts == {"clock_errors": 1}


def test_broken_diagnostic_export_still_returns_the_original_result(pool, monkeypatch):
    from core.services import cheap_lane_timing as probe

    monkeypatch.setattr(probe._Sample, "rows", Mock(side_effect=OSError("unavailable")))
    with frame.assembly("initial"), frame.worker("full"):
        result = _map()
    assert any(v["id"] == "internal-fallback-lane" for v in result["active_capabilities"]["items"])
