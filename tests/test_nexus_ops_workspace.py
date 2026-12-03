"""Tests for isolated Nexus workspace operations (§14 Isoleret ChatGPT Workspace).

Covers:
1. Complete contract fields (all 14 Operation fields, public(), honest declared status).
2. Static hygiene (no importlib, getattr, eval/exec, or shell strings).
3. Hard path isolation: rejects `../`, absolute paths, backslashes, NUL bytes,
   symlinks (file, directory, dangling), credential filenames, and repo overlap.
4. Fail-closed capability & mandate enforcement (including dedicated `nexus.workspace.run`).
5. Scoped deletion & cross-principal isolation (only own regular files).
6. Real end-to-end workspace lifecycle: create, write (0600 + readback), list,
   read (with secret redaction), delete, sandboxed run (pytest + python -I +
   real bwrap host-invisibility + fail-closed SandboxUnavailable), report, and
   patch_proposal.
"""
from __future__ import annotations

import ast
from dataclasses import fields
import inspect
import json
import os
from pathlib import Path
import stat
from typing import Any

import pytest

from core.services import agent_sandbox as sb
from core.services import mcp_capabilities
from core.services import nexus_ops_workspace as ops
from core.services.nexus_operation_contract import Operation

EXPECTED_IDS = {
    "workspace.create",
    "workspace.list",
    "workspace.read",
    "workspace.write",
    "workspace.delete",
    "workspace.remove",
    "workspace.run",
    "workspace.report",
    "workspace.patch_proposal",
    "workspace.snapshot",
}
# 3/12-2026: `workspace.snapshot` moved from `declared` to `tested` when the redacted
# `git archive` export replaced the raw-object worktree path, so all nine are built.
IMPLEMENTED_IDS = EXPECTED_IDS


def _mandate(principal_id: str, *caps: str, state: str = "active") -> dict[str, Any]:
    return {
        "principal_id": principal_id,
        "role": "external_peer",
        "state": state,
        "capabilities": frozenset(caps),
    }


def _full_mandate(principal_id: str = "external:chatgpt") -> dict[str, Any]:
    return _mandate(
        principal_id,
        ops.CAP_READ,
        ops.CAP_WRITE,
        ops.CAP_RUN,
    )


@pytest.fixture
def isolated_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "nexus_workspaces"
    root.mkdir(mode=0o700)
    monkeypatch.setattr(ops, "WORKSPACES_ROOT", root)
    return root


def _setup_workspace(
    mandate: dict[str, Any], workspace_id: str = "repro-1"
) -> dict[str, Any]:
    return ops.OPERATIONS["workspace.create"].load(
        mandate, {"workspace_id": workspace_id, "purpose": "unit test"}
    )


# ── 1. Contract completeness & static hygiene ────────────────────────────
def test_operations_publish_complete_contracts() -> None:
    assert set(ops.OPERATIONS) == EXPECTED_IDS
    assert set(ops.build_operations()) == EXPECTED_IDS

    expected_fields = {f.name for f in fields(Operation)}
    public_fields = expected_fields - {"load"}

    for op_id, op in ops.OPERATIONS.items():
        assert isinstance(op, Operation)
        assert op.id == op_id
        assert expected_fields <= set(vars(op))
        assert set(op.public()) == public_fields
        assert op.version == "1"
        assert op.domain == "workspace"
        assert op.summary
        assert op.capability.startswith("nexus.workspace.")
        assert isinstance(op.mutation, bool)
        assert op.approval in ("none", "owner")
        assert op.object_boundary
        assert op.service
        assert op.evidence
        assert isinstance(op.input_schema, dict)
        assert isinstance(op.output_schema, dict)
        assert isinstance(op.limits, dict)

        if op_id in IMPLEMENTED_IDS:
            assert op.status == "tested"
            assert callable(op.load)
        else:
            assert op.status == "declared"
            assert op.load is None
            assert op.approval == "owner"

    run_op = ops.OPERATIONS["workspace.run"]
    assert run_op.mutation is True
    assert run_op.capability == "nexus.workspace.run"

    read_only = {op_id for op_id, op in ops.OPERATIONS.items() if not op.mutation}
    assert read_only == {"workspace.list", "workspace.read"}


def test_no_workspace_capability_leaks_to_household_roles() -> None:
    house_caps: set[str] = set()
    for role, caps in mcp_capabilities.ROLE_CAPABILITIES.items():
        if role != "owner":
            house_caps |= set(caps)
    leaked = {op.capability for op in ops.OPERATIONS.values()} & house_caps
    assert not leaked, f"workspace capabilities leaked to household roles: {leaked}"


