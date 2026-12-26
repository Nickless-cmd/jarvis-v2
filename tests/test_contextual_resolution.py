"""Tests for P2 — relevansbaseret Contextual Resolution (fem akser + budget).

Kilderne er mockede, så testen måler resolverens vægtning, abstention og budget —
ikke databases indhold. Isolationen (scope) prøves som negativt krav: uden
autoritativ scope må resolveren ikke læse nogen kilde.
"""
from __future__ import annotations

import pytest

from core.services import contextual_resolution as cr


@pytest.fixture
def kilder(monkeypatch):
    """Alle fire kilder tomme som udgangspunkt; hver test fylder den ene den bruger."""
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
        "core.services.recall.recall",
        lambda query, **kw: {"status": "ok", "results": []},
    )
    monkeypatch.setattr(
        "core.services.scoped_recall_policy.require_private_scope",
        lambda session_id="": "bruger-1",
    )
    return monkeypatch


def test_milepael_der_matcher_bliver_kandidat(kilder):
    kilder.setattr(
        "core.services.session_milestones.get_session_milestones",
        lambda sid, **kw: [{"anchor_id": "m1", "title": "paste-proveniens i content_json"}],
    )
    res = cr.resolve_context("tilbage til paste-proveniens — hvorfor forsvinder markøren?")
    assert res.abstain is False
    assert res.candidates[0].kind == "samtalespor"
    assert res.candidates[0].ref == "m1"
    assert res.candidates[0].score > cr.ABSTAIN_THRESHOLD


def test_abstain_naar_ingen_kandidat_matcher(kilder):
    kilder.setattr(
        "core.services.session_milestones.get_session_milestones",
        lambda sid, **kw: [{"anchor_id": "m1", "title": "helt andet emne om vejret"}],
    )
    res = cr.resolve_context("skriv en python-funktion der sorterer en liste")
    assert res.abstain is True
    assert res.candidates == []


def test_usikker_naar_to_kandidater_er_taet_paa_hinanden(kilder):
    kilder.setattr(
        "core.services.session_milestones.get_session_milestones",
        lambda sid, **kw: [
            {"anchor_id": "m0", "title": "andet emne"},
            {"anchor_id": "m1", "title": "paste-proveniens"},
            {"anchor_id": "m2", "title": "paste-proveniens"},
        ],
    )
    res = cr.resolve_context("paste-proveniens")
    assert res.abstain is False
    assert res.uncertain is True


def test_tokenbudget_begraenser_valgte_kandidater(kilder):
    kilder.setattr(
        "core.services.session_milestones.get_session_milestones",
        lambda sid, **kw: [
            {"anchor_id": f"m{i}", "title": f"paste-proveniens del {i} " + "x" * 80}
            for i in range(6)
        ],
    )
    res = cr.resolve_context("paste-proveniens", token_budget=30)
    assert res.abstain is False
    assert res.tokens_used <= 30
    assert len(res.candidates) < 6


def test_uden_scope_abstainerer_og_laeser_intet(kilder):
    def raab(session_id=""):
        raise RuntimeError("private recall requires explicit user scope")

    kilder.setattr("core.services.scoped_recall_policy.require_private_scope", raab)
    kaldt = {"n": 0}

    def milestone(sid, **kw):
        kaldt["n"] += 1
        return [{"anchor_id": "m1", "title": "paste-proveniens"}]

    kilder.setattr("core.services.session_milestones.get_session_milestones", milestone)
    res = cr.resolve_context("paste-proveniens", session_id="fremmed")
    assert res.abstain is True
    assert res.candidates == []
    assert kaldt["n"] == 0


def test_aaben_forpligtelse_vejer_tungere_end_milepael(kilder):
    kilder.setattr(
        "core.services.session_milestones.get_session_milestones",
        lambda sid, **kw: [{"anchor_id": "m1", "title": "paste-proveniens"}],
    )
    kilder.setattr(
        "core.services.open_loop_signal_tracking.build_runtime_open_loop_signal_surface",
        lambda limit=8: {
            "items": [
                {
                    "signal_id": "sig-1",
                    "status": "open",
                    "title": "paste-proveniens",
                    "summary": "",
                    "updated_at": "",
                }
            ]
        },
    )
    res = cr.resolve_context("paste-proveniens")
    assert res.candidates[0].kind == "forpligtelse"


def test_en_kilde_der_feiler_vaelter_ikke_resolveren(kilder):
    def raab(sid, **kw):
        raise RuntimeError("db nede")

    kilder.setattr("core.services.session_milestones.get_session_milestones", raab)
    res = cr.resolve_context("paste-proveniens")
    assert res.abstain is True
    assert res.candidates == []


def test_ingen_ekstra_modelrunde(kilder):
    import core.context.compact_llm as cl

    def raab(*a, **k):
        raise AssertionError("resolveren må ikke kalde en model")

    kilder.setattr(cl, "call_compact_llm", raab)
    kilder.setattr(
        "core.services.session_milestones.get_session_milestones",
        lambda sid, **kw: [{"anchor_id": "m1", "title": "paste-proveniens"}],
    )
    res = cr.resolve_context("paste-proveniens")
    assert res.abstain is False


def test_flag_fra_giver_tom_sektion(kilder):
    kilder.setattr(cr, "get_runtime_state_value", lambda key, default=None: default)
    kilder.setattr(
        "core.services.session_milestones.get_session_milestones",
        lambda sid, **kw: [{"anchor_id": "m1", "title": "paste-proveniens"}],
    )
    assert cr.build_context_resolution_section("paste-proveniens") == ""


def test_flag_til_giver_sektion_med_kandidat(kilder):
    kilder.setattr(cr, "get_runtime_state_value", lambda key, default=None: True)
    kilder.setattr(
        "core.services.session_milestones.get_session_milestones",
        lambda sid, **kw: [{"anchor_id": "m1", "title": "paste-proveniens"}],
    )
    sec = cr.build_context_resolution_section("paste-proveniens")
    assert "paste-proveniens" in sec
    assert "KONTEKST-RESOLUTION" in sec
