"""Live chat-only prompt policy; block ON restores its legacy representation.

Central switches default ON. The master uses that default, but individual
legacy blocks must default OFF without writing defaults into the shared cache.
Unknown modes and an unreadable block override retain the legacy prompt.
"""
from __future__ import annotations

import logging

from core.services import central_switches, shared_cache

logger = logging.getLogger(__name__)


def current_mode() -> str:
    from core.tools.tool_scoping import current_tool_scope

    try:
        return str(current_tool_scope() or "").strip().lower()
    except Exception:
        logger.exception("chat slim: unknown tool scope, retaining legacy prompt")
        return ""


def use_slim_block(name: str, *, mode: str) -> bool:
    """True only for Chat with master ON and this legacy block OFF."""
    if mode != "chat" or not central_switches.is_enabled("prompt_chat", "slim"):
        return False
    try:
        value = shared_cache.get(central_switches._key("prompt_chat", name))
    except Exception:
        # A failed read cannot establish that an operator's override is OFF.
        return False
    if value is None:
        return True
    if not isinstance(value, dict) or "enabled" not in value:
        return False
    return not central_switches.is_enabled("prompt_chat", name)


_LEGACY_BLOCKS = {
    "agent smith": "agent_smith",
    "central self-generated hypotheses (Lag 3)": "central_hypotheses",
    "room entities": "room_entities",
    "chronicle": "chronicle",
}


def section_visible(label: str, *, mode: str) -> bool:
    """Leave unrelated sections and all non-chat callers unchanged."""
    name = _LEGACY_BLOCKS.get(label)
    return name is None or not use_slim_block(name, mode=mode)