def test_module_has_no_generic_dispatch_or_shell_strings() -> None:
    source = inspect.getsource(ops)
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name != "importlib", "dynamic import module forbidden"
        elif isinstance(node, ast.ImportFrom):
            assert node.module != "importlib", "dynamic import module forbidden"
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                assert node.func.id not in {"__import__", "getattr", "eval", "exec"}, (
                    f"forbidden dynamic call: {node.func.id}"
                )
            for kw in node.keywords:
                if kw.arg == "shell" and isinstance(kw.value, ast.Constant):
                    assert kw.value.value is not True, "shell=True is forbidden"
    for forbidden_literal in ("/bin/sh", "/usr/bin/bash"):
        assert forbidden_literal not in source, f"shell binary reference found: {forbidden_literal}"


# ── 2. Hard path isolation & escape refusal (MOST IMPORTANT) ─────────────
@pytest.mark.parametrize(
    "bad_path",
    [
        "../outside.txt",
        "../../etc/passwd",
        "tests/../../outside.txt",
        "tests/../../../etc/passwd",
        "/etc/passwd",
        "/tmp/escape.txt",
        r"..\outside.txt",
        r"tests\file.py",
        "C:/Windows/win.ini",
        "tests/foo\x00.py",
        "tests/foo\nbar.py",
        ".git/config",
        "tests/.git/HEAD",
        ".workspace.json",
        ".env",
        ".env.local",
        "tests/secret.key",
        "certs/tls.pem",
    ],
)
def test_path_escape_and_forbidden_paths_rejected_across_operations(
    isolated_root: Path, bad_path: str
) -> None:
    m = _full_mandate()
    _setup_workspace(m)

    with pytest.raises(ops.OperationRefused) as write_exc:
        ops.OPERATIONS["workspace.write"].load(
            m, {"workspace_id": "repro-1", "path": bad_path, "content": "nope"}
        )
    assert write_exc.value.code == "DENIED"

    with pytest.raises(ops.OperationRefused) as read_exc:
        ops.OPERATIONS["workspace.read"].load(
            m, {"workspace_id": "repro-1", "path": bad_path}
        )
    assert read_exc.value.code == "DENIED"

    with pytest.raises(ops.OperationRefused) as del_exc:
        ops.OPERATIONS["workspace.delete"].load(
            m, {"workspace_id": "repro-1", "path": bad_path}
        )
    assert del_exc.value.code == "DENIED"

    with pytest.raises(ops.OperationRefused) as run_exc:
        ops.OPERATIONS["workspace.run"].load(
            m, {"workspace_id": "repro-1", "runner": "python", "target": bad_path}
        )
    assert run_exc.value.code == "DENIED"


def test_absolute_path_even_inside_workspace_is_rejected(isolated_root: Path) -> None:
    m = _full_mandate()
    _setup_workspace(m)
    ops.OPERATIONS["workspace.write"].load(
        m, {"workspace_id": "repro-1", "path": "tests/ok.py", "content": "x = 1\n"}
    )
    ws_dir = ops._workspace_dir("external:chatgpt", "repro-1")
    abs_inside = str(ws_dir / "tests" / "ok.py")

    with pytest.raises(ops.OperationRefused, match="absolute paths") as exc:
        ops.OPERATIONS["workspace.read"].load(
            m, {"workspace_id": "repro-1", "path": abs_inside}
        )
    assert exc.value.code == "DENIED"


