"""Search and the transcript must agree on both client scope and message identity."""
import pytest


@pytest.mark.parametrize("member", [False, True])
def test_search_returns_last_matching_message_and_correct_mode(isolated_runtime, monkeypatch, member):
    from core.services import chat_sessions as chat, chat_crypto
    from apps.api.jarvis_api.routes import chat as chat_api
    from apps.api.jarvis_api.routes import chat_session_routes as routes

    uid = "search-reader"
    sid = chat.create_chat_session(title="Første projekt", kind="code")["id"]
    def append(text):
        return chat.append_chat_message(session_id=sid, role="user", user_id=uid, content=text)

    append("målepunkt 1")
    match = append("målepunkt 2")
    append("noget andet")
    monkeypatch.setattr(chat_crypto, "medlem_for_raekke", lambda **kw: member)
    items = chat.search_chat_sessions("målepunkt", user_id=uid)
    assert len(items) == 1
    assert items[0]["kind"] == "code"
    assert items[0]["message_id"] == match["id"]
    assert "målepunkt 2" in items[0]["snippet"]
    title = chat.search_chat_sessions("Første projekt", user_id=uid)[0]
    assert title["kind"] == "code" and not title.get("message_id")

    monkeypatch.setattr("core.identity.workspace_context.current_user_id", lambda: uid)
    monkeypatch.setattr(chat_api, "_klient_ser_alt", lambda req: False)
    monkeypatch.setattr(chat, "session_remote_visible", lambda s: False)
    assert routes.chat_search_sessions(object(), q="målepunkt", limit=30)["items"] == []
    monkeypatch.setattr(chat, "session_remote_visible", lambda s: s == sid)
    assert routes.chat_search_sessions(object(), q="målepunkt", limit=30)["items"] == items
