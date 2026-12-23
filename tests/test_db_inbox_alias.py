"""Alias-bevidste opslag (trin 1b, del 1): findes en post under et VERIFICERET alias, skal opslag, dedup og mutation finde den —
uden at vælge vilkårligt mellem flere, uden at udvide authority, og uden at ændre noget når flaget er slukket."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager

import pytest

from core.runtime import db_inbox, db_inbox_alias
from core.services import inbox_identity as ident

KAN, LEG, LEG2, ANDEN = "cec46ec0-kanonisk", "1246415163-legacy", "legacy-nr-2", "anden-bruger"


@pytest.fixture
def katalog(monkeypatch):
    state = {"tokens": {KAN: KAN, LEG: KAN, ANDEN: ANDEN}, "aliaser": {KAN: (KAN, LEG), ANDEN: (ANDEN,)}}
    monkeypatch.setattr(ident, "resolve_canonical_identity", lambda t: state["tokens"].get(str(t)))
    monkeypatch.setattr(ident, "canonical_identity_aliases", lambda k: state["aliaser"].get(str(k), (str(k),)))
    ident.ryd_cache()
    yield state
    ident.ryd_cache()


@pytest.fixture
def flag(monkeypatch):
    s = {"on": True}
    monkeypatch.setattr(db_inbox_alias, "aktiv", lambda: s["on"])
    db_inbox_alias.ryd_til_test()
    return s


@pytest.fixture
def db(monkeypatch, tmp_path, katalog, flag):
    sti = tmp_path / "inbox.db"

    @contextmanager
    def _connect():
        k = sqlite3.connect(sti, timeout=5.0)
        k.row_factory = sqlite3.Row
        try:
            yield k
            k.commit()
        finally:
            k.close()

    monkeypatch.setattr(db_inbox, "connect", _connect)
    monkeypatch.setattr(db_inbox, "_skema_klar", False)
    return sti


def _opret(bruger, kilde, kt="nexus", **kw):
    return db_inbox.opret_eller_hent(bruger_id=bruger, kildetype=kt, kilde_id=kilde, **kw)


def _raekker():
    with db_inbox.connect() as c:
        return [dict(r) for r in c.execute("SELECT id, bruger_id, kildetype, kilde_id, status FROM inbox_items ORDER BY id")]


# --- opslag og dedup ---------------------------------------------------------------------------------------------------

def test_flag_slukket_aendrer_intet(db, flag):
    flag["on"] = False
    _opret(LEG, "k")
    assert db_inbox.hent(bruger_id=KAN, kilde_id="k") is None
    assert db_inbox.afgoer(bruger_id=KAN, kilde_id="k", ny_status="done") == {"status": "ukendt", "id": "k"}
    _opret(KAN, "k")                                                     # som i dag: en dublet under det andet id
    assert [(r["bruger_id"], r["kilde_id"]) for r in _raekker()] == [(LEG, "k"), (KAN, "k")]


def test_kanonisk_kalder_finder_legacy_raekke_og_omvendt(db):
    _opret(LEG, "a")
    _opret(KAN, "b")
    assert db_inbox.hent(bruger_id=KAN, kilde_id="a")["kilde_id"] == "a"
    assert db_inbox.hent(bruger_id=LEG, kilde_id="b")["kilde_id"] == "b"


def test_dedup_opretter_aldrig_en_dublet_af_en_alias_post(db):
    _opret(LEG, "k", beskrivelse="foerste")
    r2 = _opret(KAN, "k", beskrivelse="anden")
    rows = _raekker()
    assert [(r["bruger_id"], r["kildetype"], r["kilde_id"]) for r in rows] == [(LEG, "nexus", "k")]
    assert r2["status"] == "ok" and r2["post"]["beskrivelse"] == "foerste"      # eksisterende række urørt


def test_dedup_er_pr_kildetype(db):
    _opret(LEG, "k", kt="nexus")
    _opret(KAN, "k", kt="digest")                                        # anden kildetype = en anden post
    assert sorted((r["bruger_id"], r["kildetype"]) for r in _raekker()) == sorted([(KAN, "digest"), (LEG, "nexus")])


def test_praecist_match_vinder_over_alias(db):
    _opret(LEG, "k")
    _opret(KAN, "k", kt="nexus")                                         # findes under alias → genbruges (ingen KAN-række)
    with db_inbox.connect() as c:                                        # fremprovokér begge (som efter en gammel kollision)
        c.execute("INSERT INTO inbox_items (bruger_id,kildetype,kilde_id,status,created_at) VALUES (?,?,?,?,?)",
                  (KAN, "nexus", "k", "aaben", "2026-12-23T00:00:00"))
    # En ÅBEN alias-række må ikke skjules af et præcist match: statusskift afvises typet indtil kollisionen er løst eksplicit.
    assert db_inbox.afgoer(bruger_id=KAN, kilde_id="k", ny_status="done")["status"] == "kollision"
    assert {r["bruger_id"]: r["status"] for r in _raekker()} == {LEG: "aaben", KAN: "aaben"}
    # Er alias-rækken allerede lukket, vinder det præcise match og lukkes af kaldets egen identitet.
    assert db_inbox.afgoer(bruger_id=LEG, kilde_id="k", ny_status="drop")["status"] == "kollision"          # symmetrisk: også alias-kalderen
    with db_inbox.connect() as c:
        c.execute("UPDATE inbox_items SET status='drop' WHERE bruger_id = ?", (LEG,))
    assert db_inbox.afgoer(bruger_id=KAN, kilde_id="k", ny_status="done")["status"] == "ok"
    assert {r["bruger_id"]: r["status"] for r in _raekker()} == {LEG: "drop", KAN: "done"}      # kaldets EGEN række blev ramt


def test_flere_alias_match_er_tvetydige_og_vaelges_aldrig(db, katalog):
    katalog["tokens"][LEG2] = KAN
    katalog["aliaser"][KAN] = (KAN, LEG, LEG2)
    _opret(LEG, "k")
    with db_inbox.connect() as c:                                        # historisk tilstand: samme nøgle under to aliaser
        c.execute("INSERT INTO inbox_items (bruger_id,kildetype,kilde_id,status,created_at) VALUES (?,?,?,?,?)",
                  (LEG2, "nexus", "k", "aaben", "2026-12-23T00:00:00"))
    foer = _raekker()
    assert db_inbox.hent(bruger_id=KAN, kilde_id="k") is None
    assert db_inbox.afgoer(bruger_id=KAN, kilde_id="k", ny_status="done")["status"] == "kollision"      # typet afvisning, intet valgt
    assert db_inbox.opdater_beskrivelse(bruger_id=KAN, kilde_id="k", beskrivelse="x")["status"] != "ok"
    assert _raekker() == foer                                            # ingen af dem er rørt
    assert db_inbox_alias.tael["tvetydig"] >= 1


@pytest.mark.parametrize("raekke_ejer", ["bjorn", ANDEN])
def test_workspace_navn_og_andre_brugere_er_aldrig_aliaser(db, raekke_ejer):
    _opret(raekke_ejer, "k")
    assert db_inbox.hent(bruger_id=KAN, kilde_id="k") is None
    assert db_inbox.afgoer(bruger_id=KAN, kilde_id="k", ny_status="done")["status"] == "ukendt"
    assert db_inbox.liste(bruger_id=KAN) == []
    assert [r["status"] for r in _raekker()] == ["aaben"]


@pytest.mark.parametrize("hvordan", ["tilbagekaldt", "slettet"])
def test_tilbagekaldt_eller_slettet_identitet_udvider_intet(db, katalog, hvordan):
    _opret(LEG, "k")
    assert db_inbox.hent(bruger_id=KAN, kilde_id="k") is not None
    if hvordan == "tilbagekaldt":
        katalog["tokens"].pop(LEG)
        katalog["aliaser"][KAN] = (KAN,)
    else:
        katalog["tokens"].pop(KAN)
    assert db_inbox.hent(bruger_id=KAN, kilde_id="k") is None
    assert db_inbox.afgoer(bruger_id=KAN, kilde_id="k", ny_status="done")["status"] == "ukendt"


def test_resolverfejl_er_fail_closed_mod_alias_men_ikke_mod_eget_id(db, monkeypatch):
    _opret(LEG, "a")
    _opret(KAN, "b")
    monkeypatch.setattr(ident, "resolve_canonical_identity", lambda t: (_ for _ in ()).throw(RuntimeError("db nede")))
    assert db_inbox.hent(bruger_id=KAN, kilde_id="a") is None            # ingen alias-udvidelse
    assert db_inbox.hent(bruger_id=KAN, kilde_id="b") is not None        # eget id virker som før


# --- mutationer og forpligtelser -------------------------------------------------------------------------------------------

def test_en_aaben_forpligtelse_lukkes_praecis_een_gang_af_den_kanoniske_kalder(db):
    _opret(LEG, "k", kraever_handling=True)
    assert db_inbox.afgoer(bruger_id=KAN, kilde_id="k", ny_status="done", grund="kvitteret") == {"status": "ok", "id": "k", "ny_status": "done"}
    assert db_inbox.afgoer(bruger_id=KAN, kilde_id="k", ny_status="drop")["status"] == "allerede"
    [r] = _raekker()
    assert (r["bruger_id"], r["status"]) == (LEG, "done")                # lukket paa DEN række; ingen ny, ingen tabt


def test_mutationsstierne_finder_alias_raekken(db):
    for k in ("p", "v", "u", "e", "l", "d", "g"):
        _opret(LEG, k)
    assert db_inbox.noter_paamindelse(bruger_id=KAN, kilde_id="p", tur="t1")["status"] == "ok"
    assert db_inbox.noter_vaekning(bruger_id=KAN, kilde_id="v", tur="t1")["status"] == "ok"
    assert db_inbox.saet_udloeb(bruger_id=KAN, kilde_id="u", expires_at="2027-01-01T00:00:00")["status"] == "ok"
    assert db_inbox.opdater_beskrivelse(bruger_id=KAN, kilde_id="d", beskrivelse="ny")["status"] == "ok"
    assert db_inbox.noter_leveret_til_run(bruger_id=KAN, kilde_id="l", run_id="run-1")["status"] == "ok"
    assert db_inbox.afgoer(bruger_id=KAN, kilde_id="e", ny_status="drop")["status"] == "ok"
    assert db_inbox.afgoer(bruger_id=KAN, kilde_id="g", ny_status="done")["status"] == "ok"
    assert {r["bruger_id"] for r in _raekker()} == {LEG} and len(_raekker()) == 7


def test_lister_samler_ejerens_egne_ids_men_aldrig_andres(db):
    _opret(LEG, "a")
    _opret(KAN, "b")
    _opret(ANDEN, "c")
    _opret("bjorn", "d")
    assert sorted(p["kilde_id"] for p in db_inbox.liste(bruger_id=KAN)) == ["a", "b"]
    assert sorted(p["kilde_id"] for p in db_inbox.liste(bruger_id=LEG)) == ["a", "b"]
    assert sorted(p["kilde_id"] for p in db_inbox.liste_aktiv(bruger_id=KAN)) == ["a", "b"]
    assert [p["kilde_id"] for p in db_inbox.liste(bruger_id=ANDEN)] == ["c"]


def test_marker_vist_og_claim_naar_alias_raekker(db):
    _opret(LEG, "a", importance="high")
    assert db_inbox.marker_vist(["a"], bruger_id=KAN) == 1
    _opret(LEG, "b", importance="high")
    [claimet] = db_inbox.claim_high_for_run(bruger_id=KAN, session_id="s1", run_id="run-9")
    assert claimet["kilde_id"] == "b"


def test_ejerskabsbeviset_er_alias_bevidst_men_ikke_bredere(db, katalog, monkeypatch):
    from core.identity import workspace_context as wc
    from core.services import inbox_state

    def som(uid):
        wc.set_context(workspace_name="x", user_id=uid, role="member", channel="chat", session_id="")
    try:
        som(LEG)
        assert inbox_state._autentificeret_bruger_matcher(KAN) is True       # Discord-id → samme person
        assert inbox_state._autentificeret_bruger_matcher("bjorn") is False  # workspace-navn
        assert inbox_state._autentificeret_bruger_matcher(ANDEN) is False
        som(ANDEN)
        assert inbox_state._autentificeret_bruger_matcher(KAN) is False
        som(LEG)
        katalog["tokens"].pop(LEG)
        katalog["aliaser"][KAN] = (KAN,)
        assert inbox_state._autentificeret_bruger_matcher(KAN) is False      # tilbagekaldt alias
    finally:
        wc.set_context(workspace_name="", user_id="", role="", channel="", session_id="")


def test_ejerskabsbeviset_er_uaendret_naar_flaget_er_slukket(db, flag):
    from core.identity import workspace_context as wc
    from core.services import inbox_state

    flag["on"] = False
    try:
        wc.set_context(workspace_name="x", user_id=LEG, role="member", channel="chat", session_id="")
        assert inbox_state._autentificeret_bruger_matcher(KAN) is False
    finally:
        wc.set_context(workspace_name="", user_id="", role="", channel="", session_id="")


# --- rollback og recovery under overgangen ----------------------------------------------------------------------------------

def test_flag_slukkes_igen_uden_tab_dubletter_eller_bredere_adgang(db, flag):
    ids = {}
    for k in ("a", "b", "c"):
        ids[k] = _opret(LEG, k, kraever_handling=(k == "a"))["post"]["kilde_id"]
    # flag TIL: kanoniske producenter genskriver de samme kilder (dedup) og en kanonisk kalder lukker én
    for k in ("a", "b", "c"):
        _opret(KAN, k)
    db_inbox.afgoer(bruger_id=KAN, kilde_id="b", ny_status="done")
    taelt_til = _raekker()
    assert len(taelt_til) == 3 and {r["bruger_id"] for r in taelt_til} == {LEG}
    # ROLLBACK: flaget slukkes
    flag["on"] = False
    assert _raekker() == taelt_til                                                       # intet tabt, intet tilføjet
    assert db_inbox.hent(bruger_id=KAN, kilde_id="a") is None                            # kanonisk kalder har IKKE længere adgang
    assert db_inbox.afgoer(bruger_id=KAN, kilde_id="a", ny_status="done")["status"] == "ukendt"
    assert db_inbox.hent(bruger_id=LEG, kilde_id="a")["status"] == "aaben"               # forpligtelsen er stadig åben og synlig for legacy
    assert db_inbox.hent(bruger_id=LEG, kilde_id="b")["status"] == "done"                # afgørelsen fra flag-vinduet bevaret
    # RECOVERY: flaget tændes igen — samme tilstand, stadig ingen dubletter
    flag["on"] = True
    _opret(KAN, "a")
    assert len(_raekker()) == 3 and db_inbox.hent(bruger_id=KAN, kilde_id="a")["status"] == "aaben"


def test_flagets_egen_laesning_er_fail_closed(monkeypatch):
    from core.runtime import secrets

    db_inbox_alias.ryd_til_test()
    monkeypatch.setattr(secrets, "read_runtime_key", lambda k: (_ for _ in ()).throw(RuntimeError("ingen runtime.json")))
    assert db_inbox_alias.aktiv() is False
    db_inbox_alias.ryd_til_test()
    monkeypatch.setattr(secrets, "read_runtime_key", lambda k: "on" if k == "inbox_alias_laesning" else "")
    assert db_inbox_alias.aktiv() is True
    db_inbox_alias.ryd_til_test()


def test_ensrettet_alias_der_ikke_slaar_tilbage_udvider_ikke(db, katalog):
    """LEG opløses til KAN, men KAN's verificerede aliaser indeholder ikke LEG: ikke to-vejs → ingen udvidelse for LEG-kalderen."""
    katalog["aliaser"][KAN] = (KAN,)
    _opret(KAN, "k")
    assert db_inbox.hent(bruger_id=LEG, kilde_id="k") is None
    assert db_inbox.afgoer(bruger_id=LEG, kilde_id="k", ny_status="done")["status"] == "ukendt"
    assert [r["status"] for r in _raekker()] == ["aaben"]
