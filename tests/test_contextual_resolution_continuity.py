"""Tests for den afgrænsede kontinuitetsmekanisme (25/12-2026).

Beviser at:
1. ``resolve_context`` forbliver tilstandsløs — tidligere resolution er et
   EKSPLICIT ``PriorResolution``-input, aldrig noget resolveren selv læser.
2. Valgte og faktisk injicerede relationer registreres SEPARAT.
3. Turen er ``(session_id, message_id)``: lean-runder og retries bliver ikke
   nye samtaleture (revision bumpes kun ved nyt run).
4. Bindingen er kanonisk: ejer + workspace + session. Ukendt binding → None.
5. Kun autoritative runtime-thread-id'er (``thr-…``) bærer kontinuitet.
6. Kontinuitet er USIKKER evidens: den løfter kun ved semantisk støtte,
   forsvinder ved emneskift, kræver entydig prior, og valg muterer ikke
   trådens ``pickup_count``/``last_pickup_at``.
"""
from __future__ import annotations

import sqlite3

import pytest

from core.services import contextual_resolution as cr
from core.services import contextual_resolution_continuity as k


@pytest.fixture
def lager(tmp_path, monkeypatch):
    db = tmp_path / "kont.db"
    conn = sqlite3.connect(str(db))
    k.ensure_tables(conn)
    conn.commit()
    monkeypatch.setattr(k, "_conn", lambda: conn)
    yield k, conn
    conn.close()


def _thr(score_ref="thr-abc123"):
    return {"kind": "runtime-tråd", "ref": score_ref, "title": "t", "score": 0.3}


def test_valgte_og_injicerede_registreres_separat(lager):
    kk, _ = lager
    valgt = [_thr(), {"kind": "samtalespor", "ref": "m03", "title": "milepæl"}]
    injicert = [_thr()]
    assert kk.record_selection(
        session_id="s1", message_id="m1", run_id="visible-1",
        selected=valgt, abstain=False,
        owner_user_id="o1", workspace_name="bjorn",
    )
    assert kk.record_injection(
        session_id="s1", message_id="m1", run_id="visible-1",
        injected=injicert,
        owner_user_id="o1", workspace_name="bjorn",
    )
    rad = kk.get_turn("s1", "m1")
    assert len(rad["selected"]) == 2
    assert len(rad["injected"]) == 1
    assert rad["selected"] != rad["injected"]


def test_samme_tur_lean_runder_og_retries_er_ikke_nye_ture(lager):
    kk, conn = lager
    args = dict(session_id="s1", message_id="m1", owner_user_id="o1", workspace_name="bjorn")
    kk.record_selection(run_id="visible-1", selected=[_thr()], **args)
    kk.record_injection(run_id="visible-1", injected=[_thr()], **args)
    # lean-runde: samme run, samme besked → samme række, samme revision
    kk.record_selection(run_id="visible-1", selected=[_thr()], **args)
    rad = kk.get_turn("s1", "m1")
    assert rad["revision"] == 1
    # retry: nyt run, SAMME besked → revision bumpes, men ingen ny tur
    kk.record_selection(run_id="visible-2", selected=[_thr()], **args)
    rad = kk.get_turn("s1", "m1")
    assert rad["revision"] == 2
    assert conn.execute("SELECT COUNT(*) FROM contextual_resolution_turns").fetchone()[0] == 1


def test_prior_binder_til_ejer_workspace_og_session(lager):
    kk, _ = lager
    kk.record_selection(
        session_id="s1", message_id="m1", run_id="visible-1",
        selected=[_thr("thr-abc")], owner_user_id="o1", workspace_name="bjorn",
    )
    kk.record_injection(
        session_id="s1", message_id="m1", run_id="visible-1",
        injected=[_thr("thr-abc")], owner_user_id="o1", workspace_name="bjorn",
    )
    p = kk.prior_for(
        session_id="s1", message_id="m2", owner_user_id="o1", workspace_name="bjorn"
    )
    assert p is not None
    assert p.injected_thread_ids == ("thr-abc",)
    assert p.selected_thread_ids == ("thr-abc",)
    assert p.message_id == "m1"
    # forkert ejer / workspace / session → None (fail-closed)
    assert kk.prior_for(session_id="s1", message_id="m2", owner_user_id="o2", workspace_name="bjorn") is None
    assert kk.prior_for(session_id="s1", message_id="m2", owner_user_id="o1", workspace_name="andet") is None
    assert kk.prior_for(session_id="s2", message_id="m2", owner_user_id="o1", workspace_name="bjorn") is None
    # samme besked er ikke en tidligere tur
    assert kk.prior_for(session_id="s1", message_id="m1", owner_user_id="o1", workspace_name="bjorn") is None


def test_kun_autoritative_thread_id_bærer_kontinuitet(lager):
    kk, _ = lager
    kk.record_selection(
        session_id="s1", message_id="m1", run_id="visible-1",
        selected=[
            {"kind": "samtalespor", "ref": "m03", "title": "milepæl"},
            {"kind": "forpligtelse", "ref": "sig-1", "title": "løkke"},
            _thr("thr-abc"),
        ],
        owner_user_id="o1", workspace_name="bjorn",
    )
    p = kk.prior_for(
        session_id="s1", message_id="m2", owner_user_id="o1", workspace_name="bjorn"
    )
    assert p.selected_thread_ids == ("thr-abc",)
    assert p.injected_thread_ids == ()


