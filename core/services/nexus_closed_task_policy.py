"""Honest fate for Nexus messages addressed to a closed side task.

WHY THIS FILE EXISTS (measured 21/12-2026, side-5e0c082210)
External Nexus posts (especially ``finding``) addressed to a ``side_task`` via
``task_id`` or ``reply_to`` (``side-XXXXXXXX`` or ``task: side-XXXXXXXX``) had
no target validation at intake and no reconciliation when the side task closed.
Posts arriving after the task was ``completed`` — as well as posts that arrived
earlier and remained undecided when the task closed — stayed permanently in
``nexus_response_gate`` as ``awaiting_assessment`` ("ubesluttede"), ``pending``
in ``nexus_messages``, and ``aaben`` in ``db_inbox``.

Measured on the 16 oldest undecided posts (21/12-2026): 12 pointed to five
already-completed side tasks (at least two arrived after closure); only one
referenced task remained open (``paused``).

INVARIANTS
* Single source of truth for terminal status: ``side_task_lifecycle.TERMINAL_STATUSES``
  plus forward-compatible proposal terminal outcomes (``cancelled``, ``expired``).
  Open statuses — including ``paused``, ``blocked``, and ``failed`` — are NEVER
  treated as closed.
* Fail closed on unreadable/missing side-task state: an unknown ID or unreadable
  store never causes automatic archiving.
* Preserve data and status-axis honesty: the message and its 0600 body file stay
  intact, ``read_status`` is NEVER faked as ``read``, and only non-sensitive
  closure metadata (``side_task_id``, ``status``, ``resolved_at``) is exposed to
  external callers (anti-probing: never leak internal titles, evidence or paths).
"""
from __future__ import annotations

import logging
import re
import time
from typing import Any, Final

from core.runtime import state_store
from core.services import side_task_lifecycle

logger = logging.getLogger(__name__)

ARCHIVED_REASON_CLOSED_TASK: Final[str] = "target_side_task_closed"
CLOSED_TASK_STATUSES: Final[frozenset[str]] = (
    frozenset(side_task_lifecycle.TERMINAL_STATUSES) | frozenset({"cancelled", "expired"})
)

_SIDE_TASK_REF_RE: Final[re.Pattern[str]] = re.compile(
    r"^(?:task\s*:\s*)?(side-[A-Za-z0-9_-]+)$", re.IGNORECASE
)
_MAX_REPLY_CHAIN_HOPS: Final[int] = 16


def extract_side_task_ref(value: Any) -> str:
    """Return the referenced ``side-...`` id from an addressing field, or ``""``."""
    if not isinstance(value, str):
        return ""
    text = value.strip()
    if not text:
        return ""
    match = _SIDE_TASK_REF_RE.match(text)
    return match.group(1) if match else ""


def resolve_target_side_task_id(
    record: dict[str, Any] | None,
    *,
    messages: dict[str, Any] | None = None,
    include_task_id: bool = True,
) -> str:
    """Resolve the side-task ID a Nexus message or gate item is addressed to.

    Precedence:
    1. Explicit ``target_task_id`` (gate records)
    2. Direct ``task_id`` (message records; skipped on gate records where
       ``task_id`` holds a newly accepted task created by Jarvis)
    3. Direct ``reply_to`` matching ``side-...`` or ``task: side-...``
    4. Bounded ancestry walk over ``reply_to`` message IDs in ``messages``
    """
    if not isinstance(record, dict):
        return ""
    for key in ("target_task_id", "task_id", "reply_to"):
        if key == "task_id" and not include_task_id:
            continue
        ref = extract_side_task_ref(record.get(key))
        if ref:
            return ref

    if not isinstance(messages, dict):
        return ""

    visited: set[str] = set()
    mid = str(record.get("message_id") or "").strip()
    if mid:
        visited.add(mid)
    cursor_id = str(record.get("reply_to") or "").strip()
    hops = 0
    while cursor_id and cursor_id not in visited and hops < _MAX_REPLY_CHAIN_HOPS:
        visited.add(cursor_id)
        hops += 1
        parent = messages.get(cursor_id)
        if not isinstance(parent, dict):
            break
        for key in ("task_id", "reply_to"):
            ref = extract_side_task_ref(parent.get(key))
            if ref:
                return ref
        cursor_id = str(parent.get("reply_to") or "").strip()
    return ""


def load_tasks_index() -> dict[str, dict[str, Any]] | None:
    """Load ``side_task_id -> task`` from ``side_tasks``, or ``None`` if unreadable."""
    from core.services import side_tasks

    if state_store.er_ulaesbar(side_tasks._STATE_KEY):
        logger.warning("nexus_closed_task_policy: side_tasks store unreadable; failing closed")
        return None
    try:
        rows = side_tasks._load_all()
    except Exception as exc:  # noqa: BLE001 — fail closed if task truth cannot be read
        logger.warning("nexus_closed_task_policy: could not load side_tasks: %s", exc)
        return None
    return {
        str(t.get("side_task_id") or ""): t
        for t in rows
        if isinstance(t, dict) and str(t.get("side_task_id") or "")
    }


