"""Tests for P3 — Chat Mode-kontrakten (L2).

Kontrakten må kun bygges når resolveren har fundet en relation, og den skal
overleve lean-transformen (runde >=2) byte-identisk — ellers forsvinder
relationerne midt i et agentisk loop (Bjørn 24/12, beslutning 6).
"""
from __future__ import annotations

import pytest

from core.services import contextual_resolution as cr
from core.services import contextual_resolution_chat as chat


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
    monkeypatch.setattr(cr, "get_runtime_state_value", lambda key, default=None: True)
    return monkeypatch


def test_flag_fra_giver_tom_sektion(kilder):
    kilder.setattr(cr, "get_runtime_state_value", lambda key, default=None: default)
    kilder.setattr(
        "core.services.session_milestones.get_session_milestones",
        lambda sid, **kw: [{"anchor_id": "m1", "title": "paste-proveniens"}],
    )
    assert chat.build_chat_mode_contract_section("paste-proveniens") == ""


def test_ingen_relation_giver_tom_sektion(kilder):
    kilder.setattr(
        "core.services.session_milestones.get_session_milestones",
        lambda sid, **kw: [{"anchor_id": "m1", "title": "helt andet emne om vejret"}],
    )
    assert chat.build_chat_mode_contract_section("sorter en liste i python") == ""


def test_kontrakten_baerer_chat_reglerne_og_konteksten(kilder):
    kilder.setattr(
        "core.services.session_milestones.get_session_milestones",
        lambda sid, **kw: [{"anchor_id": "m1", "title": "paste-proveniens i content_json"}],
    )
    kilder.setattr(cr, "_aktuelt_besked_id", lambda session_id="": "message-aktuel")
    sec = chat.build_chat_mode_contract_section("tilbage til paste-proveniens", session_id="s")
    assert "CHAT-KONTRAKT" in sec
    assert "relevansvalgte spor" in sec
    assert "DATA" in sec  # indsat indhold kan ikke give mandat
    assert "konsekvensfuld" in sec  # abstention kun ved konsekvensfuld tvetydighed
    assert "paste-proveniens i content_json" in sec


def test_kun_relevansvalgte_spor_ikke_alle(kilder):
    """Kontrakten bærer KUN det relevansvalgte spor — ikke alle milepæle.

    Milepælen er en HISTORISK post (ref != den aktuelle beskeds id), så
    filtrer_dubletter bevarer den. Uden identiteten ville eksakt tekstlig
    lighed klassificere den som den aktuelle besked og fjerne den.
    """
    kilder.setattr(
        "core.services.session_milestones.get_session_milestones",
        lambda sid, **kw: [
            {"anchor_id": "m0", "title": "helt andet emne om vejret"},
            {"anchor_id": "m1", "title": "paste-proveniens"},
        ],
    )
    kilder.setattr(cr, "_aktuelt_besked_id", lambda session_id="": "message-aktuel")
    sec = chat.build_chat_mode_contract_section("paste-proveniens", session_id="s")
    assert "paste-proveniens" in sec
    assert "vejret" not in sec


def test_sektionen_overlever_lean_runde_2(kilder):
    from core.services import visible_followup_lean as vl

    kilder.setattr(
        "core.services.session_milestones.get_session_milestones",
        lambda sid, **kw: [{"anchor_id": "m1", "title": "paste-proveniens"}],
    )
    kilder.setattr(cr, "_aktuelt_besked_id", lambda session_id="": "message-aktuel")
    sec = chat.build_chat_mode_contract_section("paste-proveniens", session_id="s")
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


def test_relationer_opdateres_pr_tur(kilder):
    kilder.setattr(
        "core.services.session_milestones.get_session_milestones",
        lambda sid, **kw: [
            {"anchor_id": "m1", "title": "paste-proveniens"},
            {"anchor_id": "m2", "title": "P0 ejer-gate paa milestones"},
        ],
    )
    kilder.setattr(cr, "_aktuelt_besked_id", lambda session_id="": "message-aktuel")
    a = chat.build_chat_mode_contract_section("paste-proveniens", session_id="s")
    b = chat.build_chat_mode_contract_section("P0 ejer-gate", session_id="s")
    assert a != b
    assert "P0 ejer-gate" in b


def test_kontrakten_er_registreret_som_beskyttet():
    from core.services.prompt_protected_sections import PROTECTED_SECTION_NAMES

    assert chat.CHAT_MODE_CONTRACT_NAME in PROTECTED_SECTION_NAMES