def test_symlinks_pointing_outside_workspace_are_rejected_for_all_ops(
    isolated_root: Path, tmp_path: Path
) -> None:
    m = _full_mandate()
    _setup_workspace(m)
    ws_dir = ops._workspace_dir("external:chatgpt", "repro-1")

    outside_dir = tmp_path / "outside_secret_area"
    outside_dir.mkdir()
    outside_file = outside_dir / "secret.txt"
    outside_file.write_text("TOP_SECRET_OUTSIDE_CONTENT\n", encoding="utf-8")
    outside_script = outside_dir / "escape.py"
    outside_script.write_text("print('escaped')\n", encoding="utf-8")
    dangling_target = outside_dir / "must_never_be_created.txt"

    # Plant three symlink attacks inside the workspace directory:
    # 1. File symlink pointing outside
    (ws_dir / "tests" / "link_secret.txt").symlink_to(outside_file)
    # 2. Directory symlink pointing outside
    (ws_dir / "tests" / "link_dir").symlink_to(outside_dir)
    # 3. Dangling file symlink pointing outside (classic write-escape vector)
    (ws_dir / "tests" / "dangling.txt").symlink_to(dangling_target)
    # 4. File symlink to an outside .py script
    (ws_dir / "tests" / "link_script.py").symlink_to(outside_script)

    # Read via file symlink and directory symlink must be refused.
    for target in ("tests/link_secret.txt", "tests/link_dir/secret.txt"):
        with pytest.raises(ops.OperationRefused, match="symlinks") as exc:
            ops.OPERATIONS["workspace.read"].load(
                m, {"workspace_id": "repro-1", "path": target}
            )
        assert exc.value.code == "DENIED"

    # Write via file symlink, directory symlink, or dangling symlink must be refused
    # AND must never modify or create the outside target.
    for target in ("tests/link_secret.txt", "tests/link_dir/pwn.txt", "tests/dangling.txt"):
        with pytest.raises(ops.OperationRefused, match="symlinks") as exc:
            ops.OPERATIONS["workspace.write"].load(
                m, {"workspace_id": "repro-1", "path": target, "content": "overwritten"}
            )
        assert exc.value.code == "DENIED"
    assert outside_file.read_text(encoding="utf-8") == "TOP_SECRET_OUTSIDE_CONTENT\n"
    assert not (outside_dir / "pwn.txt").exists()
    assert not dangling_target.exists()

    # Delete via symlink must be refused AND must never delete outside files.
    for target in ("tests/link_secret.txt", "tests/link_dir/secret.txt"):
        with pytest.raises(ops.OperationRefused, match="symlinks") as exc:
            ops.OPERATIONS["workspace.delete"].load(
                m, {"workspace_id": "repro-1", "path": target}
            )
        assert exc.value.code == "DENIED"
    assert outside_file.exists()

    # Run via symlink must be refused.
    for target in ("tests/link_script.py", "tests/link_dir/escape.py"):
        with pytest.raises(ops.OperationRefused, match="symlinks") as exc:
            ops.OPERATIONS["workspace.run"].load(
                m, {"workspace_id": "repro-1", "runner": "python", "target": target}
            )
        assert exc.value.code == "DENIED"

    # List must silently exclude symlinks and never traverse into linked dirs.
    listed = ops.OPERATIONS["workspace.list"].load(
        m, {"workspace_id": "repro-1", "path": "tests", "depth": 4}
    )
    listed_paths = {e["path"] for e in listed["entries"]}
    assert "tests/link_secret.txt" not in listed_paths
    assert "tests/link_dir" not in listed_paths
    assert "tests/link_dir/secret.txt" not in listed_paths
    assert "tests/dangling.txt" not in listed_paths


def test_workspace_root_overlapping_repository_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ops, "WORKSPACES_ROOT", ops.REPOSITORY_ROOT / "core")
    m = _full_mandate()
    with pytest.raises(ops.OperationRefused, match="overlap") as exc:
        ops.OPERATIONS["workspace.list"].load(m, {})
    assert exc.value.code == "DENIED"


def test_workspace_id_traversal_is_rejected(isolated_root: Path) -> None:
    m = _full_mandate()
    for bad_id in ("../escape", "a/b", ".hidden", "UPPER", "has space", "a..b"):
        with pytest.raises(ops.OperationRefused):
            ops.OPERATIONS["workspace.create"].load(m, {"workspace_id": bad_id})


# ── 3. Capability & mandate enforcement ──────────────────────────────────
@pytest.mark.parametrize("op_id", sorted(IMPLEMENTED_IDS))
def test_missing_or_inactive_mandate_is_refused(isolated_root: Path, op_id: str) -> None:
    for bad_mandate in (
        None,
        {},
        _mandate("external:chatgpt", ops.CAP_READ, ops.CAP_WRITE, ops.CAP_RUN, state="revoked"),
        _mandate("external:chatgpt", ops.CAP_READ, ops.CAP_WRITE, ops.CAP_RUN, state="suspended"),
        _mandate("", ops.CAP_READ, ops.CAP_WRITE, ops.CAP_RUN),
    ):
        with pytest.raises(ops.OperationRefused) as exc:
            ops.OPERATIONS[op_id].load(bad_mandate, {"workspace_id": "repro-1"})
        assert exc.value.code == "DENIED"