def test_abstention_giver_ingen_traadkontinuitet(lager):
    kk, _ = lager
    kk.record_selection(
        session_id="s1", message_id="m1", run_id="visible-1",
        selected=[], abstain=True, owner_user_id="o1", workspace_name="bjorn",
    )
    p = kk.prior_for(
        session_id="s1", message_id="m2", owner_user_id="o1", workspace_name="bjorn"
    )
    assert p is not None
    assert p.abstained is True
    assert p.injected_thread_ids == ()
    assert p.selected_thread_ids == ()


@pytest.fixture
def tomme_kilder(monkeypatch):
    monkeypatch.setattr(cr, "_milestone_candidates", lambda q, s: [])
    monkeypatch.setattr(cr, "_open_loop_candidates", lambda q, now: [])
    monkeypatch.setattr(cr, "_recall_candidates", lambda q, s, now: [])
    monkeypatch.setattr(
        "core.services.scoped_recall_policy.require_private_scope",
        lambda session_id="": "bruger-1",
    )
    return monkeypatch


def _kandidat(sem: float, ref: str = "thr-abc"):
    return cr.Candidate(
        kind="runtime-tråd",
        ref=ref,
        title="tråd",
        text="",
        axes={
            "semantics": sem,
            "relations": 0.0,
            "recency": 1.0,
            "obligation": 0.0,
            "provenance": 1.0,
        },
    )


def test_prior_loefter_kun_ved_semantisk_stoette(tomme_kilder):
    tomme_kilder.setattr(cr, "_thread_candidates", lambda q, now: [_kandidat(0.2)])
    uden = cr.resolve_context("noget", session_id="s1", current_message_id="m2")
    assert uden.abstain is True, "uden prior er 0.181 under tærsklen"
    med = cr.resolve_context(
        "noget",
        session_id="s1",
        current_message_id="m2",
        prior=cr.PriorResolution(injected_thread_ids=("thr-abc",)),
    )
    assert med.abstain is False
    assert [c.ref for c in med.candidates] == ["thr-abc"]


def test_emneskift_bryder_kontinuiteten(tomme_kilder):
    """sem=0 → semantik-forudsætningen udelukker kandidaten; prior løfter intet."""
    tomme_kilder.setattr(cr, "_thread_candidates", lambda q, now: [_kandidat(0.0)])
    res = cr.resolve_context(
        "helt andet emne",
        session_id="s1",
        current_message_id="m2",
        prior=cr.PriorResolution(injected_thread_ids=("thr-abc",)),
    )
    assert res.abstain is True


def test_tvetydig_prior_giver_ingen_kontinuitet(tomme_kilder):
    """To prior-tråde med semantisk støtte → kontinuiteten er tvetydig → 0."""
    tomme_kilder.setattr(
        cr,
        "_thread_candidates",
        lambda q, now: [_kandidat(0.2, "thr-abc"), _kandidat(0.2, "thr-def")],
    )
    res = cr.resolve_context(
        "noget",
        session_id="s1",
        current_message_id="m2",
        prior=cr.PriorResolution(injected_thread_ids=("thr-abc", "thr-def")),
    )
    assert res.abstain is True


def test_fremmed_prior_traad_loefter_intet(tomme_kilder):
    tomme_kilder.setattr(cr, "_thread_candidates", lambda q, now: [_kandidat(0.2)])
    res = cr.resolve_context(
        "noget",
        session_id="s1",
        current_message_id="m2",
        prior=cr.PriorResolution(injected_thread_ids=("thr-other",)),
    )
    assert res.abstain is True


def test_valg_muterer_ikke_pickup_count_eller_last_pickup_at(tomme_kilder):
    """Resolverens valg må aldrig ændre trådens pickup-tilstand."""
    from core.services import cross_session_threads as cst

    traad = {
        "thread_id": "thr-abc",
        "topic": "tråd om noget",
        "synopsis": "",
        "status": "active",
        "pickup_count": 1,
        "last_pickup_at": "2026-12-24T00:00:00+00:00",
        "opened_in_session": "s1",
    }
    tomme_kilder.setattr(cst, "list_threads", lambda status=None: [dict(traad)])
    tomme_kilder.setattr(
        cst, "resume_thread", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("resume"))
    )
    tomme_kilder.setattr(
        cst, "update_synopsis", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("synopsis"))
    )
    res = cr.resolve_context(
        "tråd om noget",
        session_id="s1",
        current_message_id="m2",
        prior=cr.PriorResolution(injected_thread_ids=("thr-abc",)),
    )
    assert res.abstain is False
    efter = cst.list_threads(status="active")[0]
    assert efter["pickup_count"] == 1
    assert efter["last_pickup_at"] == "2026-12-24T00:00:00+00:00"
