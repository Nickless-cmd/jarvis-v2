#!/usr/bin/env python3
"""Block local branch rewrites that can preserve stale actor attribution."""

from __future__ import annotations

import hashlib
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
    # old == ZERO_OID here means a genuine creation with no known base: the
    # WHOLE history of ``new`` enters, not just the tip. (main() resolves the
    # real current tip first, so an existing ref never reaches this with ZERO.)
    args = ["rev-list", new] if old == ZERO_OID else ["rev-list", new, f"^{old}"]
    result = _git(args)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "git rev-list failed")
    return tuple(result.stdout.split())


def _message(commit: str) -> str:
    result = _git(["show", "-s", "--format=%B", commit])
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "git show failed")
    return result.stdout


def _is_integration_commit(commit: str, ref: str | None = None) -> bool:
    """Is this an agent-integration commit?

    Anchored (not self-reported): an authorization record exists for the OID
    (consumed or not) - the record is written by the runtime, not the commit.
    Self-reported fallback: subject prefix / integration approver trailer.

    KNOWN LIMITATION: the self-reported markers can be written by any commit,
    and an integration commit that has no record and omits the markers is
    classified as ordinary attributed work. Closing that needs the runtime to
    record every integrate OID (or link agent-run commits) at creation time,
    which is a data-model change not made here. Claiming the markers only
    tightens the gate (a record is then required), so spoofing them gains nothing.
    """
    from core.services.commit_attribution import parse_git_trailers

    if ref is not None:
        from core.services.integration_authorization import has_any_authorization_record

        if has_any_authorization_record(
            repo=_repo_path(), target_ref=ref, integrate_commit=commit
        ):
            return True

    message = _message(commit)
    subject = message.lstrip().splitlines()[0] if message.strip() else ""
    if subject.startswith(INTEGRATION_SUBJECT_PREFIX):
        return True
    return any(
        k == "Approved-By" and v.strip() == INTEGRATION_APPROVER
        for k, v in parse_git_trailers(message)
    )


def _agent_branches_containing(commit: str) -> tuple[str, ...]:
    """Agent branches whose history contains ``commit`` (empty if none)."""
    result = _git(
        ["for-each-ref", "--contains", commit, "--format=%(refname)",
         "refs/heads/agent/"]
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "git for-each-ref failed")
    return tuple(result.stdout.split())


def _agent_branch_deletion_carries_unintegrated_work(ref: str) -> bool:
    """Would deleting this agent branch discard work that never reached main?

    Measured 3/12-2026: an integration was recognised by the FORM of the merge -
    a second parent reachable from ``refs/heads/agent/*``.  Deleting the branch
    first made that reachability test come back empty, and the merge then passed
    as ordinary attributed work.  The branch is the anchor the message could not
    be, so it may not disappear while it still holds work that is not on the
    protected ref.  After a real integration the branch tip IS an ancestor of
    main, so ordinary retention keeps working.

    The tip is resolved from the ref itself, not from the ``old`` OID: git sends
    old=0 for a branch that is not checked out (measured, see
    tests/test_ref_gate_real_git.py), and treating that as "nothing to lose"
    would reopen exactly this hole.
    """
    branch_tip = _git(["rev-parse", "--verify", "-q", ref])
    if branch_tip.returncode != 0 or not branch_tip.stdout.strip():
        return False
    main_tip = _git(["rev-parse", "--verify", "-q", "refs/heads/main"])
    if main_tip.returncode != 0 or not main_tip.stdout.strip():
        # No protected ref to compare against: the work cannot be proven to be
        # in, and an unprovable deletion is refused rather than assumed safe.
        return True
    return not _is_ancestor(branch_tip.stdout.strip(), main_tip.stdout.strip())


def _is_agent_branch_merge(commit: str, old: str = ZERO_OID) -> bool:
    """Is this a merge whose non-first parent brings agent-branch work in?

    Measured 3/12-2026: the gate recognised an integration only by its message
    (subject ``Integrate agent work`` or the ``policy:integration-approved``
    trailer).  A merge of ``agent/<asg>`` committed with an ordinary subject
    therefore passed as plain attributed work, and main took agent code with
    no approval record behind it.  The form of the commit - a second parent
    reachable from an agent branch - is not something the committer chooses,
    so it is the anchor the message could not be.

    Measured 6/12-2026: the test asked whether an agent branch CONTAINED the
    side parent.  Every agent branch forked from main at or after that parent
    contains it, so a plain merge of main's own tip into a feature branch was
    read as an agent integration - and blocked every later fast-forward of
    main on CT105, because each new agent branch forks from there.  The
    question is what the merge BRINGS IN: side-parent commits that are neither
    under the first parent nor already in the protected ref (``old``).
    Commits the ref already holds cannot be integrated by this update.
    """
    parents = _git(["rev-list", "--parents", "-n", "1", commit]).stdout.split()[1:]
    if len(parents) < 2:
        return False
    exclude = [f"^{parents[0]}"] + ([f"^{old}"] if old != ZERO_OID else [])
    brought = _git(["rev-list", *parents[1:], *exclude])
    if brought.returncode != 0:
        raise RuntimeError(brought.stderr.strip() or "git rev-list failed")
    oids = brought.stdout.split()
    if not oids:
        return False
    if any(_agent_branches_containing(oid) for oid in oids):
        return True
    # Durable anchor: the branch may have been deleted before the merge.  Agent
    # commits are registered at commit time.
    return _any_registered_agent_commit(oids)


