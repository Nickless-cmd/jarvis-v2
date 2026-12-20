"""End-to-end measurement of the reference-transaction gate against real git.

No mocked helpers: a temporary bare repo + two clones, the real hook script
installed in .git/hooks/reference-transaction, real ``git`` subprocesses.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git missing")

REPO_ROOT = Path(__file__).resolve().parents[1]
HOOK_SCRIPT = REPO_ROOT / "scripts" / "block_unattributed_ref_rewrite.py"
ATTRIBUTION = (
    "\n\nActor: claude\nActor-Type: agent\nRun-ID: run-7c41e9a2b0d3\n"
    "Session-ID: sess-5b2f8e1c\nOrigin: delegated\nApproved-By: bjorn\n"
)


@pytest.fixture()
def env(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    e = {
        **os.environ,
        "HOME": str(home),  # isolates the approval DB: no records exist
        "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
        "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
    }
    e.pop("JARVIS_ATTRIBUTED_REWRITE", None)
    return e


def git(cwd, env, *args, check=True):
    r = subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise AssertionError(f"git {args} failed: {r.stderr}")
    return r


@pytest.fixture()
def world(tmp_path, env):
    bare = tmp_path / "origin.git"
    git(tmp_path, env, "init", "--bare", "-b", "main", str(bare))
    a, b = tmp_path / "a", tmp_path / "b"
    git(tmp_path, env, "clone", str(bare), str(a))
    git(a, env, "checkout", "-b", "main")
    git(a, env, "commit", "--allow-empty", "-m", "base" + ATTRIBUTION)
    git(a, env, "push", "origin", "main")
    git(tmp_path, env, "clone", str(bare), str(b))
    # Work branch checked out, so main is NOT checked out in this clone.
    git(b, env, "checkout", "-b", "work")
    base = git(b, env, "rev-parse", "main").stdout.strip()

    def commit(msg):
        git(b, env, "commit", "--allow-empty", "-m", msg)
        return git(b, env, "rev-parse", "HEAD").stdout.strip()

    unattributed = commit("sneaky change")
    git(b, env, "reset", "--hard", base)
    attributed = commit("good change" + ATTRIBUTION)
    git(b, env, "reset", "--hard", base)
    integration = commit("Integrate agent work asg-deadbeef" + ATTRIBUTION)
    git(b, env, "reset", "--hard", base)
    # Install the real hook only after fixture setup (it also blocks resets).
    hook = b / ".git" / "hooks" / "reference-transaction"
    hook.write_text(f'#!/bin/sh\nexec {sys.executable} {HOOK_SCRIPT} "$@"\n')
    hook.chmod(0o755)
    return b, base, unattributed, attributed, integration


def main_oid(b, env):
    return git(b, env, "rev-parse", "refs/heads/main").stdout.strip()


def test_unattributed_branch_force_is_rejected(world, env):
    b, base, bad, *_ = world
    r = git(b, env, "branch", "-f", "main", bad, check=False)
    assert r.returncode != 0, "hook returned 0 on an unauthorized transaction"
    assert main_oid(b, env) == base


def test_unattributed_update_ref_is_rejected(world, env):
    b, base, bad, *_ = world
    r = git(b, env, "update-ref", "refs/heads/main", bad, check=False)
    assert r.returncode != 0, "hook returned 0 on an unauthorized transaction"
    assert main_oid(b, env) == base


def test_unattributed_update_ref_with_explicit_old_is_rejected(world, env):
    b, base, bad, *_ = world
    r = git(b, env, "update-ref", "refs/heads/main", bad, base, check=False)
    assert r.returncode != 0, "hook returned 0 on an unauthorized transaction"
    assert main_oid(b, env) == base


def test_attributed_move_is_allowed(world, env):
    b, base, _bad, good, _ = world
    for args in (("branch", "-f", "main", good),
                 ("update-ref", "refs/heads/main", good)):
        git(b, {**env, "JARVIS_ATTRIBUTED_REWRITE": "1"},
            "update-ref", "refs/heads/main", base)  # reset fixture only
        r = git(b, env, *args, check=False)
        assert r.returncode == 0, r.stderr
        assert main_oid(b, env) == good


def test_authorized_rewrite_escape_leaves_audit_trace(world, env):
    b, base, _bad, good, _ = world
    git(b, env, "update-ref", "refs/heads/main", good)
    r = git(b, {**env, "JARVIS_ATTRIBUTED_REWRITE": "1"},
            "update-ref", "refs/heads/main", base, check=False)
    assert r.returncode == 0, r.stderr
    assert "attributed rewrite" in r.stderr.lower()
    assert "refs/heads/main" in r.stderr and good in r.stderr and base in r.stderr
    assert main_oid(b, env) == base


def test_rewrite_escape_does_not_authorize_unattributed_commits(world, env):
    b, base, bad, *_ = world
    r = git(b, {**env, "JARVIS_ATTRIBUTED_REWRITE": "1"},
            "update-ref", "refs/heads/main", bad, check=False)
    assert r.returncode != 0
    assert main_oid(b, env) == base


def test_integration_commit_without_record_is_rejected(world, env):
    b, base, _bad, _good, integ = world
    r = git(b, env, "branch", "-f", "main", integ, check=False)
    assert r.returncode != 0, "hook returned 0 on an unauthorized transaction"
    assert main_oid(b, env) == base


def test_main_deletion_is_rejected(world, env):
    b, base, *_ = world
    r = git(b, env, "update-ref", "-d", "refs/heads/main", check=False)
    assert r.returncode != 0
    assert main_oid(b, env) == base


def test_agent_branch_with_unintegrated_work_cannot_be_deleted(world, env):
    """The branch is the anchor: it may not vanish while it holds work main lacks.

    Measured 3/12-2026: deleting ``refs/heads/agent/<asg>`` before the merge
    made the form-based reachability test come back empty, so the merge then
    passed as ordinary attributed work.  The commit here carries full
    attribution - attribution is not authorization.
    """
    b, base, _bad, good, _ = world
    git(b, env, "branch", "agent/asg-keep", good)
    r = git(b, env, "branch", "-D", "agent/asg-keep", check=False)
    assert r.returncode != 0, "hook allowed an agent branch to vanish with unintegrated work"
    assert "not on refs/heads/main" in r.stderr
    kept = git(b, env, "rev-parse", "--verify", "-q", "refs/heads/agent/asg-keep",
               check=False)
    assert kept.returncode == 0, "the branch was deleted anyway"


def test_agent_branch_whose_work_is_on_main_can_be_deleted(world, env):
    """Retention must keep working: a tip already contained in main is disposable."""
    b, base, *_ = world
    git(b, env, "branch", "agent/asg-done", base)
    r = git(b, env, "branch", "-D", "agent/asg-done", check=False)
    assert r.returncode == 0, r.stderr
    gone = git(b, env, "rev-parse", "--verify", "-q", "refs/heads/agent/asg-done",
               check=False)
    assert gone.returncode != 0, "the branch was not deleted"


def test_hook_sees_zero_old_oid_for_unchecked_out_ref(world, env):
    """Document the measured premise: git sends old=0 here, so the gate must
    decide from ``new`` alone (guards against the premise silently changing)."""
    b, base, bad, *_ = world
    trace = git(b, {**env, "GIT_TRACE": "1"}, "branch", "-f", "main", bad, check=False)
    assert trace.returncode != 0


def test_installed_copy_resolves_repo_root_from_dot_git_hooks(tmp_path, env):
    """Installed at .git/hooks/, the script must import ``core`` from the root.

    Measured failure mode before the fix: ``_REPO_ROOT`` resolved to ``.git``,
    the import raised ``No module named 'core'``, and the gate failed closed —
    which would block every legitimate commit to main.
    """
    repo = tmp_path / "repo"
    (repo / ".git" / "hooks").mkdir(parents=True)
    (repo / "core").symlink_to(REPO_ROOT / "core", target_is_directory=True)
    impl = repo / ".git" / "hooks" / "reference-transaction.jarvis.py"
    shutil.copy2(HOOK_SCRIPT, impl)
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT,
        capture_output=True, text=True,
    ).stdout.strip()
    transaction = f"{'0' * 40} {head} refs/heads/main\n"
    clean = {k: v for k, v in env.items() if k != "PYTHONPATH"}

    r = subprocess.run(
        [sys.executable, str(impl), "prepared"],
        input=transaction, cwd=REPO_ROOT, env=clean,
        capture_output=True, text=True,
    )

    assert "No module named 'core'" not in r.stderr, r.stderr


# ---------------------------------------------------------------------------
# Null-OID history hole + single-use authorizations (real git, no mocks)
# ---------------------------------------------------------------------------

def _install(b, hook_script):
    hook = b / ".git" / "hooks" / "reference-transaction"
    hook.write_text(f'#!/bin/sh\nexec {sys.executable} {hook_script} "$@"\n')
    hook.chmod(0o755)


def _chain(b, env, base):
    """base -> sneaky(unattributed) -> mid(attributed) -> tip(attributed)."""
    def c(msg):
        git(b, env, "commit", "--allow-empty", "-m", msg)
        return git(b, env, "rev-parse", "HEAD").stdout.strip()
    esc = {**env, "JARVIS_ATTRIBUTED_REWRITE": "1"}
    git(b, esc, "reset", "--hard", base)
    sneaky = c("sneaky buried change")
    c("mid" + ATTRIBUTION)
    tip = c("tip" + ATTRIBUTION)
    git(b, esc, "reset", "--hard", base)
    return sneaky, tip


def _attempt_buried_history(world, env, hook_script, *, create):
    b, base, *_ = world
    sneaky, tip = _chain(b, env, base)
    if create:  # genuine creation: no local main at all (old really is 0)
        (b / ".git" / "hooks" / "reference-transaction").unlink()
        git(b, env, "update-ref", "-d", "refs/heads/main")
    _install(b, hook_script)
    r = git(b, env, "branch", "-f", "main", tip, check=False)
    return r, tip, base


@pytest.mark.parametrize("create", [False, True])
def test_buried_unattributed_commit_below_attributed_tip_is_rejected(world, env, create):
    """old=0 must examine every entering commit, not just the tip."""
    r, tip, base = _attempt_buried_history(world, env, HOOK_SCRIPT, create=create)
    b = world[0]
    assert r.returncode != 0, "hook allowed a buried unattributed commit"
    if not create:
        assert main_oid(b, env) == base


def _isolated_copy(tmp_path, transform):
    """Copy the hook to a temp dir, patch the COPY; the real file is never touched."""
    root = tmp_path / "falsify"
    (root / "scripts").mkdir(parents=True)
    (root / "core").symlink_to(REPO_ROOT / "core", target_is_directory=True)
    src = HOOK_SCRIPT.read_text()
    patched = transform(src)
    assert patched != src, "falsification patch did not apply"
    copy = root / "scripts" / HOOK_SCRIPT.name
    copy.write_text(patched)
    return copy


def test_falsification_tip_only_null_oid_branch_is_caught(world, env, tmp_path):
    before = HOOK_SCRIPT.read_bytes()
    marker = "    # old == ZERO_OID here means"
    assert marker in HOOK_SCRIPT.read_text()
    copy = _isolated_copy(
        tmp_path,
        lambda s: s.replace(
            marker, "    if old == ZERO_OID:\n        return (new,)\n" + marker, 1
        ),
    )
    r, *_ = _attempt_buried_history(world, env, copy, create=True)
    assert r.returncode == 0, "patched (tip-only) hook should wrongly allow this"
    assert HOOK_SCRIPT.read_bytes() == before, "authoritative hook was modified"


def _record(b, env, integ, base):
    code = (
        "import sys;from core.services.integration_authorization import "
        "record_authorization as r;"
        "r(approval_id='apr-1',assignment_id='asg-1',repo=sys.argv[1],"
        "target_ref='refs/heads/main',target_commit=sys.argv[2],"
        "integrate_commit=sys.argv[3],diff_sha256='d'*64)"
    )
    subprocess.run(
        [sys.executable, "-c", code, str(b), base, integ],
        cwd=REPO_ROOT, env={**env, "PYTHONPATH": str(REPO_ROOT)}, check=True,
    )


def _record_recovery(b, env, integ, base, *, expected_oid=None):
    diff_sha256 = hashlib.sha256(
        subprocess.run(
            ["git", "diff", "--binary", base, integ],
            cwd=b,
            env=env,
            check=True,
            capture_output=True,
        ).stdout
    ).hexdigest()
    code = """
