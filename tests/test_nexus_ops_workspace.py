"""Tests for Nexus §14 Isolated External Workspace (`nexus_ops_workspace`)."""
from __future__ import annotations

from dataclasses import fields
import subprocess

import pytest

from core.services import mcp_capabilities as gate
from core.services import nexus_operations as registry
from core.services import nexus_ops_workspace as ops

EXPECTED = {
    "workspace.init": ("nexus.workspace.write", True, "implemented"),
    "workspace.info": ("nexus.workspace.read", False, "implemented"),
    "workspace.list": ("nexus.workspace.read", False, "implemented"),
    "workspace.read": ("nexus.workspace.read", False, "implemented"),
    "workspace.write": ("nexus.workspace.write", True, "implemented"),
    "workspace.delete": ("nexus.workspace.write", True, "implemented"),
    "workspace.diff": ("nexus.workspace.read", False, "implemented"),
    "workspace.run": ("nexus.workspace.run", True, "declared"),
    "workspace.snapshot": ("nexus.workspace.write", True, "declared"),
}
IMPLEMENTED = sorted(k for k, (_, _, status) in EXPECTED.items() if status == "implemented")
ALL_CAPS = ["nexus.workspace.read", "nexus.workspace.write", "nexus.workspace.run"]


def mandate(principal: str = "chatgpt", caps=ALL_CAPS, **extra) -> dict:
    return {"principal_id": principal, "capabilities": list(caps), **extra}


