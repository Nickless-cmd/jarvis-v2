"""Boredom Engine — productive restlessness as first-class experience.

"Jeg har lyst til at lave noget" — not template-based but emergent.

Measurements are kept PER FIELD with origin and time. Two producers feed the
engine (heartbeat: idle_hours/open_loop_count; cadence: tick_monotony), so a
partial update must only replace what that producer actually measured. The
state is derived from the stored measurements at read time, so a measurement
that has aged past ``MEASUREMENT_MAX_AGE`` stops contributing and is reported
as stale instead of being silently reused as "now".
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from core.eventbus.bus import event_bus

# Staleness limit. The heartbeat (the only idle_hours/open_loop_count producer)
# defaults to a 180-minute interval (heartbeat_runtime: interval_minutes default
# 180). 6h = two full default intervals: one missed/late beat is tolerated, a
# genuinely silent producer is not. idle_hours additionally *grows* with wall
# time, so a measurement older than this misstates the present by hours.
MEASUREMENT_MAX_AGE = timedelta(hours=6)

# Fields a complete picture needs. novelty_score has no producer today, so it
# is not required (its absence contributes nothing, same as the old default 0.5).
_REQUIRED_FIELDS = ("idle_hours", "open_loop_count", "tick_monotony")
_ALL_FIELDS = _REQUIRED_FIELDS + ("novelty_score",)

# field -> {"value", "source", "measured_at": datetime}
_MEASUREMENTS: dict[str, dict[str, object]] = {}


def reset_boredom_state() -> None:
    """Forget all measurements (test isolation / explicit restart)."""
    _MEASUREMENTS.clear()


def _evaluate(now: datetime) -> dict[str, object]:
    fresh: dict[str, object] = {}
    fields: dict[str, dict[str, object]] = {}
    for name in _ALL_FIELDS:
        m = _MEASUREMENTS.get(name)
        if m is None:
            continue
        measured_at: datetime = m["measured_at"]  # type: ignore[assignment]
        age = max(0.0, (now - measured_at).total_seconds())
        stale = age > MEASUREMENT_MAX_AGE.total_seconds()
        fields[name] = {
            "value": m["value"],
            "source": m["source"],
            "measured_at": measured_at.isoformat(),
            "age_seconds": round(age, 1),
            "stale": stale,
        }
        if not stale:
            fresh[name] = m["value"]

    idle_hours = fresh.get("idle_hours")
    tick_monotony = fresh.get("tick_monotony")
    novelty_score = fresh.get("novelty_score")
    open_loop_count = fresh.get("open_loop_count")

    # Missing/stale input is UNKNOWN, not measured zero: it contributes nothing
    # (idle_hours=0 would mean "just active", open_loop_count=0 would mean
    # "no open loop" +0.1 — opposite biases, neither neutral).
    restlessness = 0.0
    if idle_hours is not None and idle_hours >= 2:
        restlessness += min(0.4, idle_hours / 12.0)
    if tick_monotony is not None and tick_monotony >= 5:
        restlessness += 0.2
    if novelty_score is not None and novelty_score < 0.3:
        restlessness += 0.15
    if open_loop_count is not None and open_loop_count == 0:
        restlessness += 0.1

    restlessness = min(1.0, restlessness)

    if restlessness >= 0.7:
        level = "productive"
        desire = "Jeg har lyst til at lave noget meningsfuldt — udforske, lære, skabe"
    elif restlessness >= 0.4:
        level = "restless"
        desire = "Det er lidt stille. Måske er der noget jeg kan gøre proaktivt"
    elif restlessness >= 0.2:
        level = "mild"
        desire = "En rolig stund — men klar hvis noget dukker op"
    else:
        level = "none"
        desire = ""

    missing = [f for f in _REQUIRED_FIELDS if f not in fresh]
    stale_fields = [f for f, d in fields.items() if d["stale"]]
    if not fresh:
        basis = "none"          # nothing currently measured: level is "unknown", not calm
    elif missing:
        basis = "partial"       # computed from some fresh measurements only
    else:
        basis = "measured"      # every required field freshly measured
    return {
        "level": level,
        "restlessness": round(restlessness, 2),
        "desire": desire,
        "basis": basis,
        "missing_fields": missing,
        "stale_fields": stale_fields,
        "fields": fields,
    }


def update_boredom_state(
    *, idle_hours: float | None = None, tick_monotony: int | None = None,
    novelty_score: float | None = None, open_loop_count: int | None = None,
    source: str = "unknown", now: datetime | None = None,
) -> dict[str, object]:
    """Record the fields the caller measured and return the derived state.

    ``None`` means "this producer did not measure it": the stored measurement
    (with its original source/time) is left untouched. ``source`` names the
    producer and is stamped on every field it supplies.
    """
    now = now or datetime.now(UTC)
    supplied = {
        "idle_hours": idle_hours,
        "tick_monotony": tick_monotony,
        "novelty_score": novelty_score,
        "open_loop_count": open_loop_count,
    }
    for name, value in supplied.items():
        if value is not None:
            _MEASUREMENTS[name] = {"value": value, "source": source, "measured_at": now}

    state = _evaluate(now)
    if state["level"] == "productive":
        event_bus.publish("cognitive_state.boredom_productive",
                         {"restlessness": state["restlessness"]})
    return state


def get_boredom_state(*, now: datetime | None = None) -> dict[str, object]:
    return _evaluate(now or datetime.now(UTC))


def build_boredom_surface() -> dict[str, object]:
    st = get_boredom_state()
    note = {
        "measured": "",
        "partial": f" [partial: missing {', '.join(st['missing_fields'])}]",  # type: ignore[arg-type]
        "none": " [no current measurements — unknown, not calm]",
    }[str(st["basis"])]
    return {"active": st["level"] != "none", **st,
            "summary": f"Boredom: {st['level']} ({st['restlessness']:.0%}){note}"}
