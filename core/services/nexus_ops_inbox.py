"""Nexus gateway operations for inbox, outbox, threads and side tasks.

Implements the inbox, outbox, thread and task operations declared in
``core/services/nexus_operations.py`` and authorised in
``core/services/mcp_capabilities.py`` (``OPERATION_CAPABILITIES``).

Design invariants:
* Closed, static dispatch only — no dynamic imports, no raw SQL, no caller paths.
* Every handler checks the calling principal's verified mandate and required
  capability fail-closed before reading or writing any store.
* Strict object boundaries:
  - ``inbox.*`` / ``outbox.list``: only rows owned by the calling principal.
  - ``thread.*``: only messages owned by the calling principal, filtered BEFORE
    grouping by ``thread_id`` so a colliding caller-supplied ``thread_id`` can
    never expose another principal's messages.
  - ``tasks.*`` / ``task.*``: only side tasks linked from the calling
    principal's own handed-over proposals or explicitly owned by that principal
    (``owner_user_id == principal``). Unverified caller-supplied ``task_id``
    fields in inbox messages never grant task access.
* Anti-probing: foreign object IDs return the exact same ``not_found`` response
  as nonexistent IDs, and local filesystem paths are never returned.
* ``task.relations`` remains ``declared`` (``load=None``) because ``side_tasks``
  stores run/assignment/session links but has no parent-task, child-task, or
  dependency relation store yet.
"""
from __future__ import annotations

import json
import logging
import math
import re
import time
from pathlib import Path
from typing import Any

from core.runtime import state_store
from core.services import nexus_collaboration as nx
from core.services import nexus_inbox, side_tasks
from core.services.nexus_events import outbox as nexus_outbox
from core.services.nexus_operation_contract import Operation

logger = logging.getLogger(__name__)

MAX_LIMIT = 100
DEFAULT_LIMIT = 20
MAX_ID_LEN = 120
MAX_QUERY_LEN = 200
MAX_ACK_NOTE_LEN = 240
MAX_BODY_READ_BYTES = nexus_inbox.MAX_BODY + 4096

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,120}$")
_SAFE_FILENAME_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
_OUTBOX_STATES = frozenset({"pending", "delivered", "dead"})


# ── authorisation & input helpers ────────────────────────────────────────
def _require(mandate: dict[str, Any] | None, capability: str) -> tuple[str | None, dict[str, Any] | None]:
    """Verify mandate identity, active state and required capability fail-closed."""
    if not isinstance(mandate, dict):
        return None, {"status": "error", "code": "DENIED", "error": "no active mandate"}
    if "state" in mandate and str(mandate.get("state") or "").strip().lower() != "active":
        return None, {"status": "error", "code": "DENIED", "error": "mandate is not active"}
    principal = str(mandate.get("principal_id") or "").strip()
    if not principal:
        return None, {"status": "error", "code": "DENIED", "error": "missing verified principal_id"}
    caps = frozenset(str(c) for c in (mandate.get("capabilities") or ()))
    if "*" not in caps and capability not in caps:
        return None, {"status": "error", "code": "DENIED", "error": f"missing capability {capability}"}
    return principal, None


def _ensure_params(params: Any) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    if params is None:
        return {}, None
    if not isinstance(params, dict):
        return None, {"status": "error", "code": "INVALID_PARAMS", "error": "params must be an object"}
    return params, None


def _parse_limit(params: dict[str, Any], *, default: int = DEFAULT_LIMIT) -> tuple[int | None, dict[str, Any] | None]:
    raw = params.get("limit", default)
    if raw is None:
        return default, None
    if isinstance(raw, bool) or not isinstance(raw, int):
        return None, {"status": "error", "code": "INVALID_PARAMS", "error": "limit must be an integer"}
    if raw < 1:
        return None, {"status": "error", "code": "INVALID_PARAMS", "error": "limit must be >= 1"}
    return min(raw, MAX_LIMIT), None


def _parse_id(params: dict[str, Any], key: str) -> tuple[str | None, dict[str, Any] | None]:
    raw = params.get(key)
    if not isinstance(raw, str):
        return None, {"status": "error", "code": "INVALID_PARAMS", "error": f"{key} is required"}
    val = raw.strip()
    if not val or len(val) > MAX_ID_LEN or "\x00" in val or ".." in val or "/" in val or "\\" in val:
        return None, {"status": "error", "code": "INVALID_PARAMS", "error": f"invalid {key}"}
    if not _SAFE_ID_RE.match(val):
        return None, {"status": "error", "code": "INVALID_PARAMS", "error": f"invalid {key}"}
    return val, None


def _parse_optional_str(
    params: dict[str, Any], key: str, *, max_len: int = MAX_QUERY_LEN
) -> tuple[str | None, dict[str, Any] | None]:
    raw = params.get(key)
    if raw is None:
        return "", None
    if not isinstance(raw, str):
        return None, {"status": "error", "code": "INVALID_PARAMS", "error": f"{key} must be a string"}
    val = raw.strip()
    if len(val) > max_len or "\x00" in val:
        return None, {"status": "error", "code": "INVALID_PARAMS", "error": f"invalid {key}"}
    return val, None


