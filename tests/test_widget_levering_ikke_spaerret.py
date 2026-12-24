"""Levering af genererede HTML-widgets må ikke spærres (403).

Spærren `widget_delivery_guard.blocked_widget` blev løftet 24/12-2026 efter
Bjørns beslutning. Denne test fanger en genindførsel: en genereret
text/html-attachment skal kunne hentes på alle tre leveringsruter.
"""
from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture
def widget_client(isolated_runtime, tmp_path, monkeypatch):
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes import attachments
    from core.identity.workspace_context import reset_context, set_context
    from core.identity import user_db, users
    from core.runtime.jarvisx_auth import issue_token
    from core.runtime.db import set_runtime_state_value
    from core.services.chat_sessions import create_chat_session
    from core.services.attachment_service import _db_store
    from core.services.canonical_token_authority import active_generation

    monkeypatch.setattr(attachments, "_UPLOAD_DIR", tmp_path / "uploads")
    set_runtime_state_value("attachment_scope_pilot", True)
    set_runtime_state_value("protected_attachment_stream_pilot", True)
    attachments._registry.clear()
    app = FastAPI()
    app.middleware("http")(jarvisx_user_routing_middleware)
    app.include_router(attachments.router)
    user = user_db.create_user(email="widget@example.test", name="W", password="password123")
    uid = user["user_id"]
    users.add_user(discord_id=uid, name="W", workspace=user["workspace"])
    token_ctx = set_context(workspace_name=user["workspace"], user_id=uid, role="member")
    try:
        sid = str(create_chat_session(title="widget")["id"])
    finally:
        reset_context(token_ctx)
    auth = {
        "Authorization": "Bearer " + issue_token(
            user_id=uid, role="member", canonical_generation=active_generation(uid)
        )["token"]
    }
    path = tmp_path / "widget.html"
    path.write_bytes(b"<!doctype html><html><body>widget-html</body></html>")
    aid = "widget-generated-html"
    _db_store(
        attachment_id=aid,
        session_id=sid,
        channel_type="generated",
        filename=path.name,
        mime_type="text/html",
        size_bytes=path.stat().st_size,
        local_path=str(path),
        source_url="",
    )
    yield TestClient(app), aid, sid, auth
    attachments._registry.clear()


def test_generated_html_widget_is_served_on_all_delivery_routes(widget_client):
    client, aid, sid, auth = widget_client
    for url in (
        f"/attachments/media/{aid}",
        f"/attachments/image/{aid}",
        f"/attachments/{aid}?session_id={sid}",
        f"/attachments/protected/{aid}",
    ):
        response = client.get(url, headers=auth)
        assert response.status_code == 200, f"{url} → {response.status_code}"
        assert b"widget-html" in response.content


def test_widget_delivery_guard_module_is_gone():
    """Spærren må ikke snige sig ind igen som et dødt modul."""
    import importlib.util

    assert importlib.util.find_spec(
        "apps.api.jarvis_api.routes.widget_delivery_guard"
    ) is None
