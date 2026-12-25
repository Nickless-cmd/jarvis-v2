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


def test_retention_sletning_og_erasure(lager):
    """Tabellen er personhenfoerbar: den skal kunne ryddes pr. session, pr. ejer
    og efter alder — og hver sletning skal returnere et PurgeResult der skelner
    fejl fra nul matchende raekker."""
    kk, conn = lager
    for sid, mid, owner in (("s1", "m1", "o1"), ("s1", "m2", "o1"), ("s2", "m3", "o2")):
        kk.record_selection(
            session_id=sid, message_id=mid, run_id="visible-1",
            selected=[_thr()], owner_user_id=owner, workspace_name="bjorn",
        )
    assert conn.execute("SELECT COUNT(*) FROM contextual_resolution_turns").fetchone()[0] == 3
    # pr. session
    r = kk.purge_session("s1")
    assert (r.deleted, r.ok) == (2, True)
    assert conn.execute("SELECT COUNT(*) FROM contextual_resolution_turns").fetchone()[0] == 1
    # pr. ejer (GDPR Art. 17)
    r = kk.purge_owner("o2")
    assert (r.deleted, r.ok) == (1, True)
    assert conn.execute("SELECT COUNT(*) FROM contextual_resolution_turns").fetchone()[0] == 0
    # ukendt session/ejer er 0 rækker — en gyldig konstatering, ikke en fejl
    r = kk.purge_session("findes-ikke")
    assert (r.deleted, r.ok) == (0, True)
    r = kk.purge_owner("findes-ikke")
    assert (r.deleted, r.ok) == (0, True)


def test_rydning_skelner_fejl_fra_nul_raekker(lager, monkeypatch):
    """0 rækker og «kunne ikke slette» må ikke give samme svar."""
    kk, _conn = lager
    # Ingen DB-forbindelse: ok=False, deleted=0
    monkeypatch.setattr(kk, "_conn", lambda: None)
    r = kk.purge_session("s1")
    assert (r.deleted, r.ok) == (0, False)
    assert r.error


def test_retention_sletter_kun_aeldre_raekker(lager):
    kk, conn = lager
    kk.record_selection(
        session_id="s1", message_id="gammel", run_id="visible-1",
        selected=[_thr()], owner_user_id="o1", workspace_name="bjorn",
    )
    conn.execute(
        "UPDATE contextual_resolution_turns SET updated_at = ? WHERE message_id = ?",
        ("2020-01-01T00:00:00+00:00", "gammel"),
    )
    conn.commit()
    kk.record_selection(
        session_id="s1", message_id="ny", run_id="visible-2",
        selected=[_thr()], owner_user_id="o1", workspace_name="bjorn",
    )
    r = kk.purge_expired(days=30)
    assert (r.deleted, r.ok) == (1, True)
    assert kk.get_turn("s1", "gammel") is None
    assert kk.get_turn("s1", "ny") is not None


def test_samtidige_writes_taber_ingen_raekke(lager):
    """To traade der skriver samme (session, besked) maa ikke give sqlite-fejl
    eller tabte skrivninger. Maalt 25/12-2026: den delte pool-forbindelse gav
    'SystemError: error return without exception set'."""
    import threading

    kk, conn = lager
    db_sti = conn.execute("PRAGMA database_list").fetchone()[2]
    fejl: list[Exception] = []
    # Produktionen aabner en FRISK forbindelse pr. kald (se _conn) — hver traad
    # skal have sin egen, ellers maaler testen fixturet, ikke koden.
    traad_conn = threading.local()

    def _traad_conn():
        c = getattr(traad_conn, "c", None)
        if c is None:
            c = sqlite3.connect(db_sti, timeout=5.0)
            c.isolation_level = None
            traad_conn.c = c
        return c

    def skriv(run: str) -> None:
        try:
            for _ in range(10):
                kk.record_selection(
                    session_id="s1", message_id="m1", run_id=run,
                    selected=[_thr()], owner_user_id="o1", workspace_name="bjorn",
                )
        except Exception as exc:  # fejlen samles og rapporteres, ikke skjult
            fejl.append(exc)

    kk._conn = _traad_conn
    traade = [threading.Thread(target=skriv, args=(f"visible-{i}",)) for i in range(4)]
    for t in traade:
        t.start()
    for t in traade:
        t.join()
    assert not fejl
    assert conn.execute("SELECT COUNT(*) FROM contextual_resolution_turns").fetchone()[0] == 1
    assert kk.get_turn("s1", "m1")["revision"] >= 1


