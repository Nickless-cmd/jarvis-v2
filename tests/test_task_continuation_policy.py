"""Every stop condition of the continuation policy, as a table; each row fails if its branch is removed."""
from __future__ import annotations

import dataclasses

import pytest

from core.services.task_continuation_policy import (
    CONTINUE, DEFAULT_MAX_WAVES, HARD_MAX_WAVES, NO_PROGRESS_LIMIT, STOP, Decision, Inputs, decide, max_waves_for,
)


def base(**over) -> Inputs:
    cont = {"enabled": True, "authorised_by": "owner-1", "waves": 0, "no_progress": 0, "max_waves": 5}
    fields = dict(switch_on=True, autonomous=False, exit_reason="completed", terminal_state="completed", task_status="running",
                  task_sleeping=False, continuation=cont, session_user="owner-1", gate_ok=True, gate_why="",
                  user_wrote_after_run_start=False, unknown_mutation=False, progress_made=None, wake_pending=False)
    fields.update(over)
    return Inputs(**fields)


def test_the_happy_path_continues():
    d = decide(base())
    assert d == Decision(CONTINUE, "open-authorised-task", no_progress=0, notable=False)


@pytest.mark.parametrize(
    "over, reason, notable",
    [
        ({"switch_on": False}, "kill-switch-off", False),
        ({"autonomous": True}, "autonomous-run", False),
        ({"exit_reason": "budget-opbrugt"}, "run-not-voluntary:budget-opbrugt", False),
        ({"exit_reason": "user-cancelled"}, "run-not-voluntary:user-cancelled", False),
        ({"exit_reason": "interrupted:boom"}, "run-not-voluntary:interrupted:boom", False),
        ({"terminal_state": "waiting_for_user"}, "run-state-waiting_for_user", False),
        ({"terminal_state": "cancelled"}, "run-state-cancelled", False),
        ({"terminal_state": "recovering"}, "run-state-recovering", False),
        ({"task_status": None}, "no-task", False),
        ({"continuation": {}}, "continuation-not-authorised", False),
        ({"continuation": {"enabled": False, "authorised_by": "owner-1"}}, "continuation-not-authorised", False),
        ({"task_status": "completed"}, "task-completed", False),
        ({"task_status": "dismissed"}, "task-dismissed", False),
        ({"task_status": "paused"}, "task-paused", False),
        ({"task_status": "blocked"}, "task-blocked", False),
        ({"task_status": "failed"}, "task-failed", False),
        ({"task_status": "pending"}, "task-pending", False),
        ({"task_sleeping": True}, "task-sleeping", False),
        ({"session_user": "someone-else"}, "authorisation-user-mismatch", True),
        ({"session_user": ""}, "authorisation-user-mismatch", True),
        ({"gate_ok": False, "gate_why": "mandat ugyldigt: revoked"}, "mandate-invalid: mandat ugyldigt: revoked", True),
        ({"user_wrote_after_run_start": True}, "user-active", False),
        ({"unknown_mutation": True}, "unknown-outcome", True),
        ({"wake_pending": True}, "wake-pending", False),
    ],
)
def test_every_stop_condition(over, reason, notable):
    d = decide(base(**over))
    assert (d.action, d.reason, d.notable) == (STOP, reason, notable)


def test_the_order_puts_the_cheap_global_stops_before_task_questions():
    # an autonomous run on a task that is also paused reports the run reason, not the task reason
    assert decide(base(autonomous=True, task_status="paused")).reason == "autonomous-run"
    # a forced exit is never turned into a continuation, however healthy the task is
    assert decide(base(exit_reason="forced-finalize-unverified")).reason.startswith("run-not-voluntary")
    # authority is checked before the user-activity and safety branches
    assert decide(base(gate_ok=False, gate_why="x", user_wrote_after_run_start=True)).reason.startswith("mandate-invalid")


def test_wave_cap_uses_the_task_value_but_never_exceeds_the_hard_cap():
    assert decide(base(continuation={"enabled": True, "authorised_by": "owner-1", "waves": 5, "max_waves": 5})).reason == "wave-cap"
    assert decide(base(continuation={"enabled": True, "authorised_by": "owner-1", "waves": 4, "max_waves": 5})).action == CONTINUE
    assert max_waves_for({"max_waves": 10_000}) == HARD_MAX_WAVES
    assert max_waves_for({}) == DEFAULT_MAX_WAVES
    assert max_waves_for({"max_waves": "nonsense"}) == DEFAULT_MAX_WAVES
    assert max_waves_for({"max_waves": 0}) == 0 and max_waves_for({"max_waves": -3}) == 0   # explicit "none"
    assert decide(base(continuation={"enabled": True, "authorised_by": "owner-1", "waves": 0, "max_waves": 0})).reason == "wave-cap"
    # a task that asks for more than the hard cap is stopped AT the hard cap
    cont = {"enabled": True, "authorised_by": "owner-1", "waves": HARD_MAX_WAVES, "max_waves": 99}
    assert decide(base(continuation=cont)).reason == "wave-cap"


def test_no_progress_is_counted_and_stops_at_the_limit():
    first = decide(base(progress_made=False, continuation={"enabled": True, "authorised_by": "owner-1", "waves": 1, "no_progress": 0}))
    assert (first.action, first.no_progress) == (CONTINUE, 1)
    second = decide(base(progress_made=False, continuation={"enabled": True, "authorised_by": "owner-1", "waves": 2, "no_progress": NO_PROGRESS_LIMIT - 1}))
    assert (second.action, second.reason, second.no_progress, second.notable) == (STOP, "no-progress", NO_PROGRESS_LIMIT, True)
    # real progress resets the counter
    reset = decide(base(progress_made=True, continuation={"enabled": True, "authorised_by": "owner-1", "waves": 2, "no_progress": 1}))
    assert (reset.action, reset.no_progress) == (CONTINUE, 0)


def test_inputs_and_decision_are_immutable():
    i = base()
    with pytest.raises(dataclasses.FrozenInstanceError):
        i.switch_on = False  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        decide(i).action = STOP  # type: ignore[misc]
