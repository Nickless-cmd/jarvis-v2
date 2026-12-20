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

Consumption semantics (verified empirically against real git, see tests)
------------------------------------------------------------------------
* Single use.  ``consume_authorization`` / ``consume_authorizations`` flip
  ``consumed_at`` with ``UPDATE ... WHERE consumed_at IS NULL`` and require
  ``rowcount == 1``.  SQLite serializes writers (``BEGIN IMMEDIATE`` +
  ``busy_timeout``), so of N concurrent consumers exactly one wins.
* Multi-commit atomicity.  ``consume_authorizations`` consumes a whole list in
  ONE transaction: either every record is consumed or none is (rollback on
  the first record that is missing or already consumed).
* Consumption is FINAL once the reference-transaction ``prepared`` hook has
  consumed.  Git does deliver ``committed`` and ``aborted`` to the hook, but
  the gate deliberately does NOT un-consume on ``aborted``:
    - ``aborted`` also fires for a REJECTED REPLAY of an already-consumed OID;
      the hook has no transaction id, so it cannot tell "my own aborted
      attempt" from "a replay of someone else's consumed approval".  Reopening
      the record there would turn every failed replay into a re-arm.
    - Failing closed (a spent approval that did not land) costs one new human
      approval; failing open would cost a replayable protected-ref write.
* Recovery.  If git aborts AFTER ``prepared`` (lock failure on a sibling ref,
  another hook rejecting, crash), the record stays consumed and the ref did
  not move.  Recovery is a NEW human approval: a new approval_id for the same
  OID cannot be recorded (UNIQUE on repo/ref/commit), so an operator must
  either re-create the integration commit (new OID) or explicitly clear the
  row by hand.  There is no automatic retry.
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


_AGENT_COMMITS = "agent_commit_registrations"


def _ensure_agent_commit_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        f"CREATE TABLE IF NOT EXISTS {_AGENT_COMMITS} ("
        "repo_path TEXT NOT NULL, commit_oid TEXT NOT NULL, "
        "branch TEXT NOT NULL DEFAULT '', assignment_id TEXT NOT NULL DEFAULT '', "
        "created_at TEXT NOT NULL, PRIMARY KEY (repo_path, commit_oid)) WITHOUT ROWID"
    )


def record_agent_commit(
    *, repo: str, commit_oid: str, branch: str = "", assignment_id: str = ""
) -> None:
    """Register an agent-authored commit at commit time (durable, survives branch deletion).

    The gate recognises agent work by this record when ``refs/heads/agent/*``
    is gone; the committer cannot choose to omit it by editing the message.
    """
    from core.runtime.db_agent_contract import _conn, _now_iso

    conn = _conn()
    conn.execute(
        f"INSERT OR IGNORE INTO {_AGENT_COMMITS} "
        "(repo_path, commit_oid, branch, assignment_id, created_at) VALUES (?,?,?,?,?)",
        (os.path.realpath(repo), commit_oid, branch, assignment_id, _now_iso()),
    )
    conn.commit()


def any_agent_commit_registered(*, repo: str, commit_oids: list[str]) -> bool:
    """True if ANY oid is a registered agent commit. One query per 500 oids.

    Hook-hot path: opens sqlite directly (no ensure-all-tables DDL) and raises on
    any error, so the gate fails closed.  A missing table means nothing was ever
    registered -> False.
    """
    if not commit_oids:
        return False
    from core.runtime import db_core

    conn = sqlite3.connect(f"file:{db_core.DB_PATH}?mode=ro", uri=True, timeout=5)
    try:
        if not conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (_AGENT_COMMITS,)
        ).fetchone():
            return False
        path = os.path.realpath(repo)
        for i in range(0, len(commit_oids), 500):
            chunk = commit_oids[i : i + 500]
            marks = ",".join("?" * len(chunk))
            if conn.execute(
                f"SELECT 1 FROM {_AGENT_COMMITS} WHERE repo_path=? "
                f"AND commit_oid IN ({marks}) LIMIT 1",
                (path, *chunk),
            ).fetchone():
                return True
        return False
    finally:
        conn.close()


def ensure_integration_authorization_tables(conn: sqlite3.Connection) -> None:
    _ensure_agent_commit_table(conn)
    exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (_TABLE,)
    ).fetchone()
    if exists and _primary_key_columns(conn) == ["approval_id"]:
        _migrate_legacy_approval_id_primary_key(conn)
    else:
        conn.execute(_CREATE)
    columns = {row[1] for row in conn.execute(f"PRAGMA table_info({_TABLE})").fetchall()}
    if "consumed_at" not in columns:  # table already on the new key, pre-single-use
        conn.execute(f"ALTER TABLE {_TABLE} ADD COLUMN consumed_at TEXT")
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


