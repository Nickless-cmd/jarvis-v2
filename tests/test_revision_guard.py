"""Tests for kontrakt-revisionsvagten mod blandede revisioner i sikkerhedslaget."""
from __future__ import annotations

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
