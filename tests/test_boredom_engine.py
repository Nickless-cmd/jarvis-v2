"""Boredom engine: unknown input is unknown, not measured zero.

``update_boredom_state`` used to accept only concrete numbers, so a dead
data source was indistinguishable from a real reading of zero. The two
fields biased in opposite directions:

* ``idle_hours=0`` skips the ``>= 2`` branch → *less* restlessness.
* ``open_loop_count=0`` adds ``+0.1`` → *more* restlessness.

Neither is a neutral default, so both inputs now accept ``None`` meaning
"not measured" and contribute nothing in that case.
"""

from __future__ import annotations

import pytest

from core.services import boredom_engine


@pytest.fixture(autouse=True)
def _fresh_boredom_state():
    # Measurements are retained across calls (partial updates merge), so each
    # test starts from an empty engine.
    boredom_engine.reset_boredom_state()
    yield
    boredom_engine.reset_boredom_state()


def _restlessness(**kwargs: object) -> float:
    return boredom_engine.update_boredom_state(**kwargs)["restlessness"]


def _state(**kwargs: object) -> dict[str, object]:
    return boredom_engine.update_boredom_state(**kwargs)


# --- unknown contributes nothing ---
def test_unknown_inputs_add_no_contribution() -> None:
    assert _restlessness(idle_hours=None, open_loop_count=None) == 0.0


def test_unknown_open_loop_count_does_not_add_the_zero_loop_bonus() -> None:
    # The regression this guards: an unreadable compass used to look like
    # "no open loops" and added +0.1 of restlessness.
    assert _restlessness(idle_hours=None, open_loop_count=None) == 0.0
    assert _restlessness(idle_hours=None, open_loop_count=0) == 0.1


def test_unknown_idle_hours_does_not_add_idle_contribution() -> None:
    # open_loop_count=3 isolates the idle term from the loop term.
    assert _restlessness(idle_hours=None, open_loop_count=3) == 0.0
    assert _restlessness(idle_hours=6, open_loop_count=3) == 0.4


def test_idle_none_and_idle_zero_agree_but_for_different_reasons() -> None:
    """Both add nothing — the difference is semantic, not arithmetic.

    ``idle_hours=0`` is a *measurement* ("just active") and still adds
    nothing because the branch needs ``>= 2``. ``None`` adds nothing
    because it was never measured. The engine's arithmetic cannot tell
    them apart; callers carry the distinction in ``idle_hours_available``
    / ``source_idle_hours``. Pinned here so nobody claims the engine
    alone proves a live source.
    """
    assert _restlessness(idle_hours=None, open_loop_count=2) == 0.0
    assert _restlessness(idle_hours=0, open_loop_count=2) == 0.0


# --- concrete values behave exactly as before ---
def test_concrete_idle_hours_keep_their_contribution() -> None:
    assert _restlessness(idle_hours=3, open_loop_count=2) == 0.25
    assert _restlessness(idle_hours=5, open_loop_count=2) == 0.4  # min(0.4, 5/12)


def test_idle_contribution_is_capped() -> None:
    assert _restlessness(idle_hours=30, open_loop_count=2) == 0.4


def test_idle_below_threshold_adds_nothing() -> None:
    assert _restlessness(idle_hours=1.9, open_loop_count=2) == 0.0


def test_monotony_and_novelty_are_unchanged() -> None:
    assert _restlessness(idle_hours=None, open_loop_count=2, tick_monotony=5) == 0.2
    boredom_engine.reset_boredom_state()  # partial updates merge; isolate the terms
    assert _restlessness(idle_hours=None, open_loop_count=2, novelty_score=0.2) == 0.15


def test_maximum_reachable_restlessness_is_below_the_cap() -> None:
    """The ``min(1.0, ...)`` cap is unreachable with the current four terms.

    Max = idle 0.4 + loop 0.1 + monotony 0.2 + novelty 0.15 = 0.85. Pinned so
    the next person adding a term knows the cap is not a live guard today,
    and so nobody reads ``min(1.0, ...)`` as evidence the scale is saturated.
    """
    assert (
        _restlessness(
            idle_hours=30,
            open_loop_count=0,
            tick_monotony=9,
            novelty_score=0.0,
        )
        == 0.85
    )


