"""Shared side-task reads and comments for Nexus — the shared work queue.

WHY THIS FILE EXISTS
`tasks.search`, `task.read` and `task.history` already exist, but every one of
them is filtered by `_is_authorised_task`: an external principal sees ONLY the
tasks it owns or the handed-over proposal it filed itself. There was no read
surface over the shared queue at all, so a collaborator could not see what the
house was already working on — and therefore could not avoid duplicating it.

This module adds exactly two things:

1. ``tasks.list`` — a read over the SHARED queue: open tasks that are not
   hidden from the chat card, metadata only. The privacy boundary is the one
   the house already maintains for this exact question (``skjult_i_chat``,
   see ``side_tasks.list_open_synlige``): an open task is a visible commitment,
   a hidden one is not in the way. No prompt body, no evidence, no mandate and
   no storage path is exposed for a task the caller does not own — those are
   the object boundaries the owning module already enforces.

2. ``task.comment`` — a durable comment attached to an existing task. It goes
   through ``nexus_act`` like every other mutation and carries its OWN
   capability, ``nexus.task.comment``, so the owner can grant "may comment"
   without granting anything else.

WHY A COMMENT CANNOT BECOME AN INSTRUCTION
The comment lives in its own table (``nexus_task_comment_store``) and nothing
in this module calls into ``side_tasks`` to write. A comment therefore cannot
change the task's prompt, mandate, status, priority or assignment, and cannot
start a run — not because a rule forbids it, but because no code path exists.
The task is only READ here, to verify the caller may see it at all.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from core.runtime import state_store
from core.services import nexus_task_comment_store as comment_store
from core.services import side_tasks
from core.services.nexus_operation_contract import Operation
from core.services.nexus_ops_inbox import (
    MAX_ID_LEN,
    MAX_QUERY_LEN,
    _ensure_params,
    _is_authorised_task,
    _own_proposals_by_task,
    _parse_id,
    _parse_limit,
    _parse_optional_str,
    _require,
    _task_row_projection,
)

logger = logging.getLogger(__name__)

CAP_READ = "nexus.task.read"
CAP_COMMENT = "nexus.task.comment"

MAX_COMMENT_LIMIT = 100
DEFAULT_COMMENT_LIMIT = 50

#: States the shared queue covers. A closed task is history, not work in flight.
_OPEN_STATUSES = frozenset({"pending", "queued", "activated", "running", "paused", "blocked"})


def _require_visible_task(principal: str, side_task_id: str) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Load a task the principal may SEE — owned by it, or open and not hidden.

    The distinction matters: reading the shared queue grants visibility of the
    queue, not authorship of it. A hidden task is refused exactly like an
    unknown one, so the answer never confirms that a hidden task exists.
    """
    lookup = side_tasks.verify_side_task(side_task_id)
    if lookup.get("status") == "error":
        return None, {"status": "error", "code": "TASK_UNREADABLE",
                      "error": "side-task store could not be read"}
    if lookup.get("status") != "ok":
        return None, {"status": "error", "code": "not_found", "error": "no such task"}
    record = dict(lookup.get("record") or {})
    own_proposals = _own_proposals_by_task(principal)
    if _is_authorised_task(record, principal, own_proposals):
        return record, None
    status = str(record.get("status") or "")
    if status in _OPEN_STATUSES and not record.get("skjult_i_chat"):
        return record, None
    return None, {"status": "error", "code": "not_found", "error": "no such task"}


