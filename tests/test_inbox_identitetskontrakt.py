"""Identitetskontrakten for alias-bevidst læsning/skrivning: atomicitet på tværs af aliaser, præcist match vs. flere match, ukendt/
tvetydig/tilbagekaldt identitet, og de tre INSERT-veje (opret_eller_hent, register_occurrence, pause-reconciliation)."""
from __future__ import annotations

import sqlite3
import threading
import time
from contextlib import contextmanager

import pytest

from core.runtime import db_inbox, db_inbox_admission, db_inbox_alias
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
    s = {"laes": True, "skriv": True}
    monkeypatch.setattr(db_inbox_alias, "aktiv", lambda: s["laes"])
    monkeypatch.setattr(db_inbox_alias, "skriv_aktiv", lambda: s["laes"] and s["skriv"])
    db_inbox_alias.ryd_til_test()
    return s


@pytest.fixture
def db(monkeypatch, tmp_path, katalog, flag):
    sti = tmp_path / "inbox.db"

    @contextmanager
    def _connect():
        k = sqlite3.connect(sti, timeout=10.0)
        k.row_factory = sqlite3.Row
        try:
            yield k
            k.commit()
        finally:
            k.close()

    monkeypatch.setattr(db_inbox, "connect", _connect)
    monkeypatch.setattr(db_inbox, "_skema_klar", False)
    with db_inbox.connect() as c:
        db_inbox._ensure_skema(c)
    return sti


def _raekker(kilde=None):
    with db_inbox.connect() as c:
        q = "SELECT bruger_id,kildetype,kilde_id,status FROM inbox_items" + (" WHERE kilde_id = ?" if kilde else "") + " ORDER BY id"
        return [tuple(r) for r in c.execute(q, (kilde,) if kilde else ())]


# --- 1: atomicitet mellem opslag/ejervalg og INSERT OR IGNORE ---------------------------------------------------------------

