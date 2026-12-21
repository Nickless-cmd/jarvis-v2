"""Ventetilstand for en Routine-occurrence der endnu ikke må aktiveres.

Design: docs/superpowers/specs/2026-12-04-brugerrutiner-og-wakeups.md §4.
Tilstanden ligger ved siden af ``routine_runs.status`` (som forbliver
``queued``), så ``RunStatus`` er bagudkompatibel. Rækken bærer kun koder og
tidsstempler — aldrig privat indhold — og kræver derfor ingen kryptering.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from core.runtime import db_routines

def _writer_connection():
    """Dedicated writer connection so nested pooled reads never roll back
    BEGIN IMMEDIATE (same discipline as reconcile_expired_runs)."""
    from core.runtime.db_core import ClosingConnection, _make_connection
    return _make_connection(ClosingConnection)


ACTIVATION_STATES = frozenset({
    "waiting_owner", "waiting_mandate", "waiting_session",
    "waiting_presence", "waiting_configuration", "activation_claimed",
})
#: Vejledende: routeren prøver igen ved hvert tick, senest efter dette.
_RECHECK_SECONDS = 60


def record_activation(
    run_id: str, *, state: str, reason_code: str = "",
    execution_context: str = "", session_policy: str = "",
    now: datetime | None = None,
) -> None:
    """Upsert tilstanden. ``since`` flytter sig kun når tilstand/grund skifter."""
    if state not in ACTIVATION_STATES:
        raise ValueError(f"unknown activation state: {state!r}")
    moment = now or datetime.now(UTC)
    stamp = moment.isoformat()
    next_check = (
        "" if state == "activation_claimed"
        else (moment + timedelta(seconds=_RECHECK_SECONDS)).isoformat()
    )
    with _writer_connection() as conn:
        db_routines._ensure_tables(conn)
        conn.commit()
        conn.execute("BEGIN IMMEDIATE")
        try:
            conn.execute(
                "INSERT INTO routine_run_activations (run_id,state,reason_code,"
                "execution_context,session_policy,since,last_checked_at,next_check_at) "
                "VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(run_id) DO UPDATE SET "
                "since=CASE WHEN state=excluded.state AND reason_code=excluded.reason_code "
                "THEN since ELSE excluded.since END,"
                "state=excluded.state,reason_code=excluded.reason_code,"
                "execution_context=excluded.execution_context,"
                "session_policy=excluded.session_policy,"
                "last_checked_at=excluded.last_checked_at,"
                "next_check_at=excluded.next_check_at",
                (run_id, state, reason_code, execution_context, session_policy,
                 stamp, stamp, next_check),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise


def get_activation(run_id: str) -> dict[str, Any] | None:
    with db_routines.connect() as conn:
        db_routines._ensure_tables(conn)
        row = conn.execute(
            "SELECT * FROM routine_run_activations WHERE run_id=?", (run_id,),
        ).fetchone()
    return None if row is None else dict(row)


def clear_activation(run_id: str) -> None:
    with db_routines.connect() as conn:
        db_routines._ensure_tables(conn)
        conn.execute("DELETE FROM routine_run_activations WHERE run_id=?", (run_id,))


__all__ = [
    "ACTIVATION_STATES", "clear_activation", "get_activation", "record_activation",
]
