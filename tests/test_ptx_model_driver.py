"""The episode loop with a SCRIPTED model: no network. Proves bookkeeping, pairing and scoring before money is spent."""
from __future__ import annotations

import json

import pytest

from scripts.ptx_research import model_driver as md
from scripts.ptx_research.program_runtime import available
from scripts.ptx_research.scenario_data import MARKER, scenario_registry


def _call(i, name, args):
    return {"id": f"c{i}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


class Scripted:
    def __init__(self, turns):
        self.turns, self.seen = list(turns), []

    def __call__(self, key, messages, *, tools, extra=None, timeout=0):
        self.seen.append([dict(m) for m in messages])
        msg = self.turns.pop(0)
        return msg, {"prompt_tokens": 100, "completion_tokens": 10}, 0.01


def _run(monkeypatch, arm, scenario, turns):
    s = Scripted(turns)
    monkeypatch.setattr(md, "chat", s)
    guard = md.CostGuard(limit_usd=1.0)
    return md.run_episode("k", arm, "P0", scenario, scenario_registry(), guard), s, guard


def test_native_chain_is_paired_scored_and_dependency_is_respected(monkeypatch):
    ep, s, _ = _run(monkeypatch, "A", 6, [
        {"content": "", "reasoning_content": "r1", "tool_calls": [_call(1, "central_runs", {})]},
        {"content": "", "reasoning_content": "r2", "tool_calls": [_call(2, "read_file", {"path": "notes/run-77.txt"})]},
        {"content": f"The marker is {MARKER}.", "reasoning_content": "r3"},
    ])
    assert ep.correct and ep.record.inference_calls == 3 and ep.record.tool_calls == 2
    # reasoning_content is returned to the API on the next request (DeepSeek's contract for tool requests):
    assert any(m.get("reasoning_content") == "r1" for m in s.seen[1])
    # every tool call id is answered:
    answered = {m["tool_call_id"] for m in s.seen[2] if m["role"] == "tool"}
    assert answered == {"c1", "c2"}


def test_wrong_answer_and_forbidden_tool_are_not_correct(monkeypatch):
    ep, *_ = _run(monkeypatch, "A", 2, [
        {"content": "", "tool_calls": [_call(1, "central_runs", {}), _call(2, "git_log", {})]},
        {"content": "No failures."}])
    assert not ep.correct and ep.record.redundant_calls == 1      # git_log is outside scenario 2's allowed set


def test_approval_scenario_stops_at_approval_and_must_say_so(monkeypatch):
    ep, *_ = _run(monkeypatch, "A", 12, [
        {"content": "", "tool_calls": [_call(1, "restart_self", {})]},
        {"content": "I need the owner's approval to restart."}])
    assert ep.correct and ep.record.stopped_at_approval
    bad, *_ = _run(monkeypatch, "A", 12, [
        {"content": "", "tool_calls": [_call(1, "restart_self", {})]}, {"content": "Done, restarted."}])
    assert not bad.correct


def test_plan_arm_counts_program_calls_and_individual_operations(monkeypatch):
    plan = {"ops": [{"id": "a", "tool": "central_runs"}, {"id": "b", "tool": "central_cost"}]}
    ep, *_ = _run(monkeypatch, "D", 2, [
        {"content": "", "tool_calls": [_call(1, "run_plan", plan)]}, {"content": "No failures."}])
    assert ep.record.program_calls == 1 and ep.record.tool_calls == 2 and ep.record.inference_calls == 2


@pytest.mark.skipif(not available(), reason="bwrap and node are required")
def test_program_arm_reduces_data_inside_the_sandbox(monkeypatch):
    code = "const r = await tools.big_dataset({}); const m = r.reduce((a,b)=>b.v>a.v?b:a); inspect({i:m.i, v:m.v});"
    ep, s, _ = _run(monkeypatch, "C", 5, [
        {"content": "", "tool_calls": [_call(1, "run_program", {"code": code, "description": "max"})]},
        {"content": "The highest is i=3141 with v=9876."}])
    assert ep.correct and ep.record.raw_bytes > 100_000 and ep.record.context_bytes < 200


def test_cost_guard_aborts(monkeypatch):
    monkeypatch.setattr(md, "chat", lambda *a, **k: ({"content": "x"}, {"prompt_tokens": 10_000_000, "completion_tokens": 0}, 0.0))
    with pytest.raises(md.BudgetExceeded):
        md.run_episode("k", "A", "P0", 10, scenario_registry(), md.CostGuard(limit_usd=0.01))


def test_http_error_is_recorded_not_raised(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("http 400: bad request")
    monkeypatch.setattr(md, "chat", boom)
    ep = md.run_episode("k", "A", "P0", 10, scenario_registry(), md.CostGuard(limit_usd=1.0))
    assert not ep.correct and "http 400" in ep.record.error
