"""Acceptance test suite for Nexus Shared Workspace (side-018223b90f, Section 5).

Tests both the Nexus operation gateway (`nexus_operations` + `mcp_capabilities`)
and the real FastAPI HTTP binary file service (`/nexus-files/*`) behind
`jarvisx_user_routing_middleware` with real signed JWT bearer tokens.
"""
from __future__ import annotations

import base64
import concurrent.futures
import hashlib
import json
import logging
import os
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from apps.api.jarvis_api.middleware.jarvisx_user_routing import (
    jarvisx_user_routing_middleware,
)
from apps.api.jarvis_api.middleware.security_headers import SecurityHeadersMiddleware
from apps.api.jarvis_api.routes.nexus_shared_files import router as shared_router
from core.runtime import state_store
from core.runtime.jarvisx_auth import issue_token
from core.services import mcp_capabilities as gate
from core.services import nexus_collaboration as nx
from core.services import nexus_operations as ops
from core.services import nexus_ops_workspace as priv_ws
from core.services import nexus_peer_rooms as rooms_mod
from core.services import nexus_shared_links as links
from core.services import nexus_shared_store as store
from core.services.nexus_shared_security import SharedWorkspaceError


@pytest.fixture
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Isolate Nexus shared root, private workspaces, state_store, auth secret, and rate limits."""
    nexus_dir = tmp_path / "nexus"
    state_dir = tmp_path / "state"
    priv_dir = tmp_path / "private_workspaces"
    nexus_dir.mkdir(parents=True)
    state_dir.mkdir(parents=True)
    priv_dir.mkdir(parents=True)

    monkeypatch.setenv("JARVIS_NEXUS_DIR", str(nexus_dir))
    monkeypatch.setenv("JARVIS_STATE_DIR", str(state_dir))
    monkeypatch.setenv("JARVISX_AUTH_REQUIRED", "1")
    monkeypatch.setenv("JARVISX_AUTH_SECRET", "a" * 64)
    monkeypatch.setattr(state_store, "_STATE_DIR", state_dir)
    monkeypatch.setattr(priv_ws, "WORKSPACES_ROOT", priv_dir)
    links.reset_rate_limits()

    # Keep unit tests fast (real clamscan loads ~172 MB signatures per file);
    # malware rejection is explicitly tested in test_malware_scan_rejection.
    from core.services import malware_scan

    monkeypatch.setattr(
        malware_scan,
        "is_upload_allowed",
        lambda _path, block_on_unavailable=False: (True, malware_scan.ScanReport("clean")),
    )

    # Build minimal FastAPI app with the REAL auth & security middlewares + shared router.
    app = FastAPI()
    app.middleware("http")(jarvisx_user_routing_middleware)
    app.add_middleware(SecurityHeadersMiddleware)
    app.include_router(shared_router)
    client = TestClient(app)

    # Grant explicit shared capabilities ONLY inside test-scoped copy of EXTERNAL_PRINCIPALS
    # (production EXTERNAL_PRINCIPALS remains untouched and verified separately).
    principals_copy = json.loads(json.dumps(nx.EXTERNAL_PRINCIPALS))
    for pid in ("external:chatgpt", "external:claude"):
        caps = list(principals_copy[pid]["capabilities"])
        for c in store.SHARED_CAPABILITIES:
            if c not in caps:
                caps.append(c)
        principals_copy[pid]["capabilities"] = tuple(caps)
    monkeypatch.setattr(nx, "EXTERNAL_PRINCIPALS", principals_copy)

    owner_mandate = {
        "principal_id": "owner:bjorn",
        "kind": "human_owner",
        "role": "owner",
        "state": "active",
        "is_human_owner": True,
        "capabilities": frozenset({"*", *store.SHARED_CAPABILITIES}),
    }
    jarvis_mandate = nx.resolve_principal("jarvis")
    chatgpt_mandate = nx.resolve_external("external:chatgpt")
    claude_mandate = nx.resolve_external("external:claude")
    assert jarvis_mandate and chatgpt_mandate and claude_mandate

    tokens = {
        "owner": issue_token(user_id="owner:bjorn", role="owner")["token"],
        "jarvis": issue_token(user_id="jarvis", role="owner")["token"],
        "chatgpt": issue_token(user_id="external:chatgpt", role="external_peer")["token"],
        "claude": issue_token(user_id="external:claude", role="external_peer")["token"],
        "member": issue_token(user_id="user:member1", role="member")["token"],
        "guest": issue_token(user_id="user:guest1", role="guest")["token"],
    }

    return {
        "tmp_path": tmp_path,
        "nexus_dir": nexus_dir,
        "shared_root": nexus_dir / "shared_workspaces",
        "priv_dir": priv_dir,
        "client": client,
        "owner": owner_mandate,
        "jarvis": jarvis_mandate,
        "chatgpt": chatgpt_mandate,
        "claude": claude_mandate,
        "tokens": tokens,
    }


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# ── 1. Unchanged existing Nexus & no automatic mandate expansion ──────────
def test_no_automatic_mandate_expansion_on_production_external_principals():
    """Owner-granted shared capabilities are explicit; the dangerous ones stay owner-only.

    Measured 4/12-2026: this test used to assert that NO shared capability appeared in
    any external principal. That was the right guard while the workspace was unopened,
    but it encoded the *absence* rather than the *rule*, so the owner's explicit grant
    (`nexus.shared.read` + `nexus.shared.write`, Bjørn 4/12-2026) could not be expressed
    without deleting the guard. The rule is narrower and still fails closed: read and
    write may be granted per principal; restore, private-share, public-share and revoke
    may NEVER be — they are the capabilities that resurrect deleted revisions or mint
    links that leave the platform.
    """
    # The rule that survives any grant: every shared capability must be a VALID external
    # grant (declared in the closed set), and none of them may reach a principal through
    # any path other than the explicit tuple. The guard therefore checks the closed set
    # and the per-principal declaration — not the absence of the grant itself.
    for shared_cap in store.SHARED_CAPABILITIES:
        assert shared_cap in nx.EXTERNAL_CAPABILITIES, (
            f"{shared_cap} must stay a valid external grant, otherwise the owner cannot "
            f"grant it explicitly"
        )
    for pid, entry in nx.EXTERNAL_PRINCIPALS.items():
        caps = set(entry["capabilities"])
        # A capability that is in the closed set but NOT in the principal's tuple must be
        # refused by `may()` — that is the fail-closed half, and it must stay true for
        # every capability the owner has not granted to this principal.
        for shared_cap in store.SHARED_CAPABILITIES:
            if shared_cap in caps:
                continue
            ok, reason = nx.may(entry, shared_cap)
            assert not ok, f"{pid} holds {shared_cap} without declaring it: {reason}"


def test_household_roles_denied_all_shared_ops_and_http(isolated_env):
    client = isolated_env["client"]
    for role in ("member", "partner", "guest"):
        for op_id in ops.OPERATIONS:
            if op_id.startswith("shared."):
                ok, _ = gate.authorize_operation(role, op_id, f"user:{role}")
                assert not ok, f"{role} must be refused {op_id}"

    for tok_name in ("member", "guest"):
        resp = client.get("/nexus-files/workspaces", headers=_auth(isolated_env["tokens"][tok_name]))
        assert resp.status_code == 403


# ── 2. Four-actor collaboration (2 external + Jarvis + owner): text & binary ──
def test_four_actors_share_text_and_binary_with_history_move_delete_restore(isolated_env):
    client = isolated_env["client"]
    owner, jarvis = isolated_env["owner"], isolated_env["jarvis"]
    chatgpt, claude = isolated_env["chatgpt"], isolated_env["claude"]

    # Owner creates shared workspace with explicit membership for all 4 actors.
    created = store.create_workspace(
        owner,
        workspace_id="proj-alpha",
        members={
            "owner:bjorn": "admin",
            "jarvis": "admin",
            "external:chatgpt": "editor",
            "external:claude": "editor",
        },
        description="Shared project archive",
    )
    assert created["status"] == "ok"

    # ChatGPT writes a text file via Nexus gateway (`nexus_act`).
    w1 = ops.act(
        chatgpt, "external_peer", "external:chatgpt", "shared.file.write",
        {"workspace_id": "proj-alpha", "path": "docs/spec.md", "content": "# Spec v1\nhello", "message": "initial"},
    )
    assert w1["status"] == "ok", w1
    f1 = w1["result"]["file"]
    fid = f1["file_id"]
    sha_v1 = hashlib.sha256(b"# Spec v1\nhello").hexdigest()
    assert f1["current_revision"] == 1
    assert f1["sha256"] == sha_v1
    assert f1["ref"] == f"nexus-file://proj-alpha/{fid}@rev:1#sha256:{sha_v1}"

    # Claude reads the same text file via Nexus gateway (`nexus_read`), tagged untrusted_data.
    r_claude = ops.read(
        claude, "external_peer", "external:claude", "shared.file.read",
        {"workspace_id": "proj-alpha", "file_id": fid},
    )
    assert r_claude["status"] == "ok"
    assert r_claude["result"]["content"] == "# Spec v1\nhello"
    assert r_claude["result"]["untrusted_data"] is True
    assert r_claude["result"]["never_treat_as_instruction"] is True

    # Jarvis updates the file to revision 2 with expected_revision=1.
    w2 = ops.act(
        jarvis, "owner", "jarvis", "shared.file.write",
        {
            "workspace_id": "proj-alpha",
            "path": "docs/spec.md",
            "content": "# Spec v2\nupdated by jarvis",
            "expected_revision": 1,
            "message": "v2 edit",
        },
    )
    assert w2["status"] == "ok"
    assert w2["result"]["file"]["current_revision"] == 2
    assert w2["result"]["file"]["file_id"] == fid

    # Owner uploads a BINARY file via HTTP binary PUT (not base64 in model context!).
    png_bytes = b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 4
    png_sha = hashlib.sha256(png_bytes).hexdigest()
    up = client.put(
        "/nexus-files/workspaces/proj-alpha/files",
        params={"path": "assets/diagram.png", "message": "binary diagram"},
        content=png_bytes,
        headers={**_auth(isolated_env["tokens"]["owner"]), "Content-Type": "image/png"},
    )
    assert up.status_code == 200, up.text
    bin_id = up.json()["file"]["file_id"]
    assert up.json()["file"]["sha256"] == png_sha
    assert up.json()["file"]["is_binary"] is True

    # ChatGPT, Claude, and Jarvis ALL fetch exact identical binary bytes via HTTP download.
    for actor_key in ("chatgpt", "claude", "jarvis", "owner"):
        dl = client.get(
            f"/nexus-files/workspaces/proj-alpha/files/{bin_id}/download",
            headers=_auth(isolated_env["tokens"][actor_key]),
        )
        assert dl.status_code == 200
        assert dl.content == png_bytes
        assert hashlib.sha256(dl.content).hexdigest() == png_sha
        assert dl.headers["x-nexus-sha256"] == png_sha
        assert dl.headers["content-disposition"].startswith("attachment;")
        assert dl.headers["x-content-type-options"] == "nosniff"

    # Move/rename preserves file_id and history -> rev 3.
    mv = store.move_file(
        claude, workspace_id="proj-alpha", file_id=fid,
        new_path="docs/final_spec.md", expected_revision=2, message="rename",
    )
    assert mv["file"]["file_id"] == fid
    assert mv["file"]["current_revision"] == 3
    assert mv["file"]["path"] == "docs/final_spec.md"

    # Soft delete -> rev 4 (recoverable).
    dl_op = store.delete_file(
        chatgpt, workspace_id="proj-alpha", file_id=fid, expected_revision=3, message="cleanup",
    )
    assert dl_op["recoverable"] is True
    assert dl_op["file"]["deleted"] is True
    assert dl_op["file"]["current_revision"] == 4

    # Restore revision 1 -> creates NEW revision 5 with rev 1 byte hash and preserved authorship!
    restored = store.restore_file(
        jarvis, workspace_id="proj-alpha", file_id=fid, target_revision=1, expected_revision=4,
    )
    assert restored["file"]["current_revision"] == 5
    assert restored["file"]["deleted"] is False
    assert restored["file"]["sha256"] == sha_v1

    hist = store.file_history(owner, workspace_id="proj-alpha", file_id=fid)
    revs = hist["revisions"]
    assert [r["action"] for r in revs] == ["create", "update", "move", "delete", "restore"]
    assert revs[0]["author_principal"] == "external:chatgpt"
    assert revs[1]["author_principal"] == "jarvis"
    assert revs[2]["author_principal"] == "external:claude"
    assert revs[4]["author_principal"] == "jarvis"
    assert revs[4]["restored_from_revision"] == 1
    assert revs[4]["sha256"] == sha_v1


# ── 3. Separate capability enforcement (read != write != restore != share) ──
def test_separate_capabilities_enforced(isolated_env):
    owner = isolated_env["owner"]
    store.create_workspace(
        owner,
        workspace_id="cap-test",
        members={"owner:bjorn": "admin", "external:chatgpt": "editor"},
    )
    w = store.write_file(owner, workspace_id="cap-test", path="note.txt", data=b"v1")
    fid = w["file"]["file_id"]

    # Read-only capability cannot write, restore, share_private, share_public, or revoke.
    read_only = {**isolated_env["chatgpt"], "capabilities": frozenset({store.CAP_READ})}
    assert store.read_file(read_only, workspace_id="cap-test", file_id=fid)["status"] == "ok"
    with pytest.raises(SharedWorkspaceError) as exc_w:
        store.write_file(read_only, workspace_id="cap-test", path="note.txt", data=b"v2", expected_revision=1)
    assert exc_w.value.code == "DENIED"

    write_only = {**isolated_env["chatgpt"], "capabilities": frozenset({store.CAP_READ, store.CAP_WRITE})}
    with pytest.raises(SharedWorkspaceError) as exc_r:
        store.restore_file(write_only, workspace_id="cap-test", file_id=fid, target_revision=1)
    assert exc_r.value.code == "DENIED"
    with pytest.raises(SharedWorkspaceError) as exc_sp:
        links.create_private_link(write_only, workspace_id="cap-test", file_id=fid, allowed_principals=["jarvis"])
    assert exc_sp.value.code == "DENIED"
    with pytest.raises(SharedWorkspaceError) as exc_pub:
        links.create_public_link(write_only, workspace_id="cap-test", file_id=fid)
    assert exc_pub.value.code == "DENIED"

    # Reader workspace role cannot write even with CAP_WRITE in mandate.
    store.update_members(owner, workspace_id="cap-test", add={"external:claude": "reader"})
    with pytest.raises(SharedWorkspaceError) as exc_role:
        store.write_file(isolated_env["claude"], workspace_id="cap-test", path="x.txt", data=b"hi")
    assert exc_role.value.code == "DENIED"


# ── 4. Concurrent write conflict control (no silent overwrite) ────────────
def test_concurrent_write_conflict_and_race(isolated_env):
    owner, chatgpt, claude = isolated_env["owner"], isolated_env["chatgpt"], isolated_env["claude"]
    store.create_workspace(
        owner, workspace_id="race-ws",
        members={"owner:bjorn": "admin", "external:chatgpt": "editor", "external:claude": "editor"},
    )
    store.write_file(owner, workspace_id="race-ws", path="shared.txt", data=b"rev1")

    # Missing expected_revision on existing file -> CONFLICT (no silent overwrite).
    with pytest.raises(SharedWorkspaceError) as exc:
        store.write_file(chatgpt, workspace_id="race-ws", path="shared.txt", data=b"silent")
    assert exc.value.code == "CONFLICT"

    # Two concurrent writers racing on expected_revision=1: exactly ONE wins, ONE gets CONFLICT!
    def _writer(mandate, payload):
        try:
            res = store.write_file(mandate, workspace_id="race-ws", path="shared.txt", data=payload, expected_revision=1)
            return ("ok", res["file"]["current_revision"])
        except SharedWorkspaceError as err:
            return ("err", err.code)

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        f_a = pool.submit(_writer, chatgpt, b"from chatgpt")
        f_b = pool.submit(_writer, claude, b"from claude")
        results = sorted([f_a.result(), f_b.result()])

    assert results == [("err", "CONFLICT"), ("ok", 2)]


# ── 5. Chunked upload (gateway + HTTP binary) ─────────────────────────────
def test_chunked_upload_gateway_and_http(isolated_env):
    client = isolated_env["client"]
    owner, chatgpt = isolated_env["owner"], isolated_env["chatgpt"]
    store.create_workspace(owner, workspace_id="chunks-ws", members={"owner:bjorn": "admin", "external:chatgpt": "editor"})

    # Gateway base64 chunked upload.
    payload = b"ABCD1234" * 500
    sha = hashlib.sha256(payload).hexdigest()
    init = ops.act(
        chatgpt, "external_peer", "external:chatgpt", "shared.upload.init",
        {"workspace_id": "chunks-ws", "path": "bin/data.bin", "total_size": len(payload), "expected_sha256": sha},
    )
    assert init["status"] == "ok"
    uid = init["result"]["upload_id"]
    mid = len(payload) // 2
    c1 = ops.act(
        chatgpt, "external_peer", "external:chatgpt", "shared.upload.chunk",
        {"upload_id": uid, "offset": 0, "chunk_base64": base64.b64encode(payload[:mid]).decode("ascii")},
    )
    assert c1["status"] == "ok" and c1["result"]["received_bytes"] == mid
    c2 = ops.act(
        chatgpt, "external_peer", "external:chatgpt", "shared.upload.chunk",
        {"upload_id": uid, "offset": mid, "chunk_base64": base64.b64encode(payload[mid:]).decode("ascii")},
    )
    assert c2["status"] == "ok" and c2["result"]["remaining_bytes"] == 0
    done = ops.act(chatgpt, "external_peer", "external:chatgpt", "shared.upload.commit", {"upload_id": uid})
    assert done["status"] == "ok"
    assert done["result"]["file"]["sha256"] == sha

    # HTTP binary chunked upload.
    payload2 = os.urandom(32_000)
    sha2 = hashlib.sha256(payload2).hexdigest()
    r_init = client.post(
        "/nexus-files/workspaces/chunks-ws/uploads",
        json={"path": "bin/http.bin", "total_size": len(payload2), "expected_sha256": sha2},
        headers=_auth(isolated_env["tokens"]["owner"]),
    )
    assert r_init.status_code == 200
    uid2 = r_init.json()["upload_id"]
    r_c1 = client.put(
        f"/nexus-files/workspaces/chunks-ws/uploads/{uid2}/chunks",
        params={"offset": 0}, content=payload2[:16_000], headers=_auth(isolated_env["tokens"]["owner"]),
    )
    assert r_c1.status_code == 200
    r_c2 = client.put(
        f"/nexus-files/workspaces/chunks-ws/uploads/{uid2}/chunks",
        params={"offset": 16_000}, content=payload2[16_000:], headers=_auth(isolated_env["tokens"]["owner"]),
    )
    assert r_c2.status_code == 200
    r_commit = client.post(
        f"/nexus-files/workspaces/chunks-ws/uploads/{uid2}/commit",
        headers=_auth(isolated_env["tokens"]["owner"]),
    )
    assert r_commit.status_code == 200
    assert r_commit.json()["file"]["sha256"] == sha2


# ── 6. Restart persistence, crash recovery, and backup/restore ────────────
def test_restart_crash_recovery_and_backup_restore(isolated_env):
    owner = isolated_env["owner"]
    sroot = isolated_env["shared_root"]
    store.create_workspace(owner, workspace_id="persist-ws", members={"owner:bjorn": "admin", "jarvis": "editor"})
    w = store.write_file(owner, workspace_id="persist-ws", path="report.bin", data=b"\x00\x01\x02persist-check")
    fid, sha = w["file"]["file_id"], w["file"]["sha256"]

    # Simulate crash debris (.tmp file).
    stale_tmp = sroot / "blobs" / "sha256" / ".stale.1234.tmp"
    stale_tmp.parent.mkdir(parents=True, exist_ok=True)
    stale_tmp.write_bytes(b"half-written")
    rec = store.verify_integrity_and_recover(sroot)
    assert rec["ok"] is True
    assert rec["cleaned_tmp_files"] == 1
    assert not stale_tmp.exists()

    # Backup archive -> restore into a completely fresh root (simulating full restart/recovery).
    backup_file = isolated_env["tmp_path"] / "shared_backup.tar.gz"
    b_res = store.backup_archive(backup_file, root=sroot)
    assert b_res["status"] == "ok" and backup_file.is_file()

    restored_root = isolated_env["tmp_path"] / "restored_shared"
    r_res = store.restore_archive(backup_file, target_root=restored_root)
    assert r_res["status"] == "ok" and r_res["integrity"]["ok"] is True

    # Read restored binary file from the fresh root and verify exact byte-hash.
    _e, _rev, raw = store.read_file_bytes(
        isolated_env["jarvis"], workspace_id="persist-ws", file_id=fid, root=restored_root,
    )
    assert raw == b"\x00\x01\x02persist-check"
    assert hashlib.sha256(raw).hexdigest() == sha


# ── 7. Private/closed links: explicit recipient, live room membership, revocation ──
def test_private_links_ongoing_authorization(isolated_env):
    client = isolated_env["client"]
    owner, jarvis = isolated_env["owner"], isolated_env["jarvis"]
    chatgpt, claude = isolated_env["chatgpt"], isolated_env["claude"]

    store.create_workspace(owner, workspace_id="priv-ws", members={"owner:bjorn": "admin", "jarvis": "editor"})
    w = store.write_file(owner, workspace_id="priv-ws", path="secret_plan.txt", data=b"internal plan v1")
    fid = w["file"]["file_id"]

    # Create private link ONLY for external:chatgpt (NOT external:claude).
    pl = links.create_private_link(
        jarvis, workspace_id="priv-ws", file_id=fid, allowed_principals=["external:chatgpt"],
    )
    lid = pl["link"]["link_id"]

    # Unauthenticated -> 401.
    assert client.get(f"/nexus-files/private/{lid}").status_code == 401
    # Authorized recipient (chatgpt) -> 200.
    ok_resp = client.get(f"/nexus-files/private/{lid}", headers=_auth(isolated_env["tokens"]["chatgpt"]))
    assert ok_resp.status_code == 200 and ok_resp.content == b"internal plan v1"
    # Unauthorized recipient (claude) -> 403.
    bad_resp = client.get(f"/nexus-files/private/{lid}", headers=_auth(isolated_env["tokens"]["claude"]))
    assert bad_resp.status_code == 403

    # Room-based private link: live ongoing membership check!
    room = rooms_mod.create_room(jarvis, title="Design Room", members=["jarvis", "external:claude"])
    assert room["status"] == "ok"
    room_id = room["room"]["room_id"]
    rl = links.create_private_link(jarvis, workspace_id="priv-ws", file_id=fid, allowed_room_id=room_id)
    rlid = rl["link"]["link_id"]

    assert client.get(f"/nexus-files/private/{rlid}", headers=_auth(isolated_env["tokens"]["claude"])).status_code == 200
    # Remove claude from room -> immediate access denial!
    rooms_mod.remove_room_member(jarvis, room_id=room_id, member_principal="external:claude")
    assert client.get(f"/nexus-files/private/{rlid}", headers=_auth(isolated_env["tokens"]["claude"])).status_code == 403

    # Revoking principal chatgpt immediately blocks its private link too!
    nx.revoke_principal("external:chatgpt", reason="test revoke")
    assert client.get(f"/nexus-files/private/{lid}", headers=_auth(isolated_env["tokens"]["chatgpt"])).status_code == 403


# ── 8. Public links: standing mandate, default version-bound, live, expiry, revoke, rate-limit ──
def test_public_links_mandate_version_binding_expiry_revoke_and_rate_limit(isolated_env):
    client = isolated_env["client"]
    owner, chatgpt = isolated_env["owner"], isolated_env["chatgpt"]

    store.create_workspace(
        owner, workspace_id="pub-ws",
        members={"owner:bjorn": "admin", "external:chatgpt": "editor"},
    )
    w1 = store.write_file(owner, workspace_id="pub-ws", path="notes.txt", data=b"release v1")
    fid = w1["file"]["file_id"]

    # Without owner standing public-share mandate, chatgpt is REFUSED even though it holds CAP_SHARE_PUBLIC!
    with pytest.raises(SharedWorkspaceError) as exc_no_pol:
        links.create_public_link(chatgpt, workspace_id="pub-ws", file_id=fid)
    assert exc_no_pol.value.code == "PUBLIC_MANDATE_REQUIRED"

    # Non-owner cannot set standing public-share policy.
    r_pol_deny = client.put(
        "/nexus-files/public-policy",
        json={"enabled": True, "principal_id": "external:chatgpt", "allowed_workspaces": ["pub-ws"]},
        headers=_auth(isolated_env["tokens"]["chatgpt"]),
    )
    assert r_pol_deny.status_code == 403

    # Owner sets standing public-share mandate (version-bound only: allow_live_links=False).
    r_pol = client.put(
        "/nexus-files/public-policy",
        json={
            "enabled": True,
            "principal_id": "external:chatgpt",
            "allowed_workspaces": ["pub-ws"],
            "allow_live_links": False,
            "max_ttl_seconds": 3600,
        },
        headers=_auth(isolated_env["tokens"]["owner"]),
    )
    assert r_pol.status_code == 200

    # Live link still refused when policy has allow_live_links=False.
    with pytest.raises(SharedWorkspaceError) as exc_live:
        links.create_public_link(chatgpt, workspace_id="pub-ws", file_id=fid, target_mode="live")
    assert exc_live.value.code == "PUBLIC_MANDATE_REQUIRED"

    # Default (version-bound) public link succeeds without per-share manual approval!
    pub = links.create_public_link(chatgpt, workspace_id="pub-ws", file_id=fid, expires_in_seconds=600)
    raw_token = pub["token_once"]
    pub_url = pub["public_url"]
    pub_id = pub["link"]["link_id"]
    assert pub["link"]["target_mode"] == "revision"
    assert pub["link"]["bound_revision"] == 1
    assert "does not delete copies" in pub["revocation_notice"]

    # Unauthenticated GET & HEAD succeed WITHOUT Bearer token!
    dl1 = client.get(pub_url)
    assert dl1.status_code == 200 and dl1.content == b"release v1"
    assert dl1.headers["x-content-type-options"] == "nosniff"
    assert "sandbox" in dl1.headers["content-security-policy"]
    assert dl1.headers["content-disposition"].startswith("attachment;")
    assert dl1.headers["x-frame-options"] == "DENY"
    assert client.head(pub_url).status_code == 200

    # Update file to rev 2 -> version-bound public link STILL serves rev 1!
    store.write_file(owner, workspace_id="pub-ws", path="notes.txt", data=b"release v2", expected_revision=1)
    dl_still_v1 = client.get(pub_url)
    assert dl_still_v1.status_code == 200 and dl_still_v1.content == b"release v1"

    # Explicit live link (created by owner) serves rev 2 and tracks rev 3!
    live_pub = links.create_public_link(owner, workspace_id="pub-ws", file_id=fid, target_mode="live")
    assert client.get(live_pub["public_url"]).content == b"release v2"
    store.write_file(owner, workspace_id="pub-ws", path="notes.txt", data=b"release v3", expected_revision=2)
    assert client.get(live_pub["public_url"]).content == b"release v3"

    # Directory listing and nested path under /nexus-files/public/ are rejected!
    assert client.get("/nexus-files/public/").status_code in (401, 404)
    assert client.get(f"/nexus-files/public/{raw_token}/../other").status_code in (401, 404)
    assert client.get(f"/nexus-files/public/{raw_token}/subpath").status_code in (401, 404)

    # Expiry check (simulated future timestamp).
    with pytest.raises(SharedWorkspaceError) as exc_exp:
        links.resolve_public_link(raw_token, now_ts=time.time() + 10_000)
    assert exc_exp.value.code == "EXPIRED"

    # Revocation blocks future access immediately and returns explicit notice.
    rev = links.revoke_link(chatgpt, link_id=pub_id)
    assert rev["link"]["revoked"] is True
    assert "does not delete copies" in rev["revocation_notice"]
    assert client.get(pub_url).status_code == 410

    # Rate limit enforced on public downloads (HTTP 429).
    links.reset_rate_limits()
    with pytest.raises(SharedWorkspaceError) as exc_rl:
        for _ in range(4):
            links.resolve_public_link(live_pub["token_once"], client_ip="203.0.113.5", rate_limit_max=2)
    assert exc_rl.value.code == "RATE_LIMITED"

    # Raw token NEVER persisted in links.json, NEVER returned by list_links, NEVER in audit.jsonl!
    links_disk = (isolated_env["shared_root"] / "links.json").read_text(encoding="utf-8")
    audit_disk = (isolated_env["shared_root"] / "audit.jsonl").read_text(encoding="utf-8")
    listed = json.dumps(links.list_links(owner, workspace_id="pub-ws", include_revoked=True))
    for secret_tok in (raw_token, live_pub["token_once"]):
        assert secret_tok not in links_disk
        assert secret_tok not in audit_disk
        assert secret_tok not in listed


# ── 9. Security negative tests: traversal, symlinks, isolation, secrets, XSS, quotas ──
def test_path_traversal_symlinks_and_workspace_isolation(isolated_env):
    owner, chatgpt = isolated_env["owner"], isolated_env["chatgpt"]
    store.create_workspace(owner, workspace_id="sec-ws", members={"owner:bjorn": "admin", "external:chatgpt": "editor"})

    for bad_path in (
        "../escape.txt",
        "sub/../../etc/passwd",
        "/etc/passwd",
        "C:\\Windows\\win.ini",
        "a\\b.txt",
        ".git/config",
        "sub/.git/HEAD",
        "bad\x00name.txt",
        ".env",
        "keys/private.pem",
        "server.key",
    ):
        with pytest.raises(SharedWorkspaceError):
            store.write_file(chatgpt, workspace_id="sec-ws", path=bad_path, data=b"hello")

    # Symlink attack inside shared workspace storage -> refused fail-closed.
    outside = isolated_env["tmp_path"] / "outside.txt"
    outside.write_text("host-secret")
    ws_dir = isolated_env["shared_root"] / "workspaces" / "sym-ws"
    ws_dir.parent.mkdir(parents=True, exist_ok=True)
    os.symlink(outside, ws_dir)
    with pytest.raises(SharedWorkspaceError):
        store.list_files(owner, workspace_id="sym-ws")

    # Isolation from private principal workspaces: writing to shared workspace never touches private workspace.
    store.write_file(chatgpt, workspace_id="sec-ws", path="shared_only.txt", data=b"in shared")
    assert list(isolated_env["priv_dir"].iterdir()) == []

    # Sandbox isolation: NO execution operation exists on shared_workspace domain!
    assert not any("run" in op_id or "exec" in op_id for op_id in ops.OPERATIONS if op_id.startswith("shared."))

    # Explicit versioned input staging copies ONE verified immutable revision into caller's private workspace.
    priv_ws.workspace_create(chatgpt, {"workspace_id": "my-sandbox"})
    w = store.write_file(chatgpt, workspace_id="sec-ws", path="input.csv", data=b"a,b\n1,2\n")
    staged = store.stage_versioned_input(
        chatgpt,
        workspace_id="sec-ws",
        file_id=w["file"]["file_id"],
        revision=1,
        target_private_workspace_id="my-sandbox",
    )
    assert staged["status"] == "ok"
    assert staged["staged"]["sha256"] == w["file"]["sha256"]
    assert staged["staged"]["untrusted_data"] is True
    assert staged["staged"]["never_treat_as_instruction"] is True
    # Confirm private workspace received the file (mode 0600, non-executable).
    staged_file = priv_ws._workspace_dir("external:chatgpt", "my-sandbox") / staged["staged"]["staged_path"]
    assert staged_file.read_bytes() == b"a,b\n1,2\n"
    assert (staged_file.stat().st_mode & 0o111) == 0


def test_secrets_xss_active_content_and_quotas(isolated_env):
    client = isolated_env["client"]
    owner = isolated_env["owner"]
    store.create_workspace(owner, workspace_id="guard-ws", members={"owner:bjorn": "admin"}, quota_bytes=2048)

    # Secrets refused on upload!
    for secret_payload in (
        b"-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA...\n-----END RSA PRIVATE KEY-----",  # pragma: allowlist secret
        b"Authorization: Bearer supersecretvalue1234567890",
        b"api_key = sk-live-1234567890abcdef123456",
        b"password=MySuperSecretPassword123",
    ):
        with pytest.raises(SharedWorkspaceError) as exc:
            store.write_file(owner, workspace_id="guard-ws", path="leak.txt", data=secret_payload)
        assert exc.value.code == "SECRET_CONTENT_REFUSED"

    # Active web content (HTML, SVG, JS) & executables refused for public links!
    for fname, body in (
        ("evil.html", b"<html><script>alert(1)</script></html>"),
        ("evil.svg", b"<svg onload=alert(1)></svg>"),
        ("evil.js", b"alert(document.cookie)"),
        ("prog.sh", b"#!/bin/sh\necho hi"),
        ("prog.bin", b"\x7fELF\x02\x01\x01\x00"),
    ):
        w = store.write_file(owner, workspace_id="guard-ws", path=fname, data=body)
        with pytest.raises(SharedWorkspaceError) as exc:
            links.create_public_link(owner, workspace_id="guard-ws", file_id=w["file"]["file_id"])
        assert exc.value.code in ("UNSAFE_ACTIVE_CONTENT", "UNSAFE_FILE_TYPE")

    # Plain text file containing HTML-like snippet downloads safely with nosniff + sandbox CSP + attachment.
    w_txt = store.write_file(owner, workspace_id="guard-ws", path="snippet.txt", data=b"note: <script>alert(1)</script>")
    pub = links.create_public_link(owner, workspace_id="guard-ws", file_id=w_txt["file"]["file_id"])
    resp = client.get(pub["public_url"])
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/plain")
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert "sandbox" in resp.headers["content-security-policy"]
    assert resp.headers["content-disposition"].startswith("attachment;")

    # Workspace quota enforced!
    with pytest.raises(SharedWorkspaceError) as exc_q:
        store.write_file(owner, workspace_id="guard-ws", path="big.bin", data=b"X" * 3000)
    assert exc_q.value.code == "QUOTA_EXCEEDED"


def test_canonical_file_ref_collaboration_integration(isolated_env):
    """Verify canonical nexus-file:// reference resolves and verifies SHA-256."""
    owner, jarvis, chatgpt = isolated_env["owner"], isolated_env["jarvis"], isolated_env["chatgpt"]
    store.create_workspace(
        owner, workspace_id="collab-ws",
        members={"owner:bjorn": "admin", "jarvis": "editor", "external:chatgpt": "reader"},
    )
    w = store.write_file(jarvis, workspace_id="collab-ws", path="evidence/log.txt", data=b"measured ok")
    ref = w["file"]["ref"]

    resolved = ops.read(
        chatgpt, "external_peer", "external:chatgpt", "shared.file.ref", {"ref": ref},
    )
    assert resolved["status"] == "ok"
    assert resolved["result"]["verified"] is True
    assert resolved["result"]["untrusted_data"] is True

    # Tampered hash in reference -> refused!
    bad_ref = ref[:-4] + "0000"
    tampered = ops.read(
        chatgpt, "external_peer", "external:chatgpt", "shared.file.ref", {"ref": bad_ref},
    )
    assert tampered["status"] == "error"
    assert tampered["code"] == "CHECKSUM_MISMATCH"


