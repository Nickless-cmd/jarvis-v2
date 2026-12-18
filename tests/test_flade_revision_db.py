"""DB-bundne fladerevisioner: trigger-oprydning og binding til den gemte kilde.

Modulet ``core/services/flade_revision_db.py`` gemmer revisioner i
``flade_scoped_revisions`` med en ejer/workspace/session/besked-nøgle og
source_hash. To påstande i modulet kan kun måles i en rigtig DB:

* ``_schema`` opretter delete-triggere der rydder revisioner når kildebeskeden
  eller dens session slettes.
* ``_surface`` kræver eksplicit persisteret ``blok_id`` i ``content_json`` —
  rendererens fallback-indeks er ikke stabilt og må ikke accepteres.
"""
from __future__ import annotations

import json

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
    user = user_db.create_user(email="revisiondb@example.test", name="RevisionDb", password="password123")
    uid, workspace = user["user_id"], user["workspace"]
    users.add_user(discord_id=uid, name="RevisionDb", workspace=workspace)
    ctx = set_context(workspace_name=workspace, user_id=uid, role="member")
    try:
        sid = str(create_chat_session(title="Owned")["id"])
    finally:
        reset_context(ctx)
    token = issue_token(user_id=uid, role="member")["token"]
    app = FastAPI()
    app.middleware("http")(jarvisx_user_routing_middleware)
    app.include_router(router)
    with TestClient(app) as client:
        yield client, sid, workspace, uid, {"Authorization": f"Bearer {token}"}


def _gem_kildebesked(sid, workspace, owner, *, med_blok_id=True):
    from core.services.chat_sessions import append_chat_message

    source = {
        "type": "control",
        "fields": [{"kind": "slider", "bind": "x", "label": "X", "min": 0, "max": 10}],
    }
    content = "```jarvis-ui\n" + json.dumps(source) + "\n```"
    blocks = [{"type": "text", "text": content}]
    if med_blok_id:
        blocks[0]["blok_id"] = "owned-block"
    return append_chat_message(
        session_id=sid,
        role="assistant",
        content=content,
        content_json=json.dumps(blocks),
        user_id=owner,
        workspace_name=workspace,
    )


def test_delete_trigger_rydder_scoped_revisioner(scoped_client):
    """Delete-triggeren i ``_schema`` rydder revisioner sammen med kilden."""
    from core.runtime.db_core import connect

    client, sid, workspace, owner, auth = scoped_client
    message = _gem_kildebesked(sid, workspace, owner)
    mid = str(message["id"])
    body = {
        "typ": "control",
        "state": {"x": 3},
        "session_id": sid,
        "besked_id": mid,
        "workspace": workspace,
        "instans": "owned-block#L1",
        "expected_base_revision": 0,
    }
    saved = client.post("/flade/revision", json=body, headers=auth)
    assert saved.status_code == 200, saved.text

    with connect() as conn:
        foer = conn.execute(
            "SELECT count(*) FROM flade_scoped_revisions WHERE message_id=?", (mid,)
        ).fetchone()[0]
    assert foer == 1

    with connect() as conn:
        conn.execute("DELETE FROM chat_messages WHERE message_id=?", (mid,))
    with connect() as conn:
        efter = conn.execute(
            "SELECT count(*) FROM flade_scoped_revisions WHERE message_id=?", (mid,)
        ).fetchone()[0]
    assert efter == 0


def test_kilden_uden_persisteret_blok_id_afvises(scoped_client):
    """``_surface`` afviser en kilde uden eksplicit blok_id (503, ikke 200)."""
    client, sid, workspace, owner, auth = scoped_client
    message = _gem_kildebesked(sid, workspace, owner, med_blok_id=False)
    body = {
        "typ": "control",
        "state": {"x": 3},
        "session_id": sid,
        "besked_id": str(message["id"]),
        "workspace": workspace,
        "instans": "0#L1",
        "expected_base_revision": 0,
    }
    assert client.post("/flade/revision", json=body, headers=auth).status_code == 503
