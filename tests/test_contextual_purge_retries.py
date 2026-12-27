"""Fault-inject actual SQLite writes. No source sessions remain after deletion."""
import sqlite3

import pytest

from core.services import contextual_resolution_continuity as k, retention


@pytest.fixture
def queue(isolated_runtime):
    from core.runtime import db_core

    conn = sqlite3.connect(str(db_core.DB_PATH), isolation_level=None)
    k.ensure_tables(conn)
    try:
        _seed(conn, "gone")
        yield conn
    finally:
        conn.close()


def _seed(conn, sid):
    now = k._now_iso()
    conn.execute(
        "INSERT INTO contextual_resolution_turns "
        "(session_id, message_id, owner_user_id, created_at, updated_at) VALUES (?, 'm', 'owner', ?, ?)",
        (sid, now, now),
    )
    conn.execute(
        "INSERT INTO contextual_resolution_pending_purges "
        "(session_id,owner_user_id,requested_at) VALUES (?,'owner','2020-01-01')", (sid,),
    )


def _state(conn, sid="gone"):
    return tuple(conn.execute(
        f"SELECT {column} FROM contextual_resolution_{table} WHERE session_id=?", (sid,)
    ).fetchall() for table, column in (
        ("turns", "message_id"), ("tombstones", "owner_user_id"),
        ("pending_purges", "attempts,requested_at"),
    ))


@pytest.mark.parametrize("table,action", [
    ("turns", "FAIL, 'turn blocked'"),
    ("turns", "IGNORE"),
    ("tombstones", "IGNORE"),
    ("pending_purges", "FAIL, 'queue blocked'"),
    ("pending_purges", "IGNORE"),
])
def test_retry_failure_is_atomic_and_retryable(queue, table, action):
    operation = "INSERT" if table == "tombstones" else "DELETE"
    queue.execute(f"""CREATE TRIGGER blocked BEFORE {operation} ON contextual_resolution_{table}
                     BEGIN SELECT RAISE({action}); END""")
    result = k.retry_pending_purges()
    assert result["ok"] is False
    assert (result["retried"], result["succeeded"], result["failed"]) == (1, 0, 1)
    assert _state(queue) == ([("m",)], [], [(2, "2020-01-01")])

    queue.execute("DROP TRIGGER blocked")
    assert k.retry_pending_purges() == {"ok": True, "retried": 1, "succeeded": 1}
    assert _state(queue) == ([], [("owner",)], [])


def test_partial_results_reach_sweep(queue, caplog):
    _seed(queue, "other")
    queue.execute("""CREATE TRIGGER blocked BEFORE DELETE ON contextual_resolution_pending_purges
                     WHEN OLD.session_id='gone' BEGIN SELECT RAISE(FAIL,'blocked'); END""")
    result = retention.run_retention_sweep(force=True)
    name = "contextual_resolution_pending_purges"
    assert result["removed"][name] == 1
    assert result["failed"][name] == 1
    assert result["total"] == sum(result["removed"].values())
    assert "kontinuitet-genforsøg fejlede" in caplog.text
    assert _state(queue) == ([("m",)], [], [(2, "2020-01-01")])
    assert _state(queue, "other") == ([], [("owner",)], [])


def test_new_request_immediately_after_purge_commit_survives(queue, monkeypatch):
    # The old implementation acknowledged on another connection after the
    # transaction. Place a new obligation exactly between those two steps.
    original = k._purge
    def interleave(*args, **kwargs):
        result = original(*args, **kwargs)
        assert not queue.in_transaction
        queue.execute("""INSERT OR REPLACE INTO contextual_resolution_pending_purges
            (session_id, owner_user_id, requested_at) VALUES ('gone','owner','new')""")
        return result

    monkeypatch.setattr(k, "_purge", interleave)
    assert k.retry_pending_purges() == {"ok": True, "retried": 1, "succeeded": 1}
    assert _state(queue) == ([], [("owner",)], [(1, "new")])


def test_stale_snapshot_cannot_satisfy_new_request(queue, monkeypatch):
    original = k._purge

    def before_begin(*args, **kwargs):
        queue.execute("UPDATE contextual_resolution_pending_purges SET requested_at='new'")
        return original(*args, **kwargs)

    monkeypatch.setattr(k, "_purge", before_begin)
    assert k.retry_pending_purges() == {"ok": True, "retried": 0, "succeeded": 0}
    assert _state(queue) == ([("m",)], [], [(1, "new")])


def test_late_failure_cannot_resurrect_erased_obligation(queue, monkeypatch):
    queue.execute("""CREATE TRIGGER blocked BEFORE DELETE ON contextual_resolution_turns
                     BEGIN SELECT RAISE(FAIL,'blocked'); END""")
    original = k._record_pending

    def after_rollback(*args, **kwargs):
        queue.execute("DROP TRIGGER blocked")
        assert k.purge_owner("owner").ok
        original(*args, **kwargs)

    monkeypatch.setattr(k, "_record_pending", after_rollback)
    result = k.retry_pending_purges()
    assert result["ok"] is False and result["failed"] == 1
    assert _state(queue) == ([], [], [])


def test_absent_schema_does_not_manufacture_work(tmp_path, monkeypatch):
    from core.runtime import db_core

    path = tmp_path / "empty.db"
    monkeypatch.setattr(db_core, "DB_PATH", path)
    assert k.retry_pending_purges() == {"ok": True, "retried": 0, "succeeded": 0}
    with sqlite3.connect(path) as conn:
        assert not conn.execute("SELECT 1 FROM sqlite_master").fetchall()
        conn.execute("CREATE TABLE contextual_resolution_turns (session_id TEXT)")
    assert k.retry_pending_purges()["ok"] is False
