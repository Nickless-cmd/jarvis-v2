"""Kanonisk skrivning (trin 1b del 2) og overgangen mellem alias-bevidst læsning og kanonisk skrivning: ingen dubletter, ingen
tabte forpligtelser, ingen bredere autorisation — og et ærligt billede af hvad en tilbagerulning ikke kan gendanne."""
from __future__ import annotations

import sqlite3
from collections import Counter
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


def _skriv(bruger, kilde, kt="nexus", **kw):
    r = db_inbox.opret_eller_hent(bruger_id=bruger, kildetype=kt, kilde_id=kilde, **kw)
    assert r["status"] == "ok", r
    return r


def _raekker():
    with db_inbox.connect() as c:
        return [(r["bruger_id"], r["kildetype"], r["kilde_id"], r["status"]) for r in c.execute(
            "SELECT bruger_id,kildetype,kilde_id,status FROM inbox_items ORDER BY id")]


def _ingen_dubletter_for_personen():
    noegler = Counter((kt, k) for b, kt, k, _ in _raekker() if b in (KAN, LEG, LEG2))
    assert [n for n in noegler.values() if n > 1] == [], noegler


def test_skrivning_slukket_giver_legacy_som_i_dag(db, flag):
    flag["skriv"] = False
    _skriv(LEG, "a")
    assert _raekker() == [(LEG, "nexus", "a", "aaben")]


def test_skrivning_kraever_alias_laesning(db, flag):
    flag["laes"] = False
    _skriv(LEG, "a")
    assert _raekker() == [(LEG, "nexus", "a", "aaben")]                  # skrive-flag alene normaliserer intet


def test_ny_post_fra_en_legacy_producent_skrives_kanonisk(db):
    _skriv(LEG, "a")
    assert _raekker() == [(KAN, "nexus", "a", "aaben")]
    assert db_inbox_alias.tael["skrevet_kanonisk"] == 1


def test_eksisterende_legacy_post_genbruges_ikke_duplikeres(db, flag):
    flag["skriv"] = False
    _skriv(LEG, "a")
    flag["skriv"] = True
    _skriv(LEG, "a")
    _skriv(KAN, "a")
    assert _raekker() == [(LEG, "nexus", "a", "aaben")]


def test_to_producenter_samme_nye_noegle_giver_een_raekke(db):
    _skriv(LEG, "k")
    _skriv(KAN, "k")
    assert _raekker() == [(KAN, "nexus", "k", "aaben")]


@pytest.mark.parametrize("producent", ["bjorn", "ukendt-id", ANDEN])
def test_workspace_navn_ukendt_og_andre_skrives_uaendret(db, producent):
    _skriv(producent, "k")
    assert _raekker() == [(producent, "nexus", "k", "aaben")]            # aldrig omdirigeret til KAN


def test_ukendt_ejer_taelles_men_afvises_ikke(db):
    _skriv("bjorn", "k")
    assert (db_inbox_alias.tael["ukendt_ejer"], db_inbox_alias.tael["skrevet_uaendret"], db_inbox_alias.tael["skrevet_kanonisk"]) == (1, 1, 0)


def test_tilbagekaldt_alias_normaliseres_ikke(db, katalog):
    katalog["tokens"].pop(LEG)
    katalog["aliaser"][KAN] = (KAN,)
    _skriv(LEG, "k")
    assert _raekker() == [(LEG, "nexus", "k", "aaben")]


def test_ensrettet_alias_normaliseres_ikke(db, katalog):
    katalog["aliaser"][KAN] = (KAN,)                                     # LEG -> KAN, men KAN har ikke LEG: ikke to-vejs
    _skriv(LEG, "k")
    assert _raekker() == [(LEG, "nexus", "k", "aaben")]


def test_tvetydig_historisk_tilstand_faar_ingen_tredje_raekke(db, katalog):
    katalog["tokens"][LEG2] = KAN
    katalog["aliaser"][KAN] = (KAN, LEG, LEG2)
    _skriv(ANDEN, "skema")                                               # opretter tabellen
    with db_inbox.connect() as c:
        for b in (LEG, LEG2):
            c.execute("INSERT INTO inbox_items (bruger_id,kildetype,kilde_id,status,created_at) VALUES (?,?,?,?,?)",
                      (b, "nexus", "k", "aaben", "2026-12-23T00:00:00"))
    foer = _raekker()
    r = db_inbox.opret_eller_hent(bruger_id=KAN, kildetype="nexus", kilde_id="k")
    assert r["status"] == "fejl" and r["error"].startswith("tvetydig_ejer")
    assert _raekker() == foer                                            # ingen tredje række, ingen af de to rørt


# --- item 10: rollback og recovery over overgangen ---------------------------------------------------------------------

