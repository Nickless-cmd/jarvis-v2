"""Read a user's mood only when the producing run proves its owner."""
from __future__ import annotations


from core.services.run_owner_proof import _has_columns, prompt_owner_predicate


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
        # Check both sources in the same statement, newest first. The proof
        # falls back to the full ledger when a run-id index is missing.
        owner_check = prompt_owner_predicate(conn)
        rows = conn.execute(
            f"""
            SELECT r.state_id, r.detected_mood, r.confidence,
                   r.evidence, r.user_message_preview,
                   r.response_adjustment, r.run_id, r.created_at
            FROM cognitive_user_emotional_states AS r
            WHERE {owner_check}
            ORDER BY r.created_at DESC, r.rowid DESC LIMIT :limit
            """,
            {"owner": owner, "limit": max(1, min(int(limit), 100))},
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
