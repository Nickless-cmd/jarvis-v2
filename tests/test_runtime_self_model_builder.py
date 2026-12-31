"""Cross-check Centralen's live view against the complete self-model."""
from __future__ import annotations

import pytest

from core.services import runtime_self_model as model, runtime_self_model_builder as builder
from core.services.prompt_sections import runtime_self_report as report


def _report():
    return report._runtime_self_report_instruction(
        user_message="Hvordan er din aktuelle tilstand?",
        runtime_self_report_context={},
        _visible=True,
    )


def test_all_rendered_states_and_old_prompt_prefix_equal(monkeypatch, isolated_runtime):
    from core.services.prompt_sections import central_self_report as central
    from core.services.attention_budget import get_attention_budget, apply_section_budget
    # Exercise every active family, including its narrative, with a single
    # frozen source. Reordering or losing one changes the old budget decision.
    actual = model.build_runtime_self_model()
    specs = [("flow_state", "flow_state"), ("wonder", "wonder_state"),
             ("longing", "longing_state"), ("relation_continuity_self", "relation_continuity_state"),
             ("self_insight", "insight_state"), ("dream_identity_carry", "dream_identity_carry_state")]
    monkeypatch.setattr(model, "build_runtime_self_model", lambda: actual)
    monkeypatch.setattr(builder, "build_awareness_fields", lambda: actual)
    for count in range(7):
        for i, (name, field) in enumerate(specs):
            actual[name + "_awareness"] = ({field: "active", "narrative": "narrative-" + name}
                                            if i < count else {})
        old_lines = report._active_core_state_lines(model.build_self_model_prompt_lines())
        live_lines = report._active_core_state_lines(central.visible_lines())
        assert live_lines == old_lines
        assert len(live_lines) == count * 2
        old = report._runtime_self_report_instruction(
            user_message="Hvordan er din aktuelle tilstand?", runtime_self_report_context={})
        now = _report().text
        for profile in ("visible_compact", "visible_full"):
            def selected(value):
                return apply_section_budget(name="self_report", content=value,
                                            budget=get_attention_budget(profile).self_report)[0]
            assert selected(now) == selected(old)
        if count:
            assert "narrative-flow_state" in now