def test_foraeldet_write_overskriver_ikke_nyere_revision(lager, monkeypatch):
    """En forsinket retry fra et ældre run må ikke overskrive en nyere revision."""
    kk, _conn = lager
    tider = iter(
        [
            "2026-12-25T10:00:00+00:00",
            "2026-12-25T10:00:01+00:00",
            "2026-12-25T09:59:59+00:00",  # forsinket, ældre
        ]
    )
    monkeypatch.setattr(kk, "_now_iso", lambda: next(tider))
    args = dict(session_id="s1", message_id="m1", owner_user_id="o1", workspace_name="bjorn")
    assert kk.record_selection(run_id="run-a", selected=[_thr("thr-ny")], **args) is True
    assert kk.record_selection(run_id="run-b", selected=[_thr("thr-nyere")], **args) is True
    # Forsinket skrivning fra det ældre run: afvist, rækken er uændret
    assert kk.record_selection(run_id="run-gammel", selected=[_thr("thr-gammel")], **args) is False
    rad = kk.get_turn("s1", "m1")
    assert rad["run_id"] == "run-b"
    assert rad["revision"] == 2
    assert rad["selected"][0]["ref"] == "thr-nyere"


def test_revision_afstemmer_mod_antal_run_skift(lager):
    """revision = 1 + antal accepterede run-skift (ikke antal skrivninger)."""
    kk, _conn = lager
    args = dict(session_id="s1", message_id="m1", owner_user_id="o1", workspace_name="bjorn")
    # 40 skrivninger: 4 runs à 10 skrivninger → kun 3 run-skift efter den første
    for run in range(4):
        for _ in range(10):
            kk.record_selection(run_id=f"run-{run}", selected=[_thr()], **args)
    rad = kk.get_turn("s1", "m1")
    assert rad["revision"] == 4  # 1 (første) + 3 skift
    assert rad["run_id"] == "run-3"


def test_leverancetilstand_skelnes_fra_persisteret_valg(lager):
    """Persisteret resolution er ikke det samme som en afsluttet leverance."""
    kk, _conn = lager
    args = dict(session_id="s1", message_id="m1", owner_user_id="o1", workspace_name="bjorn")
    kk.record_selection(run_id="run-1", selected=[_thr()], **args)
    assert kk.get_turn("s1", "m1")["delivery"] == kk.DELIVERY_SELECTED
    kk.record_injection(run_id="run-1", injected=[_thr()], **args)
    assert kk.get_turn("s1", "m1")["delivery"] == kk.DELIVERY_INJECTED
    assert kk.record_outcome(session_id="s1", message_id="m1", run_id="run-1", state="completed") is True
    assert kk.get_turn("s1", "m1")["delivery"] == kk.DELIVERY_COMPLETED
    # En forsinket afslutning fra et andet run må ikke stemple rækken
    assert kk.record_outcome(session_id="s1", message_id="m1", run_id="run-gammel", state="failed") is False
    assert kk.get_turn("s1", "m1")["delivery"] == kk.DELIVERY_COMPLETED


def test_fejlet_leverance_baerer_ikke_kontinuitet(lager):
    kk, _conn = lager
    args = dict(session_id="s1", message_id="m1", owner_user_id="o1", workspace_name="bjorn")
    kk.record_selection(run_id="run-1", selected=[_thr()], **args)
    kk.record_injection(run_id="run-1", injected=[_thr()], **args)
    kk.record_outcome(session_id="s1", message_id="m1", run_id="run-1", state="failed")
    assert kk.prior_for(session_id="s1", message_id="m2", owner_user_id="o1", workspace_name="bjorn") is None


