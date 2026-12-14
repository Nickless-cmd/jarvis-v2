"""Unit tests for core.services.nexus_shared_transfer."""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from core.services import malware_scan
from core.services import nexus_shared_store as store
from core.services import nexus_shared_transfer as xfer


def test_history_restore_chunked_and_backup_restore(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(
        malware_scan, "is_upload_allowed",
        lambda _p, block_on_unavailable=False: (True, malware_scan.ScanReport("clean")),
    )
    owner = {
        "principal_id": "owner:test",
        "role": "owner",
        "state": "active",
        "is_human_owner": True,
        "capabilities": frozenset({"*", *store.SHARED_CAPABILITIES}),
    }
    root = tmp_path / "shared"
    store.create_workspace(owner, workspace_id="xfer-ws", members={"owner:test": "admin"}, root=root)

    payload = b"binary-\x00\xff-payload"
    sha = hashlib.sha256(payload).hexdigest()
    init = xfer.init_chunked_upload(
        owner, workspace_id="xfer-ws", path="data.bin", total_size=len(payload), expected_sha256=sha, root=root,
    )
    xfer.append_upload_chunk(owner, upload_id=init["upload_id"], offset=0, chunk=payload[:6], root=root)
    xfer.append_upload_chunk(owner, upload_id=init["upload_id"], offset=6, chunk=payload[6:], root=root)
    done = xfer.commit_chunked_upload(owner, upload_id=init["upload_id"], root=root)
    fid = done["file"]["file_id"]

    store.write_file(owner, workspace_id="xfer-ws", path="data.bin", data=b"v2", expected_revision=1, root=root)
    restored = xfer.restore_file(owner, workspace_id="xfer-ws", file_id=fid, target_revision=1, expected_revision=2, root=root)
    assert restored["file"]["current_revision"] == 3 and restored["file"]["sha256"] == sha

    hist = xfer.file_history(owner, workspace_id="xfer-ws", file_id=fid, root=root)
    assert len(hist["revisions"]) == 3

    bak = tmp_path / "bak.tar.gz"
    xfer.backup_archive(bak, root=root)
    restored_root = tmp_path / "restored"
    res = xfer.restore_archive(bak, target_root=restored_root)
    assert res["integrity"]["ok"] is True
