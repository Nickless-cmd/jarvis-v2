"""Read retained-memory support only when its run has one proven owner.

Retained rows have no owner column. The run id resolves through a visible run
or private brain record. Work ids are checked for consistency, never used as
an independent owner fallback.
"""
from __future__ import annotations


def _has_columns(conn, table: str, required: set[str]) -> bool:
    columns = {str(row[1]) for row in conn.execute(f"PRAGMA table_info({table})")}
    return required <= columns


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
        owner_links = []
        if _has_columns(conn, "visible_runs", {"run_id", "user_id"}):
            owner_links.append(
                "SELECT run_id AS linked_run_id, COALESCE(TRIM(user_id), '') AS owner_id "
                "FROM visible_runs WHERE run_id != ''"
            )
        if _has_columns(conn, "private_brain_records", {"run_id", "user_id"}):
            owner_links.append(
                "SELECT run_id AS linked_run_id, COALESCE(TRIM(user_id), '') AS owner_id "
                "FROM private_brain_records WHERE run_id != ''"
            )
        if not owner_links:
            return []
        links = " UNION ALL ".join(owner_links)
        rows = conn.execute(
            f"""
            WITH owner_links AS ({links})
            SELECT r.record_id, r.source, r.run_id, r.work_id,
                   r.retained_value, r.retained_kind, r.retention_scope,
                   r.retention_horizon, r.confidence, r.created_at
            FROM private_retained_memory_records AS r
            WHERE r.run_id != ''
              AND (r.work_id = '' OR r.work_id = 'visible-work:' || r.run_id)
              AND EXISTS (
                SELECT COUNT(*) FROM owner_links AS link
                WHERE link.linked_run_id = r.run_id
                HAVING COUNT(DISTINCT link.owner_id) = 1
                   AND MIN(link.owner_id) = ?
              )
            ORDER BY r.id DESC LIMIT ?
            """,
            (owner, max(1, min(int(limit), 5))),
        ).fetchall()
    return [dict(row) for row in rows]
