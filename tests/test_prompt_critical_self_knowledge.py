from __future__ import annotations

import logging

import pytest


CRITICAL_MARKERS = (
    "CONSENT-CRITICAL",
    "DESPERATION-CRITICAL",
    "MEMORY-WRITE-CRITICAL",
    "PROMPT-MUTATION-CRITICAL",
    "INFRA-WEATHER-CRITICAL",
    "SHADOW-FEEDBACK-CRITICAL",
    "SUSTAINED-ATTENTION-CRITICAL",
)


def _activate_all_critical_producers(monkeypatch) -> None:
    from core.services import consent_registry, runtime_self_model, shadow_scan_daemon

    monkeypatch.setattr(consent_registry, "build_consent_prompt_section", lambda: CRITICAL_MARKERS[0])
    monkeypatch.setattr(runtime_self_model, "build_desperation_awareness_prompt_section", lambda: CRITICAL_MARKERS[1])
    monkeypatch.setattr(runtime_self_model, "build_memory_write_policy_prompt_section", lambda: CRITICAL_MARKERS[2])
    monkeypatch.setattr(runtime_self_model, "build_prompt_mutation_loop_prompt_section", lambda: CRITICAL_MARKERS[3])
    monkeypatch.setattr(runtime_self_model, "build_infra_weather_prompt_section", lambda: CRITICAL_MARKERS[4])
    monkeypatch.setattr(shadow_scan_daemon, "build_shadow_feedback_section", lambda: CRITICAL_MARKERS[5])
    monkeypatch.setattr(runtime_self_model, "build_sustained_attention_prompt_section", lambda: CRITICAL_MARKERS[6])


def test_all_seven_critical_entries_render_first_and_partition(monkeypatch) -> None:
    from core.services import prompt_heartbeat_self_knowledge as heartbeat

    _activate_all_critical_producers(monkeypatch)
    section = heartbeat.build_heartbeat_self_knowledge_section()
    critical, ordinary = heartbeat.partition_heartbeat_self_knowledge_section(section)

    assert section is not None
    assert section.startswith("Critical runtime truths:\n")
    assert critical is not None
    for marker in CRITICAL_MARKERS:
        assert marker in critical
    assert ordinary is None or "Critical runtime truths:" not in ordinary


def test_all_seven_critical_entries_survive_tight_total_budget(monkeypatch) -> None:
    from core.services.attention_budget import (
        AttentionBudget,
        SectionBudget,
        select_sections_under_budget,
    )
    from core.services import prompt_heartbeat_self_knowledge as heartbeat

    _activate_all_critical_producers(monkeypatch)
    critical, ordinary = heartbeat.partition_heartbeat_self_knowledge_section(
        heartbeat.build_heartbeat_self_knowledge_section()
    )
    zero = SectionBudget(max_chars=0, max_items=0, priority=9)
    budget = AttentionBudget(
        profile="critical-pressure-test",
        total_char_target=20,
        cognitive_frame=zero,
        private_brain=zero,
        self_knowledge=SectionBudget(max_chars=5, priority=4),
        self_report=zero,
        support_signals=zero,
        inner_visible_bridge=zero,
        continuity=zero,
        liveness=zero,
        capability_truth=zero,
        critical_self_knowledge=SectionBudget(
            max_chars=10_000, max_items=20, must_include=True, priority=0
        ),
    )

    selected, trace = select_sections_under_budget(
        budget=budget,
        sections={"critical_self_knowledge": critical, "self_knowledge": ordinary},
    )

    sent = selected["critical_self_knowledge"]
    assert sent is not None
    for marker in CRITICAL_MARKERS:
        assert marker in sent
    assert trace.budget_overshoot is True


def test_critical_content_reaches_heartbeat_provider_dispatch(monkeypatch, isolated_runtime) -> None:
    from core.services import heartbeat_runtime, prompt_contract

    _activate_all_critical_producers(monkeypatch)
    assembly = prompt_contract.build_heartbeat_prompt_assembly(
        heartbeat_context={"allowed_capabilities": []}, name="default"
    )
    captured: dict[str, str] = {}

    def fake_openai(*, prompt, target):
        captured["prompt"] = prompt
        return {"text": "ok", "execution_status": "success"}

    monkeypatch.setattr(heartbeat_runtime, "_execute_openai_prompt", fake_openai)
    heartbeat_runtime._execute_heartbeat_model(
        prompt=assembly.text,
        target={"provider": "openai", "model": "test"},
        policy={},
        open_loops=[],
    )

    for marker in CRITICAL_MARKERS:
        assert marker in captured["prompt"]
    assert "critical runtime self-knowledge" in assembly.derived_inputs


def test_relational_warmth_without_user_context_is_logged_not_fallback(
    monkeypatch, caplog
) -> None:
    from core.runtime.workspace_paths import NoUserContextError
    from core.services import prompt_heartbeat_self_knowledge as heartbeat
    from core.services import runtime_self_model

    def no_owner():
        raise NoUserContextError("no autonomous user owner")

    monkeypatch.setattr(runtime_self_model, "build_relational_warmth_prompt_section", no_owner)
    with caplog.at_level(logging.INFO, logger=heartbeat.__name__):
        section = heartbeat.build_heartbeat_self_knowledge_section()

    assert section is not None
    assert "relational warmth omitted" in caplog.text.lower()
    assert "no autonomous user owner" in caplog.text
