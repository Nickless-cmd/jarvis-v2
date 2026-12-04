"""Unit tests for core.services.nexus_shared_store."""
from __future__ import annotations

from pathlib import Path

import pytest

from core.services import malware_scan
from core.services import nexus_shared_store as store
from core.services.nexus_shared_security import SharedWorkspaceError


@pytest.fixture
def owner_mandate() -> dict:
    return {
        "principal_id": "owner:test",
        "role": "owner",
        "state": "active",
        "is_human_owner": True,
        "capabilities": frozenset({"*", *store.SHARED_CAPABILITIES}),
    }


def test_create_write_read_move_delete_and_conflict(tmp_path: Path, monkeypatch, owner_mandate):
    monkeypatch.setattr(
        malware_scan, "is_upload_allowed",
        lambda _p, block_on_unavailable=False: (True, malware_scan.ScanReport("clean")),
    )
    root = tmp_path / "shared"
    store.create_workspace(owner_mandate, workspace_id="unit-ws", members={"owner:test": "admin"}, root=root)
    w1 = store.write_file(owner_mandate, workspace_id="unit-ws", path="a.txt", data=b"hello", root=root)
    fid = w1["file"]["file_id"]
    assert w1["file"]["current_revision"] == 1

    # Missing expected_revision -> CONFLICT.
    with pytest.raises(SharedWorkspaceError) as exc:
        store.write_file(owner_mandate, workspace_id="unit-ws", path="a.txt", data=b"v2", root=root)
    assert exc.value.code == "CONFLICT"

    mv = store.move_file(owner_mandate, workspace_id="unit-ws", file_id=fid, new_path="b.txt", expected_revision=1, root=root)
    assert mv["file"]["path"] == "b.txt" and mv["file"]["current_revision"] == 2

    dl = store.delete_file(owner_mandate, workspace_id="unit-ws", file_id=fid, expected_revision=2, root=root)
    assert dl["recoverable"] is True and dl["file"]["deleted"] is True
