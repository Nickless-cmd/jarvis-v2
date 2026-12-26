"""Read retained-memory support only when its run has one proven owner.

Retained rows have no owner column. The run id resolves through a visible run
or private brain record. Work ids are checked for consistency, never used as
an independent owner fallback.
"""
from __future__ import annotations


from core.services.run_owner_proof import _has_columns, proven_owner_runs_sql


def recent_owner_retained_records(user_id: str, *, limit: int = 5) -> list[dict[str, object]]:
    """Return this owner's newest retained records, excluding uncertain rows."""
    owner = str(user_id or "").strip()
    if not owner:
        return []

    from core.runtime.db import connect

    with connect() as conn:
        retained_columns = {
            "id", "record_id", "source", "run_id", "work_id", "retained_value",
            "retained_kind", "retention_scope", "retention_horizon", "confidence", "created_at",
        }
        if not _has_columns(conn, "private_retained_memory_records", retained_columns):
            return []
        proven_runs = proven_owner_runs_sql(conn)
        rows = conn.execute(
            f"""
            SELECT r.record_id, r.source, r.run_id, r.work_id,
                   r.retained_value, r.retained_kind, r.retention_scope,
                   r.retention_horizon, r.confidence, r.created_at
            FROM private_retained_memory_records AS r
            WHERE r.run_id IN ({proven_runs})
              AND (r.work_id = '' OR r.work_id = 'visible-work:' || r.run_id)
            ORDER BY r.id DESC LIMIT :limit
            """,
            {"owner": owner, "limit": max(1, min(int(limit), 5))},
        ).fetchall()
    return [dict(row) for row in rows]
