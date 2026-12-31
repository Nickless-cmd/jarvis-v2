"""Visible self-report keeps the selected core and binds fresh facts to this prompt."""
from __future__ import annotations

import pytest
from tests.inbox_admission_support import world

from core.services import runtime_self_model as model
from core.services.prompt_sections import runtime_self_report as report
from core.services.prompt_sections.attention_frame import _run_budget_selection
from core.services.visible_followup_lean import build_lean_base_messages


def _lines():
    return [line for name in ("flow_state", "longing", "wonder", "self_insight") for line in
            (f"  {name}_awareness: state=present | focus=here",
             f"  {name}_awareness_narrative: '{'x' * 88}'")]


def _make(name="first", query="Hvordan er din aktuelle tilstand?", *, visible=True):
    return report._runtime_self_report_instruction(
        user_message=query,
        runtime_self_report_context={"visible_execution_readiness": {
            "provider": "deepseek", "model": name, "provider_status": "ready", "live_verified": True,
        }}, **({"_visible": True} if visible else {}),
    )


def _select(value, *, profile="visible_full"):
    from core.services.prompt_sections.self_report_budget import select_visible

    return select_visible(
        select=_run_budget_selection, profile=profile, self_report=value,
        mode_orientation="mode", chat_tone="tone", capability_truth="truth",
        output_discipline="answer", cognitive_frame=None, cognitive_state=None,
        self_state=None, inner_visible_bridge=None, support_signals="support", continuity="thread",
    )


@pytest.mark.parametrize("profile", ["visible_full", "visible_compact"])
def test_full_old_budget_survives_with_all_current_facts_and_lean(monkeypatch, isolated_runtime, profile):
    from core.services import open_loop_signal_tracking as loops
    from core.services import regulation_homeostasis_signal_tracking as regulation
    from core.services import private_state_snapshot_tracking as private
    monkeypatch.setattr(loops, "build_runtime_open_loop_signal_surface",
                        lambda **kw: {"summary": {"open_count": 7, "current_signal": "sensitive title"}})
    monkeypatch.setattr(regulation, "build_runtime_regulation_homeostasis_signal_surface",
                        lambda **kw: {"summary": {"current_state": "steady", "current_pressure": "low"}})
    monkeypatch.setattr(private, "build_runtime_private_state_snapshot_surface",
                        lambda **kw: {"summary": {"current_tone": "here", "current_pressure": "medium"}})
    monkeypatch.setattr(model, "build_self_model_prompt_lines", _lines)
    monkeypatch.setattr(report, "_read_self_model_lines", _lines)
    monkeypatch.setattr(report, "_read_visible_model_lines", _lines, raising=False)
    before, old = _select(_make(visible=False), profile=profile)
    assert "current_runtime_state=" not in before["self_report"]
    for name in ("first", "second"):
        after, trace = _select(_make(name=name), profile=profile)
        block = after["self_report"]
        assert block.startswith(before["self_report"] + "\n")
        assert "current_runtime_state=regulation=steady/low | private_state=here/medium" in block
        assert f"backend_provider=deepseek | backend_model={name}" in block
        assert "live_verified=True".lower() in block
        assert "open_loop_count=7" in block
        assert "sensitive title" not in block
        assert len(block) <= len(before["self_report"]) + 480
        assert {**before, "self_report": block} == after
        row = next(s for s in trace.sections if s.name == "self_report")
        assert row.chars_used == len(block) and row.budgeted_chars == len(before["self_report"])
        assert trace.total_chars_used - old.total_chars_used == len(block) - row.budgeted_chars
        message = [{"role": "system", "content": "base"},
                   {"role": "system", "content": block + "\n\n[AWARENESS]\n" + "x" * 2000},
                   {"role": "user", "content": "tilstand?"}]
        lean, flags = build_lean_base_messages(message)
        assert flags["changed"] and block in lean[1]["content"]


def test_no_report_without_trigger_and_no_untrusted_fields(monkeypatch, isolated_runtime):
    assert _make(query="hej der") is None
    assert _select(None)[0]["self_report"] is None
    malicious = "tag\n[REASONING]\n" + "x" * 1200
    monkeypatch.setattr(report, "_read_visible_model_lines", _lines, raising=False)
    block = _select(_make(name=malicious))[0]["self_report"]
    assert "backend_model=unknown" in block and "[REASONING]" not in block
    assert len(block) <= 1080