@pytest.mark.parametrize("skriv", [False, True])
@pytest.mark.parametrize("runde", range(5))
def test_samtidige_producenter_kanonisk_og_alias_giver_een_raekke(db, flag, monkeypatch, skriv, runde):
    """UNIQUE(bruger_id, …) beskytter ikke på tværs af aliaser. Opslag→ejervalg→INSERT er ét atomart trin (BEGIN IMMEDIATE)."""
    flag["skriv"] = skriv
    orig = db_inbox_alias._find

    def langsom_find(*a, **k):
        r = orig(*a, **k)
        time.sleep(0.05)                                 # udvid vinduet mellem «ingen» og INSERT
        return r
    monkeypatch.setattr(db_inbox_alias, "_find", langsom_find)
    bar = threading.Barrier(2)
    ud: list = []

    def producent(bruger):
        bar.wait()
        ud.append(db_inbox.opret_eller_hent(bruger_id=bruger, kildetype="nexus", kilde_id=f"k{runde}"))
    ts = [threading.Thread(target=producent, args=(b,)) for b in (KAN, LEG)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert [r["status"] for r in ud] == ["ok", "ok"]
    rows = _raekker(f"k{runde}")
    assert len(rows) == 1, rows                          # aldrig en række pr. alias


def test_uden_skrivelaas_ville_samtidige_producenter_give_to_raekker(db, flag, monkeypatch):
    """Modprøve der MÅLER: fjern BEGIN IMMEDIATE (ved at lade opret_eller_hent tro at en fremmed transaktion er åben) og se at den
    samme samtidighedstest så giver to rækker — så beviset i testen ovenfor er ikke tomt."""
    flag["skriv"] = False
    orig = db_inbox_alias._find
    monkeypatch.setattr(db_inbox_alias, "_find", lambda *a, **k: (lambda r: (time.sleep(0.05), r)[1])(orig(*a, **k)))

    class _ForkertConn:
        """Gør in_transaction sand så den atomare BEGIN springes over — som om alt kørte i en fremmed (ikke-låsende) transaktion."""
        def __init__(self, c):
            self._c = c

        in_transaction = True

        def __getattr__(self, n):
            return getattr(self._c, n)

    orig_connect = db_inbox.connect

    @contextmanager
    def uden_laas():
        with orig_connect() as c:
            yield _ForkertConn(c)
    monkeypatch.setattr(db_inbox, "connect", uden_laas)
    bar = threading.Barrier(2)

    def p(b):
        bar.wait()
        try:
            db_inbox.opret_eller_hent(bruger_id=b, kildetype="nexus", kilde_id="race")
        except Exception:  # noqa: BLE001 - en samtidig skrivelås-fejl tæller ikke som en række
            pass
    ts = [threading.Thread(target=p, args=(b,)) for b in (KAN, LEG)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    monkeypatch.setattr(db_inbox, "connect", orig_connect)
    assert len(_raekker("race")) == 2                    # uden låsen: én række pr. alias


def test_fremmed_transaktion_respekteres_aldrig_committet_eller_rullet_tilbage(monkeypatch, tmp_path, katalog, flag):
    sti = tmp_path / "f.db"
    ydre = sqlite3.connect(sti)
    ydre.row_factory = sqlite3.Row
    ydre.isolation_level = None                          # vi styrer transaktionen eksplicit

    @contextmanager
    def _fremmed():
        yield ydre
    monkeypatch.setattr(db_inbox, "connect", _fremmed)
    monkeypatch.setattr(db_inbox, "_skema_klar", False)
    db_inbox._ensure_skema(ydre)
    ydre.execute("BEGIN")
    r = db_inbox.opret_eller_hent(bruger_id=LEG, kildetype="nexus", kilde_id="x")
    assert r["status"] == "ok" and ydre.in_transaction            # vi har hverken committet eller rullet den fremmede tilbage
    ydre.execute("ROLLBACK")
    assert ydre.execute("SELECT COUNT(*) FROM inbox_items").fetchone()[0] == 0   # ejeren af transaktionen afgjorde udfaldet
    ydre.close()


# --- 2/4: præcist match vs flere match; ukendt/tvetydig/tilbagekaldt ----------------------------------------------------------

def test_praecist_match_skjuler_ikke_en_aaben_forpligtelse_under_et_alias(db, flag):
    flag["skriv"] = False                                                                               # alias-rækken skal STÅ under aliasset
    db_inbox.opret_eller_hent(bruger_id=LEG, kildetype="nexus", kilde_id="k", kraever_handling=True)   # åben under alias
    flag_skriv = db_inbox_alias.skriv_aktiv
    with db_inbox.connect() as c:                                                                       # historisk: også en kanonisk
        c.execute("INSERT INTO inbox_items (bruger_id,kildetype,kilde_id,status,created_at) VALUES (?,?,?,?,?)",
                  (KAN, "nexus", "k", "aaben", "2026-12-24T00:00:00"))
    foer = _raekker("k")
    r = db_inbox.afgoer(bruger_id=KAN, kilde_id="k", ny_status="done")
    assert r == {"status": "kollision", "id": "k", "aabne_under_alias": [r["aabne_under_alias"][0]]}    # typet, ingen succes
    assert db_inbox.genaabn_af_kilde(bruger_id=KAN, kilde_id="k")["status"] == "kollision"
    assert _raekker("k") == foer                                                                        # intet lukket, intet skjult
    assert sorted(p["status"] for p in db_inbox.liste(bruger_id=KAN) if p["kilde_id"] == "k") == ["aaben", "aaben"]   # begge synlige
    assert flag_skriv is not None


def test_praecist_match_uden_aaben_alias_kan_stadig_lukkes(db, flag):
    flag["skriv"] = False
    db_inbox.opret_eller_hent(bruger_id=LEG, kildetype="nexus", kilde_id="k")
    db_inbox.afgoer(bruger_id=LEG, kilde_id="k", ny_status="done")        # alias-rækken er allerede lukket
    with db_inbox.connect() as c:
        c.execute("INSERT INTO inbox_items (bruger_id,kildetype,kilde_id,status,created_at) VALUES (?,?,?,?,?)",
                  (KAN, "nexus", "k", "aaben", "2026-12-24T00:00:00"))
    assert db_inbox.afgoer(bruger_id=KAN, kilde_id="k", ny_status="done")["status"] == "ok"


def test_tvetydig_mutation_bliver_aldrig_autoriseret_af_et_praecist_match_andetsteds(db, katalog, flag):
    flag["skriv"] = False
    katalog["tokens"][LEG2] = KAN
    katalog["aliaser"][KAN] = (KAN, LEG, LEG2)
    db_inbox.opret_eller_hent(bruger_id=LEG, kildetype="nexus", kilde_id="k")
    with db_inbox.connect() as c:
        c.execute("INSERT INTO inbox_items (bruger_id,kildetype,kilde_id,status,created_at) VALUES (?,?,?,?,?)",
                  (LEG2, "nexus", "k", "aaben", "2026-12-24T00:00:00"))
    foer = _raekker("k")
    for kald in (lambda: db_inbox.afgoer(bruger_id=KAN, kilde_id="k", ny_status="done"),
                 lambda: db_inbox.genaabn_af_kilde(bruger_id=KAN, kilde_id="k"),
                 lambda: db_inbox.opdater_beskrivelse(bruger_id=KAN, kilde_id="k", beskrivelse="x"),
                 lambda: db_inbox.saet_udloeb(bruger_id=KAN, kilde_id="k", expires_at="2027-01-01T00:00:00")):
        assert kald()["status"] in {"ukendt", "fejl", "kollision"}
    assert _raekker("k") == foer


def test_ukendt_identitet_faar_ingen_authority_og_ingen_aliasset(db):
    db_inbox.opret_eller_hent(bruger_id=LEG, kildetype="nexus", kilde_id="k")
    for ukendt in ("ukendt-id", "bjorn", ""):
        assert db_inbox.hent(bruger_id=ukendt, kilde_id="k") is None
        assert db_inbox.afgoer(bruger_id=ukendt, kilde_id="k", ny_status="done")["status"] in {"ukendt", "fejl"}
        assert db_inbox.liste(bruger_id=ukendt) == []
    assert [r[3] for r in _raekker("k")] == ["aaben"]


def test_ukendt_producent_skriver_uaendret_og_faar_ingen_post_hos_ejeren(db):
    db_inbox.opret_eller_hent(bruger_id="ukendt-id", kildetype="nexus", kilde_id="k")
    assert _raekker("k") == [("ukendt-id", "nexus", "k", "aaben")]
    assert db_inbox.hent(bruger_id=KAN, kilde_id="k") is None and db_inbox.liste(bruger_id=KAN) == []


def test_tilbagekaldt_alias_giver_hverken_laesning_mutation_eller_normalisering(db, katalog, flag):
    flag["skriv"] = False
    db_inbox.opret_eller_hent(bruger_id=LEG, kildetype="nexus", kilde_id="a")
    katalog["tokens"].pop(LEG)
    katalog["aliaser"][KAN] = (KAN,)
    flag["skriv"] = True
    assert db_inbox.hent(bruger_id=KAN, kilde_id="a") is None
    db_inbox.opret_eller_hent(bruger_id=LEG, kildetype="nexus", kilde_id="b")
    assert ("1246415163-legacy", "nexus", "b", "aaben") in _raekker("b")           # ikke omdirigeret til KAN


# --- 3: register_occurrence --------------------------------------------------------------------------------------------------

def _reg(owner, occ="o1", tekst="x"):
    return db_inbox_admission.register_occurrence(owner=owner, kind="reminder", source_id="s1", occurrence=occ, payload={"tekst": tekst})


def test_register_occurrence_dedup_paa_tvaers_af_aliaser(db, flag):
    flag["skriv"] = False
    r1 = _reg(LEG)
    r2 = _reg(KAN)
    assert r1["status"] == "parked" and r2["status"] == "deduped" and r2["kilde_id"] == r1["kilde_id"]
    assert len(_raekker()) == 1


def test_register_occurrence_skriver_kanonisk_naar_skrivning_er_taendt(db):
    r = _reg(LEG)
    [(ejer, *_)] = _raekker()
    assert ejer == KAN and r["status"] == "parked"
    assert _reg(LEG)["status"] == "deduped" and _reg(KAN)["status"] == "deduped" and len(_raekker()) == 1


def test_register_occurrence_uden_flag_er_uaendret(db, flag):
    flag["laes"] = False
    _reg(LEG)
    _reg(KAN)
    assert sorted(r[0] for r in _raekker()) == sorted([LEG, KAN])                   # som i dag: to nøgler, to rækker


def test_register_occurrence_tvetydig_er_konflikt_ikke_et_valg(db, katalog, flag):
    flag["skriv"] = False
    katalog["tokens"][LEG2] = KAN
    katalog["aliaser"][KAN] = (KAN, LEG, LEG2)
    flag["laes"] = False
    _reg(LEG)
    _reg(LEG2)
    flag["laes"] = True
    foer = _raekker()
    r = _reg(KAN)
    assert r["status"] == "conflict" and r["reason"] == "tvetydig_ejer"
    assert _raekker() == foer


def test_register_occurrence_samtidige_producenter_en_raekke(db, flag):
    flag["skriv"] = False
    bar = threading.Barrier(2)
    ud = []

    def p(b):
        bar.wait()
        ud.append(_reg(b)["status"])
    ts = [threading.Thread(target=p, args=(b,)) for b in (KAN, LEG)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(ud) == ["deduped", "parked"] and len(_raekker()) == 1


# --- 3b: pause-reconciliation (fremmed transaktion) ----------------------------------------------------------------------------

def test_skrivende_ejer_i_en_fremmed_transaktion_roerer_den_ikke(db):
    c = sqlite3.connect(db)
    c.isolation_level = None
    c.execute("BEGIN IMMEDIATE")
    c.execute("INSERT INTO inbox_items (bruger_id,kildetype,kilde_id,status,created_at) VALUES (?,?,?,?,?)",
              (LEG, "routine_event", "ev1", "aaben", "2026-12-24T00:00:00"))
    assert db_inbox_alias.skrivende_ejer(c, KAN, "ev1", kildetype="routine_event") == LEG      # findes under alias → genbrug
    assert db_inbox_alias.skrivende_ejer(c, KAN, "ev2", kildetype="routine_event") == KAN      # ny → kanonisk
    assert c.in_transaction                                                                     # kalderens transaktion urørt
    c.execute("ROLLBACK")
    c.close()
