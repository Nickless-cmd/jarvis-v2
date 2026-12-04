"""Unit tests for core.services.nexus_shared_links."""
from __future__ import annotations

from pathlib import Path

import pytest

from core.services import malware_scan
from core.services import nexus_shared_links as links
from core.services import nexus_shared_store as store
from core.services.nexus_shared_security import SharedWorkspaceError


def test_standing_policy_public_and_private_links(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(
        malware_scan, "is_upload_allowed",
        lambda _p, block_on_unavailable=False: (True, malware_scan.ScanReport("clean")),
    )
    links.reset_rate_limits()
    owner = {
        "principal_id": "owner:test",
        "role": "owner",
        "state": "active",
        "is_human_owner": True,
        "capabilities": frozenset({"*", *store.SHARED_CAPABILITIES}),
    }
    jarvis = {
        "principal_id": "jarvis",
        "role": "owner",
        "state": "active",
        "capabilities": frozenset({"*", *store.SHARED_CAPABILITIES}),
    }
    root = tmp_path / "shared"
    store.create_workspace(owner, workspace_id="link-ws", members={"owner:test": "admin", "jarvis": "editor"}, root=root)
    w = store.write_file(owner, workspace_id="link-ws", path="doc.txt", data=b"hello public", root=root)
    fid = w["file"]["file_id"]

    # Jarvis refused public share until owner sets standing policy.
    with pytest.raises(SharedWorkspaceError) as exc:
        links.create_public_link(jarvis, workspace_id="link-ws", file_id=fid, root=root)
    assert exc.value.code == "PUBLIC_MANDATE_REQUIRED"

    links.set_public_policy(owner, enabled=True, principal_id="jarvis", allowed_workspaces=["link-ws"], root=root)
    pub = links.create_public_link(jarvis, workspace_id="link-ws", file_id=fid, root=root)
    resolved = links.resolve_public_link(pub["token_once"], client_ip="198.51.100.1", root=root)
    assert resolved["data"] == b"hello public"

    links.revoke_link(jarvis, link_id=pub["link"]["link_id"], root=root)
    with pytest.raises(SharedWorkspaceError) as exc_rev:
        links.resolve_public_link(pub["token_once"], client_ip="198.51.100.1", root=root)
    assert exc_rev.value.code == "REVOKED"
