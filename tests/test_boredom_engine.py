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

from core.services import boredom_engine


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