# --- the level bands still follow the measured number ---
def test_level_bands_follow_restlessness() -> None:
    assert _state(idle_hours=None, open_loop_count=2)["level"] == "none"
    assert _state(idle_hours=None, open_loop_count=0, tick_monotony=5)["level"] == "mild"
    assert _state(idle_hours=5, open_loop_count=2)["level"] == "restless"
    assert (
        _state(idle_hours=5, open_loop_count=0, tick_monotony=5, novelty_score=0.1)[
            "level"
        ]
        == "productive"
    )


def test_unknown_state_is_reported_as_none_level_not_restless() -> None:
    """With no data at all the engine must not invent restlessness."""
    state = _state()
    assert state["restlessness"] == 0.0
    assert state["level"] == "none"
    assert state["desire"] == ""


# --- two producers, one engine: origin, merge, staleness ---
from datetime import UTC, datetime, timedelta  # noqa: E402

T0 = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)
HB = "heartbeat_boredom_action"
CAD = "cadence_producers"


def _heartbeat(now=T0, idle=6.0, loops=0):
    return boredom_engine.update_boredom_state(
        idle_hours=idle, open_loop_count=loops, source=HB, now=now)


def _cadence(now=T0, mono=50):
    return boredom_engine.update_boredom_state(
        tick_monotony=mono, source=CAD, now=now)


def test_heartbeat_then_cadence_keeps_idle_and_loops() -> None:
    _heartbeat()
    st = _cadence(now=T0 + timedelta(minutes=1))
    assert st["fields"]["idle_hours"]["value"] == 6.0
    assert st["fields"]["open_loop_count"]["value"] == 0
    assert st["restlessness"] == 0.4 + 0.1 + 0.2
    assert st["basis"] == "measured"


def test_cadence_then_heartbeat_gives_same_state() -> None:
    _cadence()
    a = _heartbeat(now=T0 + timedelta(minutes=1))
    boredom_engine.reset_boredom_state()
    _heartbeat()
    b = _cadence(now=T0 + timedelta(minutes=1))
    assert a["restlessness"] == b["restlessness"] == 0.7
    assert a["level"] == b["level"] == "productive"


def test_origin_and_time_are_kept_per_field() -> None:
    _heartbeat()
    later = T0 + timedelta(minutes=5)
    st = _cadence(now=later)
    f = st["fields"]
    assert f["idle_hours"]["source"] == HB
    assert f["idle_hours"]["measured_at"] == T0.isoformat()
    assert f["tick_monotony"]["source"] == CAD
    assert f["tick_monotony"]["measured_at"] == later.isoformat()


def test_repeated_updates_from_same_producer_replace_only_its_fields() -> None:
    _heartbeat(idle=3.0, loops=2)
    st = _heartbeat(now=T0 + timedelta(minutes=10), idle=8.0, loops=2)
    assert st["fields"]["idle_hours"]["value"] == 8.0
    assert st["fields"]["idle_hours"]["measured_at"] == (T0 + timedelta(minutes=10)).isoformat()
    _cadence(mono=7)
    st = _cadence(now=T0 + timedelta(minutes=11), mono=2)
    assert st["fields"]["tick_monotony"]["value"] == 2
    assert st["fields"]["idle_hours"]["value"] == 8.0


def test_none_from_one_producer_does_not_erase_the_others_data() -> None:
    _heartbeat()
    # heartbeat could not read its sources this time: nothing is overwritten
    st = boredom_engine.update_boredom_state(
        idle_hours=None, open_loop_count=None, source=HB, now=T0 + timedelta(minutes=1))
    assert st["fields"]["idle_hours"]["value"] == 6.0
    # cadence with None monotony likewise leaves heartbeat data alone
    st = boredom_engine.update_boredom_state(
        tick_monotony=None, source=CAD, now=T0 + timedelta(minutes=2))
    assert st["fields"]["idle_hours"]["source"] == HB
    assert st["restlessness"] == 0.5


def test_cadence_alone_is_partial_not_measured() -> None:
    st = _cadence(now=datetime.now(UTC))  # surface reads at real "now"
    assert st["basis"] == "partial"
    assert set(st["missing_fields"]) == {"idle_hours", "open_loop_count"}
    surface = boredom_engine.build_boredom_surface()
    assert surface["basis"] == "partial"
    assert "partial" in surface["summary"]


def test_empty_engine_is_basis_none_not_calm() -> None:
    st = boredom_engine.get_boredom_state()
    assert st["basis"] == "none"
    assert boredom_engine.build_boredom_surface()["basis"] == "none"


