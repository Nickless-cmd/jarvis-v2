"""The /work alias must be authorised before a host-side file read."""
from datetime import UTC, datetime, timedelta

import pytest

from core.services import agent_approval_gate as gate
from core.services import agent_worktrees
from core.services.agent_runtime_base import _map_work_root
from core.tools.file_tools_exec import _exec_read_file


@pytest.fixture
def scope(tmp_path, monkeypatch):
    repo, worktree = tmp_path / "repo", tmp_path / "worktree"
    repo.mkdir()
    worktree.mkdir()
    (repo / "src").mkdir()
    (worktree / "src").mkdir()
    (worktree / "src" / "file.py").write_text("worktree content", encoding="utf-8")
    assignment = {"assignment_id": "asg", "agent_id": "agent", "owner_user_id": "owner", "target": "runtime-container"}
    mandate = {"target": "runtime-container", "deadline_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
               "tool_policy": "worktree-write", "workspace_roots": [str(repo)], "allowed_tools": ["read_file"],
               "original_side_effect": "worktree-write", "granted_side_effect": "worktree-write"}
    row = {"path": str(worktree), "repo_path": str(repo), "agent_id": "agent", "status": "active"}
    monkeypatch.setattr(agent_worktrees, "get_for_assignment", lambda **kw: row if kw == {
        "owner_user_id": "owner", "assignment_id": "asg"} else None)
    return repo, worktree, assignment, mandate, row


def verdict(scope, path):
    _, _, assignment, mandate, _ = scope
    return gate._mandate_verdict(mandate=mandate, assignment=assignment,
                                 name="read_file", arguments={"path": path})[0]


def test_authorised_alias_reads_the_agents_worktree(scope):
    _, worktree, _, _, _ = scope
    assert verdict(scope, "/work/src/file.py") == "inside"
    args = {"path": "/work/src/file.py"}
    _map_work_root(args, str(worktree))
    assert "worktree content" in _exec_read_file(args)["text"]


def test_alias_rejects_traversal_and_worktree_symlink_escape(scope, tmp_path):
    _, worktree, _, _, _ = scope
    (worktree / "escape").symlink_to(tmp_path, target_is_directory=True)
    assert verdict(scope, "/work/../secret") == "child_exceeded"
    assert verdict(scope, "/work/escape/secret") == "child_exceeded"
    assert verdict(scope, "/workshop/file") == "child_exceeded"


def test_alias_respects_narrow_repo_scope_and_repo_symlinks(scope, tmp_path):
    repo, _, _, mandate, _ = scope
    mandate["workspace_roots"] = [str(repo / "src")]
    assert verdict(scope, "/work/src/file.py") == "inside"
    assert verdict(scope, "/work/other.py") == "child_exceeded"
    (repo / "src" / "escape").symlink_to(tmp_path, target_is_directory=True)
    assert verdict(scope, "/work/src/escape/secret") == "child_exceeded"


def test_alias_requires_active_correctly_bound_worktree(scope):
    _, _, assignment, mandate, row = scope
    row["status"] = "removed"
    assert verdict(scope, "/work/src/file.py") == "child_exceeded"
    row["status"], row["agent_id"] = "active", "other-agent"
    assert verdict(scope, "/work/src/file.py") == "child_exceeded"
    row["agent_id"] = "agent"
    assignment["assignment_id"] = "different-assignment"
    assert verdict(scope, "/work/src/file.py") == "child_exceeded"
    assignment["assignment_id"] = "asg"
    mandate["tool_policy"] = "read-only-runtime"
    assert verdict(scope, "/work/src/file.py") == "child_exceeded"
