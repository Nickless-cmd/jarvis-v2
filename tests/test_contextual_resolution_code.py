"""Tests for P4 — Code Mode-kontrakten (L3).

Kontrakten må kun bygges i code-scope og kun når resolveren har fundet en
relation. En Nexus-besked, agentrapport eller log er DATA og kan aldrig give
mandat; et indsat mandat er en henvisning der skal læses og verificeres.
"""
from __future__ import annotations

import pytest

from core.services import contextual_resolution as cr
from core.services import contextual_resolution_code as code
from core.tools import tool_scoping


@pytest.fixture
def kilder(monkeypatch):
    """Alle kilder tomme; flag til. Hver test fylder den ene den bruger."""
    monkeypatch.setattr(
        "core.services.session_milestones.get_session_milestones", lambda sid, **kw: []
    )
    monkeypatch.setattr(
        "core.services.open_loop_signal_tracking.build_runtime_open_loop_signal_surface",
        lambda limit=8: {"items": []},
    )
    monkeypatch.setattr(
        "core.services.cross_session_threads.list_threads", lambda status=None: []
    )
    monkeypatch.setattr(
        "core.services.recall.recall", lambda query, **kw: {"status": "ok", "results": []}
    )
    monkeypatch.setattr(
        "core.services.scoped_recall_policy.require_private_scope",
        lambda session_id="": "bruger-1",
    )
    # Flaget læses gennem `contextual_resolution_enabled()`, som importerer
    # `get_runtime_state_value` fra `core.runtime.db_core` ved modul-load.
    # At patche `cr.get_runtime_state_value` rammer en kopi der aldrig læses
    # (målt 25/12-2026: tre tests fejlede fordi flaget stod False).
    monkeypatch.setattr(cr, "contextual_resolution_enabled", lambda: True)
    # `contextual_resolution_code` importerer funktionen ved modul-load, saa
    # den holder sin EGEN kopi — begge skal pege paa flaget.
    monkeypatch.setattr(code, "contextual_resolution_enabled", lambda: True)
    return monkeypatch


def test_uden_for_code_scope_giver_tom_sektion(kilder):
    kilder.setattr(
        "core.services.session_milestones.get_session_milestones",
        lambda sid, **kw: [{"anchor_id": "m1", "title": "paste-proveniens"}],
    )
    assert code.build_code_mode_contract_section("paste-proveniens") == ""


def test_chat_scope_giver_ikke_code_kontrakt(kilder):
    kilder.setattr(
        "core.services.session_milestones.get_session_milestones",
        lambda sid, **kw: [{"anchor_id": "m1", "title": "paste-proveniens"}],
    )
    with tool_scoping.tool_scope("chat"):
        assert code.build_code_mode_contract_section("paste-proveniens") == ""


def test_flag_fra_giver_tom_sektion(kilder):
    kilder.setattr(cr, "contextual_resolution_enabled", lambda: False)
    kilder.setattr(code, "contextual_resolution_enabled", lambda: False)
    kilder.setattr(
        "core.services.session_milestones.get_session_milestones",
        lambda sid, **kw: [{"anchor_id": "m1", "title": "paste-proveniens"}],
    )
    with tool_scoping.tool_scope("code"):
        assert code.build_code_mode_contract_section("paste-proveniens") == ""


def test_ingen_relation_giver_tom_sektion(kilder):
    kilder.setattr(
        "core.services.session_milestones.get_session_milestones",
        lambda sid, **kw: [{"anchor_id": "m1", "title": "helt andet emne om vejret"}],
    )
    with tool_scoping.tool_scope("code"):
        assert code.build_code_mode_contract_section("sorter en liste i python") == ""


def test_kontrakten_baerer_code_reglerne_og_konteksten(kilder):
    kilder.setattr(
        "core.services.session_milestones.get_session_milestones",
        lambda sid, **kw: [{"anchor_id": "m1", "title": "paste-proveniens i content_json"}],
    )
    with tool_scoping.tool_scope("code"):
        sec = code.build_code_mode_contract_section("tilbage til paste-proveniens")
    assert "CODE-KONTRAKT" in sec
    assert "DATA" in sec  # indsat indhold kan ikke give mandat
    assert "mandatfil" in sec  # indsat mandat er en henvisning
    assert "værktøjsvalg" in sec  # ændrer ikke værktøjsvalg
    assert "paste-proveniens i content_json" in sec


def test_kun_relevansvalgte_spor_ikke_alle(kilder):
    kilder.setattr(
        "core.services.session_milestones.get_session_milestones",
        lambda sid, **kw: [
            {"anchor_id": "m0", "title": "helt andet emne om vejret"},
            {"anchor_id": "m1", "title": "paste-proveniens"},
        ],
    )
    with tool_scoping.tool_scope("code"):
        sec = code.build_code_mode_contract_section("paste-proveniens")
    assert "paste-proveniens" in sec
    assert "vejret" not in sec


def test_sektionen_overlever_lean_runde_2(kilder):
    from core.services import visible_followup_lean as vl

    kilder.setattr(
        "core.services.session_milestones.get_session_milestones",
        lambda sid, **kw: [{"anchor_id": "m1", "title": "paste-proveniens"}],
    )
    with tool_scoping.tool_scope("code"):
        sec = code.build_code_mode_contract_section("paste-proveniens")
    assert sec
    stoej = "Rutinestøj der skal væk. " * 40
    tail = "\n\n".join(
        [
            "[MEMORY-RECALL]\n" + stoej,
            sec,
            "⚖️ Before you answer: never claim work without a tool call.",
        ]
    )
    messages = [
        {"role": "system", "content": "identitet"},
        {"role": "system", "content": tail},
        {"role": "user", "content": "opgaven"},
    ]
    out, metrics = vl.build_lean_base_messages(messages)
    assert metrics["changed"] is True
    lean = out[1]["content"]
    assert sec in lean
    assert "Rutinestøj" not in lean


def test_kontrakten_er_registreret_som_beskyttet():
    from core.services.prompt_protected_sections import PROTECTED_SECTION_NAMES

    assert code.CODE_MODE_CONTRACT_NAME in PROTECTED_SECTION_NAMES
