"""Fail-closed authorization for attachments bound to a chat session."""
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from core.services import attachment_authorization as auth


class _Conn:
    def __init__(self, row):
        self.row = row

    def execute(self, sql, params=()):
        return SimpleNamespace(fetchone=lambda: self.row)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _Row(dict):
    def __getitem__(self, key):
        if isinstance(key, int):
            return list(self.values())[key]
        return super().__getitem__(key)


class _RowsResult:
    def __init__(self, rows):
        self._rows = rows

    def __iter__(self):
        return iter(self._rows)

    def fetchone(self):
        return None


class _RowsConn(_Conn):
    def __init__(self, rows):
        super().__init__(None)
        self.rows = rows

    def execute(self, sql, params=()):
        return _RowsResult(self.rows)


def _no_bound_sessions(monkeypatch):
    from core.services import discord_dm_authority, routine_attachment_authority
    monkeypatch.setattr(routine_attachment_authority, "bound_session", lambda: None)
    monkeypatch.setattr(discord_dm_authority, "bound_session", lambda: None)
    return routine_attachment_authority, discord_dm_authority


def test_pilot_fails_closed_when_the_state_is_unreadable(monkeypatch):
    from core.runtime import db_core

    def _boom(*a, **k):
        raise RuntimeError("db nede")

    monkeypatch.setattr(db_core, "get_runtime_state_value_strict", _boom)
    assert auth.pilot_enabled() is True


def test_pilot_fails_closed_on_a_non_bool_state(monkeypatch):
    from core.runtime import db_core
    monkeypatch.setattr(db_core, "get_runtime_state_value_strict", lambda key, default: "true")
    assert auth.pilot_enabled() is True


def test_pilot_reads_the_strict_flag(monkeypatch):
    from core.runtime import db_core
    monkeypatch.setattr(db_core, "get_runtime_state_value_strict", lambda key, default: False)
    assert auth.pilot_enabled() is False


def test_no_credential_means_no_principal(monkeypatch):
    from core.services import routine_attachment_authority as ra
    from core.services import discord_dm_authority as dd
    monkeypatch.setattr(ra, "principal", lambda: None)
    monkeypatch.setattr(dd, "principal", lambda: None)
    token = auth.bind_verified_principal("")
    try:
        assert auth.current_verified_principal() == ""
    finally:
        auth.reset_verified_principal(token)


def test_a_verified_token_yields_the_subject(monkeypatch):
    from core.services import routine_attachment_authority as ra
    from core.services import discord_dm_authority as dd
    from core.runtime import db_core, jarvisx_auth
    monkeypatch.setattr(ra, "principal", lambda: None)
    monkeypatch.setattr(dd, "principal", lambda: None)
    monkeypatch.setattr(jarvisx_auth, "verify_token", lambda cred: {"sub": "u1", "jti": "j1"})
    monkeypatch.setattr(db_core, "connect", lambda: _Conn(("[]",)))
    token = auth.bind_verified_principal("Bearer x")
    try:
        assert auth.current_verified_principal() == "u1"
    finally:
        auth.reset_verified_principal(token)


def test_a_revoked_token_yields_no_principal(monkeypatch):
    from core.services import routine_attachment_authority as ra
    from core.services import discord_dm_authority as dd
    from core.runtime import db_core, jarvisx_auth
    monkeypatch.setattr(ra, "principal", lambda: None)
    monkeypatch.setattr(dd, "principal", lambda: None)
    monkeypatch.setattr(jarvisx_auth, "verify_token", lambda cred: {"sub": "u1", "jti": "j1"})
    monkeypatch.setattr(db_core, "connect", lambda: _Conn(('["j1"]',)))
    token = auth.bind_verified_principal("Bearer x")
    try:
        assert auth.current_verified_principal() == ""
    finally:
        auth.reset_verified_principal(token)


def test_verified_principal_requires_verified_metadata():
    req = SimpleNamespace(state=SimpleNamespace(
        jarvis_user_id="u1", jarvis_token_metadata={"status": "unverified", "principal": "u1"}))
    with pytest.raises(HTTPException) as exc:
        auth.verified_principal(req)
    assert exc.value.status_code == 403


def test_verified_principal_returns_the_subject():
    req = SimpleNamespace(state=SimpleNamespace(
        jarvis_user_id="u1", jarvis_token_metadata={"status": "verified", "principal": "u1"}))
    assert auth.verified_principal(req) == "u1"


def test_require_session_owner_refuses_a_foreign_bound_session(monkeypatch):
    ra, _dd = _no_bound_sessions(monkeypatch)
    monkeypatch.setattr(ra, "bound_session", lambda: "s1")
    with pytest.raises(HTTPException) as exc:
        auth.require_session_owner("s2", "u1")
    assert exc.value.status_code == 403


def test_require_session_owner_refuses_an_empty_session(monkeypatch):
    _no_bound_sessions(monkeypatch)
    with pytest.raises(HTTPException) as exc:
        auth.require_session_owner("", "u1")
    assert exc.value.status_code == 403


def test_require_session_owner_accepts_the_stamped_owner(monkeypatch):
    _no_bound_sessions(monkeypatch)
    from core.runtime import db
    from core.services import routine_migration
    monkeypatch.setattr(db, "connect", lambda: _Conn(("u1",)))
    monkeypatch.setattr(db, "get_user_row", lambda subject: {"deleted_at": None})
    monkeypatch.setattr(routine_migration, "resolve_canonical_identity", lambda s: s)
    auth.require_session_owner("s1", "u1")


def test_require_session_attachments_refuses_a_foreign_attachment(monkeypatch):
    from core.runtime import db
    monkeypatch.setattr(auth, "require_session_owner", lambda sid, p: None)
    monkeypatch.setattr(db, "connect", lambda: _Conn(("other-session",)))
    with pytest.raises(HTTPException) as exc:
        auth.require_session_attachments("s1", "u1", ["att-1"])
    assert exc.value.status_code == 403


def test_list_authorized_images_returns_rows_from_the_owned_session(monkeypatch):
    from core.runtime import db
    monkeypatch.setattr(auth, "require_session_owner", lambda sid, p: None)
    monkeypatch.setattr(db, "_ensure_channel_attachments_table", lambda conn: None)
    row = _Row(attachment_id="a1", session_id="s1", filename="f.png",
               mime_type="image/png", created_at="t", channel_type="chat")
    monkeypatch.setattr(db, "connect", lambda: _RowsConn([row]))
    out = auth.list_authorized_images("u1", session_id="s1")
    assert [i["attachment_id"] for i in out] == ["a1"]
