"""Read a user's mood only when the producing run proves its owner."""
from __future__ import annotations


def _has_columns(conn, table: str, required: set[str]) -> bool:
    columns = {str(row[1]) for row in conn.execute(f"PRAGMA table_info({table})")}
    return required <= columns


def recent_owner_mood_states(user_id: str, *, limit: int = 20) -> list[dict[str, object]]:
    """Return recent proven moods for one owner, newest first."""
    owner = str(user_id or "").strip()
    if not owner:
        return []

    from core.runtime.db import connect

    with connect() as conn:
        mood_columns = {
            "state_id", "detected_mood", "confidence", "evidence",
            "user_message_preview", "response_adjustment", "run_id", "created_at",
        }
        if not _has_columns(conn, "cognitive_user_emotional_states", mood_columns):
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
            ORDER BY mood.created_at DESC, mood.rowid DESC LIMIT ?
            """,
            (owner, max(1, min(int(limit), 100))),
        ).fetchall()
    result = [dict(row) for row in rows]
    for mood in result:
        mood["confidence"] = float(mood["confidence"])
    return result


def latest_owner_mood_state(user_id: str) -> dict[str, object] | None:
    """Return the latest proven mood for this owner; omit uncertain runs."""
    moods = recent_owner_mood_states(user_id, limit=1)
    return moods[0] if moods else None


def current_prompt_mood_states(*, limit: int = 20) -> list[dict[str, object]]:
    """Return only moods proven for the current prompt principal."""
    from core.identity.workspace_context import current_user_id

    return recent_owner_mood_states(str(current_user_id() or ""), limit=limit)


def current_prompt_mood_state() -> dict[str, object] | None:
    """Return the current prompt principal's latest proven mood."""
    moods = current_prompt_mood_states(limit=1)
    return moods[0] if moods else None
