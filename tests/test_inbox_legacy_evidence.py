"""Historical source diagnostics may only narrow the review."""
import sqlite3

import pytest

from core.services.inbox_closure_plan import assess_row


@pytest.fixture
def db():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE agent_worktrees (assignment_id,worktree_id,owner_user_id,status,decision,decided_at);
        CREATE TABLE scheduled_tasks (task_id,owner_id,scheduled_for_user_id,session_id,
            occurrence_id,status,accepted_run_id,terminal_outcome,terminal_at);
        CREATE TABLE visible_runs (run_id,user_id,session_id,status);
    """)
    yield conn
    conn.close()


def review(db, kind, expected):
    row = dict(id=1, bruger_id="owner", session_id="s", status="aaben", kildetype=kind,
               kilde_id="referat-a" if kind == "digest" else "a", oprettende_run_id="a",
               source_terminal_ack=1, leveret_at="sent", vist_at="viewed")
    before = db.total_changes
    result = assess_row(db, row)
    assert db.total_changes == before
    assert result["disposition"] == "review"
    assert result["target_status"] is None
    assert result["reason_code"] == expected
    return result["source_revision"]


def test_worktree_requires_exact_decision(db):
    review(db, "worktree_decision", "worktree_decision_source_missing")
    db.execute("INSERT INTO agent_worktrees VALUES ('a','w','owner','retained','','')")
    initial = review(db, "worktree_decision", "worktree_decision_pending")
    db.execute("UPDATE agent_worktrees SET status='archived'")
    review(db, "worktree_decision", "worktree_decision_unverified")
    db.execute("UPDATE agent_worktrees SET decision='kept',decided_at='2026-12-27'")
    assert initial != review(db, "worktree_decision", "worktree_decision_requires_receipt")
    db.execute("UPDATE agent_worktrees SET owner_user_id='other'")
    review(db, "worktree_decision", "worktree_scope_unverified")
    db.execute("INSERT INTO agent_worktrees SELECT * FROM agent_worktrees")
    review(db, "worktree_decision", "worktree_decision_source_ambiguous")


def test_scheduled_firing_does_not_finish_treatment(db):
    db.execute("INSERT INTO scheduled_tasks VALUES ('a','',NULL,'s','','fired','','','')")
    review(db, "scheduled", "scheduled_owner_unverified")
    db.execute("UPDATE scheduled_tasks SET owner_id='owner'")
    review(db, "scheduled", "scheduled_occurrence_unverified")
    db.execute("UPDATE scheduled_tasks SET occurrence_id='event'")
    review(db, "scheduled", "scheduled_treatment_unverified")
    db.execute("UPDATE scheduled_tasks SET accepted_run_id='r',terminal_outcome='ok',terminal_at='now'")
    review(db, "scheduled", "scheduled_receipt_required")
    db.execute("UPDATE scheduled_tasks SET scheduled_for_user_id='other'")
    review(db, "scheduled", "scheduled_owner_unverified")


def test_digest_requires_matching_run_owner_session_and_treatment(db):
    db.execute("INSERT INTO visible_runs VALUES ('a','other','s','completed')")
    review(db, "digest", "digest_owner_unverified")
    db.execute("UPDATE visible_runs SET user_id='owner',session_id='other'")
    review(db, "digest", "digest_home_unverified")
    db.execute("UPDATE visible_runs SET session_id='s',status='cancelled'")
    review(db, "digest", "digest_run_not_completed")
    db.execute("UPDATE visible_runs SET status='completed'")
    review(db, "digest", "digest_treatment_unverified")


@pytest.mark.parametrize("kind", ["digest", "scheduled", "worktree_decision"])
def test_missing_source_schema_is_unavailable(kind):
    db = sqlite3.connect(":memory:")
    result = assess_row(db, dict(id=1, status="aaben", kildetype=kind, oprettende_run_id="a",
                                 kilde_id="referat-a" if kind == "digest" else "a"))
    assert result["disposition"] == "unavailable"
    assert result["target_status"] is None
    db.close()