def _any_registered_agent_commit(oids: list[str]) -> bool:
    from core.services.integration_authorization import any_agent_commit_registered

    return any_agent_commit_registered(repo=_repo_path(), commit_oids=oids)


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


def _recovery_is_authorized(
    commit: str,
    old: str,
    new: str,
    ref: str,
    claimed_recoveries: set[tuple[str, str]] | None = None,
) -> bool:
    """Owner-authorized recovery for an integration that landed without a record.

    Deliberately narrow: a recovery row is bound to the exact OID, the exact
    ref and the exact first parent, and it is consumed by the same atomic
    call as approvals.  It is NOT a general exemption - an integration with
    neither a record nor a recovery is still refused.  The provenance is
    printed so an update that leans on a recovery is never silent.
    """
    if _REPO_ROOT not in sys.path:
        sys.path.insert(0, _REPO_ROOT)
    from core.services.integration_recovery import authorize_recovery_mutation

    if commit != new:
        return False
    parents = _git(["rev-list", "--parents", "-n", "1", commit]).stdout.split()[1:]
    if not parents:
        return False
    base = parents[0]
    diff = subprocess.run(
        ["git", "diff", "--binary", base, commit],
        capture_output=True,
        timeout=20,
    )
    if diff.returncode != 0:
        return False
    record = authorize_recovery_mutation(
        repo=_repo_path(),
        target_ref=ref,
        expected_oid=old,
        base_commit=base,
        target_commit=commit,
        diff_sha256=hashlib.sha256(diff.stdout).hexdigest(),
    )
    if record is None:
        return False
    if claimed_recoveries is not None:
        claimed_recoveries.add((ref, commit))
    print(
        f"integration recovery: {commit} authorized by recovery "
        f"{record['recovery_id']} (owner approval {record['approval_id']}, "
        f"deviation measured {record['measured_at']})",
        file=sys.stderr,
    )
    return True


def _integration_is_authorized(
    commit: str,
    old: str,
    new: str,
    ref: str,
    claimed_recoveries: set[tuple[str, str]] | None = None,
) -> bool:
    """Exact-OID approval record, bound to ref and to the approved base.

    Falls back to an owner-authorized recovery row when no approval record
    exists - see ``_recovery_is_authorized``.
    """
    if _REPO_ROOT not in sys.path:
        sys.path.insert(0, _REPO_ROOT)
    from core.services.integration_authorization import find_authorization

    record = find_authorization(
        repo=_repo_path(), target_ref=ref, integrate_commit=commit
    )
    if record is None:
        return _recovery_is_authorized(
            commit, old, new, ref, claimed_recoveries
        )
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


def _consume_integrations(commits: list[tuple[str, str, str, str]]) -> bool:
    """Single use, ATOMIC: consume every authorizing record or none.

    Consumption at ``prepared`` is final; see the recovery notes in
    core.services.integration_authorization.  ``committed``/``aborted`` are
    delivered by git but intentionally ignored (``main`` returns 0 for them).
    """
    from core.services.integration_authorization import consume_authorized_commits

    # (commit, ref, old, new) -> (ref, commit, old, new); de-duplicate so one OID entering
    # via two refs in one transaction is judged per (ref, commit) record.
    pairs = list(
        dict.fromkeys((ref, commit, old, new) for commit, ref, old, new in commits)
    )
    if not consume_authorized_commits(repo=_repo_path(), target_ref_commits=pairs):
        print(
            "integration authorization: a record is missing or already "
            "consumed; nothing was consumed",
            file=sys.stderr,
        )
        return False
    return True


