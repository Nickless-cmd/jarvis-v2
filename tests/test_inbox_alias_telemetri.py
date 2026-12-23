"""Aggregeret telemetri for alias-identitet: tællere + resolverlatens til Mission Control via den eksisterende tidsserie — aldrig en
event pr. almindeligt opslag, og aldrig en påvirkning af indbakken hvis telemetrien fejler."""
from __future__ import annotations

import pytest

from core.runtime import db_inbox_alias as al
from core.services import central_timeseries as ts
from core.services import inbox_identity as ident

KAN, LEG = "cec46ec0-kanonisk", "1246415163-legacy"


@pytest.fixture
def miljo(monkeypatch):
    state = {"tokens": {KAN: KAN, LEG: KAN}, "aliaser": {KAN: (KAN, LEG)}}
    monkeypatch.setattr(ident, "resolve_canonical_identity", lambda t: state["tokens"].get(str(t)))
    monkeypatch.setattr(ident, "canonical_identity_aliases", lambda k: state["aliaser"].get(str(k), (str(k),)))
    monkeypatch.setattr(al, "aktiv", lambda: True)
    monkeypatch.setattr(al, "skriv_aktiv", lambda: True)
    ident.ryd_cache()
    al.ryd_til_test()
    ts._reset_for_tests()
    yield state
    ts._reset_for_tests()
    al.ryd_til_test()
    ident.ryd_cache()


def _samples():
    return ts.recent("inbox", "alias_identitet")


def test_mange_opslag_giver_hoejst_een_sample_pr_vindue_ikke_en_event_pr_opslag(miljo):
    for _ in range(500):
        al.kandidater(KAN)
    assert al.tael["resolver_kald"] == 500
    assert len(_samples()) <= 1                                          # højst den første flush; 499 opslag skrev INTET
    al.flush_telemetri(tvungen=True)
    s = _samples()
    assert len(s) <= 2
    meta = s[-1].meta
    assert meta["resolver_n"] > 0 and meta["resolver_p50_ms"] <= meta["resolver_p95_ms"] <= meta["resolver_p99_ms"]


def test_vindues_samplen_bærer_deltaer_for_alle_krævede_taellere(miljo):
    al.kandidater(KAN)                                                   # aktiv, kendt
    al.kandidater("ukendt-id")                                           # ukendt_ejer
    miljo["aliaser"][KAN] = (KAN,)                                       # LEG slår ikke tilbage længere → afvist
    al.kandidater(LEG)
    al.tael["alias_brugt"] += 2
    al.tael["tvetydig"] += 1
    al.tael["skrevet_kanonisk"] += 3
    ts._reset_for_tests()
    sample = al.flush_telemetri(tvungen=True)
    for noegle, forventet in (("alias_brugt", 2), ("tvetydig", 1), ("skrevet_kanonisk", 3), ("ukendt_ejer", 2), ("afvist_identitet", 1),
                              ("resolver_kald", 3)):
        assert sample[noegle] == forventet, (noegle, sample)
    assert sample["flag_laes"] is True and sample["flag_skriv"] is True
    assert _samples()[-1].meta == sample                                 # præcis det der blev sendt til Mission Control


def test_naeste_vindue_er_deltaer_ikke_akkumulerede_totaler(miljo):
    al.kandidater(KAN)
    first = al.flush_telemetri(tvungen=True)
    al.kandidater(KAN)
    al.kandidater(KAN)
    second = al.flush_telemetri(tvungen=True)
    assert (first["resolver_kald"], second["resolver_kald"]) == (1, 2)


def test_stille_vindue_skriver_intet(miljo):
    assert al.flush_telemetri(tvungen=True) is None
    assert _samples() == []


def test_throttle_flush_sker_ikke_foer_vinduet_er_gaaet(miljo):
    al.kandidater(KAN)                                                  # vinduet starter ved første aktivitet
    start = al._sidste_flush
    assert start > 0
    assert al.flush_telemetri(nu=start + al.FLUSH_INTERVAL_S - 1) is None
    assert al.flush_telemetri(nu=start + al.FLUSH_INTERVAL_S + 1)["resolver_kald"] == 1


def test_resolverfejl_og_afvist_identitet_tælles_og_udvider_intet(miljo, monkeypatch):
    monkeypatch.setattr(ident, "resolve_canonical_identity", lambda t: (_ for _ in ()).throw(RuntimeError("db nede")))
    assert al.kandidater(KAN) == (KAN,)
    assert al.tael["resolver_fejl"] == 1 and al.tael["ukendt_ejer"] == 1


def test_telemetri_der_fejler_paavirker_ikke_opslaget(miljo, monkeypatch):
    monkeypatch.setattr(ts, "record", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("kv nede")))
    assert al.kandidater(KAN) == (KAN, LEG)
    assert al.flush_telemetri(tvungen=True) is not None                  # forsøgte, fejlen blev slugt


@pytest.mark.parametrize("data,p,forventet", [([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 50, 5), ([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 95, 10),
                                              ([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 99, 10), ([7], 99, 7), ([], 50, 0.0)])
def test_procentiler_er_naermeste_rang(data, p, forventet):
    assert al._procentil([float(x) for x in data], p) == forventet


def test_flaget_slukket_taeller_og_maaler_intet(monkeypatch):
    monkeypatch.setattr(al, "aktiv", lambda: False)
    al.ryd_til_test()
    for _ in range(10):
        al.kandidater(KAN)
    assert al.tael["resolver_kald"] == 0 and al.flush_telemetri(tvungen=True) is None


def test_samplen_ses_i_mission_controls_tidsserie_snapshot(miljo):
    al.kandidater(KAN)
    al.flush_telemetri(tvungen=True)
    snap = ts.snapshot()
    assert any("alias_identitet" in str(k) for k in (snap.get("series") or snap).keys() if True) or "alias_identitet" in str(snap)
