from __future__ import annotations

from dataclasses import fields
import subprocess
from types import SimpleNamespace

import pytest

from core.services import mcp_capabilities
from core.services import nexus_ops_repo as ops


EXPECTED_IDS = {
    "repo.tree",
    "repo.search",
    "repo.read",
    "git.log",
    "git.diff",
    "runtime.status",
    "runtime.cost",
    "runtime.providers",
    "session.list",
    "run.list",
}


def test_operations_publish_complete_contracts() -> None:
    assert set(ops.OPERATIONS) == EXPECTED_IDS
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


def test_operation_capabilities_match_authoritative_map() -> None:
    for operation_id, operation in ops.OPERATIONS.items():
        capability, mutation = mcp_capabilities.OPERATION_CAPABILITIES[operation_id]
        assert operation.capability == capability
        assert operation.mutation is mutation


@pytest.mark.parametrize(
    ("unsafe", "secret"),
    [
        ("OPENAI_API_KEY=sk-fake-token-value", "sk-fake-token-value"),
        ("Authorization: Bearer fake-bearer-value", "fake-bearer-value"),
        ("token=generic-token-value", "generic-token-value"),
        # Fixtures, not credentials: each value exists so the test can prove the
        # redaction removes it. Marked for detect-secrets.
        ("endpoint=https://alice:password@example.test/private", "alice:password"),  # pragma: allowlist secret
        ("owner=alice@example.test", "alice@example.test"),
        ("host=192.0.2.42", "192.0.2.42"),
        (
            "-----BEGIN PRIVATE KEY-----\nprivate-key-payload\n-----END PRIVATE KEY-----",  # pragma: allowlist secret
            "private-key-payload",
        ),
    ],
)
def test_repo_read_redacts_credentials_and_personal_data(
    tmp_path, monkeypatch, unsafe: str, secret: str
) -> None:
    monkeypatch.setattr(ops, "REPOSITORY_ROOT", tmp_path)
    (tmp_path / "safe.txt").write_text(f"public line\n{unsafe}\n", encoding="utf-8")

    result = ops.OPERATIONS["repo.read"].load(None, {"path": "safe.txt"})

    assert secret not in result["content"]
    assert "[redacted]" in result["content"]


def test_repo_read_rejects_path_traversal(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(ops, "REPOSITORY_ROOT", tmp_path)

    with pytest.raises(ValueError, match="outside authorised repository"):
        ops.OPERATIONS["repo.read"].load(None, {"path": "../../etc/passwd"})


@pytest.mark.parametrize(
    "path", [".env", ".env.local", ".envrc", "private.key", "private.pem"]
)
def test_repo_read_rejects_credential_files_inside_repository(
    tmp_path, monkeypatch, path: str
) -> None:
    monkeypatch.setattr(ops, "REPOSITORY_ROOT", tmp_path)
    (tmp_path / path).write_text("not-returned", encoding="utf-8")

    with pytest.raises(ValueError, match="refused repository path"):
        ops.OPERATIONS["repo.read"].load(None, {"path": path})


def test_repo_search_rejects_an_invalid_regex(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(ops, "REPOSITORY_ROOT", tmp_path)
    (tmp_path / "safe.txt").write_text("content", encoding="utf-8")

    with pytest.raises(ValueError, match="repository search failed"):
        ops.OPERATIONS["repo.search"].load(None, {"query": "["})


def test_repo_search_caps_results_at_two_hundred_lines(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(ops, "REPOSITORY_ROOT", tmp_path)
    (tmp_path / "many.txt").write_text("\n".join(["needle"] * 250), encoding="utf-8")

    result = ops.OPERATIONS["repo.search"].load(None, {"query": "needle"})

    assert len(result["matches"]) == 200
    assert result["truncated"] is True


def test_git_history_and_removed_diff_lines_are_redacted(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(ops, "REPOSITORY_ROOT", tmp_path)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(
        ["git", "config", "user.name", "Nexus Test"], cwd=tmp_path, check=True
    )
    subprocess.run(
        ["git", "config", "user.email", "nexus@example.test"],
        cwd=tmp_path,
        check=True,
    )
    tracked = tmp_path / "tracked.txt"
    tracked.write_text("token=git-diff-secret\n", encoding="utf-8")
    subprocess.run(["git", "add", "tracked.txt"], cwd=tmp_path, check=True)
    subprocess.run(
        ["git", "commit", "-q", "-m", "contains sk-history-secret"],
        cwd=tmp_path,
        check=True,
    )
    tracked.write_text("public\n", encoding="utf-8")

    history = ops.OPERATIONS["git.log"].load(None, {"limit": 1})
    diff = ops.OPERATIONS["git.diff"].load(None, {})

    assert "sk-history-secret" not in "\n".join(history["commits"])
    assert "git-diff-secret" not in diff["diff"]
    assert "[redacted]" in "\n".join(history["commits"])
    assert "[redacted]" in diff["diff"]


def test_runtime_operations_delegate_to_existing_areas(monkeypatch) -> None:
    expected_areas = {
        "runtime.status": "infrastructure",
        "runtime.cost": "cost",
        "runtime.providers": "providers",
        "session.list": "autonomy",
        "run.list": "runs",
    }
    seen: list[str] = []

    for operation_id, area_name in expected_areas.items():
        monkeypatch.setitem(
            ops.AREAS,
            area_name,
            SimpleNamespace(
                load=lambda name=area_name: seen.append(name) or {"area": name}
            ),
        )
        assert ops.OPERATIONS[operation_id].load(None, {}) == {"area": area_name}

    assert seen == list(expected_areas.values())


def test_artifact_list_is_no_longer_a_declared_contract() -> None:
    """`artifact.list` moved to `nexus_ops_artifacts` on 3/12-2026.

    It was declared here because the Central gateway has no assignment-scoped
    artifact projection. The durable agent-artifact store IS that source, so the
    operation now has a handler — in another module. What this file must prove
    is that it no longer publishes a handler-less duplicate.
    """
    assert "artifact.list" not in ops.OPERATIONS
