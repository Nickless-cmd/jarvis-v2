"""Scheduled reminders service — Unified Inbox M2/M3 exact-home reminder lifecycle.

Reuses the existing ``scheduled_tasks`` table and 60s background poller.
Every booking validates authenticated Chat/Code home, durable role/workspace,
and explicit ``delivery_mode`` (``notify_only`` | ``wake_current_session``)
before persistence. The due poller only performs canonical gateway registration
(for ``wake_current_session``) or exact client notification (for ``notify_only``);
it never starts runs directly, never infers owners/sessions, and parks legacy
unbound rows.
"""
from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime, timedelta
from typing import Any, Callable
from uuid import uuid4
from zoneinfo import ZoneInfo

from core.runtime import db_scheduled_tasks as db_st

logger = logging.getLogger(__name__)

_POLL_INTERVAL_SECONDS = 60
_poller_thread: threading.Thread | None = None
_poller_stop = threading.Event()

_MAX_PENDING_TASKER = 20
_TASK_EXPIRY_HOURS = 24
_DEFAULT_TIMEZONE = "Europe/Copenhagen"


def _effective_due_and_timezone(dt_utc: datetime) -> tuple[str, str]:
    try:
        tz = ZoneInfo(_DEFAULT_TIMEZONE)
        return dt_utc.astimezone(tz).isoformat(), _DEFAULT_TIMEZONE
    except Exception:  # tidszone kan ikke slås op → fald tilbage til UTC
        return dt_utc.astimezone(UTC).isoformat(), "UTC"


def _format_due_from_iso(run_at_iso: str, stored_tz: str = "") -> tuple[str, str]:
    try:
        dt = datetime.fromisoformat(run_at_iso)
        if dt.tzinfo is None:
            return run_at_iso, stored_tz or "UTC"
        tz_name = stored_tz or _DEFAULT_TIMEZONE
        try:
            tz = ZoneInfo(tz_name)
            return dt.astimezone(tz).isoformat(), tz_name
        except Exception:  # gemt tidszone ukendt → fald tilbage til UTC
            return dt.astimezone(UTC).isoformat(), "UTC"
    except (TypeError, ValueError):  # ugyldigt tidsformat → returnér rå værdi uændret
        return run_at_iso, stored_tz or "UTC"


def _home_dict_from_task(task: dict[str, Any]) -> dict[str, str]:
    return {
        "owner_id": str(task.get("owner_id") or ""),
        "domain": str(task.get("domain") or ""),
        "session_id": str(task.get("session_id") or ""),
        "workspace": str(task.get("workspace") or ""),
        "workspace_kind": str(task.get("workspace_kind") or ""),
        "workspace_root": str(task.get("workspace_root") or ""),
    }


def _schedule_response(task: dict[str, Any], *, delay_minutes: int, deduplicated: bool) -> dict[str, Any]:
    run_at = str(task.get("run_at") or "")
    effective_due, tz_name = _format_due_from_iso(run_at, str(task.get("due_timezone") or ""))
    delivery_mode = str(task.get("delivery_mode") or "")
    return {
        "status": "ok",
        "task_id": task.get("task_id"),
        "occurrence_id": task.get("occurrence_id"),
        "authority_ref": task.get("authority_ref"),
        "revision": int(task.get("revision") or 0),
        "focus": task.get("focus"),
        "run_at": run_at,
        "effective_due": effective_due,
        "timezone": tz_name,
        "expires_at": task.get("expires_at"),
        "delay_minutes": delay_minutes,
        "delivery_mode": delivery_mode,
        "wake_allowed": delivery_mode == "wake_current_session",
        "home": _home_dict_from_task(task),
        "session_id": task.get("session_id"),
        "dispatch_state": task.get("dispatch_state") or "pending",
        "deduplicated": deduplicated,
        "task": task,
    }