def test_principal_without_required_capability_is_refused(isolated_root: Path) -> None:
    full = _full_mandate()
    _setup_workspace(full)
    ops.OPERATIONS["workspace.write"].load(
        full, {"workspace_id": "repro-1", "path": "tests/t.py", "content": "print('hi')\n"}
    )

    read_only = _mandate("external:chatgpt", ops.CAP_READ)
    write_no_run = _mandate("external:chatgpt", ops.CAP_READ, ops.CAP_WRITE)
    write_only = _mandate("external:chatgpt", ops.CAP_WRITE)
    no_caps = _mandate("external:chatgpt")

    # No capabilities -> refused everywhere.
    for op_id in IMPLEMENTED_IDS:
        with pytest.raises(ops.OperationRefused) as exc:
            ops.OPERATIONS[op_id].load(no_caps, {"workspace_id": "repro-1"})
        assert exc.value.code == "DENIED"

    # Read-only cannot create, write, delete, report, patch_proposal, or run.
    for op_id, params in (
        ("workspace.create", {"workspace_id": "repro-2"}),
        ("workspace.write", {"workspace_id": "repro-1", "path": "tests/x.py", "content": "a"}),
        ("workspace.delete", {"workspace_id": "repro-1", "path": "tests/t.py"}),
        ("workspace.report", {"workspace_id": "repro-1", "title": "t", "body": "b"}),
        (
            "workspace.patch_proposal",
            {"workspace_id": "repro-1", "title": "t", "summary": "s", "base_revision": "HEAD", "diff": "+x"},
        ),
        ("workspace.run", {"workspace_id": "repro-1", "runner": "python", "target": "tests/t.py"}),
    ):
        with pytest.raises(ops.OperationRefused, match="missing capability") as exc:
            ops.OPERATIONS[op_id].load(read_only, params)
        assert exc.value.code == "DENIED"

    # Write + read WITHOUT nexus.workspace.run must still be refused on workspace.run.
    with pytest.raises(ops.OperationRefused, match="nexus.workspace.run") as exc:
        ops.OPERATIONS["workspace.run"].load(
            write_no_run, {"workspace_id": "repro-1", "runner": "python", "target": "tests/t.py"}
        )
    assert exc.value.code == "DENIED"

    # Write-only without read cannot list or read.
    for op_id, params in (
        ("workspace.list", {"workspace_id": "repro-1"}),
        ("workspace.read", {"workspace_id": "repro-1", "path": "tests/t.py"}),
    ):
        with pytest.raises(ops.OperationRefused, match="nexus.workspace.read") as exc:
            ops.OPERATIONS[op_id].load(write_only, params)
        assert exc.value.code == "DENIED"


# ── 4. Scoped deletion & cross-principal isolation ───────────────────────
def test_delete_and_access_are_strictly_scoped_to_own_principal_files(
    isolated_root: Path,
) -> None:
    alice = _full_mandate("external:alice")
    bob = _full_mandate("external:bob")

    # Both create a workspace with the SAME workspace_id and file path.
    _setup_workspace(alice, "shared-name")
    _setup_workspace(bob, "shared-name")

    ops.OPERATIONS["workspace.write"].load(
        alice, {"workspace_id": "shared-name", "path": "repros/note.txt", "content": "alice data"}
    )
    ops.OPERATIONS["workspace.write"].load(
        bob, {"workspace_id": "shared-name", "path": "repros/note.txt", "content": "bob data"}
    )
    ops.OPERATIONS["workspace.write"].load(
        bob, {"workspace_id": "shared-name", "path": "repros/bob_only.txt", "content": "bob secret"}
    )

    # Alice deletes her own note.txt — Bob's note.txt must remain untouched.
    deleted = ops.OPERATIONS["workspace.delete"].load(
        alice, {"workspace_id": "shared-name", "path": "repros/note.txt"}
    )
    assert deleted == {"workspace_id": "shared-name", "path": "repros/note.txt", "deleted": True}

    bob_read = ops.OPERATIONS["workspace.read"].load(
        bob, {"workspace_id": "shared-name", "path": "repros/note.txt"}
    )
    assert bob_read["content"] == "bob data"

    # Alice cannot read or delete Bob's bob_only.txt.
    with pytest.raises(ops.OperationRefused) as read_exc:
        ops.OPERATIONS["workspace.read"].load(
            alice, {"workspace_id": "shared-name", "path": "repros/bob_only.txt"}
        )
    assert read_exc.value.code == "NOT_FOUND"

    with pytest.raises(ops.OperationRefused) as del_exc:
        ops.OPERATIONS["workspace.delete"].load(
            alice, {"workspace_id": "shared-name", "path": "repros/bob_only.txt"}
        )
    assert del_exc.value.code == "NOT_FOUND"

    # Deleting a directory, workspace root, or metadata file must be refused.
    for bad_target in ("tests", ".", ".workspace.json"):
        with pytest.raises(ops.OperationRefused):
            ops.OPERATIONS["workspace.delete"].load(
                alice, {"workspace_id": "shared-name", "path": bad_target}
            )


