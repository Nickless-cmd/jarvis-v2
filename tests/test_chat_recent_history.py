"""Mobile Code history windows keep the normal session authorization path."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from apps.api.jarvis_api.routes import chat
from core.services import central_projection_cache, chat_sessions


@pytest.fixture
def client(isolated_runtime, monkeypatch):
    monkeypatch.setattr("core.services.agentic_checkpoints._unclassified_checkpoint_restricted", lambda: False)
    monkeypatch.setattr("core.services.session_prewarm.warm_session_prefix_async", lambda *a, **k: None)
    central_projection_cache.invalidate()
    app = FastAPI()
    app.include_router(chat.router)
    with TestClient(app, headers={"X-Jarvis-Klient": "mobile"}) as http:
        yield http
    central_projection_cache.invalidate()


def _seed(kind="code", count=125):
    from core.runtime import db

    sid = chat_sessions.create_chat_session(title="History", kind=kind)["id"]
    chat_sessions.set_session_remote_visible(sid, True)
    with db.connect() as conn:
        conn.executemany(
            """INSERT INTO chat_messages(message_id,session_id,role,content,created_at,content_json)
               VALUES (?,?,'assistant',?,'2026-01-01T10:00:00',?)""",
            [(f"{sid}-{i}", sid, f"line {i}", '[{"mcp_app":"hidden-descriptor"}]' if i == count - 1 else "[]")
             for i in range(count)],
        )
    return sid


def test_archived_code_window_matches_full_tail_with_separate_cache_and_revocation(client, monkeypatch):
    sid = _seed()
    chat_sessions.set_session_flags(sid, archived=True)
    path = f"/chat/sessions/{sid}"
    recent = path + "?history=recent"
    sizes = []
    decrypt = chat_sessions.dekrypter_sessionsraekker

    def counted(rows, session_id):
        sizes.append(len(rows))
        return decrypt(rows, session_id)

    monkeypatch.setattr(chat_sessions, "dekrypter_sessionsraekker", counted)
    window = client.get(recent)
    assert window.status_code == 200 and sizes == [120]
    body = window.json()["session"]
    assert body["archived"] is True
    assert body["history_truncated"] is True and body["message_count"] == 125
    assert [m["content"] for m in body["messages"]] == [f"line {i}" for i in range(5, 125)]
    assert "hidden-descriptor" not in window.text
    condition = {"If-None-Match": window.headers["etag"]}
    assert client.get(recent, headers=condition).status_code == 304
    full = client.get(path, headers=condition)
    assert full.status_code == 200 and sizes == [120, 125]
    assert full.headers["etag"] != window.headers["etag"]
    legacy = full.json()["session"]
    assert "history_truncated" not in legacy and len(legacy["messages"]) == 125
    assert legacy["messages"][-120:] == body["messages"]
    assert client.get(recent, headers={"If-None-Match": full.headers["etag"]}).json() == window.json()
    assert sizes == [120, 125]
    chat_sessions.set_session_flags(sid, archived=False)
    unarchived = client.get(recent, headers=condition)
    assert unarchived.status_code == 200 and not unarchived.json()["session"]["archived"]
    condition = {"If-None-Match": unarchived.headers["etag"]}
    chat_sessions.set_session_remote_visible(sid, False)
    assert client.get(recent, headers=condition).status_code == 404
    chat_sessions.set_session_remote_visible(sid, True)
    monkeypatch.setattr("core.identity.session_access.maa_tilgaa_session", lambda _: False)
    assert client.get(recent, headers=condition).status_code == 403


def test_recent_omits_truncation_at_boundary_and_revalidates_on_append(client):
    sid = _seed(count=120)
    path = f"/chat/sessions/{sid}?history=recent"
    first = client.get(path)
    assert "history_truncated" not in first.json()["session"]
    chat_sessions.append_chat_message(session_id=sid, role="assistant", content="latest")
    next_response = client.get(path, headers={"If-None-Match": first.headers["etag"]})
    assert next_response.status_code == 200
    session = next_response.json()["session"]
    assert session["history_truncated"] is True and session["message_count"] == 121
    assert session["messages"][-1]["content"] == "latest"


def test_recent_is_ignored_for_chat(client):
    sid = _seed(kind="chat")
    path = f"/chat/sessions/{sid}"
    full = client.get(path)
    recent = client.get(path + "?history=recent")
    assert len(full.json()["session"]["messages"]) == 125
    assert recent.json() == full.json()
    assert recent.headers["etag"] == full.headers["etag"]


def test_projection_always_receives_whole_history_and_rechecks_before_304(client, monkeypatch):
    sid = _seed()
    path = f"/chat/sessions/{sid}?history=recent"
    raw = client.get(path)
    monkeypatch.setattr("core.services.agentic_checkpoints._unclassified_checkpoint_restricted", lambda: True)
    monkeypatch.setattr("core.services.chat_session_projection_scope.authorized_cache_scope", lambda _: "scope")
    sizes = []

    def project(session, **kwargs):
        sizes.append(len(session["messages"]))
        return session

    monkeypatch.setattr("core.services.tool_client_projection.project_historical_session", project)
    first = client.get(path, headers={"If-None-Match": raw.headers["etag"]})
    assert first.status_code == 200
    assert first.json()["presentation_contract"] == "registered_cards_v1"
    assert client.get(path, headers={"If-None-Match": first.headers["etag"]}).status_code == 304
    assert sizes == [125, 125]


def test_recent_does_not_wait_for_full_request(client, monkeypatch):
    sid = _seed()
    path = f"/chat/sessions/{sid}"
    entered, release = Event(), Event()
    read = chat.get_chat_session

    def delayed(session_id):
        entered.set()
        assert release.wait(5)
        return read(session_id)

    monkeypatch.setattr(chat, "get_chat_session", delayed)
    with ThreadPoolExecutor(2) as pool:
        full = pool.submit(client.get, path)
        try:
            assert entered.wait(3)
            recent = pool.submit(client.get, path + "?history=recent").result(timeout=3)
            assert recent.json()["session"]["history_truncated"]
        finally:
            release.set()
        assert full.result().status_code == 200
