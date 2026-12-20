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

#: The only purpose a recovery row may be written for. Stored on the row and
#: required by ``verify_owner_approval``, so an approval made for something else
#: cannot be repurposed into a recovery.
RECOVERY_PURPOSE = "integration-recovery"
RECOVERY_APPROVAL_KIND = "integration_recovery"
RECOVERY_TOOL_NAME = "record_integration_recovery"

_COLUMN_LIST = (
    "recovery_id",
    "approval_id",
    "repo_path",
    "target_ref",
    "integrate_commit",
    "target_commit",
    "diff_sha256",
    "purpose",
    "expected_oid",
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
        purpose TEXT NOT NULL DEFAULT 'integration-recovery',
        expected_oid TEXT NOT NULL DEFAULT '',
        deviation TEXT NOT NULL,
        measured_at TEXT NOT NULL,
        created_at TEXT NOT NULL,
        consumed_at TEXT,
        PRIMARY KEY (repo_path, target_ref, integrate_commit)
    )
"""

_HISTORICAL_INTEGRATE_COMMITS = (
    "2cae52bf303ca390d9c546d62f418ec4b365b5b3",  # pragma: allowlist secret (git-OID)
    "6c99976a5c0652eebbd2c5982a3e65791bd092a0",  # pragma: allowlist secret (git-OID)
    "095918a77a31ef132d48d185f168815a6aaeaae4",  # pragma: allowlist secret (git-OID)
)
_HISTORICAL_INTEGRATE_COMMITS_SQL = ", ".join(
    f"'{commit}'" for commit in _HISTORICAL_INTEGRATE_COMMITS
)

# The deviation this table exists to record.  Stored verbatim on every row so
# the evidence travels with the recovery instead of living in a commit message
# someone can rewrite.
DEVIATION_WITHOUT_RECORD = (
    "integration commit entered the protected ref without an authorization "
    "record; the reference gate refused the local fast-forward afterwards"
)


def verify_owner_approval(
    *,
    approval_id: str,
    repo: str,
    target_ref: str,
    expected_oid: str,
    base_commit: str,
    target_commit: str,
    diff_sha256: str,
    purpose: str,
    allow_consumed: bool = False,
) -> dict[str, Any]:
    """Bind a recovery to an AUTHENTIC owner approval of THIS exact action.

    Measured 9/12-2026 (owner correction): an id that resolves to a real,
    approved integration is still not an approval of *this* recovery.  A
    consumed integration approval for one repository, one ref, one base and one
    diff must not be able to authorize a different one.  So every dimension the
    approval itself recorded is compared, and the decision is bound to a
    verified owner identity.

    What is required:
      * ``purpose`` is the recovery purpose — a recovery is not a merge approval
        and cannot borrow an approval made for another purpose,
      * the row exists and has the separate recovery kind and tool,
      * ``status`` is ``approved`` while recording and ``consumed`` only while
        the reference gate verifies an already-recorded recovery,
      * ``decided_by`` is non-empty AND equals ``owner_user_id`` — the person
        who decided is the verified owner the approval was requested for,
      * the approval's own tool is the recovery tool,
      * the approval's recorded payload names THIS repository, ref, expected
        old OID, base commit, target commit and diff digest.

    Unlike a normal integration approval, the recovery decision is requested
    after the commit exists, so the approved payload includes both the expected
    old ref OID and the exact target OID.
    """
    import json

    from core.runtime.db_agent_approvals import get

    if purpose != RECOVERY_PURPOSE:
        raise ValueError(
            f"recovery purpose {purpose!r} is not {RECOVERY_PURPOSE!r} - an approval "
            "for another purpose cannot be repurposed into a recovery"
        )

    approval = get(approval_id=approval_id)
    if approval is None:
        raise ValueError(
            f"approval {approval_id!r} does not exist in agent_approvals - "
            "a recovery must name a real owner approval, not a typed id"
        )
    if str(approval.get("kind") or "") != RECOVERY_APPROVAL_KIND:
        raise ValueError(
            f"approval {approval_id!r} has kind={approval.get('kind')!r}; "
            "a recovery requires a separate recovery approval"
        )
    status = str(approval.get("status") or "")
    allowed_statuses = ("approved", "consumed") if allow_consumed else ("approved",)
    if status not in allowed_statuses:
        raise ValueError(
            f"approval {approval_id!r} has status={status!r}; "
            f"only {', '.join(allowed_statuses)} can back a recovery"
        )

    # Verified owner identity: the decision must belong to the owner the
    # approval was requested for. A decision recorded against nobody, or against
    # a different principal, is not this owner's acceptance.
    owner = str(approval.get("owner_user_id") or "").strip()
    decider = str(approval.get("decided_by") or "").strip()
    if not decider:
        raise ValueError(
            f"approval {approval_id!r} has no decided_by - it was never decided by an owner"
        )
    if not owner or decider != owner:
        raise ValueError(
            f"approval {approval_id!r} was decided by {decider!r} but belongs to "
            f"{owner!r} - only the owner's own decision can back a recovery"
        )

    if str(approval.get("tool_name") or "") != RECOVERY_TOOL_NAME:
        raise ValueError(
            f"approval {approval_id!r} is for tool {approval.get('tool_name')!r}; "
            f"a recovery requires {RECOVERY_TOOL_NAME!r}"
        )

    try:
        arguments = json.loads(approval.get("arguments_json") or "{}")
    except ValueError as exc:
        raise ValueError(
            f"approval {approval_id!r} has unreadable arguments - its scope cannot be verified"
        ) from exc
    if not isinstance(arguments, dict):
        raise ValueError(
            f"approval {approval_id!r} has non-object arguments - its scope cannot be verified"
        )

    expected = {
        "purpose": purpose,
        "repo": os.path.realpath(repo),
        "target_ref": target_ref,
        "expected_oid": expected_oid,
        "base_commit": base_commit,
        "target_commit": target_commit,
        "diff_sha256": diff_sha256,
    }
    recorded_repo = str(arguments.get("repo") or "")
    actual = {
        "purpose": str(arguments.get("purpose") or ""),
        "repo": os.path.realpath(recorded_repo) if recorded_repo else "",
        "target_ref": str(arguments.get("target_ref") or ""),
        "expected_oid": str(arguments.get("expected_oid") or ""),
        "base_commit": str(arguments.get("base_commit") or ""),
        "target_commit": str(arguments.get("target_commit") or ""),
        "diff_sha256": str(arguments.get("diff_sha256") or ""),
    }
    for field, wanted in expected.items():
        if actual[field] != wanted:
            raise ValueError(
                f"approval {approval_id!r} authorizes {field}={actual[field]!r}, "
                f"not {wanted!r} - it did not approve this recovery"
            )
    return approval


def request_recovery_approval(
    *,
    owner_user_id: str,
    origin_session_id: str,
    assignment_id: str,
    repo: str,
    target_ref: str,
    expected_oid: str,
    base_commit: str,
    target_commit: str,
    diff_sha256: str,
    purpose: str,
) -> dict[str, Any]:
    """Request a human decision for one exact protected-ref recovery mutation."""
    from core.runtime import db_agent_approvals as approvals

    if purpose != RECOVERY_PURPOSE:
        raise ValueError(f"recovery purpose must be {RECOVERY_PURPOSE!r}")
    arguments = {
        "purpose": purpose,
        "repo": os.path.realpath(repo),
        "target_ref": target_ref,
        "expected_oid": expected_oid,
        "base_commit": base_commit,
        "target_commit": target_commit,
        "diff_sha256": diff_sha256,
    }
    return approvals.request(
        owner_user_id=owner_user_id,
        origin_session_id=origin_session_id,
        assignment_id=assignment_id,
        tool_name=RECOVERY_TOOL_NAME,
        arguments=arguments,
        kind=RECOVERY_APPROVAL_KIND,
        requested_by="jarvis",
        risk_class="integration_recovery",
    )


def ensure_recovery_table(conn: sqlite3.Connection) -> None:
    conn.execute(_CREATE)
    conn.execute(
        f"CREATE INDEX IF NOT EXISTS idx_agent_integration_recovery_ref "
        f"ON {_TABLE}(repo_path, target_ref, integrate_commit)"
    )
    # ``purpose`` was added after the table already existed in the live database.
    # Added here rather than in a migration so a fresh database and an upgraded
    # one end in the same shape (same pattern as ``db_agent_contract._add_columns``).
    have = {r[1] for r in conn.execute(f"PRAGMA table_info({_TABLE})")}
    if "purpose" not in have:
        conn.execute(
            f"ALTER TABLE {_TABLE} ADD COLUMN purpose TEXT NOT NULL "
            f"DEFAULT '{RECOVERY_PURPOSE}'"
        )
    if "expected_oid" not in have:
        conn.execute(
            f"ALTER TABLE {_TABLE} ADD COLUMN expected_oid TEXT NOT NULL DEFAULT ''"
        )
    # The three historical rows share one approval id. Keep those exact rows as
    # evidence, while making one-approval-one-new-recovery a database invariant.
    conn.execute(
        f"CREATE UNIQUE INDEX IF NOT EXISTS idx_agent_integration_recovery_approval "
        f"ON {_TABLE}(approval_id) "
        f"WHERE integrate_commit NOT IN ({_HISTORICAL_INTEGRATE_COMMITS_SQL})"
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
    purpose: str,
    expected_oid: str,
    deviation: str = DEVIATION_WITHOUT_RECORD,
) -> dict[str, Any]:
    """Persist one owner-authorized recovery for one exact commit.

    ``target_commit`` is the first parent of ``integrate_commit`` — the same
    binding the approval table uses, so a recovery cannot authorize a commit
    whose base has moved. ``verify_owner_approval`` additionally requires that
    the named approval actually approved THIS repository, ref, base and diff.
    """
    from core.runtime.db_agent_contract import _conn, _now_iso

    if not approval_id or not approval_id.strip():
        raise ValueError("recovery requires an explicit owner approval id")
    if not recovery_id or not recovery_id.strip():
        raise ValueError("recovery requires a recovery id")
    repo_path = os.path.realpath(repo)
    conn = _conn()
    ensure_recovery_table(conn)
    approval = verify_owner_approval(
        approval_id=approval_id,
        repo=repo_path,
        target_ref=target_ref,
        expected_oid=expected_oid,
        base_commit=target_commit,
        target_commit=integrate_commit,
        diff_sha256=diff_sha256,
        purpose=purpose,
    )
    from core.runtime import db_agent_approvals as approvals

    if not approvals.consume(
        approval_id=approval_id, digest=str(approval["args_digest"])
    ):
        raise ValueError(f"recovery approval {approval_id!r} was already consumed")
    # One approval covers one recovery. A consumed recovery approval that
    # already backs a different commit must not be reusable for a second one.
    prior = conn.execute(
        f"SELECT integrate_commit FROM {_TABLE} "
        "WHERE approval_id=? AND integrate_commit<>?",
        (approval_id, integrate_commit),
    ).fetchone()
    if prior is not None:
        raise ValueError(
            f"approval {approval_id!r} already backs a recovery for "
            f"{prior[0]!r} - one approval covers one recovery, never a second"
        )
    conn.execute(
        f"INSERT INTO {_TABLE} "
        "(recovery_id, approval_id, repo_path, target_ref, integrate_commit, "
        "target_commit, diff_sha256, purpose, expected_oid, deviation, measured_at, created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            recovery_id,
            approval_id,
            repo_path,
            target_ref,
            integrate_commit,
            target_commit,
            diff_sha256,
            purpose,
            expected_oid,
            deviation,
            measured_at,
            _now_iso(),
        ),
    )
    conn.commit()
    return find_recovery(
        repo=repo_path, target_ref=target_ref, integrate_commit=integrate_commit
    ) or {}


def verify_recovery_mutation(
    *,
    repo: str,
    target_ref: str,
    expected_oid: str,
    base_commit: str,
    target_commit: str,
    diff_sha256: str,
) -> dict[str, Any] | None:
    """Verify that an UNCONSUMED recovery mandates exactly this mutation.

    Split from ``authorize_recovery_mutation`` so the reference gate can verify
    every recovery entering a multi-commit fast-forward before any is consumed;
    consumption then happens atomically in ``consume_authorized_commits``.
    """
    record = find_recovery(
        repo=repo, target_ref=target_ref, integrate_commit=target_commit
    )
    if record is None:
        return None
    if str(record.get("purpose") or "") != RECOVERY_PURPOSE:
        return None
    if str(record.get("expected_oid") or "") != expected_oid:
        return None
    if str(record.get("target_commit") or "") != base_commit:
        return None
    if str(record.get("diff_sha256") or "") != diff_sha256:
        return None
    verify_owner_approval(
        approval_id=str(record["approval_id"]),
        repo=repo,
        target_ref=target_ref,
        expected_oid=expected_oid,
        base_commit=base_commit,
        target_commit=target_commit,
        diff_sha256=diff_sha256,
        purpose=RECOVERY_PURPOSE,
        allow_consumed=True,
    )
    return record


def authorize_recovery_mutation(
    *,
    repo: str,
    target_ref: str,
    expected_oid: str,
    base_commit: str,
    target_commit: str,
    diff_sha256: str,
) -> dict[str, Any] | None:
    """Verify and atomically claim the recovery mandate for this mutation."""
    record = verify_recovery_mutation(
        repo=repo,
        target_ref=target_ref,
        expected_oid=expected_oid,
        base_commit=base_commit,
        target_commit=target_commit,
        diff_sha256=diff_sha256,
    )
    if record is None:
        return None
    if not consume_recoveries(
        repo=repo, target_ref_commits=[(target_ref, target_commit)]
    ):
        return None
    return record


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
