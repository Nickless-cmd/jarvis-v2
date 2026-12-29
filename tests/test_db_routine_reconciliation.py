"""Reconciler: bindinger, lease-fornyelse og afregning fra visible runs."""
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from core.runtime import db_routine_reconciliation as rec
from core.runtime import db_routines as facade


class _Ctx:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self.conn

    def __exit__(self, *a):
        return False


@pytest.fixture()
def db(monkeypatch):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE routine_runs (run_id TEXT PRIMARY KEY, status TEXT, session_id TEXT,"
        " visible_run_id TEXT, lease_generation INTEGER, lease_expires_at TEXT,"
        " lease_holder TEXT, diagnostic_code TEXT, finished_at TEXT, updated_at TEXT)"
    )
    conn.execute("CREATE TABLE visible_runs (run_id TEXT PRIMARY KEY, status TEXT)")
    conn.execute("CREATE TABLE routine_tool_effects (run_id TEXT, status TEXT, finished_at TEXT)")
    conn.commit()
    monkeypatch.setattr(facade, "connect", lambda: _Ctx(conn))
    monkeypatch.setattr(rec, "_writer_connection", lambda: _Ctx(conn))
    monkeypatch.setattr(facade, "_ensure_tables", lambda c: None)
    monkeypatch.setattr(facade, "_now", lambda: "2026-12-16T08:00:00+00:00")
    monkeypatch.setattr(facade, "_SESSION_LEASE_SECONDS", 300, raising=False)
    monkeypatch.setattr(facade, "_VISIBLE_TERMINAL", {"completed", "failed", "cancelled"}, raising=False)
    monkeypatch.setattr(facade, "_visible_run_status", lambda vid: "", raising=False)
    monkeypatch.setattr(facade, "_settle_from_visible", lambda row, **kw: None, raising=False)
    monkeypatch.setattr(facade, "append_run_event", lambda **kw: None, raising=False)
    return conn


def _insert_run(conn, run_id, *, status="running", visible="", expires=None, gen=1):
    conn.execute(
        "INSERT INTO routine_runs (run_id, status, session_id, visible_run_id, lease_generation,"
        " lease_expires_at, lease_holder, diagnostic_code, finished_at, updated_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?)",
        (run_id, status, "", visible, gen, expires, "holder-1", "", None, "2026-12-16T07:00:00+00:00"),
    )
    conn.commit()


def test_bind_session_requires_a_running_row(db):
    _insert_run(db, "run-1")
    assert rec.bind_session("run-1", session_id="sess-1") is True
    row = db.execute("SELECT session_id FROM routine_runs WHERE run_id='run-1'").fetchone()
    assert row["session_id"] == "sess-1"
    db.execute("UPDATE routine_runs SET status='succeeded' WHERE run_id='run-1'")
    db.commit()
    assert rec.bind_session("run-1", session_id="sess-2") is False


def test_bind_session_rejects_blank_input(db):
    assert rec.bind_session("", session_id="sess-1") is False
    assert rec.bind_session("run-1", session_id="  ") is False


def test_bind_visible_run_binds_only_running(db):
    _insert_run(db, "run-1")
    assert rec.bind_visible_run("run-1", visible_run_id="vis-1", session_id="sess-1") is True
    row = db.execute("SELECT visible_run_id, session_id FROM routine_runs WHERE run_id='run-1'").fetchone()
    assert row["visible_run_id"] == "vis-1"
    assert row["session_id"] == "sess-1"
    assert rec.bind_visible_run("run-1", visible_run_id="") is False
    assert rec.bind_visible_run("", visible_run_id="vis-1") is False


def test_visible_run_status_without_binding_is_unknown(db):
    assert rec._visible_run_status("") == ""
    assert rec._visible_run_status("missing") == ""
    db.execute("INSERT INTO visible_runs VALUES ('vis-1','running')")
    db.commit()
    assert rec._visible_run_status("vis-1") == "running"


def test_reconcile_renews_lease_while_visible_run_is_running(db, monkeypatch):
    now = datetime(2026, 12, 16, 8, 0, tzinfo=UTC)
    _insert_run(db, "run-1", visible="vis-1", expires=(now - timedelta(seconds=1)).isoformat())
    monkeypatch.setattr(facade, "_visible_run_status", lambda vid: "running", raising=False)
    out = rec.reconcile_expired_runs(now=now)
    assert out == [{"run_id": "run-1", "status": "running", "diagnostic_code": "lease_renewed"}]
    row = db.execute("SELECT lease_expires_at FROM routine_runs WHERE run_id='run-1'").fetchone()
    assert row["lease_expires_at"] == (now + timedelta(seconds=300)).isoformat()


def test_reconcile_settles_from_terminal_visible(db, monkeypatch):
    now = datetime(2026, 12, 16, 8, 0, tzinfo=UTC)
    _insert_run(db, "run-1", visible="vis-1", expires=(now - timedelta(seconds=1)).isoformat())
    calls = []
    monkeypatch.setattr(facade, "_visible_run_status", lambda vid: "completed", raising=False)
    monkeypatch.setattr(facade, "_settle_from_visible", lambda row, **kw: calls.append(kw), raising=False)
    out = rec.reconcile_expired_runs(now=now)
    assert out == [{"run_id": "run-1", "status": "succeeded", "diagnostic_code": ""}]
    assert calls and calls[0]["visible"] == "completed"


def test_reconcile_requeues_an_expired_lease_without_binding(db):
    now = datetime(2026, 12, 16, 8, 0, tzinfo=UTC)
    _insert_run(db, "run-1", expires=(now - timedelta(seconds=1)).isoformat())
    out = rec.reconcile_expired_runs(now=now)
    assert out == [{"run_id": "run-1", "status": "queued", "diagnostic_code": "lease_expired"}]
    row = db.execute("SELECT status, lease_generation, lease_holder FROM routine_runs WHERE run_id='run-1'").fetchone()
    assert row["status"] == "queued"
    assert row["lease_generation"] == 2
    assert row["lease_holder"] is None


def test_reconcile_marks_an_open_tool_effect_outcome_unknown(db):
    now = datetime(2026, 12, 16, 8, 0, tzinfo=UTC)
    _insert_run(db, "run-1", expires=(now - timedelta(seconds=1)).isoformat())
    db.execute("INSERT INTO routine_tool_effects VALUES ('run-1','dispatching',NULL)")
    db.commit()
    out = rec.reconcile_expired_runs(now=now)
    # Uncertain effects stay parked with the original lease, preventing duplicate dispatch.
    assert out == [{"run_id": "run-1", "status": "running", "diagnostic_code": "tool_outcome_unknown"}]
    row = db.execute("SELECT status, diagnostic_code FROM routine_runs WHERE run_id='run-1'").fetchone()
    assert row["status"] == "running" and row["diagnostic_code"] == "tool_outcome_unknown"
    assert tuple(db.execute("SELECT lease_holder,lease_generation FROM routine_runs").fetchone()) == ("holder-1", 1)
    eff = db.execute("SELECT status FROM routine_tool_effects WHERE run_id='run-1'").fetchone()
    assert eff["status"] == "outcome_unknown"


def test_no_expired_leases_never_acquires_writer(db):
    now = datetime.now(UTC)
    _insert_run(db, "future", expires=(now + timedelta(seconds=60)).isoformat())
    trace = []
    db.set_trace_callback(trace.append)
    assert rec.reconcile_expired_runs(now=now) == []
    assert trace and all(sql.lstrip().startswith("SELECT") for sql in trace)
