"""Owner-authorized recovery of integrations that landed without a record.

Why this exists (measured 9/12-2026)
------------------------------------
Three integration merges reached ``origin/main`` without an authorization
record: ``2cae52bf3``, ``6c99976a5`` and ``095918a77``.  They were pushed as
part of a branch push, and the local reference gate then refused to
fast-forward ``refs/heads/main`` because it asks per commit and found no
record for any of them.

``integration_authorization`` documents the only two recovery options it
supports: re-create the integration commit (new OID) or clear the row by
hand.  Neither is acceptable here — the first rewrites history, the second
fabricates an approval that never took place.

This module is the third option, and it is deliberately NOT a general
exemption from the integration gate:

* It lives in its OWN table.  A recovery row can never be mistaken for an
  approval: ``agent_integration_authorizations`` stays the record of
  approvals that actually happened, and this table is the record of a
  deviation that was later accepted by the owner.
* It is bound to the exact OID, the exact ref, the exact first parent and the
  exact diff hash.  A recovery for one commit authorizes nothing else.
* It is single use, consumed atomically by the same gate that consumes
  approvals.
* It requires an explicit owner approval id.  There is no default, no
  wildcard and no "recover everything" mode.
* It preserves the original deviation as evidence: the row records that the
  commit entered the protected ref WITHOUT a record, when that was measured,
  and who accepted it afterwards.

The gate treats a recovery row as authorization for exactly one commit and
prints the recovery provenance to stderr, so an update that leans on a
recovery is never silent.
"""

from __future__ import annotations

import os
import sqlite3
from typing import Any

_TABLE = "agent_integration_recoveries"
# Public alias: the reference gate consumes an approval record and a recovery in
# one transaction and must name both tables without reaching for a private name.
RECOVERY_TABLE = _TABLE

_COLUMN_LIST = (
    "recovery_id",
    "approval_id",
    "repo_path",
    "target_ref",
    "integrate_commit",
    "target_commit",
    "diff_sha256",
    "deviation",
    "measured_at",
    "created_at",
    "consumed_at",
)

_CREATE = f"""
    CREATE TABLE IF NOT EXISTS {_TABLE} (
        recovery_id TEXT NOT NULL,
        approval_id TEXT NOT NULL,
        repo_path TEXT NOT NULL,
        target_ref TEXT NOT NULL,
        integrate_commit TEXT NOT NULL,
        target_commit TEXT NOT NULL,
        diff_sha256 TEXT NOT NULL,
        deviation TEXT NOT NULL,
        measured_at TEXT NOT NULL,
        created_at TEXT NOT NULL,
        consumed_at TEXT,
        PRIMARY KEY (repo_path, target_ref, integrate_commit)
    )
"""

# The deviation this table exists to record.  Stored verbatim on every row so
# the evidence travels with the recovery instead of living in a commit message
# someone can rewrite.
DEVIATION_WITHOUT_RECORD = (
    "integration commit entered the protected ref without an authorization "
    "record; the reference gate refused the local fast-forward afterwards"
)


def ensure_recovery_table(conn: sqlite3.Connection) -> None:
    conn.execute(_CREATE)
    conn.execute(
        f"CREATE INDEX IF NOT EXISTS idx_agent_integration_recovery_ref "
        f"ON {_TABLE}(repo_path, target_ref, integrate_commit)"
    )
    # Committed here so a read path can call this without leaving a write lock
    # open behind it; no caller of this function runs inside an open transaction.
    conn.commit()