def _format_cursor(key: tuple[float, str]) -> str:
    return f"{key[0]!r}|{key[1]}"


def _parse_cursor(raw: str) -> tuple[float, str] | None:
    """Cursor = ``<created_at>|<message_id>``. ``0|`` starts from the beginning. Opaque to callers."""
    ts, sep, mid = raw.partition("|")
    if not sep or (mid and not _SAFE_FILENAME_ID_RE.match(mid)):
        return None
    try:
        timestamp = float(ts)
        return (timestamp, mid) if math.isfinite(timestamp) else None
    except ValueError:  # ugyldig cursor er et kalders-problem: None -> INVALID_PARAMS, ikke en krasch
        return None


# ── inbox / thread helpers ───────────────────────────────────────────────
def _is_own_message(record: dict[str, Any], principal: str) -> bool:
    """True only if the calling principal is sender or recipient of this message."""
    if not isinstance(record, dict) or not principal:
        return False
    recipients = record.get("recipient_principals")
    in_recipients = isinstance(recipients, list) and principal in recipients
    return (
        str(record.get("sender_principal") or "") == principal
        or str(record.get("recipient_principal") or "") == principal
        or in_recipients
    )


def _message_summary_row(record: dict[str, Any]) -> dict[str, Any]:
    """Safe metadata projection of a nexus_messages row — never exposes paths or idempotency keys."""
    delivery_status = nexus_inbox._default_delivery_status(record)
    read_status = str(record.get("read_status") or "unread")
    model_activation_status = str(record.get("model_activation_status") or "not_activated")
    if record.get("notification_event_ids"):
        from core.services.nexus_peer_messaging import _reconcile_status

        axes = _reconcile_status(record)
        delivery_status = axes["delivery_status"]
        read_status = axes["read_status"]
        model_activation_status = axes["model_activation_status"]
    return {
        "message_id": str(record.get("message_id") or ""),
        "thread_id": str(record.get("thread_id") or ""),
        "room_id": str(record.get("room_id") or ""),
        "sender_principal": str(record.get("sender_principal") or ""),
        "recipient_principal": str(record.get("recipient_principal") or ""),
        "recipient_principals": list(record.get("recipient_principals") or []),
        "message_type": str(record.get("message_type") or ""),
        "priority": str(record.get("priority") or ""),
        "summary": str(record.get("summary") or ""),
        "processing_status": str(record.get("processing_status") or ""),
        "delivery_status": delivery_status,
        "read_status": read_status,
        "model_activation_status": model_activation_status,
        "created_at": record.get("created_at"),
        "reply_to": str(record.get("reply_to") or ""),
        "task_id": str(record.get("task_id") or ""),
        "run_id": str(record.get("run_id") or ""),
        "assignment_id": str(record.get("assignment_id") or ""),
        "correlation_id": str(record.get("correlation_id") or ""),
        "evidence_refs": list(record.get("evidence_refs") or []),
        "response_refs": list(record.get("response_refs") or []),
        "body_bytes": int(record.get("body_bytes") or 0),
        "automatic": bool(record.get("automatic", False)),
        "auto_reply": bool(record.get("auto_reply", False)),
        "acknowledged": bool(record.get("acknowledged", False)),
        "acknowledged_at": record.get("acknowledged_at"),
    }


def _read_message_body(message_id: str) -> tuple[str | None, bool]:
    """Read a message body strictly from ``nexus_inbox._root()`` — never from caller input."""
    if not _SAFE_FILENAME_ID_RE.match(message_id):
        return None, False
    root = Path(nexus_inbox._root()).resolve()
    candidate = root / f"{message_id}.md"
    try:
        if candidate.is_symlink():
            return None, False
        resolved = candidate.resolve()
        if resolved.parent != root or not resolved.is_file():
            return None, False
        with resolved.open("rb") as handle:
            raw = handle.read(MAX_BODY_READ_BYTES + 1)
        text = raw[:MAX_BODY_READ_BYTES].decode("utf-8", errors="replace")
        return text, True
    except OSError:
        logger.warning("nexus_ops_inbox: could not read body for message %s", message_id, exc_info=True)
        return None, False


def _publish_event(kind: str, payload: dict[str, Any]) -> bool:
    try:
        from core.eventbus.bus import event_bus

        event_bus.publish(kind, payload)
        return True
    except Exception:
        logger.warning("nexus_ops_inbox: could not publish %s", kind, exc_info=True)
        return False