def test_principal_dirnames_do_not_collide_on_punctuation(isolated_root: Path) -> None:
    p1 = _full_mandate("external:foo-bar")
    p2 = _full_mandate("external:foo_bar")
    _setup_workspace(p1, "ws1")
    _setup_workspace(p2, "ws1")

    ops.OPERATIONS["workspace.write"].load(
        p1, {"workspace_id": "ws1", "path": "tests/a.txt", "content": "from p1"}
    )
    with pytest.raises(ops.OperationRefused) as exc:
        ops.OPERATIONS["workspace.read"].load(
            p2, {"workspace_id": "ws1", "path": "tests/a.txt"}
        )
    assert exc.value.code == "NOT_FOUND"


# ── 5. Lifecycle: write, read, list, redaction, report, patch_proposal ───
def test_write_read_list_permissions_and_secret_redaction(isolated_root: Path) -> None:
    m = _full_mandate()
    created = _setup_workspace(m, "diag-1")
    assert created["created"] is True
    assert str(isolated_root) not in json.dumps(created)

    # Write a file with normal Python code and a synthetic secret line.
    sample = (
        "def helper():\n"
        "    path = 'tests/example.py'\n"
        "    return path\n"
        "OPENAI_API_KEY=sk-synthetic-test-token-value\n"  # pragma: allowlist secret
        "Authorization: Bearer synthetic-bearer-token\n"  # pragma: allowlist secret
    )
    written = ops.OPERATIONS["workspace.write"].load(
        m, {"workspace_id": "diag-1", "path": "harnesses/bench.py", "content": sample}
    )
    assert written["readback"] is True
    assert written["bytes"] == len(sample.encode("utf-8"))

    # File permissions must be 0600 (no executable bit).
    disk_file = ops._workspace_dir("external:chatgpt", "diag-1") / "harnesses" / "bench.py"
    mode = stat.S_IMODE(os.lstat(disk_file).st_mode)
    assert mode == 0o600

    # overwrite=False must refuse overwriting existing file.
    with pytest.raises(ops.OperationRefused) as exc:
        ops.OPERATIONS["workspace.write"].load(
            m,
            {
                "workspace_id": "diag-1",
                "path": "harnesses/bench.py",
                "content": "new",
                "overwrite": False,
            },
        )
    assert exc.value.code == "ALREADY_EXISTS"

    # Read preserves normal Python lines (including `path = ...`) while redacting secrets.
    read_res = ops.OPERATIONS["workspace.read"].load(
        m, {"workspace_id": "diag-1", "path": "harnesses/bench.py"}
    )
    assert "path = 'tests/example.py'" in read_res["content"]
    assert "sk-synthetic-test-token-value" not in read_res["content"]
    assert "synthetic-bearer-token" not in read_res["content"]
    assert "[redacted]" in read_res["content"]

    # List workspaces & list entries inside workspace (never exposes host paths).
    ws_list = ops.OPERATIONS["workspace.list"].load(m, {})
    assert ws_list["total"] == 1
    assert ws_list["workspaces"][0]["workspace_id"] == "diag-1"
    assert str(isolated_root) not in json.dumps(ws_list)

    entries = ops.OPERATIONS["workspace.list"].load(m, {"workspace_id": "diag-1"})
    paths = {e["path"] for e in entries["entries"]}
    assert "harnesses/bench.py" in paths
    assert ".workspace.json" not in paths


def test_report_and_patch_proposal_preserve_artifacts_without_touching_repo(
    isolated_root: Path,
) -> None:
    m = _full_mandate()
    _setup_workspace(m, "bug-42")
    ops.OPERATIONS["workspace.write"].load(
        m,
        {
            "workspace_id": "bug-42",
            "path": "repros/repro_bug.py",
            "content": "assert 1 + 1 == 2\n",
        },
    )

    rep = ops.OPERATIONS["workspace.report"].load(
        m,
        {
            "workspace_id": "bug-42",
            "title": "Latency investigation",
            "body": "Measured p95 latency at 12ms.",
            "base_revision": "abc1234",
            "artifact_refs": ["repros/repro_bug.py"],
        },
    )
    assert rep["report_path"].startswith("reports/rep-")
    assert rep["artifact_refs"] == ["repros/repro_bug.py"]

    # Report must refuse non-existent or escaping artifact_refs.
    with pytest.raises(ops.OperationRefused):
        ops.OPERATIONS["workspace.report"].load(
            m,
            {
                "workspace_id": "bug-42",
                "title": "Bad ref",
                "body": "x",
                "artifact_refs": ["../etc/passwd"],
            },
        )

    diff_text = "--- a/core/example.py\n+++ b/core/example.py\n@@ -1 +1 @@\n-old\n+new\n"
    prop = ops.OPERATIONS["workspace.patch_proposal"].load(
        m,
        {
            "workspace_id": "bug-42",
            "title": "Fix off-by-one",
            "summary": "Adjusts boundary check in example.py",
            "base_revision": "abc1234",
            "diff": diff_text,
            "side_task_id": "st-1234",
            "reproduction_path": "repros/repro_bug.py",
        },
    )
    assert prop["applied_to_repo"] is False
    assert prop["status"] == "draft_artifact"
    assert prop["diff_path"].startswith("proposals/patch-")
    assert len(prop["payload_hash"]) == 64

    manifest_read = ops.OPERATIONS["workspace.read"].load(
        m, {"workspace_id": "bug-42", "path": prop["manifest_path"]}
    )
    manifest = json.loads(manifest_read["content"])
    assert manifest["applied_to_repo"] is False
    assert manifest["base_revision"] == "abc1234"
    assert manifest["reproduction_path"] == "repros/repro_bug.py"


