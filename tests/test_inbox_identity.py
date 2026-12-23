"""Ejer-identitet: én autoritativ resolver, alias-bevidst uden bredere autorisation, fail-closed."""
from __future__ import annotations

import pytest

from core.services import inbox_identity as ident

KAN, LEG = "cec46ec0-kanonisk", "1246415163-legacy"


@pytest.fixture
def katalog(monkeypatch):
    """Et lille identitetskatalog der opfører sig som den rigtige resolver (aktiv bruger, entydig ekstern id)."""
    state = {
        "tokens": {KAN: KAN, LEG: KAN, "andens-id": "anden-kan", "anden-kan": "anden-kan"},
        "aliaser": {KAN: (KAN, LEG), "anden-kan": ("anden-kan", "andens-id")},
    }
    monkeypatch.setattr(ident, "resolve_canonical_identity", lambda t: state["tokens"].get(str(t)))
    monkeypatch.setattr(ident, "canonical_identity_aliases", lambda k: state["aliaser"].get(str(k), (str(k),)))
    ident.ryd_cache()
    yield state
    ident.ryd_cache()


def test_kanonisk_id_og_verificeret_alias_giver_samme_autoriserede_ejer(katalog):
    assert ident.kanonisk_ejer(KAN) == ident.kanonisk_ejer(LEG) == KAN
    assert ident.er_samme_ejer(KAN, LEG) and ident.er_samme_ejer(LEG, KAN)
    assert set(ident.verificerede_aliaser(KAN)) == {KAN, LEG}


@pytest.mark.parametrize("token", ["", None, "ukendt-id", "bjorn", "workspace-navn"])
def test_ukendt_og_workspace_navn_afvises_fail_closed(katalog, token):
    assert ident.kanonisk_ejer(token) is None
    assert not ident.er_samme_ejer(token, KAN) and not ident.er_samme_ejer(KAN, token)


def test_tvetydigt_alias_afvises(katalog):
    katalog["tokens"].pop(LEG)                       # resolveren finder ikke (eller flere) matches → None
    ident.ryd_cache()
    assert ident.kanonisk_ejer(LEG) is None and not ident.er_samme_ejer(KAN, LEG)


def test_alias_der_ikke_slaar_tilbage_droppes(katalog):
    katalog["aliaser"][KAN] = (KAN, LEG, "andens-id")   # 'andens-id' tilhører en ANDEN bruger
    assert set(ident.verificerede_aliaser(KAN)) == {KAN, LEG}


def test_slettet_eller_ukendt_kanonisk_id_giver_ingen_aliaser(katalog):
    katalog["tokens"].pop(KAN)                          # slettet: resolveren returnerer ikke længere det kanoniske id
    ident.ryd_cache()
    assert ident.verificerede_aliaser(KAN) == ()


def test_to_forskellige_ejere_er_aldrig_samme(katalog):
    assert not ident.er_samme_ejer(KAN, "andens-id")


def test_resolverfejl_er_ukendt_og_ikke_et_gaet(katalog, monkeypatch):
    def boom(_t):
        raise RuntimeError("DB nede")
    monkeypatch.setattr(ident, "resolve_canonical_identity", boom)
    ident.ryd_cache()
    assert ident.kanonisk_ejer(KAN, frisk=True) is None


def test_negativt_svar_caches_kort_og_frisk_omgaar_cachen(katalog):
    assert ident.kanonisk_ejer_cachet("ny-id") is None
    katalog["tokens"]["ny-id"] = KAN
    assert ident.kanonisk_ejer_cachet("ny-id") is None            # stadig cachet
    assert ident.kanonisk_ejer("ny-id") == KAN                    # standard er FRISK: ser den nye identitet
