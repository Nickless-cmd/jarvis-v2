"""Tool handlers for Unified Inbox M2/M3 local reminders and optional opt-in mirror.

All operations enforce exact authenticated Chat/Code home and durable role.
``schedule_task`` requires explicit ``delivery_mode`` (``notify_only`` |
``wake_current_session``). External Google Tasks mirroring is opt-out by default
(zero remote calls) and executes only when explicitly opted in AND the exact
verified user's auth/config is proven; otherwise it returns typed ``unavailable``
with zero remote calls.
"""
from __future__ import annotations

from datetime import UTC, datetime
import logging
from typing import Any

logger = logging.getLogger(__name__)

_DISABLED_MIRROR: dict[str, Any] = {
    "status": "disabled",
    "mirrored": False,
    "opt_in": False,
    "reason": "opt_out_default",
}


def _mirror_text(result: dict[str, Any]) -> str:
    status = str(result.get("status") or "disabled")
    if status == "disabled":
        return ""
    if status == "mirrored":
        return " Google Tasks: mirrored."
    if status == "mirrored_untracked":
        return " Google Tasks: mirrored, but later edits and cancellation may not sync."
    if status == "cancelled":
        return " Google Tasks mirror cancelled."
    if status == "not_mirrored":
        return " No Google Tasks mirror existed."
    detail = str(result.get("error") or result.get("reason") or status)
    return f" Google Tasks mirror unavailable ({detail}); the local operation succeeded."


_APPROVED_MIRROR_AUTH_CHECKER = "verify_user_mirror_authorization"


def _verify_explicit_google_mirror_ready(owner_id: str, workspace: str) -> tuple[bool, str, Any | None]:
    """Prove exact user's explicit Google Tasks mirror auth/config via single approved contract."""
    if not owner_id or not workspace:
        return False, "missing_verified_owner", None
    try:
        from core.services import google_tasks_mirror
    except Exception:  # mirror-modulet kan ikke importeres → afvist med forklarende årsag
        return False, "google_tasks_mirror_unavailable", None

    checker = getattr(google_tasks_mirror, _APPROVED_MIRROR_AUTH_CHECKER, None)
    if not callable(checker):
        return False, "mirror_auth_contract_unavailable", None
    try:
        verdict = checker(owner_id=owner_id, workspace=workspace)
    except Exception as exc:  # mirror-auth-tjek fejlede → afvist med fejltypen som årsag
        return False, f"mirror_auth_check_failed:{type(exc).__name__}", None
    if (
        isinstance(verdict, dict)
        and verdict.get("authorized") is True
        and str(verdict.get("owner_id") or "") == owner_id
        and str(verdict.get("workspace") or "") == workspace
    ):
        return True, "ok", google_tasks_mirror
    reason = str(verdict.get("reason") or "mirror_auth_unproven") if isinstance(verdict, dict) else "mirror_auth_unproven"
    return False, reason, None