def _outbox_correlation_id(row: dict[str, Any]) -> str:
    raw = row.get("body")
    if not isinstance(raw, str) or not raw:
        return ""
    try:
        parsed = json.loads(raw)
    except ValueError:  # body is not JSON: no correlation id to read, and the outbox row itself is still valid
        return ""
    if not isinstance(parsed, dict):
        return ""
    data = parsed.get("data")
    if not isinstance(data, dict):
        return ""
    return str(data.get("correlation_id") or "").strip()


def _outbox_row_projection(row: dict[str, Any]) -> dict[str, Any]:
    """Safe projection of a durable outbox row with its per-attempt log."""
    log_entries = []
    for entry in (row.get("log") or []):
        if not isinstance(entry, dict):
            continue
        item: dict[str, Any] = {
            "at": entry.get("at"),
            "state": entry.get("state"),
            "attempt": entry.get("attempt"),
            "http_status": entry.get("http_status"),
            "error": str(entry.get("error") or ""),
            "redelivery": int(entry.get("redelivery") or 0),
        }
        if entry.get("note"):
            item["note"] = str(entry["note"])
        log_entries.append(item)
    return {
        "event_id": str(row.get("event_id") or ""),
        "event_name": str(row.get("event_name") or ""),
        "subscription_id": str(row.get("subscription_id") or ""),
        "state": str(row.get("state") or ""),
        "attempts": int(row.get("attempts") or 0),
        "redeliveries": int(row.get("redeliveries") or 0),
        "created_at": row.get("created_at"),
        "next_attempt_at": row.get("next_attempt_at"),
        "finished_at": row.get("finished_at"),
        "last_status": row.get("last_status"),
        "last_error": str(row.get("last_error") or ""),
        "correlation_id": _outbox_correlation_id(row),
        "log": log_entries,
    }


