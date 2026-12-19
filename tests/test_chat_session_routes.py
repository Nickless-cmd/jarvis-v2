"""Session-ruter: genoptagelse og synlighedsfiltre."""
import pytest

from apps.api.jarvis_api.routes import chat  # noqa: F401  (loads the shared router first)
from apps.api.jarvis_api.routes import chat_session_routes as sr


def test_recovery_without_snapshot_is_204(monkeypatch):
    monkeypatch.setattr(chat, "_kraev_adgang", lambda sid: None)
    monkeypatch.setattr("core.services.in_flight_runs.recovery_snapshot", lambda sid: None)
    response = type("R", (), {"status_code": 200})()
    out = sr.chat_session_recovery("s1", response)
    assert out == {} and response.status_code == 204


def test_recovery_returns_the_snapshot_when_present(monkeypatch):
    monkeypatch.setattr(chat, "_kraev_adgang", lambda sid: None)
    snap = {"running": True, "run_id": "r1"}
    monkeypatch.setattr("core.services.in_flight_runs.recovery_snapshot", lambda sid: snap)
    response = type("R", (), {"status_code": 200})()
    assert sr.chat_session_recovery("s1", response) == snap
    assert response.status_code == 200


def test_search_filters_code_sessions_for_clients_without_desk_visibility(monkeypatch):
    monkeypatch.setattr("core.identity.workspace_context.current_user_id", lambda: "u1")
    monkeypatch.setattr("core.services.chat_sessions.search_chat_sessions",
                        lambda q, user_id=None, limit=30: [
                            {"session_id": "c1", "kind": "chat"},
                            {"session_id": "c2", "kind": "code"},
                            {"session_id": "c3", "kind": "code"},
                        ])
    monkeypatch.setattr("core.services.chat_sessions.session_remote_visible",
                        lambda sid: sid == "c3")
    monkeypatch.setattr(chat, "_klient_ser_alt", lambda req: False)
    out = sr.chat_search_sessions(object(), q="x")
    assert [i["session_id"] for i in out["items"]] == ["c1", "c3"]


def test_search_returns_everything_for_desk_clients(monkeypatch):
    monkeypatch.setattr("core.identity.workspace_context.current_user_id", lambda: "u1")
    monkeypatch.setattr("core.services.chat_sessions.search_chat_sessions",
                        lambda q, user_id=None, limit=30: [
                            {"session_id": "c1", "kind": "chat"},
                            {"session_id": "c2", "kind": "code"},
                        ])
    monkeypatch.setattr(chat, "_klient_ser_alt", lambda req: True)
    out = sr.chat_search_sessions(object(), q="x")
    assert [i["session_id"] for i in out["items"]] == ["c1", "c2"]
