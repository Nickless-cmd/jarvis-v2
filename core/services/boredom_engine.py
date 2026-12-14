"""Boredom Engine — productive restlessness as first-class experience.

"Jeg har lyst til at lave noget" — not template-based but emergent.

Measurements are kept PER FIELD with origin and time. Two producers feed the
engine (heartbeat: idle_hours/open_loop_count; cadence: tick_monotony), so a
partial update must only replace what that producer actually measured. The
state is derived from the stored measurements at read time, so a measurement
that has aged past its field's limit stops contributing and is reported as
stale instead of being silently reused as "now".

Three distinct input meanings (never conflate them):

* value given            -> measured now, replaces the stored measurement.
* omitted (``None``)     -> "this producer did not measure it": the stored
                            measurement is left untouched.
* named in ``unavailable`` -> "I tried and the source failed": the stored
                            measurement is invalidated (it must not keep
                            looking current) and the field becomes unknown.

PROCESS-LOCAL STATE AND RESTART. ``_MEASUREMENTS`` is a module global; there is
deliberately no persistence. After a process restart every measurement is gone
and ``basis`` is ``"none"`` (unknown, NOT calm) until a producer reports again:
the cadence producer after at most 15 heartbeat ticks (~4 h at the live ~16 min
tick interval measured 2026-11-29), the heartbeat boredom action only when the
heartbeat LLM chooses it (see below). Consequence: boredom has no continuity
across restarts — idle_hours/open_loop_count are re-derivable from their
sources on the next report, so nothing is *lost*, only unknown for a while, and
consumers see that honestly via ``basis``. Persistence would only be needed if
the "unknown after restart" window became harmful (e.g. frequent restarts with a
rarely-chosen heartbeat action); that need is documented, not implemented.
The ``cognitive_state.boredom_productive`` edge memory (``_LAST_LEVEL``) is
equally process-local: the first productive update after a restart publishes.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from core.eventbus.bus import event_bus

# Per-field validity, derived from each producer's ACTUAL cadence.
#
# idle_hours / open_loop_count come from the heartbeat boredom action. That
# action is chosen by the heartbeat LLM (``update_boredom_state`` action type),
# so it has no fixed cadence; the only documented anchor is the heartbeat
# default interval of 180 min (heartbeat_runtime: ``interval_minutes or 180``).
# 6h = two default intervals. idle_hours also *grows* with wall time, so an old
# value misstates the present by hours. NOT measured: no executed
# ``update_boredom_state`` action exists in heartbeat_runtime_ticks.
#
# tick_monotony comes from cadence_producers every 15th heartbeat tick. Measured
# live interval between ticks: ~16.3 min (last 200 ticks) -> ~4.1 h between
# reports. 6h would expire it after a single late report, so it gets 12h
# (~3 cycles). At the 180 min DEFAULT interval the period would be ~45 h and
# this limit would expire the value between reports: it is tuned to the live
# cadence and must be revisited if the heartbeat interval changes.
MEASUREMENT_MAX_AGE_BY_FIELD: dict[str, timedelta] = {
    "idle_hours": timedelta(hours=6),
    "open_loop_count": timedelta(hours=6),
    "tick_monotony": timedelta(hours=12),
    "novelty_score": timedelta(hours=6),  # no producer today
}
MEASUREMENT_MAX_AGE = timedelta(hours=6)  # fallback for unknown field names

# Fields a complete picture needs. tick_monotony stays required: it now HAS a
# producer (cadence_producers measures it from the recorded heartbeat ticks), so
# basis="measured" is reachable. Had it no producer it would have to be removed
# from here, otherwise "measured" could never be reached. novelty_score has no
# producer today, so it is not required.
_REQUIRED_FIELDS = ("idle_hours", "open_loop_count", "tick_monotony")
_ALL_FIELDS = _REQUIRED_FIELDS + ("novelty_score",)

# field -> {"value", "source", "measured_at": datetime, "unavailable": bool}
_MEASUREMENTS: dict[str, dict[str, object]] = {}

# Level after the previous update; used to publish only on the edge INTO
# "productive". None = no previous update in this process.
_LAST_LEVEL: str | None = None


def reset_boredom_state() -> None:
    """Forget all measurements (test isolation / explicit restart)."""
    global _LAST_LEVEL
    _MEASUREMENTS.clear()
    _LAST_LEVEL = None


def _evaluate(now: datetime) -> dict[str, object]:
    fresh: dict[str, object] = {}
    fields: dict[str, dict[str, object]] = {}
    for name in _ALL_FIELDS:
        m = _MEASUREMENTS.get(name)
        if m is None:
            continue
        measured_at: datetime = m["measured_at"]  # type: ignore[assignment]
        age = max(0.0, (now - measured_at).total_seconds())
        limit = MEASUREMENT_MAX_AGE_BY_FIELD.get(name, MEASUREMENT_MAX_AGE)
        unavailable = bool(m.get("unavailable"))
        # An invalidated (failed) measurement is unknown regardless of age.
        stale = unavailable or age > limit.total_seconds()
        fields[name] = {
            "value": m["value"],
            "source": m["source"],
            "measured_at": measured_at.isoformat(),
            "age_seconds": round(age, 1),
            "stale": stale,
            "unavailable": unavailable,
            "max_age_seconds": limit.total_seconds(),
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
    # tick_monotony IS an unvalidated indicator and it DOES affect the live
    # state. That consequence is deliberate and documented rather than hidden:
    # the score is the count of the most common (decision_type, action_type)
    # among ten ticks, so AAAAABBBBB and ABABABABAB both score 5 — it does not
    # separate repetition from alternation — and it exceeded the threshold on
    # 6 of 10 rows in the live database. Removing the term was measured to make
    # "productive" unreachable (max 0.4 idle + 0.1 loop + 0.15 novelty = 0.65
    # against a 0.7 threshold), which would replace a weak signal with no
    # signal. The thresholds (5 of 10, 12h validity) remain HYPOTHESES, not
    # calibrated values, until the indicator itself is validated.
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
    unavailable_fields = [f for f, d in fields.items() if d["unavailable"]]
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
        "unavailable_fields": unavailable_fields,
        "fields": fields,
    }


def update_boredom_state(
    *, idle_hours: float | None = None, tick_monotony: int | None = None,
    novelty_score: float | None = None, open_loop_count: int | None = None,
    unavailable: tuple[str, ...] = (),
    source: str = "unknown", now: datetime | None = None,
) -> dict[str, object]:
    """Record the fields the caller measured and return the derived state.

    ``None`` means "this producer did not measure it": the stored measurement
    (with its original source/time) is left untouched. A field named in
    ``unavailable`` means the producer TRIED and its source failed: the stored
    measurement is invalidated (kept for diagnostics, flagged, never used) so a
    failed read cannot leave an older value looking current. Naming a field both
    as a value and as unavailable is a caller bug and raises ``ValueError``.

    ``cognitive_state.boredom_productive`` is edge-triggered: published only
    when the level moves INTO "productive" (previous level differed or unknown).
    Repeated productive updates are silent. Moving away publishes nothing; the
    edge memory is simply updated, so a later return to productive publishes
    again.
    """
    global _LAST_LEVEL
    now = now or datetime.now(UTC)
    supplied = {
        "idle_hours": idle_hours,
        "tick_monotony": tick_monotony,
        "novelty_score": novelty_score,
        "open_loop_count": open_loop_count,
    }
    for name in unavailable:
        if name not in supplied:
            raise ValueError(f"unknown boredom field: {name}")
        if supplied[name] is not None:
            raise ValueError(f"{name} is both supplied and unavailable")
    for name, value in supplied.items():
        if value is not None:
            _MEASUREMENTS[name] = {"value": value, "source": source,
                                   "measured_at": now, "unavailable": False}
    for name in unavailable:
        prev = _MEASUREMENTS.get(name)
        _MEASUREMENTS[name] = {
            "value": prev["value"] if prev else None,
            "source": source,
            "measured_at": prev["measured_at"] if prev else now,
            "unavailable": True,
        }

    state = _evaluate(now)
    previous, _LAST_LEVEL = _LAST_LEVEL, str(state["level"])
    if state["level"] == "productive" and previous != "productive":
        event_bus.publish("cognitive_state.boredom_productive",
                         {"restlessness": state["restlessness"]})
    return state


def get_boredom_state(*, now: datetime | None = None) -> dict[str, object]:
    """Read the derived state. A read is an observation, never a write.

    ``_LAST_LEVEL`` is the edge memory for ``cognitive_state.boredom_productive``
    and is assigned ONLY by the producer path (:func:`update_boredom_state`).

    Measured 2026-11-29/30: letting this reader assign ``_LAST_LEVEL`` made two
    identical producer sequences publish differently depending on read cadence.
    With a consumer read at the moment the fields expired, ``productive`` was
    published twice instead of once. An event whose occurrence depends on who
    looked is not a property of the state.

    The cost is that (producer -> productive, fields expire, producer ->
    productive) no longer publishes the second time. That is the intended
    outcome: an expiry is a measurement gap, not an observed transition.
    Publishing fewer genuine edges beats publishing edges manufactured by the
    observation that revealed them.
    """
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
