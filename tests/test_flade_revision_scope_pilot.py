"""Revision access must follow the live session and source message authority."""
from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture
def scoped_client(isolated_runtime, tmp_path, monkeypatch):
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes.flade_revision_rute import router
    from core.identity import user_db, users
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime import state_store
    from core.runtime.db import set_runtime_state_value
    from core.runtime.jarvisx_auth import issue_token
    from core.services.chat_sessions import append_chat_message, create_chat_session

    monkeypatch.setattr(state_store, "_path", lambda name: tmp_path / f"{name}.json")
    set_runtime_state_value("flade_revision_scope_pilot", True)
    user = user_db.create_user(email="revision@example.test", name="Revision", password="password123")
    uid, workspace = user["user_id"], user["workspace"]
    users.add_user(discord_id=uid, name="Revision", workspace=workspace)
    ctx = set_context(workspace_name=workspace, user_id=uid, role="member")
    try:
        sid = str(create_chat_session(title="Owned")['id'])
        message = append_chat_message(session_id=sid, role="assistant", content="A surface",
                                      user_id=uid, workspace_name=workspace)
    finally:
        reset_context(ctx)
    token = issue_token(user_id=uid, role="member")["token"]
    app = FastAPI()
    app.middleware("http")(jarvisx_user_routing_middleware)
    app.include_router(router)
    with TestClient(app) as client:
        yield client, sid, str(message["id"]), workspace, {"Authorization": f"Bearer {token}"}


def test_pilot_rechecks_session_owner_for_revision_read_and_write(scoped_client):
    from core.runtime.db_core import connect
    client, sid, mid, workspace, auth = scoped_client
    body = {"typ": "control", "state": {"x": 1}, "session_id": sid,
            "besked_id": mid, "workspace": workspace}
    assert client.post("/flade/revision", json=body, headers=auth).status_code == 503
    with connect() as conn:
        conn.execute("UPDATE chat_sessions SET owner_user_id='other-owner' WHERE session_id=?", (sid,))
    query = {"typ": "control", "binds": "x", "session_id": sid,
             "besked_id": mid, "workspace": workspace}
    assert client.get("/flade/revision", params=query, headers=auth).status_code == 403
    assert client.get("/flade/revisioner", params=query, headers=auth).status_code == 403
    assert client.post("/flade/revision", json=body, headers=auth).status_code == 403


def test_pilot_never_accepts_arbitrary_surface_on_valid_assistant_message(scoped_client, monkeypatch):
    from core.services import flade_revision
    def forbidden(*args, **kwargs):
        raise AssertionError('revision storage must not be accessed')
    monkeypatch.setattr(flade_revision, 'gem_revision', forbidden)
    monkeypatch.setattr(flade_revision, 'hent_revision', forbidden)
    monkeypatch.setattr(flade_revision, 'hent_seneste', forbidden)
    monkeypatch.setattr(flade_revision, 'liste_revisioner', forbidden)
    client, sid, mid, workspace, auth = scoped_client
    body = {"typ": "control", "state": {"x": 1}, "session_id": sid,
            "besked_id": mid, "workspace": workspace}
    query = {"typ": "control", "binds": "x", "session_id": sid,
             "besked_id": mid, "workspace": workspace}
    assert client.post('/flade/revision', json=body, headers=auth).status_code == 503
    assert client.get('/flade/revision', params=query, headers=auth).status_code == 503
    assert client.get('/flade/revisioner', params=query, headers=auth).status_code == 503


def test_pilot_rejects_missing_or_foreign_source_message(scoped_client):
    client, sid, _, workspace, auth = scoped_client
    body = {"typ": "control", "state": {"x": 1}, "session_id": sid,
            "besked_id": "not-in-this-session", "workspace": workspace}
    assert client.post("/flade/revision", json=body, headers=auth).status_code == 403


def test_pilot_rejects_revoked_token_and_legacy_identity(scoped_client):
    from core.runtime.db import set_runtime_state_value
    from core.runtime.jarvisx_auth import verify_token
    client, sid, mid, workspace, auth = scoped_client
    body = {"typ": "control", "state": {"x": 1}, "session_id": sid,
            "besked_id": mid, "workspace": workspace}
    claims = verify_token(auth["Authorization"])
    assert client.post("/flade/revision", json=body,
                       headers={"X-JarvisX-User": claims["sub"]}).status_code in (401, 403)
    set_runtime_state_value("revoked_api_tokens", [claims["jti"]])
    assert client.post("/flade/revision", json=body, headers=auth).status_code in (401, 403)


def test_pilot_does_not_trust_a_stale_flag_cache(scoped_client, monkeypatch):
    from core.runtime import db_core
    client, sid, _, workspace, auth = scoped_client
    monkeypatch.setattr(db_core, "get_runtime_state_value_strict", lambda *_: False)
    body = {"typ": "control", "state": {"x": 1}, "session_id": sid,
            "besked_id": "missing", "workspace": workspace}
    assert client.post("/flade/revision", json=body, headers=auth).status_code == 403


def test_pilot_rejects_missing_authoritative_workspace(scoped_client, monkeypatch):
    from core.identity import workspace_context
    client, sid, mid, workspace, auth = scoped_client
    monkeypatch.setattr(workspace_context, "current_workspace_name", lambda: "")
    body = {"typ": "control", "state": {"x": 1}, "session_id": sid,
            "besked_id": mid, "workspace": workspace}
    assert client.post("/flade/revision", json=body, headers=auth).status_code == 403


def test_pilot_persists_revision_for_db_bound_surface(scoped_client):
    import json
    from core.runtime.db_core import connect
    from core.services.chat_sessions import append_chat_message
    from core.runtime.jarvisx_auth import verify_token

    client, sid, _, workspace, auth = scoped_client
    owner = verify_token(auth['Authorization'])['sub']
    source = {'type': 'control', 'fields': [{'kind': 'slider', 'bind': 'x',
              'label': 'X', 'min': 0, 'max': 10}]}
    content = '```jarvis-ui\n' + json.dumps(source) + '\n```'
    message = append_chat_message(session_id=sid, role='assistant', content=content,
                                  content_json=json.dumps([{'type': 'text', 'text': content,
                                                            'blok_id': 'owned-block'}]),
                                  user_id=owner, workspace_name=workspace)
    body = {'typ': 'control', 'state': {'x': 3}, 'session_id': sid,
            'besked_id': str(message['id']), 'workspace': workspace, 'instans': 'owned-block#L1',
            'expected_base_revision': 0}
    query = {k: v for k, v in body.items() if k not in ('state', 'expected_base_revision')}
    query['binds'] = 'x'
    assert client.get('/flade/revision', params=query, headers=auth).json() is None
    saved = client.post('/flade/revision', json=body, headers=auth)
    assert saved.status_code == 200, saved.text
    assert saved.json()['revision'] == 1
    assert client.get('/flade/revision', params=query, headers=auth).json() == saved.json()
    assert client.get('/flade/revisioner', params=query, headers=auth).json()['revisioner'][0]['state'] == {'x': 3}
    assert client.post('/flade/revision', json=body, headers=auth).status_code == 409
    assert client.post('/flade/revision', json={**body, 'instans': 'owned-block#L2'}, headers=auth).status_code in (403, 503)
    with connect() as conn:
        conn.execute("UPDATE chat_sessions SET owner_user_id='other-owner' WHERE session_id=?", (sid,))
    assert client.get('/flade/revision', params=query, headers=auth).status_code == 403
    assert client.post('/flade/revision', json=body, headers=auth).status_code == 403
