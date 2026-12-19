"""Account-generation checks: reader-first, fail-closed."""
import sqlite3

import pytest

from core.services import canonical_token_authority as auth


def _db(tmp_path, monkeypatch):
    path = tmp_path / "t.db"
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE users (id INTEGER, user_id TEXT, role TEXT, deleted_at TEXT, google_email_hash TEXT)")
    conn.execute("CREATE TABLE runtime_state_kv (key TEXT, value_json TEXT)")
    conn.execute("CREATE TABLE google_login_links (user_id TEXT, role TEXT, google_email_hash TEXT)")
    conn.commit()
    conn.close()
    monkeypatch.setattr("core.runtime.db_core.DB_PATH", path)
    return path


def test_writer_enabled_false_when_flag_absent(tmp_path, monkeypatch):
    _db(tmp_path, monkeypatch)
    assert auth.writer_enabled() is False


def test_writer_enabled_rejects_non_bool_flag(tmp_path, monkeypatch):
    path = _db(tmp_path, monkeypatch)
    conn = sqlite3.connect(path)
    conn.execute("INSERT INTO runtime_state_kv VALUES ('canonical_token_generation_pilot','\"yes\"')")
    conn.commit(); conn.close()
    with pytest.raises(ValueError):
        auth.writer_enabled()


def test_require_generation_rejects_non_int():
    with pytest.raises(ValueError):
        auth.require_generation("u1", "5")
    with pytest.raises(ValueError):
        auth.require_generation("u1", 0)


def test_require_generation_matches_row(tmp_path, monkeypatch):
    path = _db(tmp_path, monkeypatch)
    conn = sqlite3.connect(path)
    conn.execute("INSERT INTO users VALUES (7,'u1','owner',NULL,NULL)")
    conn.commit(); conn.close()
    auth.require_generation("u1", 7)
    with pytest.raises(ValueError):
        auth.require_generation("u1", 8)


def test_active_generation_rejects_deleted_user(tmp_path, monkeypatch):
    path = _db(tmp_path, monkeypatch)
    conn = sqlite3.connect(path)
    conn.execute("INSERT INTO users VALUES (7,'u1','owner','2026-01-01',NULL)")
    conn.commit(); conn.close()
    with pytest.raises(ValueError):
        auth.active_generation("u1")


def test_google_binding_requires_users_table(tmp_path, monkeypatch):
    path = tmp_path / "empty.db"
    sqlite3.connect(path).close()
    monkeypatch.setattr("core.runtime.db_core.DB_PATH", path)
    with pytest.raises(ValueError):
        auth.google_binding("a@b.dk", "u1")


def test_google_binding_takes_lower_role(tmp_path, monkeypatch):
    path = _db(tmp_path, monkeypatch)
    conn = sqlite3.connect(path)
    conn.execute("INSERT INTO users VALUES (3,'u1','owner',NULL,NULL)")
    conn.execute("INSERT INTO google_login_links VALUES ('u1','member',?)",
                 (__import__("core.identity.user_db", fromlist=["x"])._email_hash(
                     __import__("core.identity.user_db", fromlist=["x"])._norm_email("a@b.dk")),))
    conn.commit(); conn.close()
    assert auth.google_binding("a@b.dk", "u1") == (3, "member")


def test_validate_claim_skips_when_no_generation():
    auth.validate_claim("u1", {})
