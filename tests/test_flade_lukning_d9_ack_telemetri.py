"""Række 78/81: afvist/ukendt kvittering tælles særskilt; manglende ack bliver aldrig forbedring."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from core.services import flade_adoption, flade_ack_authority, flade_server_taeller as taeller


@pytest.fixture
def logs(tmp_path, monkeypatch):
    monkeypatch.setattr(taeller, "_LOG_PATH", tmp_path / "server.jsonl")
    monkeypatch.setattr(taeller, "_dag_cache", None)
    monkeypatch.setattr(flade_adoption, "_LOG_PATH", tmp_path / "adoption.jsonl")
    return tmp_path


class _Broker:
    def __init__(self, result):
        self.result = result

    def record(self, *a, **k):
        return self.result


def test_78_81_afvist_kvittering_gennem_record_scoped_tælles_uden_id(logs):
    # produktionsvejen: ugyldig Authorization-header -> 'rejected'
    assert flade_ack_authority.record_scoped('', object(), 'conn-SECRET', object(), 'rendered', _Broker('accepted')) == 'rejected'
    poster = [json.loads(x) for x in (logs / "server.jsonl").read_text().splitlines()]
    assert [p["udfald"] for p in poster] == ["ack_afvist"]
    assert 'conn-SECRET' not in (logs / "server.jsonl").read_text()
    t = taeller.taelling(1)
    assert t["ack"] == {"ack_afvist": 1, "ack_ukendt": 0} and t["i_alt"] == 1


def test_81_ukendt_broker_status_tælles_som_ukendt_og_accepteret_ikke(logs, monkeypatch):
    monkeypatch.setattr(flade_ack_authority, "_record_scoped_inner", lambda *a: "pending_terminal")
    assert flade_ack_authority.record_scoped('x', None, 'c', None, 'rendered', None) == 'pending_terminal'
    for ok in ("accepted", "duplicate"):
        monkeypatch.setattr(flade_ack_authority, "_record_scoped_inner", lambda *a, ok=ok: ok)
        assert flade_ack_authority.record_scoped('x', None, 'c', None, 'rendered', None) == ok
    assert taeller.taelling(1)["ack"] == {"ack_afvist": 0, "ack_ukendt": 1}


def test_81_taeller_fejl_aendrer_aldrig_ack_svaret(logs, monkeypatch):
    monkeypatch.setattr(flade_ack_authority, "_record_scoped_inner", lambda *a: "rejected")
    monkeypatch.setattr(taeller, "noter", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x")))
    assert flade_ack_authority.record_scoped('x', None, 'c', None, 'rendered', None) == 'rejected'


def test_81_ingen_forbedringstal_afledes_af_manglende_ack(logs):
    from core.services.flade_projektion import projektion
    p = projektion(1)
    assert p["ack_observation"]["status"] == "not_projected" and p["ack_observation"]["coverage"] == "none"
    assert p["taelling"]["ack"] == {"ack_afvist": 0, "ack_ukendt": 0}
    kilde = Path("core/services")
    for navn in ("flade_projektion.py", "flade_server_taeller.py", "flade_adoption.py"):
        tekst = (kilde / navn).read_text()
        assert not re.search(r"forbedring\w*\s*=|improv\w*\s*=", tekst), navn
    # observationen er bevidst ukoblet: ingen produktionskaldere uden for definition og dokumentation
    kaldere = [str(f) for r in ("core", "apps") for f in Path(r).rglob("*.py")
               if "retained_cohort_locked(" in f.read_text() and f.name != "flade_ack_observation.py"]
    assert kaldere == []


def test_81_klientlog_native_er_ikke_bevis_for_ack(logs, monkeypatch):
    """Klientlog (`POST /flade-log` med udfald='native') påvirker aldrig ack-status eller -tællere."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.routes import flade_log
    from core.services.flade_projektion import projektion

    monkeypatch.setattr(flade_log, "_LOG_PATH", logs / "klient.jsonl")
    monkeypatch.setattr(flade_log, "_dag_cache", None)
    app = FastAPI()
    app.include_router(flade_log.router)
    client = TestClient(app)
    r = client.post("/flade-log", json={"udfald": "native", "run_id": "run-SECRET"})
    assert r.status_code == 202 and r.json()["skrevet"] is True
    p = projektion(1)
    assert p["ack_observation"]["status"] == "not_projected"
    assert p["taelling"]["ack"] == {"ack_afvist": 0, "ack_ukendt": 0}
    assert p["taelling"]["i_alt"] == 0


def test_81_manglende_ack_og_sen_positiv_ack_giver_aldrig_succes_eller_forbedring(logs):
    """Uden kvittering ender tilbuddet i `ack_timeout` (ukendt); sen positiv ack afvises og tælles."""
    from core.services.flade_ack_connections import AckConnections
    from core.services.flade_render_ack_state import RunScope, _MAX_DEADLINE_SECONDS

    now = [100.0]
    broker = AckConnections(clock=lambda: now[0])
    scope = RunScope("u1", "w1", "s1", "r1")
    conn = broker.open(scope)
    ticket = broker.offer(conn, "surf-1", 1)
    assert ticket is not None
    # Fristen udløber uden at klienten nogensinde sender kvittering -> ukendt, ikke succes
    now[0] += _MAX_DEADLINE_SECONDS + 1.0
    assert broker.confirmed_render(scope, {"surf-1"}) is None
    assert broker.observed_failure(scope, {"surf-1"}) is None
    # Sen positiv ack efter udløb afvises af brokeren ('expired') — aldrig 'accepted'
    assert broker.record(scope, conn, ticket, "rendered") == "expired"
    assert broker.confirmed_render(scope, {"surf-1"}) is None
    # Og en sen/afvist kvittering gennem record_scoped tælles særskilt som fejl, aldrig forbedring
    assert flade_ack_authority.record_scoped("", scope, conn, ticket, "rendered", broker) == "rejected"
    assert taeller.taelling(1)["ack"] == {"ack_afvist": 1, "ack_ukendt": 0}
