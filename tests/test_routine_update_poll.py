"""Routine update poll: only a verified session owner may read."""
import pytest
from fastapi import HTTPException

from core.services import routine_update_poll as poll


def test_read_updates_rejects_non_routine_session(monkeypatch):
    class Conn:
        def execute(self, sql, *a):
            return type("R", (), {"fetchone": lambda self: ("p", "owner", "w", None, "chat", b"")})()
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def rollback(self): pass
    monkeypatch.setattr("core.runtime.db_core.connect", lambda: Conn())
    with pytest.raises(HTTPException) as e:
        poll.read_updates("chat-123", "p")
    assert e.value.status_code == 403


def test_read_updates_rejects_foreign_owner(monkeypatch):
    class Conn:
        def execute(self, sql, *a):
            return type("R", (), {"fetchone": lambda self: ("other", "owner", "w", None, "chat", b"")})()
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def rollback(self): pass
    monkeypatch.setattr("core.runtime.db_core.connect", lambda: Conn())
    with pytest.raises(HTTPException) as e:
        poll.read_updates("routine-r1", "p")
    assert e.value.status_code == 403


def test_read_updates_rejects_deleted_user(monkeypatch):
    class Conn:
        def execute(self, sql, *a):
            return type("R", (), {"fetchone": lambda self: ("p", "owner", "w", "2026-01-01", "chat", b"")})()
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def rollback(self): pass
    monkeypatch.setattr("core.runtime.db_core.connect", lambda: Conn())
    with pytest.raises(HTTPException) as e:
        poll.read_updates("routine-r1", "p")
    assert e.value.status_code == 403


def test_read_updates_rejects_missing_routine(monkeypatch):
    class Conn:
        def __init__(self): self.n = 0
        def execute(self, sql, *a):
            self.n += 1
            if self.n == 1:
                return type("R", (), {"fetchone": lambda self: ("p", "owner", "w", None, "chat", b"")})()
            return type("R", (), {"fetchone": lambda self: None})()
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def rollback(self): pass
    monkeypatch.setattr("core.runtime.db_core.connect", lambda: Conn())
    with pytest.raises(HTTPException) as e:
        poll.read_updates("routine-r1", "p")
    assert e.value.status_code == 403


def test_legacy_key_returns_empty_without_stamp(monkeypatch):
    assert poll._legacy_key("p", "w", b"") == ""
