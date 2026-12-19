"""Attachment scope must derive from verified identity and a stamped session."""
from __future__ import annotations

import io

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture
def scoped_client(isolated_runtime, tmp_path, monkeypatch):
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes import attachments
    from core.identity.workspace_context import reset_context, set_context
    from core.identity import user_db, users
    from core.runtime.jarvisx_auth import issue_token
    from core.runtime.db import set_runtime_state_value
    from core.services.chat_sessions import create_chat_session

    monkeypatch.setattr(attachments, "_UPLOAD_DIR", tmp_path / "uploads")
    set_runtime_state_value("attachment_scope_pilot", True)
    attachments._registry.clear()
    app = FastAPI()
    app.middleware("http")(jarvisx_user_routing_middleware)
    @app.get("/test/verified-context")
    async def verified_context():
        from core.services.attachment_authorization import current_verified_principal
        return {"principal": current_verified_principal()}
    @app.get("/test/error")
    async def fail_request():
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="test")
    app.include_router(attachments.router)
    from apps.api.jarvis_api.routes import visning
    app.include_router(visning.router)
    from apps.api.jarvis_api.routes.chat import router as chat_router
    from apps.api.jarvis_api.routes.chat_stream_v2 import router as chat_v2_router
    app.include_router(chat_router)
    app.include_router(chat_v2_router)
    user_a = user_db.create_user(email="a@example.test", name="A", password="password123")
    user_b = user_db.create_user(email="b@example.test", name="B", password="password123")
    uid_a, uid_b = user_a["user_id"], user_b["user_id"]
    users.add_user(discord_id=uid_a, name="A", workspace=user_a["workspace"])
    users.add_user(discord_id=uid_b, name="B", workspace=user_b["workspace"])
    token = set_context(workspace_name=user_a["workspace"], user_id=uid_a, role="member")
    try:
        sid = str(create_chat_session(title="New chat")["id"])
    finally:
        reset_context(token)
    auth_a = {"Authorization": "Bearer " + issue_token(user_id=uid_a, role="member")["token"]}
    auth_b = {"Authorization": "Bearer " + issue_token(user_id=uid_b, role="member")["token"]}
    yield TestClient(app), sid, auth_a, auth_b
    attachments._registry.clear()


def test_upload_requires_verified_stamped_session_owner(scoped_client):
    from core.runtime.jarvisx_auth import verify_token
    client, sid, auth_a, auth_b = scoped_client
    def upload(headers):
        return client.post("/attachments/upload", data={"session_id": sid},
                           files={"file": ("note.txt", io.BytesIO(b"mine"), "text/plain")},
                           headers=headers)
    assert upload(auth_b).status_code == 403
    assert upload({"X-JarvisX-User": verify_token(auth_a["Authorization"])["sub"]}).status_code in (401, 403)
    assert upload(auth_a).status_code == 200


@pytest.fixture
def scoped_image(scoped_client, tmp_path):
    from apps.api.jarvis_api.routes.attachments import AttachmentMeta, _registry
    from core.runtime.jarvisx_auth import verify_token
    from core.services.attachment_service import _db_store
    from core.services.chat_sessions import append_chat_message
    client, sid, auth_a, auth_b = scoped_client
    uid_b = verify_token(auth_b["Authorization"])["sub"]
    append_chat_message(session_id=sid, role="user", content="foreign historical row", user_id=uid_b)
    path = tmp_path / "private.png"
    path.write_bytes(b"private-image-bytes")
    aid = "scoped-private-image"
    _db_store(attachment_id=aid, session_id=sid, channel_type="upload", filename=path.name,
              mime_type="image/png", size_bytes=19, local_path=str(path), source_url="")
    _registry[aid] = AttachmentMeta(aid, sid, path.name, "image/png", 19, str(path))
    return client, sid, auth_a, auth_b, aid


@pytest.mark.parametrize("route", ["/attachments/image/{aid}", "/attachments/media/{aid}",
                                  "/attachments/{aid}", "/attachments/{aid}?session_id={sid}"])