def push_scheduled_task(
    *,
    focus: str,
    delay_minutes: int,
    delivery_mode: str = "",
    source: str = "jarvis-tool",
    session_id: str = "",
    mirror_google_tasks: bool = False,
) -> dict[str, Any]:
    """Validate and durably persist an exact-home reminder.

    Requires explicit ``delivery_mode`` (``notify_only`` | ``wake_current_session``)
    and an authenticated exact Chat/Code home with matching durable role/workspace.
    Missing or invalid choice/home rejects before persistence.
    """
    normalized_focus = str(focus or "")[:300].strip()
    if not normalized_focus:
        return {"status": "error", "reason": "focus_required", "error": "focus is required"}

    if isinstance(delay_minutes, bool) or not isinstance(delay_minutes, int):
        return {
            "status": "error",
            "reason": "invalid_delay_minutes",
            "error": "delay_minutes must be an integer",
        }
    if delay_minutes < 1:
        return {
            "status": "error",
            "reason": "invalid_delay_minutes",
            "error": "delay_minutes must be at least 1",
        }

    mode = str(delivery_mode or "").strip()
    if not mode:
        return {
            "status": "error",
            "reason": "delivery_mode_required",
            "error": "delivery_mode is required ('notify_only' or 'wake_current_session')",
        }
    if mode not in db_st.ALLOWED_DELIVERY_MODES:
        return {
            "status": "error",
            "reason": "invalid_delivery_mode",
            "error": "delivery_mode must be 'notify_only' or 'wake_current_session'",
        }

    from core.runtime.db_inbox_decisions import capture_verified_decision_scope
    from core.services.inbox_binding import SOURCE_DOMAINS, SourceAuthority, validate_scope

    scope, durable_role = capture_verified_decision_scope()
    if scope is None or not durable_role:
        return {
            "status": "denied",
            "reason": "unauthenticated_or_invalid_home",
            "error": "Authenticated exact Chat/Code home and durable role are required",
        }
    if scope.domain not in SOURCE_DOMAINS["reminder"] or not validate_scope(scope):
        return {
            "status": "denied",
            "reason": "invalid_scope",
            "error": "Current home is not an authorized Chat/Code reminder scope",
        }
    supplied_sid = str(session_id or "").strip()
    if supplied_sid and supplied_sid != scope.session_id:
        return {
            "status": "denied",
            "reason": "session_mismatch",
            "error": "Caller session_id does not match current authenticated home",
        }

    now = datetime.now(UTC)
    run_at_dt = now + timedelta(minutes=delay_minutes)
    expires_dt = run_at_dt + timedelta(hours=_TASK_EXPIRY_HOURS)
    run_at_iso = run_at_dt.isoformat()
    expires_iso = expires_dt.isoformat()
    effective_due, tz_name = _effective_due_and_timezone(run_at_dt)

    task_id = f"sched-{uuid4().hex[:10]}"
    occurrence_id = f"rem:{task_id}:r1"
    authority_ref = f"reminder:{task_id}:rev:1:{uuid4().hex[:8]}"
    lineage = f"reminder:{task_id}:origin:{scope.domain}:{scope.session_id}:r1"[:240]

    # Construct immutable SourceAuthority before persistence to guarantee contract invariants.
    candidate = SourceAuthority(
        scope=scope,
        source_kind="reminder",
        source_id=task_id,
        occurrence_id=occurrence_id,
        authority_ref=authority_ref,
        revision=1,
        wake_allowed=(mode == "wake_current_session"),
        active=True,
        due_at=run_at_iso,
        expires_at=expires_iso,
        lineage=lineage,
    )
    if not candidate.authority_ref or candidate.revision != 1:
        return {"status": "error", "reason": "invalid_authority", "error": "Could not construct reminder authority"}

    created = db_st.create_bound_scheduled_task(
        task_id=task_id,
        focus=normalized_focus,
        source=str(source or "jarvis-tool"),
        run_at=run_at_iso,
        expires_at=expires_iso,
        due_timezone=tz_name,
        created_at=now.isoformat(),
        updated_at=now.isoformat(),
        scope=scope,
        durable_role=durable_role,
        delivery_mode=mode,
        occurrence_id=occurrence_id,
        authority_ref=authority_ref,
        lineage=lineage,
        mirror_opt_in=bool(mirror_google_tasks),
        max_pending=_MAX_PENDING_TASKER,
    )
    if created.get("status") != "ok":
        return created

    persisted = created["task"]
    dedup = bool(created.get("deduplicated"))
    logger.info(
        "scheduled_tasks: %s %s due=%s tz=%s domain=%s session=%s mode=%s",
        "deduped" if dedup else "created",
        persisted.get("task_id"),
        persisted.get("run_at"),
        tz_name,
        scope.domain,
        scope.session_id,
        mode,
    )
    resp = _schedule_response(persisted, delay_minutes=delay_minutes, deduplicated=dedup)
    if dedup:
        resp["text"] = (
            f"Already scheduled as {persisted.get('task_id')} for "
            f"{resp['effective_due']} ({resp['timezone']}) [{mode}] — no duplicate created."
        )
    return resp


