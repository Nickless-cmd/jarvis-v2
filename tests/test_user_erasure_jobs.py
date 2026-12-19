"""Durable, fail-closed account erasure state for unknown key provenance."""
import sqlite3

import pytest

from core.services import user_erasure_jobs as jobs


@pytest.fixture()
def db(tmp_path, monkeypatch):
    from core.runtime import db_core
    path = tmp_path / "test.db"
    conn = sqlite3.connect(str(path))
    conn.execute("CREATE TABLE users (user_id TEXT PRIMARY KEY, deleted_at TEXT)")
    conn.execute("CREATE TABLE sensory_memories (user_id TEXT, v TEXT)")
    conn.execute("CREATE TABLE private_brain_records (user_id TEXT, v TEXT)")
    conn.execute("CREATE TABLE user_erasure_jobs (user_id TEXT PRIMARY KEY, "
                 "status TEXT NOT NULL, reason TEXT NOT NULL, "
                 "updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("INSERT INTO users (user_id) VALUES ('u1')")
    conn.execute("INSERT INTO users (user_id) VALUES ('u2')")
    conn.execute("INSERT INTO sensory_memories VALUES ('u1','a'), ('u2','b')")
    conn.execute("INSERT INTO private_brain_records VALUES ('u1','c')")
    conn.commit()
    conn.close()
    monkeypatch.setattr(db_core, "DB_PATH", path)
    return path


def test_block_tombstones_the_account_and_records_the_job(db):
    jobs.block_for_unknown_keys("u1")
    conn = sqlite3.connect(str(db))
    assert conn.execute(
        "SELECT deleted_at IS NOT NULL FROM users WHERE user_id='u1'"
    ).fetchone()[0] == 1
    assert conn.execute(
        "SELECT status, reason FROM user_erasure_jobs WHERE user_id='u1'"
    ).fetchone() == ("blocked", "key_backend_provenance_unknown")


def test_block_refuses_an_unknown_account(db):
    with pytest.raises(ValueError, match="canonical account unavailable"):
        jobs.block_for_unknown_keys("nope")


def test_account_blocked_reads_the_durable_state(db):
    assert jobs.account_blocked("u1") is False
    jobs.block_for_unknown_keys("u1")
    assert jobs.account_blocked("u1") is True
    assert jobs.account_blocked("u2") is False


def test_cleanup_requires_a_blocked_job(db):
    with pytest.raises(ValueError, match="erasure authority unavailable"):
        jobs.cleanup_explicit_owner_rows("u1")


def test_cleanup_deletes_only_the_owner_rows(db):
    jobs.block_for_unknown_keys("u1")
    counts = jobs.cleanup_explicit_owner_rows("u1")
    assert counts == {"sensory_memories": 1, "private_brain_records": 1}
    conn = sqlite3.connect(str(db))
    assert conn.execute(
        "SELECT COUNT(*) FROM sensory_memories WHERE user_id='u1'"
    ).fetchone()[0] == 0
    assert conn.execute(
        "SELECT COUNT(*) FROM sensory_memories WHERE user_id='u2'"
    ).fetchone()[0] == 1


def test_cleanup_installs_a_writer_fence_on_the_blocked_account(db):
    jobs.block_for_unknown_keys("u1")
    jobs.cleanup_explicit_owner_rows("u1")
    conn = sqlite3.connect(str(db))
    names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
    assert "erasure_sensory_memories_insert_guard" in names
    with pytest.raises(sqlite3.IntegrityError, match="account erasure pending"):
        conn.execute("INSERT INTO sensory_memories VALUES ('u1','x')")
