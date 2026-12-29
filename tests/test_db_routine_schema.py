"""SQLite schema for owner-scoped routine state."""
import sqlite3

import pytest

from core.runtime import db_routine_schema as schema


def _fresh():
    conn = sqlite3.connect(":memory:")
    schema._ensure_tables(conn)
    return conn


def test_ensure_tables_creates_the_routine_tables():
    conn = _fresh()
    names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for table in ("routines", "routine_runs", "routine_deliveries", "routine_run_events",
                  "routine_tool_effects", "routine_migration_quarantine", "routine_tombstones",
                  "routine_legacy_links", "routine_inbox_preferences", "routine_versions"):
        assert table in names


def test_ensure_tables_is_idempotent():
    conn = _fresh()
    schema._ensure_tables(conn)
    names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "routines" in names


def test_a_legacy_routine_runs_table_gains_the_new_columns():
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE routine_runs (run_id TEXT PRIMARY KEY, status TEXT, created_at TEXT)")
    conn.execute("INSERT INTO routine_runs(run_id,status,created_at) VALUES ('old','queued','t')")
    schema._ensure_tables(conn)
    schema._ensure_tables(conn)
    assert conn.execute("SELECT visible_run_id FROM routine_runs WHERE run_id='old'").fetchone() == ("",)
    assert [r[2] for r in conn.execute("PRAGMA index_info(idx_routine_runs_visible)")] == ["visible_run_id"]
    columns = {r[1] for r in conn.execute("PRAGMA table_info(routine_runs)")}
    assert {"lease_expires_at", "visible_run_id", "session_id"} <= columns


def test_delivery_status_check_rejects_an_unknown_status():
    conn = _fresh()
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO routine_deliveries (delivery_id,run_id,owner_user_id,channel,"
            "status,created_at,updated_at) VALUES ('d1','run-x','u1','inbox','bogus','t','t')"
        )


def test_one_terminal_event_per_run_is_enforced():
    conn = _fresh()
    conn.execute(
        "INSERT INTO routine_run_events (event_id,run_id,seq,kind,payload_enc,terminal,created_at)"
        " VALUES ('e1','run-x',1,'done',x'00',1,'t')"
    )
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO routine_run_events (event_id,run_id,seq,kind,payload_enc,terminal,created_at)"
            " VALUES ('e2','run-x',2,'done',x'00',1,'t')"
        )
