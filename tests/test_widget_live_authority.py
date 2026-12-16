"""Tests for widget_live_authority — opt-in owner-only live widget pilot."""
from __future__ import annotations

import pytest
from fastapi import HTTPException

from core.services import widget_live_authority as wla


class _Row:
    def __init__(self, value):
        self._value = value

    def fetchone(self):
        return self._value


class _Conn:
    def __init__(self, row=None):
        self._row = row
        self.executed = []

    def execute(self, sql, *a):
        self.executed.append(sql)
        return _Row(self._row)

    def commit(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_enabled_false_when_row_missing(monkeypatch):
    monkeypatch.setattr("core.runtime.db_core.connect", lambda: _Conn(None))
    assert wla.enabled() is False


def test_enabled_reads_bool(monkeypatch):
    monkeypatch.setattr("core.runtime.db_core.connect", lambda: _Conn(('true',)))
    assert wla.enabled() is True
    monkeypatch.setattr("core.runtime.db_core.connect", lambda: _Conn(('false',)))
    assert wla.enabled() is False


def test_enabled_fails_closed_on_error(monkeypatch):
    def boom():
        raise RuntimeError("db nede")
    monkeypatch.setattr("core.runtime.db_core.connect", boom)
    assert wla.enabled() is True


def test_register_rejects_incomplete_binding():
    with pytest.raises(ValueError):
        wla.register("", "system", "a", "s", "w")


def test_register_rejects_wrong_attachment(monkeypatch):
    monkeypatch.setattr("core.runtime.db_core.connect", lambda: _Conn(None))
    with pytest.raises(ValueError):
        wla.register("i", "system", "a", "s", "w")


def test_authorize_denies_non_system_source():
    with pytest.raises(HTTPException) as exc:
        wla.authorize("cred", "p", "w", "i", "user", "a")
    assert exc.value.status_code == 403


def test_acquire_raises_429_at_capacity(monkeypatch):
    class _CapConn(_Conn):
        def execute(self, sql, *a):
            self.executed.append(sql)
            if "SELECT COUNT" in sql:
                return _Row((5, 0))
            return _Row(None)

    monkeypatch.setattr("core.runtime.db_core.connect", lambda: _CapConn())
    with pytest.raises(HTTPException) as exc:
        wla.acquire("p", capacity=5, per_principal=2)
    assert exc.value.status_code == 429


def test_acquire_returns_ticket(monkeypatch):
    class _OkConn(_Conn):
        def execute(self, sql, *a):
            self.executed.append(sql)
            if "SELECT COUNT" in sql:
                return _Row((0, 0))
            return _Row(None)

    monkeypatch.setattr("core.runtime.db_core.connect", lambda: _OkConn())
    ticket = wla.acquire("p", capacity=5, per_principal=2)
    assert isinstance(ticket, str) and len(ticket) == 32


def test_renew_false_on_error(monkeypatch):
    def boom():
        raise RuntimeError("db nede")
    monkeypatch.setattr("core.runtime.db_core.connect", boom)
    assert wla.renew("t") is False


def test_release_swallows_errors(monkeypatch):
    def boom():
        raise RuntimeError("db nede")
    monkeypatch.setattr("core.runtime.db_core.connect", boom)
    wla.release("t")  # skal ikke kaste
