"""Rollback under overgangen alias-læsning → kanonisk skrivning med aktive producenter, åbne forpligtelser og samtidige sessioner.

Tre ting må ikke blandes sammen:
* DATATAB: en forpligtelse/række forsvinder. Må ALDRIG ske i nogen rækkefølge.
* SYNLIGHEDSTAB: rækken findes, men en læser kan ikke se den. Sker kun ved FORKERT rækkefølge (læsning slukket efter kanonisk skrivning);
  forsvinder når flaget tændes igen.
* GENOPRETTELIG KONFLIKT: samme kildeidentitet findes under to ejer-id'er. Sker kun ved FORKERT rækkefølge, er detekterbar (gruppér på
  (kildetype, kilde_id) på tværs af aliaser) og afgøres eksplicit af migreringens kollisionsløsning — aldrig stille.
"""
from __future__ import annotations

import sqlite3
import threading
from collections import Counter
from contextlib import contextmanager

import pytest

from core.runtime import db_inbox, db_inbox_alias
from core.services import inbox_identity as ident

KAN, LEG = "cec46ec0-kanonisk", "1246415163-legacy"
N = 24


@pytest.fixture
def miljo(monkeypatch, tmp_path):
    state = {"tokens": {KAN: KAN, LEG: KAN}, "aliaser": {KAN: (KAN, LEG)}}
    monkeypatch.setattr(ident, "resolve_canonical_identity", lambda t: state["tokens"].get(str(t)))
    monkeypatch.setattr(ident, "canonical_identity_aliases", lambda k: state["aliaser"].get(str(k), (str(k),)))
    flag = {"laes": True, "skriv": True}
    monkeypatch.setattr(db_inbox_alias, "aktiv", lambda: flag["laes"])
    monkeypatch.setattr(db_inbox_alias, "skriv_aktiv", lambda: flag["laes"] and flag["skriv"])
    ident.ryd_cache()
    db_inbox_alias.ryd_til_test()
    sti = tmp_path / "i.db"

    @contextmanager
    def _connect():
        k = sqlite3.connect(sti, timeout=20.0)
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
    yield flag
    ident.ryd_cache()


def _producer_alle(keys, bruger_for):
    ts = [threading.Thread(target=lambda k=k: db_inbox.opret_eller_hent(bruger_id=bruger_for(k), kildetype="nexus", kilde_id=k,
                                                                          kraever_handling=True)) for k in keys]
    [t.start() for t in ts]
    [t.join() for t in ts]


def _rows():
    with db_inbox.connect() as c:
        return [tuple(r) for r in c.execute("SELECT bruger_id, kilde_id, status FROM inbox_items")]


def _dubletter():
    return sorted(k for k, n in Counter(r[1] for r in _rows()).items() if n > 1)


def _synlige(bruger):
    return {p["kilde_id"] for p in db_inbox.liste(bruger_id=bruger, maks=1000)}


def test_korrekt_raekkefoelge_ingen_tab_ingen_dubletter_med_aktive_producenter_og_sessioner(miljo):
    flag = miljo
    keys = [f"k{i}" for i in range(N)]
    # FASE 1: begge flag tændt; kanonisk og legacy producent for SAMME nøgler samtidig + samtidige læsere
    laesefejl: list = []
    stop = threading.Event()

    def laeser(bruger):
        while not stop.is_set():
            try:
                db_inbox.liste(bruger_id=bruger, maks=1000)
            except Exception as exc:  # noqa: BLE001
                laesefejl.append(exc)
    ls = [threading.Thread(target=laeser, args=(b,)) for b in (KAN, LEG)]
    [t.start() for t in ls]
    _producer_alle(keys, lambda k: LEG if int(k[1:]) % 2 else KAN)
    _producer_alle(keys, lambda k: KAN if int(k[1:]) % 2 else LEG)           # samme nøgler, MODSAT id, samtidigt
    assert _dubletter() == [] and len(_rows()) == N
    # FASE 2: ROLLBACK 1 — skrivning slukkes (læsning bliver) midt i producenternes liv
    flag["skriv"] = False
    _producer_alle(keys + ["ny"], lambda k: LEG)
    stop.set()
    [t.join() for t in ls]
    assert laesefejl == []
    assert _dubletter() == []                                               # intet nyt oprettet for eksisterende nøgler
    assert sorted(r[1] for r in _rows()) == sorted(keys + ["ny"])           # INTET datatab: hver forpligtelse findes, præcis én gang
    assert all(r[2] == "aaben" for r in _rows())                            # alle forpligtelser stadig åbne
    assert _synlige(KAN) == _synlige(LEG) == set(keys + ["ny"])             # ingen synlighedstab for nogen session


def test_samtidig_lukning_fra_to_aliaser_lukker_praecis_een_gang(miljo):
    for i in range(10):
        db_inbox.opret_eller_hent(bruger_id=LEG, kildetype="nexus", kilde_id=f"o{i}", kraever_handling=True)
    udfald: list = []
    bar = threading.Barrier(2)

    def luk(bruger, k):
        bar.wait()
        udfald.append((k, db_inbox.afgoer(bruger_id=bruger, kilde_id=k, ny_status="done")["status"]))
    for i in range(10):
        bar.reset()
        ts = [threading.Thread(target=luk, args=(b, f"o{i}")) for b in (KAN, LEG)]
        [t.start() for t in ts]
        [t.join() for t in ts]
    for i in range(10):
        st = sorted(s for k, s in udfald if k == f"o{i}")
        assert st == ["allerede", "ok"], (i, st)


def test_forkert_raekkefoelge_er_synlighedstab_og_genoprettelig_konflikt_men_aldrig_datatab(miljo):
    flag = miljo
    keys = [f"k{i}" for i in range(N)]
    _producer_alle(keys, lambda k: LEG)                                      # skrevet KANONISK (begge flag tændt)
    assert {r[0] for r in _rows()} == {KAN}
    # FORKERT: læsning slukkes mens kanonisk skrivning har været tændt, og legacy-producenter fortsætter
    flag["laes"] = False
    _producer_alle(keys[:8], lambda k: LEG)
    # DATATAB? nej: hver forpligtelse findes stadig
    assert set(r[1] for r in _rows()) == set(keys)
    # SYNLIGHEDSTAB: en ren legacy-læser (læsning slukket) ser kun de nye legacy-rækker, ikke de 16 øvrige kanoniske
    assert _synlige(LEG) == set(keys[:8]) and _synlige(KAN) == set(keys)
    # GENOPRETTELIG KONFLIKT: 8 nøgler findes nu under begge ejer-id'er — detekterbar og eksplicit
    assert _dubletter() == sorted(keys[:8])
    # GENOPRETNING: flagene tændes igen → synligheden er tilbage, konflikterne er stadig de samme 8 (ingen stille skade)
    flag["laes"] = True
    assert _synlige(LEG) == set(keys)
    assert _dubletter() == sorted(keys[:8])
    # og en statusskift på en konflikt-nøgle afvises typet i stedet for at lukke den ene og skjule den anden
    assert db_inbox.afgoer(bruger_id=KAN, kilde_id="k0", ny_status="done")["status"] == "kollision"


def test_aabne_forpligtelser_overlever_flagskifte_uaendret(miljo):
    flag = miljo
    db_inbox.opret_eller_hent(bruger_id=LEG, kildetype="nexus", kilde_id="b", kraever_handling=True, bloker=True)
    foer = _rows()
    for laes, skriv in ((True, True), (True, False), (False, False), (True, False), (True, True)):
        flag["laes"], flag["skriv"] = laes, skriv
    assert _rows() == foer                                                    # flagskifte ændrer aldrig data
