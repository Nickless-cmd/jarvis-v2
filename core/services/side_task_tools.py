"""Tool definitions and LLM tool executors for side tasks.

Extracted from ``core/services/side_tasks.py`` under the Boy Scout Rule so
tool-schema definitions and thin argument-dispatch wrappers live separately
from side-task persistence and lifecycle state transitions. All symbols are
re-exported by ``core.services.side_tasks`` for full backwards compatibility.
"""
from __future__ import annotations

from typing import Any

from core.services.side_task_lifecycle import ACTIVE_STATUSES, TERMINAL_STATUSES

_TERMINALE = TERMINAL_STATUSES


def _exec_flag_side_task(args: dict[str, Any]) -> dict[str, Any]:
    from core.services import side_tasks
    from core.services.session_context_resolve import aktiv_session_id, aktivt_run_id

    session_id = str(args.get("session_id") or aktiv_session_id("") or "")
    # Fælles felter til begge grene (budget + not_before): finding-grenen tabte
    # dem tavst (4/11 budget, 27/11-2026 not_before).
    budget = {"autonomy_mode": str(args.get("autonomy_mode") or "none"),
              "max_minutes": args.get("max_minutes") or 20,
              "max_tool_calls": args.get("max_tool_calls") or 12,
              "not_before": str(args.get("not_before") or "")}
    if args.get("finding_kind"):
        from core.services.run_finding_accounting import record_finding
        return record_finding(
            kind=str(args.get("finding_kind") or ""),
            disposition=str(args.get("disposition") or "side_task"),
            path=str(args.get("path") or ""),
            behavior=str(args.get("behavior") or ""),
            evidence=str(args.get("evidence") or ""),
            title=str(args.get("title") or ""),
            next_step=str(args.get("prompt") or ""),
            reason=str(args.get("reason") or ""),
            run_id=str(aktivt_run_id("") or ""), session_id=session_id,
            finding_key=str(args.get("finding_key") or ""),
            existing_side_task_id=str(args.get("existing_side_task_id") or ""),
            **budget,
        )
    return side_tasks.flag(
        title=str(args.get("title") or ""),
        prompt=str(args.get("prompt") or ""),
        tldr=str(args.get("tldr") or ""),
        session_id=session_id,
        finding_key=str(args.get("finding_key") or ""),
        evidence=str(args.get("evidence") or ""),
        **budget,
    )


def _exec_list_side_tasks(_args: dict[str, Any]) -> dict[str, Any]:
    from core.services import side_tasks

    from core.services import task_continuation

    from core.tools.tool_scoping import current_tool_scope
    principal = None
    try:
        from core.services.flade_action_manifest import enabled
        from core.services.agentic_checkpoints import _unclassified_checkpoint_restricted
        if _unclassified_checkpoint_restricted() or (current_tool_scope() == 'chat' and enabled()):
            from core.services.attachment_authorization import current_verified_principal
            from core.identity.workspace_context import current_user_id
            principal = current_verified_principal()
            if not principal or principal != current_user_id():
                return {'status': 'error', 'error': 'Sideopgaverne er ikke tilgængelige.'}
    except Exception:
        return {'status': 'error', 'error': 'Sideopgaverne er ikke tilgængelige.'}
    items = []
    for item in side_tasks.list_open():
        if principal is not None and item.get('owner_user_id') != principal:
            continue
        line = task_continuation.status_line(item)
        items.append({**item, "fortsaettelse": line} if line else item)
    result = {"status": "ok", "side_tasks": items, "count": len(items)}
    try:
        from core.services.registered_tool_cards import remember_native
        remember_native('list_side_tasks', result)
    except Exception:
        # A presentation proof is optional and must not alter model data.
        pass
    return result


def _exec_dismiss_side_task(args: dict[str, Any]) -> dict[str, Any]:
    from core.services import side_tasks

    # `decision` er valgfri, så gamle kald uden den stadig betyder «drop den».
    # Med decision=completed kan Jarvis afslutte en opgave han har LAVET, uden
    # et nyt værktøj i det store register (simple_tools.py er over grænsen).
    decision = str(args.get("decision") or "dismissed").strip().lower()
    if decision not in _TERMINALE:
        return {"status": "error", "error": "decision must be 'completed' or 'dismissed'"}
    return side_tasks.resolve(str(args.get("side_task_id") or ""), decision=decision,
                              bevis=str(args.get("bevis") or ""),
                              reason=str(args.get("reason") or ""))


