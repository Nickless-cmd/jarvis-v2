"""Durable authorization records for protected-ref agent integrations.

This is an additional table in the existing runtime database, not a second
state system.  The Git reference gate consumes the exact OID recorded here.
"""

from __future__ import annotations

import os
import sqlite3
from typing import Any


def ensure_integration_authorization_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS agent_integration_authorizations (
            approval_id TEXT PRIMARY KEY,
            assignment_id TEXT NOT NULL,
            repo_path TEXT NOT NULL,
            target_ref TEXT NOT NULL,
            target_commit TEXT NOT NULL,
            integrate_commit TEXT NOT NULL,
            diff_sha256 TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE (repo_path, target_ref, integrate_commit)
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_agent_integration_authorized_ref "
        "ON agent_integration_authorizations(repo_path, target_ref, integrate_commit)"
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
    """Persist the exact protected-ref action covered by one human approval."""
    from core.runtime.db_agent_contract import _conn, _now_iso

    repo_path = os.path.realpath(repo)
    conn = _conn()
    conn.execute(
        "INSERT INTO agent_integration_authorizations "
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
        "SELECT * FROM agent_integration_authorizations "
        "WHERE repo_path=? AND target_ref=? AND integrate_commit=?",
        (os.path.realpath(repo), target_ref, integrate_commit),
    ).fetchone()
    return None if row is None else {key: row[key] for key in row.keys()}


def is_authorized(*, repo: str, target_ref: str, integrate_commit: str) -> bool:
    return find_authorization(
        repo=repo, target_ref=target_ref, integrate_commit=integrate_commit
    ) is not None
