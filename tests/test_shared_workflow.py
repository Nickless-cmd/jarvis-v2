"""Sektion D: den fælles chat+code arbejdsgangskontrakt i det cachebare præfiks."""
from __future__ import annotations

import inspect

from core.services.prompt_contract import (
    _build_visible_chat_prompt_assembly_impl,
    build_visible_stable_prefix,
)
from core.services.prompt_sections.shared_workflow import (
    CONTRACT_TEXT,
    shared_workflow_contract_enabled,
    shared_workflow_section,
)


def test_kill_switch_env_overrides_config(monkeypatch):
    monkeypatch.setenv("JARVIS_SHARED_WORKFLOW_CONTRACT", "0")
    assert shared_workflow_contract_enabled() is False
    assert shared_workflow_section() == ""
    monkeypatch.setenv("JARVIS_SHARED_WORKFLOW_CONTRACT", "1")
    assert shared_workflow_contract_enabled() is True
    assert shared_workflow_section() == CONTRACT_TEXT


def test_contract_covers_the_nine_principles():
    for n in range(1, 10):
        assert f"\n{n}. " in CONTRACT_TEXT
    assert "Fælles arbejdsgang (chat og code)" in CONTRACT_TEXT
    assert "Active Pursuit" in CONTRACT_TEXT


def test_section_is_byte_stable():
    assert shared_workflow_section() == shared_workflow_section()


def test_contract_carries_the_feedback_loop():
    """Feedback-loopen skal stå i kontrakten: indbakke, Nexus og svarpligt."""
    assert "## Feedback-loop" in CONTRACT_TEXT
    assert "`inbox`" in CONTRACT_TEXT
    assert "`nexus_post(handling='nye')`" in CONTRACT_TEXT
    assert "svar altid" in CONTRACT_TEXT


def test_contract_carries_defer_until_idle():
    """Genstart står i kontrakten: altid defer_until_idle, og den melder tilbage."""
    assert "defer_until_idle=true" in CONTRACT_TEXT
    assert "genstart" in CONTRACT_TEXT.lower()


def test_both_prefix_builders_place_it_after_standing_orders():
    for fn in (build_visible_stable_prefix, _build_visible_chat_prompt_assembly_impl):
        src = inspect.getsource(fn)
        assert "shared_workflow_section()" in src, fn.__name__
        # Indsættelsen hænger på USER.md-grenen → efter STANDING_ORDERS, før USER.
        assert 'if filename == "USER.md":' in src, fn.__name__
