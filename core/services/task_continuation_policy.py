"""Pure decision: may an open, authorised multi-step task continue in the same conversation after a run ended?

No I/O. Every exit path of a visible run asks the same question through `decide`, and the answer always carries a reason
that is stored on the task and shown to the owner — so a continuation that did not happen can be explained without reading code.

Measured first (7-8/12-2026, 3 days of production): 97.8 % of agentic loop exits were `completed` — the model ended its own turn
(median 12 rounds) — and only 2.2 % were forced (round cap 45, truncation, pending tool intent). So the cap-driven recovery that
already exists (`visible_terminal_policy` + the recovery dispatcher) is not what makes an owner type "continue"; a voluntary end
with known next steps is. This policy therefore handles ONLY voluntary completions; every forced or failed exit stays with the
existing recovery.

Automatic continuation is never a new mandate, a budget increase or an approval of anything destructive. It is a conditional
re-entry into work the owner already authorised, re-checked at staging time AND again at dispatch time.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Final

CONTINUE: Final = "continue"
STOP: Final = "stop"

#: Statuses in which a task counts as "being worked on in this conversation".
ACTIVE_TASK_STATUSES: Final[frozenset[str]] = frozenset({"activated", "running"})

DEFAULT_MAX_WAVES: Final = 5
#: Whatever a task asks for, never more than this many automatic waves without the owner typing.
HARD_MAX_WAVES: Final = 10
#: Consecutive waves that executed no tool at all before the runtime stops and pauses the task.
NO_PROGRESS_LIMIT: Final = 2


@dataclass(frozen=True, slots=True)
class Inputs:
    switch_on: bool                      # kill switch
    autonomous: bool                     # an autonomous run has its own cadence and budget
    exit_reason: str                     # the loop's own exit reason ("completed" = the model ended its turn)
    terminal_state: str                  # TerminalDecision.state value for this segment
    task_status: str | None              # status of the side task bound to this conversation; None = no such task
    task_sleeping: bool
    continuation: dict[str, Any]         # the task's persisted `continuation` object ({} = never authorised)
    session_user: str
    gate_ok: bool                        # side_tasks.dispatch_gate: mandate/authorisation valid RIGHT NOW
    gate_why: str
    user_wrote_after_run_start: bool
    unknown_mutation: bool               # a mutating tool call in this run ended with an unknown outcome
    progress_made: bool | None           # did the wave that just ended execute any tool? None = not a wave
    wake_pending: bool                   # a continuation for this task is already staged or running


@dataclass(frozen=True, slots=True)
class Decision:
    action: str                          # CONTINUE | STOP
    reason: str
    no_progress: int = 0                 # the consecutive no-progress count AFTER this decision
    #: True when the stop is something the owner should be told about (a blocked task), not a quiet "nothing to do".
    notable: bool = False


def _stop(reason: str, *, notable: bool = False, no_progress: int = 0) -> Decision:
    return Decision(STOP, reason, no_progress=no_progress, notable=notable)


def max_waves_for(continuation: dict[str, Any]) -> int:
    """Missing/unparseable -> the default; an explicit 0 (or less) means NO automatic waves; never above the hard cap."""
    raw = continuation.get("max_waves")
    if raw is None:
        return DEFAULT_MAX_WAVES
    try:
        wanted = int(raw)
    except (TypeError, ValueError):  # a task value that cannot be parsed counts as absent: the default applies
        return DEFAULT_MAX_WAVES
    return max(0, min(wanted, HARD_MAX_WAVES))


def decide(i: Inputs) -> Decision:
    """Order matters: cheap global stops first, then what the run was, then the task, then authority, then safety, then budget."""
    if not i.switch_on:
        return _stop("kill-switch-off")
    if i.autonomous:
        return _stop("autonomous-run")
    if i.exit_reason != "completed":
        # budget-opbrugt, completed-truncated, forced-finalize-unverified, interrupted:*, user-cancelled … are owned by the
        # existing recovery path (or by the user). Starting a second continuation mechanism there would double-run.
        return _stop(f"run-not-voluntary:{i.exit_reason or 'unknown'}")
    if i.terminal_state != "completed":
        return _stop(f"run-state-{i.terminal_state}")       # waiting_for_user, cancelled, recovering, failed_terminal
    if i.task_status is None:
        return _stop("no-task")
    if not i.continuation.get("enabled"):
        return _stop("continuation-not-authorised")
    if i.task_status not in ACTIVE_TASK_STATUSES:
        # completed/dismissed = delivered or abandoned; paused/blocked/failed = owner stop or a real blocker. Never wake those.
        return _stop(f"task-{i.task_status}")
    if i.task_sleeping:
        return _stop("task-sleeping")
    authorised_by = str(i.continuation.get("authorised_by") or "")
    if not authorised_by or authorised_by != i.session_user:
        # The authorisation belongs to one person. A conversation that now belongs to someone else does not inherit it.
        return _stop("authorisation-user-mismatch", notable=True)
    if not i.gate_ok:
        return _stop(f"mandate-invalid: {i.gate_why}"[:200], notable=True)
    if i.user_wrote_after_run_start:
        return _stop("user-active")                           # a new user message always wins
    if i.unknown_mutation:
        return _stop("unknown-outcome", notable=True)         # never auto-continue (and so never auto-retry) an unknown effect
    if i.wake_pending:
        return _stop("wake-pending")
    waves = int(i.continuation.get("waves") or 0)
    if waves >= max_waves_for(i.continuation):
        return _stop("wave-cap", notable=True)
    previous = int(i.continuation.get("no_progress") or 0)
    if i.progress_made is False:
        no_progress = previous + 1
        if no_progress >= NO_PROGRESS_LIMIT:
            return _stop("no-progress", notable=True, no_progress=no_progress)
        return Decision(CONTINUE, "continue-after-quiet-wave", no_progress=no_progress)
    return Decision(CONTINUE, "open-authorised-task", no_progress=0)
