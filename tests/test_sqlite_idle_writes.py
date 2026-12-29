"""Contention probes use real SQLite and isolated owners, never the active database."""
from contextlib import contextmanager
import sqlite3

import pytest


@contextmanager
def _busy():
    from core.runtime import db_core

    conn = db_core.connect()
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    observed = []
    other = sqlite3.connect(db_core.DB_PATH, timeout=0.1)
    other.execute("BEGIN IMMEDIATE")
    old_timeout = conn.execute("PRAGMA busy_timeout").fetchone()[0]
    conn.execute("PRAGMA busy_timeout = 10")
    conn.set_trace_callback(observed.append)
    try:
        yield
    finally:
        conn.set_trace_callback(None)
        conn.execute(f"PRAGMA busy_timeout = {old_timeout}")
        other.rollback()
        other.close()
    assert observed
    assert not [s for s in observed if s.strip().upper().startswith(
        ("UPDATE", "INSERT", "REPLACE", "DELETE", "BEGIN IMMEDIATE"))]


def test_empty_and_expired_browser_poll_works_during_writer(isolated_runtime, monkeypatch):
    from core.runtime import db_devices as dd

    dd._sikr(dd.connect())
    with _busy():
        assert dd.ventende_browser_anmodninger("a") == []
    old = dd.opret_browser_anmodning("a", "web-1", ttl_seconds=60)
    valid = dd.opret_browser_anmodning("a", "web-2", ttl_seconds=600)
    dd.opret_browser_anmodning("b", "web-3", ttl_seconds=600)
    with monkeypatch.context() as m:
        m.setattr(dd.time, "time", lambda: old["udloeber"] + 1)
        with _busy():
            assert [r["id"] for r in dd.ventende_browser_anmodninger("a")] == [valid["id"]]
            assert dd.browser_anmodning(old["id"], "a")["status"] == "expired"
        assert dd.afgoer_browser_anmodning(old["id"], "a", godkend=True)["status"] == "expired"
        dd.opret_browser_anmodning("a", "web-4")
        assert dd.connect().execute("SELECT status FROM enheds_anmodninger WHERE id=?",
                                    (old["id"],)).fetchone()[0] == "expired"


def test_existing_chat_preferences_need_no_write(isolated_runtime):
    from core.services import chat_flow_preferences as prefs

    prefs.set_chat_flow_state("a", preference="calm")
    with _busy():
        assert prefs.get_chat_flow_state("a")["preference"] == "calm"
    with pytest.raises(prefs.ChatFlowIdentityError):
        prefs.get_chat_flow_state(" ")


def test_idle_signal_sweeps_need_no_writer(isolated_runtime):
    from types import SimpleNamespace
    from core.runtime import db_core
    from core.services import signal_tracking_framework as signals

    with db_core.connect() as conn:
        conn.execute("CREATE TABLE runtime_idle_probe (signal_id,signal_type,summary,status,"
                     "status_reason,created_at,updated_at)")
        conn.execute("INSERT INTO runtime_idle_probe(status,created_at) VALUES ('active','2099-01-01')")
    spec = SimpleNamespace(refreshable_statuses=["active"], stale_payload_extra=[],
                           stale_status_name="stale", stale_status_reason="old",
                           stale_sweep_batch=5, publish_stale=False, name="probe")
    with _busy():
        assert signals._sweep_older_than(spec, "runtime_idle_probe", 5) == 0
        assert signals.sweep_stale_rows(table="runtime_idle_probe", statuses=("active",),
                                        stale_after_days=5, batch=10) == 0
    with db_core.connect() as conn:
        conn.execute("UPDATE runtime_idle_probe SET created_at='2001-01-01'")
    assert signals._sweep_older_than(spec, "runtime_idle_probe", 5) == 1


@pytest.mark.parametrize("final_status", ["drop", "done"])
def test_worktree_tick_only_mutates_changed_rows(isolated_runtime, monkeypatch, final_status):
    from core.runtime import db_inbox
    from core.services import agent_contract_service as service, agent_worktrees, inbox_state

    monkeypatch.setattr(db_inbox, "_skema_klar", False)
    work = dict(owner_user_id="local", assignment_id="test-a", branch="topic", age_days=1.1)
    monkeypatch.setattr(agent_worktrees, "pending_decisions", lambda: [work])
    events = []
    monkeypatch.setattr(inbox_state, "_spor", lambda kind, payload: events.append(kind))
    key = dict(bruger_id="local", kilde_id="test-a")
    tick = service._surface_worktree_decisions
    assert tick()["oprettet"] == 1
    assert events.count("inbox.registreret") == 1
    with _busy():
        assert tick() == {"oprettet": 0, "lukket": 0, "fejl": 0}
    work["branch"] = "new-topic"
    assert tick()["fejl"] == 0
    assert "new-topic" in db_inbox.hent(**key)["beskrivelse"]
    assert events.count("inbox.registreret") == 1
    db_inbox.afgoer(**key, ny_status=final_status, grund="owner")
    with _busy():
        assert tick() == {"oprettet": 0, "lukket": 0, "fejl": 0}
    assert db_inbox.hent(**key)["status"] == final_status


def test_presence_pings_read_only_until_due(isolated_runtime):
    from datetime import UTC, datetime, timedelta
    from core.services.proactive_presence import note_foreground_presence, connect, _last_seen

    now = datetime.now(UTC)
    note_foreground_presence("p", now=now)
    with _busy():
        note_foreground_presence("p", now=now + timedelta(seconds=59))
    note_foreground_presence("p", now=now + timedelta(seconds=60))
    with connect() as conn:
        assert _last_seen(conn, "user:p") == now + timedelta(minutes=1)


def test_payload_status_uses_partial_index_and_skips_identical_status(isolated_runtime):
    from core.runtime.db_cheap_lane_control import record_redacted_payload, connect
    from core.runtime.db_cheap_provider import record_cheap_provider_invocation

    record_cheap_provider_invocation(provider="local", model="test", status="completed",
                                     invocation_id="sample", payload_status="captured")
    with connect() as conn:
        conn.execute("CREATE TEMP TABLE touches(id TEXT)")
        conn.execute("""CREATE TEMP TRIGGER observe_status AFTER UPDATE OF payload_status
                        ON cheap_provider_invocations BEGIN
                          INSERT INTO touches VALUES (NEW.invocation_id);
                        END""")
        traced = []
        conn.set_trace_callback(traced.append)
        try:
            for status in ("captured", "redaction_failed"):
                record_redacted_payload(invocation_id="sample", prompt=None, response=None,
                                        status=status, expires_at="2030-01-01")
        finally:
            conn.set_trace_callback(None)
        update = next(s for s in traced if s.startswith("UPDATE cheap_provider_invocations SET payload_status"))
        assert "idx_cheap_invocation_public_id" in conn.execute("EXPLAIN QUERY PLAN " + update).fetchone()[3]
        assert [r[0] for r in conn.execute("SELECT id FROM touches")] == ["sample"]


def test_idle_inbox_expiry_does_not_reserve_writer(isolated_runtime, monkeypatch):
    from core.runtime import db_inbox

    monkeypatch.setattr(db_inbox, "_skema_klar", False)
    db_inbox.opret_eller_hent(bruger_id="local", kildetype="digest", kilde_id="d")
    with _busy():
        assert db_inbox.fej_udloebne()["fejet"] == 0
        assert db_inbox.luk_forældede_informerende()["opryddet"] == 0
