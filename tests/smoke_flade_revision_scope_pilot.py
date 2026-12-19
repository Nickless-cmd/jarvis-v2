"""Standalone ASGI smoke for a fresh, explicitly isolated runtime.

Use the command recorded in acceptance row 38. The normal pytest regression
remains in test_flade_revision_scope_pilot.py.
"""

import asyncio
import os
import json
from pathlib import Path

# Refuse to import runtime modules unless explicitly pointed at a fresh test home.
runtime = Path(os.environ.get("JARVIS_HOME", "")).resolve()
if (
    not str(runtime).startswith("/tmp/raekke38-runtime-")
    or Path(os.environ.get("JARVIS_STATE_DIR", "")).resolve() != runtime / "state"
    or Path(os.environ.get("JARVIS_WORKSPACES_DIR", "")).resolve()
    != runtime / "workspaces"
    or os.environ.get("JARVIS_TEST_GUARD") != "1"
    or not os.environ.get("JARVIS_TEST_PROD_DB")
    or (runtime / "state" / "jarvis.db").exists()
):
    raise RuntimeError("Use a fresh, isolated acceptance-test runtime")

from core.runtime.bootstrap import ensure_runtime_dirs
from core.runtime.db import init_db, set_runtime_state_value
from core.identity.workspace_bootstrap import ensure_default_workspace
from core.identity import user_db, users
from core.identity.workspace_context import reset_context, set_context
from core.runtime.jarvisx_auth import issue_token
from core.services.chat_sessions import append_chat_message, create_chat_session
from core.runtime.db_core import connect
from apps.api.jarvis_api.middleware.jarvisx_user_routing import (
    jarvisx_user_routing_middleware,
)
from apps.api.jarvis_api.routes.flade_revision_rute import router
from fastapi import FastAPI
from httpx import AsyncClient, ASGITransport

ensure_runtime_dirs()
init_db()
ensure_default_workspace()
set_runtime_state_value("flade_revision_scope_pilot", True)
user = user_db.create_user(
    email="revision@example.test", name="Revision", password="password123"  # pragma: allowlist secret
)
uid, ws = user["user_id"], user["workspace"]
users.add_user(discord_id=uid, name="Revision", workspace=ws)
ctx = set_context(workspace_name=ws, user_id=uid, role="member")
try:
    sid = str(create_chat_session(title="Owned")["id"])
    source = {
        "type": "control",
        "fields": [{"kind": "slider", "bind": "x", "label": "X", "min": 0, "max": 10}],
    }
    content = "```jarvis-ui\n" + json.dumps(source) + "\n```"
    message = append_chat_message(
        session_id=sid,
        role="assistant",
        content=content,
        content_json=json.dumps(
            [{"type": "text", "text": content, "blok_id": "owned-block"}]
        ),
        user_id=uid,
        workspace_name=ws,
    )
finally:
    reset_context(ctx)
auth = {"Authorization": "Bearer " + issue_token(user_id=uid, role="member")["token"]}
app = FastAPI()
app.middleware("http")(jarvisx_user_routing_middleware)
app.include_router(router)


async def smoke():
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        body = {
            "typ": "control",
            "state": {"x": 3},
            "session_id": sid,
            "besked_id": str(message["id"]),
            "workspace": ws,
            "instans": "owned-block#L1",
            "expected_base_revision": 0,
        }
        q = {
            k: v
            for k, v in body.items()
            if k not in ("state", "expected_base_revision")
        }
        q["binds"] = "x"
        r = await client.get("/flade/revision", params=q, headers=auth)
        print("read before write", r.status_code, r.text, flush=True)
        assert r.status_code == 200 and r.json() is None
        r = await client.post("/flade/revision", json=body, headers=auth)
        print("write", r.status_code, r.text, flush=True)
        assert r.status_code == 200 and r.json()["revision"] == 1
        saved = r.json()
        r = await client.get("/flade/revision", params=q, headers=auth)
        assert r.status_code == 200 and r.json() == saved
        print("read after write", r.status_code, flush=True)
        r = await client.get("/flade/revisioner", params=q, headers=auth)
        assert r.status_code == 200 and r.json()["revisioner"][0]["state"] == {"x": 3}
        print("history", r.status_code, flush=True)
        with connect() as conn:
            stored = conn.execute(
                "SELECT owner, workspace, revision, payload FROM flade_scoped_revisions"
            ).fetchone()
        assert tuple(stored)[:3] == (uid, ws, 1) and isinstance(
            stored["payload"], bytes
        )
        print("DB revision row and encrypted payload", flush=True)
        r = await client.post("/flade/revision", json=body, headers=auth)
        assert r.status_code == 409
        print("stale base", r.status_code, flush=True)
        r = await client.post(
            "/flade/revision", json={**body, "instans": "owned-block#L2"}, headers=auth
        )
        assert r.status_code in (403, 503)
        print("wrong placement", r.status_code, flush=True)
        with connect() as conn:
            conn.execute(
                "UPDATE chat_sessions SET owner_user_id='other-owner' WHERE session_id=?",
                (sid,),
            )
        r = await client.get("/flade/revision", params=q, headers=auth)
        assert r.status_code == 403
        print("revoked owner read", r.status_code, flush=True)
        r = await client.post("/flade/revision", json=body, headers=auth)
        assert r.status_code == 403
        print("revoked owner write", r.status_code, flush=True)
        print("Positive pilot smoke: PASS", flush=True)


asyncio.run(smoke())