# ── 6. Sandboxed test execution (`workspace.run`) ────────────────────────
def test_workspace_run_executes_pytest_and_python_in_real_bwrap_sandbox(
    isolated_root: Path, tmp_path: Path
) -> None:
    usable, reason = sb.sandbox_usable()
    if not usable:
        pytest.skip(f"bwrap sandbox unavailable in this environment: {reason}")

    m = _full_mandate()
    _setup_workspace(m, "sandbox-check")

    outside_secret = tmp_path / "host_secret.txt"
    outside_secret.write_text("HOST_ONLY_SECRET_VALUE", encoding="utf-8")

    # 1. A legitimate pytest file inside the workspace passes and saves an artifact.
    ops.OPERATIONS["workspace.write"].load(
        m,
        {
            "workspace_id": "sandbox-check",
            "path": "tests/test_math.py",
            "content": "def test_addition():\n    assert 2 + 2 == 4\n",
        },
    )
    pytest_res = ops.OPERATIONS["workspace.run"].load(
        m,
        {
            "workspace_id": "sandbox-check",
            "runner": "pytest",
            "target": "tests/test_math.py",
            "timeout_s": 20,
        },
    )
    assert pytest_res["exit_code"] == 0, pytest_res
    assert pytest_res["timed_out"] is False
    assert pytest_res["sandbox"] == "bwrap"
    assert pytest_res["artifact_path"].startswith("artifacts/runs/run-")
    # Preserved run artifact must be readable inside the workspace.
    art = ops.OPERATIONS["workspace.read"].load(
        m, {"workspace_id": "sandbox-check", "path": pytest_res["artifact_path"]}
    )
    assert json.loads(art["content"])["exit_code"] == 0

    # 2. A python probe script trying to read host secret and ~/.jarvis-v2 must fail inside bwrap.
    probe_code = (
        "import os\n"
        f"secret_path = {str(outside_secret)!r}\n"
        f"repo_path = {str(ops.REPOSITORY_ROOT / 'core' / 'services' / 'nexus_ops_workspace.py')!r}\n"
        "for p in (secret_path, repo_path, os.path.expanduser('~/.jarvis-v2')):\n"
        "    assert not os.path.exists(p), f'SANDBOX LEAK: {p} visible!'\n"
        "assert os.listdir('/home') == [], f'HOME LEAK: {os.listdir(\"/home\")}'\n"
        "print('ISOLATION_VERIFIED')\n"
    )
    ops.OPERATIONS["workspace.write"].load(
        m,
        {
            "workspace_id": "sandbox-check",
            "path": "repros/probe_isolation.py",
            "content": probe_code,
        },
    )
    probe_res = ops.OPERATIONS["workspace.run"].load(
        m,
        {
            "workspace_id": "sandbox-check",
            "runner": "python",
            "target": "repros/probe_isolation.py",
            "timeout_s": 15,
        },
    )
    assert probe_res["exit_code"] == 0, probe_res
    assert "ISOLATION_VERIFIED" in probe_res["stdout"]
    assert "HOST_ONLY_SECRET_VALUE" not in probe_res["stdout"]