def _run_optional_google_mirror(
    *,
    action: str,
    opt_in: bool,
    owner_id: str,
    workspace: str,
    task_id: str,
    task: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute optional Google Tasks mirror ONLY on explicit opt-in with proven auth/config."""
    if not opt_in:
        return dict(_DISABLED_MIRROR)

    ready, reason, mod = _verify_explicit_google_mirror_ready(owner_id, workspace)
    if not ready or mod is None:
        return {
            "status": "unavailable",
            "mirrored": False,
            "opt_in": True,
            "reason": reason,
            "error": f"Explicit Google Tasks mirror unavailable ({reason}); no remote call made",
        }

    fn_name = {
        "create": "create_task_mirror",
        "update": "update_task_mirror",
        "cancel": "cancel_task_mirror",
    }.get(action, "")
    fn = getattr(mod, fn_name, None)
    if not callable(fn):
        return {
            "status": "unavailable",
            "mirrored": False,
            "opt_in": True,
            "reason": "mirror_operation_unavailable",
            "error": f"Google Tasks mirror missing {fn_name}; no remote call made",
        }

    try:
        raw = fn(owner_id, task_id) if action == "cancel" else fn(owner_id, task)
        result = dict(raw) if isinstance(raw, dict) else {"status": "error", "error": "invalid_mirror_response"}
        result["opt_in"] = True
        result["mirrored"] = result.get("status") in {"mirrored", "mirrored_untracked"}
    except Exception as exc:
        logger.warning("scheduled_tasks: explicit Google mirror failed after local success", exc_info=True)
        result = {
            "status": "error",
            "mirrored": False,
            "opt_in": True,
            "reason": "google_tasks_internal_error",
            "error": f"google_tasks_internal_error: {exc}",
        }

    try:
        from core.runtime.db_scheduled_tasks import update_scheduled_task_mirror_status

        update_scheduled_task_mirror_status(
            task_id,
            mirror_status=str(result.get("status") or "error"),
            updated_at=datetime.now(UTC).isoformat(),
        )
    except Exception:  # best-effort: mirror-status kan ikke gemmes; selve resultatet returneres uændret
        pass
    return result


def _require_owner_native_scope() -> dict[str, Any] | None:
    """Enforce owner-only native reminder handlers consistent with the tool catalog."""
    from core.runtime.db_inbox_decisions import capture_verified_decision_scope

    scope, durable_role = capture_verified_decision_scope()
    if scope is None or not durable_role:
        return {
            "status": "denied",
            "reason": "unauthenticated_or_invalid_home",
            "error": "Authenticated exact Chat/Code home and durable owner role are required",
        }
    if durable_role != "owner":
        return {
            "status": "denied",
            "reason": "owner_role_required",
            "error": "Reminder native tools require the durable owner role",
        }
    return None


def _extract_optional_delivery_mode(args: dict[str, Any]) -> tuple[str | None, dict[str, Any] | None]:
    """Read native ``delivery`` field (or non-conflicting legacy key)."""
    candidates: list[str] = []
    for key in ("delivery", "delivery_mode", "delivery_choice"):
        val = args.get(key)
        if val is not None and str(val).strip():
            candidates.append(str(val).strip())
    if not candidates:
        return None, None
    if len(set(candidates)) > 1:
        return None, {
            "status": "error",
            "reason": "conflicting_delivery_mode",
            "error": "Conflicting delivery values supplied",
        }
    return candidates[0], None


def _extract_delivery_mode(args: dict[str, Any]) -> tuple[str | None, dict[str, Any] | None]:
    """Require unambiguous ``delivery`` choice ('notify_only' | 'wake_current_session')."""
    mode, err = _extract_optional_delivery_mode(args)
    if err is not None:
        return None, err
    if not mode:
        return None, {
            "status": "error",
            "reason": "delivery_mode_required",
            "error": "delivery is required ('notify_only' or 'wake_current_session')",
        }
    return mode, None


def _exec_schedule_task(args: dict[str, Any]) -> dict[str, Any]:
    """Schedule an exact-home reminder after ``delay_minutes`` with explicit delivery choice."""
    denied = _require_owner_native_scope()
    if denied is not None:
        return denied
    focus = str(args.get("focus") or "").strip()
    if not focus:
        return {"status": "error", "reason": "focus_required", "error": "focus is required"}

    raw_delay = args.get("delay_minutes")
    if isinstance(raw_delay, bool):
        return {"status": "error", "reason": "invalid_delay_minutes", "error": "delay_minutes must be an integer"}
    try:
        delay_minutes = int(raw_delay)
    except (TypeError, ValueError):  # ikke et heltal → fejlsvar invalid_delay_minutes
        return {"status": "error", "reason": "invalid_delay_minutes", "error": "delay_minutes must be an integer"}
    if delay_minutes < 1:
        return {"status": "error", "reason": "invalid_delay_minutes", "error": "delay_minutes must be at least 1"}

    delivery_mode, mode_err = _extract_delivery_mode(args)
    if mode_err is not None or delivery_mode is None:
        return mode_err or {"status": "error", "reason": "delivery_mode_required", "error": "delivery_mode is required"}

    raw_mirror = args.get("mirror_google_tasks", False)
    if not isinstance(raw_mirror, bool):
        return {
            "status": "error",
            "reason": "invalid_mirror_google_tasks",
            "error": "mirror_google_tasks must be a boolean",
        }
    mirror_opt_in = raw_mirror is True

    supplied_session = str(args.get("session_id") or "").strip()
    try:
        from core.services.scheduled_tasks import push_scheduled_task

        result = push_scheduled_task(
            focus=focus,
            delay_minutes=delay_minutes,
            delivery_mode=delivery_mode,
            session_id=supplied_session,
            mirror_google_tasks=mirror_opt_in,
        )
        if result.get("status") != "ok":
            return result

        task_id = str(result.get("task_id") or "")
        home = result.get("home") or {}
        mirror = _run_optional_google_mirror(
            action="create",
            opt_in=mirror_opt_in and not bool(result.get("deduplicated")),
            owner_id=str(home.get("owner_id") or ""),
            workspace=str(home.get("workspace") or ""),
            task_id=task_id,
            task=result.get("task") if isinstance(result.get("task"), dict) else result,
        )

        run_at = str(result.get("run_at") or "")
        effective_due = str(result.get("effective_due") or run_at)
        tz_name = str(result.get("timezone") or "UTC")
        base_text = str(
            result.get("text")
            or (
                f"Scheduled {task_id} in {delay_minutes} min [{delivery_mode}] "
                f"in {home.get('domain', '')}/{home.get('session_id', '')}: "
                f"{focus} (due {effective_due} {tz_name})"
            )
        )
        payload: dict[str, Any] = {
            "status": "ok",
            "task_id": task_id,
            "occurrence_id": result.get("occurrence_id"),
            "authority_ref": result.get("authority_ref"),
            "revision": result.get("revision"),
            "focus": result.get("focus") or focus,
            "delay_minutes": delay_minutes,
            "run_at": run_at,
            "effective_due": effective_due,
            "timezone": tz_name,
            "expires_at": result.get("expires_at"),
            "delivery": delivery_mode,
            "delivery_mode": delivery_mode,
            "wake_allowed": bool(result.get("wake_allowed")),
            "home": home,
            "session_id": result.get("session_id"),
            "dispatch_state": result.get("dispatch_state") or "pending",
            "deduplicated": bool(result.get("deduplicated")),
            "google_tasks": mirror,
            "text": f"{base_text}{_mirror_text(mirror)}",
        }
        try:
            from core.services.peak_hours import tilfoej_booking_varsel

            return tilfoej_booking_varsel(payload, run_at)
        except Exception:  # peak-varsel er kun pynt → ved fejl returneres payload uændret
            return payload
    except Exception as exc:
        logger.warning("scheduled_tasks: could not schedule local reminder", exc_info=True)
        return {"status": "error", "reason": "internal_error", "error": str(exc)}


def _exec_list_scheduled_tasks(_args: dict[str, Any]) -> dict[str, Any]:
    """List reminders strictly scoped to the verified current Chat/Code home."""
    denied = _require_owner_native_scope()
    if denied is not None:
        return {
            **denied,
            "pending_count": 0,
            "pending": [],
            "registered": [],
            "accepted": [],
            "recently_fired": [],
        }
    try:
        from core.services.scheduled_tasks import get_scheduled_tasks_state

        state = get_scheduled_tasks_state()
    except Exception as exc:
        logger.warning("scheduled_tasks: could not list local reminders", exc_info=True)
        return {"status": "error", "reason": "internal_error", "error": str(exc)}

    if state.get("status") != "ok":
        return {
            "status": state.get("status") or "denied",
            "reason": state.get("reason") or "unauthenticated_or_invalid_home",
            "error": "Authenticated exact Chat/Code home is required to list reminders",
            "pending_count": 0,
            "pending": [],
            "registered": [],
            "accepted": [],
            "recently_fired": [],
        }

    pending = state.get("pending") or []
    registered = state.get("registered") or []
    accepted = state.get("accepted") or []
    completed = state.get("recently_fired") or []
    lines: list[str] = []
    if pending:
        lines.append(f"Pending ({len(pending)}):")
        for task in pending:
            lines.append(
                f"  [{task.get('task_id','')}] ({task.get('delivery_mode','')}, rev {task.get('revision', 0)}) "
                f"{task.get('focus','')} — due {task.get('run_at','')}"
            )
    else:
        lines.append("No pending scheduled tasks.")
    if registered:
        lines.append(f"Registered in inbox ({len(registered)}):")
        for task in registered:
            lines.append(
                f"  [{task.get('task_id','')}] {task.get('focus','')} — registered {task.get('registered_at','')}"
            )
    if accepted:
        lines.append(f"Active/accepted ({len(accepted)}):")
        for task in accepted:
            lines.append(
                f"  [{task.get('task_id','')}] {task.get('focus','')} — run {task.get('accepted_run_id','')}"
            )
    if completed:
        lines.append(f"Recently completed/notified ({len(completed)}):")
        for task in completed:
            stamp = task.get("terminal_at") or task.get("notified_at") or task.get("fired_at") or ""
            lines.append(
                f"  [{task.get('task_id','')}] ({task.get('status','')}) {task.get('focus','')} — {stamp}"
            )
    return {
        "status": "ok",
        "home": state.get("home"),
        "pending_count": len(pending),
        "pending": pending,
        "registered": registered,
        "accepted": accepted,
        "recently_fired": completed,
        "recent_failed": state.get("recent_failed") or [],
        "text": "\n".join(lines),
    }


def _exec_cancel_task(args: dict[str, Any]) -> dict[str, Any]:
    """Cancel a reminder within exact authenticated home/role and claim fence."""
    denied = _require_owner_native_scope()
    if denied is not None:
        return denied
    task_id = str(args.get("task_id") or "").strip()
    if not task_id:
        return {"status": "error", "reason": "task_id_required", "error": "task_id is required"}
    try:
        from core.services.scheduled_tasks import cancel_scheduled_task_scoped

        res = cancel_scheduled_task_scoped(task_id)
    except Exception as exc:
        logger.warning("scheduled_tasks: could not cancel local reminder", exc_info=True)
        return {"status": "error", "reason": "internal_error", "error": str(exc)}

    if res.get("cancelled"):
        task = res.get("task") or {}
        mirror = _run_optional_google_mirror(
            action="cancel",
            opt_in=bool(task.get("mirror_opt_in")),
            owner_id=str(task.get("owner_id") or ""),
            workspace=str(task.get("workspace") or ""),
            task_id=task_id,
            task=task,
        )
        return {
            "status": "ok",
            "task_id": task_id,
            "google_tasks": mirror,
            "text": f"Task {task_id} cancelled.{_mirror_text(mirror)}",
        }
    return {
        "status": res.get("status") or "error",
        "reason": res.get("reason") or "cancel_failed",
        "error": res.get("error") or f"Task {task_id!r} could not be cancelled",
    }


def _exec_edit_task(args: dict[str, Any]) -> dict[str, Any]:
    """Edit a pending un-registered reminder in exact current home with revision increment."""
    denied = _require_owner_native_scope()
    if denied is not None:
        return denied
    task_id = str(args.get("task_id") or "").strip()
    if not task_id:
        return {"status": "error", "reason": "task_id_required", "error": "task_id is required"}

    if any(args.get(k) is not None for k in ("session_id", "owner_id", "domain", "workspace", "home")):
        return {
            "status": "error",
            "reason": "unsupported_rebind_requires_explicit_repair",
            "error": "Changing reminder home/binding is not supported via edit; explicit repair or cancel+reschedule is required",
        }

    focus = args.get("focus")
    delay_minutes = args.get("delay_minutes")
    delivery_mode, mode_err = _extract_optional_delivery_mode(args)
    if mode_err is not None:
        return mode_err
    if focus is None and delay_minutes is None and delivery_mode is None:
        return {
            "status": "error",
            "reason": "no_edit_fields",
            "error": "Provide at least one of: focus, delay_minutes, delivery",
        }

    parsed_delay: int | None = None
    if delay_minutes is not None:
        if isinstance(delay_minutes, bool):
            return {"status": "error", "reason": "invalid_delay_minutes", "error": "delay_minutes must be an integer"}
        try:
            parsed_delay = int(delay_minutes)
        except (TypeError, ValueError):  # ikke et heltal → fejlsvar invalid_delay_minutes
            return {"status": "error", "reason": "invalid_delay_minutes", "error": "delay_minutes must be an integer"}

    try:
        from core.services.scheduled_tasks import edit_scheduled_task

        result = edit_scheduled_task(
            task_id,
            focus=str(focus).strip() if focus is not None else None,
            delay_minutes=parsed_delay,
            delivery_mode=str(delivery_mode).strip() if delivery_mode is not None else None,
        )
        if result.get("status") != "ok" or not isinstance(result.get("task"), dict):
            return result
        task = result["task"]
        mirror = _run_optional_google_mirror(
            action="update",
            opt_in=bool(task.get("mirror_opt_in")),
            owner_id=str(task.get("owner_id") or ""),
            workspace=str(task.get("workspace") or ""),
            task_id=task_id,
            task=task,
        )
        result["google_tasks"] = mirror
        result["text"] = f"{result.get('text', '')}{_mirror_text(mirror)}"
        return result
    except Exception as exc:
        logger.warning("scheduled_tasks: could not edit local reminder", exc_info=True)
        return {"status": "error", "reason": "internal_error", "error": str(exc)}


__all__ = [
    "_exec_schedule_task",
    "_exec_list_scheduled_tasks",
    "_exec_cancel_task",
    "_exec_edit_task",
]
