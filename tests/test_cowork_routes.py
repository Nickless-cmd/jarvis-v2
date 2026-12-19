import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from core.runtime import db_core as _db_core

# App-importen kalder create_app() → init_db() mod db_core.DB_PATH. Uden en
# syntetisk base FØR importen peger DB_PATH på produktionsbasen, og test-værnet
# (JARVIS_TEST_GUARD) afviser den ved collection. DB_PATH peges tilbage efter
# importen, så den autouse-fixture (_guard_prod_db_path) som hidtil peger
# testene mod sessionens shield.
_SYNTHETIC_DB = Path(tempfile.mkdtemp(prefix="jarvis-test-collection-")) / "jarvis.db"
_orig_db_path = _db_core.DB_PATH
_db_core.DB_PATH = _SYNTHETIC_DB
try:
    from apps.api.jarvis_api.app import create_app
finally:
    _db_core.DB_PATH = _orig_db_path

from apps.api.jarvis_api.routes import cowork as cowork_routes


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(cowork_routes.cowork_feed, "build_queue", lambda **k: [
        {"id": "x", "kind": "initiative", "title": "T", "detail": "", "user_id": "owner", "source": "initiative"},
    ])
    monkeypatch.setattr(cowork_routes.cowork_feed, "list_plans", lambda **k: [])
    monkeypatch.setattr(cowork_routes, "_role_owner", lambda: (True, "owner"))
    return TestClient(create_app())


def test_queue_returns_items(client):
    r = client.get("/cowork/queue")
    assert r.status_code == 200
    assert r.json()["items"][0]["id"] == "x"


def test_plans_returns_list(client):
    r = client.get("/cowork/plans")
    assert r.status_code == 200
    assert r.json()["plans"] == []


def test_channels_owner_ok(monkeypatch, client):
    monkeypatch.setattr(cowork_routes.cowork_feed, "channel_status", lambda: [{"name": "discord", "online": True, "unread": 0}])
    r = client.get("/cowork/channels")
    assert r.status_code == 200
    assert r.json()["channels"][0]["name"] == "discord"


def test_channels_member_403(monkeypatch):
    monkeypatch.setattr(cowork_routes, "_role_owner", lambda: (False, "mikkel"))
    monkeypatch.setattr(cowork_routes.cowork_feed, "channel_status", lambda: [])
    c = TestClient(create_app())
    assert c.get("/cowork/channels").status_code == 403


def test_approve_routes_to_resolver(monkeypatch, client):
    called = {}
    monkeypatch.setattr(cowork_routes, "_resolve_item", lambda item_id, decision: called.update(id=item_id, d=decision) or {"status": "ok"})
    r = client.post("/cowork/queue/x/approve")
    assert r.status_code == 200
    assert called == {"id": "x", "d": "approve"}


def test_reject_routes_to_resolver(monkeypatch, client):
    monkeypatch.setattr(cowork_routes, "_resolve_item", lambda item_id, decision: {"status": "ok", "decision": decision})
    r = client.post("/cowork/queue/x/reject")
    assert r.json()["decision"] == "reject"


def test_todos_returns_list(monkeypatch, client):
    monkeypatch.setattr(cowork_routes.cowork_feed, "list_todos_feed", lambda **k: [{"id": "t1", "content": "x", "status": "pending"}])
    r = client.get("/cowork/todos")
    assert r.status_code == 200
    assert r.json()["todos"][0]["id"] == "t1"


def test_nexus_observability_owner_ok(monkeypatch, client):
    """Desk-fladen ExternalWorkforcePanel kalder denne rute. Uden den: 404 og tomt panel."""
    from core.services import nexus_observability

    set_args = {}

    def _fake_snapshot(*, correlation_id="", principal_id="", limit=20, **_kw):
        set_args.update(correlation_id=correlation_id, principal_id=principal_id, limit=limit)
        return {"generated_at": "2026-12-04T00:00:00Z", "read_only": True, "participants": {"p1": {"principal_id": "p1"}}}

    monkeypatch.setattr(nexus_observability, "snapshot", _fake_snapshot)
    r = client.get("/cowork/nexus/observability?limit=7&principal_id=p1")
    assert r.status_code == 200
    assert r.json()["read_only"] is True
    assert "p1" in r.json()["participants"]
    assert set_args == {"correlation_id": "", "principal_id": "p1", "limit": 7}


def test_nexus_observability_member_403(monkeypatch):
    """Eksterne parters trafik og mandat-afvisninger er owner-only."""
    monkeypatch.setattr(cowork_routes, "_role_owner", lambda: (False, "mikkel"))
    c = TestClient(create_app())
    assert c.get("/cowork/nexus/observability").status_code == 403