def test_tilbagerulning_skrivning_foer_laesning_mister_intet(db, flag):
    # A: kun legacy-skrivning
    flag["skriv"] = False
    _skriv(LEG, "gammel", kraever_handling=True)
    # B: alias-læsning + kanonisk skrivning
    flag["skriv"] = True
    _skriv(LEG, "gammel")                                                # dedup
    _skriv(LEG, "ny1", kraever_handling=True)                            # kanonisk
    _skriv(KAN, "ny2")
    assert sorted(r[:3] for r in _raekker()) == sorted([(LEG, "nexus", "gammel"), (KAN, "nexus", "ny1"), (KAN, "nexus", "ny2")])
    _ingen_dubletter_for_personen()
    # C: ROLLBACK 1 — skrivning slukkes (læsning bliver)
    flag["skriv"] = False
    _skriv(LEG, "ny3")                                                   # tilbage til legacy for NYE nøgler
    _skriv(LEG, "ny1")                                                   # findes kanonisk -> dedup, ingen dublet
    _ingen_dubletter_for_personen()
    # begge familier ser ALT, og forpligtelser lukkes præcis én gang uanset hvem der lukker
    assert sorted(p["kilde_id"] for p in db_inbox.liste(bruger_id=LEG)) == ["gammel", "ny1", "ny2", "ny3"]
    assert sorted(p["kilde_id"] for p in db_inbox.liste(bruger_id=KAN)) == ["gammel", "ny1", "ny2", "ny3"]
    assert db_inbox.afgoer(bruger_id=LEG, kilde_id="ny1", ny_status="done")["status"] == "ok"
    assert db_inbox.afgoer(bruger_id=KAN, kilde_id="ny1", ny_status="done")["status"] == "allerede"
    assert db_inbox.afgoer(bruger_id=KAN, kilde_id="gammel", ny_status="done")["status"] == "ok"
    assert db_inbox.afgoer(bruger_id=LEG, kilde_id="gammel", ny_status="done")["status"] == "allerede"


def test_tilbagerulning_af_laesning_efter_kanonisk_skrivning_er_et_dokumenteret_synlighedstab_ikke_et_datatab(db, flag):
    """DEN ÆRLIGE GRÆNSE: rækker skrevet kanonisk mens flaget var tændt kan en ren legacy-læser (alias slukket) ikke se. Intet går
    tabt og intet duplikeres; synligheden vender tilbage når alias-læsningen tændes. Derfor SKAL skrivning slukkes FØR læsning, og
    læsning må først slukkes når migreringen er gennemført eller de kanoniske rækker er migreret tilbage."""
    _skriv(LEG, "a", kraever_handling=True)                              # kanonisk
    flag["skriv"] = False
    flag["laes"] = False                                                 # rollback i FORKERT rækkefølge (begge)
    assert db_inbox.hent(bruger_id=LEG, kilde_id="a") is None            # legacy-læser ser den ikke (dokumenteret)
    assert db_inbox.hent(bruger_id=KAN, kilde_id="a")["status"] == "aaben"      # kanonisk læser ser den; forpligtelsen er ikke tabt
    assert _raekker() == [(KAN, "nexus", "a", "aaben")]
    _skriv(LEG, "a")                                                     # uden alias-dedup: en dublet under legacy (kendt konsekvens)
    assert len([r for r in _raekker() if r[2] == "a"]) == 2
    # RECOVERY: begge flag tændes igen — dubletten er nu en KOLLISION som migreringen skal afgøre eksplicit (ikke en stille skade)
    flag["laes"] = flag["skriv"] = True
    assert sorted(r[0] for r in _raekker() if r[2] == "a") == sorted([KAN, LEG])


def test_rollback_i_den_rigtige_raekkefoelge_efterlader_ingen_dublet(db, flag):
    _skriv(LEG, "a", kraever_handling=True)                              # kanonisk
    flag["skriv"] = False                                                # 1. skrivning først
    _skriv(LEG, "a")                                                     # alias-læsning stadig tændt: dedup
    assert _raekker() == [(KAN, "nexus", "a", "aaben")]
    _ingen_dubletter_for_personen()


def test_normalisering_udvider_ikke_authority_for_andre(db, katalog):
    """Normalisering flytter KUN en verificeret alias til sin egen kanoniske bruger; en anden brugers kanoniske id er uændret."""
    _skriv(ANDEN, "x")
    _skriv(LEG, "y")
    rows = {r[2]: r[0] for r in _raekker()}
    assert rows == {"x": ANDEN, "y": KAN}
    assert db_inbox.hent(bruger_id=ANDEN, kilde_id="y") is None and db_inbox.hent(bruger_id=KAN, kilde_id="x") is None


@pytest.mark.parametrize("laes,skriv,forventet", [(False, False, False), (True, False, False), (False, True, False), (True, True, True)])
def test_skriveflaget_virker_kun_sammen_med_laeseflaget(monkeypatch, laes, skriv, forventet):
    """Den ÆGTE flaglogik (fixturen ovenfor erstatter den): skrivning uden alias-læsning ville skabe dubletter og usynlige rækker."""
    db_inbox_alias.ryd_til_test()
    monkeypatch.setattr(db_inbox_alias, "_flag", lambda navn: laes if navn == "inbox_alias_laesning" else skriv)
    assert db_inbox_alias.skriv_aktiv() is forventet
    db_inbox_alias.ryd_til_test()