def test_pilot_attachment_reads_require_verified_session_owner(scoped_image, route):
    client, sid, auth_a, auth_b, aid = scoped_image
    url = route.format(aid=aid, sid=sid)
    assert client.get(url).status_code == 403
    assert client.get(url, headers=auth_b).status_code == 403
    allowed = client.get(url, headers=auth_a)
    assert allowed.status_code == 200
    assert allowed.content == b"private-image-bytes"


@pytest.mark.parametrize('attachment_on,projection_on', [(True, False), (False, True), (True, True)])
def test_preview_by_attachment_requires_verified_session_owner(scoped_image, attachment_on, projection_on):
    from core.runtime.db import set_runtime_state_value
    client, sid, auth_a, auth_b, aid = scoped_image
    set_runtime_state_value('attachment_scope_pilot', attachment_on)
    set_runtime_state_value('tool_client_projection_pilot', projection_on)
    url = '/visning/billede'
    params = {'attachment_id': aid, 'session_id': sid}
    assert client.get(url, params=params).status_code == 403
    assert client.get(url, params=params, headers=auth_b).status_code == 403
    assert client.get(url, params={**params, 'session_id': 'other'}, headers=auth_a).status_code == 403
    response = client.get(url, params=params, headers=auth_a)
    assert response.status_code == 200
    assert response.content == b'private-image-bytes'


def test_pilot_gallery_requires_owner_and_lists_even_without_owner_message(scoped_image):
    client, sid, auth_a, auth_b, aid = scoped_image
    assert client.get("/attachments/images").status_code == 403
    assert client.get("/attachments/images", params={"session_id": sid}, headers=auth_b).status_code == 403
    assert not any(item["attachment_id"] == aid for item in client.get("/attachments/images", headers=auth_b).json()["items"])
    own = client.get("/attachments/images", headers=auth_a)
    assert own.status_code == 200
    assert [item["attachment_id"] for item in own.json()["items"]] == [aid]


def test_flag_off_cached_upload_allows_verified_session_owner_without_message(scoped_client, tmp_path):
    from apps.api.jarvis_api.routes.attachments import AttachmentMeta, _registry
    from core.runtime.db import set_runtime_state_value
    from core.services.attachment_service import _db_store
    client, sid, auth_a, auth_b = scoped_client
    set_runtime_state_value("attachment_scope_pilot", False)
    path = tmp_path / "before-first-message.txt"
    path.write_bytes(b"mine")
    aid = "before-first-message"
    _db_store(attachment_id=aid, session_id=sid, channel_type="upload", filename=path.name,
              mime_type="text/plain", size_bytes=4, local_path=str(path), source_url="")
    _registry[aid] = AttachmentMeta(aid, sid, path.name, "text/plain", 4, str(path))
    url = f"/attachments/{aid}?session_id={sid}"
    assert client.get(url, headers=auth_b).status_code == 403
    allowed = client.get(url, headers=auth_a)
    assert allowed.status_code == 200
    assert allowed.content == b"mine"


def test_middleware_propagates_only_verified_subject(scoped_client):
    from core.runtime.jarvisx_auth import verify_token
    client, _, auth_a, _ = scoped_client
    expected = verify_token(auth_a["Authorization"])["sub"]
    assert client.get("/test/verified-context", headers=auth_a).json() == {"principal": expected}
    assert client.get("/test/verified-context", headers={"X-JarvisX-User": expected}).json() == {"principal": ""}
    assert client.get("/test/error", headers=auth_a).status_code == 403
    assert client.get("/test/verified-context").json() == {"principal": ""}


