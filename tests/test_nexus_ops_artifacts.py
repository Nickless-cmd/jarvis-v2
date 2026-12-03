"""Tests for the agent-pool and artifact reads (§7 and §12 of the contract).

What these prove, and why each one matters:

- the three operations publish a complete contract and match the gate;
- a file body is never handed out — `assignment.json` carries an agent's prompt
  and `final.txt` its unfiltered output, and neither may leave through here;
- a missing artifact is REPORTED with a reason rather than returned empty,
  because §12 requires missing/deleted/unavailable artifacts to be explicit;
- the store root is the durable artifact directory, not the worktree archive
  that was measured gone on 22/11-2026 while 30 commands still named it.
"""

from __future__ import annotations

import json
from dataclasses import fields
from pathlib import Path

import pytest

from core.services import mcp_capabilities
from core.services import nexus_ops_artifacts as ops


def test_operations_publish_complete_contracts() -> None:
    assert set(ops.OPERATIONS) == {"artifact.list", "assignment.list", "assignment.read"}
    required = {field.name for field in fields(ops.Operation)}
    for operation_id, operation in ops.OPERATIONS.items():
        assert operation.id == operation_id
        assert required <= set(vars(operation))
        assert operation.version
        assert operation.domain
        assert operation.summary
        assert operation.object_boundary
        assert operation.service
        assert operation.evidence
        assert operation.load is not None


def test_operation_capabilities_match_authoritative_map() -> None:
    for operation_id, operation in ops.OPERATIONS.items():
        capability, mutation = mcp_capabilities.OPERATION_CAPABILITIES[operation_id]
        assert operation.capability == capability
        assert operation.mutation is mutation


def test_no_operation_is_a_mutation() -> None:
    """§7: the agent-pool access is read-only. A write here would be a bug."""
    for operation in ops.OPERATIONS.values():
        assert operation.mutation is False
        assert operation.approval == "none"


def _run(tmp_path: Path, agent: str, run: str, result: dict | None = None) -> Path:
    run_dir = tmp_path / agent / run
    run_dir.mkdir(parents=True)
    if result is not None:
        (run_dir / "result.json").write_text(json.dumps(result), encoding="utf-8")
    return run_dir


@pytest.fixture()
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(ops, "_ARTIFACT_ROOT", tmp_path)
    return tmp_path


def test_assignment_list_reports_terminal_state(store) -> None:
    _run(store, "agent-a", "run-1", {
        "assignment_id": "asg-1", "agent_id": "agent-a", "run_id": "run-1",
        "status": "completed", "error_code": "", "error_phase": "",
        "has_final_text": True, "worktree": "/secret/path/should/not/appear",
    })

    out = ops._assignment_list(None, {"limit": 5})

    assert out["status"] == "ok" and out["count"] == 1
    row = out["assignments"][0]
    assert row["status"] == "completed"
    assert row["found"] is True
    # `worktree` can name a host path; it is deliberately not lifted out.
    assert "worktree" not in row


def test_assignment_list_reports_a_missing_result_explicitly(store) -> None:
    """§12: missing artifacts are reported, not silently absent."""
    _run(store, "agent-a", "run-noresult")

    out = ops._assignment_list(None, {"limit": 5})

    row = out["assignments"][0]
    assert row["found"] is False
    assert "not present" in row["reason"]


def test_assignment_read_never_marks_prompt_or_output_readable(store) -> None:
    """The prompt and the agent's free-text output are described, not exposed."""
    run_dir = _run(store, "agent-a", "run-1", {"status": "completed"})
    (run_dir / "assignment.json").write_text('{"prompt": "secret"}', encoding="utf-8")
    (run_dir / "final.txt").write_text("agent output", encoding="utf-8")
    (run_dir / "diff.patch").write_text("diff", encoding="utf-8")

    out = ops._assignment_read(None, {"run_id": "run-1"})

    by_name = {item["name"]: item for item in out["artifacts"]}
    assert by_name["assignment.json"]["readable"] is False
    assert by_name["final.txt"]["readable"] is False
    assert by_name["diff.patch"]["readable"] is True
    # Nothing in the response carries the file bodies themselves.
    assert "secret" not in json.dumps(out)
    assert "agent output" not in json.dumps(out)


def test_assignment_read_requires_a_run_id(store) -> None:
    out = ops._assignment_read(None, {})
    assert out["status"] == "error"
    assert "run_id is required" in out["reason"]


def test_assignment_read_reports_an_unknown_run(store) -> None:
    _run(store, "agent-a", "run-1", {"status": "completed"})

    out = ops._assignment_read(None, {"run_id": "run-does-not-exist"})

    assert out["status"] == "error"
    assert out["found"] is False
    assert "no run" in out["reason"]


def test_artifact_list_can_be_narrowed_to_one_run(store) -> None:
    first = _run(store, "agent-a", "run-1", {"status": "completed"})
    (first / "diff.patch").write_text("d", encoding="utf-8")
    second = _run(store, "agent-b", "run-2", {"status": "failed"})
    (second / "diff.patch").write_text("d", encoding="utf-8")

    out = ops._artifact_list(None, {"run_id": "run-2"})

    # run-2 holds two files (result.json + diff.patch); the point of this test is
    # that nothing from run-1 leaks through, not the exact file count.
    assert out["count"] == 2
    assert {item["run_id"] for item in out["artifacts"]} == {"run-2"}
    assert {item["agent_id"] for item in out["artifacts"]} == {"agent-b"}


def test_artifact_list_caps_rows(store) -> None:
    run_dir = _run(store, "agent-a", "run-1", {"status": "completed"})
    for index in range(10):
        (run_dir / f"f{index}.txt").write_text("x", encoding="utf-8")

    out = ops._artifact_list(None, {"limit": 3})

    assert out["count"] == 3


def test_a_missing_store_root_is_an_empty_list_not_a_crash(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(ops, "_ARTIFACT_ROOT", tmp_path / "does-not-exist")

    out = ops._artifact_list(None, {})

    assert out["status"] == "ok"
    assert out["count"] == 0


def test_a_corrupt_result_file_is_reported_not_swallowed(store) -> None:
    run_dir = _run(store, "agent-a", "run-1")
    (run_dir / "result.json").write_text("{not json", encoding="utf-8")

    out = ops._assignment_read(None, {"run_id": "run-1"})

    assert out["status"] == "ok"
    assert out["found"] is False
    assert "could not be read" in out["reason"]