def lookup_closed_side_task(
    side_task_id: str,
    *,
    tasks_by_id: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """Return safe closed-task metadata if ``side_task_id`` is terminal, else ``None``.

    Anti-probing: returns ONLY ``side_task_id``, ``status``, and ``resolved_at`` —
    never internal titles, prompts, evidence, or filesystem paths.
    """
    sid = extract_side_task_ref(side_task_id)
    if not sid:
        return None
    if tasks_by_id is None:
        index = load_tasks_index()
        if index is None:
            return None
        task = index.get(sid)
    else:
        task = tasks_by_id.get(sid)
    if not isinstance(task, dict):
        return None
    status = str(task.get("status") or "").strip().lower()
    if status not in CLOSED_TASK_STATUSES:
        return None
    resolved_at = str(task.get("resolved_at") or task.get("updated_at") or "").strip()
    return {
        "side_task_id": sid,
        "status": status,
        "resolved_at": resolved_at,
    }


def format_closed_task_reason(closed_task: dict[str, Any]) -> str:
    """Human-readable audit/inbox reason citing the closed task and its closure time."""
    sid = str(closed_task.get("side_task_id") or "")
    status = str(closed_task.get("status") or "closed")
    resolved_at = str(closed_task.get("resolved_at") or "").strip()
    if resolved_at:
        return f"arkiveret: mål-sideopgave {sid} er {status} (lukket {resolved_at})"
    return f"arkiveret: mål-sideopgave {sid} er {status}"


def is_direct_inbound_external(record: dict[str, Any] | None) -> bool:
    """True only for direct (non-room) external messages addressed to Jarvis."""
    if not isinstance(record, dict):
        return False
    sender = str(record.get("sender_principal") or "")
    if not sender.startswith("external:") or bool(record.get("automatic")):
        return False
    if str(record.get("recipient_principal") or "") != "jarvis":
        return False
    if str(record.get("room_id") or "").strip():
        return False
    return True


def _close_inbox_row(message_id: str, reason: str) -> None:
    """Close the open ``db_inbox`` row for an archived Nexus message (best-effort)."""
    try:
        from core.runtime import db_inbox
        from core.services import inbox_state

        user = inbox_state.normaliser_indbakke_bruger(inbox_state._ejer_id())
        if not user:
            return
        row = db_inbox.hent(bruger_id=user, kilde_id=message_id)
        if not row or str(row.get("status") or "") != db_inbox.STATUS_AABEN:
            return
        db_inbox.afgoer(
            bruger_id=user,
            kilde_id=message_id,
            ny_status=db_inbox.STATUS_DROP,
            grund=reason[:500],
        )
    except Exception as exc:  # noqa: BLE001 — inbox cleanup must never block archival
        logger.warning(
            "nexus_closed_task_policy: could not close inbox row for %s: %s",
            message_id,
            exc,
        )


def archive_message_for_closed_task(
    message_id: str,
    closed_task: dict[str, Any],
    *,
    now: float | None = None,
    stage: str = "intake",
) -> bool:
    """Mark one direct inbound message as honestly archived for its closed side task.

    Idempotent. Preserves the message record and 0600 body file, keeps
    ``read_status`` untouched (Jarvis did not read it), sets terminal
    ``processing_status="processed"`` with audit evidence, closes any open
    ``db_inbox`` row, and publishes ``nexus.message_archived_closed_task``.
    """
    from core.services import nexus_attention, nexus_inbox

    mid = str(message_id or "").strip()
    if not mid or not isinstance(closed_task, dict):
        return False
    ts = time.time() if now is None else float(now)
    reason = format_closed_task_reason(closed_task)
    safe_closed = {
        "side_task_id": str(closed_task.get("side_task_id") or ""),
        "status": str(closed_task.get("status") or ""),
        "resolved_at": str(closed_task.get("resolved_at") or ""),
    }

    changed = False
    with state_store.med_laas(nexus_inbox.STORE):
        data = nexus_inbox._load()
        record = data.get(mid)
        if not is_direct_inbound_external(record):
            return False
        assert isinstance(record, dict)
        status = str(record.get("processing_status") or "").strip()
        if status in nexus_inbox.UNFINISHED:
            return False
        already_archived = (
            record.get("archived_reason") == ARCHIVED_REASON_CLOSED_TASK
            and status == "processed"
        )
        if not already_archived:
            if status == "pending":
                nexus_attention._saet_behandlet(record, reason)
            record["archived_reason"] = ARCHIVED_REASON_CLOSED_TASK
            record["archived_at"] = ts
            record["closed_task"] = safe_closed
            data[mid] = record
            nexus_inbox._save(data)
            changed = True

    _close_inbox_row(mid, reason)
    if changed:
        nexus_inbox._publish(
            "nexus.message_archived_closed_task",
            {
                "message_id": mid,
                "side_task_id": safe_closed["side_task_id"],
                "task_status": safe_closed["status"],
                "resolved_at": safe_closed["resolved_at"],
                "stage": stage,
            },
        )
    return changed


def archive_if_target_task_closed(
    message_id: str,
    *,
    now: float | None = None,
    stage: str = "intake",
) -> dict[str, Any] | None:
    """Check one message's target side task; archive and return closed metadata if closed."""
    from core.services import nexus_inbox

    mid = str(message_id or "").strip()
    if not mid:
        return None
    messages = nexus_inbox._load()
    record = messages.get(mid)
    if not is_direct_inbound_external(record):
        return None
    target_tid = resolve_target_side_task_id(record, messages=messages)
    if not target_tid:
        return None
    closed_task = lookup_closed_side_task(target_tid)
    if not closed_task:
        return None
    archive_message_for_closed_task(mid, closed_task, now=now, stage=stage)
    return closed_task


__all__ = [
    "ARCHIVED_REASON_CLOSED_TASK",
    "CLOSED_TASK_STATUSES",
    "archive_if_target_task_closed",
    "archive_message_for_closed_task",
    "extract_side_task_ref",
    "format_closed_task_reason",
    "is_direct_inbound_external",
    "load_tasks_index",
    "lookup_closed_side_task",
    "resolve_target_side_task_id",
]
