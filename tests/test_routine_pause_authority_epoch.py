"""Authority epoch triggers: install, verify, and fail-closed on tampering."""
import sqlite3

import pytest

from core.services import routine_pause_authority_epoch as epoch


def _conn():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE users (id INTEGER, user_id TEXT, workspace TEXT, role TEXT, deleted_at TEXT, email_hash TEXT)")
    c.execute("CREATE TABLE chat_sessions (id INTEGER, session_id TEXT, owner_user_id TEXT, flade_authority_epoch INTEGER NOT NULL DEFAULT 0)")
    c.commit()
    return c


def test_install_creates_markers_and_column():
    c = _conn()
    epoch.install(c)
    cols = {r[1] for r in c.execute("PRAGMA table_info(chat_sessions)")}
    assert "flade_authority_epoch" in cols
    assert c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='shared_authority_epoch_installation'").fetchone()
    assert c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='shared_authority_no_replace_installation'").fetchone()


def test_verify_passes_after_install():
    c = _conn()
    epoch.install(c)
    epoch.verify(c)


def test_verify_fails_without_install():
    c = _conn()
    with pytest.raises(PermissionError):
        epoch.verify(c)


def test_verify_fails_when_trigger_dropped():
    c = _conn()
    epoch.install(c)
    c.execute("DROP TRIGGER pause_user_authority_no_replace")
    with pytest.raises(PermissionError):
        epoch.verify(c)


def test_verify_fails_when_trigger_tampered():
    c = _conn()
    epoch.install(c)
    c.execute("DROP TRIGGER pause_session_authority_no_replace")
    c.execute("CREATE TRIGGER pause_session_authority_no_replace BEFORE INSERT ON chat_sessions BEGIN SELECT 1; END")
    with pytest.raises(PermissionError):
        epoch.verify(c)


def test_current_returns_epoch_for_session():
    c = _conn()
    epoch.install(c)
    c.execute("INSERT INTO chat_sessions VALUES (1,'s1','u1',5)")
    assert epoch.current(c, "s1") == 5


def test_current_rejects_missing_session():
    c = _conn()
    epoch.install(c)
    with pytest.raises(PermissionError):
        epoch.current(c, "nope")


def test_current_rejects_negative_epoch():
    c = _conn()
    epoch.install(c)
    c.execute("INSERT INTO chat_sessions VALUES (1,'s1','u1',-1)")
    with pytest.raises(PermissionError):
        epoch.current(c, "s1")


def test_owner_change_bumps_epoch():
    c = _conn()
    epoch.install(c)
    c.execute("INSERT INTO chat_sessions VALUES (1,'s1','u1',0)")
    c.execute("UPDATE chat_sessions SET owner_user_id='u2' WHERE id=1")
    assert c.execute("SELECT flade_authority_epoch FROM chat_sessions WHERE id=1").fetchone()[0] == 1


def test_user_delete_bumps_epoch():
    c = _conn()
    epoch.install(c)
    c.execute("INSERT INTO users VALUES (1,'u1','w','owner',NULL,'h')")
    c.execute("INSERT INTO chat_sessions VALUES (1,'s1','u1',0)")
    c.execute("DELETE FROM users WHERE user_id='u1'")
    assert c.execute("SELECT flade_authority_epoch FROM chat_sessions WHERE id=1").fetchone()[0] == 1


def test_duplicate_user_insert_is_rejected():
    c = _conn()
    epoch.install(c)
    c.execute("INSERT INTO users VALUES (1,'u1','w','owner',NULL,'h')")
    with pytest.raises(sqlite3.IntegrityError):
        c.execute("INSERT INTO users VALUES (1,'u2','w','owner',NULL,'h2')")
