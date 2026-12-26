"""Read a user's mood only when the producing run proves its owner."""
from __future__ import annotations


def _has_columns(conn, table: str, required: set[str]) -> bool:
    columns = {str(row[1]) for row in conn.execute(f"PRAGMA table_info({table})")}
    return required <= columns


def latest_owner_mood_state(user_id: str) -> dict[str, object] | None:
    """Return the latest proven mood for this owner; omit uncertain runs."""
    owner = str(user_id or "").strip()
    if not owner:
        return None

    from core.runtime.db import connect

    with connect() as conn:
        mood_columns = {
            "state_id", "detected_mood", "confidence", "evidence",
            "user_message_preview", "response_adjustment", "run_id", "created_at",
        }
        if not _has_columns(conn, "cognitive_user_emotional_states", mood_columns):
            return None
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
            return None
        links = " UNION ALL ".join(owner_links)
        row = conn.execute(
            f"""
            WITH owner_links AS ({links})
            SELECT mood.state_id, mood.detected_mood, mood.confidence,
                   mood.evidence, mood.user_message_preview,
                   mood.response_adjustment, mood.run_id, mood.created_at
            FROM cognitive_user_emotional_states AS mood
            WHERE mood.run_id != ''
              AND EXISTS (
                SELECT COUNT(*) FROM owner_links AS link
                WHERE link.linked_run_id = mood.run_id
                HAVING COUNT(DISTINCT link.owner_id) = 1
                   AND MIN(link.owner_id) = ?
              )
            ORDER BY mood.created_at DESC, mood.rowid DESC LIMIT 1
            """,
            (owner,),
        ).fetchone()
    if row is None:
        return None
    result = dict(row)
    result["confidence"] = float(result["confidence"])
    return result
