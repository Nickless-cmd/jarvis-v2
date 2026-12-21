"""Tests for scripts/prune_stale_worktrees.py (side-b9f92b8a3e)."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from scripts import prune_stale_worktrees as psw


def _git(cwd: Path, *args: str) -> str:
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "t@test.local",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "t@test.local",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": "/dev/null",
    }
    proc = subprocess.run(["git", *args], cwd=str(cwd), env=env, capture_output=True, text=True, check=True)
    return proc.stdout.strip()


def _init_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    (repo / "README.md").write_text("hello\n", encoding="utf-8")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "init")
    return repo


def test_audit_and_apply_removes_only_verified_stale_worktrees(tmp_path: Path):
    repo = _init_repo(tmp_path)

    # 1. Clean stale detached worktree on main -> remove
    wt_clean = tmp_path / "stale-clean"
    _git(repo, "worktree", "add", "--detach", str(wt_clean), "main")

    # 2. deploy-nexus-* worktree with ONLY untracked apps/nexus/node_modules -> remove
    wt_nexus = tmp_path / "deploy-nexus-abc123456"
    _git(repo, "worktree", "add", "--detach", str(wt_nexus), "main")
    nm = wt_nexus / "apps" / "nexus" / "node_modules"
    nm.mkdir(parents=True)
    (nm / "pkg.txt").write_text("x\n", encoding="utf-8")

    # 3. Dirty worktree with real uncommitted file -> keep
    wt_dirty = tmp_path / "dirty-work"
    _git(repo, "worktree", "add", "--detach", str(wt_dirty), "main")
    (wt_dirty / "wip.py").write_text("print(1)\n", encoding="utf-8")

    # 4. Worktree with unmerged commit ahead of main -> keep
    wt_ahead = tmp_path / "unmerged-branch"
    _git(repo, "worktree", "add", "-b", "feat/keep-me", str(wt_ahead), "main")
    (wt_ahead / "feat.txt").write_text("feature\n", encoding="utf-8")
    _git(wt_ahead, "add", "feat.txt")
    _git(wt_ahead, "commit", "-m", "unmerged feature")

    # 5. Active process using a clean worktree -> keep
    wt_active = tmp_path / "active-clean"
    _git(repo, "worktree", "add", "--detach", str(wt_active), "main")

    # Make all worktrees appear 3 days old
    future_now = os.stat(wt_clean).st_mtime + 3 * 86400

    # Dry-run via audit_worktrees never removes anything
    entries = psw.audit_worktrees(
        str(repo),
        target_ref="main",
        min_age_days=1.0,
        now_ts=future_now,
        active_blob=str(wt_active),
    )
    by_path = {e.path: e for e in entries}

    assert by_path[str(repo)].action == "keep"
    assert by_path[str(wt_clean)].action == "remove"
    assert by_path[str(wt_nexus)].action == "remove"
    assert by_path[str(wt_dirty)].action == "keep" and by_path[str(wt_dirty)].reason == "uncommitted_changes"
    assert by_path[str(wt_ahead)].action == "keep" and by_path[str(wt_ahead)].reason == "unmerged_commits"
    assert by_path[str(wt_active)].action == "keep" and by_path[str(wt_active)].reason == "active_process"
    assert wt_clean.is_dir() and wt_nexus.is_dir()

    # Apply removes ONLY the two verified stale worktrees
    applied = psw.apply_removals(str(repo), entries)
    assert applied["errors"] == []
    assert set(applied["removed"]) == {str(wt_clean), str(wt_nexus)}
    assert not wt_clean.exists()
    assert not wt_nexus.exists()
    assert wt_dirty.is_dir() and wt_ahead.is_dir() and wt_active.is_dir()
