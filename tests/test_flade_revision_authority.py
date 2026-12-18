"""Tests for flade_revision_authority — pilot OFF by default, ON requires source authority."""
from __future__ import annotations

import pytest
from fastapi import HTTPException

from core.services import flade_revision_authority as fra


class _Row:
    def __init__(self, value):
        self._value = value

    def fetchone(self):
        return self._value


class _Conn:
    def __init__(self, row):
        self._row = row

    def execute(self, *a, **k):
        return _Row(self._row)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_enabled_reads_bool_from_kv(monkeypatch):
    monkeypatch.setattr("core.runtime.db_core.connect", lambda: _Conn(('false',)))
    assert fra.enabled() is False
    monkeypatch.setattr("core.runtime.db_core.connect", lambda: _Conn(('true',)))
    assert fra.enabled() is True


def test_enabled_fails_closed_on_error(monkeypatch):
    def boom():
        raise RuntimeError("db nede")
    monkeypatch.setattr("core.runtime.db_core.connect", boom)
    assert fra.enabled() is True


def test_enabled_rejects_non_bool(monkeypatch):
    monkeypatch.setattr("core.runtime.db_core.connect", lambda: _Conn(('"yes"',)))
    assert fra.enabled() is True


def test_require_source_noop_when_off(monkeypatch):
    monkeypatch.setattr(fra, "enabled", lambda: False)
    fra.require_source("s", "m", "w", "o")  # skal ikke kaste


def test_require_source_denies_wrong_principal(monkeypatch):
    monkeypatch.setattr(fra, "enabled", lambda: True)
    monkeypatch.setattr("core.identity.workspace_context.current_workspace_name", lambda: "w")
    monkeypatch.setattr("core.services.attachment_authorization.current_verified_principal", lambda: "other")
    with pytest.raises(HTTPException) as exc:
        fra.require_source("s", "m", "w", "o")
    assert exc.value.status_code == 403


def test_require_source_denies_wrong_workspace(monkeypatch):
    monkeypatch.setattr(fra, "enabled", lambda: True)
    monkeypatch.setattr("core.identity.workspace_context.current_workspace_name", lambda: "other")
    monkeypatch.setattr("core.services.attachment_authorization.current_verified_principal", lambda: "o")
    with pytest.raises(HTTPException) as exc:
        fra.require_source("s", "m", "w", "o")
    assert exc.value.status_code == 403
