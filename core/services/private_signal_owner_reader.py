"""Owner-bound private inner and temporal signals for visible prompts."""
from __future__ import annotations

from core.services.run_owner_proof import _has_columns, proven_owner_runs_sql


def recent_owner_inner_notes(user_id: str, *, limit: int = 5) -> list[dict[str, object]]:
    """Return this owner's inner notes only for proven, consistent runs."""
    owner = str(user_id or "").strip()
    if not owner:
        return []
    from core.runtime.db import connect

    with connect() as conn:
        columns = {
            "id", "note_id", "source", "run_id", "work_id", "status",
            "note_kind", "focus", "uncertainty", "identity_alignment",
            "work_signal", "private_summary", "created_at",
        }
        if not _has_columns(conn, "private_inner_notes", columns):
            return []
        proven_runs = proven_owner_runs_sql(conn)
        rows = conn.execute(
            f"""
            SELECT note_id, source, run_id, work_id, status, note_kind, focus,
                   uncertainty, identity_alignment, work_signal, private_summary,
                   created_at
            FROM private_inner_notes
            WHERE run_id IN ({proven_runs})
              AND (work_id = '' OR work_id = 'visible-work:' || run_id)
            ORDER BY id DESC LIMIT :limit
            """,
            {"owner": owner, "limit": max(1, min(int(limit), 5))},
        ).fetchall()
    return [dict(row) for row in rows]


def latest_owner_temporal_signal(user_id: str) -> dict[str, object] | None:
    """Return this owner's latest temporal signal, or none if ownership is uncertain."""
    owner = str(user_id or "").strip()
    if not owner:
        return None
    from core.runtime.db import connect

    with connect() as conn:
        columns = {
            "id", "signal_id", "source", "run_id", "work_id", "rhythm_state",
            "rhythm_window", "promotion_target", "promotion_action",
            "promotion_confidence", "created_at",
        }
        if not _has_columns(conn, "private_temporal_promotion_signals", columns):
            return None
        proven_runs = proven_owner_runs_sql(conn)
        row = conn.execute(
            f"""
            SELECT signal_id, source, run_id, work_id, rhythm_state,
                   rhythm_window, promotion_target, promotion_action,
                   promotion_confidence, created_at
            FROM private_temporal_promotion_signals
            WHERE run_id IN ({proven_runs})
              AND (work_id = '' OR work_id = 'visible-work:' || run_id)
            ORDER BY id DESC LIMIT 1
            """,
            {"owner": owner},
        ).fetchone()
    return dict(row) if row is not None else None
