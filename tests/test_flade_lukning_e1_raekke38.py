"""Række 38 (lukning e1): cross-workspace reference afvises på tværs af alle flade-indgange.

Dækker hullet fra d2: med standard-flaget (flade_revision_scope_pilot=False) må bruger B i
eget workspace B IKKE kunne gemme eller læse en revision der peger på bruger A's rigtige
session_id eller besked_id fra workspace A — og det samme gælder POST /chat/flade/deferred-turn.
"""
from __future__ import annotations

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture()
def to_workspaces_med_besked(isolated_runtime, tmp_path, monkeypatch):
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes import flade_deferred_turn, flade_revision_rute
    from core.identity import user_db, users
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime import state_store
    from core.runtime.db import set_runtime_state_value
    from core.runtime.jarvisx_auth import issue_token
    from core.services import flade_action_receipt
    from core.services.chat_sessions import append_chat_message, create_chat_session

    monkeypatch.setattr(state_store, "_path", lambda name: tmp_path / f"{name}.json")
    flade_action_receipt.migrate()
    set_runtime_state_value("flade_revision_scope_pilot", False)
    set_runtime_state_value("flade_action_manifest_pilot", True)

    u_a = user_db.create_user(email="r38-a@example.test", name="Bruger A", password="password123")
    u_b = user_db.create_user(email="r38-b@example.test", name="Bruger B", password="password123")
    users.add_user(discord_id=u_a["user_id"], name="Bruger A", workspace=u_a["workspace"])
    users.add_user(discord_id=u_b["user_id"], name="Bruger B", workspace=u_b["workspace"])

    surf = '```jarvis-ui\n' + json.dumps({"type": "tool", "tool": "list_side_tasks", "arguments": {}, "label": "Vis"}) + '\n```'
    ctx = set_context(workspace_name=u_a["workspace"], user_id=u_a["user_id"], role="owner")
    try:
        sid_a = str(create_chat_session(title="A privat")["id"])
        msg_a = append_chat_message(
            session_id=sid_a, role="assistant", content=surf,
            user_id=u_a["user_id"], workspace_name=u_a["workspace"],
        )
        mid_a = str(msg_a["id"])
    finally:
        reset_context(ctx)

    tok_a = issue_token(user_id=u_a["user_id"], role="owner")["token"]
    tok_b = issue_token(user_id=u_b["user_id"], role="owner")["token"]
    app = FastAPI()
    app.middleware("http")(jarvisx_user_routing_middleware)
    app.include_router(flade_revision_rute.router)
    app.include_router(flade_deferred_turn.router)
    with TestClient(app) as client:
        yield {
            "client": client,
            "a": (u_a["user_id"], u_a["workspace"], {"Authorization": f"Bearer {tok_a}"}),
            "b": (u_b["user_id"], u_b["workspace"], {"Authorization": f"Bearer {tok_b}"}),
            "sid_a": sid_a,
            "mid_a": mid_a,
        }


def test_row38_foreign_session_and_message_reference_denied_with_pilot_off(to_workspaces_med_besked):
    c = to_workspaces_med_besked["client"]
    _, ws_a, h_a = to_workspaces_med_besked["a"]
    _, ws_b, h_b = to_workspaces_med_besked["b"]
    sid_a, mid_a = to_workspaces_med_besked["sid_a"], to_workspaces_med_besked["mid_a"]
    assert ws_a != ws_b

    # Ejer A kan gemme på egen session/besked i eget workspace (pilot OFF).
    ok = c.post("/flade/revision", headers=h_a, json={
        "typ": "control", "state": {"antal": 5}, "workspace": ws_a,
        "session_id": sid_a, "besked_id": mid_a,
    })
    assert ok.status_code == 200, ok.text

    # Bruger B i EGET workspace ws_b, men med reference til A's session_id og besked_id → 403 på alle tre ruter.
    body_b = {
        "typ": "control", "state": {"antal": 99}, "workspace": ws_b,
        "session_id": sid_a, "besked_id": mid_a,
    }
    q_b = {"typ": "control", "binds": "antal", "workspace": ws_b, "session_id": sid_a, "besked_id": mid_a}
    assert c.post("/flade/revision", headers=h_b, json=body_b).status_code == 403
    assert c.get("/flade/revision", headers=h_b, params=q_b).status_code == 403
    assert c.get("/flade/revisioner", headers=h_b, params=q_b).status_code == 403

    # Også hvis B kun stjæler besked_id med en frisk/egen session_id → 403.
    body_b_msg_only = {
        "typ": "control", "state": {"antal": 99}, "workspace": ws_b,
        "session_id": "s-b-ny", "besked_id": mid_a,
    }
    assert c.post("/flade/revision", headers=h_b, json=body_b_msg_only).status_code == 403


def test_row38_deferred_turn_denies_cross_workspace_surface_reference(to_workspaces_med_besked):
    c = to_workspaces_med_besked["client"]
    _, _, h_b = to_workspaces_med_besked["b"]
    sid_a, mid_a = to_workspaces_med_besked["sid_a"], to_workspaces_med_besked["mid_a"]

    resp = c.post("/chat/flade/deferred-turn", headers=h_b, json={
        "actionId": "act-r38-cross-ws",
        "tool": "list_side_tasks",
        "arguments": {},
        "address": {
            "conversationId": sid_a,
            "sourceMessageId": mid_a,
            "widgetInstanceId": "any-id",
            "contentRevision": 0,
        },
    })
    assert resp.status_code == 403
