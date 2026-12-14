"""Run-id-aliaset: wrapper og indre id for samme tur — gjort varigt.

MÅLT 29/11-2026: `svar_tempo_maalinger` er nøglet på wrapper-id'et, mens
`visible_runs` og `cache_telemetry.jsonl` er nøglet på det indre id. 760
tempo-rækker og nul fælles id'er. Relationen fandtes allerede i
`run_event_log.alias`, men kun i proceshukommelsen.

Testene måler de valg der blev truffet: at et ufuldstændigt par afvises frem
for at skrive en halv række, at en genoptaget opgave giver FLERE wrapper-id'er
bag samme indre kørsel (ikke ét tilfældigt), at et gen-sendt par er den samme
kendsgerning — inklusive det oprindelige tidspunkt — og at en wrapper der
melder et ANDET indre run afvises som et kontraktbrud frem for at overskrive
historikken.

KARDINALITETEN ER IKKE SYMMETRISK (Bjørns indvending 29/11-2026): wrapper → indre
er én-til-én, indre → wrapper er én-til-mange. Begge retninger er målt her, fordi
en test der kun dækkede den ene ville tillade at datamodellen blev «forenklet»
til det der tilfældigvis passede.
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
    som én tur. Det er den ENE retning hvor kardinaliteten er én-til-mange."""
    assert alias.gem_alias("visible-forsoeg1", "visible-indre") is True
    assert alias.gem_alias("visible-forsoeg2", "visible-indre") is True
    wrappere = alias.wrapper_for("visible-indre")
    assert sorted(wrappere) == ["visible-forsoeg1", "visible-forsoeg2"]
    # Én wrapper peger stadig kun på ét indre run — den anden retning.
    assert alias.indre_for("visible-forsoeg1") == "visible-indre"
    assert alias.indre_for("visible-forsoeg2") == "visible-indre"


def test_flere_forsoeg_paa_samme_indre_er_ikke_en_konflikt(alias):
    """Mange-til-én i den ene retning må ikke registreres som et brud. Kun et
    skift i wrapper→indre-retningen er et kontraktbrud."""
    for forsøg in ("visible-forsoeg1", "visible-forsoeg2", "visible-forsoeg3"):
        assert alias.gem_alias(forsøg, "visible-indre") is True
    udfald = alias.konflikter()
    assert udfald["outcome"] == "maalt_uden_konflikter"
    assert udfald["konflikter"] == []


def test_samme_par_to_gange_er_en_kendsgerning_ikke_en_dublet(alias):
    """Reconnect kan melde samme run-ramme igen. Det må ikke give to rækker,
    det må ikke vælte — og det må ikke rykke det oprindelige tidspunkt."""
    assert alias.gem_alias("visible-wrapper", "visible-indre") is True
    foerste = alias.seneste()[0]["created_at"]
    assert alias.gem_alias("visible-wrapper", "visible-indre") is True
    rækker = alias.seneste()
    assert len(rækker) == 1
    # Idempotent INKLUSIVE tidspunktet: en gentaget registrering er den samme
    # kendsgerning, ikke en ny. Rykkede `created_at` sig, ville rækken lyve om
    # hvornår parret faktisk blev kendt.
    assert rækker[0]["created_at"] == foerste


def test_en_wrapper_kan_ikke_pege_paa_to_indre_runs(alias):
    """MÅLT 29/11-2026: ingen produktionsvej giver samme wrapper et nyt indre
    run. `claim_or_create` returnerer kun et levende id, og i den gren kaldes
    `start_user_run_detached` slet ikke; de to øvrige kaldeveje får et friskt
    wrapper-id. Et nyt indre run for samme wrapper er derfor et kontraktbrud:
    det afvises, den oprindelige række bevares, og bruddet registreres — ellers
    ville tidligere målinger blive forbundet med en kørsel de ikke hører til."""
    assert alias.gem_alias("visible-wrapper", "visible-indre-A") is True
    assert alias.gem_alias("visible-wrapper", "visible-indre-B") is False
    # Den oprindelige relation står urørt.
    assert alias.indre_for("visible-wrapper") == "visible-indre-A"
    assert alias.wrapper_for("visible-indre-A") == ["visible-wrapper"]
    assert alias.wrapper_for("visible-indre-B") == []
    # Og bruddet er synligt efter logrotation, ikke kun i journalen.
    udfald = alias.konflikter()
    assert udfald["outcome"] == "maalt_med_konflikter"
    konflikter = udfald["konflikter"]
    assert len(konflikter) == 1
    assert konflikter[0]["wrapper_run_id"] == "visible-wrapper"
    assert konflikter[0]["gemt_inner"] == "visible-indre-A"
    assert konflikter[0]["afvist_inner"] == "visible-indre-B"
    assert konflikter[0]["antal"] == 1


def test_gjentaget_brud_taelles_men_overskriver_ikke(alias):
    """En gen-sendt fejlende ramme må ikke skjule sig som ét enkelt brud — men
    den må heller ikke ændre hvilken relation der gælder."""
    alias.gem_alias("visible-wrapper", "visible-indre-A")
    alias.gem_alias("visible-wrapper", "visible-indre-B")
    alias.gem_alias("visible-wrapper", "visible-indre-B")
    udfald = alias.konflikter()
    assert udfald["outcome"] == "maalt_med_konflikter"
    assert len(udfald["konflikter"]) == 1
    assert udfald["konflikter"][0]["antal"] == 2
    assert alias.indre_for("visible-wrapper") == "visible-indre-A"


def test_tom_tabel_er_maalt_ikke_utilgaengelig(alias):
    """Bjørns indvending 29/11-2026: en tom liste betød tre ting på én gang.

    «Ingen konflikter» og «kunne ikke måles» må ikke kunne læses som det samme —
    ellers ser en databasefejl ud som en ren tavle. Det er samme fejlklasse som
    `central_relational.landing` blev rettet for."""
    udfald = alias.konflikter()
    assert udfald["outcome"] == "maalt_uden_konflikter"
    assert udfald["konflikter"] == []
    assert "tom" in udfald["reason"]


def test_konflikter_raaber_utilgaengelig_naar_den_ikke_kan_maale(alias, monkeypatch):
    """Når læsningen fejler, skal udfaldet sige det — ikke give en tom liste der
    ligner ro. Testen brækker forbindelsen med vilje."""
    import core.runtime.db_run_alias as modul

    def braekket():
        raise RuntimeError("database utilgaengelig i test")

    monkeypatch.setattr(modul, "connect", braekket)
    udfald = alias.konflikter()
    assert udfald["outcome"] == "utilgaengelig"
    assert udfald["konflikter"] == []
    assert "kunne ikke" in udfald["reason"]


def test_seneste_giver_nyeste_foerst(alias):
    for i in range(3):
        alias.gem_alias(f"visible-wrapper{i}", f"visible-indre{i}")
    rækker = alias.seneste()
    assert len(rækker) == 3
    assert [r["wrapper_run_id"] for r in rækker] == [
        "visible-wrapper2", "visible-wrapper1", "visible-wrapper0",
    ]