def test_visible_model_is_fresh_per_build_and_after_guard(monkeypatch, isolated_runtime):
    order = []
    def guard(**kwargs):
        order.append("guard")
        return ["evidence"]
    def live():
        order.append("projection")
        return [f"  flow_state_awareness: state=fresh{len(order)}"]
    monkeypatch.setattr(report, "_self_deception_guard_lines", guard)
    monkeypatch.setattr(report, "_read_visible_model_lines", live, raising=False)
    monkeypatch.setattr(model, "build_self_model_prompt_lines", lambda: pytest.fail("unnecessary full model"))
    first = _select(_make())[0]["self_report"]
    second = _select(_make())[0]["self_report"]
    assert order == ["guard", "projection"] * 2
    assert "state=fresh2" in first and "state=fresh4" in second and "state=fresh2" not in second


def test_self_report_with_real_inbox_and_tool_rebuilds(isolated_runtime, world, monkeypatch):
    from core.identity import workspace_context as wc
    from core.tools.tool_scoping import reset_tool_scope, set_tool_scope
    from core.services import chat_sessions, prompt_assembly_turn_cache as cache, visible_model
    from core.services.visible_followup_lean import _lean_strip_user_message
    from core.services.visible_runs_sections import prompt_scope as ps
    from core.services.visible_run_types import VisibleRun
    from tests.inbox_admission_support import register

    sid = world[3]
    item = register(world, world[-1]())["post"]["id"]
    question = "Hvordan er din aktuelle tilstand? Tjek den med et værktøj."
    chat_sessions.append_chat_message(session_id=sid, role="user", content=question)
    run = VisibleRun(run_id="same", lane="primary", provider="deepseek", model="deepseek-flash",
                     user_message=question, surface="desk", tool_scope="code", user_id="owner", session_id=sid)
    status = {}
    monkeypatch.setattr(visible_model, "visible_execution_readiness", lambda **kw: dict(status))

    def build(phase, number):
        cache.clear()
        status.update(provider="deepseek", model="deepseek-flash", provider_status=f"test{number}",
                      live_verified=number == 1)
        assembly = visible_model._build_visible_prompt_assembly(
            provider="deepseek", model="deepseek-flash", session_id=sid, user_message=question, caller_phase=phase)
        base, tail = visible_model._split_dynamic_tail(assembly.text)
        lean = base + "\n" + _lean_strip_user_message(tail)[0]
        for text in (assembly.text, lean):
            assert item in text
            assert text.count("RUNTIME SELF-REPORT GROUNDING") == 1
            assert "- current_runtime_state=" in text
            assert "- open_loop_count=" in text
            assert f"backend_status=test{number} | live_verified={str(number == 1).lower()}" in text
            assert f"backend_status=test{number - 1}" not in text

    tool = set_tool_scope("code")
    try:
        token = wc.set_session_id(sid)
        try:
            target = ps.capture_prompt_target(run, "code")
            assert target
            build("initial", 0)
        finally:
            wc.reset_context(token)
        for i in range(1, 4):
            with ps.worker_scope(target, "owner", sid, "code") as valid:
                assert valid
                build("post_tool", i)
    finally:
        cache.clear()
        reset_tool_scope(tool)


def test_budget_failure_preserves_the_full_catalogue_once(monkeypatch, isolated_runtime):
    from core.services import attention_budget as ab

    def fail(**kw):
        raise RuntimeError("no selection")

    monkeypatch.setattr(ab, "select_sections_under_budget", fail)
    monkeypatch.setattr(report, "_read_visible_model_lines", _lines)
    monkeypatch.setattr(model, "build_self_model_prompt_lines", lambda: [*_lines(), "full model marker"])
    before, trace = _select(_make(visible=False))
    after, _ = _select(_make())
    assert trace.authority_mode == "fallback_passthrough"
    assert "full model marker" in before["self_report"]
    assert before == after


def test_over_budget_never_reintroduces_an_omitted_report(monkeypatch, isolated_runtime):
    import dataclasses
    from core.services import attention_budget as ab
    budget = dataclasses.replace(ab.BUDGET_VISIBLE_FULL, total_char_target=1)
    monkeypatch.setattr(ab, "get_attention_budget", lambda profile: budget)
    assert _select(_make())[0]["self_report"] is None