# ── inbox / outbox / thread service handlers ─────────────────────────────
def list_messages(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    """List the calling principal's own messages (metadata only, no bodies)."""
    principal, err = _require(mandate, "nexus.inbox.read")
    if err:
        return err
    p, err = _ensure_params(params)
    if err:
        return err
    limit, err = _parse_limit(p)
    if err:
        return err
    status_filter, err = _parse_optional_str(p, "status", max_len=40)
    if err:
        return err
    thread_filter, err = _parse_optional_str(p, "thread_id", max_len=MAX_ID_LEN)
    if err:
        return err

    unacked = p.get("unacknowledged", False)
    if not isinstance(unacked, bool):
        return {"status": "error", "code": "INVALID_PARAMS", "error": "unacknowledged must be a boolean"}
    after_raw, err = _parse_optional_str(p, "after", max_len=MAX_ID_LEN + 32)
    if err:
        return err
    after = _parse_cursor(after_raw) if after_raw else None
    if after_raw and after is None:
        return {"status": "error", "code": "INVALID_PARAMS", "error": "after must be a cursor from a previous list"}

    before_raw, err = _parse_optional_str(p, "before", max_len=MAX_ID_LEN + 32)
    if err:
        return err
    before = _parse_cursor(before_raw) if before_raw else None
    if (before_raw and before is None) or (before_raw and after_raw):
        return {"status": "error", "code": "INVALID_PARAMS", "error": "before must be a valid cursor and cannot be combined with after"}

    def _key(r: dict[str, Any]) -> tuple[float, str]:
        return (float(r.get("created_at") or 0.0), str(r.get("message_id") or ""))

    data = nexus_inbox._load()
    mine = [
        rec for rec in data.values()
        if _is_own_message(rec, principal)
        and (not status_filter or str(rec.get("processing_status") or "") == status_filter)
        and (not thread_filter or str(rec.get("thread_id") or "") == thread_filter)
        and (not unacked or not bool(rec.get("acknowledged", False)))
        and (after is None or _key(rec) > after)
        and (before is None or _key(rec) < before)
    ]
    if after is not None:
        # Resume mode: oldest first, so a page never skips what lies between two pages.
        mine.sort(key=_key)
    else:
        mine.sort(key=_key, reverse=True)
    page = mine[:limit]
    out: dict[str, Any] = {
        "status": "ok",
        "messages": [_message_summary_row(r) for r in page],
        "total": len(mine),
    }
    if after is not None:
        out["next_cursor"] = _format_cursor(_key(page[-1])) if page else after_raw
    else:
        out["next_before"] = _format_cursor(_key(page[-1])) if page else before_raw
    out["has_more"] = len(mine) > len(page)
    return out


def read_message(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    """Read one of the calling principal's own messages together with its body."""
    principal, err = _require(mandate, "nexus.inbox.read")
    if err:
        return err
    p, err = _ensure_params(params)
    if err:
        return err
    message_id, err = _parse_id(p, "message_id")
    if err:
        return err

    record = nexus_inbox._load().get(message_id)
    if not record or not _is_own_message(record, principal):
        return {"status": "error", "code": "not_found", "error": "no such message"}

    body, body_available = _read_message_body(str(record.get("message_id") or ""))
    row = _message_summary_row(record)
    row["body"] = body
    row["body_available"] = body_available
    if record.get("ack_note"):
        row["ack_note"] = str(record["ack_note"])
    return {"status": "ok", "message": row}


def acknowledge(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    """Record an idempotent acknowledgement on the calling principal's own message.

    Never deletes a message and never touches messages belonging to other principals.
    """
    principal, err = _require(mandate, "nexus.inbox.ack")
    if err:
        return err
    p, err = _ensure_params(params)
    if err:
        return err
    message_id, err = _parse_id(p, "message_id")
    if err:
        return err
    note, err = _parse_optional_str(p, "note", max_len=MAX_ACK_NOTE_LEN)
    if err:
        return err

    ts = time.time()
    already = False
    ack_at: float = ts
    with state_store.med_laas(nexus_inbox.STORE):
        data = nexus_inbox._load()
        record = data.get(message_id)
        if not record or not _is_own_message(record, principal):
            return {"status": "error", "code": "not_found", "error": "no such message"}
        if record.get("acknowledged") is True:
            already = True
            ack_at = float(record.get("acknowledged_at") or ts)
        else:
            record["acknowledged"] = True
            record["acknowledged_at"] = ts
            record["acknowledged_by"] = principal
            if note:
                record["ack_note"] = note
            data[message_id] = record
            nexus_inbox._save(data)

    event_published = True
    if not already:
        event_published = _publish_event(
            "nexus.message_acknowledged",
            {"message_id": message_id, "principal_id": principal, "acknowledged_at": ack_at},
        )
    return {
        "status": "ok",
        "message_id": message_id,
        "acknowledged": True,
        "acknowledged_at": ack_at,
        "already_acknowledged": already,
        "event_published": event_published,
    }


def list_outbox(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    """List the calling principal's own durable outbox rows with per-attempt delivery logs."""
    principal, err = _require(mandate, "nexus.inbox.read")
    if err:
        return err
    p, err = _ensure_params(params)
    if err:
        return err
    limit, err = _parse_limit(p)
    if err:
        return err
    state_filter, err = _parse_optional_str(p, "state", max_len=32)
    if err:
        return err
    if state_filter and state_filter not in _OUTBOX_STATES:
        return {
            "status": "error",
            "code": "INVALID_PARAMS",
            "error": f"state must be one of {sorted(_OUTBOX_STATES)}",
        }

    data = nexus_outbox._load()
    mine = [
        row for row in data.values()
        if isinstance(row, dict)
        and str(row.get("principal_id") or "") == principal
        and (not state_filter or str(row.get("state") or "") == state_filter)
    ]
    mine.sort(key=lambda r: (float(r.get("created_at") or 0.0), str(r.get("event_id") or "")), reverse=True)
    return {
        "status": "ok",
        "outbox": [_outbox_row_projection(r) for r in mine[:limit]],
        "total": len(mine),
    }


def list_threads(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    """List collaboration threads the calling principal participates in."""
    principal, err = _require(mandate, "nexus.thread.read")
    if err:
        return err
    p, err = _ensure_params(params)
    if err:
        return err
    limit, err = _parse_limit(p)
    if err:
        return err

    data = nexus_inbox._load()
    grouped: dict[str, list[dict[str, Any]]] = {}
    for rec in data.values():
        if not _is_own_message(rec, principal):
            continue
        tid = str(rec.get("thread_id") or "").strip()
        if not tid:
            continue
        grouped.setdefault(tid, []).append(rec)

    threads: list[dict[str, Any]] = []
    for tid, msgs in grouped.items():
        msgs.sort(key=lambda r: (float(r.get("created_at") or 0.0), str(r.get("message_id") or "")))
        latest = msgs[-1]
        first = msgs[0]
        threads.append({
            "thread_id": tid,
            "message_count": len(msgs),
            "first_created_at": first.get("created_at"),
            "latest_created_at": latest.get("created_at"),
            "latest_message_id": str(latest.get("message_id") or ""),
            "latest_summary": str(latest.get("summary") or ""),
            "latest_processing_status": str(latest.get("processing_status") or ""),
            "unacknowledged_count": sum(1 for m in msgs if not bool(m.get("acknowledged", False))),
            "task_ids": sorted({str(m.get("task_id") or "") for m in msgs if str(m.get("task_id") or "")}),
            "correlation_ids": sorted({str(m.get("correlation_id") or "") for m in msgs if str(m.get("correlation_id") or "")}),
        })
    threads.sort(key=lambda t: (float(t.get("latest_created_at") or 0.0), t["thread_id"]), reverse=True)
    return {"status": "ok", "threads": threads[:limit], "total": len(threads)}


def read_thread(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    """Read one collaboration thread's ordered messages belonging to the calling principal."""
    principal, err = _require(mandate, "nexus.thread.read")
    if err:
        return err
    p, err = _ensure_params(params)
    if err:
        return err
    thread_id, err = _parse_id(p, "thread_id")
    if err:
        return err
    include_bodies = p.get("include_bodies", True)
    if not isinstance(include_bodies, bool):
        return {"status": "error", "code": "INVALID_PARAMS", "error": "include_bodies must be a boolean"}

    limit, err = _parse_limit(p, default=MAX_LIMIT)
    if err:
        return err
    order = p.get("order", "asc")
    if order not in ("asc", "desc"):
        return {"status": "error", "code": "INVALID_PARAMS", "error": "order must be asc or desc"}
    cursor = p.get("cursor")
    anchor = _parse_cursor(cursor) if isinstance(cursor, str) and len(cursor) <= 160 else None
    if cursor is not None and anchor is None:
        return {"status": "error", "code": "INVALID_PARAMS", "error": "invalid cursor"}
    data = nexus_inbox._load()
    msgs = [
        rec for rec in data.values()
        if str(rec.get("thread_id") or "") == thread_id and _is_own_message(rec, principal)
    ]
    if not msgs:
        return {"status": "error", "code": "not_found", "error": "no such thread"}
    key = lambda r: (float(r.get("created_at") or 0.0), str(r.get("message_id") or ""))
    msgs.sort(key=key, reverse=order == "desc")
    total = len(msgs)
    if anchor is not None:
        msgs = [r for r in msgs if (key(r) < anchor if order == "desc" else key(r) > anchor)]
    page = msgs[:limit]
    more = len(msgs) > limit

    projected: list[dict[str, Any]] = []
    for rec in page:
        row = _message_summary_row(rec)
        if include_bodies:
            body, body_available = _read_message_body(row["message_id"])
            row["body"] = body
            row["body_available"] = body_available
        projected.append(row)
    return {
        "status": "ok",
        "thread_id": thread_id,
        "message_count": total,
        "order": order,
        "has_more": more,
        "next_cursor": _format_cursor(key(page[-1])) if more else None,
        "truncated": more,
        "messages": projected,
    }


# ── task authorisation & projection helpers ──────────────────────────────
def _own_proposals_by_task(principal: str) -> dict[str, dict[str, Any]]:
    """Map ``side_task_id -> proposal`` for handed-over proposals filed by ``principal``."""
    proposals = nx._load()
    mapping: dict[str, dict[str, Any]] = {}
    for prop in proposals.values():
        if not isinstance(prop, dict):
            continue
        if str(prop.get("principal_id") or "") != principal:
            continue
        sid = str(prop.get("side_task_id") or "").strip()
        if sid:
            mapping[sid] = prop
    return mapping


def _is_authorised_task(
    record: dict[str, Any], principal: str, own_proposals: dict[str, dict[str, Any]]
) -> bool:
    """True only if ``principal`` owns the task or filed the handed-over proposal behind it."""
    if not isinstance(record, dict) or not principal:
        return False
    sid = str(record.get("side_task_id") or "").strip()
    if sid and sid in own_proposals:
        return True
    owner = str(record.get("owner_user_id") or "").strip()
    return bool(owner) and owner == principal


def _task_row_projection(record: dict[str, Any], proposal: dict[str, Any] | None) -> dict[str, Any]:
    """Safe list-row projection of one side task — never exposes local storage paths."""
    return {
        "side_task_id": str(record.get("side_task_id") or ""),
        "title": str(record.get("title") or ""),
        "tldr": str(record.get("tldr") or ""),
        "status": str(record.get("status") or ""),
        "autonomy_mode": str(record.get("autonomy_mode") or ""),
        "created_at": str(record.get("created_at") or ""),
        "updated_at": str(record.get("updated_at") or ""),
        "resolved_at": str(record.get("resolved_at") or ""),
        "prompt_chars": int(record.get("prompt_chars") or len(str(record.get("prompt") or ""))),
        "proposal_id": str(proposal.get("proposal_id") or "") if proposal else "",
    }


def _load_authorised_task(
    principal: str, side_task_id: str
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, dict[str, Any] | None]:
    """Verify and load one authorised side task, distinguishing unreadable store from not_found."""
    if state_store.er_ulaesbar(side_tasks._STATE_KEY):
        return None, None, {
            "status": "error",
            "code": "TASK_UNREADABLE",
            "error": "side-task store could not be read",
        }
    lookup = side_tasks.verify_side_task(side_task_id)
    if lookup.get("status") == "error":
        return None, None, {
            "status": "error",
            "code": "TASK_UNREADABLE",
            "error": "side-task store could not be read",
        }
    if lookup.get("status") != "ok":
        return None, None, {"status": "error", "code": "not_found", "error": "no such task"}
    record = dict(lookup.get("record") or {})
    own_proposals = _own_proposals_by_task(principal)
    if not _is_authorised_task(record, principal, own_proposals):
        return None, None, {"status": "error", "code": "not_found", "error": "no such task"}
    return record, own_proposals.get(side_task_id), None


# ── task service handlers ────────────────────────────────────────────────
def search_tasks(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    """Search side tasks authorised for the calling principal."""
    principal, err = _require(mandate, "nexus.task.read")
    if err:
        return err
    p, err = _ensure_params(params)
    if err:
        return err
    limit, err = _parse_limit(p)
    if err:
        return err
    query, err = _parse_optional_str(p, "query", max_len=MAX_QUERY_LEN)
    if err:
        return err
    status_filter, err = _parse_optional_str(p, "status", max_len=40)
    if err:
        return err

    if state_store.er_ulaesbar(side_tasks._STATE_KEY):
        return {
            "status": "error",
            "code": "TASK_UNREADABLE",
            "error": "side-task store could not be read",
        }

    own_proposals = _own_proposals_by_task(principal)
    needle = query.lower()
    status_needle = status_filter.lower()
    matches: list[dict[str, Any]] = []
    for rec in side_tasks._load_all():
        if not _is_authorised_task(rec, principal, own_proposals):
            continue
        if status_needle and str(rec.get("status") or "").lower() != status_needle:
            continue
        if needle:
            haystack = " ".join(
                (
                    str(rec.get("side_task_id") or ""),
                    str(rec.get("title") or ""),
                    str(rec.get("tldr") or ""),
                    str(rec.get("status") or ""),
                )
            ).lower()
            if needle not in haystack:
                continue
        matches.append(rec)

    matches.sort(key=lambda r: (str(r.get("created_at") or ""), str(r.get("side_task_id") or "")), reverse=True)
    return {
        "status": "ok",
        "tasks": [
            _task_row_projection(r, own_proposals.get(str(r.get("side_task_id") or "")))
            for r in matches[:limit]
        ],
        "total": len(matches),
    }


def read_task(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    """Read one authorised side task with its full mandate (never exposing local paths)."""
    principal, err = _require(mandate, "nexus.task.read")
    if err:
        return err
    p, err = _ensure_params(params)
    if err:
        return err
    side_task_id, err = _parse_id(p, "side_task_id")
    if err:
        return err

    record, proposal, err = _load_authorised_task(principal, side_task_id)
    if err:
        return err
    assert record is not None

    mandat_view = dict(side_tasks.projektion(record))
    mandat_view.pop("original", None)  # never leak internal filesystem layout
    task_out: dict[str, Any] = {
        "side_task_id": str(record.get("side_task_id") or ""),
        "title": str(record.get("title") or ""),
        "tldr": str(record.get("tldr") or ""),
        "prompt": str(record.get("prompt") or ""),
        "prompt_chars": int(record.get("prompt_chars") or len(str(record.get("prompt") or ""))),
        "status": str(record.get("status") or ""),
        "autonomy_mode": str(record.get("autonomy_mode") or ""),
        "max_minutes": int(record.get("max_minutes") or 0),
        "max_tool_calls": int(record.get("max_tool_calls") or 0),
        "created_at": str(record.get("created_at") or ""),
        "updated_at": str(record.get("updated_at") or ""),
        "resolved_at": str(record.get("resolved_at") or ""),
        "not_before": str(record.get("not_before") or ""),
        "bevis": str(record.get("bevis") or ""),
        "evidence": str(record.get("evidence") or ""),
        "lukket_af": str(record.get("lukket_af") or ""),
        "state_reason": str(record.get("state_reason") or ""),
        "dismiss_reason": str(record.get("dismiss_reason") or ""),
        "autonomy_attempts": int(record.get("autonomy_attempts") or 0),
        "mandat": mandat_view,
    }
    if proposal:
        task_out["lineage"] = {
            "proposal_id": str(proposal.get("proposal_id") or ""),
            "proposal_status": str(proposal.get("status") or ""),
            "approved_by": str(proposal.get("resolved_by") or ""),
            "approved_hash": str(proposal.get("approved_hash") or ""),
        }
    return {"status": "ok", "task": task_out}


def task_history(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    """Read the lifecycle journal, edits and evidence for one authorised side task."""
    principal, err = _require(mandate, "nexus.task.read")
    if err:
        return err
    p, err = _ensure_params(params)
    if err:
        return err
    side_task_id, err = _parse_id(p, "side_task_id")
    if err:
        return err

    record, proposal, err = _load_authorised_task(principal, side_task_id)
    if err:
        return err
    assert record is not None

    transitions = [
        {
            "from": str(t.get("from") or ""),
            "to": str(t.get("to") or ""),
            "at": str(t.get("at") or ""),
            "reason": str(t.get("reason") or ""),
            "actor": str(t.get("actor") or ""),
        }
        for t in (record.get("transition_history") or [])
        if isinstance(t, dict)
    ]
    edits = [
        {
            "at": str(e.get("at") or ""),
            "fields": sorted(e.get("felter").keys()) if isinstance(e.get("felter"), dict) else [],
        }
        for e in (record.get("redigeringer") or [])
        if isinstance(e, dict)
    ]
    timestamps = {
        k: str(record.get(k) or "")
        for k in (
            "created_at", "queued_at", "activated_at", "running_at",
            "paused_at", "blocked_at", "failed_at", "snoozed_at",
            "updated_at", "resolved_at",
        )
        if record.get(k)
    }
    proposal_history = [
        {
            "at": str(h.get("at") or ""),
            "event": str(h.get("event") or ""),
            "by": str(h.get("by") or ""),
            **({"message_id": str(h["message_id"])} if h.get("message_id") else {}),
        }
        for h in ((proposal.get("history") or []) if proposal else [])
        if isinstance(h, dict)
    ]
    # External comments live in their own table and are read here so the task's
    # history is complete in one place. They are EXTERNAL DATA: they are never
    # instructions, never approvals, and nothing in this read path can start a
    # run or change the task.
    try:
        from core.services import nexus_task_comment_store as _comments

        comments = [
            {
                "comment_id": c.get("comment_id", ""),
                "principal_id": c.get("principal_id", ""),
                "kind": c.get("kind", ""),
                "body": c.get("body", ""),
                "evidence_refs": c.get("evidence_refs", []),
                "reply_to": c.get("reply_to", ""),
                "created_at": c.get("created_at", ""),
            }
            for c in _comments.list_comments(side_task_id)
        ]
    except Exception as exc:  # noqa: BLE001 — an unreadable comment store must not hide the history
        logger.warning("task.history: kunne ikke laese kommentarer for %s: %s", side_task_id, exc)
        comments = []

    return {
        "status": "ok",
        "side_task_id": side_task_id,
        "current_status": str(record.get("status") or ""),
        "timestamps": timestamps,
        "transitions": transitions,
        "edits": edits,
        "proposal_history": proposal_history,
        "comments": comments,
        "evidence": {
            "filing_evidence": str(record.get("evidence") or ""),
            "closure_bevis": str(record.get("bevis") or ""),
            "lukket_af": str(record.get("lukket_af") or ""),
            "state_reason": str(record.get("state_reason") or ""),
            "dismiss_reason": str(record.get("dismiss_reason") or ""),
        },
    }


# ── exported registry slice ──────────────────────────────────────────────
OPERATIONS: dict[str, Operation] = {
    "inbox.list": Operation(
        id="inbox.list",
        version="1",
        domain="inbox",
        summary="Your pending and previous messages",
        capability="nexus.inbox.read",
        mutation=False,
        approval="none",
        object_boundary="own messages only",
        service="nexus_ops_inbox.list_messages",
        evidence="message rows, no bodies",
        input_schema={
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "minimum": 1, "maximum": MAX_LIMIT},
                "status": {"type": "string"},
                "thread_id": {"type": "string"},
                "unacknowledged": {"type": "boolean"},
                "before": {"type": "string", "description": "newest-first paging cursor from next_before; cannot combine with after"},
                "after": {"type": "string", "description": "resume cursor; '0|' = from the start; use next_cursor"},
            },
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {"status": {"type": "string"}, "messages": {"type": "array"}, "total": {"type": "integer"},
                           "next_cursor": {"type": "string"}, "next_before": {"type": "string"}, "has_more": {"type": "boolean"}},
        },
        limits={"max_rows": MAX_LIMIT},
        status="tested",
        load=list_messages,
    ),
    "inbox.read": Operation(
        id="inbox.read",
        version="1",
        domain="inbox",
        summary="One of your messages with its body",
        capability="nexus.inbox.read",
        mutation=False,
        approval="none",
        object_boundary="own messages only",
        service="nexus_ops_inbox.read_message",
        evidence="message record",
        input_schema={
            "type": "object",
            "required": ["message_id"],
            "properties": {"message_id": {"type": "string"}},
            "additionalProperties": False,
        },
        output_schema={"type": "object", "properties": {"status": {"type": "string"}, "message": {"type": "object"}}},
        limits={"max_body_bytes": MAX_BODY_READ_BYTES},
        status="tested",
        load=read_message,
    ),
    "inbox.ack": Operation(
        id="inbox.ack",
        version="1",
        domain="inbox",
        summary="Record that you have handled your own message",
        capability="nexus.inbox.ack",
        mutation=True,
        approval="none",
        object_boundary="own messages only",
        service="nexus_ops_inbox.acknowledge",
        evidence="ack row + event",
        input_schema={
            "type": "object",
            "required": ["message_id"],
            "properties": {
                "message_id": {"type": "string"},
                "note": {"type": "string", "maxLength": MAX_ACK_NOTE_LEN},
            },
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {
                "status": {"type": "string"},
                "message_id": {"type": "string"},
                "acknowledged": {"type": "boolean"},
                "acknowledged_at": {"type": "number"},
                "already_acknowledged": {"type": "boolean"},
            },
        },
        limits={"max_note_chars": MAX_ACK_NOTE_LEN},
        status="tested",
        load=acknowledge,
    ),
    "outbox.list": Operation(
        id="outbox.list",
        version="1",
        domain="inbox",
        summary="Your sent messages and their delivery state",
        capability="nexus.inbox.read",
        mutation=False,
        approval="none",
        object_boundary="own outbox only",
        service="nexus_ops_inbox.list_outbox",
        evidence="outbox rows with per-attempt log",
        input_schema={
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "minimum": 1, "maximum": MAX_LIMIT},
                "state": {"type": "string", "enum": sorted(_OUTBOX_STATES)},
            },
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {"status": {"type": "string"}, "outbox": {"type": "array"}, "total": {"type": "integer"}},
        },
        limits={"max_rows": MAX_LIMIT},
        status="tested",
        load=list_outbox,
    ),
    "thread.list": Operation(
        id="thread.list",
        version="1",
        domain="thread",
        summary="Active and historical collaboration threads",
        capability="nexus.thread.read",
        mutation=False,
        approval="none",
        object_boundary="threads you participate in",
        service="nexus_ops_inbox.list_threads",
        evidence="thread index",
        input_schema={
            "type": "object",
            "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": MAX_LIMIT}},
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {"status": {"type": "string"}, "threads": {"type": "array"}, "total": {"type": "integer"}},
        },
        limits={"max_rows": MAX_LIMIT},
        status="tested",
        load=list_threads,
    ),
    "thread.read": Operation(
        id="thread.read",
        version="1",
        domain="thread",
        summary="One bounded page of a collaboration thread",
        capability="nexus.thread.read",
        mutation=False,
        approval="none",
        object_boundary="threads you participate in",
        service="nexus_ops_inbox.read_thread",
        evidence="ordered messages",
        input_schema={
            "type": "object",
            "required": ["thread_id"],
            "properties": {
                "thread_id": {"type": "string"},
                "include_bodies": {"type": "boolean"},
                "limit": {"type": "integer", "minimum": 1, "maximum": MAX_LIMIT},
                "order": {"type": "string", "enum": ["asc", "desc"], "default": "asc"},
                "cursor": {"type": "string", "maxLength": 160},
            },
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {
                "status": {"type": "string"},
                "thread_id": {"type": "string"},
                "message_count": {"type": "integer"},
                "messages": {"type": "array"},
            },
        },
        limits={"max_rows": MAX_LIMIT, "max_body_bytes": MAX_BODY_READ_BYTES},
        status="tested",
        load=read_thread,
    ),
    "tasks.search": Operation(
        id="tasks.search",
        version="1",
        domain="task",
        summary="Search authorised side tasks",
        capability="nexus.task.read",
        mutation=False,
        approval="none",
        object_boundary="tasks authorised for this principal",
        service="nexus_ops_inbox.search_tasks",
        evidence="task rows",
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string", "maxLength": MAX_QUERY_LEN},
                "status": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": MAX_LIMIT},
            },
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {"status": {"type": "string"}, "tasks": {"type": "array"}, "total": {"type": "integer"}},
        },
        limits={"max_rows": MAX_LIMIT},
        status="tested",
        load=search_tasks,
    ),
    "task.read": Operation(
        id="task.read",
        version="1",
        domain="task",
        summary="One task with its full mandate",
        capability="nexus.task.read",
        mutation=False,
        approval="none",
        object_boundary="tasks authorised for this principal",
        service="nexus_ops_inbox.read_task",
        evidence="task record",
        input_schema={
            "type": "object",
            "required": ["side_task_id"],
            "properties": {"side_task_id": {"type": "string"}},
            "additionalProperties": False,
        },
        output_schema={"type": "object", "properties": {"status": {"type": "string"}, "task": {"type": "object"}}},
        limits={},
        status="tested",
        load=read_task,
    ),
    "task.history": Operation(
        id="task.history",
        version="1",
        domain="task",
        summary="Status changes and evidence for one task",
        capability="nexus.task.read",
        mutation=False,
        approval="none",
        object_boundary="tasks authorised for this principal",
        service="nexus_ops_inbox.task_history",
        evidence="lifecycle journal",
        input_schema={
            "type": "object",
            "required": ["side_task_id"],
            "properties": {"side_task_id": {"type": "string"}},
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {
                "status": {"type": "string"},
                "side_task_id": {"type": "string"},
                "transitions": {"type": "array"},
                "edits": {"type": "array"},
                "evidence": {"type": "object"},
            },
        },
        limits={"max_transitions": 50},
        status="tested",
        load=task_history,
    ),
}

# `task.relations` is built by its own module (real ``parent_id`` in side_tasks),
# not declared here: a handler without a persisted parent field would fabricate
# empty relations. Lifted at import so the registry stays one table.
def _lift_task_relations() -> None:
    from core.services import nexus_ops_task_relations

    OPERATIONS.update(nexus_ops_task_relations.OPERATIONS)


_lift_task_relations()