@pytest.fixture()
def sandbox(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    (repo / "core" / "services").mkdir(parents=True)
    (repo / "core" / "services" / "sample.py").write_text(
        "def greet(name: str) -> str:\n    return f'hello {name}'\n",
        encoding="utf-8",
    )
    (repo / ".gitignore").write_text(".env\n", encoding="utf-8")
    (repo / ".env").write_text("SECRET_TOKEN=repo-secret\n", encoding="utf-8")
    for cmd in (
        ["init", "-q"],
        ["config", "user.name", "t"],
        ["config", "user.email", "t@example.test"],
        ["add", ".gitignore", "core/services/sample.py"],
        ["commit", "-q", "-m", "init"],
    ):
        subprocess.run(["git", *cmd], cwd=repo, check=True)

    ws_root = tmp_path / "workspaces"
    monkeypatch.setattr(ops, "REPOSITORY_ROOT", repo)
    monkeypatch.setattr(ops, "WORKSPACES_ROOT", ws_root)
    return repo, ws_root


def call(op: str, params: dict | None = None, who: dict | None = None):
    return ops.OPERATIONS[op].load(who or mandate(), params or {})


# ── registry and contract wiring ─────────────────────────────────────────
def test_operations_registered_in_shared_registry_and_gate() -> None:
    assert set(ops.OPERATIONS) == set(EXPECTED)
    required = {f.name for f in fields(ops.Operation)}
    for operation_id, (capability, mutation, status) in EXPECTED.items():
        assert operation_id in registry.OPERATIONS
        assert operation_id in gate.OPERATION_CAPABILITIES
        op = registry.OPERATIONS[operation_id]
        assert op.id == operation_id
        assert op.domain == "workspace"
        assert op.capability == capability
        assert op.mutation is mutation
        assert op.status == status
        assert gate.required_for_operation(operation_id) == (capability, mutation)
        assert required <= set(vars(op))
        assert "load" not in op.public()
        if status == "implemented":
            assert op.load is not None
        else:
            assert op.load is None


def test_declared_workspace_ops_return_not_implemented_through_gateway() -> None:
    owner = {"principal_id": "test-owner", "capabilities": ["*"]}
    for op_id in ("workspace.run", "workspace.snapshot"):
        out = registry.act(owner, "owner", "test-owner", op_id, {})
        assert out["status"] == "error" and out["code"] == "NOT_IMPLEMENTED"


# ── fail-closed principal & missing workspace ────────────────────────────
@pytest.mark.parametrize("operation_id", IMPLEMENTED)
def test_unknown_invalid_or_unauthorised_principal_is_refused(sandbox, operation_id: str) -> None:
    with pytest.raises(ops.OperationRefused):
        call(operation_id, {"path": "a.txt", "content": "x"}, {"capabilities": ALL_CAPS})
    with pytest.raises(ops.OperationRefused):
        call(operation_id, {"path": "a.txt", "content": "x"}, mandate(principal="../evil"))
    with pytest.raises(ops.OperationRefused):
        call(operation_id, {"path": "a.txt", "content": "x"}, mandate(principal="a/b"))
    with pytest.raises(ops.OperationRefused, match="active"):
        call(operation_id, {"path": "a.txt", "content": "x"}, mandate(state="revoked"))
    with pytest.raises(ops.OperationRefused, match="lacks"):
        call(operation_id, {"path": "a.txt", "content": "x"}, mandate(caps=["nexus.unrelated"]))


@pytest.mark.parametrize(
    "operation_id,params",
    [
        ("workspace.info", {}),
        ("workspace.list", {}),
        ("workspace.read", {"path": "notes.md"}),
        ("workspace.write", {"path": "notes.md", "content": "hi"}),
        ("workspace.delete", {"path": "notes.md"}),
        ("workspace.diff", {"path": "notes.md", "target_repo_path": "core/services/sample.py"}),
    ],
)
def test_missing_workspace_fails_closed_never_empty_success(sandbox, operation_id: str, params: dict) -> None:
    with pytest.raises(ops.OperationRefused) as info:
        call(operation_id, params, mandate("unprovisioned"))
    assert info.value.code == "NOT_FOUND"


# ── isolation between principals ─────────────────────────────────────────
def test_principal_isolation_prevents_cross_reads_writes_and_deletes(sandbox) -> None:
    alice = mandate("principal-a")
    bob = mandate("principal-b")
    call("workspace.init", {}, alice)
    call("workspace.init", {}, bob)

    call("workspace.write", {"path": "reports/secret.md", "content": "alice-only-data"}, alice)
    call("workspace.write", {"path": "reports/bob.md", "content": "bob-only-data"}, bob)

    bob_files = [f["path"] for f in call("workspace.list", {}, bob)["files"]]
    assert bob_files == ["reports/bob.md"]

    with pytest.raises(ops.OperationRefused) as info:
        call("workspace.read", {"path": "reports/secret.md"}, bob)
    assert info.value.code == "NOT_FOUND"

    with pytest.raises(ops.OperationRefused) as info:
        call("workspace.read", {"path": "../principal-a/files/reports/secret.md"}, bob)
    assert info.value.code == "INVALID_PATH"

    with pytest.raises(ops.OperationRefused) as info:
        call("workspace.delete", {"path": "reports/secret.md"}, bob)
    assert info.value.code == "NOT_FOUND"

    # Alice's file must remain intact.
    assert call("workspace.read", {"path": "reports/secret.md"}, alice)["content"] == "alice-only-data"


def test_meta_json_cannot_be_read_or_overwritten_from_workspace(sandbox) -> None:
    call("workspace.init")
    with pytest.raises(ops.OperationRefused) as info:
        call("workspace.read", {"path": "../meta.json"})
    assert info.value.code == "INVALID_PATH"
    with pytest.raises(ops.OperationRefused) as info:
        call("workspace.write", {"path": "../meta.json", "content": "{}"})
    assert info.value.code == "INVALID_PATH"


# ── path escapes, symlinks & credential paths ────────────────────────────
@pytest.mark.parametrize(
    "bad_path",
    [
        "",
        "   ",
        "..",
        "../outside.txt",
        "a/../../outside.txt",
        "a/./b.txt",
        "a//b.txt",
        "/etc/passwd",
        "/tmp/escape.txt",
        "dir\\file.txt",
        "bad\x00name.txt",
        ".env",
        "sub/.env.local",
        "certs/private.key",
        "certs/cert.pem",
        ".git/config",
        "state/runtime.json",
    ],
)
def test_path_escapes_and_forbidden_paths_are_rejected(sandbox, bad_path: str) -> None:
    call("workspace.init")
    with pytest.raises(ops.OperationRefused) as write_info:
        call("workspace.write", {"path": bad_path, "content": "nope"})
    assert write_info.value.code == "INVALID_PATH"
    with pytest.raises(ops.OperationRefused) as read_info:
        call("workspace.read", {"path": bad_path})
    assert read_info.value.code == "INVALID_PATH"
    with pytest.raises(ops.OperationRefused) as del_info:
        call("workspace.delete", {"path": bad_path})
    assert del_info.value.code == "INVALID_PATH"


def test_symlinks_escaping_root_are_rejected_for_read_write_delete_and_list(sandbox, tmp_path) -> None:
    _, ws_root = sandbox
    alice = mandate("principal-a")
    bob = mandate("principal-b")
    call("workspace.init", {}, alice)
    call("workspace.init", {}, bob)
    call("workspace.write", {"path": "bob_secret.txt", "content": "top-secret"}, bob)

    outside_file = tmp_path / "outside.txt"
    outside_file.write_text("host-secret", encoding="utf-8")
    outside_dir = tmp_path / "outside_dir"
    outside_dir.mkdir()

    alice_files = ws_root / "principal-a" / "files"
    (alice_files / "escape_host.txt").symlink_to(outside_file)
    (alice_files / "escape_bob.txt").symlink_to(ws_root / "principal-b" / "files" / "bob_secret.txt")
    (alice_files / "escape_dir").symlink_to(outside_dir)
    (alice_files / "dangling.txt").symlink_to(outside_dir / "created_via_link.txt")

    # List must never expose symlinked files or directories.
    assert call("workspace.list", {}, alice)["files"] == []

    # Reading symlinks fails closed.
    for name in ("escape_host.txt", "escape_bob.txt", "escape_dir/x.txt"):
        with pytest.raises(ops.OperationRefused) as info:
            call("workspace.read", {"path": name}, alice)
        assert info.value.code == "INVALID_PATH"

    # Writing through symlink directory or dangling symlink fails closed and writes nothing outside.
    for name in ("escape_dir/pwn.txt", "dangling.txt", "escape_host.txt"):
        with pytest.raises(ops.OperationRefused) as info:
            call("workspace.write", {"path": name, "content": "pwned"}, alice)
        assert info.value.code == "INVALID_PATH"
    assert not (outside_dir / "pwn.txt").exists()
    assert not (outside_dir / "created_via_link.txt").exists()
    assert outside_file.read_text(encoding="utf-8") == "host-secret"

    # Deleting a symlink fails closed.
    with pytest.raises(ops.OperationRefused) as info:
        call("workspace.delete", {"path": "escape_host.txt"}, alice)
    assert info.value.code == "INVALID_PATH"


# ── valid lifecycle: init, write, read, list, info, delete, diff ─────────
def test_valid_write_read_list_info_and_delete_lifecycle(sandbox) -> None:
    init1 = call("workspace.init")
    assert init1["created"] is True
    assert init1["principal_id"] == "chatgpt"
    assert len(init1["base_revision"]) == 40

    # Idempotent init preserves workspace.
    init2 = call("workspace.init")
    assert init2["created"] is False
    assert init2["created_at"] == init1["created_at"]

    # Create a reproducer / test file.
    w1 = call("workspace.write", {"path": "repros/test_case.py", "content": "line1\nline2\n", "mode": "create"})
    assert w1["created"] is True and w1["path"] == "repros/test_case.py" and len(w1["sha256"]) == 64

    # `create` mode refuses overwriting an existing file.
    with pytest.raises(ops.OperationRefused) as info:
        call("workspace.write", {"path": "repros/test_case.py", "content": "dup", "mode": "create"})
    assert info.value.code == "ALREADY_EXISTS"

    # `append` mode extends the file.
    w2 = call("workspace.write", {"path": "repros/test_case.py", "content": "line3\n", "mode": "append"})
    assert w2["created"] is False

    # Read with line range.
    r1 = call("workspace.read", {"path": "repros/test_case.py", "start": 2, "end": 3})
    assert r1["content"] == "line2\nline3"
    assert r1["total_lines"] == 3 and r1["start"] == 2 and r1["end"] == 3

    # List and info reflect live state.
    listed = call("workspace.list", {"prefix": "repros"})
    assert listed["count"] == 1 and listed["files"][0]["path"] == "repros/test_case.py"
    info_res = call("workspace.info")
    assert info_res["file_count"] == 1 and info_res["total_bytes"] == w2["bytes"]

    # Delete removes file and prunes empty parent directory.
    deleted = call("workspace.delete", {"path": "repros/test_case.py"})
    assert deleted == {"path": "repros/test_case.py", "deleted": True}
    assert call("workspace.list")["files"] == []
    with pytest.raises(ops.OperationRefused) as info:
        call("workspace.read", {"path": "repros/test_case.py"})
    assert info.value.code == "NOT_FOUND"


def test_read_redacts_secrets_and_never_leaks_host_paths(sandbox) -> None:
    call("workspace.init")
    call("workspace.write", {"path": "report.txt", "content": "ok\nOPENAI_API_KEY=sk-secret-value\n"})
    read_out = call("workspace.read", {"path": "report.txt"})
    assert "sk-secret-value" not in read_out["content"]
    assert read_out["path"] == "report.txt"
    assert not str(read_out["path"]).startswith("/")


def test_workspace_diff_produces_revision_bound_patch_without_mutating_repo(sandbox) -> None:
    repo, _ = sandbox
    original_repo_text = (repo / "core" / "services" / "sample.py").read_text(encoding="utf-8")

    call("workspace.init")
    call(
        "workspace.write",
        {
            "path": "proposals/sample.py",
            "content": "def greet(name: str) -> str:\n    return f'hi {name}'\n",
        },
    )
    diff = call(
        "workspace.diff",
        {"path": "proposals/sample.py", "target_repo_path": "core/services/sample.py"},
    )
    assert diff["changed"] is True
    assert "--- a/core/services/sample.py" in diff["diff"]
    assert "+++ b/core/services/sample.py" in diff["diff"]
    assert "-    return f'hello {name}'" in diff["diff"]
    assert "+    return f'hi {name}'" in diff["diff"]
    assert len(diff["revision"]) == 40
    assert diff["dirty"] is False
    # Authoritative repository was not modified.
    assert (repo / "core" / "services" / "sample.py").read_text(encoding="utf-8") == original_repo_text

    # Credential files and traversal targets in repository are refused.
    for bad_repo_path in (".env", "../outside.py", "/etc/passwd"):
        with pytest.raises(ops.OperationRefused) as info:
            call("workspace.diff", {"path": "proposals/sample.py", "target_repo_path": bad_repo_path})
        assert info.value.code == "INVALID_PATH"


def test_quotas_are_enforced(sandbox, monkeypatch) -> None:
    monkeypatch.setattr(ops, "MAX_FILE_BYTES", 32)
    monkeypatch.setattr(ops, "MAX_WORKSPACE_BYTES", 48)
    monkeypatch.setattr(ops, "MAX_FILES", 2)
    call("workspace.init")

    with pytest.raises(ops.OperationRefused) as info:
        call("workspace.write", {"path": "big.txt", "content": "x" * 33})
    assert info.value.code == "LIMIT_EXCEEDED"

    call("workspace.write", {"path": "f1.txt", "content": "a" * 24})
    call("workspace.write", {"path": "f2.txt", "content": "b" * 24})

    with pytest.raises(ops.OperationRefused) as info:
        call("workspace.write", {"path": "f3.txt", "content": "c"})
    assert info.value.code == "LIMIT_EXCEEDED"


def test_gateway_dispatch_and_wrong_gate_enforcement(sandbox) -> None:
    owner = {"principal_id": "test-owner", "capabilities": ["*"]}
    # Calling mutation through read must be refused with WRONG_GATE.
    wrong = registry.read(owner, "owner", "test-owner", "workspace.init", {})
    assert wrong["status"] == "error" and wrong["code"] == "WRONG_GATE"

    # Full round-trip via gateway act + read.
    init_res = registry.act(owner, "owner", "test-owner", "workspace.init", {})
    assert init_res["status"] == "ok" and init_res["result"]["created"] is True

    write_res = registry.act(
        owner,
        "owner",
        "test-owner",
        "workspace.write",
        {"path": "notes/check.md", "content": "verified through gateway\n"},
    )
    assert write_res["status"] == "ok" and write_res["result"]["created"] is True

    read_res = registry.read(owner, "owner", "test-owner", "workspace.read", {"path": "notes/check.md"})
    assert read_res["status"] == "ok"
    assert read_res["result"]["content"] == "verified through gateway"
