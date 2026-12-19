"""Durable routine delivery and lease transitions."""
from __future__ import annotations

from typing import Any
from core.runtime import db_routines as _facade

def create_delivery(
    *, run_id: str, channel: str, payload: bytes | None = None,
) -> dict[str, Any]:
    with _facade.connect() as conn:
        _facade._ensure_tables(conn)
        existing = conn.execute(
            "SELECT * FROM routine_deliveries WHERE run_id=? AND channel=?", (run_id, channel),
        ).fetchone()
        if existing is not None:
            return dict(existing)
        run = conn.execute("SELECT owner_user_id FROM routine_runs WHERE run_id=?", (run_id,)).fetchone()
        if run is None:
            raise KeyError(run_id)
        owner = str(run["owner_user_id"])
        delivery_id = _facade._id("delivery")
        now = _facade._now()
        conn.execute(
            "INSERT INTO routine_deliveries (delivery_id,run_id,owner_user_id,channel,status,"
            "payload_enc,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?)",
            (delivery_id, run_id, owner, channel, "pending",
             _facade.seal(owner, payload) if payload is not None else None, now, now),
        )
        return dict(conn.execute(
            "SELECT * FROM routine_deliveries WHERE delivery_id=?", (delivery_id,),
        ).fetchone())


def claim_delivery_for_run(run_id: str, *, holder: str) -> dict[str, Any] | None:
    holder = str(holder or "").strip()
    if not holder:
        raise ValueError("holder is required")
    with _facade.connect() as conn:
        _facade._ensure_tables(conn)
        conn.commit()
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute(
                "SELECT * FROM routine_deliveries WHERE run_id=? ORDER BY created_at LIMIT 1",
                (run_id,),
            ).fetchone()
            if row is None:
                conn.rollback()
                return None
            if row["status"] == "claimed" and row["lease_holder"] == holder:
                conn.commit()
                return dict(row)
            due = not row["next_attempt_at"] or str(row["next_attempt_at"]) <= _facade._now()
            if row["status"] not in {"pending", "retry"} or not due:
                conn.rollback()
                return None
            now = _facade._now()
            changed = conn.execute(
                "UPDATE routine_deliveries SET status='claimed',lease_holder=?,"
                "lease_generation=lease_generation+1,updated_at=? WHERE delivery_id=? "
                "AND status IN ('pending','retry')",
                (holder, now, row["delivery_id"]),
            )
            if changed.rowcount != 1:
                conn.rollback()
                return None
            claimed = conn.execute(
                "SELECT * FROM routine_deliveries WHERE delivery_id=?", (row["delivery_id"],),
            ).fetchone()
            conn.commit()
            return dict(claimed)
        except Exception:
            conn.rollback()
            raise


def claim_next_delivery(*, holder: str) -> dict[str, Any] | None:
    """Claim the oldest due outbox item across all Routine runs.

    The run worker and delivery worker are intentionally separate: retrying a
    delivery must never execute the Routine again.  This selector only sees
    durable outbox state and uses the same lease transition as the per-run
    claim path.
    """
    holder = str(holder or "").strip()
    if not holder:
        raise ValueError("holder is required")
    with _facade.connect() as conn:
        _facade._ensure_tables(conn)
        row = conn.execute(
            "SELECT run_id FROM routine_deliveries "
            "WHERE status IN ('pending','retry') "
            "AND (next_attempt_at IS NULL OR next_attempt_at='' OR next_attempt_at<=?) "
            "ORDER BY created_at,delivery_id LIMIT 1",
            (_facade._now(),),
        ).fetchone()
    if row is None:
        return None
    return _facade.claim_delivery_for_run(str(row["run_id"]), holder=holder)


def settle_delivery(
    delivery_id: str, *, holder: str, outcome: str,
    next_attempt_at: str | None = None, receipt: bytes | None = None,
) -> dict[str, Any]:
    if outcome not in {"delivered", "retry", "failed"}:
        raise ValueError("invalid delivery outcome")
    with _facade.connect() as conn:
        _facade._ensure_tables(conn)
        conn.commit()
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute(
                "SELECT * FROM routine_deliveries WHERE delivery_id=?", (delivery_id,),
            ).fetchone()
            if row is None:
                raise KeyError(delivery_id)
            if row["status"] != "claimed" or str(row["lease_holder"] or "") != holder:
                raise ValueError("stale delivery lease")
            receipt_enc = row["receipt_enc"]
            if receipt is not None:
                receipt_enc = _facade.seal(str(row["owner_user_id"]), receipt)
            retry_count = int(row["retry_count"]) + (1 if outcome == "retry" else 0)
            conn.execute(
                "UPDATE routine_deliveries SET status=?,receipt_enc=?,retry_count=?,"
                "next_attempt_at=?,lease_holder=NULL,updated_at=? WHERE delivery_id=?",
                (outcome, receipt_enc, retry_count,
                 next_attempt_at if outcome == "retry" else None, _facade._now(), delivery_id),
            )
            updated = conn.execute(
                "SELECT * FROM routine_deliveries WHERE delivery_id=?", (delivery_id,),
            ).fetchone()
            conn.commit()
            return dict(updated)
        except Exception:
            conn.rollback()
            raise

