"""The declared answer ends tool execution. Keep rejected proposals out of history."""
from __future__ import annotations


def declares_answer_safe(text: str) -> bool:
    """Keep the loop's existing fallback when the optional scanner is unavailable."""
    if not text:
        return False
    try:
        from core.services.answer_declaration import declares_answer
        return declares_answer(text)
    except Exception:  # As before, a scanner failure must not end a turn prematurely.
        return False


def without_rejected_calls(blocks: list[dict], rejected: set[tuple[str | None, str]]) -> list[dict]:
    """Filter only unexecuted proposals in the rejected round, preserving settled calls."""
    if not rejected:
        return blocks
    settled = {(b.get("round_key"), b.get("tool_use_id")) for b in blocks if b.get("type") == "tool_result"}
    hidden = rejected - settled
    return [b for b in blocks if b.get("type") != "tool_use" or (b.get("round_key"), b.get("id")) not in hidden]
