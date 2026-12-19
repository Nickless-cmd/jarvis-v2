"""G5 lag 1: durable flade-revisioner.

Beviser at en redigeret flade kan gemmes, nummereres, læses tilbage og ikke
kan overskrives — og at ugyldig state afvises FØR den når disken.
"""
from __future__ import annotations

import multiprocessing
import json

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


def _gem(
    state=None,
    *,
    typ="control",
    owner="bjorn",
    workspace="bjorn",
    session_id="s1",
    besked_id="m1",
    instans="0",
):
    return fr.gem_revision(
        typ,
        state if state is not None else {"antal": 3},
        owner=owner,
        workspace=workspace,
        mandate="run-1",
        session_id=session_id,
        besked_id=besked_id,
        instans=instans,
    )


def _fid(typ="control", binds=("antal",), *, session_id="s1", besked_id="m1", instans="0"):
    return fr.flade_identitet(
        typ, list(binds), session_id=session_id, besked_id=besked_id, instans=instans
    )


def _concurrent_revision(value, barrier, results):
    barrier.wait(timeout=10)
    try:
        result = fr.gem_revision(
            "control", {"antal": value}, owner="bjorn", workspace="bjorn",
            mandate="run-1", session_id="s1", besked_id="m1",
            expected_base_revision=1,
        )
    except fr.RevisionKonflikt:
        results.put(("conflict", value))
    else:
        results.put(("saved", result.state["antal"]))


def test_samtidige_processer_med_samme_grundlag_giver_en_gemning(iso):
    _gem({"antal": 0})
    context = multiprocessing.get_context("fork")
    barrier = context.Barrier(2)
    results = context.Queue()
    processes = [context.Process(target=_concurrent_revision, args=(value, barrier, results))
                 for value in (1, 2)]
    for process in processes:
        process.start()
    for process in processes:
        process.join(timeout=15)
        assert process.exitcode == 0
    outcomes = [results.get(timeout=2) for _ in processes]
    assert sorted(status for status, _ in outcomes) == ["conflict", "saved"]
    latest = fr.hent_seneste(_fid(), owner="bjorn", workspace="bjorn")
    assert latest is not None and latest.revision == 2
    assert latest.state["antal"] == next(value for status, value in outcomes if status == "saved")


def test_gem_revision_giver_revision_1(iso):
    r = _gem()
    assert r.revision == 1
    assert r.foraelder is None
    assert r.state == {"antal": 3}
    assert r.typ == "control"
    assert r.owner == "bjorn"
    assert r.created_at


def test_revisioner_gemmes_i_privat_fil(iso):
    _gem({"tekst": "privat"})
    assert (iso / "flade_revisioner.json").stat().st_mode & 0o077 == 0


def test_gammel_revisionsfil_sikres_foer_laesning(iso):
    _gem({"tekst": "privat"})
    path = iso / "flade_revisioner.json"
    path.chmod(0o644)
    result = fr.hent_seneste(_fid(), owner="bjorn", workspace="bjorn")
    assert result is not None and result.state == {"tekst": "privat"}
    assert path.stat().st_mode & 0o077 == 0


def test_revisionslaeser_foelger_ikke_symbolsk_link(iso):
    target = iso / "target.json"
    target.write_text("{}", encoding="utf-8")
    (iso / "flade_revisioner.json").symlink_to(target)
    with pytest.raises(fr.RevisionFejl):
        fr.hent_seneste(_fid(), owner="bjorn", workspace="bjorn")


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
    fid = _fid()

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
    fid = _fid()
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


def test_ikke_endeligt_tal_afvises_foer_gemning(iso):
    with pytest.raises(fr.RevisionFejl):
        _gem({"antal": float("nan")})
    assert fr.hent_seneste(_fid(), owner="bjorn", workspace="bjorn") is None


def test_overdrevent_dybt_spec_afvises_foer_gemning(iso):
    spec = {"type": "text"}
    for _ in range(40):
        spec = {"child": spec}
    with pytest.raises(fr.RevisionFejl):
        fr.gem_revision(
            "control", {}, owner="bjorn", workspace="bjorn", mandate="run-1",
            session_id="s1", besked_id="m1", spec=spec,
        )
    assert not (iso / "flade_revisioner.json").exists()


def test_ugyldig_unicode_i_spec_afvises_foer_gemning(iso):
    with pytest.raises(fr.RevisionFejl):
        fr.gem_revision(
            "control", {}, owner="bjorn", workspace="bjorn", mandate="run-1",
            session_id="s1", besked_id="m1", spec={"text": "\ud800"},
        )
    assert not (iso / "flade_revisioner.json").exists()


def test_ugyldig_unicode_i_state_afvises_foer_gemning(iso):
    with pytest.raises(fr.RevisionFejl):
        _gem({"tekst": "\ud800"})
    assert not (iso / "flade_revisioner.json").exists()


