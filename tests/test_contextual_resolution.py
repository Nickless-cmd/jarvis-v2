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


def test_milepael_der_matcher_bliver_kandidat(kilder):
    kilder.setattr(
        "core.services.conversation_history.get_context_turns",
        lambda sid, **kw: [{"anchor_id": "m1", "title": "paste-proveniens i content_json"}],
    )
    res = cr.resolve_context("tilbage til paste-proveniens — hvorfor forsvinder markøren?")
    assert res.abstain is False
    assert res.candidates[0].kind == "samtalespor"
    assert res.candidates[0].ref == "m1"
    assert res.candidates[0].score > cr.ABSTAIN_THRESHOLD


def test_loesrevet_milepael_er_ikke_et_spor_naar_sessionen_har_traade(kilder):
    """En tidligere besked uden tråd er ikke et spor når sessionen har tråde.

    Målt 29/12-2026 på holdout: h36/h43/h44 var alle en løsrevet tidligere
    besked valgt på spørge-frase-ord («hvad er klokken», «kan du anbefale»).
    """
    kilder.setattr(
        "core.services.conversation_history.get_context_turns",
        lambda sid, **kw: [{"anchor_id": "h09", "title": "hvad er klokken?"}],
    )
    kilder.setattr(
        "core.services.cross_session_threads.list_threads",
        lambda status=None: [
            {"thread_id": "thr-1", "topic": "cyklen", "synopsis": "baghjulet er skævt"}
        ],
    )
    res = cr.resolve_context("hvad er klokken i Tokyo lige nu?")
    assert res.abstain is True
    assert res.candidates == []


def test_milepael_der_deler_ord_med_en_traad_bliver_kandidat(kilder):
    """Milepælen er fortsat et spor når den hører til en erklæret tråd."""
    kilder.setattr(
        "core.services.conversation_history.get_context_turns",
        lambda sid, **kw: [{"anchor_id": "h12", "title": "drivhuset: status?"}],
    )
    kilder.setattr(
        "core.services.cross_session_threads.list_threads",
        lambda status=None: [
            {"thread_id": "thr-2", "topic": "drivhuset", "synopsis": "indkøb sat på hold"}
        ],
    )
    res = cr.resolve_context("drivhuset: status?")
    assert res.abstain is False
    assert any(c.kind == "samtalespor" for c in res.candidates)


def test_fremmed_sessions_traad_filtrerer_ikke_lokale_milepaele(kilder):
    """En tråd fra en anden session er ikke denne sessions tråd.

    Målt 29/12-2026 (codex' tre modprøver): uden session-filter kunne en
    fremmed sessions tråd fjerne lokale milepæle eller gøre et løst spor
    relevant.
    """
    kilder.setattr(
        "core.services.conversation_history.get_context_turns",
        lambda sid, **kw: [{"anchor_id": "m1", "title": "paste-proveniens i content_json"}],
    )
    kilder.setattr(
        "core.services.cross_session_threads.list_threads",
        lambda status=None: [
            {
                "thread_id": "thr-9",
                "topic": "cyklen",
                "synopsis": "baghjulet er skævt",
                "opened_in_session": "fremmed-session",
            }
        ],
    )
    res = cr.resolve_context(
        "tilbage til paste-proveniens — hvorfor forsvinder markøren?",
        session_id="min-session",
    )
    assert res.abstain is False
    assert any(c.kind == "samtalespor" and c.ref == "m1" for c in res.candidates)


def test_abstain_naar_ingen_kandidat_matcher(kilder):
    kilder.setattr(
        "core.services.conversation_history.get_context_turns",
        lambda sid, **kw: [{"anchor_id": "m1", "title": "helt andet emne om vejret"}],
    )
    res = cr.resolve_context("skriv en python-funktion der sorterer en liste")
    assert res.abstain is True
    assert res.candidates == []