def test_credential_is_revalidated_inside_run(scoped_client):
    from core.runtime.db import set_runtime_state_value
    from core.runtime.jarvisx_auth import verify_token
    from core.services.attachment_authorization import bind_verified_principal, current_verified_principal, reset_verified_principal
    _, _, auth_a, _ = scoped_client
    claims = verify_token(auth_a["Authorization"])
    token = bind_verified_principal(auth_a["Authorization"])
    try:
        assert current_verified_principal() == claims["sub"]
        set_runtime_state_value("revoked_api_tokens", [claims["jti"]])
        assert current_verified_principal() == ""
    finally:
        reset_verified_principal(token)


def test_unreadable_pilot_state_fails_closed(monkeypatch):
    from core.runtime import db_core
    from core.services.attachment_authorization import pilot_enabled
    def unreadable(*args, **kwargs):
        raise RuntimeError("state unavailable")
    monkeypatch.setattr(db_core, "get_runtime_state_value_strict", unreadable)
    assert pilot_enabled() is True


def test_legacy_users_json_owner_with_verified_token_can_upload(scoped_client):
    from core.identity import users
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime.jarvisx_auth import issue_token
    from core.services.chat_sessions import create_chat_session
    client, _, _, _ = scoped_client
    assert users.add_user(discord_id="owner-discord", name="Owner", role="owner", workspace="owner-space")
    context = set_context(workspace_name="owner-space", user_id="owner-discord", role="owner")
    try:
        sid = str(create_chat_session(title="New chat")["id"])
    finally:
        reset_context(context)
    headers = {"Authorization": "Bearer " + issue_token(user_id="owner-discord", role="owner")["token"]}
    response = client.post("/attachments/upload", data={"session_id": sid},
                           files={"file": ("a.txt", io.BytesIO(b"a"), "text/plain")}, headers=headers)
    assert response.status_code == 200


def test_unstamped_legacy_session_is_not_authority(scoped_client):
    from core.services.chat_sessions import create_chat_session
    client, _, auth_a, _ = scoped_client
    sid = str(create_chat_session(title="New chat")["id"])
    response = client.post("/attachments/upload", data={"session_id": sid},
                           files={"file": ("note.txt", io.BytesIO(b"x"), "text/plain")},
                           headers=auth_a)
    assert response.status_code == 403


def test_pilot_upload_fails_if_attachment_binding_cannot_be_persisted(scoped_client, monkeypatch):
    from core.services import attachment_service
    client, sid, auth_a, _ = scoped_client
    def fail_store(**kwargs):
        raise RuntimeError("database unavailable")
    monkeypatch.setattr(attachment_service, "_db_store", fail_store)
    response = client.post("/attachments/upload", data={"session_id": sid},
                           files={"file": ("a.txt", io.BytesIO(b"a"), "text/plain")}, headers=auth_a)
    assert response.status_code == 503
    assert "id" not in response.json()


@pytest.mark.parametrize("endpoint", ["/chat/stream", "/chat/stream/v2"])
def test_chat_rejects_foreign_attachment_before_stream(scoped_client, tmp_path, endpoint, monkeypatch):
    from fastapi import HTTPException
    from apps.api.jarvis_api.routes import chat, chat_stream_v2
    from core.identity.workspace_context import reset_context, set_context
    from core.services.attachment_service import _db_store
    from core.services.chat_sessions import create_chat_session
    client, sid, auth_a, _ = scoped_client
    token = set_context(workspace_name="b", user_id="scope-user-b", role="member")
    try:
        foreign_sid = str(create_chat_session(title="New chat")["id"])
    finally:
        reset_context(token)
    path = tmp_path / "foreign.txt"
    path.write_text("private")
    _db_store(attachment_id="foreign-id", session_id=foreign_sid, channel_type="upload",
              filename=path.name, mime_type="text/plain", size_bytes=7,
              local_path=str(path), source_url="")
    def stop_run(**kwargs):
        raise HTTPException(status_code=418, detail="run reached")
    monkeypatch.setattr(chat, "start_visible_run", stop_run)
    monkeypatch.setattr(chat_stream_v2, "start_visible_run", stop_run)
    response = client.post(endpoint, headers=auth_a,
                           json={"session_id": sid, "message": "hello", "attachment_ids": ["foreign-id"]})
    assert response.status_code == 403