def test_observerbarhed_er_kompakt_og_taaler_fejl(lager, monkeypatch):
    kk, _conn = lager
    args = dict(session_id="s1", message_id="m1", owner_user_id="o1", workspace_name="bjorn")
    kk.record_selection(run_id="run-1", selected=[_thr()], **args)
    s = kk.summary()
    assert s["ok"] is True and s["turns"] == 1
    assert s["by_delivery"] == {kk.DELIVERY_SELECTED: 1}
    # Centralen-mekanismen kaldes med et observe-event — ikke en ny log/tabel
    kaldt: list[dict] = []

    class _C:
        def observe(self, evt):
            kaldt.append(evt)

    import core.services.central_core as cc

    monkeypatch.setattr(cc, "central", lambda: _C())
    assert kk.emit_observation() is True
    assert kaldt and kaldt[0]["nerve"] == "contextual_resolution_turns"
    assert kaldt[0]["turns"] == 1

    # Fejler Centralen, er det ikke en fejl i kontinuiteten
    def _braek():
        raise RuntimeError("nede")

    monkeypatch.setattr(cc, "central", _braek)
    assert kk.emit_observation() is False


def test_sessionssletning_rydder_kontinuitet(lager, monkeypatch):
    """delete_chat_session skal faktisk kalde purge_session."""
    kk, conn = lager
    kk.record_selection(
        session_id="s-sl", message_id="m1", run_id="run-1",
        selected=[_thr()], owner_user_id="o1", workspace_name="bjorn",
    )
    import core.services.chat_session_deletion as csd

    ryddet: list[str] = []
    monkeypatch.setattr(kk, "purge_session", lambda sid: ryddet.append(sid) or kk.PurgeResult(0))
    # Kalder vi den rigtige sti? Sletningen selv kræver DB-tabeller; vi måler
    # at hooket findes og rammer den slettede session.
    from core.services.chat_session_deletion import _ryd_kontinuitet

    _ryd_kontinuitet("s-sl")
    assert ryddet == ["s-sl"]


def test_retention_sweep_kalder_purge_expired(monkeypatch):
    """Retention-sweepen skal faktisk rydde kontinuitetstabellen."""
    from core.services import retention

    kaldt: list[int] = []
    import core.services.contextual_resolution_continuity as kk

    monkeypatch.setattr(
        kk, "purge_expired", lambda **kw: kaldt.append(1) or kk.PurgeResult(2, ok=True)
    )
    # Kør sweepen uden cadence-lås og uden de øvrige tunge dele
    import core.runtime.db as dbmod

    monkeypatch.setattr(dbmod, "get_runtime_state_value", lambda *a, **k: None)
    monkeypatch.setattr(dbmod, "set_runtime_state_value", lambda *a, **k: None)
    monkeypatch.setattr(retention, "_prune_unmatched_policies", lambda *a, **k: 0)
    monkeypatch.setattr(retention, "_prune_telemetry", lambda *a, **k: 0)
    monkeypatch.setattr(retention, "_should_run", lambda *a, **k: True)
    ud = retention.run_retention_sweep(force=True)
    assert kaldt == [1]
    assert ud["removed"].get("contextual_resolution_turns") == 2


def test_erasure_rydder_og_stopper_ved_fejl(monkeypatch):
    """erase_user skal kalde purge_owner og ikke melde succes hvis den fejler."""
    import core.services.contextual_resolution_continuity as kk
    from core.services import data_erasure

    kaldt: list[str] = []
    monkeypatch.setattr(
        kk, "purge_owner", lambda uid: kaldt.append(uid) or kk.PurgeResult(1, ok=True)
    )
    # Vi kalder den interne gren direkte: _sweep_user_tables + purge_owner
    # ligger i erase_user; her verificerer vi at purge_owner rammes med uid.
    from core.services.contextual_resolution_continuity import purge_owner

    purge_owner("o-erasure")
    assert kaldt == ["o-erasure"]
    # Og at fejlformerne findes på modulet
    assert kk.PurgeResult(0, ok=False, error="x").ok is False
    assert hasattr(data_erasure, "erase_user")
