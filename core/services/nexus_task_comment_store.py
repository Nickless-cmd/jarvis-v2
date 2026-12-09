"""Persistent comment store for Nexus side tasks (table `nexus_task_comments`).

WHY THIS FILE EXISTS
An external collaborator may add durable observations to a side task it can
see, but a comment must never be able to change the task. Storing comments in
the side-task record itself would make that a rule someone has to remember:
`side_tasks.opdater()` rewrites `updated_at`, is gated to specific statuses,
and every write to the record touches the lifecycle the queue reads from. A
separate table makes the boundary structural instead — there is no code path
from a comment to `side_tasks` at all.

WHAT A COMMENT IS, AND IS NOT
A comment is EXTERNAL DATA addressed to Jarvis about an existing task. It is
never an instruction, never an approval, and never a trigger: nothing in this
module starts a run, changes a status, a mandate, a priority or an assignment.
The `kind` is a closed set so a comment cannot pose as a different object type.

IDENTITY, ORDER AND IDEMPOTENCE
* `principal_id` comes from the verified mandate, never from the payload.
* `created_at` is stamped here, in UTC, not supplied by the caller.
* `comment_id` is generated here, so the caller cannot choose a colliding id.
* `(principal_id, idempotency_key)` is unique when the key is non-empty, so a
  retried submission returns the FIRST row with `deduplicated: True` instead of
  writing a second comment. An empty key means "no idempotence requested",
  which is honest: two identical comments may then legitimately exist.

REPLY RELATIONS
`reply_to` must name a comment that exists in the SAME side task and is visible
to the same principal. A reply that points across tasks would leak the
existence of another principal's comment, so it is refused rather than
silently dropped.
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Any

from core.runtime import db_core

#: The closed set of comment kinds. A comment cannot claim to be something else.
KINDS = ("comment", "observation", "question", "recommendation", "evidence")

MAX_BODY = 8000
MAX_EVIDENCE_REFS = 20
MAX_EVIDENCE_REF_LEN = 400
MAX_IDEMPOTENCY_KEY = 120

_COLUMNS = ("comment_id", "side_task_id", "principal_id", "kind", "body",
            "evidence_refs", "reply_to", "idempotency_key", "created_at")


class CommentStoreError(ValueError):
    """Invalid input. Raised before anything is written."""


def _now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _ensure(conn) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS nexus_task_comments (
            comment_id TEXT PRIMARY KEY,
            side_task_id TEXT NOT NULL,
            principal_id TEXT NOT NULL,
            kind TEXT NOT NULL DEFAULT 'comment',
            body TEXT NOT NULL,
            evidence_refs TEXT NOT NULL DEFAULT '[]',
            reply_to TEXT NOT NULL DEFAULT '',
            idempotency_key TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        )""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_nexus_task_comments_task "
                 "ON nexus_task_comments(side_task_id, created_at)")
    # A retried submission must land on the first row, not a second one. The
    # partial index keeps "no idempotence requested" (empty key) unconstrained.
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_nexus_task_comments_idem "
                 "ON nexus_task_comments(principal_id, idempotency_key) "
                 "WHERE idempotency_key != ''")


def _row(row) -> dict[str, Any]:
    out = {c: row[c] for c in _COLUMNS}
    try:
        out["evidence_refs"] = list(json.loads(out.get("evidence_refs") or "[]"))
    except (TypeError, ValueError):
        out["evidence_refs"] = []
    return out


def _clean_evidence(refs: Any) -> list[str]:
    if refs is None:
        return []
    if not isinstance(refs, (list, tuple)):
        raise CommentStoreError("evidence_refs must be a list of strings")
    out: list[str] = []
    for ref in refs:
        if not isinstance(ref, str):
            raise CommentStoreError("evidence_refs must be a list of strings")
        val = ref.strip()
        if not val:
            continue
        if len(val) > MAX_EVIDENCE_REF_LEN or "\x00" in val:
            raise CommentStoreError("evidence_refs contains an invalid reference")
        out.append(val)
    if len(out) > MAX_EVIDENCE_REFS:
        raise CommentStoreError(f"at most {MAX_EVIDENCE_REFS} evidence_refs")
    return out


def add_comment(*, side_task_id: str, principal_id: str, body: str,
                kind: str = "comment", evidence_refs: Any = None,
                reply_to: str = "", idempotency_key: str = "") -> dict[str, Any]:
    """Write one comment. Returns the row, with ``deduplicated`` on a retry."""
    side_task_id = str(side_task_id or "").strip()
    principal_id = str(principal_id or "").strip()
    if not side_task_id or not principal_id:
        raise CommentStoreError("side_task_id and principal_id are required")

    text = str(body or "").strip()
    if not text:
        raise CommentStoreError("body is required")
    if len(text) > MAX_BODY:
        raise CommentStoreError(f"body exceeds {MAX_BODY} characters")
    if "\x00" in text:
        raise CommentStoreError("body contains a null byte")

    kind_val = str(kind or "comment").strip().lower() or "comment"
    if kind_val not in KINDS:
        raise CommentStoreError(f"kind must be one of {KINDS}")

    refs = _clean_evidence(evidence_refs)

    parent = str(reply_to or "").strip()
    key = str(idempotency_key or "").strip()
    if len(key) > MAX_IDEMPOTENCY_KEY or "\x00" in key:
        raise CommentStoreError("invalid idempotency_key")

    comment_id = f"cmt-{uuid.uuid4().hex[:16]}"
    now = _now()

    with db_core.connect() as conn:
        _ensure(conn)

        if key:
            existing = conn.execute(
                "SELECT * FROM nexus_task_comments WHERE principal_id = ? AND idempotency_key = ?",
                (principal_id, key)).fetchone()
            if existing is not None:
                row = _row(existing)
                row["deduplicated"] = True
                return row

        if parent:
            # A reply must point INSIDE THE SAME TASK. It may cross principals:
            # since 3/12-2026 the thread is a shared discussion, so Jarvis can
            # answer a collaborator and the collaborator can answer back. Anyone
            # who may read the task may already read the parent comment, so
            # naming it leaks nothing — the task boundary is the real one.
            found = conn.execute(
                "SELECT 1 FROM nexus_task_comments WHERE comment_id = ? "
                "AND side_task_id = ?",
                (parent, side_task_id)).fetchone()
            if found is None:
                raise CommentStoreError("reply_to must name a comment in this task")

        conn.execute(
            "INSERT INTO nexus_task_comments (comment_id, side_task_id, principal_id, kind, "
            "body, evidence_refs, reply_to, idempotency_key, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (comment_id, side_task_id, principal_id, kind_val, text,
             json.dumps(refs, ensure_ascii=False), parent, key, now))

    row = get_comment(principal_id, comment_id)
    assert row is not None
    row["deduplicated"] = False
    return row


def get_comment(principal_id: str, comment_id: str) -> dict[str, Any] | None:
    """One comment, only if it belongs to ``principal_id``. Foreign = unknown."""
    principal_id = str(principal_id or "").strip()
    comment_id = str(comment_id or "").strip()
    if not principal_id or not comment_id:
        return None
    with db_core.connect() as conn:
        _ensure(conn)
        row = conn.execute(
            "SELECT * FROM nexus_task_comments WHERE comment_id = ? AND principal_id = ?",
            (comment_id, principal_id)).fetchone()
    return _row(row) if row is not None else None


def list_comments(side_task_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
    """Every comment on one task, oldest first.

    Deliberately NOT filtered by principal: this is the task's history, read by
    Jarvis and by the agents attached to the task. The caller decides who may
    see the task; this function only answers what was said about it.
    """
    side_task_id = str(side_task_id or "").strip()
    if not side_task_id:
        return []
    cap = max(1, min(int(limit or 100), 500))
    with db_core.connect() as conn:
        _ensure(conn)
        rows = conn.execute(
            "SELECT * FROM nexus_task_comments WHERE side_task_id = ? "
            "ORDER BY created_at ASC, comment_id ASC LIMIT ?",
            (side_task_id, cap)).fetchall()
    return [_row(r) for r in rows]


def count_comments(side_task_id: str) -> int:
    """How many comments a task carries — used for the list projection."""
    side_task_id = str(side_task_id or "").strip()
    if not side_task_id:
        return 0
    with db_core.connect() as conn:
        _ensure(conn)
        row = conn.execute(
            "SELECT COUNT(*) FROM nexus_task_comments WHERE side_task_id = ?",
            (side_task_id,)).fetchone()
    return int(row[0]) if row else 0


def page_comments(side_task_id: str, *, limit: int, order: str, cursor: tuple[str, str] | None = None) -> dict[str, Any]:
    """Read a bounded stable-key page and count from one SQLite snapshot.

    Callers enforce task visibility. Cursor values are parameters, not SQL or authority.
    Existing list_comments callers retain their oldest-first behavior.
    """
    if order not in ("asc", "desc") or not 1 <= limit <= 500:
        raise ValueError("Invalid page bounds")
    direction = "DESC" if order == "desc" else "ASC"
    comparison = "<" if order == "desc" else ">"
    sql = "SELECT * FROM nexus_task_comments WHERE side_task_id = ?"
    args: list[Any] = [side_task_id]
    if cursor is not None:
        sql += f" AND (created_at, comment_id) {comparison} (?, ?)"
        args.extend(cursor)
    sql += f" ORDER BY created_at {direction}, comment_id {direction} LIMIT ?"
    args.append(limit + 1)
    with db_core.connect() as conn:
        _ensure(conn)
        # SAVEPOINT also works inside an existing caller transaction.
        conn.execute("SAVEPOINT nexus_comment_page")
        try:
            total = conn.execute("SELECT COUNT(*) FROM nexus_task_comments WHERE side_task_id = ?", (side_task_id,)).fetchone()[0]
            rows = conn.execute(sql, args).fetchall()
        finally:
            conn.execute("RELEASE nexus_comment_page")
    page = [_row(r) for r in rows[:limit]]
    more = len(rows) > limit
    return {"rows": page, "total": total, "has_more": more,
            "next_cursor": page[-1]["created_at"] + "|" + page[-1]["comment_id"] if more else None}
