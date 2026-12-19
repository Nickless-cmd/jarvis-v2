"""Cache identity for the projected session endpoint — fail-closed authorization."""
from __future__ import annotations

import hashlib

import pytest
from fastapi import HTTPException


class _Res:
    def __init__(self, row):
        self._row = row

    def fetchone(self):
        return self._row


class _Conn:
    def __init__(self, row):
        self._row = row

    def execute(self, sql, params=()):
        return _Res(self._row)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _patch(monkeypatch, *, principal="p1", current="p1", workspace="w1", row=(7,), owner_raises=False):
    from core.identity import workspace_context
    from core.runtime import db_core
    from core.services import attachment_authorization

    monkeypatch.setattr(workspace_context, "current_user_id", lambda: current)
    monkeypatch.setattr(workspace_context, "current_workspace_name", lambda: workspace)
    monkeypatch.setattr(attachment_authorization, "current_verified_principal", lambda: principal)

    def _require(session_id, principal_):
        if owner_raises:
            raise HTTPException(status_code=403, detail="Access denied")

    monkeypatch.setattr(attachment_authorization, "require_session_owner", _require)
    monkeypatch.setattr(db_core, "connect", lambda: _Conn(row))


def test_missing_principal_is_denied(monkeypatch):
    from core.services.chat_session_projection_scope import authorized_cache_scope

    _patch(monkeypatch, principal=None)
    with pytest.raises(HTTPException) as exc:
        authorized_cache_scope("s1")
    assert exc.value.status_code == 403


def test_principal_mismatch_is_denied(monkeypatch):
    from core.services.chat_session_projection_scope import authorized_cache_scope

    _patch(monkeypatch, principal="p1", current="p2")
    with pytest.raises(HTTPException) as exc:
        authorized_cache_scope("s1")
    assert exc.value.status_code == 403


def test_empty_workspace_is_denied(monkeypatch):
    from core.services.chat_session_projection_scope import authorized_cache_scope

    _patch(monkeypatch, workspace="")
    with pytest.raises(HTTPException) as exc:
        authorized_cache_scope("s1")
    assert exc.value.status_code == 403


def test_missing_session_row_is_denied(monkeypatch):
    from core.services.chat_session_projection_scope import authorized_cache_scope

    _patch(monkeypatch, row=None)
    with pytest.raises(HTTPException) as exc:
        authorized_cache_scope("s1")
    assert exc.value.status_code == 403


def test_owner_check_is_propagated(monkeypatch):
    from core.services.chat_session_projection_scope import authorized_cache_scope

    _patch(monkeypatch, owner_raises=True)
    with pytest.raises(HTTPException):
        authorized_cache_scope("s1")


def test_scope_is_sha256_of_principal_workspace_and_row_id(monkeypatch):
    from core.services.chat_session_projection_scope import authorized_cache_scope

    _patch(monkeypatch, principal="p1", current="p1", workspace="w1", row=(7,))
    expected = hashlib.sha256(("p1" + "\0" + "w1" + "\0" + "7").encode()).hexdigest()
    assert authorized_cache_scope("s1") == expected
