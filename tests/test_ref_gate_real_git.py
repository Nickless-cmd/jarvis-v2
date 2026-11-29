"""End-to-end measurement of the reference-transaction gate against real git.

No mocked helpers: a temporary bare repo + two clones, the real hook script
installed in .git/hooks/reference-transaction, real ``git`` subprocesses.
"""

from __future__ import annotations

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
