"""Routine execution health counters."""
from __future__ import annotations
from core.runtime import db_routines as _facade

def update_execution_failure_count(routine_id: str, *, success: bool) -> int:
    with _facade.connect() as conn:
        _facade._ensure_tables(conn)
        if success:
            conn.execute(
                "UPDATE routines SET consecutive_failures=0,updated_at=? WHERE routine_id=?",
                (_facade._now(), routine_id),
            )
        else:
            conn.execute(
                "UPDATE routines SET consecutive_failures=consecutive_failures+1,updated_at=? "
                "WHERE routine_id=?", (_facade._now(), routine_id),
            )
        row = conn.execute(
            "SELECT consecutive_failures FROM routines WHERE routine_id=?", (routine_id,),
        ).fetchone()
    if row is None:
        raise KeyError(routine_id)
    return int(row[0])


def get_execution_failure_count(routine_id: str) -> int:
    with _facade.connect() as conn:
        _facade._ensure_tables(conn)
        row = conn.execute(
            "SELECT consecutive_failures FROM routines WHERE routine_id=?", (routine_id,),
        ).fetchone()
    if row is None:
        raise KeyError(routine_id)
    return int(row[0])