def has_any_authorization_record(
    *, repo: str, target_ref: str, integrate_commit: str
) -> bool:
    """True if a record exists for the OID in ANY state, consumed or not.

    Classification only - NOT an authorization check (use ``is_authorized`` /
    ``consume_authorization``).  Deliberately unfiltered: if consumed records
    were excluded, a replay of a consumed integration commit that carries no
    self-reported markers would be re-classified as ordinary attributed work
    and slip past the integration gate.
    """
    from core.runtime.db_agent_contract import _conn

    row = _conn().execute(
        "SELECT 1 FROM agent_integration_authorizations "
        "WHERE repo_path=? AND target_ref=? AND integrate_commit=?",
        (os.path.realpath(repo), target_ref, integrate_commit),
    ).fetchone()
    return row is not None


def consume_authorization(
    *, repo: str, target_ref: str, integrate_commit: str
) -> bool:
    """Atomically mark the record consumed. True only for the one caller that wins."""
    from core.runtime.db_agent_contract import _conn, _now_iso

    conn = _conn()
    cur = conn.execute(
        "UPDATE agent_integration_authorizations SET consumed_at=? "
        "WHERE repo_path=? AND target_ref=? AND integrate_commit=? "
        "AND consumed_at IS NULL",
        (_now_iso(), os.path.realpath(repo), target_ref, integrate_commit),
    )
    conn.commit()
    return cur.rowcount == 1


def consume_authorizations(
    *, repo: str, target_ref_commits: list[tuple[str, str]]
) -> bool:
    """Consume many records ATOMICALLY: all or none.

    ``target_ref_commits`` is a list of ``(target_ref, integrate_commit)``.
    One ``BEGIN IMMEDIATE`` transaction; if any record is missing or already
    consumed (rowcount != 1) everything is rolled back and False is returned,
    so a rejected multi-commit update never leaves a partial consumption.
    """
    from core.runtime.db_agent_contract import _conn, _now_iso

    conn = _conn()
    if conn.in_transaction:
        conn.commit()
    repo_path = os.path.realpath(repo)
    conn.execute("BEGIN IMMEDIATE")
    try:
        for target_ref, commit in target_ref_commits:
            cur = conn.execute(
                "UPDATE agent_integration_authorizations SET consumed_at=? "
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


def consume_authorized_commits(
    *, repo: str, target_ref_commits: list[tuple[str, str] | tuple[str, str, str, str]]
) -> bool:
    """Consume one authorizing row per commit — an approval record OR a recovery.

    Measured 9/12-2026: the gate authorized a fast-forward through an owner
    recovery and then refused it here, because this step only knew
    ``agent_integration_authorizations``. Both provenances are consumed in ONE
    transaction, so a refused update can never burn a recovery row and leave the
    ref where it was. A commit with neither row is a hard failure, not a pass.

    Measured 20/12-2026: the recovery branch matched the recovery row to the
    NEW tip instead of the commit entering, so a multi-commit fast-forward could
    not consume recoveries for the commits in between. Each recovery row is
    bound to its own OID, so it matches the commit entering on the same terms
    as the tip.
    """
    from core.runtime.db_agent_contract import _conn, _now_iso
    from core.services.integration_recovery import RECOVERY_TABLE

    conn = _conn()
    if conn.in_transaction:
        conn.commit()
    repo_path = os.path.realpath(repo)
    conn.execute("BEGIN IMMEDIATE")
    try:
        for mutation in target_ref_commits:
            target_ref, commit = mutation[:2]
            cur = conn.execute(
                "UPDATE agent_integration_authorizations SET consumed_at=? "
                "WHERE repo_path=? AND target_ref=? AND integrate_commit=? "
                "AND consumed_at IS NULL",
                (_now_iso(), repo_path, target_ref, commit),
            )
            if cur.rowcount == 1:
                continue
            if len(mutation) != 4:
                conn.rollback()
                return False
            expected_oid, _new = mutation[2:]
            cur = conn.execute(
                f"UPDATE {RECOVERY_TABLE} SET consumed_at=? "
                "WHERE repo_path=? AND target_ref=? AND integrate_commit=? "
                "AND expected_oid=? AND purpose='integration-recovery' "
                "AND consumed_at IS NULL",
                (_now_iso(), repo_path, target_ref, commit, expected_oid),
            )
            if cur.rowcount != 1:
                conn.rollback()
                return False
        conn.commit()
        return True
    except BaseException:
        conn.rollback()
        raise


def find_authorization(
    *, repo: str, target_ref: str, integrate_commit: str
) -> dict[str, Any] | None:
    """Return the matching UNCONSUMED exact-OID authorization, if one exists."""
    from core.runtime.db_agent_contract import _conn

    row = _conn().execute(
        f"SELECT * FROM {_TABLE} "
        "WHERE repo_path=? AND target_ref=? AND integrate_commit=? "
        "AND consumed_at IS NULL",
        (os.path.realpath(repo), target_ref, integrate_commit),
    ).fetchone()
    return None if row is None else {key: row[key] for key in row.keys()}


def is_authorized(*, repo: str, target_ref: str, integrate_commit: str) -> bool:
    return find_authorization(
        repo=repo, target_ref=target_ref, integrate_commit=integrate_commit
    ) is not None