def test_replay_does_not_hydrate_foreign_image(scoped_client, tmp_path, monkeypatch):
    import json
    from core.services import chat_sessions, vision_backend
    from core.services.attachment_service import _db_store
    from core.services.visible_model import _giv_modellen_oejne

    _, sid, _, _ = scoped_client
    path = tmp_path / "foreign.png"
    path.write_bytes(b"private image")
    _db_store(attachment_id="foreign-image", session_id="foreign-session", channel_type="upload",
              filename=path.name, mime_type="image/png", size_bytes=13,
              local_path=str(path), source_url="")
    monkeypatch.setattr(vision_backend, "model_can_see", lambda _: True)
    monkeypatch.setattr(chat_sessions, "latest_user_content_json", lambda _: json.dumps(
        [{"type": "image", "attachment_id": "foreign-image"}]))
    messages = [{"role": "user", "content": "hello"}]
    _giv_modellen_oejne(messages, session_id=sid, model="vision")
    assert "kunne ikke åbnes" in messages[0]["content"]
    assert "foreign-image" not in str(messages)
    assert "cHJpdmF0ZSBpbWFnZQ==" not in str(messages)


def test_replay_hydrates_verified_owners_own_image(scoped_client, tmp_path, monkeypatch):
    import json
    from core.runtime.jarvisx_auth import verify_token
    from core.services import chat_sessions, vision_backend
    from core.services.attachment_authorization import bind_verified_principal, reset_verified_principal
    from core.services.attachment_service import _db_store
    from core.services.visible_model import _giv_modellen_oejne
    _, sid, auth_a, _ = scoped_client
    path = tmp_path / "mine.png"
    path.write_bytes(b"my image")
    _db_store(attachment_id="mine-image", session_id=sid, channel_type="upload", filename=path.name,
              mime_type="image/png", size_bytes=8, local_path=str(path), source_url="")
    monkeypatch.setattr(vision_backend, "model_can_see", lambda _: True)
    monkeypatch.setattr(chat_sessions, "latest_user_content_json", lambda _: json.dumps(
        [{"type": "image", "attachment_id": "mine-image"}]))
    messages = [{"role": "user", "content": "hello"}]
    verified = bind_verified_principal(auth_a["Authorization"])
    try:
        _giv_modellen_oejne(messages, session_id=sid, model="vision")
    finally:
        reset_verified_principal(verified)
    assert messages[0]["content"][1]["type"] == "image_url"


@pytest.mark.parametrize("role", ["owner", "member"])
def test_active_canonical_alias_allowed_and_deleted_identity_denied(scoped_client, role):
    from core.identity import user_db
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime import db
    from core.runtime.jarvisx_auth import issue_token
    from core.services.chat_sessions import create_chat_session

    client, _, _, _ = scoped_client
    user = user_db.create_user(email=f"{role}@example.test", name="Scope", password="password123", role=role)
    uid = user["user_id"]
    external = f"discord-{role}-scope"
    db.update_user_row(uid, {"discord_id_enc": user_db._enc(uid, external)})
    context = set_context(workspace_name=user["workspace"], user_id=external, role=role)
    try:
        sid = str(create_chat_session(title="New chat")["id"])
    finally:
        reset_context(context)
    headers = {"Authorization": "Bearer " + issue_token(user_id=uid, role=role)["token"]}
    def upload():
        return client.post("/attachments/upload", data={"session_id": sid},
                           files={"file": ("a.txt", io.BytesIO(b"a"), "text/plain")}, headers=headers)
    assert upload().status_code == 200
    db.update_user_row(uid, {"deleted_at": "2026-01-01T00:00:00Z"})
    assert upload().status_code == 403


