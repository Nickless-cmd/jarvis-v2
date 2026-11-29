"""Heartbeat consumers of the bounded loop-runtime attention surface.

``loop_runtime.items`` is intentionally an attention projection: the open-loop
source applies a presentation limit which dream bias may modulate.  It is not a
count of every persisted signal.  Heartbeat consumers therefore use these
items only to describe the loops currently in attention.  Missing ``items`` is
unavailable measurement, while an explicitly empty list is a measured absence
of active attention loops; those states must never collapse into each other.
"""

from __future__ import annotations

import json
import logging

logger = logging.getLogger(__name__)


class LoopRuntimeSurfaceUnavailable(RuntimeError):
    """The runtime surface did not provide its required item population."""


def active_attention_loops(surface: dict[str, object]) -> list[dict]:
    """Return active items from the bounded attention surface.

    This deliberately does not consult the underlying signal table or turn the
    presentation population into global state truth.
    """
    if not isinstance(surface, dict) or "items" not in surface:
        raise LoopRuntimeSurfaceUnavailable("Loop runtime surface has no items measurement")
    raw_items = surface["items"]
    if not isinstance(raw_items, list):
        raise LoopRuntimeSurfaceUnavailable("Loop runtime surface items are not a list")
    return [
        item
        for item in raw_items
        if isinstance(item, dict)
        and str(item.get("runtime_status") or "") == "active"
    ]


def execute_compass_update() -> dict[str, str]:
    """Update Compass from active attention loops, preserving missing-data truth."""
    from core.services.compass_engine import maybe_update_compass
    from core.services.loop_runtime import build_loop_runtime_surface

    try:
        open_loops = active_attention_loops(build_loop_runtime_surface())
    except LoopRuntimeSurfaceUnavailable as exc:
        logger.warning("Compass update blocked, loop surface unavailable: %s", exc)
        return {
            "status": "blocked",
            "summary": str(exc),
            "artifact": "",
            "blocked_reason": "compass-loop-surface-unavailable",
        }

    result = maybe_update_compass(open_loops=open_loops)
    if result:
        return {
            "status": "executed",
            "summary": f"Compass updated: {result.get('bearing', '')[:80]}",
            "artifact": json.dumps(result, ensure_ascii=False, default=str),
            "blocked_reason": "",
        }
    return {
        "status": "executed",
        "summary": "Compass is current — no update needed.",
        "artifact": "",
        "blocked_reason": "",
    }
