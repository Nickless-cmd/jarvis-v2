"""The /work alias must be authorised before a host-side file read."""
import json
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


def test_missing_persisted_mandate_is_denied_before_worktree_read(scope, monkeypatch):
    from core.runtime import db_agent_mandate

    _, _, assignment, mandate, _ = scope
    mandate["mandate_id"] = "missing-mandate"
    monkeypatch.setattr(gate, "open_assignment_for_agent", lambda agent_id: assignment)
    monkeypatch.setattr(db_agent_mandate, "get", lambda **kwargs: mandate)

    def missing_chain(**kwargs):
        raise db_agent_mandate.MandateDelegationError("MANDATE_NOT_FOUND", "mandat mangler")

    monkeypatch.setattr(db_agent_mandate, "verify_chain", missing_chain)
    result = gate.gate(agent={"agent_id": "agent", "owner_user_id": "owner"}, run_id="run",
                       tc={"id": "call", "function": {"name": "read_file",
                            "arguments": json.dumps({"path": "/work/src/file.py"})}})
    assert json.loads(result)["code"] == "MANDATE_DENIED"


@pytest.mark.parametrize("lease", [
    {"assignment_id": "other", "current": True},
    {"assignment_id": "asg", "current": False},
])
def test_fenced_worker_cannot_authorise_with_a_different_or_lost_lease(scope, monkeypatch, lease):
    from core.runtime import db_agent_lease, db_agent_mandate

    _, _, assignment, mandate, _ = scope
    monkeypatch.setattr(gate, "open_assignment_for_agent", lambda agent_id: assignment)
    monkeypatch.setattr(db_agent_mandate, "get", lambda **kwargs: mandate)
    monkeypatch.setattr(db_agent_lease, "current_lease", lambda: lease)
    result = gate.gate(agent={"agent_id": "agent", "owner_user_id": "owner"}, run_id="run",
                       tc={"id": "call", "function": {"name": "read_file",
                            "arguments": json.dumps({"path": "/work/src/file.py"})}})
    assert json.loads(result)["code"] == "APPROVAL_DENIED"


def test_current_matching_lease_preserves_authorised_read(scope, monkeypatch):
    from core.runtime import db_agent_lease, db_agent_mandate, db_agent_runtime

    _, _, assignment, mandate, _ = scope
    monkeypatch.setattr(gate, "open_assignment_for_agent", lambda agent_id: assignment)
    monkeypatch.setattr(db_agent_mandate, "get", lambda **kwargs: mandate)
    monkeypatch.setattr(db_agent_lease, "current_lease", lambda: {"assignment_id": "asg", "current": True})
    monkeypatch.setattr(db_agent_runtime, "get_agent_run", lambda run_id: {
        "run_id": run_id, "agent_id": "agent", "assignment_id": "asg"})
    result = gate.gate(agent={"agent_id": "agent", "owner_user_id": "owner"}, run_id="run",
                       tc={"id": "call", "function": {"name": "read_file",
                            "arguments": json.dumps({"path": "/work/src/file.py"})}})
    assert result is None


@pytest.mark.parametrize("run", [
    None,
    {"run_id": "run", "agent_id": "other", "assignment_id": "asg"},
    {"run_id": "run", "agent_id": "agent", "assignment_id": "other"},
])
def test_fenced_worker_cannot_use_an_unbound_run(scope, monkeypatch, run):
    from core.runtime import db_agent_lease, db_agent_mandate, db_agent_runtime

    _, _, assignment, mandate, _ = scope
    monkeypatch.setattr(gate, "open_assignment_for_agent", lambda agent_id: assignment)
    monkeypatch.setattr(db_agent_mandate, "get", lambda **kwargs: mandate)
    monkeypatch.setattr(db_agent_lease, "current_lease", lambda: {"assignment_id": "asg", "current": True})
    monkeypatch.setattr(db_agent_runtime, "get_agent_run", lambda run_id: run)
    result = gate.gate(agent={"agent_id": "agent", "owner_user_id": "owner"}, run_id="run",
                       tc={"id": "call", "function": {"name": "read_file",
                            "arguments": json.dumps({"path": "/work/src/file.py"})}})
    assert json.loads(result)["code"] == "APPROVAL_DENIED"


def test_fenced_worker_denies_when_run_lookup_fails(scope, monkeypatch):
    from core.runtime import db_agent_lease, db_agent_runtime

    _, _, assignment, _, _ = scope
    monkeypatch.setattr(gate, "open_assignment_for_agent", lambda agent_id: assignment)
    monkeypatch.setattr(db_agent_lease, "current_lease", lambda: {"assignment_id": "asg", "current": True})

    def unavailable(run_id):
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(db_agent_runtime, "get_agent_run", unavailable)
    result = gate.gate(agent={"agent_id": "agent", "owner_user_id": "owner"}, run_id="run",
                       tc={"id": "call", "function": {"name": "read_file",
                            "arguments": json.dumps({"path": "/work/src/file.py"})}})
    assert json.loads(result)["code"] == "APPROVAL_DENIED"