def _exec_activate_side_task(args: dict[str, Any]) -> dict[str, Any]:
    from core.services import side_tasks
    from core.services.session_context_resolve import aktiv_session_id, aktivt_run_id

    decision = str(args.get("status") or "running").strip().lower()
    if decision not in {"queued", "activated", "running", "paused", "blocked", "failed"}:
        return {"status": "error", "error": "unknown open side-task status"}
    sid = str(args.get("side_task_id") or "")
    result = side_tasks.resolve(sid, decision=decision,
                                arbejds_session=(str(args.get("session_id") or aktiv_session_id("") or "") or None)
                                if decision in ACTIVE_STATUSES else None,
                                arbejds_run_id=(str(args.get("run_id") or aktivt_run_id("") or "") or None)
                                if decision in ACTIVE_STATUSES else None,
                                reason=str(args.get("reason") or ""),
                                lukket_af="jarvis")
    if result.get("status") != "ok":
        return result
    if "next_step" in args:
        side_tasks.set_next_step(sid, str(args.get("next_step") or ""))
    if "continue_in_session" in args:
        result["continuation"] = _set_continuation(sid, decision, args, aktiv_session_id, aktivt_run_id)
    return result


def _set_continuation(sid: str, decision: str, args: dict[str, Any], aktiv_session_id, aktivt_run_id) -> dict[str, Any]:
    """Switch bounded in-session continuation on/off. The actor is the session's authenticated user (runtime), never an argument."""
    from core.services import task_continuation

    if not args.get("continue_in_session"):
        return task_continuation.disable(sid, reason=str(args.get("reason") or "")[:120])
    if decision not in ACTIVE_STATUSES:
        return {"status": "error", "error": "fortsættelse kan kun godkendes for en aktiv opgave (status running/activated)"}
    try:
        from core.identity.workspace_context import current_user_id
        actor = str(current_user_id() or "")
    except Exception:
        actor = ""
    # The session and the run come from the runtime context ONLY. A model-supplied `session_id` could name any conversation (and the task
    # binding made from that same argument would then "match" it), so it is deliberately ignored here.
    return task_continuation.enable(
        sid, session_id=str(aktiv_session_id("") or ""), actor_user_id=actor,
        scope=str(args.get("scope") or ""), max_waves=(int(args["max_waves"]) if args.get("max_waves") is not None else None),
        via_run_id=str(aktivt_run_id("") or ""))


def _exec_update_side_task(args: dict[str, Any]) -> dict[str, Any]:
    """Ret en åben sideopgave på plads — id og finding_key bevares.

    Ingen mode-gate her: tilgængeligheden i chat og code afgøres kun af
    scope-listerne i tool_scoping (samme som flag/dismiss). Redigering er ikke
    farligere end oprettelse, og at tvinge dismiss+ny tabte historik.
    """
    from core.services import side_tasks

    felter = {k: v for k, v in args.items() if k in side_tasks._REDIGERBARE_FELTER
              or k in ("max_minutes", "max_tool_calls")}
    if not felter:
        return {"status": "error", "error": "ingen felter at rette"}
    return side_tasks.opdater(str(args.get("side_task_id") or ""), **felter)


def _exec_snooze_side_task(args: dict[str, Any]) -> dict[str, Any]:
    """Udskyd en sideopgave til et tidspunkt (16/10-2026).

    Adskilt fra `activate_side_task` med vilje: en udskydelse er ikke en status.
    Opgaven er stadig `pending`/`queued` — den har bare en tid før den må tages
    op, og den tid er et FELT, ikke en tilstand.
    """
    from core.services import side_tasks

    return side_tasks.snooze(
        str(args.get("side_task_id") or ""),
        until=str(args.get("until") or ""),
        reason=str(args.get("reason") or ""),
    )


def _exec_wake_side_task(args: dict[str, Any]) -> dict[str, Any]:
    """Væk en sovende opgave før tid — modstykket til `snooze`."""
    from core.services import side_tasks

    return side_tasks.vaagn(
        str(args.get("side_task_id") or ""),
        reason=str(args.get("reason") or ""),
    )