def _authorize_protected_update(
    old: str,
    new: str,
    ref: str,
    used: list[tuple[str, str, str, str]] | None = None,
) -> bool:
    """Gate updates of protected refs; unprotected refs always pass.

    * integration commits (agent work merged after human approval) need an
      exact (repo, ref, commit) approval record - origin/main presence is no proof;
    * other commits need valid attribution (own / delegated development), OR to
      already be on the live origin/main (plain sync, not an authorization).
    """
    if ref not in PROTECTED_REFS:
        return True
    try:
        commits = _commits_entering(old, new)
        claimed_recoveries: set[tuple[str, str]] = set()
        # An integration is recognised by its FORM as well as its message: a
        # merge whose second parent is agent-branch work, or (below) agent
        # work entering with no integration commit in front of it.
        integration = {
            commit: _is_integration_commit(commit, ref) or _is_agent_branch_merge(commit, old)
            for commit in commits
        }
        has_integration = any(integration.values())
        for commit in commits:
            if integration[commit]:
                if not _integration_is_authorized(
                    commit, old, new, ref, claimed_recoveries
                ):
                    print(
                        f"integration authorization: no approval record for {commit} "
                        f"on {ref}",
                        file=sys.stderr,
                    )
                    return False
                if used is not None and (ref, commit) not in claimed_recoveries:
                    used.append((commit, ref, old, new))
            elif not has_integration and (
                _agent_branches_containing(commit) or _any_registered_agent_commit([commit])
            ):
                # Fast-forward of an agent branch straight onto the protected
                # ref: no integration commit carries the approval, so there is
                # nothing to authorize against.  Measured 3/12-2026 - the
                # message-based test let exactly this shape through.
                print(
                    f"integration authorization: {commit} enters {ref} from an "
                    "agent branch with no integration commit in front of it; "
                    "request integration through the approval flow",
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


def _creation_descends_from_origin(new: str) -> bool:
    """Creating a protected ref must fast-forward the live origin tip (fail closed)."""
    result = _git(["ls-remote", "origin", "refs/heads/main"], timeout=15)
    fields = result.stdout.split()
    if result.returncode != 0 or not fields:
        return False
    return _is_ancestor(fields[0], new)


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
    # Only ``prepared`` is acted on.  git also sends ``committed`` and
    # ``aborted`` (verified), but consumption is final and never rolled back
    # on ``aborted`` - see integration_authorization module docs.
    if not args or args[0] != "prepared":
        return 0
    escape = os.environ.get("JARVIS_ATTRIBUTED_REWRITE") == "1"

    updates = input_text if input_text is not None else sys.stdin.read()
    used: list[tuple[str, str, str, str]] = []
    rewrites: list[tuple[str, str, str]] = []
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
            if ref.startswith("refs/heads/agent/") and (
                _agent_branch_deletion_carries_unintegrated_work(ref)
            ):
                print(
                    f"commit attribution: deleting {ref} is blocked while it still "
                    "carries commits that are not on refs/heads/main; integrate the "
                    "work through the approval flow first",
                    file=sys.stderr,
                )
                return 1
            continue
        if old == ZERO_OID and ref in PROTECTED_REFS:
            # git reports old=0 when the ref is not checked out in the invoking
            # clone (branch -f, update-ref). That is NOT a free pass: resolve the
            # real current tip and treat it as ``old``, so every commit entering
            # is examined and fast-forward is enforced against the real tip.
            real = _git(["rev-parse", "--verify", "-q", f"{ref}^{{commit}}"])
            if real.returncode == 0 and real.stdout.strip():
                old = real.stdout.strip()
            elif not escape and not _creation_descends_from_origin(new):
                print(
                    f"commit attribution: creating {ref} requires a fast-forward "
                    "of live origin/main",
                    file=sys.stderr,
                )
                return 1
        # Authorization first: the attributed-rewrite escape never waives it.
        if not _authorize_protected_update(old, new, ref, used):
            print(
                f"commit attribution: protected update of {ref} failed authorization",
                file=sys.stderr,
            )
            return 1
        if escape and old != ZERO_OID and not _is_ancestor(old, new):
            rewrites.append((ref, old, new))
        if escape or old == ZERO_OID:
            continue
        if not _is_ancestor(old, new):
            print(
                "commit attribution: non-fast-forward branch rewrite blocked "
                f"for {ref}; rebase/reset can preserve a stale Actor trailer",
                file=sys.stderr,
            )
            return 1
    if used:
        try:
            if not _consume_integrations(used):
                return 1
        except Exception as exc:  # fail closed
            print(f"integration authorization: gate error: {exc}", file=sys.stderr)
            return 1
    for ref, old, new in rewrites:
        print(f"commit attribution: attributed rewrite permitted in prepared transaction: "
              f"{ref} {old} -> {new}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