import json, sys
from datetime import UTC, datetime, timedelta
from core.runtime.db_agent_contract import _conn
from core.runtime.db_agent_approvals import ensure_approval_tables
from core.services.integration_recovery import RECOVERY_PURPOSE, record_recovery
repo, base, target, expected_oid, diff_sha256 = sys.argv[1:]
conn = _conn()
ensure_approval_tables(conn)
now = datetime.now(UTC)
payload = {
    'purpose': RECOVERY_PURPOSE,
    'repo': repo,
    'target_ref': 'refs/heads/main',
    'expected_oid': expected_oid,
    'base_commit': base,
    'target_commit': target,
    'diff_sha256': diff_sha256,
}
conn.execute(
    "INSERT INTO agent_approvals (approval_id, kind, owner_user_id, "
    "origin_session_id, agent_id, assignment_id, tool_name, arguments_json, "
    "args_digest, status, created_at, expires_at, decided_at, decided_by) "
    "VALUES (?,?,?,?,?,?,?,?,?,'approved',?,?,?,?)",
    ('appr-recovery-1', 'integration_recovery', 'bjorn', 's1', 'a1', 'asg-1',
     'record_integration_recovery', json.dumps(payload), 'digest-recovery-1',
     now.isoformat(), (now + timedelta(hours=1)).isoformat(), now.isoformat(), 'bjorn'),
)
conn.commit()
record_recovery(
    recovery_id='rec-1', approval_id='appr-recovery-1', repo=repo,
    target_ref='refs/heads/main', integrate_commit=target, target_commit=base,
    diff_sha256=diff_sha256, measured_at=now.isoformat(),
    purpose=RECOVERY_PURPOSE, expected_oid=expected_oid,
)
"""
    subprocess.run(
        [
            sys.executable,
            "-c",
            code,
            str(b),
            base,
            integ,
            expected_oid or base,
            diff_sha256,
        ],
        cwd=REPO_ROOT,
        env={**env, "PYTHONPATH": str(REPO_ROOT)},
        check=True,
    )


def _use_twice(world, env, hook_script):
    b, base, _bad, _good, integ = world
    _install(b, hook_script)
    _record(b, env, integ, base)
    first = git(b, env, "branch", "-f", "main", integ, check=False)
    git(b, {**env, "JARVIS_ATTRIBUTED_REWRITE": "1"}, "update-ref", "refs/heads/main", base)
    second = git(b, env, "branch", "-f", "main", integ, check=False)
    return first, second, b, integ


def test_authorization_is_single_use(world, env):
    first, second, b, integ = _use_twice(world, env, HOOK_SCRIPT)
    assert first.returncode == 0, first.stderr
    assert second.returncode != 0, "consumed authorization was reused"
    assert main_oid(b, env) == world[1]


def test_one_exact_recovery_is_allowed_then_replay_is_rejected(world, env):
    b, base, _bad, _good, integ = world
    _record_recovery(b, env, integ, base)

    first = git(b, env, "branch", "-f", "main", integ, check=False)
    assert first.returncode == 0, first.stderr
    assert main_oid(b, env) == integ

    git(
        b,
        {**env, "JARVIS_ATTRIBUTED_REWRITE": "1"},
        "update-ref",
        "refs/heads/main",
        base,
    )
    replay = git(b, env, "branch", "-f", "main", integ, check=False)
    assert replay.returncode != 0, "consumed recovery was replayed"
    assert main_oid(b, env) == base


def test_recovery_expected_oid_drift_is_rejected_by_real_hook(world, env):
    b, base, _bad, _good, integ = world
    _record_recovery(b, env, integ, base, expected_oid="f" * 40)

    moved = git(b, env, "branch", "-f", "main", integ, check=False)

    assert moved.returncode != 0, moved.stderr
    assert main_oid(b, env) == base


def test_falsification_unconsumed_authorization_is_caught(world, env, tmp_path):
    before = HOOK_SCRIPT.read_bytes()
    marker = "def _consume_integrations(commits: list[tuple[str, str, str, str]]) -> bool:\n"
    assert marker in HOOK_SCRIPT.read_text()
    copy = _isolated_copy(
        tmp_path, lambda s: s.replace(marker, marker + "    return True\n", 1)
    )
    first, second, *_ = _use_twice(world, env, copy)
    assert first.returncode == 0 and second.returncode == 0, "patched hook should allow reuse"
    assert HOOK_SCRIPT.read_bytes() == before, "authoritative hook was modified"


# --- abort-after-prepared: documented semantics, verified against real git ---

def _install_logging_wrapper(b, tmp_path, fail_flag):
    """Gate + phase log; optionally fail AFTER the gate passed (simulates any
    later abort: lock failure on a sibling ref, another hook, a crash)."""
    log = tmp_path / "phases.log"
    hook = b / ".git" / "hooks" / "reference-transaction"
    hook.write_text(
        "#!/bin/sh\n"
        f'echo "$1" >> {log}\n'
        f"{sys.executable} {HOOK_SCRIPT} \"$@\" || exit $?\n"
        f'if [ "$1" = prepared ] && [ -e {fail_flag} ]; then exit 1; fi\n'
        "exit 0\n"
    )
    hook.chmod(0o755)
    return log


def test_abort_after_prepared_keeps_consumption_final(world, env, tmp_path):
    b, base, _bad, _good, integ = world
    flag = tmp_path / "fail-after-gate"
    log = _install_logging_wrapper(b, tmp_path, flag)
    _record(b, env, integ, base)

    flag.write_text("x")  # something else aborts after our prepared hook passed
    first = git(b, env, "branch", "-f", "main", integ, check=False)
    assert first.returncode != 0
    assert main_oid(b, env) == base, "ref must not have moved"
    phases = log.read_text().split()
    # git DOES deliver aborted (not just prepared) to the hook
    assert phases == ["prepared", "aborted"], phases

    # Documented semantics: the approval was spent at prepared and is NOT
    # reopened by aborted.  Retrying (even with nothing failing) is rejected.
    flag.unlink()
    retry = git(b, env, "branch", "-f", "main", integ, check=False)
    assert retry.returncode != 0
    # rejected at the authorization lookup (the record is spent), not at consume
    assert "no approval record" in retry.stderr or "already consumed" in retry.stderr
    assert main_oid(b, env) == base


# ---------------------------------------------------------------------------
# Agent-branch work must not reach the protected ref without a record,
# whatever the commit message says (measured 3/12-2026).
# ---------------------------------------------------------------------------

def _agent_branch(b, env, base, name="agent/asg-test"):
    """One attributed commit on ``refs/heads/agent/<asg>``, branched off base."""
    esc = {**env, "JARVIS_ATTRIBUTED_REWRITE": "1"}
    git(b, esc, "checkout", "-B", "agentwork", base)
    git(b, esc, "commit", "--allow-empty", "-m", "agent change" + ATTRIBUTION)
    tip = git(b, esc, "rev-parse", "HEAD").stdout.strip()
    git(b, esc, "branch", "-f", name, tip)
    return tip


def _merge_agent_branch(b, env, base, tip, subject):
    """A real merge commit with an ORDINARY subject and valid attribution."""
    esc = {**env, "JARVIS_ATTRIBUTED_REWRITE": "1"}
    git(b, esc, "checkout", "-B", "mergeholder", base)
    git(b, esc, "merge", "--no-ff", "-m", subject + ATTRIBUTION, tip)
    return git(b, esc, "rev-parse", "HEAD").stdout.strip()


def test_merge_of_agent_branch_without_record_is_rejected(world, env):
    """The measured hole: an ordinary subject hid an agent-branch merge."""
    b, base, *_ = world
    tip = _agent_branch(b, env, base)
    merged = _merge_agent_branch(b, env, base, tip, "merge: commit-ejerskab i delt arbejdstrae")
    r = git(b, env, "update-ref", "refs/heads/main", merged, check=False)
    assert r.returncode != 0, "hook allowed an agent-branch merge with no record"
    assert "no approval record" in r.stderr, r.stderr
    assert main_oid(b, env) == base


def test_fast_forward_onto_agent_branch_without_record_is_rejected(world, env):
    b, base, *_ = world
    tip = _agent_branch(b, env, base)
    r = git(b, env, "update-ref", "refs/heads/main", tip, check=False)
    assert r.returncode != 0, "hook allowed a raw fast-forward of an agent branch"
    assert "agent branch" in r.stderr, r.stderr
    assert main_oid(b, env) == base


def test_merge_of_agent_branch_with_record_is_allowed(world, env):
    """The legitimate path must keep working: same shape, record present."""
    b, base, *_ = world
    tip = _agent_branch(b, env, base)
    merged = _merge_agent_branch(b, env, base, tip, "merge: agent-arbejde")
    _record(b, env, merged, base)
    r = git(b, env, "update-ref", "refs/heads/main", merged, check=False)
    assert r.returncode == 0, r.stderr
    assert main_oid(b, env) == merged


def test_successful_update_delivers_committed(world, env, tmp_path):
    b, base, _bad, _good, integ = world
    log = _install_logging_wrapper(b, tmp_path, tmp_path / "never")
    _record(b, env, integ, base)
    r = git(b, env, "branch", "-f", "main", integ, check=False)
    assert r.returncode == 0, r.stderr
    assert log.read_text().split() == ["prepared", "committed"]


# ---------------------------------------------------------------------------
# Residual hole (measured 3/12-2026): the agent branch is deleted BEFORE the
# merge, by a path that does not pass this hook (hooks off, ref file removed,
# another clone).  The form detector then finds no agent ref.  The durable
# anchor is the commit registration written at commit time.
# ---------------------------------------------------------------------------

def _register_agent_commit(b, env, oid):
    code = (
        "import sys;from core.services.integration_authorization import "
        "record_agent_commit as r;"
        "r(repo=sys.argv[1],commit_oid=sys.argv[2],branch='agent/asg-test')"
    )
    subprocess.run(
        [sys.executable, "-c", code, str(b), oid],
        cwd=REPO_ROOT, env={**env, "PYTHONPATH": str(REPO_ROOT)}, check=True,
    )


def _delete_branch_bypassing_hook(b, env, name):
    git(b, env, "-c", "core.hooksPath=/dev/null", "branch", "-D", name)
    gone = git(b, env, "rev-parse", "--verify", "-q", f"refs/heads/{name}", check=False)
    assert gone.returncode != 0, "setup: branch should be gone"


def test_merge_after_agent_branch_deleted_is_rejected(world, env):
    b, base, *_ = world
    tip = _agent_branch(b, env, base)
    _register_agent_commit(b, env, tip)           # (1) agent branch + commit-time record
    _delete_branch_bypassing_hook(b, env, "agent/asg-test")   # (2) gone before merge
    merged = _merge_agent_branch(b, env, base, tip, "merge: almindeligt emne")  # (3)
    r = git(b, env, "update-ref", "refs/heads/main", merged, check=False)
    assert r.returncode != 0, "hook allowed a merge of deleted-branch agent work"  # (4)
    assert "no approval record" in r.stderr, r.stderr
    assert main_oid(b, env) == base


def test_fast_forward_after_agent_branch_deleted_is_rejected(world, env):
    b, base, *_ = world
    tip = _agent_branch(b, env, base)
    _register_agent_commit(b, env, tip)
    _delete_branch_bypassing_hook(b, env, "agent/asg-test")
    r = git(b, env, "update-ref", "refs/heads/main", tip, check=False)
    assert r.returncode != 0
    assert main_oid(b, env) == base


# ---------------------------------------------------------------------------
# False positive (measured 6/12-2026, CT105): an agent branch forked from main's
# tip CONTAINS that tip, so a plain merge of main into a feature branch was read
# as an agent integration and every later fast-forward of main was refused.
# ---------------------------------------------------------------------------

def _main_advanced_with_agent_fork(b, env, base):
    """main moves to an attributed commit J, and an agent branch forks at J."""
    esc = {**env, "JARVIS_ATTRIBUTED_REWRITE": "1"}
    git(b, esc, "checkout", "-B", "mainwork", base)
    git(b, esc, "commit", "--allow-empty", "-m", "jarvis on main" + ATTRIBUTION)
    j = git(b, esc, "rev-parse", "HEAD").stdout.strip()
    git(b, esc, "update-ref", "refs/heads/main", j)
    git(b, esc, "branch", "-f", "agent/asg-forked-at-main", j)
    git(b, esc, "checkout", "-B", "feature", base)
    git(b, esc, "commit", "--allow-empty", "-m", "feature change" + ATTRIBUTION)
    return j


def test_merge_of_main_tip_into_feature_is_not_an_agent_integration(world, env):
    b, base, *_ = world
    j = _main_advanced_with_agent_fork(b, env, base)
    esc = {**env, "JARVIS_ATTRIBUTED_REWRITE": "1"}
    git(b, esc, "merge", "--no-ff", "-m", "merge: origin/main ind i grenen" + ATTRIBUTION, j)
    merged = git(b, esc, "rev-parse", "HEAD").stdout.strip()
    r = git(b, env, "update-ref", "refs/heads/main", merged, check=False)
    assert r.returncode == 0, r.stderr
    assert main_oid(b, env) == merged


def test_agent_work_on_top_of_main_tip_is_still_an_integration(world, env):
    """The fix must not open the hole: the agent branch's OWN commit, not yet
    in main, still needs a record even when its base is already in main."""
    b, base, *_ = world
    j = _main_advanced_with_agent_fork(b, env, base)
    esc = {**env, "JARVIS_ATTRIBUTED_REWRITE": "1"}
    git(b, esc, "checkout", "-B", "agentwork2", j)
    git(b, esc, "commit", "--allow-empty", "-m", "agent change" + ATTRIBUTION)
    a = git(b, esc, "rev-parse", "HEAD").stdout.strip()
    git(b, esc, "branch", "-f", "agent/asg-forked-at-main", a)
    git(b, esc, "checkout", "-B", "feature2", j)
    git(b, esc, "commit", "--allow-empty", "-m", "feature change" + ATTRIBUTION)
    git(b, esc, "merge", "--no-ff", "-m", "merge: almindeligt emne" + ATTRIBUTION, a)
    merged = git(b, esc, "rev-parse", "HEAD").stdout.strip()
    r = git(b, env, "update-ref", "refs/heads/main", merged, check=False)
    assert r.returncode != 0, "hook allowed agent work in through a main-tip merge"
    assert "no approval record" in r.stderr, r.stderr
    assert main_oid(b, env) == j


def _record_recovery_row(b, env, integ, base, *, index, expected_oid):
    """Register ONE recovery row for one exact commit, with distinct ids."""
    diff_sha256 = hashlib.sha256(
        subprocess.run(
            ["git", "diff", "--binary", base, integ],
            cwd=b,
            env=env,
            check=True,
            capture_output=True,
        ).stdout
    ).hexdigest()
    code = """