def cancel_scheduled_task_scoped(task_id: str) -> dict[str, Any]:
    """Cancel a reminder within the exact authenticated home/role and claim fence."""
    from core.runtime.db_inbox_decisions import capture_verified_decision_scope

    scope, durable_role = capture_verified_decision_scope()
    if scope is None or not durable_role:
        return {
            "status": "denied",
            "cancelled": False,
            "reason": "unauthenticated_or_invalid_home",
            "error": "Authenticated exact Chat/Code home and durable role are required",
        }
    now_iso = datetime.now(UTC).isoformat()
    res = db_st.cancel_bound_scheduled_task(
        task_id,
        scope=scope,
        durable_role=durable_role,
        cancelled_at=now_iso,
    )
    if res.get("cancelled"):
        logger.info("scheduled_tasks: cancelled %s in %s/%s", task_id, scope.domain, scope.session_id)
    return res


def cancel_scheduled_task(task_id: str) -> bool:
    """Cancel a reminder within exact authenticated scope/claim fence. Returns bool."""
    return bool(cancel_scheduled_task_scoped(task_id).get("cancelled"))


def edit_scheduled_task(
    task_id: str,
    *,
    focus: str | None = None,
    delay_minutes: int | None = None,
    delivery_mode: str | None = None,
    session_id: str | None = None,
    owner_id: str | None = None,
    domain: str | None = None,
    workspace: str | None = None,
) -> dict[str, Any]:
    """Edit a pending un-registered reminder in exact current home with revision update."""
    if any(v is not None for v in (session_id, owner_id, domain, workspace)):
        return {
            "status": "error",
            "reason": "unsupported_rebind_requires_explicit_repair",
            "error": "Changing reminder home/binding is not supported via edit; explicit repair or cancel+reschedule is required",
        }

    if focus is None and delay_minutes is None and delivery_mode is None:
        return {
            "status": "error",
            "reason": "no_edit_fields",
            "error": "Provide at least one of: focus, delay_minutes, delivery_mode",
        }

    new_focus: str | None = None
    if focus is not None:
        new_focus = str(focus)[:300].strip()
        if not new_focus:
            return {"status": "error", "reason": "focus_required", "error": "focus cannot be empty"}

    now = datetime.now(UTC)
    new_run_at: str | None = None
    new_expires_at: str | None = None
    new_tz: str | None = None
    if delay_minutes is not None:
        if isinstance(delay_minutes, bool) or not isinstance(delay_minutes, int) or delay_minutes < 1:
            return {
                "status": "error",
                "reason": "invalid_delay_minutes",
                "error": "delay_minutes must be an integer >= 1",
            }
        run_at_dt = now + timedelta(minutes=delay_minutes)
        new_run_at = run_at_dt.isoformat()
        new_expires_at = (run_at_dt + timedelta(hours=_TASK_EXPIRY_HOURS)).isoformat()
        _, new_tz = _effective_due_and_timezone(run_at_dt)

    new_mode: str | None = None
    if delivery_mode is not None:
        new_mode = str(delivery_mode).strip()
        if new_mode not in db_st.ALLOWED_DELIVERY_MODES:
            return {
                "status": "error",
                "reason": "invalid_delivery_mode",
                "error": "delivery_mode must be 'notify_only' or 'wake_current_session'",
            }

    from core.runtime.db_inbox_decisions import capture_verified_decision_scope

    scope, durable_role = capture_verified_decision_scope()
    if scope is None or not durable_role:
        return {
            "status": "denied",
            "reason": "unauthenticated_or_invalid_home",
            "error": "Authenticated exact Chat/Code home and durable role are required",
        }

    res = db_st.edit_bound_scheduled_task(
        task_id,
        scope=scope,
        durable_role=durable_role,
        focus=new_focus,
        run_at=new_run_at,
        expires_at=new_expires_at,
        delivery_mode=new_mode,
        due_timezone=new_tz,
        updated_at=now.isoformat(),
    )
    if res.get("status") != "ok":
        return res

    updated = res["task"]
    effective_due, tz_name = _format_due_from_iso(
        str(updated.get("run_at") or ""),
        str(updated.get("due_timezone") or ""),
    )
    logger.info(
        "scheduled_tasks: edited %s rev=%s focus=%r run_at=%r mode=%s",
        task_id,
        updated.get("revision"),
        updated.get("focus"),
        updated.get("run_at"),
        updated.get("delivery_mode"),
    )
    return {
        "status": "ok",
        "task_id": task_id,
        "revision": updated.get("revision"),
        "occurrence_id": updated.get("occurrence_id"),
        "authority_ref": updated.get("authority_ref"),
        "delivery_mode": updated.get("delivery_mode"),
        "wake_allowed": updated.get("wake_allowed"),
        "run_at": updated.get("run_at"),
        "effective_due": effective_due,
        "timezone": tz_name,
        "home": _home_dict_from_task(updated),
        "task": updated,
        "text": (
            f"Updated task {task_id} (rev {updated.get('revision')}): "
            f"{updated.get('focus')} — due {effective_due} ({tz_name}) "
            f"[{updated.get('delivery_mode')}]"
        ),
    }


