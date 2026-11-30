#!/usr/bin/env python3
"""Block local branch rewrites that can preserve stale actor attribution."""

from __future__ import annotations

import os
import subprocess
import sys


ZERO_OID = "0" * 40
PROTECTED_REFS = frozenset({"refs/heads/main"})
INTEGRATION_APPROVER = "policy:integration-approved"
INTEGRATION_SUBJECT_PREFIX = "Integrate agent work"
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if os.path.basename(_REPO_ROOT) == ".git":
    # The installed copy lives in .git/hooks/; the importable root is its parent.
    _REPO_ROOT = os.path.dirname(_REPO_ROOT)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)


def _git(args: list[str], timeout: int = 20) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args], capture_output=True, text=True, timeout=timeout
    )


def _commits_entering(old: str, new: str) -> tuple[str, ...]:
    """Commits reachable from ``new`` but not ``old`` (fails closed on error)."""
    if old == ZERO_OID:
        # Creation / unknown base: decide from ``new`` alone (its full history
        # predates attribution and cannot be validated commit by commit).
        return (new,)
    args = ["rev-list", new, f"^{old}"]
    result = _git(args)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "git rev-list failed")
    return tuple(result.stdout.split())


def _message(commit: str) -> str:
    result = _git(["show", "-s", "--format=%B", commit])
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "git show failed")
    return result.stdout


def _is_integration_commit(commit: str) -> bool:
    """Semantic test: agent-integration subject OR the integration approver trailer."""
    from core.services.commit_attribution import parse_git_trailers

    message = _message(commit)
    subject = message.lstrip().splitlines()[0] if message.strip() else ""
    if subject.startswith(INTEGRATION_SUBJECT_PREFIX):
        return True
    return any(
        k == "Approved-By" and v.strip() == INTEGRATION_APPROVER
        for k, v in parse_git_trailers(message)
    )


def _commit_is_validly_attributed(commit: str) -> bool:
    from core.services.commit_attribution import validate_commit_message

    return not validate_commit_message(_message(commit))


def _repo_path() -> str:
    """Main repository path (the key integration approvals are stored under)."""
    common = _git(["rev-parse", "--path-format=absolute", "--git-common-dir"])
    path = common.stdout.strip()
    if common.returncode != 0 or not path:
        raise RuntimeError("cannot resolve git common dir")
    return os.path.realpath(
        os.path.dirname(path) if os.path.basename(path) == ".git" else path
    )


def _integration_is_authorized(commit: str, old: str, new: str, ref: str) -> bool:
    """Exact-OID approval record, bound to ref and to the approved base."""
    if _REPO_ROOT not in sys.path:
        sys.path.insert(0, _REPO_ROOT)
    from core.services.integration_authorization import find_authorization

    record = find_authorization(
        repo=_repo_path(), target_ref=ref, integrate_commit=commit
    )
    if record is None:
        return False
    parents = _git(["rev-list", "--parents", "-n", "1", commit]).stdout.split()[1:]
    if not parents or parents[0] != record["target_commit"]:
        print(
            "integration authorization: HEAD_MOVED/base mismatch - approved base "
            f"{record['target_commit']} is not first parent of {commit}",
            file=sys.stderr,
        )
        return False
    if old != ZERO_OID and old != record["target_commit"]:
        if _is_ancestor(old, record["target_commit"]):
            # Ref'en staar paa eller bag den godkendte base: intet er reviewet
            # mod arbejde som ref'en endnu ikke indeholder.
            return True
        # Kun den commit der FAKTISK flytter ref'en skal ligge praecist paa den
        # godkendte base. En commit der kommer ind sammen med den er merge'ens
        # anden-foraelder (agentens egen commit), hvis godkendte base er
        # worktree-basen - legitimt aeldre, saa laenge ref'en allerede indeholder
        # den. Maalt 30/11-2026: den omvendte retning afviste en fast-forward
        # hvor begge commits var registreret under samme godkendelse.
        if commit != new and _is_ancestor(record["target_commit"], old):
            return True
        print(
            f"integration authorization: {ref} moved from approved base "
            f"{record['target_commit']} to {old}; request integration again",
            file=sys.stderr,
        )
        return False
    return True


