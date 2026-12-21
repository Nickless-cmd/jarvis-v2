"""Scheduled reminder due-runner — canonical gateway registration or notify-only delivery.

Unified Inbox M2/M3 contract:
  - Never starts runs directly, never invokes injected runner callbacks, and
    never routes through legacy ``enqueue_scheduled``.
  - Unbound legacy rows park cleanly; never infers or backfills binding.
  - ``wake_current_session`` performs at most ONE canonical ``wake_gateway``
    registration per occurrence (does NOT mark fired/completed).
  - ``notify_only`` never admits or wakes a model; delivers only through the
    exact verified user's existing client transport and never claims delivered
    on transport failure.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any, Callable

from core.runtime import db_scheduled_tasks as db_st

logger = logging.getLogger(__name__)

_PERMANENT_PARK_REASONS = frozenset({
    "unbound",
    "unknown_source",
    "source_mismatch",
    "inactive_authority",
    "invalid_scope",
    "source_policy",
    "authority_changed",
    "invalid_time",
    "binding_mismatch",
    "conflict",
    "notify_only",
})


def _parse_aware_dt(raw: str) -> datetime | None:
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw)
        return dt if dt.tzinfo is not None else None
    except (TypeError, ValueError):  # ugyldigt tidsstempel → None (behandles som manglende tid)
        return None


def dispatch_due_reminder(
    task: dict[str, Any],
    *,
    now: datetime | None = None,
    notification_transport: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Process a single due reminder row via canonical registration or notify-only."""
    from core.services.inbox_binding import evaluate_authority
    from core.services.reminder_inbox_adapter import (
        canonical_registration_text,
        deliver_notify_only_reminder,
        ensure_reminder_authority_registered,
    )

    ensure_reminder_authority_registered()
    now_dt = now or datetime.now(UTC)
    now_iso = now_dt.isoformat()
    task_id = str(task.get("task_id") or "").strip()
    if not task_id:
        return {"status": "ignored", "reason": "missing_task_id"}

    fresh = db_st.read_scheduled_task_readonly(task_id)
    if fresh is None:
        return {"status": "ignored", "reason": "not_found", "task_id": task_id}
    if fresh.get("status") != "pending":
        return {
            "status": "skipped",
            "reason": f"status:{fresh.get('status')}",
            "task_id": task_id,
        }

    occurrence_id = str(fresh.get("occurrence_id") or "")
    revision = int(fresh.get("revision") or 0)

    if not db_st.is_bound_reminder_row(fresh):
        if not db_st.mark_scheduled_task_parked(task_id, reason='unbound_legacy_row', updated_at=now_iso, occurrence_id=occurrence_id, revision=revision):
            return {"status": "skipped", "reason": "concurrent_state_change", "task_id": task_id}
        logger.warning(
            "scheduled_task_runner: parked unbound legacy reminder %s (no inferred binding)",
            task_id,
        )
        return {"status": "parked", "reason": "unbound_legacy_row", "task_id": task_id}

    expires_dt = _parse_aware_dt(str(fresh.get("expires_at") or ""))
    if expires_dt is not None and expires_dt <= now_dt:
        if not db_st.mark_scheduled_task_expired(task_id, expired_at=now_iso, updated_at=now_iso, occurrence_id=occurrence_id, revision=revision):
            return {"status": "skipped", "reason": "concurrent_state_change", "task_id": task_id}
        return {"status": "expired", "reason": "expired", "task_id": task_id}

    due_dt = _parse_aware_dt(str(fresh.get("run_at") or ""))
    if due_dt is None:
        if not db_st.mark_scheduled_task_parked(task_id, reason='invalid_time', updated_at=now_iso, occurrence_id=occurrence_id, revision=revision):
            return {"status": "skipped", "reason": "concurrent_state_change", "task_id": task_id}
        return {"status": "parked", "reason": "invalid_time", "task_id": task_id}
    if due_dt > now_dt:
        return {"status": "not_due", "task_id": task_id}

    occurrence_id = str(fresh["occurrence_id"])
    revision = int(fresh["revision"])
    delivery_mode = str(fresh["delivery_mode"])

    if delivery_mode == "notify_only":
        decision = evaluate_authority("reminder", task_id, occurrence_id, action="register")
        if not decision.allowed or decision.authority is None:
            if decision.reason == "expired":
                if not db_st.mark_scheduled_task_expired(task_id, expired_at=now_iso, updated_at=now_iso, occurrence_id=occurrence_id, revision=revision):
                    return {"status": "skipped", "reason": "concurrent_state_change", "task_id": task_id}
                return {"status": "expired", "reason": "expired", "task_id": task_id}
            if decision.reason == "authority_unavailable":
                if not db_st.record_scheduled_task_dispatch_error(task_id, dispatch_state='deferred', error='authority_unavailable', updated_at=now_iso, occurrence_id=occurrence_id, revision=revision):
                    return {"status": "skipped", "reason": "concurrent_state_change", "task_id": task_id}
                return {"status": "deferred", "reason": "authority_unavailable", "task_id": task_id}
            if not db_st.mark_scheduled_task_parked(task_id, reason=decision.reason, updated_at=now_iso, occurrence_id=occurrence_id, revision=revision):
                return {"status": "skipped", "reason": "concurrent_state_change", "task_id": task_id}
            return {"status": "parked", "reason": decision.reason, "task_id": task_id}

        auth = decision.authority
        if auth.wake_allowed is not False:
            if not db_st.mark_scheduled_task_parked(task_id, reason='authority_changed', updated_at=now_iso, occurrence_id=occurrence_id, revision=revision):
                return {"status": "skipped", "reason": "concurrent_state_change", "task_id": task_id}
            return {"status": "parked", "reason": "authority_changed", "task_id": task_id}

        reservation = db_st.reserve_notify_inflight(
            task_id,
            occurrence_id=occurrence_id,
            revision=revision,
            now_iso=now_iso,
        )
        if not reservation.get("reserved"):
            return {
                "status": str(reservation.get("status") or "skipped"),
                "delivery_mode": "notify_only",
                "task_id": task_id,
                "occurrence_id": occurrence_id,
                "delivered": False,
                "reason": str(reservation.get("reason") or "not_reserved"),
            }

        attempt_key = str(reservation["attempt_key"])
        delivery = deliver_notify_only_reminder(
            auth,
            reservation["task"],
            transport=notification_transport,
        )
        outcome = str(delivery.get("outcome") or ("delivered" if delivery.get("delivered") is True else "uncertain"))
        reason = str(delivery.get("reason") or delivery.get("status") or "")
        finalized = db_st.finalize_notify_inflight(
            task_id,
            occurrence_id=occurrence_id,
            revision=revision,
            attempt_key=attempt_key,
            outcome=outcome,
            reason=reason,
            now_iso=datetime.now(UTC).isoformat(),
        )
        return {
            "status": str(finalized.get("status") or "needs_reconcile"),
            "delivery_mode": "notify_only",
            "task_id": task_id,
            "occurrence_id": occurrence_id,
            "delivered": bool(finalized.get("delivered")),
            "reason": str(finalized.get("reason") or reason),
        }

    if delivery_mode != "wake_current_session":
        if not db_st.mark_scheduled_task_parked(task_id, reason='invalid_delivery_mode', updated_at=now_iso, occurrence_id=occurrence_id, revision=revision):
            return {"status": "skipped", "reason": "concurrent_state_change", "task_id": task_id}
        return {"status": "parked", "reason": "invalid_delivery_mode", "task_id": task_id}

    decision = evaluate_authority("reminder", task_id, occurrence_id, action="wake")
    if not decision.allowed or decision.authority is None:
        if decision.reason == "not_due":
            return {"status": "not_due", "task_id": task_id}
        if decision.reason == "expired":
            if not db_st.mark_scheduled_task_expired(task_id, expired_at=now_iso, updated_at=now_iso, occurrence_id=occurrence_id, revision=revision):
                return {"status": "skipped", "reason": "concurrent_state_change", "task_id": task_id}
            return {"status": "expired", "reason": "expired", "task_id": task_id}
        if decision.reason == "authority_unavailable":
            if not db_st.record_scheduled_task_dispatch_error(task_id, dispatch_state='deferred', error='authority_unavailable', updated_at=now_iso, occurrence_id=occurrence_id, revision=revision):
                return {"status": "skipped", "reason": "concurrent_state_change", "task_id": task_id}
            return {"status": "deferred", "reason": "authority_unavailable", "task_id": task_id}
        if not db_st.mark_scheduled_task_parked(task_id, reason=decision.reason, updated_at=now_iso, occurrence_id=occurrence_id, revision=revision):
            return {"status": "skipped", "reason": "concurrent_state_change", "task_id": task_id}
        return {"status": "parked", "reason": decision.reason, "task_id": task_id}

    auth = decision.authority
    from core.services.wake_gateway import anmod_om_vaekning

    kv = anmod_om_vaekning(
        kilde="reminder",
        sag=f"reminder:{task_id}:{occurrence_id}",
        tekst=canonical_registration_text(fresh),
        bruger_id=auth.scope.owner_id,
        session_id=auth.scope.session_id,
        permission_session=auth.scope.session_id,
        tool_scope=auth.scope.domain,
        task_id=task_id,
        origin="reminder",
        source_kind="reminder",
        source_id=task_id,
        occurrence_id=occurrence_id,
    )
    gw_status = str(kv.get("status") or "")
    gw_reason = str(kv.get("reason") or kv.get("grund") or "")

    if gw_status in {"queued", "deduped"} and gw_reason not in _PERMANENT_PARK_REASONS:
        from core.runtime.db_inbox_admission import occurrence_key
        from core.services.inbox_binding import authority_dict

        kilde_id = str(kv.get("kilde_id") or "").strip()
        expected_kilde_id = occurrence_key(auth.scope.owner_id, "reminder", task_id, occurrence_id)
        gw_post = kv.get("post")
        post_valid = True
        if isinstance(gw_post, dict):
            if str(gw_post.get("admission_state") or "") in {"", "unassigned", "parked"}:
                post_valid = False
            elif gw_post.get("binding") != authority_dict(auth):
                post_valid = False
        if not kilde_id or kilde_id != expected_kilde_id or not post_valid:
            if not db_st.mark_scheduled_task_needs_reconcile(task_id, reason='gateway_invalid_registration_receipt', updated_at=now_iso, occurrence_id=occurrence_id, revision=revision):
                return {"status": "skipped", "reason": "concurrent_state_change", "task_id": task_id}
            return {
                "status": "needs_reconcile",
                "delivery_mode": "wake_current_session",
                "task_id": task_id,
                "occurrence_id": occurrence_id,
                "reason": "gateway_invalid_registration_receipt",
            }
        marked = db_st.mark_scheduled_task_registered(
            task_id,
            occurrence_id=occurrence_id,
            revision=revision,
            inbox_kilde_id=kilde_id,
            registered_at=now_iso,
            updated_at=now_iso,
        )
        if not marked:
            after = db_st.read_scheduled_task_readonly(task_id)
            if after and after.get("status") == "accepted":
                return {
                    "status": "accepted",
                    "delivery_mode": "wake_current_session",
                    "task_id": task_id,
                    "occurrence_id": occurrence_id,
                    "inbox_kilde_id": kilde_id,
                }
            if not db_st.mark_scheduled_task_needs_reconcile(task_id, reason='registration_commit_rejected', updated_at=datetime.now(UTC).isoformat(), occurrence_id=occurrence_id, revision=revision):
                return {"status": "skipped", "reason": "concurrent_state_change", "task_id": task_id}
            return {
                "status": "needs_reconcile",
                "reason": "registration_commit_rejected",
                "task_id": task_id,
            }
        return {
            "status": "registered",
            "delivery_mode": "wake_current_session",
            "task_id": task_id,
            "occurrence_id": occurrence_id,
            "gateway_status": gw_status,
            "inbox_kilde_id": kilde_id,
        }

    if gw_status in {"parked", "conflict"} or gw_reason in _PERMANENT_PARK_REASONS:
        if not db_st.mark_scheduled_task_parked(task_id, reason=gw_reason or gw_status or 'gateway_parked', updated_at=now_iso, occurrence_id=occurrence_id, revision=revision):
            return {"status": "skipped", "reason": "concurrent_state_change", "task_id": task_id}
        return {
            "status": "parked",
            "reason": gw_reason or gw_status or "gateway_parked",
            "task_id": task_id,
        }

    if not db_st.record_scheduled_task_dispatch_error(task_id, dispatch_state='registration_deferred', error=gw_reason or gw_status or 'gateway_rejected', updated_at=now_iso, occurrence_id=occurrence_id, revision=revision):
        return {"status": "skipped", "reason": "concurrent_state_change", "task_id": task_id}
    return {
        "status": "deferred",
        "reason": gw_reason or gw_status or "gateway_rejected",
        "task_id": task_id,
    }


def fire_scheduled_task(
    task: dict[str, Any],
    *,
    runner: Callable[..., None] | None = None,
    notification_transport: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compatibility entry point; never runs injected starters or legacy enqueue."""
    if runner is not None:
        logger.warning(
            "fire_scheduled_task: ignoring legacy injected runner for %r (Unified Inbox M2/M3)",
            task.get("task_id"),
        )
    return dispatch_due_reminder(task, notification_transport=notification_transport)