def list_pending_for_current_user() -> list[dict[str, Any]]:
    """Return pending reminders strictly scoped to the verified current Chat/Code home."""
    from core.runtime.db_inbox_decisions import capture_verified_decision_scope

    scope, _role = capture_verified_decision_scope()
    if scope is None:
        return []
    return db_st.list_scheduled_tasks_for_scope(scope, limit=200, status="pending")


def get_scheduled_tasks_state() -> dict[str, Any]:
    """Return strictly scoped reminder state for the verified current Chat/Code home."""
    from core.runtime.db_inbox_decisions import capture_verified_decision_scope

    scope, _role = capture_verified_decision_scope()
    if scope is None:
        return {
            "status": "denied",
            "reason": "unauthenticated_or_invalid_home",
            "pending": [],
            "registered": [],
            "accepted": [],
            "recently_fired": [],
            "recent_failed": [],
            "cancelled_count": 0,
            "total": None,
        }
    pending = db_st.list_scheduled_tasks_for_scope(scope, limit=200, status="pending")
    registered = db_st.list_scheduled_tasks_for_scope(scope, limit=50, status="registered")
    accepted = db_st.list_scheduled_tasks_for_scope(scope, limit=50, status="accepted")
    completed = db_st.list_scheduled_tasks_for_scope(
        scope, limit=10, statuses=("completed", "notified"),
    )
    failed = db_st.list_scheduled_tasks_for_scope(
        scope, limit=10, statuses=("failed", "interrupted", "parked", "expired", "needs_reconcile", "notify_inflight"),
    )
    return {
        "status": "ok",
        "home": {
            "owner_id": scope.owner_id,
            "domain": scope.domain,
            "session_id": scope.session_id,
            "workspace": scope.workspace,
            "workspace_kind": scope.workspace_kind,
            "workspace_root": scope.workspace_root,
        },
        "pending": pending,
        "registered": registered,
        "accepted": accepted,
        "recently_fired": completed[:5],
        "recent_failed": failed[:5],
        "cancelled_count": db_st.count_scheduled_tasks_for_scope(scope, status="cancelled"),
        "total": db_st.count_scheduled_tasks_for_scope(scope),
    }


