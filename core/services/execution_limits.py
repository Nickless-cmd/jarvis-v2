"""Describe native execution waves without promising a fixed round size.

visible_tool_exec queues remaining calls for later waves in the same round.
The legacy Ollama capability-plan slice does not govern that queue.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def max_calls_per_wave() -> int | None:
    """Return the native wave capacity when the execution budget is readable."""
    try:
        from core.services.execution_budget import DEFAULT_MAX_CONCURRENT, haarde_graenser

        limits = haarde_graenser()
        if limits.utilgaengelig:
            return None
        size = int(limits.max_concurrent) or DEFAULT_MAX_CONCURRENT
        return size if size > 0 else None
    except Exception:
        logger.warning("Kunne ikke læse bølgestørrelsen til prompten", exc_info=True)
        return None


def round_limit_sentence() -> str:
    """Describe native scheduling without imposing a second cap on the model."""
    n = max_calls_per_wave()
    if n is None:
        return "The runtime schedules native calls in waves subject to the available budget."
    return (f"The runtime schedules up to {n} native calls per wave. "
            "One round may span multiple waves within budget.")


def round_limit_short() -> str:
    """Compact scheduling guidance for chat mode."""
    n = max_calls_per_wave()
    if n is None:
        return "Runtime fordeler kald i bølger inden for budgettet."
    return f"Op til {n} kald pr. bølge. En runde kan have flere bølger."
