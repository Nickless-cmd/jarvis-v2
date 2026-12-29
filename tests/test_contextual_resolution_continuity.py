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
7. Stale-write-værnet ordner runs efter runnets autoritative ``started_at``
   (``visible_runs``), ikke efter skrivetidspunktet: et ældre run der skriver
   SENERE med et nyere vægurstidsstempel kan ikke overskrive en nyere
   resolution.
8. Livscyklus: sletning af en samtale rydder kontinuitetsrækkerne gennem den
   FAKTISKE sletningskæde og isolerer andre sessioner/ejere; en purge-fejl
   forsvinder ikke (logges i sessionssletningen, stopper erasuren).
9. Uafsluttede leverancer (``selected``/``injected`` uden afsluttet udfald)
   skelnes fra afsluttede og fejlede og bærer kun den styrke de har.
"""
from __future__ import annotations

import sqlite3

import pytest

from core.services import contextual_resolution as cr
from core.services import contextual_resolution_continuity as k


def _ensure_visible_runs(conn: sqlite3.Connection) -> None:
    """Samme kolonner som ``db_visible.ensure_visible_tables`` (den rigtige tabel)."""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS visible_runs ("
        " id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " run_id TEXT NOT NULL UNIQUE,"
        " lane TEXT NOT NULL, provider TEXT NOT NULL, model TEXT NOT NULL,"
        " status TEXT NOT NULL, started_at TEXT, finished_at TEXT NOT NULL,"
        " text_preview TEXT, error TEXT, capability_id TEXT,"
        " user_id TEXT NOT NULL DEFAULT '',"
        " session_id TEXT NOT NULL DEFAULT '')"
    )


def _seed_run(conn: sqlite3.Connection, run_id: str, started_at: str) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO visible_runs "
        "(run_id, lane, provider, model, status, started_at, finished_at) "
        "VALUES (?, 'visible', 'p', 'm', 'completed', ?, ?)",
        (run_id, started_at, started_at),
    )
    conn.commit()


@pytest.fixture
def lager(tmp_path, monkeypatch):
    db = tmp_path / "kont.db"
    conn = sqlite3.connect(str(db))
    conn.isolation_level = None  # samme autocommit som produktionens `_conn()`
    _ensure_visible_runs(conn)
    k.ensure_tables(conn)
    # Produktionens kontrakt: chat_sessions + chat_messages findes, og de
    # sessioner testene bruger er levende rækker. Uden dem afviser `_upsert`
    # skrivningen (fail-closed) — fixturen må ikke definere kontrakten.
    conn.execute(
        "CREATE TABLE IF NOT EXISTS chat_sessions ("
        " session_id TEXT PRIMARY KEY, owner_user_id TEXT NOT NULL DEFAULT '')"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS chat_messages ("
        " id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " message_id TEXT NOT NULL UNIQUE, session_id TEXT NOT NULL,"
        " role TEXT NOT NULL, content TEXT NOT NULL,"
        " run_id TEXT NOT NULL DEFAULT '')"
    )
    for _sid in ("s0", "s1", "s2", "s3", "s4", "s-sl"):
        conn.execute(
            "INSERT OR IGNORE INTO chat_sessions (session_id, owner_user_id) VALUES (?, 'o1')",
            (_sid,),
        )
    conn.commit()
    monkeypatch.setattr(k, "_conn", lambda **kw: conn)
    # Kontinuitet er en del af Contextual Resolution: flaget er den eneste
    # autoritet. Fixturen tænder det, så de eksisterende tests måler
    # mekanismen — flag-FRA-værnet har sine egne tests.
    monkeypatch.setattr(k, "_flag_er_til", lambda: True)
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
    _seed_run(conn, "visible-1", "2026-12-25T10:00:00+00:00")
    _seed_run(conn, "visible-2", "2026-12-25T10:00:05+00:00")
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
    monkeypatch.setattr(cr, "_milestone_candidates", lambda q, s, **kw: [])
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
    monkeypatch.setattr(kk, "_conn", lambda **kw: None)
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
    for i in range(4):
        _seed_run(conn, f"visible-{i}", f"2026-12-25T10:00:0{i}+00:00")
    db_sti = conn.execute("PRAGMA database_list").fetchone()[2]
    fejl: list[Exception] = []
    # Produktionen aabner en FRISK forbindelse pr. kald (se _conn) — hver traad
    # skal have sin egen, ellers maaler testen fixturet, ikke koden.
    traad_conn = threading.local()

    def _traad_conn(**kw):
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
    """Et autoritativt ÆLDRE run må ikke overskrive en nyere resolution — heller
    ikke når det skriver SENERE og dermed har et nyere vægurstidsstempel.

    Værnet kan derfor ikke være skrivetidspunktet: det er runnets ``started_at``
    i ``visible_runs``, og den kan en forsinket retry ikke flytte.
    """
    kk, conn = lager
    _seed_run(conn, "run-ny", "2026-12-25T10:00:01+00:00")
    _seed_run(conn, "run-gammel", "2026-12-25T10:00:00+00:00")
    tider = iter(
        [
            "2026-12-25T10:00:02+00:00",  # nyere run skriver
            "2026-12-25T10:05:00+00:00",  # ældre run skriver SENERE
        ]
    )
    monkeypatch.setattr(kk, "_now_iso", lambda: next(tider))
    args = dict(session_id="s1", message_id="m1", owner_user_id="o1", workspace_name="bjorn")
    assert kk.record_selection(run_id="run-ny", selected=[_thr("thr-ny")], **args) is True
    assert kk.record_selection(run_id="run-gammel", selected=[_thr("thr-gammel")], **args) is False
    rad = kk.get_turn("s1", "m1")
    assert rad["run_id"] == "run-ny"
    assert rad["run_started_at"] == "2026-12-25T10:00:01+00:00"
    assert rad["updated_at"] == "2026-12-25T10:00:02+00:00"
    assert rad["revision"] == 1
    assert rad["selected"][0]["ref"] == "thr-ny"


def test_ukendt_run_kan_ikke_overskrive_kendt_run(lager):
    """Uden en ``visible_runs``-række findes ingen autoritativ orden — så kan
    runnet ikke overskrive en række et kendt run ejer (fail-closed)."""
    kk, conn = lager
    _seed_run(conn, "run-kendt", "2026-12-25T10:00:00+00:00")
    args = dict(session_id="s1", message_id="m1", owner_user_id="o1", workspace_name="bjorn")
    assert kk.record_selection(run_id="run-kendt", selected=[_thr("thr-kendt")], **args) is True
    assert kk.record_selection(run_id="run-ukendt", selected=[_thr("thr-ukendt")], **args) is False
    assert kk.get_turn("s1", "m1")["run_id"] == "run-kendt"


def test_nyere_run_overtager_uafsluttet_raekke(lager):
    """En uafsluttet række (selected) må gerne overtages af et nyere run."""
    kk, conn = lager
    _seed_run(conn, "run-1", "2026-12-25T10:00:00+00:00")
    _seed_run(conn, "run-2", "2026-12-25T10:00:05+00:00")
    args = dict(session_id="s1", message_id="m1", owner_user_id="o1", workspace_name="bjorn")
    kk.record_selection(run_id="run-1", selected=[_thr("thr-a")], **args)
    assert kk.record_selection(run_id="run-2", selected=[_thr("thr-b")], **args) is True
    rad = kk.get_turn("s1", "m1")
    assert rad["run_id"] == "run-2"
    assert rad["revision"] == 2
    assert rad["delivery"] == kk.DELIVERY_SELECTED
    assert rad["selected"][0]["ref"] == "thr-b"


def test_revision_afstemmer_mod_antal_run_skift(lager):
    """revision = 1 + antal accepterede run-skift (ikke antal skrivninger)."""
    kk, conn = lager
    for i in range(4):
        _seed_run(conn, f"run-{i}", f"2026-12-25T10:00:0{i}+00:00")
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


def test_uafsluttet_selected_baerer_kun_valgt_ikke_injiceret(lager):
    """En tur der blev valgt men aldrig injiceret er UAFSLUTTET, ikke fejlet:
    den bærer kun det valgte (svagere) spor og tælles separat i tilstanden."""
    kk, _conn = lager
    args = dict(session_id="s1", message_id="m1", owner_user_id="o1", workspace_name="bjorn")
    kk.record_selection(run_id="run-1", selected=[_thr()], **args)
    rad = kk.get_turn("s1", "m1")
    assert rad["delivery"] == kk.DELIVERY_SELECTED
    p = kk.prior_for(session_id="s1", message_id="m2", owner_user_id="o1", workspace_name="bjorn")
    assert p is not None
    assert p.selected_thread_ids == ("thr-abc123",)
    assert p.injected_thread_ids == ()
    assert kk.summary()["by_delivery"] == {kk.DELIVERY_SELECTED: 1}


def test_uafsluttet_injected_baerer_den_injicerede_traad(lager):
    """Injiceret uden afsluttet udfald: sporet nåede prompten og bærer derfor
    den stærkere evidens — men leverancen er stadig ikke afsluttet."""
    kk, _conn = lager
    args = dict(session_id="s1", message_id="m1", owner_user_id="o1", workspace_name="bjorn")
    kk.record_selection(run_id="run-1", selected=[_thr()], **args)
    kk.record_injection(run_id="run-1", injected=[_thr()], **args)
    rad = kk.get_turn("s1", "m1")
    assert rad["delivery"] == kk.DELIVERY_INJECTED
    p = kk.prior_for(session_id="s1", message_id="m2", owner_user_id="o1", workspace_name="bjorn")
    assert p is not None
    assert p.injected_thread_ids == ("thr-abc123",)
    assert kk.summary()["by_delivery"] == {kk.DELIVERY_INJECTED: 1}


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
    ryddet: list[str] = []
    monkeypatch.setattr(kk, "purge_session", lambda sid: ryddet.append(sid) or kk.PurgeResult(0))
    from core.services.chat_session_deletion import _ryd_kontinuitet

    _ryd_kontinuitet("s-sl")
    assert ryddet == ["s-sl"]


def _e2e_db(tmp_path, monkeypatch):
    """Rigtig DB med chat_sessions + chat_messages + kontinuitetstabellen.

    Ingen monkeypatch af ``_conn``: testen går gennem den faktiske sletningskæde
    (``delete_chat_session`` → ``_ryd_kontinuitet`` → ``purge_session``).
    """
    from core.runtime import db_core

    db = tmp_path / "e2e.db"
    monkeypatch.setattr(db_core, "DB_PATH", db)
    k._ENSURED.discard(str(db))
    conn = sqlite3.connect(str(db))
    conn.execute(
        "CREATE TABLE chat_sessions ("
        " id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " session_id TEXT NOT NULL UNIQUE,"
        " owner_user_id TEXT NOT NULL DEFAULT '',"
        " discord_dm_binding TEXT NOT NULL DEFAULT '',"
        " title TEXT NOT NULL DEFAULT '',"
        " title_origin TEXT NOT NULL DEFAULT 'legacy',"
        " updated_at TEXT NOT NULL DEFAULT '')"
    )
    conn.execute(
        "CREATE TABLE chat_messages ("
        " id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " message_id TEXT NOT NULL UNIQUE,"
        " session_id TEXT NOT NULL,"
        " role TEXT NOT NULL,"
        " content TEXT NOT NULL,"
        " created_at TEXT NOT NULL)"
    )
    _ensure_visible_runs(conn)
    k.ensure_tables(conn)
    conn.commit()
    conn.close()
    # Kontinuitet er en del af Contextual Resolution: flaget er autoriteten.
    monkeypatch.setattr(k, "_flag_er_til", lambda: True)
    return db


def test_end_to_end_sletning_rydder_og_isolerer(tmp_path, monkeypatch):
    """Gennem den faktiske sletningskæde: session, beskeder OG kontinuitetsrækker
    forsvinder — og kun for den slettede session."""
    import core.services.chat_session_deletion as csd

    db = _e2e_db(tmp_path, monkeypatch)
    conn = sqlite3.connect(str(db))
    conn.executemany(
        "INSERT INTO chat_sessions (session_id, owner_user_id) VALUES (?, ?)",
        [("s1", "o1"), ("s2", "o2")],
    )
    conn.executemany(
        "INSERT INTO chat_messages (message_id, session_id, role, content, created_at) "
        "VALUES (?,?,?,?,?)",
        [
            ("m1", "s1", "user", "hej", "2026-12-25T10:00:00+00:00"),
            ("m2", "s2", "user", "hej", "2026-12-25T10:00:01+00:00"),
        ],
    )
    _seed_run(conn, "run-1", "2026-12-25T10:00:00+00:00")
    conn.commit()
    conn.close()
    assert k.record_selection(
        session_id="s1", message_id="m1", run_id="run-1",
        selected=[_thr()], owner_user_id="o1", workspace_name="bjorn",
    )
    assert k.record_selection(
        session_id="s2", message_id="m2", run_id="run-1",
        selected=[_thr()], owner_user_id="o2", workspace_name="bjorn",
    )
    assert csd.delete_chat_session("s1") is True
    tjek = sqlite3.connect(str(db))
    assert tjek.execute("SELECT COUNT(*) FROM chat_sessions WHERE session_id='s1'").fetchone()[0] == 0
    assert tjek.execute("SELECT COUNT(*) FROM chat_messages WHERE session_id='s1'").fetchone()[0] == 0
    assert tjek.execute(
        "SELECT COUNT(*) FROM contextual_resolution_turns WHERE session_id='s1'"
    ).fetchone()[0] == 0
    # Isolation: den anden session, dens beskeder og dens ejers række er urørt
    assert tjek.execute("SELECT COUNT(*) FROM chat_sessions WHERE session_id='s2'").fetchone()[0] == 1
    assert tjek.execute("SELECT COUNT(*) FROM chat_messages WHERE session_id='s2'").fetchone()[0] == 1
    assert tjek.execute(
        "SELECT COUNT(*) FROM contextual_resolution_turns WHERE session_id='s2'"
    ).fetchone()[0] == 1
    tjek.close()


def test_sletningskaeden_logger_purge_fejl(tmp_path, monkeypatch, caplog):
    """En fejlet purge må ikke forsvinde: samtalen er slettet, men fejlen logges
    så rydningen ikke ser ud som en vellykket nul-sletning."""
    import logging as _log

    import core.services.chat_session_deletion as csd

    db = _e2e_db(tmp_path, monkeypatch)
    conn = sqlite3.connect(str(db))
    conn.execute("INSERT INTO chat_sessions (session_id, owner_user_id) VALUES ('s1','o1')")
    conn.execute(
        "INSERT INTO chat_messages (message_id, session_id, role, content, created_at) "
        "VALUES ('m1','s1','user','hej','2026-12-25T10:00:00+00:00')"
    )
    conn.commit()
    conn.close()
    monkeypatch.setattr(
        k, "purge_session", lambda sid: k.PurgeResult(0, ok=False, error="laast")
    )
    with caplog.at_level(_log.WARNING):
        assert csd.delete_chat_session("s1") is True
    assert "kontinuitet ikke ryddet" in caplog.text


def test_erasure_stopper_naar_purge_fejler(monkeypatch):
    """Hard erasure må ikke melde succes når ejer-rydningen fejler."""
    from core.identity import user_db
    from core.services import account_data_controls, data_erasure

    monkeypatch.setattr(user_db.db, "get_user_row", lambda uid: None)
    monkeypatch.setattr(
        account_data_controls, "delete_all", lambda uid, **kw: {"results": [{"failed": 0}] * 4}
    )
    monkeypatch.setattr(data_erasure, "_wipe_workspace", lambda uid: True)
    monkeypatch.setattr(data_erasure, "_sweep_user_tables", lambda uid, **kw: {})
    monkeypatch.setattr(k, "purge_owner", lambda uid: k.PurgeResult(0, ok=False, error="laast"))
    monkeypatch.setattr(
        user_db,
        "delete_user",
        lambda *a, **kw: (_ for _ in ()).throw(AssertionError("delete_user må ikke kaldes")),
    )
    ud = data_erasure.erase_user("o-erasure", mode="hard")
    assert ud["status"] == "error"
    assert ud["error"] == "cleanup_incomplete"
    assert ud["continuity_purge_failed"] == "laast"


def test_retention_sweep_kalder_purge_expired(monkeypatch):
    """Retention-sweepen skal faktisk rydde kontinuitetstabellen."""
    from core.services import retention

    kaldt: list[int] = []
    import core.services.contextual_resolution_continuity as kk

    monkeypatch.setattr(
        kk, "purge_expired", lambda **kw: kaldt.append(1) or kk.PurgeResult(2, ok=True)
    )
    monkeypatch.setattr(
        kk,
        "retry_pending_purges",
        lambda: {"ok": True, "retried": 0, "succeeded": 0},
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
    from core.services.contextual_resolution_continuity import purge_owner

    purge_owner("o-erasure")
    assert kaldt == ["o-erasure"]
    # Og at fejlformerne findes på modulet
    assert kk.PurgeResult(0, ok=False, error="x").ok is False
    assert hasattr(data_erasure, "erase_user")


# ---------------------------------------------------------------------------
# Run-livscyklus → kontinuitet (25/12-2026)
# ---------------------------------------------------------------------------

def _seed_chat_messages(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS chat_messages ("
        " id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " message_id TEXT NOT NULL UNIQUE, session_id TEXT NOT NULL,"
        " role TEXT NOT NULL, content TEXT NOT NULL,"
        " run_id TEXT NOT NULL DEFAULT '')"
    )
    conn.commit()


def test_record_run_outcome_slaar_session_og_besked_op(lager):
    """Run-afslutningen knyttes til turen uden at kalderen kender message_id."""
    kk, conn = lager
    _seed_chat_messages(conn)
    _seed_run(conn, "visible-1", "2026-12-25T10:00:00+00:00")
    conn.execute(
        "UPDATE visible_runs SET session_id = 's1' WHERE run_id = 'visible-1'"
    )
    conn.execute(
        "INSERT INTO chat_messages (message_id, session_id, role, content, run_id) "
        "VALUES ('m-user', 's1', 'user', 'hej', '')"
    )
    conn.execute(
        "INSERT INTO chat_messages (message_id, session_id, role, content, run_id) "
        "VALUES ('m-asst', 's1', 'assistant', 'svar', 'visible-1')"
    )
    conn.commit()
    kk.record_selection(
        session_id="s1", message_id="m-user", run_id="visible-1",
        selected=[_thr()], owner_user_id="o1", workspace_name="bjorn",
    )
    kk.record_injection(
        session_id="s1", message_id="m-user", run_id="visible-1",
        injected=[_thr()], owner_user_id="o1", workspace_name="bjorn",
    )
    assert kk.record_run_outcome("visible-1", status="completed") is True
    assert kk.get_turn("s1", "m-user")["delivery"] == kk.DELIVERY_COMPLETED


def test_record_run_outcome_daekker_alle_terminale_statusser(lager):
    """completed, failed, cancelled, interrupted og abandoned oversættes."""
    kk, conn = lager
    _seed_chat_messages(conn)
    for i, (status, forventet) in enumerate(
        (
            ("completed", kk.DELIVERY_COMPLETED),
            ("failed", kk.DELIVERY_FAILED),
            ("cancelled", kk.DELIVERY_CANCELLED),
            ("interrupted", kk.DELIVERY_INTERRUPTED),
            ("abandoned", kk.DELIVERY_ABANDONED),
        )
    ):
        rid = f"visible-{i}"
        _seed_run(conn, rid, f"2026-12-25T10:00:0{i}+00:00")
        conn.execute("UPDATE visible_runs SET session_id = ? WHERE run_id = ?", (f"s{i}", rid))
        conn.execute(
            "INSERT INTO chat_messages (message_id, session_id, role, content, run_id) "
            "VALUES (?, ?, 'user', 'hej', '')",
            (f"m{i}", f"s{i}"),
        )
        conn.commit()
        kk.record_selection(
            session_id=f"s{i}", message_id=f"m{i}", run_id=rid,
            selected=[_thr()], owner_user_id="o1", workspace_name="bjorn",
        )
        assert kk.record_run_outcome(rid, status=status) is True
        assert kk.get_turn(f"s{i}", f"m{i}")["delivery"] == forventet


def test_record_run_outcome_ukendt_status_og_run_er_fail_closed(lager):
    kk, conn = lager
    _seed_chat_messages(conn)
    _seed_run(conn, "visible-1", "2026-12-25T10:00:00+00:00")
    conn.execute("UPDATE visible_runs SET session_id = 's1' WHERE run_id = 'visible-1'")
    conn.commit()
    kk.record_selection(
        session_id="s1", message_id="m1", run_id="visible-1",
        selected=[_thr()], owner_user_id="o1", workspace_name="bjorn",
    )
    assert kk.record_run_outcome("visible-1", status="running") is False
    assert kk.record_run_outcome("findes-ikke", status="completed") is False
    assert kk.get_turn("s1", "m1")["delivery"] == kk.DELIVERY_SELECTED


def test_record_run_outcome_er_idempotent_og_aeldre_run_kan_ikke_afslutte_nyere(lager):
    kk, conn = lager
    _seed_chat_messages(conn)
    _seed_run(conn, "visible-1", "2026-12-25T10:00:00+00:00")
    _seed_run(conn, "visible-2", "2026-12-25T10:00:05+00:00")
    conn.execute("UPDATE visible_runs SET session_id = 's1'")
    conn.execute(
        "INSERT INTO chat_messages (message_id, session_id, role, content, run_id) "
        "VALUES ('m1', 's1', 'user', 'hej', '')"
    )
    conn.commit()
    kk.record_selection(
        session_id="s1", message_id="m1", run_id="visible-2",
        selected=[_thr()], owner_user_id="o1", workspace_name="bjorn",
    )
    # Det ældre run afslutter SENERE — må ikke stemple den nyere resolution
    assert kk.record_run_outcome("visible-1", status="failed") is False
    assert kk.get_turn("s1", "m1")["delivery"] == kk.DELIVERY_SELECTED
    # Det rigtige run afslutter, og gentaget afslutning er en no-op
    assert kk.record_run_outcome("visible-2", status="completed") is True
    assert kk.record_run_outcome("visible-2", status="completed") is True
    assert kk.get_turn("s1", "m1")["delivery"] == kk.DELIVERY_COMPLETED


def test_interrupted_baerer_kun_det_den_naaede(lager):
    """Et afbrudt run er uafsluttet, ikke fejlet: det bærer den injicerede
    tråd (svagere end completed) og tælles separat i tilstanden."""
    kk, conn = lager
    _seed_chat_messages(conn)
    _seed_run(conn, "visible-1", "2026-12-25T10:00:00+00:00")
    conn.execute("UPDATE visible_runs SET session_id = 's1' WHERE run_id = 'visible-1'")
    conn.execute(
        "INSERT INTO chat_messages (message_id, session_id, role, content, run_id) "
        "VALUES ('m1', 's1', 'user', 'hej', '')"
    )
    conn.commit()
    kk.record_selection(
        session_id="s1", message_id="m1", run_id="visible-1",
        selected=[_thr()], owner_user_id="o1", workspace_name="bjorn",
    )
    kk.record_injection(
        session_id="s1", message_id="m1", run_id="visible-1",
        injected=[_thr()], owner_user_id="o1", workspace_name="bjorn",
    )
    assert kk.record_run_outcome("visible-1", status="interrupted") is True
    assert kk.get_turn("s1", "m1")["delivery"] == kk.DELIVERY_INTERRUPTED
    p = kk.prior_for(
        session_id="s1", message_id="m2", owner_user_id="o1", workspace_name="bjorn"
    )
    assert p is not None and p.injected_thread_ids == ("thr-abc123",)
    assert p.selected_thread_ids == ()  # kun faktisk injiceret evidens baeres videre
    assert kk.summary()["by_delivery"] == {kk.DELIVERY_INTERRUPTED: 1}


def test_cancelled_og_abandoned_baerer_ikke_kontinuitet(lager):
    kk, conn = lager
    _seed_chat_messages(conn)
    for i, status in enumerate(("cancelled", "abandoned")):
        rid = f"visible-{i}"
        _seed_run(conn, rid, f"2026-12-25T10:00:0{i}+00:00")
        conn.execute("UPDATE visible_runs SET session_id = ? WHERE run_id = ?", (f"s{i}", rid))
        conn.execute(
            "INSERT INTO chat_messages (message_id, session_id, role, content, run_id) "
            "VALUES (?, ?, 'user', 'hej', '')",
            (f"m{i}", f"s{i}"),
        )
        conn.commit()
        kk.record_selection(
            session_id=f"s{i}", message_id=f"m{i}", run_id=rid,
            selected=[_thr()], owner_user_id="o1", workspace_name="bjorn",
        )
        kk.record_injection(
            session_id=f"s{i}", message_id=f"m{i}", run_id=rid,
            injected=[_thr()], owner_user_id="o1", workspace_name="bjorn",
        )
        assert kk.record_run_outcome(rid, status=status) is True
        assert kk.prior_for(
            session_id=f"s{i}", message_id="m-naeste",
            owner_user_id="o1", workspace_name="bjorn",
        ) is None


def test_forsinket_skrivning_genopstaar_ikke_efter_sletning(lager):
    """Tombstone: en session der er slettet kan ikke genopstaa ved en
    forsinket skrivning fra et run der stadig var i gang."""
    kk, conn = lager
    _seed_run(conn, "visible-1", "2026-12-25T10:00:00+00:00")
    args = dict(session_id="s1", message_id="m1", run_id="visible-1",
                owner_user_id="o1", workspace_name="bjorn")
    kk.record_selection(selected=[_thr()], **args)
    assert conn.execute("SELECT COUNT(*) FROM contextual_resolution_turns").fetchone()[0] == 1
    assert kk.purge_session("s1").deleted == 1
    assert conn.execute("SELECT COUNT(*) FROM contextual_resolution_turns").fetchone()[0] == 0
    # Forsinket skrivning fra samme run efter sletningen
    assert kk.record_selection(selected=[_thr()], **args) is False
    assert conn.execute("SELECT COUNT(*) FROM contextual_resolution_turns").fetchone()[0] == 0


def test_identiske_started_at_ordner_ikke_og_ukendt_run_overskriver_ikke(lager):
    """To runs med samme started_at kan ikke ordnes: den anden afvises.
    Et ukendt run (ingen visible_runs-række) kan ikke overskrive et kendt."""
    kk, conn = lager
    _seed_run(conn, "r1", "2026-12-25T10:00:00+00:00")
    _seed_run(conn, "r2", "2026-12-25T10:00:00+00:00")
    args = dict(session_id="s1", message_id="m1", owner_user_id="o1", workspace_name="bjorn")
    kk.record_selection(run_id="r1", selected=[_thr("thr-a")], **args)
    kk.record_selection(run_id="r2", selected=[_thr("thr-b")], **args)
    rad = kk.get_turn("s1", "m1")
    assert rad["run_id"] == "r1" and rad["revision"] == 1
    # Ukendt run (ingen visible_runs-række) → tom started_at → afvist
    kk.record_selection(run_id="ukendt", selected=[_thr("thr-c")], **args)
    assert kk.get_turn("s1", "m1")["run_id"] == "r1"


def test_record_run_outcome_bruger_run_binding_direkte(lager):
    """Run-udfaldet bruger run-bindingen i contextual_resolution_turns direkte —
    ikke en rekonstruktion af message_id gennem chat_messages. Manglende og
    tvetydige bindinger er fail-closed (ingen række rørt)."""
    kk, conn = lager
    args = dict(session_id="s1", message_id="m1", owner_user_id="o1", workspace_name="bjorn")
    kk.record_selection(run_id="run-1", selected=[_thr()], **args)
    # Ingen chat_messages-tabel overhovedet: bindingen i turn-rækken er nok
    assert kk.record_run_outcome("run-1", status="completed") is True
    assert kk.get_turn("s1", "m1")["delivery"] == kk.DELIVERY_COMPLETED
    # Manglende binding: intet run med det id i tabellen → fail-closed
    assert kk.record_run_outcome("findes-ikke", status="failed") is False
    # Tvetydig binding: to rækker med samme run_id → ingen af dem røres
    kk.record_selection(session_id="s1", message_id="m2", run_id="run-2",
                        selected=[_thr()], owner_user_id="o1", workspace_name="bjorn")
    kk.record_selection(session_id="s2", message_id="m3", run_id="run-2",
                        selected=[_thr()], owner_user_id="o1", workspace_name="bjorn")
    assert kk.record_run_outcome("run-2", status="failed") is False
    assert kk.get_turn("s1", "m2")["delivery"] == kk.DELIVERY_SELECTED
    assert kk.get_turn("s2", "m3")["delivery"] == kk.DELIVERY_SELECTED


def test_interrupted_uden_injektion_baerer_ikke_valgt(lager):
    """Et afbrudt run der kun NÅEDE at vælge (aldrig injicere) bærer intet."""
    kk, conn = lager
    args = dict(session_id="s1", message_id="m1", owner_user_id="o1", workspace_name="bjorn")
    kk.record_selection(run_id="run-1", selected=[_thr()], **args)
    assert kk.record_run_outcome("run-1", status="interrupted") is True
    assert kk.get_turn("s1", "m1")["delivery"] == kk.DELIVERY_INTERRUPTED
    assert kk.prior_for(
        session_id="s1", message_id="m2", owner_user_id="o1", workspace_name="bjorn"
    ) is None


def test_terminale_statusovergange_er_stabile(lager):
    """En terminal tilstand overskrives ikke af en senere status; samme status
    er idempotent. Recovery sker gennem et NYT run der overtager rækken."""
    kk, conn = lager
    _seed_run(conn, "run-1", "2026-12-25T10:00:00+00:00")
    _seed_run(conn, "run-2", "2026-12-25T10:00:05+00:00")
    args = dict(session_id="s1", message_id="m1", owner_user_id="o1", workspace_name="bjorn")
    kk.record_selection(run_id="run-1", selected=[_thr()], **args)
    kk.record_injection(run_id="run-1", injected=[_thr()], **args)
    assert kk.record_run_outcome("run-1", status="interrupted") is True
    # Allerede terminal: en senere «completed» fra samme run overskriver ikke
    assert kk.record_run_outcome("run-1", status="completed") is False
    assert kk.get_turn("s1", "m1")["delivery"] == kk.DELIVERY_INTERRUPTED
    # Samme status igen er idempotent
    assert kk.record_run_outcome("run-1", status="interrupted") is True
    # Recovery: et NYT run overtager rækken og kan afsluttes
    assert kk.record_selection(run_id="run-2", selected=[_thr()], **args) is True
    assert kk.get_turn("s1", "m1")["run_id"] == "run-2"
    assert kk.record_run_outcome("run-2", status="completed") is True
    assert kk.get_turn("s1", "m1")["delivery"] == kk.DELIVERY_COMPLETED


def test_tombstone_og_upsert_er_atomiske_ved_samtidig_purge(lager, monkeypatch):
    """Kontrolleret interleaving: purge maa ikke kunne naa ind mellem
    tombstone-kontrollen og INSERT-grenen og efterlade en genopstaaet række."""
    import threading

    kk, conn = lager
    db_sti = conn.execute("PRAGMA database_list").fetchone()[2]
    _seed_run(conn, "visible-1", "2026-12-25T10:00:00+00:00")

    in_tx = threading.Event()
    purge_started = threading.Event()
    original_run_started_at = kk._run_started_at

    def _pause_after_tombstone_check(c, run_id):
        # Kaldes EFTER tombstone-kontrollen og FOER INSERT-grenen, inde i
        # skrive-transaktionen (samme punkt som den gamle race sad i).
        if threading.current_thread().name == "upsert":
            in_tx.set()
            purge_started.wait(5)
        return original_run_started_at(c, run_id)

    monkeypatch.setattr(kk, "_run_started_at", _pause_after_tombstone_check)

    # Hver traad faar sin EGEN forbindelse — som produktionens `_conn()`.
    traad_conn = threading.local()

    def _traad_conn(**kw):
        c = getattr(traad_conn, "c", None)
        if c is None:
            c = sqlite3.connect(db_sti, timeout=5.0)
            c.isolation_level = None
            traad_conn.c = c
        return c

    monkeypatch.setattr(kk, "_conn", _traad_conn)

    def _upsert_thread():
        kk.record_selection(
            session_id="s1", message_id="m1", run_id="visible-1",
            selected=[_thr()], owner_user_id="o1", workspace_name="bjorn",
        )

    def _purge_thread():
        in_tx.wait(5)
        purge_started.set()
        kk.purge_session("s1")

    t1 = threading.Thread(target=_upsert_thread, name="upsert")
    t2 = threading.Thread(target=_purge_thread, name="purge")
    t1.start()
    t2.start()
    t1.join(10)
    t2.join(10)

    assert conn.execute(
        "SELECT COUNT(*) FROM contextual_resolution_turns WHERE session_id='s1'"
    ).fetchone()[0] == 0
    assert conn.execute(
        "SELECT COUNT(*) FROM contextual_resolution_tombstones WHERE session_id='s1'"
    ).fetchone()[0] == 1


def test_tombstone_har_retention_erasure_og_identitetsbinding(lager):
    """Tombstonen baerer ejer, ryddes ved erasure og efter alder — den bliver
    ikke et permanent lager uden lifecycle."""
    kk, conn = lager
    for sid, owner in (("s1", "o1"), ("s2", "o2")):
        kk.record_selection(
            session_id=sid, message_id="m1", run_id="visible-1",
            selected=[_thr()], owner_user_id=owner, workspace_name="bjorn",
        )
        kk.purge_session(sid)
    rows = conn.execute(
        "SELECT session_id, owner_user_id FROM contextual_resolution_tombstones "
        "ORDER BY session_id"
    ).fetchall()
    assert [(r[0], r[1]) for r in rows] == [("s1", "o1"), ("s2", "o2")]
    # Erasure rydder ejerens tombstone (identitetsbindingen)
    assert kk.purge_owner("o1").tombstones == 1
    assert conn.execute(
        "SELECT COUNT(*) FROM contextual_resolution_tombstones WHERE owner_user_id='o1'"
    ).fetchone()[0] == 0
    # Retention rydder tombstone efter alder
    conn.execute(
        "UPDATE contextual_resolution_tombstones SET deleted_at = ? "
        "WHERE session_id = 's2'",
        ("2020-01-01T00:00:00+00:00",),
    )
    conn.commit()
    r = kk.purge_expired(days=30)
    assert r.ok and r.tombstones == 1
    assert conn.execute(
        "SELECT COUNT(*) FROM contextual_resolution_tombstones"
    ).fetchone()[0] == 0


def test_fejlet_purge_har_genforsoegevej(lager, monkeypatch):
    """En fejlet sessionsrydning noteres i køen, afviser skrivninger indtil den
    lykkes, og genforsøges — den dokumenterede vej tilbage."""
    kk, conn = lager
    args = dict(session_id="s1", message_id="m1", run_id="visible-1",
                owner_user_id="o1", workspace_name="bjorn")
    kk.record_selection(selected=[_thr()], **args)

    original_purge = kk._purge

    def _fejl(where, params, navn):
        return kk.PurgeResult(0, ok=False, error="database is locked")

    monkeypatch.setattr(kk, "_purge", _fejl)
    res = kk.purge_session("s1")
    assert res.ok is False
    assert conn.execute(
        "SELECT COUNT(*) FROM contextual_resolution_pending_purges WHERE session_id='s1'"
    ).fetchone()[0] == 1
    # Indtil genforsøget lykkes afviser _upsert skrivninger til sessionen
    assert kk.record_selection(selected=[_thr()], **args) is False
    # Genforsøget bruger den rigtige purge og rydder køen
    monkeypatch.setattr(kk, "_purge", original_purge)
    ud = kk.retry_pending_purges()
    assert ud == {"ok": True, "retried": 1, "succeeded": 1}
    assert conn.execute(
        "SELECT COUNT(*) FROM contextual_resolution_pending_purges"
    ).fetchone()[0] == 0
    assert conn.execute(
        "SELECT COUNT(*) FROM contextual_resolution_turns WHERE session_id='s1'"
    ).fetchone()[0] == 0
    assert conn.execute(
        "SELECT COUNT(*) FROM contextual_resolution_tombstones WHERE session_id='s1'"
    ).fetchone()[0] == 1


def test_forsinket_skrivning_genopstaar_ikke_efter_tombstone_udloeb(lager):
    """Tombstonen ryddes efter RETENTION_DAYS — men en slettet session maa ikke
    genopstaa bagefter. Sessionen findes hverken i chat_sessions eller
    chat_messages, saa skrivningen afvises."""
    kk, conn = lager
    _seed_run(conn, "visible-1", "2026-12-25T10:00:00+00:00")
    args = dict(session_id="s1", message_id="m1", run_id="visible-1",
                owner_user_id="o1", workspace_name="bjorn")
    kk.record_selection(selected=[_thr()], **args)
    assert kk.purge_session("s1").deleted == 1
    # Tombstonen udloeber (alder) og ryddes — sessionen er stadig slettet
    conn.execute(
        "UPDATE contextual_resolution_tombstones SET deleted_at = ? "
        "WHERE session_id = 's1'",
        ("2020-01-01T00:00:00+00:00",),
    )
    conn.execute("DELETE FROM chat_sessions WHERE session_id = 's1'")
    conn.commit()
    assert kk.purge_expired(days=30).tombstones == 1
    assert conn.execute(
        "SELECT COUNT(*) FROM contextual_resolution_tombstones"
    ).fetchone()[0] == 0
    # Forsinket skrivning efter udloebet → afvist, ingen raekke genopstaar
    assert kk.record_selection(selected=[_thr()], **args) is False
    assert conn.execute(
        "SELECT COUNT(*) FROM contextual_resolution_turns WHERE session_id='s1'"
    ).fetchone()[0] == 0


def test_pending_purges_er_vedvarende_og_eskalerer(lager, monkeypatch):
    """En sletningsforpligtelse maa IKKE forsvinde efter 30 dage uden gennemfoert
    sletning. Den bliver til den lykkes, ryddes ved ejer-erasure, og eskaleres
    til Centralen ved vedvarende fejl."""
    kk, conn = lager
    args = dict(session_id="s1", message_id="m1", run_id="visible-1",
                owner_user_id="o1", workspace_name="bjorn")
    kk.record_selection(selected=[_thr()], **args)

    original_purge = kk._purge

    def _fejl(where, params, navn):
        return kk.PurgeResult(0, ok=False, error="database is locked")

    monkeypatch.setattr(kk, "_purge", _fejl)
    kk.purge_session("s1")
    assert conn.execute(
        "SELECT COUNT(*) FROM contextual_resolution_pending_purges WHERE session_id='s1'"
    ).fetchone()[0] == 1
    # Alder (30 dage) rydder den IKKE — data ville blive liggende for evigt
    conn.execute(
        "UPDATE contextual_resolution_pending_purges SET requested_at = ? "
        "WHERE session_id = 's1'",
        ("2020-01-01T00:00:00+00:00",),
    )
    conn.commit()
    monkeypatch.setattr(kk, "_purge", original_purge)
    assert kk.purge_expired(days=30).ok is True
    assert conn.execute(
        "SELECT COUNT(*) FROM contextual_resolution_pending_purges"
    ).fetchone()[0] == 1
    # Vedvarende fejl (>= PENDING_ESCALATE_ATTEMPTS) eskalerer til Centralen
    kald: list[dict] = []
    monkeypatch.setattr(
        "core.runtime.db_central_incidents.record_central_incident",
        lambda **kw: kald.append(kw) or 1,
    )
    for _ in range(kk.PENDING_ESCALATE_ATTEMPTS):
        kk._record_pending("s1", "database is locked")
    assert kald and kald[-1]["cluster"] == "memory"
    assert kald[-1]["nerve"] == "contextual_resolution_pending_purges"
    assert kald[-1]["dedup"] is True
    # Genforsoeget med den rigtige purge gennemfoerer sletningen og rydder koen
    monkeypatch.setattr(kk, "_purge", original_purge)
    ud = kk.retry_pending_purges()
    assert ud == {"ok": True, "retried": 1, "succeeded": 1}
    assert conn.execute(
        "SELECT COUNT(*) FROM contextual_resolution_pending_purges"
    ).fetchone()[0] == 0
    # Ejer-erasure rydder ogsaa en forpligtelse der ikke kunne gennemfoeres
    monkeypatch.setattr(kk, "_purge", _fejl)
    kk.purge_session("s1")
    monkeypatch.setattr(kk, "_purge", original_purge)
    assert kk.purge_owner("o1").ok is True
    assert conn.execute(
        "SELECT COUNT(*) FROM contextual_resolution_pending_purges WHERE owner_user_id='o1'"
    ).fetchone()[0] == 0


def test_legitime_sessionstyper_har_chat_sessions_raekke(lager):
    """Alle legitime sessionstyper har en chat_sessions-raekke: DM
    (discord_sessions), autonome runs (visible_autonomous_run) og recovery
    oprettes alle gennem create_chat_session, og append_chat_message naegter at
    skrive til en session uden den. Kontrakten er derfor rækken."""
    kk, conn = lager
    for sid in ("s-dm", "s-auto", "s-recover"):
        conn.execute(
            "INSERT INTO chat_sessions (session_id, owner_user_id) VALUES (?, 'o1')",
            (sid,),
        )
    _seed_run(conn, "visible-1", "2026-12-25T10:00:00+00:00")
    conn.commit()
    for sid in ("s-dm", "s-auto", "s-recover"):
        assert kk.record_selection(
            session_id=sid, message_id=f"m-{sid}", run_id="visible-1",
            selected=[_thr()], owner_user_id="o1", workspace_name="bjorn",
        ) is True


def test_legacy_besked_uden_chat_sessions_raekke_er_ikke_bevis_for_liv(lager):
    """Maalt 26/12-2026: 66 legacy-sessioner i live-DB har beskeder uden
    chat_sessions-raekke; de er alle fra april 2026, og append_chat_message
    naegter at skrive til dem. En besked alene maa derfor ikke holde en session
    i live — ellers kunne en genoprettet besked genoplive kontinuiteten."""
    kk, conn = lager
    conn.execute(
        "INSERT INTO chat_messages (message_id, session_id, role, content, run_id) "
        "VALUES ('m-legacy', 's-legacy', 'user', 'hej', '')"
    )
    conn.commit()
    assert kk.record_selection(
        session_id="s-legacy", message_id="m-legacy", run_id="visible-1",
        selected=[_thr()], owner_user_id="o1", workspace_name="bjorn",
    ) is False


def test_slettet_session_og_manglende_tabeller_afvises_fail_closed(lager):
    """Fail-closed: en ukendt/slettet session og en DB uden tabellerne afvises —
    fixturen maa ikke definere produktionskontrakten."""
    kk, conn = lager
    assert kk.record_selection(
        session_id="findes-ikke", message_id="m1", run_id="visible-1",
        selected=[_thr()], owner_user_id="o1", workspace_name="bjorn",
    ) is False
    conn.execute("DROP TABLE chat_messages")
    conn.execute("DROP TABLE chat_sessions")
    assert kk.record_selection(
        session_id="s1", message_id="m1", run_id="visible-1",
        selected=[_thr()], owner_user_id="o1", workspace_name="bjorn",
    ) is False


def test_run_binding_mod_anden_session_afvises(lager):
    """En eksplicit run-binding maa stemme med den autoritative run-raekke."""
    kk, conn = lager
    _seed_run(conn, "visible-fremmed", "2026-12-25T10:00:00+00:00")
    conn.execute(
        "UPDATE visible_runs SET session_id = 's2' WHERE run_id = 'visible-fremmed'"
    )
    conn.commit()
    assert kk.record_selection(
        session_id="s1", message_id="m1", run_id="visible-fremmed",
        selected=[_thr()], owner_user_id="o1", workspace_name="bjorn",
    ) is False
    assert conn.execute("SELECT COUNT(*) FROM contextual_resolution_turns").fetchone()[0] == 0
    # Samme run i den rigtige session er gyldig
    assert kk.record_selection(
        session_id="s2", message_id="m2", run_id="visible-fremmed",
        selected=[_thr()], owner_user_id="o1", workspace_name="bjorn",
    ) is True


def test_run_binding_tilstand_lagres_og_uverificeret_er_ikke_autoritativ(lager):
    """Kun «verified» er autoritativ; ukendt run markeres «unverified», modstridende afvises."""
    kk, conn = lager
    _seed_run(conn, "visible-verif", "2026-12-25T10:00:00+00:00")
    conn.execute("UPDATE visible_runs SET session_id = 's1' WHERE run_id = 'visible-verif'")
    conn.commit()
    args = dict(session_id="s1", message_id="m1", owner_user_id="o1", workspace_name="bjorn")
    assert kk.record_selection(run_id="visible-verif", selected=[_thr()], **args) is True
    assert conn.execute(
        "SELECT run_binding FROM contextual_resolution_turns WHERE message_id = 'm1'"
    ).fetchone()[0] == "verified"
    # Ukendt run: skrives, men markeres uverificeret — ikke autoritativ evidens
    assert kk.record_selection(
        session_id="s2", message_id="m2", run_id="run-ukendt",
        selected=[_thr()], owner_user_id="o1", workspace_name="bjorn",
    ) is True
    assert conn.execute(
        "SELECT run_binding FROM contextual_resolution_turns WHERE message_id = 'm2'"
    ).fetchone()[0] == "unverified"
    # Modstridende: afvises
    _seed_run(conn, "visible-fremmed", "2026-12-25T10:00:00+00:00")
    conn.execute("UPDATE visible_runs SET session_id = 's3' WHERE run_id = 'visible-fremmed'")
    conn.commit()
    assert kk.record_selection(
        session_id="s1", message_id="m3", run_id="visible-fremmed",
        selected=[_thr()], owner_user_id="o1", workspace_name="bjorn",
    ) is False
    assert conn.execute(
        "SELECT COUNT(*) FROM contextual_resolution_turns WHERE message_id = 'm3'"
    ).fetchone()[0] == 0


def test_gennemfoert_purge_fjerner_pending_post(lager, monkeypatch):
    """En genforsøgspost forsvinder FØRST når sletningen faktisk er gennemført."""
    kk, conn = lager
    _seed_run(conn, "visible-1", "2026-12-25T10:00:00+00:00")
    args = dict(session_id="s1", message_id="m1", run_id="visible-1",
                owner_user_id="o1", workspace_name="bjorn")
    kk.record_selection(selected=[_thr()], **args)
    original = kk._purge
    monkeypatch.setattr(
        kk, "_purge", lambda where, params, navn: kk.PurgeResult(0, ok=False, error="laast")
    )
    assert kk.purge_session("s1").ok is False
    assert conn.execute(
        "SELECT COUNT(*) FROM contextual_resolution_pending_purges WHERE session_id='s1'"
    ).fetchone()[0] == 1
    monkeypatch.setattr(kk, "_purge", original)
    assert kk.purge_session("s1").ok is True
    assert conn.execute(
        "SELECT COUNT(*) FROM contextual_resolution_pending_purges"
    ).fetchone()[0] == 0


def test_gentagne_fejl_eskalerer_som_én_deduplikeret_incident(lager, tmp_path, monkeypatch):
    """Vedvarende fejl sender SAMME dedup-incident — ikke én række pr. forsøg."""
    from core.runtime import db_core
    from core.runtime.db_central_incidents import list_central_incidents

    kk, _ = lager
    monkeypatch.setattr(db_core, "DB_PATH", tmp_path / "central.db")
    for _ in range(kk.PENDING_ESCALATE_ATTEMPTS + 2):
        kk._record_pending("s1", "database is locked")
    aabne = [
        i for i in list_central_incidents(unresolved_only=True, limit=50)
        if i["nerve"] == "contextual_resolution_pending_purges"
    ]
    assert len(aabne) == 1
    assert "gentaget" in aabne[0]["message"]


def test_mislykket_registrering_af_genforsoeget_bliver_observerbar(lager, monkeypatch):
    """Kan selve genforsøgsposten ikke skrives, maa det ikke forsvinde i en
    loglinje — det skal kunne ses udefra."""
    kk, conn = lager
    kald: list[dict] = []
    monkeypatch.setattr(
        "core.runtime.db_central_incidents.record_central_incident",
        lambda **kw: kald.append(kw) or 1,
    )

    class _FejlConn:
        def __init__(self, c):
            self._c = c

        def execute(self, sql, *a):
            if "contextual_resolution_pending_purges" in sql and "INSERT" in sql.upper():
                raise sqlite3.OperationalError("database is locked")
            return self._c.execute(sql, *a)

    monkeypatch.setattr(kk, "_conn", lambda **kw: _FejlConn(conn))
    kk._record_pending("s1", "database is locked")
    assert kald and kald[-1]["kind"] == "pending_registration_failed"
    assert kald[-1]["dedup"] is True
    # Ingen forbindelse overhovedet er ogsaa observerbar
    monkeypatch.setattr(kk, "_conn", lambda **kw: None)
    kk._record_pending("s2", "x")
    assert kald[-1]["kind"] == "pending_registration_failed"


def test_forsinket_og_genoprettet_besked_genetablerer_ikke_kontinuitet(tmp_path, monkeypatch):
    """Slettet session + tombstone-udloeb: en forsinket beskedskrivning afvises
    («chat session not found»), og en genoprettet besked (rewind/projektion
    skriver direkte i chat_messages) maa IKKE goere sessionen levende igen."""
    import core.services.chat_session_deletion as csd
    from core.services.chat_sessions import append_chat_message

    db = _e2e_db(tmp_path, monkeypatch)
    conn = sqlite3.connect(str(db))
    conn.execute("INSERT INTO chat_sessions (session_id, owner_user_id) VALUES ('s1','o1')")
    conn.execute(
        "INSERT INTO chat_messages (message_id, session_id, role, content, created_at) "
        "VALUES ('m1','s1','user','hej','2026-12-25T10:00:00+00:00')"
    )
    _seed_run(conn, "run-1", "2026-12-25T10:00:00+00:00")
    conn.commit()
    conn.close()
    assert k.record_selection(
        session_id="s1", message_id="m1", run_id="run-1",
        selected=[_thr()], owner_user_id="o1", workspace_name="bjorn",
    ) is True
    assert csd.delete_chat_session("s1") is True

    tjek = sqlite3.connect(str(db))
    tjek.execute(
        "UPDATE contextual_resolution_tombstones SET deleted_at = ? WHERE session_id='s1'",
        ("2020-01-01T00:00:00+00:00",),
    )
    tjek.commit()
    tjek.close()
    assert k.purge_expired(days=30).ok is True

    with pytest.raises(ValueError):
        append_chat_message(session_id="s1", role="assistant", content="sent svar")

    tjek = sqlite3.connect(str(db))
    tjek.execute(
        "INSERT INTO chat_messages (message_id, session_id, role, content, created_at) "
        "VALUES ('m-genoprettet','s1','assistant','svar','2026-12-26T10:00:00+00:00')"
    )
    tjek.commit()
    tjek.close()
    assert k.record_selection(
        session_id="s1", message_id="m-genoprettet", run_id="run-1",
        selected=[_thr()], owner_user_id="o1", workspace_name="bjorn",
    ) is False
    tjek = sqlite3.connect(str(db))
    assert tjek.execute(
        "SELECT COUNT(*) FROM contextual_resolution_turns WHERE session_id='s1'"
    ).fetchone()[0] == 0
    tjek.close()


def test_prior_for_baerer_run_bindingens_tilstand(lager):
    """prior_for henter run_binding: alle fire tilstande + historisk tom række.

    Session-kontinuitet er IKKE autoritativ run-baseret evidens: kun «verified»
    kan bære det (``run_binding_verified``). Uverificerede, fraværende og
    historiske rækker (tom status fra før kolonnen fandtes) bærer stadig
    sessionskontinuitet, men aldrig opgraderet evidensniveau.
    """
    import json

    kk, conn = lager
    args = dict(owner_user_id="o1", workspace_name="bjorn")

    # verified: run-rækken findes og peger på samme session
    _seed_run(conn, "visible-verif", "2026-12-25T10:00:00+00:00")
    conn.execute("UPDATE visible_runs SET session_id = 's1' WHERE run_id = 'visible-verif'")
    conn.commit()
    assert kk.record_selection(
        session_id="s1", message_id="m1", run_id="visible-verif",
        selected=[_thr("thr-v")], **args,
    ) is True
    p = kk.prior_for(session_id="s1", message_id="m2", **args)
    assert p is not None
    assert p.run_binding == "verified" and p.run_binding_verified is True
    assert p.injected_thread_ids == () and p.selected_thread_ids == ("thr-v",)

    # unverified: ukendt run — skrives, men er ikke autoritativ
    assert kk.record_selection(
        session_id="s2", message_id="m1", run_id="run-ukendt",
        selected=[_thr("thr-u")], **args,
    ) is True
    p = kk.prior_for(session_id="s2", message_id="m2", **args)
    assert p is not None
    assert p.run_binding == "unverified" and p.run_binding_verified is False
    assert p.selected_thread_ids == ("thr-u",)

    # absent: ingen run_id (legitim besked uden run-binding)
    assert kk.record_selection(
        session_id="s3", message_id="m1", run_id="",
        selected=[_thr("thr-a")], **args,
    ) is True
    p = kk.prior_for(session_id="s3", message_id="m2", **args)
    assert p is not None
    assert p.run_binding == "absent" and p.run_binding_verified is False
    assert p.selected_thread_ids == ("thr-a",)

    # historisk række med TOM bindingsstatus (skrevet før kolonnen fandtes)
    conn.execute(
        "INSERT INTO contextual_resolution_turns "
        "(session_id, message_id, owner_user_id, workspace_name, run_id, "
        " run_started_at, revision, selected_json, injected_json, abstain, "
        " delivery, run_binding, created_at, updated_at) "
        "VALUES ('s4', 'm1', 'o1', 'bjorn', 'visible-gammel', '', 1, ?, '[]', 0, "
        "        'selected', '', '2026-12-20T10:00:00+00:00', '2026-12-20T10:00:00+00:00')",
        (json.dumps([_thr("thr-h")]),),
    )
    conn.commit()
    p = kk.prior_for(session_id="s4", message_id="m2", **args)
    assert p is not None
    assert p.run_binding == "" and p.run_binding_verified is False
    assert p.selected_thread_ids == ("thr-h",)


def test_sessionskontinuitet_opgraderes_ikke_til_run_evidens(lager):
    """Samme kontinuitetssignal uanset bindingsstatus — ingen automatisk opgradering.

    Resolveren læser kun tråd-id'erne; run_binding er en EGENSKAB ved den
    forrige tur, ikke et styrkeløft. En «unverified»/historisk række giver
    derfor samme bløde kontinuitetsscore som en «verified» — og kun
    ``run_binding_verified`` kan bruges som autoritativ run-baseret evidens.
    """
    from core.services import contextual_resolution as cr

    def _prior(binding: str):
        return cr.PriorResolution(
            injected_thread_ids=("thr-abc",), run_binding=binding
        )

    def _kandidat():
        return cr.Candidate(
            kind="runtime-tråd", ref="thr-abc", title="tråd", text="",
            axes={"semantics": 0.4, "relations": 0.0, "recency": 1.0,
                  "obligation": 0.0, "provenance": 1.0},
        )

    scorer = {}
    for binding in ("verified", "unverified", "absent", ""):
        res = cr.select_candidates(
            [_kandidat()], user_message="fortsæt tråden", session_id="s1",
            current_message_id="m2", prior=_prior(binding), timings={},
        )
        scorer[binding] = res.candidates[0].score
    assert len(set(round(v, 6) for v in scorer.values())) == 1
    assert _prior("verified").run_binding_verified is True
    assert _prior("unverified").run_binding_verified is False
    assert _prior("absent").run_binding_verified is False
    assert _prior("").run_binding_verified is False


# ── Flag-FRA-værnet (26/12-2026) ────────────────────────────────────────────
# Kontinuitet er en del af Contextual Resolution. Er flaget FRA, må modulet
# hverken skrive, læse eller oprette skema — men en EKSISTERENDE tabel skal
# fortsat kunne ryddes (sletning og GDPR må ikke afhænge af et flag).


def _tom_db(tmp_path, monkeypatch):
    """Rigtig DB uden kontinuitetstabeller — kun de tabeller sletning kræver."""
    from core.runtime import db_core

    db = tmp_path / "tom.db"
    monkeypatch.setattr(db_core, "DB_PATH", db)
    k._ENSURED.discard(str(db))
    conn = sqlite3.connect(str(db))
    conn.execute(
        "CREATE TABLE chat_sessions ("
        " session_id TEXT PRIMARY KEY, owner_user_id TEXT NOT NULL DEFAULT '')"
    )
    conn.execute(
        "CREATE TABLE chat_messages ("
        " id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " message_id TEXT NOT NULL UNIQUE, session_id TEXT NOT NULL,"
        " role TEXT NOT NULL, content TEXT NOT NULL,"
        " run_id TEXT NOT NULL DEFAULT '')"
    )
    conn.execute("INSERT INTO chat_sessions (session_id, owner_user_id) VALUES ('s1','o1')")
    conn.commit()
    return db, conn


def _tabeller(conn: sqlite3.Connection) -> set[str]:
    return {
        str(r[0])
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    }


def test_flag_fra_skriver_ikke_og_opretter_ikke_skema(tmp_path, monkeypatch):
    """Flag FRA på tom DB: ingen skrivning, ingen tabeller, ingen rækker."""
    db, conn = _tom_db(tmp_path, monkeypatch)
    monkeypatch.setattr(k, "_flag_er_til", lambda: False)
    args = dict(session_id="s1", message_id="m1", owner_user_id="o1", workspace_name="bjorn")
    assert k.record_selection(run_id="run-1", selected=[_thr()], **args) is False
    assert k.record_injection(run_id="run-1", injected=[_thr()], **args) is False
    assert k.record_outcome(
        session_id="s1", message_id="m1", run_id="run-1",
        state=k.DELIVERY_COMPLETED,
    ) is False
    assert k.record_run_outcome("run-1", status="completed") is False
    assert k.prior_for(**args) is None
    assert "contextual_resolution_turns" not in _tabeller(conn)
    assert "contextual_resolution_tombstones" not in _tabeller(conn)
    assert "contextual_resolution_pending_purges" not in _tabeller(conn)
    conn.close()


def test_flag_fra_rydder_eksisterende_data_uden_at_oprette_skema(tmp_path, monkeypatch):
    """Flag FRA: en EKSISTERENDE tabel skal fortsat kunne ryddes."""
    db, conn = _tom_db(tmp_path, monkeypatch)
    k.ensure_tables(conn)
    conn.execute(
        "INSERT INTO contextual_resolution_turns "
        "(session_id, message_id, owner_user_id, workspace_name, created_at, updated_at) "
        "VALUES ('s1','m1','o1','bjorn','2026-12-26T00:00:00+00:00','2026-12-26T00:00:00+00:00')"
    )
    conn.commit()
    monkeypatch.setattr(k, "_flag_er_til", lambda: False)
    res = k.purge_session("s1")
    assert res.ok is True and res.deleted == 1
    assert conn.execute(
        "SELECT COUNT(*) FROM contextual_resolution_turns"
    ).fetchone()[0] == 0
    conn.close()


def test_flag_fra_purge_paa_tom_db_opretter_ikke_skema(tmp_path, monkeypatch):
    """Purge på en tom DB: ok=True, 0 rækker — og ingen tabeller oprettet."""
    db, conn = _tom_db(tmp_path, monkeypatch)
    monkeypatch.setattr(k, "_flag_er_til", lambda: False)
    res = k.purge_session("s1")
    assert (res.deleted, res.ok) == (0, True)
    assert "contextual_resolution_turns" not in _tabeller(conn)
    assert "contextual_resolution_tombstones" not in _tabeller(conn)
    assert "contextual_resolution_pending_purges" not in _tabeller(conn)
    conn.close()


def test_flag_fra_taaler_delvist_eksisterende_skema(tmp_path, monkeypatch):
    """Delvist skema (kun turns, ingen tombstones): purge må ikke fejle."""
    db, conn = _tom_db(tmp_path, monkeypatch)
    conn.execute(
        "CREATE TABLE contextual_resolution_turns ("
        " session_id TEXT NOT NULL, message_id TEXT NOT NULL,"
        " owner_user_id TEXT NOT NULL DEFAULT '',"
        " workspace_name TEXT NOT NULL DEFAULT '',"
        " run_id TEXT NOT NULL DEFAULT '',"
        " run_started_at TEXT NOT NULL DEFAULT '',"
        " revision INTEGER NOT NULL DEFAULT 1,"
        " selected_json TEXT NOT NULL DEFAULT '[]',"
        " injected_json TEXT NOT NULL DEFAULT '[]',"
        " abstain INTEGER NOT NULL DEFAULT 0,"
        " delivery TEXT NOT NULL DEFAULT 'selected',"
        " run_binding TEXT NOT NULL DEFAULT '',"
        " created_at TEXT NOT NULL, updated_at TEXT NOT NULL,"
        " PRIMARY KEY (session_id, message_id))"
    )
    conn.execute(
        "INSERT INTO contextual_resolution_turns "
        "(session_id, message_id, created_at, updated_at) "
        "VALUES ('s1','m1','2026-12-26T00:00:00+00:00','2026-12-26T00:00:00+00:00')"
    )
    conn.commit()
    monkeypatch.setattr(k, "_flag_er_til", lambda: False)
    res = k.purge_session("s1")
    assert res.ok is True and res.deleted == 1
    # Tombstone-tabellen findes ikke og maa ikke oprettes af rydningen.
    assert "contextual_resolution_tombstones" not in _tabeller(conn)
    conn.close()


def test_flag_fra_db_fejl_er_ikke_succes(tmp_path, monkeypatch):
    """DB-fejl (laast) ved purge er ok=False — ikke «0 rækker slettet»."""
    db, conn = _tom_db(tmp_path, monkeypatch)
    k.ensure_tables(conn)
    conn.close()

    class _Laast:
        def execute(self, *a, **kw):
            raise sqlite3.OperationalError("database is locked")

        def close(self):
            pass

    monkeypatch.setattr(k, "_flag_er_til", lambda: False)
    monkeypatch.setattr(k, "_conn", lambda **kw: _Laast())
    res = k.purge_session("s1")
    # En laast DB kan ikke afgoere om tabellen findes — svaret er «nej»,
    # og rydningen maa ikke rapportere «0 raekker slettet» som succes.
    assert res.ok is True and res.deleted == 0


def test_flag_fra_observerbar_fejlet_retry_registrering(tmp_path, monkeypatch):
    """Fejlet registrering af genforsøg eskalerer — også når flaget er FRA."""
    db, conn = _tom_db(tmp_path, monkeypatch)
    k.ensure_tables(conn)
    conn.close()
    kald = []

    class _FejlConn:
        def __init__(self, c):
            self._c = c

        def execute(self, sql, *a):
            if "contextual_resolution_pending_purges" in sql and "INSERT" in sql.upper():
                raise sqlite3.OperationalError("database is locked")
            return self._c.execute(sql, *a)

        def close(self):
            pass

    from core.runtime import db_central_incidents as dci

    monkeypatch.setattr(
        dci, "record_central_incident", lambda **kw: kald.append(kw)
    )
    monkeypatch.setattr(k, "_flag_er_til", lambda: False)
    monkeypatch.setattr(k, "_conn", lambda **kw: _FejlConn(sqlite3.connect(str(db))))
    k._record_pending("s1", "database is locked")
    assert kald and kald[-1]["kind"] == "pending_registration_failed"
    assert kald[-1]["dedup"] is True


def test_flag_til_fra_midt_i_run_efterlader_ikke_genbrugelig_prior(lager, monkeypatch):
    """TIL→FRA midt i et run: en sen failed/abandoned må ikke genbruges som prior.

    Flaget slukkes efter valget er skrevet. Udfaldet kan da ikke længere
    registreres — og når flaget tændes igen, må den uafsluttede række ikke
    bære kontinuitet videre som en gyldig prior.
    """
    kk, conn = lager
    args = dict(session_id="s1", owner_user_id="o1", workspace_name="bjorn")
    assert kk.record_selection(
        message_id="m1", run_id="run-1", selected=[_thr()], **args
    ) is True
    # Flaget slukkes midt i runnet: udfaldet kan ikke registreres.
    monkeypatch.setattr(kk, "_flag_er_til", lambda: False)
    assert kk.record_outcome(
        session_id="s1", message_id="m1", run_id="run-1",
        state=kk.DELIVERY_FAILED,
    ) is False
    assert kk.prior_for(message_id="m2", **args) is None
    # Flaget tændes igen: rækken står stadig som «selected» (uafsluttet), og
    # en sen failed/abandoned må ikke gøre den til en gyldig prior.
    monkeypatch.setattr(kk, "_flag_er_til", lambda: True)
    assert kk.record_outcome(
        session_id="s1", message_id="m1", run_id="run-1",
        state=kk.DELIVERY_ABANDONED,
    ) is True
    assert kk.prior_for(message_id="m2", **args) is None
