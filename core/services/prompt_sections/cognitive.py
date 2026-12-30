"""Cognitive and self-state producers for the visible prompt."""
from __future__ import annotations


def _safe_build_cognitive_state_for_prompt(
    *, compact: bool, session_id: str | None = None, fresh: bool = False,
) -> str | None:
    try:
        from core.services.cognitive_state_assembly import (
            build_cognitive_state_for_prompt,
        )
        # The builder already keys its cache by owner and invalidation epoch.
        # A second stale-while-revalidate layer could bypass a deletion.
        return build_cognitive_state_for_prompt(compact=compact, force=fresh)
    except Exception:  # Do not replace unavailable owner state with a foreign snapshot.
        return None


def _safe_build_self_state_block() -> str | None:
    try:
        from core.services.visible_self_state_summary import build_self_state_block
        block = build_self_state_block()
        return block or None
    except Exception:  # Optional self-state producer unavailable.
        return None
