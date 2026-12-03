"""Authoritative review store for Nexus (table `nexus_reviews` in jarvis.db).

A review is a request for a verdict on a concrete artefact or commit, addressed
to one principal, with a lifecycle requested -> claimed -> decided and a
rationale. Reviews are CREATED by Jarvis/owner-side code via `create_review`
(no external operation creates them); the addressed principal reads, claims and
decides its own.

PRINCIPAL ISOLATION: every read/write that takes a principal filters on
`principal_id`; a foreign review answers exactly like an unknown one (None).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from core.runtime import db_core

STATUSES = ("requested", "claimed", "decided")
# Spec §19 outcome domain. Only "accepted" is positive; "insufficient_evidence"
# and "blocked" mean the reviewer could not decide and must never read as
# approval. The legacy "approve"/"reject" values are deliberately NOT aliased:
# measured zero readers/writers outside tests, and "approve" != "accepted".
DECISIONS = ("accepted", "changes_requested", "rejected", "insufficient_evidence", "blocked")
POSITIVE_DECISIONS = frozenset({"accepted"})
TARGET_KINDS = ("artifact", "commit")
MAX_RATIONALE = 8000

_COLUMNS = ("review_id", "principal_id", "requested_by", "target_kind", "target_ref",
            "base_commit", "status", "decision", "rationale", "created_at", "decided_at")


class ReviewStoreError(ValueError):
    """Invalid input or illegal lifecycle transition."""


def _now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _ensure(conn) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS nexus_reviews (
            review_id TEXT PRIMARY KEY,
            principal_id TEXT NOT NULL,
            requested_by TEXT NOT NULL,
            target_kind TEXT NOT NULL,
            target_ref TEXT NOT NULL,
            base_commit TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'requested',
            decision TEXT NOT NULL DEFAULT '',
            rationale TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            decided_at TEXT NOT NULL DEFAULT ''
        )""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_nexus_reviews_principal "
                 "ON nexus_reviews(principal_id, created_at)")


def _row(row) -> dict[str, Any]:
    return {c: row[c] for c in _COLUMNS}


def create_review(*, principal_id: str, requested_by: str, target_kind: str,
                  target_ref: str, base_commit: str = "") -> dict[str, Any]:
    principal_id, requested_by = str(principal_id or "").strip(), str(requested_by or "").strip()
    target_ref = str(target_ref or "").strip()
    if not principal_id or not requested_by or not target_ref:
        raise ReviewStoreError("principal_id, requested_by and target_ref are required")
    if target_kind not in TARGET_KINDS:
        raise ReviewStoreError(f"target_kind must be one of {TARGET_KINDS}")
    review_id = f"rev-{uuid.uuid4().hex[:16]}"
    with db_core.connect() as conn:
        _ensure(conn)
        conn.execute(
            "INSERT INTO nexus_reviews (review_id, principal_id, requested_by, target_kind, "
            "target_ref, base_commit, status, created_at) VALUES (?,?,?,?,?,?, 'requested', ?)",
            (review_id, principal_id, requested_by, target_kind, target_ref,
             str(base_commit or "").strip(), _now()))
    return get_review(principal_id, review_id)  # type: ignore[return-value]


def list_reviews(principal_id: str, status: str = "", limit: int = 100) -> list[dict[str, Any]]:
    principal_id = str(principal_id or "").strip()
    if not principal_id:
        return []
    sql, args = "SELECT * FROM nexus_reviews WHERE principal_id = ?", [principal_id]
    if status:
        sql += " AND status = ?"
        args.append(status)
    sql += " ORDER BY created_at DESC, review_id LIMIT ?"
    args.append(max(1, min(int(limit), 100)))
    with db_core.connect() as conn:
        _ensure(conn)
        return [_row(r) for r in conn.execute(sql, args).fetchall()]


def get_review(principal_id: str, review_id: str) -> dict[str, Any] | None:
    principal_id, review_id = str(principal_id or "").strip(), str(review_id or "").strip()
    if not principal_id or not review_id:
        return None
    with db_core.connect() as conn:
        _ensure(conn)
        r = conn.execute("SELECT * FROM nexus_reviews WHERE review_id = ? AND principal_id = ?",
                         (review_id, principal_id)).fetchone()
    return _row(r) if r else None


def claim_review(principal_id: str, review_id: str) -> dict[str, Any]:
    """requested -> claimed. Unknown/foreign -> ReviewStoreError('not found')."""
    with db_core.connect() as conn:
        _ensure(conn)
        cur = conn.execute(
            "UPDATE nexus_reviews SET status='claimed' "
            "WHERE review_id=? AND principal_id=? AND status='requested'",
            (review_id, principal_id))
        if cur.rowcount == 0 and get_review(principal_id, review_id) is None:
            raise ReviewStoreError("review not found")
    r = get_review(principal_id, review_id)
    if r is None or r["status"] == "decided":
        raise ReviewStoreError("review already decided")
    return r


def decide_review(principal_id: str, review_id: str, decision: str, rationale: str) -> dict[str, Any]:
    """requested|claimed -> decided (a requested review is claimed implicitly)."""
    if decision not in DECISIONS:
        raise ReviewStoreError(f"decision must be one of {DECISIONS}")
    rationale = str(rationale or "").strip()
    if not rationale:
        raise ReviewStoreError("rationale is required")
    if len(rationale) > MAX_RATIONALE:
        raise ReviewStoreError(f"rationale exceeds {MAX_RATIONALE} characters")
    with db_core.connect() as conn:
        _ensure(conn)
        cur = conn.execute(
            "UPDATE nexus_reviews SET status='decided', decision=?, rationale=?, decided_at=? "
            "WHERE review_id=? AND principal_id=? AND status IN ('requested','claimed')",
            (decision, rationale, _now(), review_id, principal_id))
        if cur.rowcount == 0:
            if get_review(principal_id, review_id) is None:
                raise ReviewStoreError("review not found")
            raise ReviewStoreError("review already decided")
    return get_review(principal_id, review_id)  # type: ignore[return-value]