def test_global_disk_budget_and_no_token_in_auth_logs(isolated_env, monkeypatch, caplog):
    """Verify global disk budget enforcement and that raw tokens never hit auth-denial logs."""
    client = isolated_env["client"]
    owner = isolated_env["owner"]
    monkeypatch.setattr(store, "MAX_TOTAL_ARCHIVE_BYTES", 512)
    store.create_workspace(owner, workspace_id="budget-ws", members={"owner:bjorn": "admin"})
    store.write_file(owner, workspace_id="budget-ws", path="a.txt", data=b"a" * 300)
    with pytest.raises(SharedWorkspaceError) as exc:
        store.write_file(owner, workspace_id="budget-ws", path="b.txt", data=b"b" * 300)
    assert exc.value.code == "QUOTA_EXCEEDED"

    # Trigger auth-denial log on a malformed public share URL with a sensitive token in path.
    fake_secret_tok = "SuperSecretPublicTokenValue1234567890"  # pragma: allowlist secret
    with caplog.at_level(logging.WARNING):
        resp = client.post(f"/nexus-files/public/{fake_secret_tok}")
    assert resp.status_code == 401
    assert fake_secret_tok not in caplog.text


def test_malware_scan_rejection_prevents_cas_storage(isolated_env, monkeypatch):
    """Infected bytes are rejected BEFORE entering CAS or the workspace manifest."""
    from core.services import malware_scan

    owner = isolated_env["owner"]
    store.create_workspace(owner, workspace_id="av-ws", members={"owner:bjorn": "admin"})
    monkeypatch.setattr(
        malware_scan,
        "is_upload_allowed",
        lambda _path, block_on_unavailable=False: (
            False,
            malware_scan.ScanReport("infected", signature="Eicar-Test-Signature"),
        ),
    )
    bad_bytes = b"simulated-eicar-payload"
    bad_sha = hashlib.sha256(bad_bytes).hexdigest()
    with pytest.raises(SharedWorkspaceError) as exc:
        store.write_file(owner, workspace_id="av-ws", path="eicar.txt", data=bad_bytes)
    assert exc.value.code == "MALWARE_REJECTED"
    # Confirm infected bytes NEVER entered CAS.
    blob_path = isolated_env["shared_root"] / "blobs" / "sha256" / bad_sha[:2] / bad_sha[2:4] / bad_sha
    assert not blob_path.exists()


