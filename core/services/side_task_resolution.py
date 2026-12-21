"""Shared audited resolution unit for side tasks.

Used by both `side_tasks.resolve()` and `side_task_inbox_adapter.source_decision()`
so inbox-routed decisions preserve every validation rule (`validate_transition`,
`_MIN_BEVIS`, reason requirements), state-file cleanup (`not_before`, `vaekning_id`,
autonomy leases/retry_after), wakeup cancellation, and post-save notifications.
"""
from __future__ import annotations

from datetime import datetime
import logging
from typing import Any, Callable

from core.services.side_task_lifecycle import (
    TERMINAL_STATUSES,
    VALID_STATUSES,
    apply_transition,
    validate_transition,
)

logger = logging.getLogger(__name__)


def validate_resolve_args(
    decision: str,
    *,
    reason: str = "",
    bevis: str = "",
    min_bevis: int = 10,
) -> tuple[str, str | None]:
    """Normalize and validate resolution inputs before acquiring state locks."""
    normalized = (decision or "").strip().lower()
    if normalized not in VALID_STATUSES or normalized == "pending":
        return normalized, "unknown side-task decision"
    if normalized == "completed" and len(str(bevis or "").strip()) < min_bevis:
        return normalized, (
            "completed kræver et bevis: hvad blev der faktisk gjort "
            f"(mindst {min_bevis} tegn). Uden det er lukningen en "
            "påstand ingen kan efterprøve — kan opgaven ikke løses, "
            "afvis den i stedet med en grund."
        )
    if normalized == "dismissed" and not str(reason or "").strip():
        return normalized, (
            "dismissed kræver en grund — en afvisning uden grund "
            "kan ikke efterprøves"
        )
    return normalized, None


def apply_resolve_in_lock(
    found: dict[str, Any],
    decision: str,
    *,
    dispatch_gate_fn: Callable[[dict[str, Any]], tuple[bool, str]],
    arbejds_session: str | None = None,
    arbejds_run_id: str | None = None,
    lukket_af: str = "",
    reason: str = "",
    bevis: str = "",
    now: datetime | None = None,
) -> dict[str, Any]:
    """Apply transition, provenance fields, and lease/wakeup cleanup under med_laas."""
    old = str(found.get("status") or "pending")
    if decision in {"queued", "activated", "running"}:
        gate_ok, gate_why = dispatch_gate_fn(found)
        if not gate_ok:
            return {"status": "error", "code": "AWAITING_MANDATE", "error": gate_why}
    transition_error = validate_transition(old, decision, reason=reason, bevis=bevis)
    if transition_error:
        return {"status": "error", "error": transition_error}
    apply_transition(found, decision, reason=reason, actor=lukket_af, now=now)
    if arbejds_session:
        found["arbejds_session"] = str(arbejds_session)
    if arbejds_run_id:
        found["arbejds_run_id"] = str(arbejds_run_id)
    if lukket_af:
        found["lukket_af"] = str(lukket_af)[:60]
    if decision == "dismissed":
        found["dismiss_reason"] = str(reason).strip()[:500]
    if decision == "completed":
        found["bevis"] = str(bevis).strip()[:1000]
    gammel_vaekning = ""
    if decision in TERMINAL_STATUSES:
        # A closed task must not retain wakeups or worker ownership.
        gammel_vaekning = str(found.get("vaekning_id") or "")
        found.pop("not_before", None)
        found.pop("vaekning_id", None)
        found.pop("autonomy_lease_owner", None)
        found.pop("autonomy_lease_until", None)
        found.pop("autonomy_retry_after", None)
    elif decision in {"paused", "blocked", "failed", "queued"}:
        found.pop("autonomy_lease_owner", None)
        found.pop("autonomy_lease_until", None)
    return {"status": "ok", "gammel_vaekning": gammel_vaekning}


def finalize_terminal_effects(
    side_task_id: str,
    decision: str,
    *,
    gammel_vaekning: str = "",
    bevis: str = "",
    reason: str = "",
    cancel_wakeup_fn: Callable[[str], Any],
    close_inbox_fn: Callable[..., dict[str, Any]],
) -> dict[str, Any] | None:
    """Execute post-save wakeup cancellation, inbox cleanup, and nexus notifications."""
    if gammel_vaekning:
        cancel_wakeup_fn(gammel_vaekning)
    if decision not in TERMINAL_STATUSES:
        return None
    inbox_out = close_inbox_fn(
        side_task_id,
        decision,
        bevis=bevis,
        reason=reason,
    )
    try:
        from core.services import nexus_response_gate
        nexus_response_gate.dispatch_proposal_notifications(side_task_id=side_task_id)
    except Exception:  # noqa: BLE001 — reconcile retries from durable side_tasks + nexus_proposals
        logger.warning(
            "side_tasks: nexus outcome-melding udskudt til reconcile for %s",
            side_task_id,
            exc_info=True,
        )
    try:
        from core.services import nexus_response_gate
        nexus_response_gate.archive_for_closed_task(side_task_id=side_task_id, stage="task_resolved")
    except Exception:  # noqa: BLE001 — reconcile retries from durable side_tasks + nexus_response_gate
        logger.warning(
            "side_tasks: nexus closed-task arkivering udskudt til reconcile for %s",
            side_task_id,
            exc_info=True,
        )
    return inbox_out


__all__ = [
    "apply_resolve_in_lock",
    "finalize_terminal_effects",
    "validate_resolve_args",
]
