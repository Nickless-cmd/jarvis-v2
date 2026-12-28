"""Park routine occurrences with uncertain tool effects; never settle them."""
from __future__ import annotations

import sqlite3
from datetime import UTC, datetime


def _writer():
    from core.runtime.db_core import ClosingConnection, _make_connection

    return _make_connection(ClosingConnection)


def has_uncertain_effects(conn, run_id: str) -> bool:
    try:
        row = conn.execute(
            "SELECT 1 FROM routine_tool_effects WHERE run_id=? "
            "AND status IN ('dispatching','outcome_unknown') LIMIT 1", (str(run_id),),
        ).fetchone()
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc).lower():
            return False
        raise
    return row is not None


def park_uncertain_effects(conn, run_id: str, *, now: str | None = None) -> bool:
    """Caller owns the writer TX. True when uncertain effects exist (run diagnosed, not settled)."""
    if not str(run_id or "").strip() or not has_uncertain_effects(conn, run_id):
        return False
    stamp = now or datetime.now(UTC).isoformat()
    changed = conn.execute(
        "UPDATE routine_tool_effects SET status='outcome_unknown',finished_at=COALESCE(finished_at,?) "
        "WHERE run_id=? AND status='dispatching'", (stamp, run_id),
    )
    # A periodic check of the same evidence is not progress. Still refresh
    # when another dispatch has become uncertain since the previous check.
    conn.execute(
        "UPDATE routine_runs SET diagnostic_code='tool_outcome_unknown',updated_at=? "
        "WHERE run_id=? AND status='running' "
        "AND (? OR diagnostic_code IS NOT 'tool_outcome_unknown')",
        (stamp, run_id, changed.rowcount > 0),
    )
    return True


def is_parked_diagnostic(code: str) -> bool:
    """True when a routine_runs diagnostic indicates an already-parked occurrence."""
    val = str(code or "").strip()
    return val in {"tool_outcome_unknown", "ambiguous_visible_run"} or val.startswith(
        ("routine_fence_", "routine_binding_", "routine_membership_")
    )


def park_routine_run_for_visible(visible_run_id: str, reason: str) -> bool:
    vrun = str(visible_run_id or "").strip()
    if not vrun:
        return False
    with _writer() as conn:
        changed = conn.execute(
            "UPDATE routine_runs SET diagnostic_code=?,updated_at=? WHERE visible_run_id=? "
            "AND status='running' AND lease_holder LIKE 'inbox:%'",
            (str(reason)[:80], datetime.now(UTC).isoformat(), vrun),
        )
        return changed.rowcount == 1


def park_visible_run_interrupted(visible_run_id: str) -> bool:
    """Mark an existing running visible_runs row interrupted so reconcile never renews forever."""
    vrun = str(visible_run_id or "").strip()
    if not vrun:
        return False
    try:
        with _writer() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                changed = conn.execute(
                    "UPDATE visible_runs SET status='interrupted',finished_at=? "
                    "WHERE run_id=? AND status='running'",
                    (datetime.now(UTC).isoformat(), vrun),
                )
                conn.commit()
                return changed.rowcount == 1
            except Exception:
                conn.rollback()
                raise
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc).lower():
            return False
        raise


def record_unledgered_effect_unknown(
    *, run_id: str, call_id: str, tool_name: str, owner_user_id: str,
    lease_generation: int, now: datetime | None = None,
) -> bool:
    from core.runtime import db_routines as _facade

    stamp = (now or datetime.now(UTC)).isoformat()
    sealed = _facade.seal(owner_user_id, tool_name.encode("utf-8"))
    with _writer() as conn:
        _facade._ensure_tables(conn)
        changed = conn.execute(
            "INSERT OR IGNORE INTO routine_tool_effects "
            "(effect_id,run_id,call_id,tool_name_enc,lease_generation,status,started_at,finished_at) "
            "VALUES (?,?,?,?,?,'outcome_unknown',?,?)",
            (_facade._id("effect"), run_id, call_id, sealed, int(lease_generation), stamp, stamp),
        )
        return changed.rowcount == 1