def record_recovery(
    *,
    recovery_id: str,
    approval_id: str,
    repo: str,
    target_ref: str,
    integrate_commit: str,
    target_commit: str,
    diff_sha256: str,
    measured_at: str,
    deviation: str = DEVIATION_WITHOUT_RECORD,
) -> dict[str, Any]:
    """Persist one owner-authorized recovery for one exact commit.

    ``target_commit`` is the first parent of ``integrate_commit`` — the same
    binding the approval table uses, so a recovery cannot authorize a commit
    whose base has moved.
    """
    from core.runtime.db_agent_contract import _conn, _now_iso

    if not approval_id or not approval_id.strip():
        raise ValueError("recovery requires an explicit owner approval id")
    if not recovery_id or not recovery_id.strip():
        raise ValueError("recovery requires a recovery id")
    repo_path = os.path.realpath(repo)
    conn = _conn()
    ensure_recovery_table(conn)
    conn.execute(
        f"INSERT INTO {_TABLE} "
        "(recovery_id, approval_id, repo_path, target_ref, integrate_commit, "
        "target_commit, diff_sha256, deviation, measured_at, created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?)",
        (
            recovery_id,
            approval_id,
            repo_path,
            target_ref,
            integrate_commit,
            target_commit,
            diff_sha256,
            deviation,
            measured_at,
            _now_iso(),
        ),
    )
    conn.commit()
    return find_recovery(
        repo=repo_path, target_ref=target_ref, integrate_commit=integrate_commit
    ) or {}


def find_recovery(
    *, repo: str, target_ref: str, integrate_commit: str
) -> dict[str, Any] | None:
    """Return the matching UNCONSUMED recovery, if one exists."""
    from core.runtime.db_agent_contract import _conn

    conn = _conn()
    ensure_recovery_table(conn)
    row = conn.execute(
        f"SELECT * FROM {_TABLE} "
        "WHERE repo_path=? AND target_ref=? AND integrate_commit=? "
        "AND consumed_at IS NULL",
        (os.path.realpath(repo), target_ref, integrate_commit),
    ).fetchone()
    return None if row is None else {key: row[key] for key in row.keys()}


def has_any_recovery_record(
    *, repo: str, target_ref: str, integrate_commit: str
) -> bool:
    """True if a recovery exists for the OID in ANY state (classification only)."""
    from core.runtime.db_agent_contract import _conn

    row = _conn().execute(
        f"SELECT 1 FROM {_TABLE} "
        "WHERE repo_path=? AND target_ref=? AND integrate_commit=?",
        (os.path.realpath(repo), target_ref, integrate_commit),
    ).fetchone()
    return row is not None


def consume_recoveries(
    *, repo: str, target_ref_commits: list[tuple[str, str]]
) -> bool:
    """Consume many recovery rows ATOMICALLY: all or none.

    Mirrors ``consume_authorizations``: one ``BEGIN IMMEDIATE`` transaction,
    rollback on the first row that is missing or already consumed.
    """
    from core.runtime.db_agent_contract import _conn, _now_iso

    conn = _conn()
    if conn.in_transaction:
        conn.commit()
    ensure_recovery_table(conn)
    repo_path = os.path.realpath(repo)
    conn.execute("BEGIN IMMEDIATE")
    try:
        for target_ref, commit in target_ref_commits:
            cur = conn.execute(
                f"UPDATE {_TABLE} SET consumed_at=? "
                "WHERE repo_path=? AND target_ref=? AND integrate_commit=? "
                "AND consumed_at IS NULL",
                (_now_iso(), repo_path, target_ref, commit),
            )
            if cur.rowcount != 1:
                conn.rollback()
                return False
        conn.commit()
        return True
    except BaseException:
        conn.rollback()
        raise


def list_recoveries(*, repo: str, target_ref: str = "refs/heads/main") -> list[dict[str, Any]]:
    """All recovery rows for a repo/ref, newest first — for audit and CLI output."""
    from core.runtime.db_agent_contract import _conn

    rows = _conn().execute(
        f"SELECT * FROM {_TABLE} WHERE repo_path=? AND target_ref=? "
        "ORDER BY created_at DESC",
        (os.path.realpath(repo), target_ref),
    ).fetchall()
    return [{key: row[key] for key in row.keys()} for row in rows]