def test_usikker_naar_to_kandidater_er_taet_paa_hinanden(kilder):
    kilder.setattr(
        "core.services.conversation_history.get_context_turns",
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
        "core.services.conversation_history.get_context_turns",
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

    kilder.setattr("core.services.conversation_history.get_context_turns", milestone)
    res = cr.resolve_context("paste-proveniens", session_id="fremmed")
    assert res.abstain is True
    assert res.candidates == []
    assert kaldt["n"] == 0


def test_aaben_forpligtelse_vejer_tungere_end_milepael(kilder):
    kilder.setattr(
        "core.services.conversation_history.get_context_turns",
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

    kilder.setattr("core.services.conversation_history.get_context_turns", raab)
    res = cr.resolve_context("paste-proveniens")
    assert res.abstain is True
    assert res.candidates == []


def test_ingen_ekstra_modelrunde(kilder):
    import core.context.compact_llm as cl

    def raab(*a, **k):
        raise AssertionError("resolveren må ikke kalde en model")

    kilder.setattr(cl, "call_compact_llm", raab)
    kilder.setattr(
        "core.services.conversation_history.get_context_turns",
        lambda sid, **kw: [{"anchor_id": "m1", "title": "paste-proveniens"}],
    )
    res = cr.resolve_context("paste-proveniens")
    assert res.abstain is False


def test_flag_fra_giver_tom_sektion(kilder):
    kilder.setattr(cr, "get_runtime_state_value", lambda key, default=None: default)
    kilder.setattr(
        "core.services.conversation_history.get_context_turns",
        lambda sid, **kw: [{"anchor_id": "m1", "title": "paste-proveniens"}],
    )
    assert cr.build_context_resolution_section("paste-proveniens") == ""


def test_flag_til_giver_sektion_med_kandidat(kilder):
    kilder.setattr(cr, "get_runtime_state_value", lambda key, default=None: True)
    kilder.setattr(
        "core.services.conversation_history.get_context_turns",
        lambda sid, **kw: [{"anchor_id": "m1", "title": "paste-proveniens"}],
    )
    sec = cr.build_context_resolution_section("paste-proveniens")
    assert "paste-proveniens" in sec
    assert "KONTEKST-RESOLUTION" in sec


def test_session_summary_med_think_blok_giver_ren_tekst_eller_ingen_kandidat(kilder):
    """<think>-monolog fra opsummerings-modellen må ikke blive et spor.

    Målt 30/12-2026: fem af seks spor i prompten var session_summary-resuméer
    hvis tekst var opsummerings-modellens egen <think>-monolog
    («The user wants me to summarize…») fra juli–november.
    """
    kilder.setattr(
        "core.services.recall.recall",
        lambda query, **kw: {
            "status": "ok",
            "results": [
                {
                    "source": "session_summary",
                    "ref": "s1",
                    "text": "<think>The user wants me to summarize the conversation</think>",
                },
                {
                    "source": "session_summary",
                    "ref": "s2",
                    "text": "<think>lad mig tænke</think>Rigtig resumé-tekst om paste-proveniens",
                },
            ],
        },
    )
    res = cr.resolve_context("paste-proveniens")
    tekster = [c.text for c in res.candidates if c.kind == "informationsrelation"]
    assert all("<think>" not in t for t in tekster)
    assert not any(c.ref == "s1" for c in res.candidates)
    assert any(c.ref == "s2" and "Rigtig resumé-tekst" in c.text for c in res.candidates)


def test_gammel_aaben_loekke_udloeber(kilder):
    """En åben løkke ældre end _OPEN_LOOP_MAX_AGE_DAYS er ikke et spor.

    Alderen måles på created_at: refresh-loopen rører updated_at på alle åbne
    løkker ved hver genvurdering, så alderen dér altid er ~0.
    """
    from datetime import datetime, timedelta, timezone

    nu = datetime(2026, 12, 30, 20, 0, tzinfo=timezone.utc)
    gammel = (nu - timedelta(days=cr._OPEN_LOOP_MAX_AGE_DAYS + 1)).isoformat()
    frisk = (nu - timedelta(days=0.5)).isoformat()
    kilder.setattr(
        "core.services.open_loop_signal_tracking.build_runtime_open_loop_signal_surface",
        lambda limit=8: {
            "items": [
                {
                    "signal_id": "gammel-1",
                    "status": "open",
                    "title": "Vejrspørgsmålet for i morgen",
                    "summary": "vejrspørgsmålet for i morgen står ubesvaret",
                    "created_at": gammel,
                    "updated_at": nu.isoformat(),
                },
                {
                    "signal_id": "frisk-1",
                    "status": "open",
                    "title": "Vejrspørgsmålet for i morgen",
                    "summary": "vejrspørgsmålet for i morgen står ubesvaret",
                    "created_at": frisk,
                    "updated_at": nu.isoformat(),
                },
            ]
        },
    )
    res = cr.resolve_context("vejrspørgsmålet for i morgen", now=nu)
    refs = [c.ref for c in res.candidates if c.kind == "forpligtelse"]
    assert "gammel-1" not in refs
    assert "frisk-1" in refs


def test_run_meta_loekke_giver_ingen_forpligtelse(kilder):
    """En åben løkke fra et run er meta om min egen kørsel — ikke en forpligtelse.

    Målt 30/12-2026: 141 af 141 åbne løkker havde run-domæne (122 visible-,
    19 autonomous-), og alle 6 valgte forpligtelser i turen kl. 20:34 var
    run-meta («Har bekræftet at fixet bider…»). Løkken bliver i
    runtime_open_loop_signals, men den er ikke kontekst for brugerens besked.
    """
    kilder.setattr(
        "core.services.open_loop_signal_tracking.build_runtime_open_loop_signal_surface",
        lambda limit=8: {
            "items": [
                {
                    "signal_id": "run-1",
                    "canonical_key": "open-loop:open-loop:visible-a9362c540ff04d62b20def66d9f9fa7e",
                    "status": "open",
                    "title": "Open loop: Har bekræftet at fixet bider på første tur efter deploy",
                    "summary": "de seks valgte spor",
                    "created_at": "2026-12-30T19:00:00+00:00",
                    "updated_at": "2026-12-30T19:00:00+00:00",
                },
                {
                    "signal_id": "run-2",
                    "canonical_key": "open-loop:open-loop:autonomous-3627f483051140649db8ce6979dbe1b2",
                    "status": "open",
                    "title": "Open loop: Vækningen gav ingen ny tilstand",
                    "summary": "holder fortsat øje med runtime-nedbrud",
                    "created_at": "2026-12-30T19:00:00+00:00",
                    "updated_at": "2026-12-30T19:00:00+00:00",
                },
            ]
        },
    )
    res = cr.resolve_context("fix kilderne")
    assert [c for c in res.candidates if c.kind == "forpligtelse"] == []


def test_aegte_samtale_loekke_er_stadig_forpligtelse(kilder):
    """En løkke uden run-domæne er fortsat en forpligtelse fra samtalen."""
    kilder.setattr(
        "core.services.open_loop_signal_tracking.build_runtime_open_loop_signal_surface",
        lambda limit=8: {
            "items": [
                {
                    "signal_id": "samtale-1",
                    "canonical_key": "open-loop:open-loop:bruger-vejrspoergsmaal",
                    "status": "open",
                    "title": "Vejrspørgsmålet for i morgen",
                    "summary": "vejrspørgsmålet for i morgen står ubesvaret",
                    "created_at": "2026-12-30T19:00:00+00:00",
                    "updated_at": "2026-12-30T19:00:00+00:00",
                }
            ]
        },
    )
    res = cr.resolve_context("vejrspørgsmålet for i morgen")
    refs = [c.ref for c in res.candidates if c.kind == "forpligtelse"]
    assert "samtale-1" in refs