def _shared_row(record: dict[str, Any], principal: str,
                 own_proposals: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """One row of the shared queue — metadata only, never another principal's content."""
    sid = str(record.get("side_task_id") or "")
    row = _task_row_projection(record, own_proposals.get(sid))
    row["owned_by_caller"] = _is_authorised_task(record, principal, own_proposals)
    try:
        row["comment_count"] = comment_store.count_comments(sid)
    except Exception as exc:  # noqa: BLE001 — a comment count is not worth failing a read
        logger.warning("nexus tasks.list: comment count failed for %s: %s", sid, exc)
        row["comment_count"] = 0
    return row


def list_shared_tasks(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    """List the shared queue of open side tasks (metadata only)."""
    principal, err = _require(mandate, CAP_READ)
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

    cursor = p.get("cursor")
    anchor = None
    if cursor is not None:
        try:
            anchor = json.loads(cursor) if isinstance(cursor, str) and len(cursor) <= 256 else None
        except ValueError:  # malformed page input is rejected before store access
            anchor = None
        if not isinstance(anchor, list) or len(anchor) != 2 or not all(isinstance(v, str) for v in anchor):
            return {"status": "error", "code": "INVALID_PARAMS", "error": "invalid cursor"}
        anchor = tuple(anchor)

    if state_store.er_ulaesbar(side_tasks._STATE_KEY):
        return {"status": "error", "code": "TASK_UNREADABLE",
                "error": "side-task store could not be read"}

    own_proposals = _own_proposals_by_task(principal)
    needle = query.lower()
    status_needle = status_filter.lower()
    rows: list[dict[str, Any]] = []
    for rec in side_tasks.list_open_synlige():
        if str(rec.get("status") or "") not in _OPEN_STATUSES:
            continue
        if status_needle and str(rec.get("status") or "").lower() != status_needle:
            continue
        if needle:
            haystack = " ".join((
                str(rec.get("side_task_id") or ""),
                str(rec.get("title") or ""),
                str(rec.get("tldr") or ""),
                str(rec.get("status") or ""),
            )).lower()
            if needle not in haystack:
                continue
        rows.append(_shared_row(rec, principal, own_proposals))

    key = lambda r: (str(r.get("created_at") or ""), str(r.get("side_task_id") or ""))
    rows.sort(key=key, reverse=True)
    total = len(rows)
    if anchor is not None:
        rows = [r for r in rows if key(r) < anchor]
    page = rows[:limit]
    more = len(rows) > limit
    return {"status": "ok", "tasks": page, "total": total, "has_more": more,
            "next_cursor": json.dumps(key(page[-1]), separators=(",", ":")) if more else None}


def submit_comment(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    """Attach one durable comment to an existing side task.

    Never changes the task and never starts a run: the comment store is a
    separate table, and this handler does not write to ``side_tasks`` at all.
    """
    principal, err = _require(mandate, CAP_COMMENT)
    if err:
        return err
    p, err = _ensure_params(params)
    if err:
        return err
    side_task_id, err = _parse_id(p, "side_task_id")
    if err:
        return err

    body = p.get("body")
    if not isinstance(body, str) or not body.strip():
        return {"status": "error", "code": "INVALID_PARAMS", "error": "body is required"}
    if len(body) > comment_store.MAX_BODY:
        return {"status": "error", "code": "INVALID_PARAMS",
                "error": f"body exceeds {comment_store.MAX_BODY} characters"}

    kind = p.get("kind", "comment")
    if not isinstance(kind, str) or kind.strip().lower() not in comment_store.KINDS:
        return {"status": "error", "code": "INVALID_PARAMS",
                "error": f"kind must be one of {list(comment_store.KINDS)}"}

    reply_to, err = _parse_optional_str(p, "reply_to", max_len=MAX_ID_LEN)
    if err:
        return err
    idempotency_key, err = _parse_optional_str(p, "idempotency_key", max_len=120)
    if err:
        return err

    record, err = _require_visible_task(principal, side_task_id)
    if err:
        return err
    assert record is not None

    try:
        row = comment_store.add_comment(
            side_task_id=side_task_id,
            principal_id=principal,
            body=body,
            kind=kind,
            evidence_refs=p.get("evidence_refs"),
            reply_to=reply_to,
            idempotency_key=idempotency_key,
        )
    except comment_store.CommentStoreError as exc:
        # The store raises ONLY for input it has already rejected, so this
        # is a validation answer to the caller — not a swallowed failure.
        return {"status": "error", "code": "INVALID_PARAMS", "error": str(exc)}

    return {
        "status": "ok",
        "comment": {
            "comment_id": row["comment_id"],
            "side_task_id": row["side_task_id"],
            "principal_id": row["principal_id"],
            "kind": row["kind"],
            "body": row["body"],
            "evidence_refs": row["evidence_refs"],
            "reply_to": row["reply_to"],
            "created_at": row["created_at"],
        },
        "deduplicated": bool(row.get("deduplicated")),
        # Stated explicitly so the caller cannot read a comment as an action.
        "effect": "external_data_only: task content, mandate, status, priority "
                  "and assignment are unchanged; no run was started",
    }


def _comment_projection(row: dict[str, Any]) -> dict[str, Any]:
    """One comment as the shared discussion shows it — never a task field."""
    return {
        "comment_id": str(row.get("comment_id") or ""),
        "side_task_id": str(row.get("side_task_id") or ""),
        "principal_id": str(row.get("principal_id") or ""),
        "kind": str(row.get("kind") or ""),
        "body": str(row.get("body") or ""),
        "evidence_refs": list(row.get("evidence_refs") or []),
        "reply_to": str(row.get("reply_to") or ""),
        "created_at": str(row.get("created_at") or ""),
    }


def read_comments(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    """Read the comment thread on a task the caller may SEE.

    WHY THIS EXISTS (3/12-2026)
    ``task.comment`` gated on VISIBILITY (``_require_visible_task``), but the
    only reader was ``task.history``, which gates on OWNERSHIP. Measured live:
    an external principal wrote a comment to a shared task and then had no way
    back to it — nor to any reply. That is a delivery channel, not a
    conversation. This handler closes the loop by using the SAME boundary as
    the write: you may read the discussion on exactly the tasks you may
    comment on.

    WHAT IT DOES NOT GRANT
    The answer is the discussion and nothing else. The task's prompt, mandate,
    evidence and internal history stay behind ``task.history`` and its
    ownership rule, so reading a thread never widens what a principal can see
    about the work itself.
    """
    principal, err = _require(mandate, CAP_READ)
    if err:
        return err
    p, err = _ensure_params(params)
    if err:
        return err
    side_task_id, err = _parse_id(p, "side_task_id")
    if err:
        return err

    raw_limit = p.get("limit", DEFAULT_COMMENT_LIMIT)
    if isinstance(raw_limit, bool) or not isinstance(raw_limit, int):
        return {"status": "error", "code": "INVALID_PARAMS", "error": "limit must be an integer"}
    if raw_limit < 1 or raw_limit > MAX_COMMENT_LIMIT:
        return {"status": "error", "code": "INVALID_PARAMS",
                "error": f"limit must be between 1 and {MAX_COMMENT_LIMIT}"}

    order = p.get("order", "asc")
    raw_cursor = p.get("cursor")
    cursor = None
    if order not in ("asc", "desc"):
        return {"status": "error", "code": "INVALID_PARAMS", "error": "order must be asc or desc"}
    if raw_cursor is not None:
        import re
        if not isinstance(raw_cursor, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?Z\|[A-Za-z0-9_-]{1,120}", raw_cursor
        ):
            return {"status": "error", "code": "INVALID_PARAMS", "error": "invalid cursor"}
        cursor = tuple(raw_cursor.split("|"))

    record, err = _require_visible_task(principal, side_task_id)
    if err:
        return err
    assert record is not None

    try:
        page = comment_store.page_comments(side_task_id, limit=raw_limit, order=order, cursor=cursor)
        rows, total = page["rows"], page["total"]
    except Exception as exc:  # noqa: BLE001 — an unreadable thread must not read as an empty one
        logger.warning("nexus task.comments: store read failed for %s: %s", side_task_id, exc)
        return {"status": "error", "code": "COMMENTS_UNREADABLE",
                "error": "comment store could not be read"}

    return {
        "status": "ok",
        "side_task_id": side_task_id,
        "comments": [_comment_projection(r) for r in rows],
        "count": len(rows),
        "order": order,
        "has_more": page["has_more"],
        "next_cursor": page["next_cursor"],
        "total": total,
        "boundary": "shared discussion only: the task's prompt, mandate, internal "
                    "evidence and history remain behind task.history and its "
                    "ownership rule",
    }


def _schema(props: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {"type": "object", "properties": props,
                           "additionalProperties": False}
    if required:
        out["required"] = required
    return out


_TASK_ID_PROP = {"type": "string", "description": "Side task id, e.g. side-1a2b3c4d5e"}

OPERATIONS: dict[str, Operation] = {
    "tasks.list": Operation(
        id="tasks.list",
        version="1",
        domain="task",
        summary="Open side tasks in the shared queue, metadata only",
        capability=CAP_READ,
        mutation=False,
        approval="none",
        object_boundary="open side tasks not hidden from the chat card; metadata only — "
                        "never prompt bodies, evidence or mandates of tasks the caller does not own",
        service="nexus_ops_task_shared.list_shared_tasks",
        evidence="live side-task store read, filtered by the same visibility rule as the chat card",
        input_schema=_schema({
            "cursor": {"type": "string", "maxLength": 256},
            "query": {"type": "string", "maxLength": MAX_QUERY_LEN},
            "status": {"type": "string", "maxLength": 40},
            "limit": {"type": "integer", "minimum": 1, "maximum": 100},
        }),
        limits={"max_rows": MAX_COMMENT_LIMIT},
        status="tested",
        load=list_shared_tasks,
    ),
    "task.comment": Operation(
        id="task.comment",
        version="1",
        domain="task",
        summary="Add a durable comment to an existing side task",
        capability=CAP_COMMENT,
        mutation=True,
        approval="none",
        object_boundary="comment store row addressed to one visible side task; "
                        "the task record itself is never written",
        service="nexus_ops_task_shared.submit_comment",
        evidence="nexus_task_comments row with verified principal, server timestamp and own id",
        input_schema=_schema({
            "side_task_id": _TASK_ID_PROP,
            "body": {"type": "string", "maxLength": comment_store.MAX_BODY},
            "kind": {"type": "string", "enum": list(comment_store.KINDS)},
            "evidence_refs": {"type": "array", "maxItems": comment_store.MAX_EVIDENCE_REFS,
                              "items": {"type": "string",
                                        "maxLength": comment_store.MAX_EVIDENCE_REF_LEN}},
            "reply_to": {"type": "string", "maxLength": MAX_ID_LEN},
            "idempotency_key": {"type": "string", "maxLength": 120},
        }, required=["side_task_id", "body"]),
        limits={"max_body_chars": comment_store.MAX_BODY,
                "max_evidence_refs": comment_store.MAX_EVIDENCE_REFS},
        status="tested",
        load=submit_comment,
    ),
    "task.comments": Operation(
        id="task.comments",
        version="1",
        domain="task",
        summary="Read the shared comment thread on a visible side task",
        capability=CAP_READ,
        mutation=False,
        approval="none",
        object_boundary="comment rows addressed to one visible side task; the task's "
                        "prompt, mandate, evidence and internal history are never included",
        service="nexus_ops_task_shared.read_comments",
        evidence="live nexus_task_comments read, filtered by the same visibility rule as task.comment",
        input_schema=_schema({
            "side_task_id": _TASK_ID_PROP,
            "limit": {"type": "integer", "minimum": 1, "maximum": MAX_COMMENT_LIMIT},
            "order": {"type": "string", "enum": ["asc", "desc"], "default": "asc"},
            "cursor": {"type": "string", "maxLength": 160},
        }, required=["side_task_id"]),
        limits={"max_rows": MAX_COMMENT_LIMIT},
        status="tested",
        load=read_comments,
    ),
}