def test_ulaesbar_historik_kan_ikke_overskrives(iso, monkeypatch):
    _gem({"antal": 1})
    original = (iso / "flade_revisioner.json").read_bytes()
    def deny(*_args):
        raise PermissionError("read denied")
    monkeypatch.setattr(fr, "load_json_private_strict", deny)
    with pytest.raises(fr.RevisionFejl):
        _gem({"antal": 2})
    assert (iso / "flade_revisioner.json").read_bytes() == original


def test_forskellig_typ_giver_forskellig_flade(iso):
    a = _gem({"antal": 1}, typ="control")
    b = _gem({"antal": 1}, typ="scene")
    assert a.flade_id != b.flade_id
    assert a.revision == 1 and b.revision == 1


def test_separator_i_praesentationsidentitet_afvises(iso):
    # Uden afvisning giver session/besked-parrene ("a|b", "c") og
    # ("a", "b|c") samme input til hashen og deler derfor state.
    with pytest.raises(fr.RevisionFejl):
        _gem(session_id="a|b", besked_id="c")
    with pytest.raises(fr.RevisionFejl):
        _gem(session_id="a", besked_id="b|c")
    assert not (iso / "flade_revisioner.json").exists()


def test_ejer_isolation(iso):
    """En anden ejer må ikke se en andens state.

    Revisionstallet er derimod GLOBALT pr. flade: fladen er én ressource med
    én historik, og revision 2 er revision 2 uanset hvem der lavede den.
    Læsningen er stadig ejer-filtreret.
    """
    _gem({"antal": 3}, owner="bjorn")
    fid = _fid()
    assert fr.hent_seneste(fid, owner="mikkel", workspace="bjorn") is None
    r = _gem({"antal": 5}, owner="mikkel")
    assert r.revision == 2, "nummereringen er global pr. flade, ikke pr. ejer"
    assert r.foraelder == 1
    assert fr.hent_seneste(fid, owner="bjorn", workspace="bjorn").state == {"antal": 3}
    assert fr.hent_seneste(fid, owner="mikkel", workspace="bjorn").state == {"antal": 5}


def test_flade_identitet_er_stabil_uanset_raekkefoelge():
    a = _fid(binds=("b", "a"))
    b = _fid(binds=("a", "b"))
    assert a == b
    # Bind-sættet må ikke være identiteten alene: samme struktur i en anden
    # besked er en ANDEN flade (målt 8/12-2026 — den gamle nøgle delte dem).
    assert _fid(besked_id="m2") != a


def test_to_flader_med_identisk_struktur_i_samme_samtale_deler_ikke_historik(iso):
    """Bjørns krav: to flader med samme bind-navne er to forskellige flader."""
    a = _gem({"antal": 3}, besked_id="m1")
    b = _gem({"antal": 5}, besked_id="m2")
    assert a.flade_id != b.flade_id
    assert (a.revision, b.revision) == (1, 1)
    assert fr.hent_seneste(a.flade_id, owner="bjorn", workspace="bjorn").state == {"antal": 3}
    assert fr.hent_seneste(b.flade_id, owner="bjorn", workspace="bjorn").state == {"antal": 5}


def test_to_identiske_flader_i_samme_besked_skilles_af_instans(iso):
    a = _gem({"antal": 3}, besked_id="m1", instans="0")
    b = _gem({"antal": 5}, besked_id="m1", instans="1")
    assert a.flade_id != b.flade_id
    assert (a.revision, b.revision) == (1, 1)


def test_pa_tvaers_af_samtaler_er_forskellige_flader(iso):
    a = _gem({"antal": 3}, session_id="s1")
    b = _gem({"antal": 5}, session_id="s2")
    assert a.flade_id != b.flade_id
    assert (a.revision, b.revision) == (1, 1)


def test_identitet_uden_praesentationskontekst_afvises():
    """Fail-closed: uden besked findes ingen entydig identitet — så gem ikke."""
    with pytest.raises(fr.RevisionFejl):
        _fid(besked_id="")
    with pytest.raises(fr.RevisionFejl):
        _fid(session_id="")


def test_retention_fortraenger_ikke_en_anden_ejers_historik(iso, monkeypatch):
    """Én brugers aktivitet må ikke klippe en andens historik væk."""
    monkeypatch.setattr(fr, "_MAX_REVISIONER_PR_FLADE", 2)
    for n in (1, 2, 3):
        _gem({"antal": n}, owner="mikkel")
    _gem({"antal": 9}, owner="bjorn")
    assert fr.hent_seneste(_fid(), owner="bjorn", workspace="bjorn") is not None
    mikkel = fr.liste_revisioner(_fid(), owner="mikkel", workspace="bjorn")
    assert [r.revision for r in mikkel] == [3, 2]


def test_korrupt_fil_naegtes_overskrevet(iso):
    """En korrupt state-fil må ikke slettes ved at skrive oven på den."""
    (iso / "flade_revisioner.json").write_text("{ikke json", encoding="utf-8")
    with pytest.raises(fr.RevisionFejl):
        _gem({"antal": 1})