def _is_on_live_origin_main(commit: str) -> bool:
    """Is ``commit`` an ancestor of the CURRENT origin/main (live ls-remote)?

    This only permits syncing from the remote; it is NOT authorization for
    integration commits (those need a record regardless).
    """
    result = _git(["ls-remote", "origin", "refs/heads/main"], timeout=15)
    fields = result.stdout.split()
    if result.returncode != 0 or not fields:
        return False
    return _is_ancestor(commit, fields[0])


def _authorize_protected_update(old: str, new: str, ref: str) -> bool:
    """Gate updates of protected refs; unprotected refs always pass.

    * integration commits (agent work merged after human approval) need an
      exact (repo, ref, commit) approval record - origin/main presence is no proof;
    * other commits need valid attribution (own / delegated development), OR to
      already be on the live origin/main (plain sync, not an authorization).
    """
    if ref not in PROTECTED_REFS:
        return True
    try:
        for commit in _commits_entering(old, new):
            if _is_integration_commit(commit):
                if not _integration_is_authorized(commit, old, new, ref):
                    print(
                        f"integration authorization: no approval record for {commit} "
                        f"on {ref}",
                        file=sys.stderr,
                    )
                    return False
            elif not (
                _commit_is_validly_attributed(commit)
                or _is_on_live_origin_main(commit)
            ):
                print(
                    f"commit attribution: {commit} lacks valid attribution and is "
                    "not on live origin/main",
                    file=sys.stderr,
                )
                return False
    except Exception as exc:  # fail closed
        print(f"integration authorization: gate error: {exc}", file=sys.stderr)
        return False
    return True


def _is_ancestor(old: str, new: str) -> bool:
    result = subprocess.run(
        ["git", "merge-base", "--is-ancestor", old, new],
        capture_output=True,
        text=True,
        timeout=10,
    )
    return result.returncode == 0


def main(
    argv: list[str] | None = None,
    *,
    input_text: str | None = None,
) -> int:
    args = argv or sys.argv[1:]
    if not args or args[0] != "prepared":
        return 0
    escape = os.environ.get("JARVIS_ATTRIBUTED_REWRITE") == "1"

    updates = input_text if input_text is not None else sys.stdin.read()
    for line in updates.splitlines():
        fields = line.split()
        if len(fields) != 3:
            print(
                f"commit attribution: malformed reference transaction: {line}",
                file=sys.stderr,
            )
            return 1
        old, new, ref = fields
        if not ref.startswith("refs/heads/"):
            continue
        if new == ZERO_OID and ref in PROTECTED_REFS:
            print(f"commit attribution: deleting {ref} blocked", file=sys.stderr)
            return 1
        if new == ZERO_OID:
            continue
        if old == ZERO_OID:
            # git reports old=0 when the ref is not checked out in the invoking
            # clone (branch -f, update-ref). That is NOT a free pass: authorize
            # on ``new`` alone, and still require fast-forward vs the real tip.
            if not _authorize_protected_update(old, new, ref):
                print(
                    f"commit attribution: protected update of {ref} failed "
                    "authorization",
                    file=sys.stderr,
                )
                return 1
            continue
        # Authorization first: the attributed-rewrite escape never waives it.
        if not _authorize_protected_update(old, new, ref):
            print(
                f"commit attribution: protected update of {ref} failed authorization",
                file=sys.stderr,
            )
            return 1
        if escape:
            continue
        if not _is_ancestor(old, new):
            print(
                "commit attribution: non-fast-forward branch rewrite blocked "
                f"for {ref}; rebase/reset can preserve a stale Actor trailer",
                file=sys.stderr,
            )
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
