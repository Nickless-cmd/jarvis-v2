"""Projektionen må klippe — men aldrig tavst.

Målt 2/12-2026: syv steder klippede et agent-/research-svar ved 12.000 tegn
uden at sige det, så et svar på 12.000 tegn og et på 40.000 så identiske ud.
"""
from __future__ import annotations

from core.tools.projektion import STANDARD_MAKS, med_projektion, projektion


def test_kort_tekst_gaar_uaendret_igennem():
    vist, meta = projektion("hej")
    assert vist == "hej"
    assert meta == {}


def test_none_og_tom_er_ikke_afkortet():
    assert projektion(None) == (None, {})
    assert projektion("") == ("", {})


def test_praecis_ved_loftet_klippes_ikke():
    tekst = "x" * STANDARD_MAKS
    vist, meta = projektion(tekst)
    assert vist == tekst
    assert meta == {}


def test_over_loftet_baerer_markering_og_fuld_laengde():
    tekst = "x" * (STANDARD_MAKS + 500)
    vist, meta = projektion(tekst)
    assert meta["afkortet"] is True
    assert meta["fuld_laengde"] == STANDARD_MAKS + 500
    assert meta["vist_laengde"] == STANDARD_MAKS
    # Markeringen skal stå I teksten — en læser må ikke skulle slå et sidefelt op.
    assert "afkortet" in vist
    assert str(STANDARD_MAKS + 500) in vist


def test_med_projektion_saetter_felt_og_meta():
    svar = med_projektion({"status": "ok"}, "reply", "y" * 20000)
    assert svar["status"] == "ok"
    assert svar["afkortet"]["fuld_laengde"] == 20000
    assert "afkortet" in svar["reply"]


def test_med_projektion_uden_klip_saetter_ingen_meta():
    svar = med_projektion({"status": "ok"}, "reply", "kort")
    assert svar["reply"] == "kort"
    assert "afkortet" not in svar


def test_negativ_kontrol_et_klippet_svar_kan_ikke_se_komplet_ud():
    """Den negative kontrol: uden markeringen ville de to svar være ens."""
    kort = "z" * STANDARD_MAKS
    lang = "z" * (STANDARD_MAKS * 3)
    vist_kort, meta_kort = projektion(kort)
    vist_lang, meta_lang = projektion(lang)
    assert meta_kort == {} and meta_lang != {}
    assert vist_kort != vist_lang
