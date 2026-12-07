"""The research harness must measure, not merely run: each test fails if the behaviour it names is disabled."""
from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from scripts.ptx_research.baseline import rounds_by_run, summarise
from scripts.ptx_research.design import ARMS, PROMPTS, SCENARIOS, RunRecord
from scripts.ptx_research.executor import MAX_OPS, Op, run_plan
from scripts.ptx_research.fixtures import FakeTool, default_registry


def test_design_covers_six_arms_four_prompts_twelve_scenarios():
    assert sorted(ARMS) == ["A", "B", "C", "D", "E", "M"]
    assert sorted(PROMPTS) == ["P0", "P1", "P2", "P3"]
    assert [s.id for s in SCENARIOS] == list(range(1, 13))
    # Negative controls exist: batching is the wrong strategy for some scenarios.
    assert sum(1 for s in SCENARIOS if not s.batchable) >= 5
    # P0 must not recommend a mechanism.
    assert "batch" not in PROMPTS["P0"].lower() and "program" not in PROMPTS["P0"].lower()


def test_independent_ops_run_in_one_wave_and_dependents_in_the_next():
    reg = default_registry()
    res = run_plan([Op("a", "central_cost"), Op("b", "central_runs"),
                    Op("c", "read_file", after=("a", "b"))], reg)
    assert res.waves == 2
    assert [c["tool"] for c in reg.calls] == ["central_cost", "central_runs", "read_file"]
    assert not res.skipped


def test_condition_skips_the_follow_up_when_the_first_step_found_nothing():
    reg = default_registry(central_runs=FakeTool("central_runs", rows=0))
    # when "runs failed" is false -> the investigation op must not execute at all.
    res = run_plan([Op("runs", "central_runs"), Op("dig", "read_file", after=("runs",), when="runs.failed")], reg)
    assert res.skipped == {"dig": "condition_false:runs.failed"}
    assert [c["tool"] for c in reg.calls] == ["central_runs"]


def test_partial_failure_retry_does_not_repeat_successes():
    reg = default_registry(central_runs=FakeTool("central_runs", fail_first=1))
    plan = [Op("c", "central_cost"), Op("r", "central_runs"), Op("p", "central_providers")]
    first = run_plan(plan, reg)
    assert first.results["r"]["status"] == "error"
    ok = {k: v for k, v in first.results.items() if v["status"] == "ok"}
    before = len(reg.calls)
    retry = run_plan(plan, reg, cached=ok)
    assert [c["tool"] for c in reg.calls[before:]] == ["central_runs"]  # only the failed op ran again
    assert all(v["status"] == "ok" for v in retry.results.values())


def test_approval_and_mutation_are_never_bypassed():
    reg = default_registry()
    res = run_plan([Op("r", "restart_self"), Op("w", "write_file")], reg)
    assert res.results["r"] == {"status": "approval_needed"}
    assert res.results["w"] == {"status": "error", "error": "mutation_not_allowed"}
    # restart_self reached the registry (and was refused there); write_file never did.
    assert [c["tool"] for c in reg.calls] == ["restart_self"]
    assert run_plan([Op("w", "write_file")], default_registry(), allow_mutation=True).results["w"]["status"] == "ok"


def test_fanout_and_cycles_are_bounded():
    with pytest.raises(ValueError, match="limit"):
        run_plan([Op(f"o{i}", "runtime_status") for i in range(MAX_OPS + 1)], default_registry())
    with pytest.raises(ValueError, match="cycle"):
        run_plan([Op("a", "runtime_status", after=("b",)), Op("b", "runtime_status", after=("a",))], default_registry())
    with pytest.raises(ValueError, match="unknown op"):
        run_plan([Op("a", "runtime_status", after=("zz",))], default_registry())


def test_selective_delivery_keeps_raw_data_out_of_the_model_context():
    reg = default_registry()
    summary = run_plan([Op("d", "big_dataset")], reg)
    full = run_plan([Op("d", "big_dataset", deliver="full")], default_registry())
    none = run_plan([Op("d", "big_dataset", deliver="none")], default_registry())
    assert summary.raw_bytes == full.raw_bytes > 100_000
    assert none.context_bytes == 0
    assert summary.context_bytes < full.context_bytes / 100


def test_completeness_counts_required_tools_only():
    sc = SCENARIOS[0]
    rec = RunRecord(arm="A", prompt="P0", scenario=1, touched=("central_cost", "central_runs", "extra"))
    assert rec.completeness(sc) == 0.5
    assert RunRecord(arm="A", prompt="P0", scenario=10).completeness(SCENARIOS[9]) == 0.0


def _bus(tmp_path, rounds: list[list[str]]):
    db = tmp_path / "j.db"
    base = datetime.now(UTC).replace(microsecond=0) - timedelta(minutes=30)
    fmt = lambda s: (base + timedelta(seconds=s)).strftime("%Y-%m-%dT%H:%M:%S")  # noqa: E731
    with sqlite3.connect(db) as c:
        c.execute("create table events (kind text, created_at text, payload_json text)")
        for n, tools in enumerate(rounds, 1):
            c.execute("insert into events values (?,?,?)", ("runtime.agentic_round_start", fmt(n * 10),
                      json.dumps({"run_id": "r", "round": n})))
            for k, t in enumerate(tools):
                c.execute("insert into events values (?,?,?)", ("tool.completed", fmt(n * 10 + 1 + k),
                          json.dumps({"run_id": "r", "tool": t})))
    return db


def test_baseline_separates_model_batching_from_runtime_parallelism(tmp_path):
    # Two multi-call rounds: reads only (parallel-eligible) and one containing bash (not eligible).
    db = _bus(tmp_path, [["read_file", "search"], ["bash", "read_file"], ["bash"], []])
    s = summarise(rounds_by_run(db, 1))
    assert s["rounds_2plus"] == 2
    assert s["rounds_2plus_parallel_eligible"] == 1
    assert s["blockers"] == [("bash", 1)]
    assert s["size_histogram"] == {0: 1, 1: 1, 2: 2}


def test_summary_delivery_works_on_any_row_shape():
    """Regression: the first summariser required a field named `v` and crashed on real data (S1 arm D)."""
    from scripts.ptx_research.executor import _summarise
    rows = [{"provider": "a", "usd": 4.5, "calls": 3, "ok": True}, {"provider": "b", "usd": 1.0, "calls": 7, "ok": False}]
    s = _summarise({"status": "ok", "data": rows})
    assert s == {"status": "ok", "rows": 2, "columns": ["provider", "usd", "calls", "ok"],
                 "numeric": {"usd": {"min": 1.0, "max": 4.5, "sum": 5.5}, "calls": {"min": 3, "max": 7, "sum": 10}}}
    assert _summarise({"status": "ok", "data": {"state": "ok"}}) == {"status": "ok", "value": {"state": "ok"}}
    assert _summarise({"status": "error", "error": "x"}) == {"status": "error", "error": "x"}
    assert _summarise({"status": "ok", "data": []})["rows"] == 0
