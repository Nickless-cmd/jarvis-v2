"""Tests for identitets-baseret deduplikering FØR kandidatudvælgelse (L4).

Den aktuelle besked er grundlaget for relevansvurderingen, men må ikke selv
optage en plads blandt udvalgte historiske relationer. Udvælgelsen sker af
autoritativ beskedidentitet (``message_id``), ikke af tekstlig lighed — så en
historisk besked med identisk tekst men anden identitet bevares, og en frigjort
plads fyldes ikke automatisk af en irrelevant relation.
"""
from __future__ import annotations

import pytest

from core.services import contextual_resolution as cr


@pytest.fixture
def kilder(monkeypatch):
    """Alle fire kilder tomme som udgangspunkt; hver test fylder den ene."""
    monkeypatch.setattr(
        "core.services.conversation_history.get_context_turns", lambda sid, **kw: []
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


def test_aktuelt_besked_udelukkes_foer_udvaelgelse(kilder):
    """Kandidaten med den aktuelle beskeds id fjernes før ``top``/udvælgelse."""
    kilder.setattr(
        "core.services.conversation_history.get_context_turns",
        lambda sid, **kw: [
            {"anchor_id": "m1", "title": "paste-proveniens"},
            {"anchor_id": "m2", "title": "paste-proveniens i content_json"},
        ],
    )
    res = cr.resolve_context(
        "paste-proveniens", session_id="s1", current_message_id="m1"
    )
    assert res.abstain is False
    refs = [c.ref for c in res.candidates]
    assert "m1" not in refs
    assert "m2" in refs


def test_identisk_tekst_men_anden_identitet_bevares(kilder):
    """En historisk besked med identisk tekst men andet id må ikke fjernes."""
    kilder.setattr(
        "core.services.conversation_history.get_context_turns",
        lambda sid, **kw: [
            {"anchor_id": "m1", "title": "paste-proveniens"},
            {"anchor_id": "m2", "title": "paste-proveniens"},
        ],
    )
    res = cr.resolve_context(
        "paste-proveniens", session_id="s1", current_message_id="m1"
    )
    assert res.abstain is False
    refs = [c.ref for c in res.candidates]
    assert refs == ["m2"]


def test_uden_identitet_fjernes_ikke_paa_tekst_lighed(kilder):
    """Uden autoritativ identitet må en identisk-tekst-kandidat ikke fjernes."""
    kilder.setattr(
        "core.services.conversation_history.get_context_turns",
        lambda sid, **kw: [{"anchor_id": "m1", "title": "paste-proveniens"}],
    )
    res = cr.resolve_context("paste-proveniens", session_id="")
    assert res.abstain is False
    assert [c.ref for c in res.candidates] == ["m1"]


def test_frigjort_plads_fyldes_ikke_af_irrelevant(kilder):
    """Når den aktuelle besked fjernes, må en under-tærsklen-kandidat ikke rykke ind."""
    kilder.setattr(
        "core.services.conversation_history.get_context_turns",
        lambda sid, **kw: [
            {"anchor_id": "m1", "title": "paste-proveniens"},
            {"anchor_id": "m2", "title": "helt andet emne om vejret"},
        ],
    )
    res = cr.resolve_context(
        "paste-proveniens", session_id="s1", current_message_id="m1"
    )
    assert res.abstain is True
    assert res.candidates == []


def test_er_aktuelt_besked_kraever_identitet_foer_udvaelgelse():
    c = cr.Candidate(
        kind="samtalespor", ref="m1", title="paste-proveniens", text="", axes={}
    )
    # identitet kendt → match uanset tekst
    assert cr._er_aktuelt_besked(c, "m1", "", tillad_tekst_fallback=False) is True
    # identitet ukendt → må ikke fjerne på tekstlig lighed før udvælgelse
    assert cr._er_aktuelt_besked(c, "", "paste-proveniens", tillad_tekst_fallback=False) is False
    # efter udvælgelse (filtrer_dubletter) er eksakt tekst-fallback tilladt
    assert cr._er_aktuelt_besked(c, "", "paste-proveniens") is True


def test_dedup_analyse_rapporterer_foer_og_efter(monkeypatch, tmp_path):
    import scripts.eval_contextual_resolution as ev
    import scripts.eval_resolver_calibration as ec
    import scripts.eval_sequential_resolution as es

    import core.runtime.config as cfg
    from core.services import scoped_recall_policy as policy

    # ec._setup replaces the live scope function with its synthetic owner.
    monkeypatch.setattr(policy, "require_private_scope", policy.require_private_scope)

    home = tmp_path / ".jarvis-v2"
    (home / "config").mkdir(parents=True, exist_ok=True)
    (home / "workspaces" / "bjorn" / "runtime").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("JARVIS_HOME", str(home))
    monkeypatch.setattr(cfg, "CONFIG_DIR", home / "config")

    corpus = ev._load_corpus(es.HOLDOUT)
    ec._setup(None)
    data, ref_to_thread = ec._prepare(corpus)
    a = es.dedup_foer_efter_analyse(corpus, data, ref_to_thread)
    for nøgle in ("P", "R", "F1", "korrekt_abstention", "falsk_abstention", "tokenvolumen"):
        assert nøgle in a["foer"]
        assert nøgle in a["efter"]
    assert isinstance(a["beroerte_ture"], list)
    assert isinstance(a["genvundne_relationer"], list)