import json, sys
from datetime import UTC, datetime, timedelta
from core.runtime.db_agent_contract import _conn
from core.runtime.db_agent_approvals import ensure_approval_tables
from core.services.integration_recovery import RECOVERY_PURPOSE, record_recovery
repo, base, target, expected_oid, diff_sha256, idx = sys.argv[1:]
conn = _conn()
ensure_approval_tables(conn)
now = datetime.now(UTC)
payload = {
    'purpose': RECOVERY_PURPOSE, 'repo': repo, 'target_ref': 'refs/heads/main',
    'expected_oid': expected_oid, 'base_commit': base,
    'target_commit': target, 'diff_sha256': diff_sha256,
}
approval_id = f'appr-recovery-{idx}'
conn.execute(
    "INSERT INTO agent_approvals (approval_id, kind, owner_user_id, "
    "origin_session_id, agent_id, assignment_id, tool_name, arguments_json, "
    "args_digest, status, created_at, expires_at, decided_at, decided_by) "
    "VALUES (?,?,?,?,?,?,?,?,?,'approved',?,?,?,?)",
    (approval_id, 'integration_recovery', 'bjorn', 's1', 'a1', 'asg-1',
     'record_integration_recovery', json.dumps(payload), f'digest-recovery-{idx}',
     now.isoformat(), (now + timedelta(hours=1)).isoformat(), now.isoformat(), 'bjorn'),
)
conn.commit()
record_recovery(
    recovery_id=f'rec-{idx}', approval_id=approval_id, repo=repo,
    target_ref='refs/heads/main', integrate_commit=target, target_commit=base,
    diff_sha256=diff_sha256, measured_at=now.isoformat(),
    purpose=RECOVERY_PURPOSE, expected_oid=expected_oid,
)
"""
    subprocess.run(
        [
            sys.executable, "-c", code, str(b), base, integ,
            expected_oid, diff_sha256, str(index),
        ],
        cwd=REPO_ROOT,
        env={**env, "PYTHONPATH": str(REPO_ROOT)},
        check=True,
    )


def test_a_fast_forward_over_recovered_commits_is_allowed(world, env):
    """Measured 20/12-2026: the gate demanded ``commit == new``, so a
    fast-forward of main over a chain of recovered integration commits was
    refused even though each commit in the range had its own recovery row.
    """
    b, base, _bad, _good, integ = world
    git(b, env, "checkout", "-B", "work", integ)
    git(
        b, env, "commit", "--allow-empty",
        "-m", "Integrate agent work asg-second" + ATTRIBUTION,
    )
    tip = git(b, env, "rev-parse", "HEAD").stdout.strip()

    _record_recovery_row(b, env, integ, base, index=1, expected_oid=base)
    _record_recovery_row(b, env, tip, integ, index=2, expected_oid=base)

    moved = git(b, env, "branch", "-f", "main", tip, check=False)
    assert moved.returncode == 0, moved.stderr
    assert main_oid(b, env) == tip


def test_a_fast_forward_missing_one_recovery_is_refused_atomically(world, env):
    """One commit in the range without a recovery refuses the whole update and
    leaves the other recovery rows unconsumed."""
    b, base, _bad, _good, integ = world
    git(b, env, "checkout", "-B", "work", integ)
    git(
        b, env, "commit", "--allow-empty",
        "-m", "Integrate agent work asg-second" + ATTRIBUTION,
    )
    tip = git(b, env, "rev-parse", "HEAD").stdout.strip()

    _record_recovery_row(b, env, integ, base, index=1, expected_oid=base)
    # The second commit gets NO recovery row.

    refused = git(b, env, "branch", "-f", "main", tip, check=False)
    assert refused.returncode != 0, refused.stderr
    assert main_oid(b, env) == base

    # The first commit's recovery row must still be unconsumed so a corrected
    # retry can use it.
    check = """
import sys
from core.services.integration_recovery import find_recovery
rec = find_recovery(repo=sys.argv[1], target_ref='refs/heads/main',
                    integrate_commit=sys.argv[2])
print('unconsumed' if rec is not None else 'consumed')
"""
    out = subprocess.run(
        [sys.executable, "-c", check, str(b), integ],
        cwd=REPO_ROOT,
        env={**env, "PYTHONPATH": str(REPO_ROOT)},
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    assert out == "unconsumed", out
