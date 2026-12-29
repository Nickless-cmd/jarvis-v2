"""Intern måling af contextual_resolution_chat-fasen + LLM-værn på hot-path.

Målt i Smoke7 (25/12-2026): `contextual_resolution_chat_ms` var 101 s (m13) og
81 s (m25) mod 0–1 ms på de hurtige ture. Årsagen var ikke resolverens egne
trin (0,3–1,5 ms) men `_milestone_candidates` → `get_session_milestones` →
`_llm_segment` → `call_compact_llm`: cheap-lane-poolens SSL-retries tog ~20 s
pr. forsøg inde i prompt-bygningen.

Disse tests værner to ting:
1. Hot-path (contextual resolution) kalder ALDRIG segmenterings-LLM'en.
2. Fasen rapporterer interne målepunkter (kandidatkilder, DB-opslag/scoring,
   identitet, filtrering, formatering) med session + run_id + round.
"""
from __future__ import annotations

import pytest

from core.services import contextual_resolution as cr
from core.services import contextual_resolution_chat as chat
from core.services import conversation_history as history
from core.services import session_milestones as sm


@pytest.fixture
def kilder(monkeypatch):
    monkeypatch.setattr(history, "get_context_turns", lambda sid, **kw: [])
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


def test_hot_path_kalder_ikke_segmenterings_llm(monkeypatch):
    """>6 turns uden cache: hot-path bruger per-turn milepæle og kalder ALDRIG LLM."""
    turns = [{"id": f"m{i}", "text": f"emne {i}"} for i in range(10)]
    monkeypatch.setattr(history, "_user_turns", lambda sid, **kw: turns)
    kald: list[str] = []

    def _llm_forbudt(prompt, **kw):
        kald.append(prompt[:30])
        raise AssertionError("hot-path må ikke kalde segmenterings-LLM")

    monkeypatch.setattr("core.context.compact_llm.call_compact_llm", _llm_forbudt)
    out = history.get_context_turns("s1")
    assert len(out) == 10
    assert out[0] == {"anchor_id": "m0", "title": "emne 0"}
    assert kald == []


def test_rail_varianten_maa_stadig_segmentere(monkeypatch):
    """Standard-kaldet (rail'en) beholder LLM-segmenteringen."""
    turns = [{"id": f"m{i}", "text": f"emne {i}"} for i in range(10)]
    monkeypatch.setattr(sm, "_user_turns", lambda sid: turns)
    kald: list[str] = []

    def _llm(prompt, **kw):
        kald.append(prompt[:30])
        return '[{"start": 0, "title": "Opstart"}, {"start": 5, "title": "Anden del"}]'

    monkeypatch.setattr("core.context.compact_llm.call_compact_llm", _llm)
    out = sm.get_session_milestones("s1")
    assert len(kald) == 1
    assert out == [
        {"anchor_id": "m0", "title": "Opstart"},
        {"anchor_id": "m5", "title": "Anden del"},
    ]


def test_resolve_context_har_interne_maaleppunkter(kilder):
    kilder.setattr(
        history,
        "get_context_turns",
        lambda sid, **kw: [{"anchor_id": "m1", "title": "paste-proveniens"}],
    )
    res = cr.resolve_context("paste-proveniens", session_id="s1")
    for noegle in (
        "scope",
        "source:samtalespor",
        "source:forpligtelse",
        "source:runtime-tråd",
        "source:informationsrelation",
        "scoring",
        "total",
    ):
        assert noegle in res.timings, noegle
        assert isinstance(res.timings[noegle], float)


def test_filtrer_dubletter_maaler_identitet_og_filtrering(kilder):
    kilder.setattr(
        history,
        "get_context_turns",
        lambda sid, **kw: [
            {"anchor_id": "m1", "title": "paste-proveniens"},
            {"anchor_id": "m2", "title": "paste-proveniens i content_json"},
        ],
    )
    res = cr.resolve_context("paste-proveniens i content_json", session_id="s1")
    res = cr.filtrer_dubletter(
        res, user_message="paste-proveniens i content_json", session_id="s1",
        current_message_id="m2",
    )
    assert "identitet" in res.timings
    assert "filtrering" in res.timings
    assert [c.ref for c in res.candidates] == ["m1"]


def test_timing_linjen_baerer_session_run_id_round(kilder, capsys):
    kilder.setattr(
        history,
        "get_context_turns",
        lambda sid, **kw: [{"anchor_id": "m1", "title": "paste-proveniens i content_json"}],
    )
    from core.services import run_autonomy_context as rac

    tok_round = rac.set_round_key("r2")
    try:
        with rac.run_identity_scope("visible-test-run"):
            sec = chat.build_chat_mode_contract_section("paste-proveniens", session_id="chat-abc")
    finally:
        rac.reset_round_key(tok_round)
    assert "CHAT-KONTRAKT" in sec
    err = capsys.readouterr().err
    linje = next(line for line in err.splitlines() if line.startswith("contextual-resolution-timing"))
    assert "session=chat-abc" in linje
    assert "run_id=visible-test-run" in linje
    assert "round=r2" in linje
    assert "formatering_ms=" in linje
    assert "fase_ms=" in linje
    assert "identitet_ms=" in linje
    assert "filtrering_ms=" in linje
