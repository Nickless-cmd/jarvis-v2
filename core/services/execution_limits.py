"""Model-facing wording of the runtime's execution limits — derived, never hard-coded in a prompt.

The number of tool calls one round may carry is owned by the executor (`visible_runs._MAX_CAPABILITIES_PER_TURN`; the executor
slices `tool_calls[:limit]`, and a call beyond it gets a terminal error result). Prompts used to promise something else:
on 2026-12-07 a deployed rule said "no upper limit" while the executor refused call 6+. This module is the single place
prompts read that limit from, so the wording follows the configuration instead of a copy of it.

Order, concurrency and budget are separate limits in the long run; today only the order limit exists as a number.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def max_calls_per_round() -> int | None:
    """The executor's per-round call limit, or None when it cannot be read (the prompt then names no number)."""
    try:
        from core.services import visible_runs
        n = int(visible_runs._MAX_CAPABILITIES_PER_TURN)
    except Exception:  # the prompt must still build; a missing number is worded without one rather than invented
        logger.warning("kunne ikke laese runtimens kald-graense til prompten", exc_info=True)
        return None
    return n if n > 0 else None


def round_limit_sentence() -> str:
    """One sentence for the batching rules. States the real limit; promises nothing beyond it."""
    n = max_calls_per_round()
    if n is None:
        return ("En runde har en øvre grænse for antal kald; kald ud over den udføres ikke og får en fejl "
                "som resultat.")
    return (f"En runde rummer højst {n} kald: kald nr. {n + 1} og frem udføres ikke og får en fejl som resultat, "
            "så saml flere læsninger i ét script eller tag det vigtigste først.")


def round_limit_short() -> str:
    n = max_calls_per_round()
    return f"Højst {n} kald pr. runde." if n is not None else "Kald ud over runtimens grænse udføres ikke."
