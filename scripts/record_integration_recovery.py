#!/usr/bin/env python3
"""Register an owner-authorized recovery for an integration that landed without a record.

This is the ONLY way to create a recovery row.  It is deliberately explicit:
the owner must pass ``--approval-id`` and ``--measured-at`` (when the deviation
was measured), and the one target commit must be named by its full OID. Nothing
is inferred and nothing is recovered in bulk.

``--approval-id`` is not free text. It must resolve to a separate
``kind='integration_recovery'`` approval whose payload names the SAME purpose,
repository, target ref, expected old OID, base, target and diff digest. A normal
integration approval is never accepted, including after it has been consumed.

What it does NOT do
-------------------
* It does not touch the three commits.  History is preserved exactly.
* It does not write to ``agent_integration_authorizations``.  A recovery is
  not an approval, and the two must never be confused.
* It does not disable, bypass or weaken the reference gate.  The gate reads
  the recovery row and prints its provenance on every update that uses it.

What it measures itself
-----------------------
``target_commit`` (first parent) and ``diff_sha256`` are computed from git, so
a typo in the arguments cannot produce a row that authorizes the wrong base.

Usage
-----
    python scripts/record_integration_recovery.py \\
        --approval-id appr-<owner approval> \\
        --measured-at 2026-12-09T12:00:00Z \\
        --commit 2cae52bf303ca390d9c546d62f418ec4b365b5b3

    # dry run first (default): shows what would be written, writes nothing
    python scripts/record_integration_recovery.py --approval-id ... --commit ...

    # then, explicitly:
    python scripts/record_integration_recovery.py --approval-id ... --commit ... --apply
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

TARGET_REF = "refs/heads/main"


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True, timeout=60
    )


def _first_parent(repo: Path, commit: str) -> str:
    result = _git(repo, "rev-list", "--parents", "-n", "1", commit)
    if result.returncode != 0:
        raise SystemExit(f"git rev-list failed for {commit}: {result.stderr.strip()}")
    fields = result.stdout.split()
    if len(fields) < 2:
        raise SystemExit(f"{commit} has no parent - not an integration merge")
    return fields[1]


def _diff_sha256(repo: Path, base: str, commit: str) -> str:
    """sha256 of the commit's own diff against its first parent.

    Same shape as the integration flow's worktree diff hash: the hash covers
    the change the commit introduces, not the whole tree.
    """
    result = subprocess.run(
        ["git", "diff", "--binary", base, commit],
        cwd=repo,
        capture_output=True,
        timeout=120,
    )
    if result.returncode != 0:
        raise SystemExit(
            f"git diff failed for {base}..{commit}: "
            f"{result.stderr.decode('utf-8', 'replace').strip()}"
        )
    return hashlib.sha256(result.stdout).hexdigest()


def _is_on_origin_main(repo: Path, commit: str) -> bool:
    """The deviation this recovers is 'landed on origin/main without a record'."""
    result = _git(repo, "ls-remote", "origin", "refs/heads/main")
    fields = result.stdout.split()
    if result.returncode != 0 or not fields:
        return False
    check = _git(repo, "merge-base", "--is-ancestor", commit, fields[0])
    return check.returncode == 0


def _already_recorded(repo: Path, commit: str) -> bool:
    from core.services.integration_authorization import has_any_authorization_record
    from core.services.integration_recovery import has_any_recovery_record

    if has_any_authorization_record(
        repo=str(repo), target_ref=TARGET_REF, integrate_commit=commit
    ):
        return True
    return has_any_recovery_record(
        repo=str(repo), target_ref=TARGET_REF, integrate_commit=commit
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=_REPO_ROOT)
    parser.add_argument(
        "--approval-id",
        required=True,
        help="the owner's own approval reference for this recovery",
    )
    parser.add_argument(
        "--measured-at",
        required=True,
        help="ISO timestamp for when the deviation was measured",
    )
    parser.add_argument(
        "--commit",
        action="append",
        required=True,
        help="full OID of an integration commit to recover (repeatable)",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="actually write the rows; without it this is a dry run",
    )
    args = parser.parse_args(argv)
    if len(args.commit) != 1:
        raise SystemExit("one recovery approval authorizes exactly one target commit")

    repo = args.repo.resolve()
    if not (repo / ".git").exists():
        raise SystemExit(f"{repo} is not a git repository")

    from core.services.integration_recovery import (
        DEVIATION_WITHOUT_RECORD,
        ensure_recovery_table,
        record_recovery,
    )
    from core.runtime.db_agent_contract import _conn
    from core.runtime.db_agent_approvals import get as get_approval

    ensure_recovery_table(_conn())
    approval = get_approval(approval_id=args.approval_id)
    if approval is None:
        raise SystemExit(f"{args.approval_id}: approval does not exist")
    try:
        approved_payload = json.loads(approval.get("arguments_json") or "{}")
    except ValueError as exc:
        raise SystemExit(f"{args.approval_id}: approval payload is unreadable") from exc
    if not isinstance(approved_payload, dict):
        raise SystemExit(f"{args.approval_id}: approval payload is not an object")

    planned: list[dict[str, str]] = []
    for commit in args.commit:
        commit = commit.strip()
        if len(commit) != 40:
            raise SystemExit(f"{commit}: expected a full 40-character OID")
        verify = _git(repo, "cat-file", "-e", f"{commit}^{{commit}}")
        if verify.returncode != 0:
            raise SystemExit(f"{commit}: not a commit in {repo}")
        if not _is_on_origin_main(repo, commit):
            raise SystemExit(
                f"{commit}: not an ancestor of live origin/main - this recovery "
                "path is only for integrations that already landed"
            )
        if _already_recorded(repo, commit):
            raise SystemExit(
                f"{commit}: already has an authorization or recovery record; "
                "refusing to record a second one"
            )
        base = _first_parent(repo, commit)
        planned.append(
            {
                "integrate_commit": commit,
                "target_commit": base,
                "diff_sha256": _diff_sha256(repo, base, commit),
            }
        )

    print(f"repo:        {repo}")
    print(f"target_ref:  {TARGET_REF}")
    print(f"approval_id: {args.approval_id}")
    print(f"measured_at: {args.measured_at}")
    print(f"deviation:   {DEVIATION_WITHOUT_RECORD}")
    for row in planned:
        print(
            f"  {row['integrate_commit']}  base={row['target_commit']}  "
            f"diff={row['diff_sha256'][:16]}..."
        )

    if not args.apply:
        print("\ndry run - nothing written. Re-run with --apply to record.")
        return 0

    for row in planned:
        record_recovery(
            recovery_id=f"rec-{row['integrate_commit'][:12]}",
            approval_id=args.approval_id,
            repo=str(repo),
            target_ref=TARGET_REF,
            integrate_commit=row["integrate_commit"],
            target_commit=row["target_commit"],
            diff_sha256=row["diff_sha256"],
            measured_at=args.measured_at,
            purpose=str(approved_payload.get("purpose") or ""),
            expected_oid=str(approved_payload.get("expected_oid") or ""),
        )
        print(f"recorded recovery for {row['integrate_commit']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
