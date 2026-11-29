"""Boredom-action input collection extracted from heartbeat_runtime.py."""
from __future__ import annotations

import logging
from datetime import UTC, datetime

logger = logging.getLogger(__name__)


def _idle_hours_from_sessions(sessions, now: datetime) -> float | None:
    """Timer siden seneste samtale-aktivitet; None hvis ingen læsbar tid findes.

    list_chat_sessions sorterer pinned-først, så [0] er ikke nødvendigvis den
    seneste — tag maksimum over updated_at/created_at.

    En ugyldig timestamp springer KUN den række over (med log-linje); de øvrige
    rækker bruges stadig. None kun hvis ingen række har en læsbar tid.
    """
    latest: datetime | None = None
    for row in sessions or []:
        raw = row.get("updated_at") or row.get("created_at") or ""
        if not raw:
            continue
        try:
            dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        except (ValueError, TypeError):
            logger.warning(
                "Boredom idle-time: skipping session %r with unparseable timestamp %r",
                row.get("id") or row.get("session_id"),
                raw,
            )
            continue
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
    idle_failed = False
    try:
        from core.services.chat_sessions import list_chat_sessions

        # OWNERSHIP DECISION: deliberately UNFILTERED (no user_id) — the
        # autonomous heartbeat measures ALL conversation activity, not only
        # Jarvis' "own". Boredom means "is there something to do / is anyone
        # engaging me"; a live conversation with any user is something to do,
        # so it must reset the idle clock. Filtering to one user would call a
        # busy system idle. Known limitation: updated_at is also bumped by
        # rename_chat_session (chat_sessions.py), so a rename counts as
        # activity; no new activity source is introduced here.
        idle_hours = _idle_hours_from_sessions(list_chat_sessions(), datetime.now(UTC))
        idle_failed = idle_hours is None
    except Exception:
        idle_failed = True
        logger.exception(
            "Boredom idle-time source UNAVAILABLE — idle_hours er ukendt, ikke 0"
        )

    # None = compass unreadable/absent: unknown, not "no open loops".
    open_loop_count: int | None = None
    loops_failed = False
    try:
        from core.runtime.db import get_latest_cognitive_compass_state

        compass = get_latest_cognitive_compass_state()
        if compass and compass.get("open_loop_count") is not None:
            open_loop_count = int(compass["open_loop_count"])
        loops_failed = open_loop_count is None
    except Exception as exc:
        loops_failed = True
        logger.warning("Boredom compass source unavailable: %s", exc)

    result = update_boredom_state(
        # None sendes igennem: ukendt bidrager ikke i beregningen (hverken
        # 0-timer eller +0.1 for "intet loop"); markøren nedenfor gør hullet synligt.
        idle_hours=idle_hours,
        open_loop_count=open_loop_count,
        # A scheduled read that raises or yields no measurement invalidates the
        # stored value; otherwise an older value would remain apparently fresh.
        unavailable=tuple(
            n for n, failed in (("idle_hours", idle_failed),
                                ("open_loop_count", loops_failed)) if failed
        ),
        # Heartbeat measures idle/loops only; it must not claim monotony/novelty
        # (cadence owns monotony) — omitted fields keep their other producer's value.
        source="heartbeat_boredom_action",
    )
    return {
        **result,
        "source_open_loop_count": open_loop_count,
        "source_idle_hours": idle_hours,
        "idle_hours_available": idle_hours is not None,
    }
