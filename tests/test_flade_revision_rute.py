"""G5 lag 2: ruterne for durable flade-revisioner.

Beviser at en redigeret flade kan gemmes og hentes gennem HTTP-fladen, at
ejeren kommer fra token og ikke fra kroppen, og at en revision ikke kan lande
på en anden flade end den klienten redigerede.
"""
from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import apps.api.jarvis_api.routes.flade_revision_rute as rute
from core.runtime import state_store
from core.services import flade_revision as fr


@pytest.fixture()
def klient(tmp_path, monkeypatch):
    """Isolér state-filen og sæt en kendt ejer — som `agent_pool_control`-testen."""
    monkeypatch.setattr(state_store, "_path", lambda name: tmp_path / f"{name}.json")
    monkeypatch.setattr(rute, "_owner_id", lambda: "bjorn")
    app = FastAPI()
    app.include_router(rute.router)
    return TestClient(app)


IDENT = {"session_id": "s1", "besked_id": "m1"}


def test_gem_og_hent_revision(klient):
    r = klient.post("/flade/revision", json={
        "typ": "control", "state": {"antal": 3}, "workspace": "bjorn", **IDENT,
    })
    assert r.status_code == 200, r.text
    krop = r.json()
    assert krop["revision"] == 1
    assert krop["state"] == {"antal": 3}
    flade_id = krop["flade_id"]

    h = klient.get("/flade/revision", params={
        "typ": "control", "binds": "antal", "workspace": "bjorn", **IDENT,
    })
    assert h.status_code == 200
    assert h.json()["revision"] == 1
    assert h.json()["flade_id"] == flade_id


def test_anden_gem_giver_revision_2(klient):
    klient.post("/flade/revision", json={"typ": "control", "state": {"antal": 3}, **IDENT})
    r = klient.post("/flade/revision", json={"typ": "control", "state": {"antal": 7}, **IDENT})
    assert r.json()["revision"] == 2
    assert r.json()["state"] == {"antal": 7}


def test_bind_raekkefoelge_er_uden_betydning(klient):
    a = klient.post("/flade/revision", json={
        "typ": "form", "state": {"antal": 1, "navn": "x"}, **IDENT,
    }).json()
    b = klient.post("/flade/revision", json={
        "typ": "form", "state": {"navn": "x", "antal": 1}, **IDENT,
    }).json()
    assert a["flade_id"] == b["flade_id"]
    assert b["revision"] == 2


def test_ukendt_flade_giver_null_ikke_fejl(klient):
    """En flade der aldrig er redigeret skal vise sine medfødte værdier."""
    r = klient.get("/flade/revision", params={"typ": "control", "binds": "antal", **IDENT})
    assert r.status_code == 200
    assert r.json() is None


def test_flade_id_afvigelse_afvises(klient):
    """En revision må ikke lande på en anden flade end klienten redigerede."""
    r = klient.post("/flade/revision", json={
        "typ": "control", "state": {"antal": 3}, "flade_id": "flade:deadbeef", **IDENT,
    })
    assert r.status_code == 409
    assert r.json()["detail"]["kode"] == "flade_id_afvigelse"


def test_ugyldig_state_afvises_med_aarsag(klient):
    r = klient.post("/flade/revision", json={
        "typ": "control", "state": {"antal": [1, 2]}, **IDENT,
    })
    assert r.status_code == 400
    assert "skalarer" in r.text


def test_reserveret_bind_afvises(klient):
    r = klient.post("/flade/revision", json={"typ": "control", "state": {"state": 1}, **IDENT})
    assert r.status_code == 400
    assert "reserveret" in r.text


def test_ugyldigt_workspace_afvises(klient):
    r = klient.post("/flade/revision", json={
        "typ": "control", "state": {"antal": 1}, "workspace": "../etc", **IDENT,
    })
    assert r.status_code == 400


def test_uden_ejer_afvises(klient, monkeypatch):
    monkeypatch.setattr(rute, "_owner_id", lambda: "")
    r = klient.post("/flade/revision", json={"typ": "control", "state": {"antal": 1}, **IDENT})
    assert r.status_code == 403


def test_ejer_isolation_i_ruten(klient, monkeypatch):
    """En anden ejer må ikke se den første ejers revision."""
    klient.post("/flade/revision", json={"typ": "control", "state": {"antal": 3}, **IDENT})
    monkeypatch.setattr(rute, "_owner_id", lambda: "mikkel")
    r = klient.get("/flade/revision", params={"typ": "control", "binds": "antal", **IDENT})
    assert r.status_code == 200
    assert r.json() is None


def test_historik_listes_nyeste_foerst(klient):
    for n in (1, 2, 3):
        klient.post("/flade/revision", json={"typ": "control", "state": {"antal": n}, **IDENT})
    r = klient.get("/flade/revisioner", params={"typ": "control", "binds": "antal", **IDENT})
    assert r.status_code == 200
    rev = [x["revision"] for x in r.json()["revisioner"]]
    assert rev == [3, 2, 1]


def test_bestemt_revision_kan_hentes(klient):
    for n in (1, 2):
        klient.post("/flade/revision", json={"typ": "control", "state": {"antal": n}, **IDENT})
    r = klient.get("/flade/revision", params={
        "typ": "control", "binds": "antal", "revision": 1, **IDENT,
    })
    assert r.json()["state"] == {"antal": 1}


def test_to_flader_med_identisk_struktur_i_samme_samtale_er_adskilt_i_ruten(klient):
    a = klient.post("/flade/revision", json={
        "typ": "control", "state": {"antal": 3}, "session_id": "s1", "besked_id": "m1",
    }).json()
    b = klient.post("/flade/revision", json={
        "typ": "control", "state": {"antal": 5}, "session_id": "s1", "besked_id": "m2",
    }).json()
    assert a["flade_id"] != b["flade_id"]
    assert (a["revision"], b["revision"]) == (1, 1)


def test_uden_praesentationsidentitet_afvises(klient):
    """Uden besked kan fladen ikke identificeres — så gemmes intet (422)."""
    r = klient.post("/flade/revision", json={"typ": "control", "state": {"antal": 1}})
    assert r.status_code == 422


def test_fremmed_workspace_afvises(klient, monkeypatch):
    """Workspace kommer fra konteksten, ikke fra kroppen."""
    import core.identity.workspace_context as wc
    monkeypatch.setattr(wc, "current_workspace_name", lambda: "bjorn")
    r = klient.post("/flade/revision", json={
        "typ": "control", "state": {"antal": 1}, "workspace": "mikkel", **IDENT,
    })
    assert r.status_code == 403
