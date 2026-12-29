"""Automatic settlement of routine occurrences parked in needs_reconcile.

A parked occurrence fences its whole session (claim_item denies with
`session_claimed`) until someone reconciles it by hand. Once the admitted
routine run has reached a terminal status the outcome is durable, so the
reconciler closes the occurrence with that same outcome instead of leaving
every later occurrence in the session blocked.
"""
from __future__ import annotations

import pytest


def _seed(conn, *, run_status: str, admission_state: str = "needs_reconcile") -> None:
    from core.runtime import db_inbox

    db_inbox._skema_klar = False
    db_inbox._ensure_skema(conn)
    stamp = "2026-12-29T10:00:00+00:00"
    conn.execute(
        "INSERT INTO routine_runs (run_id, routine_id, owner_user_id, access_scope, "
        "idempotency_key, routine_version, definition_snapshot_enc, execution_context_enc, "
        "status, trigger_source, created_at, updated_at, visible_run_id, session_id) "
        "VALUES ('run-1','r1','u1','user_private','idem-1',1,x'00',x'00',?,'schedule',"
        "?,?,'vis-1','sess-1')",
        (run_status, stamp, stamp),
    )
    conn.execute(
        "INSERT INTO inbox_items (bruger_id, kildetype, kilde_id, created_at, status, "
        "origin, admission_state, admission_reason, admitted_run_id, source_accepted_ack, "
        "source_terminal_ack, session_id, permission_session, task_id) "
        "VALUES ('u1','routine','kid-1',?,'aaben','routine',?,"
        "'routine_effect_outcome_unknown','vis-1',1,0,'sess-1','sess-1','run-1')",
        (stamp, admission_state),
    )


def _post(conn):
    return conn.execute(
        "SELECT admission_state, status, afgjort_grund, source_terminal_ack, "
        "source_callback_error FROM inbox_items WHERE kilde_id='kid-1'"
    ).fetchone()


def test_routine_reconciler_public_api():
    from core.services.routine_reconciler import RoutineReconciler

    assert callable(RoutineReconciler.reconcile_once)
    assert callable(RoutineReconciler.sweep_retention)


@pytest.mark.parametrize(
    ("run_status", "grund", "status"),
    [("succeeded", "completed", "done"), ("failed", "failed", "fejlet"),
     ("cancelled", "cancelled", "drop")],
)
def test_terminal_run_settles_parked_occurrence(isolated_runtime, run_status, grund, status):
    from core.runtime import db_core, db_routine_inbox

    with db_core.connect() as conn:
        db_routine_inbox._writer_connection  # noqa: B018 - import side-effect check
        from core.runtime.db_routines import _ensure_tables

        _ensure_tables(conn)
        _seed(conn, run_status=run_status)
        conn.commit()

    settled = db_routine_inbox.settle_terminal_needs_reconcile()

    assert [s["grund"] for s in settled] == [grund], settled
    with db_core.connect() as conn:
        row = _post(conn)
    assert row["admission_state"] == "terminal"
    assert row["status"] == status
    assert row["afgjort_grund"] == grund
    assert int(row["source_terminal_ack"]) == 1
    assert row["source_callback_error"] == ""


def test_running_run_keeps_occurrence_fenced(isolated_runtime):
    from core.runtime import db_core, db_routine_inbox
    from core.runtime.db_routines import _ensure_tables

    with db_core.connect() as conn:
        _ensure_tables(conn)
        _seed(conn, run_status="running")
        conn.commit()

    assert db_routine_inbox.settle_terminal_needs_reconcile() == []
    with db_core.connect() as conn:
        assert _post(conn)["admission_state"] == "needs_reconcile"


def test_reconcile_once_runs_the_cleanup(isolated_runtime, monkeypatch):
    from core.runtime import db_core, db_routines
    from core.runtime.db_routines import _ensure_tables
    from core.services.routine_reconciler import RoutineReconciler

    with db_core.connect() as conn:
        _ensure_tables(conn)
        _seed(conn, run_status="succeeded")
        conn.commit()

    monkeypatch.setattr(db_routines, "reconcile_expired_runs", lambda *, now: [])
    RoutineReconciler(repository=object()).reconcile_once()

    with db_core.connect() as conn:
        assert _post(conn)["admission_state"] == "terminal"


def _seed_wake(conn, *, run_status: str = "interrupted") -> None:
    from core.runtime import db_inbox

    db_inbox._skema_klar = False
    db_inbox._ensure_skema(conn)
    stamp = "2026-12-29T10:00:00+00:00"
    conn.execute(
        "INSERT INTO visible_runs (run_id, lane, provider, model, status, started_at, "
        "finished_at, user_id, session_id) "
        "VALUES ('vis-w1','primary','deepseek','m',?,?,?,'u1','sess-1')",
        (run_status, stamp, stamp if run_status != "running" else ""),
    )
    conn.execute(
        "INSERT INTO inbox_items (bruger_id, kildetype, kilde_id, created_at, status, "
        "origin, admission_state, admission_reason, admitted_run_id, source_accepted_ack, "
        "source_terminal_ack, session_id, permission_session, claim_token, claim_epoch, "
        "binding_version) VALUES ('u1','vaekning','kid-w1',?,'aaben','self_wakeup',"
        "'needs_reconcile','visible_interrupted','vis-w1',1,0,'sess-1','sess-1','tok-1',1,1)",
        (stamp,),
    )


def test_interrupted_self_wakeup_settles_when_run_is_terminal(isolated_runtime):
    from core.runtime import db_core, db_routine_inbox

    with db_core.connect() as conn:
        _seed_wake(conn)
        conn.commit()

    settled = db_routine_inbox.settle_terminal_needs_reconcile()

    assert [s["grund"] for s in settled] == ["interrupted"], settled
    with db_core.connect() as conn:
        row = conn.execute(
            "SELECT admission_state, status, afgjort_grund FROM inbox_items "
            "WHERE kilde_id='kid-w1'").fetchone()
    assert row["admission_state"] == "terminal"
    assert row["status"] == "drop"
    assert row["afgjort_grund"] == "interrupted"


def test_running_self_wakeup_stays_fenced(isolated_runtime):
    from core.runtime import db_core, db_routine_inbox

    with db_core.connect() as conn:
        _seed_wake(conn, run_status="running")
        conn.commit()

    assert db_routine_inbox.settle_terminal_needs_reconcile() == []
    with db_core.connect() as conn:
        assert conn.execute(
            "SELECT admission_state FROM inbox_items WHERE kilde_id='kid-w1'"
        ).fetchone()["admission_state"] == "needs_reconcile"
