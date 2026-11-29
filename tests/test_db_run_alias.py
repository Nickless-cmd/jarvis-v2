"""Run-id-aliaset: wrapper og indre id for samme tur — gjort varigt.

MÅLT 29/11-2026: `svar_tempo_maalinger` er nøglet på wrapper-id'et, mens
`visible_runs` og `cache_telemetry.jsonl` er nøglet på det indre id. 760
tempo-rækker og nul fælles id'er. Relationen fandtes allerede i
`run_event_log.alias`, men kun i proceshukommelsen.

Testene måler de valg der blev truffet — at et ufuldstændigt par afvises frem
for at skrive en halv række, at en genoptaget opgave giver FLERE wrapper-id'er
bag samme indre kørsel (ikke ét tilfældigt), og at et gen-sendt par er den
samme kendsgerning frem for en dublet.
"""
from __future__ import annotations

import pytest


@pytest.fixture
def alias(isolated_runtime):
    import core.runtime.db_run_alias as a
    return a


def test_parret_kan_slaas_op_i_begge_retninger(alias):
    assert alias.gem_alias("visible-wrapper1", "visible-indre1") is True
    assert alias.indre_for("visible-wrapper1") == "visible-indre1"
    assert alias.wrapper_for("visible-indre1") == ["visible-wrapper1"]


def test_et_ufuldstaendigt_par_skrives_ikke(alias):
    """Et halvt par kan ikke bruges til noget — og en række med tom wrapper
    ville kollidere med den næste tomme wrapper som PRIMARY KEY."""
    assert alias.gem_alias("", "visible-indre") is False
    assert alias.gem_alias("visible-wrapper", "") is False
    assert alias.indre_for("") == ""
    assert alias.wrapper_for("") == []
    assert alias.seneste() == []


def test_ukendt_wrapper_giver_tom_streng_ikke_gaet(alias):
    """«Kender vi ikke parret» er sin egen tilstand. En gættet nabo-række
    ville være præcis den tidsafstands-korrelation tabellen findes for at
    afløse."""
    assert alias.indre_for("visible-findes-ikke") == ""
    assert alias.wrapper_for("visible-findes-ikke") == []


def test_genoptaget_opgave_giver_flere_wrappere_bag_samme_indre_koersel(alias):
    """`claim_or_create` giver et NYT wrapper-id pr. forsøg. En analyse skal se
    alle forsøgene — ikke ét tilfældigt valgt — ellers ser en genoptaget tur ud
    som én tur."""
    assert alias.gem_alias("visible-forsoeg1", "visible-indre") is True
    assert alias.gem_alias("visible-forsoeg2", "visible-indre") is True
    wrappere = alias.wrapper_for("visible-indre")
    assert sorted(wrappere) == ["visible-forsoeg1", "visible-forsoeg2"]
    # Én wrapper peger stadig kun på ét indre run.
    assert alias.indre_for("visible-forsoeg1") == "visible-indre"


def test_samme_par_to_gange_er_en_kendsgerning_ikke_en_dublet(alias):
    """Reconnect kan melde samme run-ramme igen. Det må ikke give to rækker,
    og det må ikke vælte."""
    assert alias.gem_alias("visible-wrapper", "visible-indre") is True
    assert alias.gem_alias("visible-wrapper", "visible-indre") is True
    assert len(alias.seneste()) == 1


def test_ny_ramme_for_samme_wrapper_retter_det_indre_id(alias):
    """Wrapperen er PRIMARY KEY: melder den et nyt indre id, er det den
    nyeste kendsgerning der gælder — ikke den første."""
    alias.gem_alias("visible-wrapper", "visible-indre-A")
    alias.gem_alias("visible-wrapper", "visible-indre-B")
    assert alias.indre_for("visible-wrapper") == "visible-indre-B"
    assert alias.wrapper_for("visible-indre-A") == []


def test_seneste_giver_nyeste_foerst(alias):
    for i in range(3):
        alias.gem_alias(f"visible-wrapper{i}", f"visible-indre{i}")
    rækker = alias.seneste()
    assert len(rækker) == 3
    assert [r["wrapper_run_id"] for r in rækker] == [
        "visible-wrapper2", "visible-wrapper1", "visible-wrapper0",
    ]