def test_stale_measurement_is_marked_and_not_used_as_current() -> None:
    _heartbeat(idle=6.0, loops=0)
    late = T0 + boredom_engine.MEASUREMENT_MAX_AGE + timedelta(minutes=1)
    st = _cadence(now=late)  # cadence is fresh, heartbeat data is old
    assert st["fields"]["idle_hours"]["stale"] is True
    assert st["fields"]["idle_hours"]["value"] == 6.0  # kept for inspection...
    assert st["restlessness"] == 0.2                    # ...but contributes nothing
    assert set(st["stale_fields"]) == {"idle_hours", "open_loop_count"}
    assert st["basis"] == "partial"
    assert "idle_hours" in st["missing_fields"]


def test_staleness_applies_at_read_time_without_a_new_update() -> None:
    _heartbeat(idle=6.0, loops=2)
    assert boredom_engine.get_boredom_state(now=T0 + timedelta(hours=1))["level"] == "restless"
    old = boredom_engine.get_boredom_state(now=T0 + timedelta(hours=7))
    assert old["basis"] == "none" and old["level"] == "none"
    assert old["fields"]["idle_hours"]["stale"] is True


def test_measurement_exactly_at_limit_is_still_fresh() -> None:
    _heartbeat(idle=6.0, loops=2)
    st = boredom_engine.get_boredom_state(now=T0 + boredom_engine.MEASUREMENT_MAX_AGE)
    assert st["fields"]["idle_hours"]["stale"] is False


# --- unavailable vs omitted, edge-triggered signal, per-field age, consumer ---
def _published(monkeypatch):
    events: list[tuple] = []
    monkeypatch.setattr(boredom_engine.event_bus, "publish",
                        lambda kind, payload=None: events.append((kind, payload)))
    return events


def test_failed_measurement_does_not_leave_fresh_value() -> None:
    _heartbeat(idle=6.0, loops=2)
    st = boredom_engine.update_boredom_state(
        unavailable=("idle_hours",), source=HB, now=T0 + timedelta(minutes=1))
    assert st["fields"]["idle_hours"]["stale"] and st["fields"]["idle_hours"]["unavailable"]
    assert "idle_hours" in st["unavailable_fields"]
    assert "idle_hours" in st["missing_fields"]
    assert st["restlessness"] == 0.0  # the old 6h idle no longer contributes
    # omitted (None) is different: it leaves a stored value alone
    boredom_engine.reset_boredom_state()
    _heartbeat(idle=6.0, loops=2)
    st = boredom_engine.update_boredom_state(source=HB, now=T0 + timedelta(minutes=1))
    assert st["restlessness"] == 0.4


def test_new_value_revalidates_unavailable_field() -> None:
    _heartbeat()
    boredom_engine.update_boredom_state(unavailable=("idle_hours",), source=HB, now=T0)
    st = _heartbeat(now=T0 + timedelta(minutes=1), idle=6.0)
    assert not st["fields"]["idle_hours"]["unavailable"]


def test_value_and_unavailable_together_is_rejected() -> None:
    with pytest.raises(ValueError):
        boredom_engine.update_boredom_state(idle_hours=1.0, unavailable=("idle_hours",))
    with pytest.raises(ValueError):
        boredom_engine.update_boredom_state(unavailable=("nope",))


def test_productive_signal_is_edge_triggered(monkeypatch) -> None:
    events = _published(monkeypatch)
    _heartbeat(idle=12.0, loops=0)
    _cadence(now=T0 + timedelta(minutes=1), mono=9)  # productive (0.4+0.1+0.2=0.7)
    assert len(events) == 1
    _cadence(now=T0 + timedelta(minutes=2), mono=9)
    _heartbeat(now=T0 + timedelta(minutes=3), idle=12.0, loops=0)
    assert len(events) == 1  # repeats are silent
    _heartbeat(now=T0 + timedelta(minutes=4), idle=0.5, loops=3)  # leaves productive
    assert len(events) == 1  # moving away publishes nothing
    _heartbeat(now=T0 + timedelta(minutes=5), idle=12.0, loops=0)  # re-enters
    assert len(events) == 2


