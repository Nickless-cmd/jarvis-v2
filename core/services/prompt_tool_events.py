"""Owner checks shared by the two prompt readers of tool completion events."""
from __future__ import annotations


def tool_event_matches_prompt(
    payload: object, *, owner_ids: tuple[str, ...], workspace: str,
) -> bool:
    """Require one owner and agreement of all supplied ownership evidence.

    Execution receipts carry owner/workspace. Older events may have only
    user_id. Neither a session id nor a workspace alone proves ownership.
    """
    if not workspace or not owner_ids or not isinstance(payload, dict):
        return False
    matched = False
    for key in ("owner", "user_id"):
        if key not in payload:
            continue
        value = payload[key]
        if not isinstance(value, str) or value.strip().casefold() in {"", "ukendt", "unknown"}:
            return False
        if value.strip() not in owner_ids:
            return False
        matched = True
    return matched and all(
        payload[key] == workspace for key in ("workspace", "workspace_name") if key in payload
    )
