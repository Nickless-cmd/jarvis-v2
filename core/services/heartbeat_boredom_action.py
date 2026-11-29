"""Boredom-action input collection extracted from heartbeat_runtime.py."""
from __future__ import annotations

import logging
from datetime import UTC, datetime

logger = logging.getLogger(__name__)


def execute_boredom_update() -> dict[str, object]:
    """Update boredom from current runtime truth and expose source counts."""
    from core.services.boredom_engine import update_boredom_state

    idle_hours = 0.0
    try:
        from core.services.chat_session_manager import list_chat_sessions

        sessions = list_chat_sessions(limit=1)
        if sessions:
            last_msg = sessions[0].get("updated_at") or sessions[0].get("created_at") or ""
            if last_msg:
                last_dt = datetime.fromisoformat(str(last_msg).replace("Z", "+00:00"))
                idle_hours = (datetime.now(UTC) - last_dt).total_seconds() / 3600.0
    except Exception as exc:
        logger.warning("Boredom idle-time source unavailable: %s", exc)

    open_loop_count = 0
    try:
        from core.runtime.db import get_latest_cognitive_compass_state

        compass = get_latest_cognitive_compass_state()
        open_loop_count = int(compass.get("open_loop_count") or 0) if compass else 0
    except Exception as exc:
        logger.warning("Boredom compass source unavailable: %s", exc)

    result = update_boredom_state(
        idle_hours=idle_hours,
        tick_monotony=0,
        novelty_score=0.5,
        open_loop_count=open_loop_count,
    )
    return {**result, "source_open_loop_count": open_loop_count}