def test_deleted_exact_owner_is_denied(scoped_client):
    from core.identity import user_db
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime import db
    from core.runtime.jarvisx_auth import issue_token
    from core.services.chat_sessions import create_chat_session
    client, _, _, _ = scoped_client
    user = user_db.create_user(email="deleted@example.test", name="Scope", password="password123")
    uid = user["user_id"]
    context = set_context(workspace_name=user["workspace"], user_id=uid, role="member")
    try:
        sid = str(create_chat_session(title="New chat")["id"])
    finally:
        reset_context(context)
    headers = {"Authorization": "Bearer " + issue_token(user_id=uid, role="member")["token"]}
    db.update_user_row(uid, {"deleted_at": "2026-01-01T00:00:00Z"})
    response = client.post("/attachments/upload", data={"session_id": sid},
                           files={"file": ("a.txt", io.BytesIO(b"a"), "text/plain")}, headers=headers)
    assert response.status_code == 403


def test_read_attachment_tool_does_not_read_foreign_session(scoped_client, tmp_path, monkeypatch):
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime.jarvisx_auth import verify_token
    from core.services import vision_backend
    from core.services.attachment_service import _db_store
    from core.tools.simple_tools_native import _exec_read_attachment
    _, sid, auth_a, _ = scoped_client
    path = tmp_path / "foreign-tool.txt"
    path.write_text("private sentinel")
    _db_store(attachment_id="foreign-tool", session_id="foreign-session", channel_type="upload",
              filename=path.name, mime_type="text/plain", size_bytes=16,
              local_path=str(path), source_url="")
    monkeypatch.setattr(vision_backend, "model_can_see", lambda _: False)
    context = set_context(workspace_name="a", user_id=verify_token(auth_a["Authorization"])["sub"],
                          role="member", session_id=sid)
    try:
        result = _exec_read_attachment({"attachment_id": "foreign-tool"})
    finally:
        reset_context(context)
    assert result["status"] == "error"
    assert "private sentinel" not in str(result)


def test_read_attachment_tool_allows_verified_session_owner(scoped_client, tmp_path, monkeypatch):
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime.jarvisx_auth import verify_token
    from core.services import vision_backend
    from core.services.attachment_authorization import bind_verified_principal, reset_verified_principal
    from core.services.attachment_service import _db_store
    from core.tools.simple_tools_native import _exec_read_attachment
    _, sid, auth_a, _ = scoped_client
    subject = verify_token(auth_a["Authorization"])["sub"]
    path = tmp_path / "mine.txt"
    path.write_text("my content")
    _db_store(attachment_id="mine", session_id=sid, channel_type="upload", filename=path.name,
              mime_type="text/plain", size_bytes=10, local_path=str(path), source_url="")
    monkeypatch.setattr(vision_backend, "model_can_see", lambda _: False)
    context = set_context(workspace_name="a", user_id=subject, role="member", session_id=sid)
    verified = bind_verified_principal(auth_a["Authorization"])
    try:
        result = _exec_read_attachment({"attachment_id": "mine"})
    finally:
        reset_verified_principal(verified)
        reset_context(context)
    assert result["status"] == "ok"
    assert "my content" in result["text"]


