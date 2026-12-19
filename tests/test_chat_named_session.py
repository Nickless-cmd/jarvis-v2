"""Idempotent creation of named autonomous chat sessions."""
from __future__ import annotations

from core.services import chat_sessions
from core.services.chat_named_session import get_or_create_named_session


class _Res:
    def fetchone(self):
        return None


class _Conn:
    def __init__(self):
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        return _Res()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _patch(monkeypatch, conn):
    monkeypatch.setattr("core.runtime.db._ensure_chat_session_workspace_columns", lambda c: None)
    monkeypatch.setattr(chat_sessions, "connect", lambda: conn)
    monkeypatch.setattr(chat_sessions, "_normalize_title", lambda t: t.strip())


def test_returns_session_id_and_inserts(monkeypatch):
    conn = _Conn()
    _patch(monkeypatch, conn)
    assert get_or_create_named_session("auto-x-2026", " Min titel ") == "auto-x-2026"
    assert len(conn.calls) == 1
    sql, params = conn.calls[0]
    assert "INSERT INTO chat_sessions" in sql
    assert "WHERE NOT EXISTS" in sql
    assert params[0] == "auto-x-2026"
    assert params[1] == "Min titel"


def test_empty_title_falls_back_to_autonomous(monkeypatch):
    conn = _Conn()
    monkeypatch.setattr("core.runtime.db._ensure_chat_session_workspace_columns", lambda c: None)
    monkeypatch.setattr(chat_sessions, "connect", lambda: conn)
    monkeypatch.setattr(chat_sessions, "_normalize_title", lambda t: "")
    assert get_or_create_named_session("auto-y", "") == "auto-y"
    assert conn.calls[0][1][1] == "Autonomous"


def test_db_error_is_swallowed_and_id_still_returned(monkeypatch):
    monkeypatch.setattr("core.runtime.db._ensure_chat_session_workspace_columns", lambda c: None)
    monkeypatch.setattr(chat_sessions, "connect", lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    assert get_or_create_named_session("auto-z", "t") == "auto-z"