def test_workspace_run_fails_closed_when_sandbox_unavailable(
    isolated_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    m = _full_mandate()
    _setup_workspace(m, "no-sb")
    ops.OPERATIONS["workspace.write"].load(
        m, {"workspace_id": "no-sb", "path": "repros/a.py", "content": "print('must not run')\n"}
    )

    def _boom(*args, **kwargs):
        raise sb.SandboxUnavailable("bwrap disabled for test")

    monkeypatch.setattr(sb, "spawn_in_sandbox", _boom)

    with pytest.raises(ops.OperationRefused, match="sandbox unavailable") as exc:
        ops.OPERATIONS["workspace.run"].load(
            m, {"workspace_id": "no-sb", "runner": "python", "target": "repros/a.py"}
        )
    assert exc.value.code == "SANDBOX_UNAVAILABLE"


def test_workspace_run_rejects_disallowed_runners_and_non_python_targets(
    isolated_root: Path,
) -> None:
    m = _full_mandate()
    _setup_workspace(m, "runner-check")
    ops.OPERATIONS["workspace.write"].load(
        m, {"workspace_id": "runner-check", "path": "repros/note.txt", "content": "hello\n"}
    )

    for bad_runner in ("bash", "sh", "python3", "pytest -k foo", ""):
        with pytest.raises(ops.OperationRefused) as exc:
            ops.OPERATIONS["workspace.run"].load(
                m, {"workspace_id": "runner-check", "runner": bad_runner, "target": "repros/note.txt"}
            )
        assert exc.value.code == "INVALID_PARAMS"

    with pytest.raises(ops.OperationRefused) as exc:
        ops.OPERATIONS["workspace.run"].load(
            m, {"workspace_id": "runner-check", "runner": "python", "target": "repros/note.txt"}
        )
    assert exc.value.code == "DENIED"


def test_sandbox_cannot_modify_or_delete_workspace_metadata(isolated_root: Path) -> None:
    usable, reason = sb.sandbox_usable()
    if not usable:
        pytest.skip(f"bwrap sandbox unavailable in this environment: {reason}")

    m = _full_mandate()
    _setup_workspace(m, "meta-guard")
    meta_file = ops._workspace_dir("external:chatgpt", "meta-guard") / ops.METADATA_FILENAME
    before = meta_file.read_text(encoding="utf-8")

    tamper_code = (
        "import os\n"
        "for action in (\n"
        "    lambda: open('/work/.workspace.json', 'w').write('pwned'),\n"
        "    lambda: os.unlink('/work/.workspace.json'),\n"
        "):\n"
        "    try:\n"
        "        action()\n"
        "        raise SystemExit('METADATA_MUTATED')\n"
        "    except OSError:\n"
        "        pass\n"
        "print('METADATA_PROTECTED')\n"
    )
    ops.OPERATIONS["workspace.write"].load(
        m, {"workspace_id": "meta-guard", "path": "repros/tamper.py", "content": tamper_code}
    )
    res = ops.OPERATIONS["workspace.run"].load(
        m, {"workspace_id": "meta-guard", "runner": "python", "target": "repros/tamper.py", "timeout_s": 15}
    )
    assert res["exit_code"] == 0, res
    assert "METADATA_PROTECTED" in res["stdout"]
    assert meta_file.read_text(encoding="utf-8") == before


def test_special_files_fifo_and_nested_env_segments_are_rejected(isolated_root: Path) -> None:
    m = _full_mandate()
    _setup_workspace(m, "special-check")
    ws_dir = ops._workspace_dir("external:chatgpt", "special-check")
    fifo_path = ws_dir / "tests" / "pipe.fifo"
    os.mkfifo(fifo_path)

    for op_id, params in (
        ("workspace.read", {"workspace_id": "special-check", "path": "tests/pipe.fifo"}),
        ("workspace.write", {"workspace_id": "special-check", "path": "tests/pipe.fifo", "content": "x"}),
        ("workspace.delete", {"workspace_id": "special-check", "path": "tests/pipe.fifo"}),
    ):
        with pytest.raises(ops.OperationRefused) as exc:
            ops.OPERATIONS[op_id].load(m, params)
        assert exc.value.code == "DENIED"

    with pytest.raises(ops.OperationRefused) as exc:
        ops.OPERATIONS["workspace.write"].load(
            m, {"workspace_id": "special-check", "path": ".env/sub.txt", "content": "x"}
        )
    assert exc.value.code == "DENIED"


def test_gateway_execute_maps_refusals_and_the_snapshot_capability(isolated_root: Path) -> None:
    from core.services import nexus_operations

    m = _full_mandate()
    _setup_workspace(m, "gw-check")

    refused = nexus_operations._execute(
        ops.OPERATIONS["workspace.read"], m, {"workspace_id": "gw-check", "path": "../escape.txt"}
    )
    assert refused["status"] == "error"
    assert refused["code"] == "DENIED"

    # `_full_mandate()` deliberately does not carry `nexus.workspace.snapshot`: the
    # capability is granted per principal, not implied by read/write/run.
    denied = nexus_operations._execute(
        ops.OPERATIONS["workspace.snapshot"], m, {"workspace_id": "gw-check", "base_revision": "HEAD"}
    )
    assert denied["status"] == "error"
    assert denied["code"] == "DENIED"

    # A genuinely declared operation still maps to NOT_IMPLEMENTED, so the mapping
    # stays honest for whatever has no handler behind it. 3/12-2026: no shipped
    # operation is `declared` any more (`task.relations` got a handler), so the
    # check PLANTS one. Requiring a real declared id made this test break the day
    # the last one was implemented — it would then assert a property of the
    # registry, not of the mapping it is meant to prove.
    from core.services.nexus_operation_contract import Operation

    ghost = Operation(
        id="task.relations", version="1", domain="task",
        summary="synthetic declared operation", capability="nexus.task.read",
        mutation=False, approval="none", object_boundary="test only",
        service="side_tasks.relations", evidence="none",
        input_schema={"type": "object", "properties": {},
                      "additionalProperties": False},
        limits={}, status="declared", load=None,
    )
    not_impl = nexus_operations._execute(ghost, m, {})
    assert not_impl["status"] == "error"
    assert not_impl["code"] == "NOT_IMPLEMENTED"


# ── workspace.remove ─────────────────────────────────────────────────────
def _remove(mandate: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    return ops.OPERATIONS["workspace.remove"].load(mandate, params)


def test_remove_own_workspace_and_subdir_with_correct_receipt(isolated_root: Path) -> None:
    m = _full_mandate()
    _setup_workspace(m, "rm-1")
    ops.OPERATIONS["workspace.write"].load(m, {"workspace_id": "rm-1", "path": "a/x.txt", "content": "hello"})
    ops.OPERATIONS["workspace.write"].load(m, {"workspace_id": "rm-1", "path": "snapshots/c1/y.txt", "content": "abc"})
    ws = next(isolated_root.iterdir()) / "rm-1"

    sub = _remove(m, {"workspace_id": "rm-1", "confirm": "rm-1", "path": "snapshots"})
    assert sub["files_removed"] == 1 and sub["bytes_removed"] == 3 and sub["dirs_removed"] == 2
    assert not (ws / "snapshots").exists() and (ws / "a" / "x.txt").exists()

    whole = _remove(m, {"workspace_id": "rm-1", "confirm": "rm-1"})
    assert whole["workspace_removed"] is True and whole["removed"] is True
    assert whole["files_removed"] == 2  # x.txt + .workspace.json
    assert not ws.exists()


def test_remove_foreign_workspace_is_refused(isolated_root: Path) -> None:
    alice, bob = _full_mandate("external:alice"), _full_mandate("external:bob")
    _setup_workspace(alice, "shared")
    ops.OPERATIONS["workspace.write"].load(alice, {"workspace_id": "shared", "path": "k.txt", "content": "keep"})
    with pytest.raises(ops.OperationRefused):
        _remove(bob, {"workspace_id": "shared", "confirm": "shared"})
    assert any(isolated_root.rglob("k.txt"))


def test_remove_refuses_symlink_out_of_root(isolated_root: Path, tmp_path: Path) -> None:
    m = _full_mandate()
    _setup_workspace(m, "rm-2")
    ws = next(isolated_root.iterdir()) / "rm-2"
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "precious.txt").write_text("x")
    (ws / "link").symlink_to(outside)
    # as path component, as the path itself, and nested inside the tree
    for params in ({"path": "link"}, {"path": "link/sub"}, {}):
        with pytest.raises(ops.OperationRefused):
            _remove(m, {"workspace_id": "rm-2", "confirm": "rm-2", **params})
    assert (outside / "precious.txt").exists() and (ws / "link").is_symlink()


def test_remove_requires_exact_confirm(isolated_root: Path) -> None:
    m = _full_mandate()
    _setup_workspace(m, "rm-3")
    ws = next(isolated_root.iterdir()) / "rm-3"
    for bad in ({}, {"confirm": ""}, {"confirm": "other"}, {"confirm": True}, {"confirm": " rm-3"}):
        with pytest.raises(ops.OperationRefused):
            _remove(m, {"workspace_id": "rm-3", **bad})
    assert ws.is_dir()


def test_remove_rejects_dotdot_and_absolute_paths(isolated_root: Path) -> None:
    m = _full_mandate()
    _setup_workspace(m, "rm-4")
    _setup_workspace(m, "rm-5")
    for path in ("../rm-5", "a/../../rm-5", "/etc", ".."):
        with pytest.raises(ops.OperationRefused):
            _remove(m, {"workspace_id": "rm-4", "confirm": "rm-4", "path": path})
    assert (next(isolated_root.iterdir()) / "rm-5").is_dir()


def test_remove_requires_write_capability(isolated_root: Path) -> None:
    _setup_workspace(_full_mandate(), "rm-6")
    with pytest.raises(ops.OperationRefused):
        _remove(_mandate("external:chatgpt", ops.CAP_READ), {"workspace_id": "rm-6", "confirm": "rm-6"})