def test_request_detached_run_keeps_each_verified_principal(scoped_client, tmp_path, monkeypatch):
    import json
    from dataclasses import replace
    from core.identity.workspace_context import reset_context, set_context, set_session_id
    from core.runtime.jarvisx_auth import verify_token
    from core.services import chat_sessions, visible_runs, visible_runs_sse_v2, vision_backend
    from core.services.attachment_authorization import current_verified_principal
    from core.services.attachment_service import _db_store
    from core.services.visible_model import _giv_modellen_oejne
    from core.tools.attachment_tools import _exec_read_attachment
    from apps.api.jarvis_api.routes import chat_stream_v2

    client, sid_a, auth_a, auth_b = scoped_client
    uid_a = verify_token(auth_a["Authorization"])["sub"]
    uid_b = verify_token(auth_b["Authorization"])["sub"]
    context = set_context(workspace_name="b", user_id=uid_b, role="member")
    try:
        sid_b = str(chat_sessions.create_chat_session(title="New chat")["id"])
    finally:
        reset_context(context)
    ids = {sid_a: "image-a", sid_b: "image-b"}
    for sid, aid in ids.items():
        path = tmp_path / (aid + ".png")
        path.write_bytes(aid.encode())
        _db_store(attachment_id=aid, session_id=sid, channel_type="upload", filename=path.name,
                  mime_type="image/png", size_bytes=7, local_path=str(path), source_url="")
    seen = []
    monkeypatch.setattr(vision_backend, "model_can_see", lambda _: True)
    monkeypatch.setattr(chat_sessions, "latest_user_content_json", lambda sid: json.dumps(
        [{"type": "image", "attachment_id": ids[sid]}]))
    original_settings = chat_stream_v2.load_settings()
    monkeypatch.setattr(chat_stream_v2, "load_settings", lambda: replace(original_settings, server_authoritative_runs=True))

    async def fake_visible_run(**kwargs):
        sid = kwargs["session_id"]
        session_token = set_session_id(sid)
        try:
            messages = [{"role": "user", "content": "hello"}]
            _giv_modellen_oejne(messages, session_id=sid, model="vision")
            result = _exec_read_attachment({"attachment_id": ids[sid]})
            seen.append((sid, current_verified_principal(), messages, result))
            yield {"type": "done"}
        finally:
            reset_context(session_token)

    async def fake_translate(legacy_iter, **kwargs):
        async for _ in legacy_iter:
            yield 'data: {"type":"message_stop"}\n\n'

    monkeypatch.setattr(visible_runs, "start_visible_run", fake_visible_run)
    monkeypatch.setattr(visible_runs_sse_v2, "translate_to_v2", fake_translate)
    for sid, headers in ((sid_a, auth_a), (sid_b, auth_b)):
        response = client.post("/chat/stream/v2", headers=headers,
                               json={"session_id": sid, "message": "hello", "attachment_ids": [ids[sid]]})
        assert response.status_code == 200
    assert [(row[0], row[1]) for row in seen] == [(sid_a, uid_a), (sid_b, uid_b)]
    for _, _, messages, result in seen:
        assert messages[0]["content"][1]["type"] == "image_url"
        assert result["status"] == "ok"


def test_detached_principal_revalidates_cross_process_revocation(scoped_client):
    import json
    from core.runtime.db_core import connect
    from core.runtime.jarvisx_auth import verify_token
    from core.services.attachment_authorization import bind_verified_principal, current_verified_principal, reset_verified_principal

    _, _, auth_a, _ = scoped_client
    from core.runtime.db import set_runtime_state_value
    set_runtime_state_value('revoked_api_tokens', [])
    claims = verify_token(auth_a['Authorization'])
    token = bind_verified_principal(auth_a['Authorization'])
    try:
        assert current_verified_principal() == claims['sub']
        # Bypass this process's state cache, as a second worker would.
        with connect() as conn:
            conn.execute('INSERT OR REPLACE INTO runtime_state_kv(key, value_json, updated_at) VALUES (?, ?, ?)',
                         ('revoked_api_tokens', json.dumps([claims['jti']]), '2026-01-01'))
        assert current_verified_principal() == ''
    finally:
        reset_verified_principal(token)


def test_erasure_revokes_actual_bearer_for_attachment_upload(scoped_client):
    from core.identity import user_db
    from core.runtime.jarvisx_auth import verify_token
    client, sid, auth_a, _ = scoped_client
    uid = verify_token(auth_a['Authorization'])['sub']
    def upload():
        return client.post('/attachments/upload', data={'session_id': sid},
                           files={'file': ('note.txt', io.BytesIO(b'private'), 'text/plain')}, headers=auth_a)
    assert upload().status_code == 200
    assert user_db.delete_user(uid, mode='hard') is False
    assert upload().status_code in (401, 403)
