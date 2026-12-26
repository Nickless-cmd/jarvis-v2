"""Read private growth support only when its run proves one owner."""
from __future__ import annotations

from core.services.run_owner_proof import _has_columns, proven_owner_runs_sql


def recent_owner_growth_notes(user_id: str, *, limit: int = 5) -> list[dict[str, object]]:
    """Return this owner's newest growth notes, omitting uncertain run/work links."""
    owner = str(user_id or "").strip()
    if not owner:
        return []

    from core.runtime.db import connect

    with connect() as conn:
        columns = {
            "id", "record_id", "source", "run_id", "work_id", "learning_kind",
            "lesson", "mistake_signal", "helpful_signal", "identity_signal",
            "confidence", "created_at",
        }
        if not _has_columns(conn, "private_growth_notes", columns):
            return []
        proven_runs = proven_owner_runs_sql(conn)
        rows = conn.execute(
            f"""
            SELECT record_id, source, run_id, work_id, learning_kind, lesson,
                   mistake_signal, helpful_signal, identity_signal, confidence,
                   created_at
            FROM private_growth_notes
            WHERE run_id IN ({proven_runs})
              AND (work_id = '' OR work_id = 'visible-work:' || run_id)
            ORDER BY id DESC LIMIT :limit
            """,
            {"owner": owner, "limit": max(1, min(int(limit), 5))},
        ).fetchall()
    return [dict(row) for row in rows]
