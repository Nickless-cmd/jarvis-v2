"""G5 lag 1: durable flade-revisioner.

Beviser at en redigeret flade kan gemmes, nummereres, læses tilbage og ikke
kan overskrives — og at ugyldig state afvises FØR den når disken.
"""
from __future__ import annotations

import pytest

from core.runtime import state_store
from core.services import flade_revision as fr


@pytest.fixture()
def iso(tmp_path, monkeypatch):
    """Isolér state-filen i en tmp-mappe — både load, save og lås."""
    monkeypatch.setattr(
        state_store, "_path", lambda name: tmp_path / f"{name}.json"
    )
    return tmp_path


def _gem(state=None, *, typ="control", owner="bjorn", workspace="bjorn"):
    return fr.gem_revision(
        typ,
        state if state is not None else {"antal": 3},
        owner=owner,
        workspace=workspace,
        mandate="run-1",
    )


def test_gem_revision_giver_revision_1(iso):
    r = _gem()
    assert r.revision == 1
    assert r.foraelder is None
    assert r.state == {"antal": 3}
    assert r.typ == "control"
    assert r.owner == "bjorn"
    assert r.created_at


def test_anden_gemning_giver_revision_2_med_foraelder(iso):
    r1 = _gem({"antal": 3})
    r2 = _gem({"antal": 7})
    assert (r1.revision, r2.revision) == (1, 2)
    assert r2.foraelder == 1
    assert r1.flade_id == r2.flade_id


def test_hent_seneste_og_hent_revision_bevarer_historik(iso):
    _gem({"antal": 3})
    _gem({"antal": 7})
    _gem({"antal": 9})
    fid = fr.flade_identitet("control", ["antal"])

    seneste = fr.hent_seneste(fid, owner="bjorn", workspace="bjorn")
    assert seneste is not None and seneste.revision == 3
    assert seneste.state == {"antal": 9}

    # Historikken er append-only: revision 1 kan stadig læses tilbage.
    første = fr.hent_revision(fid, 1, owner="bjorn", workspace="bjorn")
    assert første is not None and første.state == {"antal": 3}

    assert fr.hent_revision(fid, 99, owner="bjorn", workspace="bjorn") is None


def test_liste_revisioner_nyeste_foerst(iso):
    for v in (1, 2, 3, 4):
        _gem({"antal": v})
    fid = fr.flade_identitet("control", ["antal"])
    liste = fr.liste_revisioner(fid, owner="bjorn", workspace="bjorn")
    assert [r.revision for r in liste] == [4, 3, 2, 1]
    assert [r.revision for r in fr.liste_revisioner(
        fid, owner="bjorn", workspace="bjorn", limit=2
    )] == [4, 3]


def test_ugyldigt_bind_navn_afvises(iso):
    with pytest.raises(fr.RevisionFejl):
        _gem({"3antal": 1})
    with pytest.raises(fr.RevisionFejl):
        _gem({"an tal": 1})


def test_state_noeglen_er_reserveret(iso):
    with pytest.raises(fr.RevisionFejl):
        _gem({"state": 1})


def test_nested_vaerdi_afvises(iso):
    with pytest.raises(fr.RevisionFejl):
        _gem({"liste": [1, 2, 3]})
    with pytest.raises(fr.RevisionFejl):
        _gem({"objekt": {"a": 1}})


def test_forskellig_typ_giver_forskellig_flade(iso):
    a = _gem({"antal": 1}, typ="control")
    b = _gem({"antal": 1}, typ="scene")
    assert a.flade_id != b.flade_id
    assert a.revision == 1 and b.revision == 1


def test_ejer_isolation(iso):
    """En anden ejer må ikke se en andens state.

    Revisionstallet er derimod GLOBALT pr. flade: fladen er én ressource med
    én historik, og revision 2 er revision 2 uanset hvem der lavede den.
    Læsningen er stadig ejer-filtreret.
    """
    _gem({"antal": 3}, owner="bjorn")
    fid = fr.flade_identitet("control", ["antal"])
    assert fr.hent_seneste(fid, owner="mikkel", workspace="bjorn") is None
    r = _gem({"antal": 5}, owner="mikkel")
    assert r.revision == 2, "nummereringen er global pr. flade, ikke pr. ejer"
    assert r.foraelder == 1
    assert fr.hent_seneste(fid, owner="bjorn", workspace="bjorn").state == {"antal": 3}
    assert fr.hent_seneste(fid, owner="mikkel", workspace="bjorn").state == {"antal": 5}


def test_flade_identitet_er_stabil_uanset_raekkefoelge():
    a = fr.flade_identitet("control", ["b", "a"])
    b = fr.flade_identitet("control", ["a", "b"])
    c = fr.flade_identitet("control", {"a": 1, "b": 2})
    assert a == b == c


def test_korrupt_fil_naegtes_overskrevet(iso):
    """En korrupt state-fil må ikke slettes ved at skrive oven på den."""
    (iso / "flade_revisioner.json").write_text("{ikke json", encoding="utf-8")
    with pytest.raises(fr.RevisionFejl):
        _gem({"antal": 1})


def test_bool_og_float_bevares_som_skalarer(iso):
    r = _gem({"til": True, "vaegt": 1.5, "navn": "x"})
    assert r.state == {"til": True, "vaegt": 1.5, "navn": "x"}