SIDE_TASK_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "flag_side_task",
            "description": (
                "Capture a tangential thing-to-do without derailing the current "
                "task. Use this when you notice something during your main work "
                "that should be addressed later. For an unresolved test gap, "
                "set finding_kind='coverage_gap', disposition, path, behavior, "
                "evidence, and a concrete next step in prompt. Record fixed or "
                "declined findings with the same fields and a reason. A new "
                "relevant failing test must be fixed in current work, never "
                "deferred through a side task."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Short imperative phrase, e.g. 'Fix stale README badge'."},
                    "prompt": {"type": "string", "description": "Self-contained instructions; the picker won't have your context."},
                    "tldr": {"type": "string", "description": "Plain-English 1-2 sentence summary for the user."},
                    "session_id": {"type": "string"},
                    "finding_kind": {"type": "string", "enum": ["coverage_gap", "new_test_failure", "preexisting_test_failure", "other"]},
                    "disposition": {"type": "string", "enum": ["side_task", "fixed_now", "existing_side_task", "declined", "blocked"]},
                    "path": {"type": "string"},
                    "behavior": {"type": "string"},
                    "evidence": {"type": "string"},
                    "reason": {"type": "string"},
                    "finding_key": {"type": "string"},
                    "existing_side_task_id": {"type": "string"},
                    "not_before": {"type": "string",
                                   "description": "Optional ISO 8601 timestamp: the task sleeps until then and a self-wakeup is booked for that moment."},
                    "autonomy_mode": {
                        "type": "string", "enum": ["none", "inspect", "local_write"],
                        "description": (
                            "Explicit autonomous eligibility. Default none keeps this a reminder. "
                            "inspect may gather evidence; local_write may use already-approved local write tools."
                        ),
                    },
                    "max_minutes": {"type": "integer", "minimum": 5, "maximum": 60},
                    "max_tool_calls": {"type": "integer", "minimum": 3, "maximum": 40},
                },
                "required": ["title", "prompt"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_side_tasks",
            "description": "List open side-tasks — pending, queued and active — across all sessions.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_side_task",
            "description": (
                "Edit an OPEN side-task in place (fix a title, sharpen the prompt, change "
                "budget/autonomy/not_before) instead of dismiss + flag again — id, "
                "finding_key and history are kept, and the edit is traced in "
                "`redigeringer`. Pass only the fields to change. Refused for closed "
                "(completed/dismissed) tasks and for tasks a run is working on right "
                "now. Same edit twice is a no-op. Status is NOT editable here."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "side_task_id": {"type": "string"},
                    "title": {"type": "string"}, "prompt": {"type": "string"},
                    "tldr": {"type": "string"}, "path": {"type": "string"},
                    "behavior": {"type": "string"}, "evidence": {"type": "string"},
                    "not_before": {"type": "string",
                                   "description": "ISO timestamp; empty string clears it."},
                    "autonomy_mode": {"type": "string"},
                    "max_minutes": {"type": "integer"},
                    "max_tool_calls": {"type": "integer"},
                },
                "required": ["side_task_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "dismiss_side_task",
            "description": (
                "Close a flagged side-task. decision='completed' when it has been done "
                "and you can say WHAT was done; decision='dismissed' (default) when the "
                "user said no or it's no longer relevant. Both are REFUSED without their "
                "reason: completed needs `bevis`, dismissed needs `reason`. A closure that "
                "carries no justification is what let a MEMORY section keep claiming "
                "'still open' about work that was already finished. Closed tasks "
                "disappear from the prompt and from Desk and cannot be reopened."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "side_task_id": {"type": "string"},
                    "decision": {"type": "string", "enum": ["completed", "dismissed"],
                                 "description": "completed = done; dismissed = dropped (default)."},
                    "bevis": {"type": "string",
                              "description": "REQUIRED for decision='completed': what was actually done, concretely — commit, file, or measured result."},
                    "reason": {"type": "string",
                               "description": "REQUIRED for decision='dismissed': why the task will not be solved."},
                },
                "required": ["side_task_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "activate_side_task",
            "description": (
                "Update an open side-task lifecycle. Use running immediately when work "
                "actually begins; paused, blocked and failed REQUIRE a concrete reason. "
                "queued releases active ownership. Include session_id and run_id for active work. "
                "Record next_step (the next concrete step) while you work. Set continue_in_session ONLY when the owner asked you "
                "to keep going on this task without typing 'continue': it switches on bounded automatic continuation in THIS "
                "conversation (at most max_waves, default 5); it is never new mandate, budget or approval, and the owner can pause it."
            ),
            "parameters": {
                "type": "object",
                "properties": {"side_task_id": {"type": "string"},
                               "status": {"type": "string", "enum": ["queued", "activated", "running", "paused", "blocked", "failed"]},
                               "session_id": {"type": "string"}, "run_id": {"type": "string"},
                               "reason": {"type": "string", "description": "Required for paused, blocked and failed."},
                               "next_step": {"type": "string", "description": "The next concrete step of the task."},
                               "continue_in_session": {"type": "boolean", "description": "Owner-requested automatic continuation in this conversation."},
                               "max_waves": {"type": "integer", "description": "Upper bound of automatic continuations (1-10)."},
                               "scope": {"type": "string", "description": "What the owner accepted; shown in every continuation."}},
                "required": ["side_task_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "snooze_side_task",
            "description": (
                "Postpone a flagged side-task until a future time: it stays OPEN "
                "and visible, is marked as sleeping, and a self-wakeup is booked "
                "for `until` so you are actually reminded. Use for 'not before "
                "Tuesday', 'after the deploy'. An `activated` task cannot be "
                "snoozed — queue it first. `until` must be an ISO timestamp in the "
                "FUTURE. Snoozing is NOT a dismissal: use dismiss_side_task when "
                "the task will not be solved at all."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "side_task_id": {"type": "string"},
                    "until": {"type": "string",
                              "description": "ISO 8601 timestamp in the future, e.g. 2026-10-20T09:00:00+02:00."},
                    "reason": {"type": "string",
                               "description": "Optional: why it is postponed."},
                },
                "required": ["side_task_id", "until"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "wake_side_task",
            "description": (
                "Wake a sleeping side-task BEFORE its time — clears `not_before` "
                "and cancels the booked wakeup. Use when the reason for the "
                "postponement no longer holds."
            ),
            "parameters": {
                "type": "object",
                "properties": {"side_task_id": {"type": "string"},
                               "reason": {"type": "string"}},
                "required": ["side_task_id"],
            },
        },
    },
]