def _fire_due_tasks(
    *,
    now: datetime | None = None,
    notification_transport: Callable[..., dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Poll due reminders and perform canonical gateway registration or notify-only."""
    from core.services.reminder_inbox_adapter import ensure_reminder_authority_registered
    from core.services.scheduled_task_runner import dispatch_due_reminder

    ensure_reminder_authority_registered()
    now_dt = now or datetime.now(UTC)
    due = db_st.get_due_scheduled_tasks(now_dt.isoformat())
    outcomes: list[dict[str, Any]] = []
    for task in due:
        try:
            outcomes.append(
                dispatch_due_reminder(
                    task,
                    now=now_dt,
                    notification_transport=notification_transport,
                )
            )
        except Exception as exc:
            logger.error(
                "scheduled_tasks: due dispatch error for %s: %s",
                task.get("task_id"),
                type(exc).__name__,
            )
            outcomes.append({
                "status": "error",
                "task_id": task.get("task_id"),
                "error": type(exc).__name__,
            })

    try:
        from core.services.agent_runtime import run_due_agent_schedules

        fired = run_due_agent_schedules(limit=10)
        count = int(fired.get("triggered_count") or 0)
        if count:
            logger.info("scheduled_tasks: fired %s due agent schedules", count)
    except Exception as exc:
        logger.error("scheduled_tasks: agent schedule poller error: %s", exc)

    return outcomes


def _poller_loop() -> None:
    while not _poller_stop.is_set():
        try:
            _fire_due_tasks()
        except Exception as exc:
            logger.error("scheduled_tasks: poller error: %s", exc)
            try:
                from core.services.central_private_observe import (
                    observe_operational_liveness,
                )
                observe_operational_liveness("scheduled_tasks", "error", None)
            except Exception:  # best-effort: observabilitet må aldrig vælte poller-loopet
                pass
        try:
            from core.services.inbox_idle_waker import vaek_paa_aabne_poster
            from core.services.inbox_state import bruger_for_workspace
            from core.identity.workspace_context import current_workspace_name

            vaek_paa_aabne_poster(
                bruger_id=bruger_for_workspace(current_workspace_name() or "bjorn"))
        except Exception as exc:
            logger.debug("scheduled_tasks: inbox-vaekker fejlede: %s", exc)
        try:
            from core.services.nexus_inbox_routine import periodisk_kontrol

            periodisk_kontrol()
        except Exception as exc:
            logger.debug("scheduled_tasks: nexus-periodisk kontrol fejlede: %s", exc)
        try:
            from core.services.autonomous_side_task_dispatcher import dispatch_one

            dispatch_one()
        except Exception as exc:
            logger.warning("scheduled_tasks: autonom side-opgave-dispatch fejlede: %s", exc)
            try:
                from core.services.background_attention import report_background_outcome

                report_background_outcome(
                    source_kind="side-task-dispatcher", source_id="poll",
                    status="failed", severity="high",
                    summary=(
                        "Den autonome side-opgave-dispatcher fejlede "
                        f"({type(exc).__name__})."
                    ),
                    suggested_next_step="Undersøg dispatcher-loggen; ingen ny side-opgave blev startet.",
                    requires_attention=True, safe_to_continue=False,
                )
            except Exception:  # best-effort: advarsel om dispatcher-fejl må aldrig vælte poller-loopet
                pass
        _poller_stop.wait(_POLL_INTERVAL_SECONDS)


def start_scheduled_tasks_service() -> None:
    global _poller_thread
    from core.services.reminder_inbox_adapter import ensure_reminder_authority_registered

    ensure_reminder_authority_registered()
    _poller_stop.clear()
    t = threading.Thread(target=_poller_loop, daemon=True, name="scheduled-tasks-poller")
    t.start()
    _poller_thread = t
    logger.info("scheduled_tasks: service started (poll interval %ds)", _POLL_INTERVAL_SECONDS)


def stop_scheduled_tasks_service() -> None:
    _poller_stop.set()
    logger.info("scheduled_tasks: service stopped")


def build_scheduled_tasks_surface() -> dict[str, object]:
    """Mission Control surface — read-only meta-projection."""
    return {
        "active": True,
        "mode": "scheduled_tasks",
        "summary": "Module loaded; exact-home reminder lifecycle available.",
        "authority": "derived-read-only",
    }

