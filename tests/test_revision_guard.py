"""Tests for kontrakt-revisionsvagten mod blandede revisioner i sikkerhedslaget."""
from __future__ import annotations

import ast
import os
from pathlib import Path
import subprocess
import time

import pytest

from core.runtime.revision_guard import (
    SECURITY_CONTRACT_FILES,
    MixedRevisionError,
    assert_boot_revision_consistent,
    assert_runtime_unchanged,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def _write_with_mtime(path: Path, text: str, mtime: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    os.utime(path, (mtime, mtime))


def test_boot_guard_rejects_contract_file_newer_than_process_start(
    tmp_path: Path,
) -> None:
    """Boot-vagten SKAL nægte start når en kontrakt-bærende fil er nyere end processtart."""
    boot_epoch = 1_764_694_228.0  # 2026-12-02 17:50:28
    _write_with_mtime(
        tmp_path / "apps/api/jarvis_api/mcp_server.py",
        "def call(): pass\n",
        boot_epoch - 60.0,
    )
    _write_with_mtime(
        tmp_path / "core/services/mcp_capabilities.py",
        "def authorize_tool(role, name, uid): return True, ''\n",
        boot_epoch + 318.0,  # 17:55:46 — nyere end processtart
    )

    files = (
        "apps/api/jarvis_api/mcp_server.py",
        "core/services/mcp_capabilities.py",
    )
    with pytest.raises(MixedRevisionError) as exc_info:
        assert_boot_revision_consistent(
            tmp_path,
            files=files,
            process_start_epoch=boot_epoch,
        )

    assert any(
        "newer_than_boot:core/services/mcp_capabilities.py" in v
        for v in exc_info.value.violations
    )


def test_boot_guard_passes_when_contract_files_older_than_process_start(
    tmp_path: Path,
) -> None:
    """Når alle kontrakt-filer er ældre end processtart, godkendes boot og snapshot gemmes."""
    boot_epoch = 1_764_694_228.0
    _write_with_mtime(
        tmp_path / "apps/api/jarvis_api/mcp_server.py",
        "def call(): pass\n",
        boot_epoch - 120.0,
    )
    _write_with_mtime(
        tmp_path / "core/services/mcp_capabilities.py",
        "def authorize_tool(role, name): return True, ''\n",
        boot_epoch - 30.0,
    )

    files = (
        "apps/api/jarvis_api/mcp_server.py",
        "core/services/mcp_capabilities.py",
    )
    snap = assert_boot_revision_consistent(
        tmp_path,
        files=files,
        process_start_epoch=boot_epoch,
    )
    assert set(snap.files.keys()) == set(files)
    assert_runtime_unchanged(snap)


def test_boot_guard_rejects_missing_contract_file(tmp_path: Path) -> None:
    """En manglende kontrakt-fil må aldrig passere stille (fail-closed)."""
    with pytest.raises(MixedRevisionError) as exc_info:
        assert_boot_revision_consistent(
            tmp_path,
            files=("core/services/mcp_capabilities.py",),
            process_start_epoch=1_764_694_228.0,
        )
    assert "missing_file:core/services/mcp_capabilities.py" in exc_info.value.violations


def test_runtime_drift_catches_2_dec_mixed_revision_scenario(tmp_path: Path) -> None:
    """Reproducerer 2/12-fejlen: ren boot ved T0, derefter overskrivning af callee før lazy import."""
    boot_epoch = 1_764_694_228.0
    caller = tmp_path / "apps/api/jarvis_api/mcp_server.py"
    callee = tmp_path / "core/services/mcp_capabilities.py"
    _write_with_mtime(caller, "def on_call(): return authorize_tool('owner', 'x')\n", boot_epoch - 10.0)
    _write_with_mtime(callee, "def authorize_tool(role, name): return True, ''\n", boot_epoch - 10.0)

    files = (
        "apps/api/jarvis_api/mcp_server.py",
        "core/services/mcp_capabilities.py",
    )
    snap = assert_boot_revision_consistent(
        tmp_path,
        files=files,
        process_start_epoch=boot_epoch,
    )

    # Disk muteres 5 min efter boot (præcis som 17:55:46 mod boot 17:50:28).
    _write_with_mtime(
        callee,
        "def authorize_tool(role, name, uid=None): return bool(uid), 'no uid'\n",
        boot_epoch + 318.0,
    )

    with pytest.raises(MixedRevisionError) as exc_info:
        assert_runtime_unchanged(snap)

    violations = exc_info.value.violations
    assert any("newer_than_boot:core/services/mcp_capabilities.py" in v for v in violations)
    assert any("content_changed:core/services/mcp_capabilities.py" in v for v in violations)


def test_runtime_drift_catches_content_change_even_if_mtime_preserved(
    tmp_path: Path,
) -> None:
    """Selv hvis filens mtime holdes uændret, fanger SHA-256-tjekket ændringen."""
    boot_epoch = 1_764_694_228.0
    target = tmp_path / "core/runtime/jarvisx_auth.py"
    _write_with_mtime(target, "def verify_token(t): return {'sub': 'bjorn'}\n", boot_epoch - 5.0)

    snap = assert_boot_revision_consistent(
        tmp_path,
        files=("core/runtime/jarvisx_auth.py",),
        process_start_epoch=boot_epoch,
    )
    _write_with_mtime(
        target,
        "def verify_token(t): return {'sub': 'bjorn', 'role': 'guest'}\n",
        boot_epoch - 5.0,
    )

    with pytest.raises(MixedRevisionError) as exc_info:
        assert_runtime_unchanged(snap)
    assert any("content_changed:core/runtime/jarvisx_auth.py" in v for v in exc_info.value.violations)


def test_boot_guard_require_clean_head_rejects_dirty_contract_file(
    tmp_path: Path,
) -> None:
    """Med require_clean_head=True nægter boot-vagten start hvis en kontrakt-fil afviger fra HEAD."""
    subprocess.run(["git", "init"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)

    rel = "core/services/mcp_capabilities.py"
    target = tmp_path / rel
    boot_epoch = 1_764_694_228.0
    _write_with_mtime(target, "VERSION = 1\n", boot_epoch - 60.0)
    subprocess.run(["git", "add", rel], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-m", "initial"], cwd=tmp_path, check=True, capture_output=True)

    # Ren mod HEAD -> består
    snap = assert_boot_revision_consistent(
        tmp_path,
        files=(rel,),
        process_start_epoch=boot_epoch,
        require_clean_head=True,
    )
    assert snap.head_sha is not None

    # Ændr fil på disk (selv med gammel mtime) -> dirty_vs_head afvises
    _write_with_mtime(target, "VERSION = 2\n", boot_epoch - 30.0)
    with pytest.raises(MixedRevisionError) as exc_info:
        assert_boot_revision_consistent(
            tmp_path,
            files=(rel,),
            process_start_epoch=boot_epoch,
            require_clean_head=True,
        )
    assert f"dirty_vs_head:{rel}" in exc_info.value.violations


def test_declared_security_contract_files_exist_in_repo() -> None:
    """Alle kortlagte sikkerhedskontrakt-filer skal faktisk findes i repoet."""
    snap = assert_boot_revision_consistent(
        REPO_ROOT,
        files=SECURITY_CONTRACT_FILES,
        process_start_epoch=time.time() + 1.0,
    )
    assert len(snap.files) == len(SECURITY_CONTRACT_FILES)


def _internal_lazy_import_paths(rel_file: str, scopes: set[str] | None = None) -> set[str]:
    """Find relative filstier for interne lazy imports (`core.*`/`apps.*`) i givne scopes."""
    tree = ast.parse((REPO_ROOT / rel_file).read_text(encoding="utf-8"), filename=rel_file)
    found: set[str] = set()

    def _resolve(mod: str, name: str | None = None) -> str | None:
        candidates = [f"{mod}.{name}"] if name else []
        candidates.append(mod)
        for cand in candidates:
            if not (cand.startswith("core.") or cand.startswith("apps.")):
                continue
            p = REPO_ROOT.joinpath(*cand.split(".")).with_suffix(".py")
            if p.is_file():
                return str(p.relative_to(REPO_ROOT))
        return None

    class Visitor(ast.NodeVisitor):
        def __init__(self) -> None:
            self.stack: list[str] = []

        def _in_target_scope(self) -> bool:
            if not self.stack:
                return False
            if scopes is None:
                return True
            return any(s in scopes for s in self.stack)

        def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
            self.stack.append(node.name)
            self.generic_visit(node)
            self.stack.pop()

        def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
            self.stack.append(node.name)
            self.generic_visit(node)
            self.stack.pop()

        def visit_ClassDef(self, node: ast.ClassDef) -> None:
            self.stack.append(node.name)
            self.generic_visit(node)
            self.stack.pop()

        def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
            if not self._in_target_scope() or not node.module:
                return
            for alias in node.names:
                resolved = _resolve(node.module, alias.name)
                if resolved:
                    found.add(resolved)

        def visit_Import(self, node: ast.Import) -> None:
            if not self._in_target_scope():
                return
            for alias in node.names:
                resolved = _resolve(alias.name)
                if resolved:
                    found.add(resolved)

    Visitor().visit(tree)
    return found


def test_security_lazy_imports_are_covered_by_contract_list() -> None:
    """Kontrakt-bærende lazy imports i sikkerhedslaget må ikke mangle i SECURITY_CONTRACT_FILES."""
    contract_set = set(SECURITY_CONTRACT_FILES)
    audited_targets: list[tuple[str, set[str] | None, set[str]]] = [
        ("core/services/mcp_capabilities.py", None, set()),
        ("core/runtime/jarvisx_auth.py", None, set()),
        ("core/runtime/ws_auth.py", None, set()),
        ("core/services/principal_mandate.py", None, set()),
        ("apps/api/jarvis_api/middleware/security_headers.py", None, set()),
        (
            "apps/api/jarvis_api/middleware/jarvisx_user_routing.py",
            {"_log_auth_afvisning", "_er_signeret_filhentning"},
            set(),
        ),
        (
            "apps/api/jarvis_api/mcp_server.py",
            {"CapabilityGate", "_samtale_adgang", "_nexus_mandat", "jarvis_chat_search"},
            {"core/runtime/db.py", "core/services/chat_sessions.py"},
        ),
    ]
    missing: list[str] = []
    for rel_file, scopes, excluded in audited_targets:
        for dep in sorted(_internal_lazy_import_paths(rel_file, scopes) - excluded):
            if dep not in contract_set:
                missing.append(f"{rel_file} -> {dep}")
    assert not missing, f"Sikkerhedslagets lazy imports mangler i SECURITY_CONTRACT_FILES: {missing}"
