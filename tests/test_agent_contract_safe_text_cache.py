"""safe_text maa ikke koere hele redact-moensterlisten igen for tekst den har set.

MAALT 21/12-2026 (py-spy, 28 vinduer a 30 s, 30.106 samples): ``feed`` ->
``_build_rows`` -> ``safe_text`` -> ``redact`` var 33-40 % af ALL api-CPU. Ejeren har
1.571 agenter, og hver genberegning (cachen holder 3 s) koerer ``_row`` paa dem alle med
tre ``safe_text``-kald. Teksten er den samme fra gang til gang.
"""
from __future__ import annotations

import pytest

from core.services import agent_contract_projection as acp
from core.services import secret_redaction


@pytest.fixture(autouse=True)
def _tom_cache():
    acp._SAFE_TEXT_CACHE.clear()
    yield
    acp._SAFE_TEXT_CACHE.clear()


@pytest.fixture
def redact_kald(monkeypatch):
    kald: list[str] = []
    orig = secret_redaction.redact

    def taellende(text):
        kald.append(text)
        return orig(text)

    monkeypatch.setattr(secret_redaction, "redact", taellende)
    return kald


def test_samme_tekst_redigeres_kun_een_gang(redact_kald):
    a = acp.safe_text("rutinen koerte fint")
    b = acp.safe_text("rutinen koerte fint")
    c = acp.safe_text("noget helt andet")
    assert a == b == "rutinen koerte fint"
    assert c == "noget helt andet"
    assert redact_kald == ["rutinen koerte fint", "noget helt andet"]


def test_hemmeligheder_er_stadig_maskeret_ogsaa_fra_cachen():
    tekst = "brug nøglen sk-ant-api03-ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789abcd nu"
    foerste = acp.safe_text(tekst)
    andet = acp.safe_text(tekst)
    assert foerste == andet
    assert "ABCDEFGHIJKLMNOPQRSTUVWXYZ" not in foerste


def test_resultat_er_identisk_med_ucachet_beregning():
    tekster = ["a\x00b  c\n d", "x" * 500, "Authorization: Bearer abcdefghijklmnopqrstuvwxyz012345", "", None]
    for t in tekster:
        for limit in (50, acp.SUMMARY_LIMIT):
            acp._SAFE_TEXT_CACHE.clear()
            friskt = acp.safe_text(t, limit)
            cachet = acp.safe_text(t, limit)
            assert cachet == friskt


def test_forskellig_graense_giver_forskelligt_resultat(redact_kald):
    lang = "x" * 100
    kort = acp.safe_text(lang, 10)
    fuld = acp.safe_text(lang, 200)
    assert len(kort) == 10 and kort.endswith("…")
    assert fuld == lang


def test_fejl_i_redact_giver_tom_streng_og_caches_ikke(monkeypatch):
    """SAMME redact-funktion fejler foerst og virker bagefter — ellers er noeglen en anden
    og testen kan ikke se om fejlen blev husket."""
    tilstand = {"nede": True}

    def vaklende(text):
        if tilstand["nede"]:
            raise RuntimeError("redact nede")
        return text

    monkeypatch.setattr(secret_redaction, "redact", vaklende)
    assert acp.safe_text("hemmeligt") == ""
    tilstand["nede"] = False
    assert acp.safe_text("hemmeligt") == "hemmeligt", "en fejl maa aldrig blive husket som tom tekst"


def test_cachen_er_begraenset():
    for i in range(acp._SAFE_TEXT_CACHE_MAX + 25):
        acp.safe_text(f"tekst nummer {i}")
    assert len(acp._SAFE_TEXT_CACHE) == acp._SAFE_TEXT_CACHE_MAX


def test_cachen_holder_ikke_inddata_men_kun_afkortet_resultat():
    stor = "y" * 2_000_000
    acp.safe_text(stor)
    assert all(len(v) <= acp.SUMMARY_LIMIT for v in acp._SAFE_TEXT_CACHE.values())
