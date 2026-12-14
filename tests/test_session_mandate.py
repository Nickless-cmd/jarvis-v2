"""Regressionstest for session_mandate — mandat der holder gennem flere ture.

Bygget 3/12-2026. Bjørn måtte gentage «du har fuld mandat» hver tur, fordi
myndigheden boede i en tur-instruks. Testen låser de egenskaber der gør at
den ikke kan gentage sig:

* session-scope lækker IKKE til en anden session
* tids-scope udløber af sig selv (målt med et fremtidigt ``now``)
* et udløbet mandat forsvinder fra prompt-sektionen uden oprydning
* revoke kræver en grund
* tom sektion når intet er aktivt (så den stabile prompt er byte-identisk)
* sektionen har INGEN nedtælling — kun fast udløbstidspunkt (cache-værn)
"""
from __future__ import annotations

import time

import pytest

from core.services import session_mandate as sm


@pytest.fixture(autouse=True)
def _isoleret_lager(tmp_path, monkeypatch):
    """Hver test får sit eget lager — ellers ville testene se hinandens mandater."""
    monkeypatch.setattr(sm.state_store, "_STATE_DIR", tmp_path / "state")


def test_tom_tilstand_giver_tom_sektion():
    assert sm.active("s1") == []
    assert sm.section("s1") == ""


def test_session_mandat_laekker_ikke_til_anden_session():
    sm.grant("fuld mandat", scope="session", session_id="s1")
    assert len(sm.active("s1")) == 1
    assert sm.active("s2") == []


def test_tidsbestemt_mandat_gaelder_alle_sessioner():
    sm.grant("rør main frit", scope="time", ttl_seconds=7200)
    assert len(sm.active("s1")) == 1
    assert len(sm.active("s2")) == 1


def test_tidsbestemt_mandat_udloeber_af_sig_selv():
    sm.grant("kort mandat", scope="time", ttl_seconds=60)
    senere = time.time() + 120
    assert sm.active("s1", now=senere) == []
    # ... og det forsvinder også fra prompten uden nogen oprydning
    assert "kort mandat" not in sm.section("s1", now=senere)
    assert "kort mandat" in sm.section("s1")  # endnu ikke udloebet


def test_session_mandat_udloeber_ikke():
    sm.grant("session-mandat", scope="session", session_id="s1")
    langt_senere = time.time() + 86400 * 30
    assert len(sm.active("s1", now=langt_senere)) == 1


def test_revoke_kraever_grund():
    r = sm.grant("x", scope="session", session_id="s1")
    with pytest.raises(ValueError):
        sm.revoke(r["mandate_id"])
    sm.revoke(r["mandate_id"], reason="afsluttet")
    assert sm.active("s1") == []


def test_revoke_er_idempotent():
    r = sm.grant("x", scope="session", session_id="s1")
    foerste = sm.revoke(r["mandate_id"], reason="a")
    anden = sm.revoke(r["mandate_id"], reason="b")
    assert foerste["revoked_reason"] == "a"
    assert anden["revoked_reason"] == "a"  # første grund står


def test_validering_afviser_ugyldige_mandater():
    with pytest.raises(ValueError):
        sm.grant("", scope="session", session_id="s1")
    with pytest.raises(ValueError):
        sm.grant("x", scope="session", session_id="")
    with pytest.raises(ValueError):
        sm.grant("x", scope="time", ttl_seconds=0)
    with pytest.raises(ValueError):
        sm.grant("x", scope="fjollet", session_id="s1")


def test_sektion_har_ingen_nedtaelling():
    """Cache-værnet: teksten må ikke ændre sig fra tur til tur.

    Et «47 min tilbage» ville invalidere prompt-præfikset hver tur. Kun det
    faste udløbstidspunkt må stå.
    """
    sm.grant("tidsbundet", scope="time", ttl_seconds=3600)
    a = sm.section("s1")
    time.sleep(0.01)
    b = sm.section("s1")
    assert a == b, "sektionen ændrede sig uden at mandatet skiftede tilstand"
    import re
    assert not re.search(r"\d+\s*(min|sekund|time|dag)", a.lower()), (
        "sektionen indeholder et nedtaellingstal — det ville invalidere praefikset hver tur"
    )


def test_sektion_naevner_ikke_at_mandatet_ophaever_gates():
    """Et mandat udvider hvad jeg må inden for policy — det ophæver ikke gates."""
    sm.grant("fuld mandat", scope="session", session_id="s1")
    tekst = sm.section("s1")
    assert "runtime-policy" in tekst
    assert "godkendelse" in tekst