def test_expiry_between_writes_does_not_swallow_the_next_transition(monkeypatch) -> None:
    """A read must never steer the next publication.

    History: until 2026-11-30 this test asserted the OPPOSITE — that
    ``get_boredom_state`` had to assign ``_LAST_LEVEL`` so an expiry became
    visible as a transition. That made two identical producer sequences publish
    differently depending on read cadence (measured: one event without a
    consumer read at expiry, two with one). An event whose occurrence depends
    on who looked is not a property of the state, so the assignment was removed.

    The contract now: only ``update_boredom_state`` moves the edge memory.
    An expiry is a measurement gap, not an observed transition, so the pair
    (productive -> expiry -> productive) publishes once, not twice.
    """
    events = _published(monkeypatch)
    _heartbeat(idle=12.0, loops=0)
    _cadence(now=T0 + timedelta(minutes=1), mono=9)
    assert len(events) == 1  # first transition into productive
    assert boredom_engine._LAST_LEVEL == "productive"

    # All measurements expire without a new producer write. tick_monotony has
    # a 12h validity, longer than MEASUREMENT_MAX_AGE, so wait past both.
    expired = T0 + timedelta(hours=13)
    read = boredom_engine.get_boredom_state(now=expired)
    assert read["level"] == "none"
    assert boredom_engine._LAST_LEVEL == "productive", (
        "a read must not move the edge memory — expiry is a gap, not a transition"
    )

    # A new producer update establishes productive again. That is NOT a new
    # edge: the state never observably left productive, it only went stale.
    st = boredom_engine.update_boredom_state(
        idle_hours=12.0, open_loop_count=0, tick_monotony=9, source=HB,
        now=expired + timedelta(minutes=1))
    assert st["level"] == "productive"
    assert len(events) == 1, "a re-entry after an expiry gap must not re-publish"


def test_read_cadence_cannot_change_what_is_published(monkeypatch) -> None:
    """Two identical producer sequences must publish identically.

    This is the invariant the 2026-11-29 read-mutation broke: inserting a
    consumer read at the expiry point changed the number of published events.
    """
    def run_sequence(*, read_at_expiry: bool) -> int:
        for mod in (boredom_engine,):
            mod.reset_boredom_state() if hasattr(mod, "reset_boredom_state") else None
        monkeypatch.setattr(boredom_engine, "_MEASUREMENTS", {})
        monkeypatch.setattr(boredom_engine, "_LAST_LEVEL", None)
        events = _published(monkeypatch)
        _heartbeat(idle=12.0, loops=0)
        _cadence(now=T0 + timedelta(minutes=1), mono=9)
        expired = T0 + timedelta(hours=13)
        if read_at_expiry:
            boredom_engine.get_boredom_state(now=expired)
        boredom_engine.update_boredom_state(
            idle_hours=12.0, open_loop_count=0, tick_monotony=9, source=HB,
            now=expired + timedelta(minutes=1))
        return len(events)

    without_read = run_sequence(read_at_expiry=False)
    with_read = run_sequence(read_at_expiry=True)
    assert without_read == with_read, (
        f"read cadence changed publication: {without_read} without a read, "
        f"{with_read} with one"
    )


def test_per_field_max_age() -> None:
    _heartbeat()
    _cadence(now=T0)
    # 7h: heartbeat fields (6h) expired, tick_monotony (12h) still valid
    st = boredom_engine.get_boredom_state(now=T0 + timedelta(hours=7))
    assert set(st["stale_fields"]) == {"idle_hours", "open_loop_count"}
    assert st["basis"] == "partial"
    st = boredom_engine.get_boredom_state(now=T0 + timedelta(hours=13))
    assert st["basis"] == "none"


def test_monotony_unknown_not_constructed() -> None:
    st = _heartbeat()
    assert st["basis"] == "partial"
    assert "tick_monotony" in st["missing_fields"]
    assert "tick_monotony" not in st["fields"]


def test_consumer_distinguishes_measured_partial_none() -> None:
    from core.services.runtime_self_knowledge import _build_passive_inner_forces

    def item():
        out = _build_passive_inner_forces()
        found = [i for i in out.get("items", []) if i.get("id") == "boredom-state"]
        return found[0] if found else None

    boredom_engine.reset_boredom_state()
    none_item = item()
    assert none_item and "[no basis]" in none_item["detail"]
    now = datetime.now(UTC)
    boredom_engine.update_boredom_state(idle_hours=6.0, open_loop_count=0, source=HB, now=now)
    assert "[partial]" in item()["detail"]
    boredom_engine.update_boredom_state(tick_monotony=1, source=CAD, now=now)
    measured = item()  # measured calm-ish: 0.4+0.1 -> restless, no suffix
    assert measured and "[" not in measured["detail"]
