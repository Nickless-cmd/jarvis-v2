"""Durable authorization records for protected-ref agent integrations.

This is an additional table in the existing runtime database, not a second
state system.  The Git reference gate consumes the exact OID recorded here.

One human approval can cover more than one commit: an agent integration is a
merge commit whose second parent is the agent's own commit, and both carry the
``Approved-By: policy:integration-approved`` trailer.  The gate asks per commit,
so the table's identity is the exact ref update
``(repo_path, target_ref, integrate_commit)`` — not the approval id.  Keying on
the approval id alone made a second authorized commit from the same approval
impossible; measured 29/11-2026 the gate then refused the fast-forward with
``no approval record for <agent commit>`` and approved work could not land.
"""

from __future__ import annotations

import os
import sqlite3
from typing import Any

_TABLE = "agent_integration_authorizations"

_COLUMN_LIST = (
    "approval_id",
    "assignment_id",
    "repo_path",
    "target_ref",
    "target_commit",
    "integrate_commit",
    "diff_sha256",
    "created_at",
    "consumed_at",
)

_CREATE = f"""
    CREATE TABLE IF NOT EXISTS {_TABLE} (
        approval_id TEXT NOT NULL,
        assignment_id TEXT NOT NULL,
        repo_path TEXT NOT NULL,
        target_ref TEXT NOT NULL,
        target_commit TEXT NOT NULL,
        integrate_commit TEXT NOT NULL,
        diff_sha256 TEXT NOT NULL,
        created_at TEXT NOT NULL,
        consumed_at TEXT,
        PRIMARY KEY (repo_path, target_ref, integrate_commit)
    )
"""


def _primary_key_columns(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute(f"PRAGMA table_info({_TABLE})").fetchall()
    ordered = sorted((row[5], row[1]) for row in rows if row[5])
    return [name for _, name in ordered]


def _migrate_legacy_approval_id_primary_key(conn: sqlite3.Connection) -> None:
    """Rewrite a table keyed on ``approval_id`` alone to the exact-ref identity.

    The table is small and the rewrite is idempotent, so rows are copied
    verbatim.  A column the legacy schema did not have (``consumed_at``) is
    filled with NULL rather than aborting the migration.
    """
    legacy = f"{_TABLE}_legacy"
    conn.execute(f"ALTER TABLE {_TABLE} RENAME TO {legacy}")
    conn.execute(_CREATE)
    legacy_columns = {row[1] for row in conn.execute(f"PRAGMA table_info({legacy})").fetchall()}
    select = ", ".join(c if c in legacy_columns else "NULL" for c in _COLUMN_LIST)
    conn.execute(
        f"INSERT INTO {_TABLE} ({', '.join(_COLUMN_LIST)}) SELECT {select} FROM {legacy}"
    )
    conn.execute(f"DROP TABLE {legacy}")


def ensure_integration_authorization_tables(conn: sqlite3.Connection) -> None:
    exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (_TABLE,)
    ).fetchone()
    if exists and _primary_key_columns(conn) == ["approval_id"]:
        _migrate_legacy_approval_id_primary_key(conn)
    else:
        conn.execute(_CREATE)
    conn.execute(
        f"CREATE INDEX IF NOT EXISTS idx_agent_integration_authorized_ref "
        f"ON {_TABLE}(repo_path, target_ref, integrate_commit)"
    )


def record_authorization(
    *,
    approval_id: str,
    assignment_id: str,
    repo: str,
    target_ref: str,
    target_commit: str,
    integrate_commit: str,
    diff_sha256: str,
) -> dict[str, Any]:
    """Persist the exact protected-ref action covered by one human approval.

    ``target_commit`` is the first parent of ``integrate_commit``: the gate
    compares the recorded base against the commit's own first parent, so a
    merge and its second parent (the agent commit) are recorded separately.
    """
    from core.runtime.db_agent_contract import _conn, _now_iso

    repo_path = os.path.realpath(repo)
    conn = _conn()
    conn.execute(
        f"INSERT INTO {_TABLE} "
        "(approval_id, assignment_id, repo_path, target_ref, target_commit, "
        "integrate_commit, diff_sha256, created_at) VALUES (?,?,?,?,?,?,?,?)",
        (
            approval_id,
            assignment_id,
            repo_path,
            target_ref,
            target_commit,
            integrate_commit,
            diff_sha256,
            _now_iso(),
        ),
    )
    conn.commit()
    return find_authorization(
        repo=repo_path,
        target_ref=target_ref,
        integrate_commit=integrate_commit,
    ) or {}


def find_authorization(
    *, repo: str, target_ref: str, integrate_commit: str
) -> dict[str, Any] | None:
    """Return the matching exact-OID authorization, if one exists."""
    from core.runtime.db_agent_contract import _conn

    row = _conn().execute(
        f"SELECT * FROM {_TABLE} "
        "WHERE repo_path=? AND target_ref=? AND integrate_commit=?",
        (os.path.realpath(repo), target_ref, integrate_commit),
    ).fetchone()
    return None if row is None else {key: row[key] for key in row.keys()}


def is_authorized(*, repo: str, target_ref: str, integrate_commit: str) -> bool:
    return find_authorization(
        repo=repo, target_ref=target_ref, integrate_commit=integrate_commit
    ) is not None
