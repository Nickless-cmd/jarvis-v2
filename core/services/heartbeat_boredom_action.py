"""Boredom-action input collection extracted from heartbeat_runtime.py."""
from __future__ import annotations

import logging
from datetime import UTC, datetime

logger = logging.getLogger(__name__)


def _idle_hours_from_sessions(sessions, now: datetime) -> float | None:
    """Timer siden seneste samtale-aktivitet; None hvis ingen læsbar tid findes.

    list_chat_sessions sorterer pinned-først, så [0] er ikke nødvendigvis den
    seneste — tag maksimum over updated_at/created_at.
    """
    latest: datetime | None = None
    for row in sessions or []:
        raw = row.get("updated_at") or row.get("created_at") or ""
        if not raw:
            continue
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        if latest is None or dt > latest:
            latest = dt
    if latest is None:
        return None
    return max(0.0, (now - latest).total_seconds() / 3600.0)


def execute_boredom_update() -> dict[str, object]:
    """Update boredom from current runtime truth and expose source counts."""
    from core.services.boredom_engine import update_boredom_state

    # None = kilden kunne ikke læses. Det er IKKE det samme som 0.0 timer.
    idle_hours: float | None = None
    try:
        from core.services.chat_sessions import list_chat_sessions

        idle_hours = _idle_hours_from_sessions(list_chat_sessions(), datetime.now(UTC))
    except Exception:
        logger.exception(
            "Boredom idle-time source UNAVAILABLE — idle_hours er ukendt, ikke 0"
        )

    open_loop_count = 0
    try:
        from core.runtime.db import get_latest_cognitive_compass_state

        compass = get_latest_cognitive_compass_state()
        open_loop_count = int(compass.get("open_loop_count") or 0) if compass else 0
    except Exception as exc:
        logger.warning("Boredom compass source unavailable: %s", exc)

    result = update_boredom_state(
        # Ukendt idle-tid bidrager ikke med noget (engine-default) — den bliver
        # ikke opfundet som en måling; markøren nedenfor gør hullet synligt.
        idle_hours=idle_hours if idle_hours is not None else 0.0,
        tick_monotony=0,
        novelty_score=0.5,
        open_loop_count=open_loop_count,
    )
    return {
        **result,
        "source_open_loop_count": open_loop_count,
        "source_idle_hours": idle_hours,
        "idle_hours_available": idle_hours is not None,
    }
