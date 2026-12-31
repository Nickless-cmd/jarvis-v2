"""Resolve the prompt's effective query and model budget, keeping separate timings."""
from __future__ import annotations

import time


def anchored_query(message: str, session_id: str | None) -> tuple[str, int]:
    """Bind short replies to the previous offer, without changing the saved turn."""
    started = time.monotonic()
    try:
        from core.services.affirmation_anchor import maybe_anchor_short_reply
        message = maybe_anchor_short_reply(message, session_id)
    except Exception:
        pass  # The unmodified message remains usable without the enrichment.
    return message, int((time.monotonic() - started) * 1000)


def compact_model(provider: str, model: str) -> tuple[bool, int]:
    """Only small local models need the trimmed identity, awareness and history."""
    cloud = ":cloud" in (model or "").lower()
    started = time.monotonic()
    try:
        from core.services.model_context import model_context_window
        window = int(model_context_window(provider, model) or 0)
    except Exception:
        window = 0
    elapsed = int((time.monotonic() - started) * 1000)
    return provider == "ollama" and not cloud and 0 < window < 200_000, elapsed