@pytest.mark.parametrize("post", [None, [], {"typ": "control", "revisioner": None},
                                  {"typ": "control", "revisioner": ["lost"]},
                                  {"typ": "control", "revisioner": [{"revision": "bad"}]},
                                  {"typ": "control", "revisioner": [{"revision": 1, "state": None}]},
                                  {"typ": "control", "revisioner": [{"revision": 1, "state": {}},
                                                                      {"revision": 1, "state": {}}]}])
def test_korrupt_historik_hverken_vises_tom_eller_overskrives(iso, post):
    path = iso / "flade_revisioner.json"
    original = json.dumps({_fid(): post})
    path.write_text(original, encoding="utf-8")
    with pytest.raises(fr.RevisionUtilgaengelig):
        fr.hent_seneste(_fid(), owner="bjorn", workspace="bjorn")
    with pytest.raises(fr.RevisionUtilgaengelig):
        _gem({"antal": 1})
    assert path.read_text(encoding="utf-8") == original


def test_dublerede_json_noegler_maa_ikke_fjerne_eksisterende_historik(iso):
    path = iso / "flade_revisioner.json"
    key = _fid()
    original = json.dumps({key: {"typ": "control", "revisioner": []}})[:-1] + ', "' + key + '": {"typ":"control","revisioner":[]}}'
    path.write_text(original, encoding="utf-8")
    with pytest.raises(fr.RevisionUtilgaengelig):
        _gem({"antal": 1})
    assert path.read_text(encoding="utf-8") == original


def test_ikke_json_tal_i_gemt_historik_afvises_uden_overskrivning(iso):
    path = iso / "flade_revisioner.json"
    original = json.dumps({_fid(): {"typ": "control", "revisioner": [
        {"revision": 1, "state": {"antal": float("nan")}, "owner": "bjorn", "workspace": "bjorn"}
    ]}})
    path.write_text(original, encoding="utf-8")
    with pytest.raises(fr.RevisionUtilgaengelig):
        fr.hent_seneste(_fid(), owner="bjorn", workspace="bjorn")
    with pytest.raises(fr.RevisionUtilgaengelig):
        _gem({"antal": 1})
    assert path.read_text(encoding="utf-8") == original


def test_bool_og_float_bevares_som_skalarer(iso):
    r = _gem({"til": True, "vaegt": 1.5, "navn": "x"})
    assert r.state == {"til": True, "vaegt": 1.5, "navn": "x"}


# ── GPT's review 8/12-2026: de to kontrakter der gjorde identiteten utæt ──


def test_identiteten_afhaenger_ikke_af_hvilke_binds_der_sendes(iso):
    """Samme flade skal have samme identitet uanset bind-saettet.

    Maalt 8/12-2026: GET sendte alle binds, POST kun de aendrede. Hashede
    identiteten bind-navnene, fik samme flade to identiteter — og en revision
    kunne lande paa en anden flade end den der blev laest.
    """
    a = fr.flade_identitet(
        "control", ["antal", "navn"], session_id="s1", besked_id="m1", instans="x"
    )
    b = fr.flade_identitet(
        "control", ["antal"], session_id="s1", besked_id="m1", instans="x"
    )
    assert a == b, "bind-saettet maa ikke aendre identiteten"


def test_to_flader_i_samme_blok_med_identisk_struktur_deler_ikke_historik(iso):
    """Samme session, samme besked, samme binds — men forskellig plads."""
    a = fr.flade_identitet(
        "control", ["antal"], session_id="s1", besked_id="m1", instans="blok#L10"
    )
    b = fr.flade_identitet(
        "control", ["antal"], session_id="s1", besked_id="m1", instans="blok#L25"
    )
    assert a != b, "to flader i samme blok maa ikke dele identitet"
    fr.gem_revision(
        "control", {"antal": 3}, owner="bjorn", workspace="bjorn", mandate="desk",
        session_id="s1", besked_id="m1", instans="blok#L10",
    )
    assert fr.hent_seneste(b, owner="bjorn", workspace="bjorn") is None
    assert fr.hent_seneste(a, owner="bjorn", workspace="bjorn") is not None


def test_foraeldet_grundlag_afvises_som_konflikt(iso):
    """En klient der tror revision 0 er nyeste, maa ikke overskrive revision 1."""
    fr.gem_revision(
        "control", {"antal": 1}, owner="bjorn", workspace="bjorn", mandate="desk",
        session_id="s1", besked_id="m1",
    )
    fr.gem_revision(
        "control", {"antal": 2}, owner="bjorn", workspace="bjorn", mandate="desk",
        session_id="s1", besked_id="m1", expected_base_revision=1,
    )
    with pytest.raises(fr.RevisionKonflikt):
        fr.gem_revision(
            "control", {"antal": 99}, owner="bjorn", workspace="bjorn", mandate="desk",
            session_id="s1", besked_id="m1", expected_base_revision=1,
        )
    seneste = fr.hent_seneste(
        fr.flade_identitet("control", ["antal"], session_id="s1", besked_id="m1"),
        owner="bjorn", workspace="bjorn",
    )
    assert seneste is not None and seneste.revision == 2
    assert seneste.state["antal"] == 2, "konflikten maa ikke have skrevet 99"
