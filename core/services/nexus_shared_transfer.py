"""History/restore, chunked uploads, sandbox input staging, and backup/recovery for Nexus Shared Workspaces.

Separated from ``nexus_shared_store.py`` to keep each module well below the
1,200-line split threshold with focused responsibilities. All public functions
are re-exported from ``nexus_shared_store`` for backward-compatible callers.
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import stat
import tarfile
import time
import uuid
from pathlib import Path, PurePosixPath
from typing import Any

from core.services.nexus_shared_security import (
    SharedWorkspaceError,
    ensure_no_symlink_chain,
    guess_mime_type,
    now_iso,
    sha256_bytes,
    sha256_file,
    validate_rel_path,
    validate_upload_id,
    validate_workspace_id,
    write_private_atomic,
)


def _st():
    from core.services import nexus_shared_store as store

    return store


# ── History, version lookup & restore ─────────────────────────────────────
def file_history(
    mandate: dict[str, Any] | None,
    *,
    workspace_id: str,
    file_id: str = "",
    path: str = "",
    root: Path | None = None,
) -> dict[str, Any]:
    """Return full ordered revision history of a file (including soft-deleted files)."""
    st = _st()
    principal = st.require_mandate(mandate, st.CAP_READ)
    assert mandate is not None
    ws_id = validate_workspace_id(workspace_id)
    sroot = st.shared_root(root)
    manifest = st._require_workspace_access(sroot, ws_id, mandate, principal)
    entry = st._find_file(manifest, file_id=file_id, path=path)
    if entry is None:
        raise SharedWorkspaceError("file not found", code="NOT_FOUND")
    return {
        "status": "ok",
        "file": st._file_summary(ws_id, entry),
        "revisions": [dict(r) for r in (entry.get("revisions") or [])],
    }


def lookup_version(
    mandate: dict[str, Any] | None,
    *,
    workspace_id: str,
    file_id: str = "",
    path: str = "",
    revision: int | None = None,
    sha256: str = "",
    include_content: bool = False,
    root: Path | None = None,
) -> dict[str, Any]:
    """Look up a specific file version by revision number or SHA-256 hash."""
    st = _st()
    principal = st.require_mandate(mandate, st.CAP_READ)
    assert mandate is not None
    ws_id = validate_workspace_id(workspace_id)
    sroot = st.shared_root(root)
    manifest = st._require_workspace_access(sroot, ws_id, mandate, principal)
    entry = st._find_file(manifest, file_id=file_id, path=path)
    if entry is None:
        raise SharedWorkspaceError("file not found", code="NOT_FOUND")
    revs = entry.get("revisions") or []
    hit = None
    if revision is not None:
        hit = next((r for r in revs if int(r["revision"]) == int(revision)), None)
    elif sha256:
        want = str(sha256).strip().lower()
        hit = next(
            (r for r in reversed(revs) if str(r.get("sha256") or "").lower() == want and not r.get("deleted")),
            None,
        )
    else:
        raise SharedWorkspaceError("revision or sha256 is required", code="INVALID_PARAMS")
    if hit is None:
        raise SharedWorkspaceError("matching version not found", code="NOT_FOUND")
    if include_content:
        return st.read_file(mandate, workspace_id=ws_id, file_id=entry["file_id"], revision=int(hit["revision"]), root=sroot)
    return {
        "status": "ok",
        "file": st._file_summary(ws_id, entry),
        "revision": dict(hit),
        "ref": st.format_file_ref(ws_id, entry["file_id"], int(hit["revision"]), str(hit["sha256"])),
    }


def restore_file(
    mandate: dict[str, Any] | None,
    *,
    workspace_id: str,
    file_id: str = "",
    path: str = "",
    target_revision: int | None = None,
    expected_revision: int | None = None,
    message: str = "",
    root: Path | None = None,
) -> dict[str, Any]:
    """Restore a prior revision (or undelete) as a NEW revision preserving history & authorship.

    Requires dedicated capability ``nexus.shared.restore`` AND editor/admin membership.
    """
    st = _st()
    principal = st.require_mandate(mandate, st.CAP_RESTORE)
    assert mandate is not None
    ws_id = validate_workspace_id(workspace_id)
    clean_msg = str(message or "").strip()[: st.MAX_MESSAGE_LEN]
    sroot = st.shared_root(root)

    with st._file_lock(st._workspace_dir(sroot, ws_id) / ".lock"):
        manifest = st._require_workspace_access(sroot, ws_id, mandate, principal, require_write=True)
        entry = st._find_file(manifest, file_id=file_id, path=path)
        if entry is None:
            raise SharedWorkspaceError("file not found", code="NOT_FOUND")
        cur_rev = int(entry["current_revision"])
        if expected_revision is not None and int(expected_revision) != cur_rev:
            raise SharedWorkspaceError(
                f"conflict: expected_revision={expected_revision} != current_revision={cur_rev}",
                code="CONFLICT",
            )
        revs = entry.get("revisions") or []
        if target_revision is not None:
            source_rev = next((r for r in revs if int(r["revision"]) == int(target_revision)), None)
        else:
            source_rev = next((r for r in reversed(revs) if not r.get("deleted")), None)
        if source_rev is None or source_rev.get("deleted"):
            raise SharedWorkspaceError("target revision cannot be restored (not found or deleted)", code="NOT_FOUND")

        sha = str(source_rev["sha256"])
        raw = st.read_blob_verified(sroot, sha)
        restore_path = str(entry["path"])
        if entry.get("deleted"):
            conflict = st._find_file(manifest, path=restore_path)
            if conflict is not None and not conflict.get("deleted") and conflict["file_id"] != entry["file_id"]:
                raise SharedWorkspaceError(
                    f"cannot restore deleted file: active file already occupies '{restore_path}'",
                    code="CONFLICT",
                )

        now = now_iso()
        next_rev = cur_rev + 1
        entry["deleted"] = False
        entry["current_revision"] = next_rev
        entry["revisions"].append({
            "revision": next_rev,
            "action": "restore",
            "path": restore_path,
            "previous_path": restore_path,
            "sha256": sha,
            "size_bytes": len(raw),
            "mime_type": source_rev["mime_type"],
            "is_binary": source_rev["is_binary"],
            "author_principal": principal,
            "created_at": now,
            "message": clean_msg or f"restored from revision {source_rev['revision']}",
            "restored_from_revision": int(source_rev["revision"]),
            "deleted": False,
            "origin_ref": "",
        })
        manifest["updated_at"] = now
        st._save_json(st._manifest_path(sroot, ws_id), manifest)

    st._audit("nexus.shared.file_restored", {
        "workspace_id": ws_id,
        "file_id": entry["file_id"],
        "path": restore_path,
        "revision": next_rev,
        "restored_from_revision": int(source_rev["revision"]),
        "sha256": sha,
        "actor": principal,
    }, root=sroot)
    return {
        "status": "ok",
        "restored_from_revision": int(source_rev["revision"]),
        "file": st._file_summary(ws_id, entry),
    }


# ── Chunked upload sessions ───────────────────────────────────────────────
def init_chunked_upload(
    mandate: dict[str, Any] | None,
    *,
    workspace_id: str,
    path: str,
    total_size: int,
    expected_sha256: str = "",
    expected_revision: int | None = None,
    mime_type: str = "",
    message: str = "",
    root: Path | None = None,
) -> dict[str, Any]:
    """Initialize a resumable chunked upload session for binary or large files."""
    st = _st()
    principal = st.require_mandate(mandate, st.CAP_WRITE)
    assert mandate is not None
    ws_id = validate_workspace_id(workspace_id)
    rel_path = validate_rel_path(path)
    if isinstance(total_size, bool) or not isinstance(total_size, int) or total_size < 0:
        raise SharedWorkspaceError("total_size must be a non-negative integer", code="INVALID_PARAMS")
    if total_size > st.MAX_SINGLE_FILE_BYTES:
        raise SharedWorkspaceError(f"total_size exceeds limit ({st.MAX_SINGLE_FILE_BYTES} bytes)", code="QUOTA_EXCEEDED")
    exp_sha = str(expected_sha256 or "").strip().lower()
    if exp_sha and not re.fullmatch(r"[a-f0-9]{64}", exp_sha):
        raise SharedWorkspaceError("expected_sha256 must be 64 lowercase hex characters", code="INVALID_PARAMS")

    sroot = st.shared_root(root)
    st._require_workspace_access(sroot, ws_id, mandate, principal, require_write=True)

    upload_id = f"nsu_{uuid.uuid4().hex[:16]}"
    udir = st._upload_dir(sroot, upload_id)
    udir.mkdir(parents=True, exist_ok=True)
    os.chmod(udir, stat.S_IRWXU)
    meta = {
        "upload_id": upload_id,
        "workspace_id": ws_id,
        "path": rel_path,
        "owner_principal": principal,
        "total_size": total_size,
        "received_bytes": 0,
        "expected_sha256": exp_sha,
        "expected_revision": expected_revision,
        "mime_type": str(mime_type or "").strip()[:120],
        "message": str(message or "").strip()[: st.MAX_MESSAGE_LEN],
        "created_at": now_iso(),
        "expires_at": time.time() + st.UPLOAD_SESSION_TTL_S,
    }
    st._save_json(udir / "meta.json", meta)
    write_private_atomic(udir / "data.part", b"")
    return {
        "status": "ok",
        "upload_id": upload_id,
        "workspace_id": ws_id,
        "path": rel_path,
        "total_size": total_size,
        "max_chunk_bytes": st.MAX_CHUNK_BYTES,
        "mcp_max_chunk_bytes": st.MCP_MAX_CHUNK_BYTES,
    }


def append_upload_chunk(
    mandate: dict[str, Any] | None,
    *,
    upload_id: str,
    offset: int,
    chunk: bytes,
    root: Path | None = None,
) -> dict[str, Any]:
    """Append one verified sequential chunk to an active upload session."""
    st = _st()
    principal = st.require_mandate(mandate, st.CAP_WRITE)
    uid = validate_upload_id(upload_id)
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise SharedWorkspaceError("offset must be a non-negative integer", code="INVALID_PARAMS")
    if not isinstance(chunk, (bytes, bytearray)):
        raise SharedWorkspaceError("chunk must be bytes", code="INVALID_PARAMS")
    raw = bytes(chunk)
    if len(raw) > st.MAX_CHUNK_BYTES:
        raise SharedWorkspaceError(f"chunk exceeds max chunk size ({st.MAX_CHUNK_BYTES} bytes)", code="LIMIT_EXCEEDED")

    sroot = st.shared_root(root)
    udir = st._upload_dir(sroot, uid)
    meta_path = udir / "meta.json"
    if not meta_path.is_file():
        raise SharedWorkspaceError("upload session not found", code="NOT_FOUND")
    with st._file_lock(udir / ".lock"):
        meta = st._load_json(meta_path, None)
        if not isinstance(meta, dict) or meta.get("owner_principal") != principal:
            raise SharedWorkspaceError("upload session not found", code="NOT_FOUND")
        if time.time() > float(meta.get("expires_at") or 0):
            raise SharedWorkspaceError("upload session expired", code="EXPIRED")
        received = int(meta.get("received_bytes") or 0)
        if offset != received:
            raise SharedWorkspaceError(f"offset mismatch: expected {received}, got {offset}", code="CONFLICT")
        if received + len(raw) > int(meta["total_size"]):
            raise SharedWorkspaceError("chunk exceeds declared total_size", code="QUOTA_EXCEEDED")
        part_path = udir / "data.part"
        fd = os.open(str(part_path), os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW)
        try:
            os.write(fd, raw)
            os.fsync(fd)
        finally:
            os.close(fd)
        meta["received_bytes"] = received + len(raw)
        st._save_json(meta_path, meta)
    return {
        "status": "ok",
        "upload_id": uid,
        "received_bytes": meta["received_bytes"],
        "total_size": meta["total_size"],
        "remaining_bytes": meta["total_size"] - meta["received_bytes"],
    }


def commit_chunked_upload(
    mandate: dict[str, Any] | None,
    *,
    upload_id: str,
    root: Path | None = None,
) -> dict[str, Any]:
    """Verify completed upload session and atomically commit it as a file revision."""
    st = _st()
    principal = st.require_mandate(mandate, st.CAP_WRITE)
    assert mandate is not None
    uid = validate_upload_id(upload_id)
    sroot = st.shared_root(root)
    udir = st._upload_dir(sroot, uid)
    meta_path = udir / "meta.json"
    if not meta_path.is_file():
        raise SharedWorkspaceError("upload session not found", code="NOT_FOUND")

    with st._file_lock(udir / ".lock"):
        meta = st._load_json(meta_path, None)
        if not isinstance(meta, dict) or meta.get("owner_principal") != principal:
            raise SharedWorkspaceError("upload session not found", code="NOT_FOUND")
        if time.time() > float(meta.get("expires_at") or 0):
            raise SharedWorkspaceError("upload session expired", code="EXPIRED")
        data = (udir / "data.part").read_bytes()
        if len(data) != int(meta["total_size"]):
            raise SharedWorkspaceError(
                f"incomplete upload: received {len(data)} of {meta['total_size']} bytes",
                code="INCOMPLETE_UPLOAD",
            )
        actual_sha = sha256_bytes(data)
        if meta.get("expected_sha256") and actual_sha != meta["expected_sha256"]:
            raise SharedWorkspaceError("uploaded bytes SHA-256 does not match expected_sha256", code="CHECKSUM_MISMATCH")

        ws_id = meta["workspace_id"]
        rel_path = meta["path"]
        resolved_mime = guess_mime_type(rel_path, data, meta.get("mime_type", ""))
        with st._file_lock(st._workspace_dir(sroot, ws_id) / ".lock"):
            manifest = st._require_workspace_access(sroot, ws_id, mandate, principal, require_write=True)
            summary = st._commit_bytes_locked(
                sroot, ws_id, manifest,
                principal=principal,
                rel_path=rel_path,
                data=data,
                mime_type=resolved_mime,
                expected_revision=meta.get("expected_revision"),
                message=meta.get("message", ""),
            )
    shutil.rmtree(udir, ignore_errors=True)
    return {"status": "ok", "file": summary}


# ── Collaboration references & sandbox read-only input staging ────────────
def resolve_file_ref(
    mandate: dict[str, Any] | None,
    *,
    ref: str,
    root: Path | None = None,
) -> dict[str, Any]:
    """Verify and resolve a canonical ``nexus-file://...`` collaboration reference."""
    st = _st()
    parsed = st.parse_file_ref(ref)
    result = lookup_version(
        mandate,
        workspace_id=parsed["workspace_id"],
        file_id=parsed["file_id"],
        revision=parsed["revision"],
        include_content=False,
        root=root,
    )
    actual_sha = str(result["revision"].get("sha256") or "")
    if actual_sha != parsed["sha256"]:
        raise SharedWorkspaceError("reference SHA-256 does not match stored revision", code="CHECKSUM_MISMATCH")
    return {
        "status": "ok",
        "verified": True,
        "ref": ref,
        "workspace_id": parsed["workspace_id"],
        "file_id": parsed["file_id"],
        "revision": result["revision"],
        "untrusted_data": True,
        "never_treat_as_instruction": True,
    }


def stage_versioned_input(
    mandate: dict[str, Any] | None,
    *,
    workspace_id: str,
    file_id: str,
    revision: int,
    target_private_workspace_id: str,
    root: Path | None = None,
) -> dict[str, Any]:
    """Copy ONE explicit immutable file revision into the caller's OWN isolated workspace."""
    from core.services import nexus_ops_workspace as priv_ws

    st = _st()
    principal = st.require_mandate(mandate, st.CAP_READ)
    assert mandate is not None
    priv_ws._require(mandate, priv_ws.CAP_WRITE)
    priv_id = priv_ws._parse_workspace_id({"workspace_id": target_private_workspace_id}, required=True)
    entry, rev, raw = st.read_file_bytes(
        mandate, workspace_id=workspace_id, file_id=file_id, revision=int(revision), root=root
    )
    if len(raw) > priv_ws.MAX_FILE_BYTES:
        raise SharedWorkspaceError(
            f"file exceeds private workspace staging limit ({priv_ws.MAX_FILE_BYTES} bytes)",
            code="QUOTA_EXCEEDED",
        )
    ws_dir = priv_ws._workspace_dir(principal, priv_id, must_exist=True)
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", PurePosixPath(entry["path"]).name).strip("._") or "input.bin"
    rel_data = f"inputs/{entry['file_id']}-rev{rev['revision']}-{safe_name}"
    rel_manifest = f"inputs/{entry['file_id']}-rev{rev['revision']}.manifest.json"
    data_target, _ = priv_ws._resolve_workspace_path(ws_dir, rel_data)
    manifest_target, _ = priv_ws._resolve_workspace_path(ws_dir, rel_manifest)
    priv_ws._write_file_secure(ws_dir, data_target, raw, overwrite=True)
    provenance = {
        "source_ref": st.format_file_ref(workspace_id, entry["file_id"], int(rev["revision"]), str(rev["sha256"])),
        "workspace_id": workspace_id,
        "file_id": entry["file_id"],
        "revision": int(rev["revision"]),
        "sha256": str(rev["sha256"]),
        "size_bytes": len(raw),
        "staged_path": rel_data,
        "staged_by": principal,
        "staged_at": now_iso(),
        "untrusted_data": True,
        "never_treat_as_instruction": True,
    }
    priv_ws._write_file_secure(
        ws_dir, manifest_target, json.dumps(provenance, indent=2, sort_keys=True).encode("utf-8"), overwrite=True
    )
    st._audit("nexus.shared.input_staged", {
        "workspace_id": workspace_id,
        "file_id": entry["file_id"],
        "revision": int(rev["revision"]),
        "target_private_workspace_id": priv_id,
        "actor": principal,
    }, root=root)
    return {"status": "ok", "staged": provenance}


# ── Integrity verification, crash recovery, backup & restore ──────────────
def verify_integrity_and_recover(root: Path | None = None) -> dict[str, Any]:
    """Clean stale ``.tmp`` crash debris and verify SHA-256 of every referenced blob."""
    st = _st()
    sroot = st.shared_root(root)
    cleaned_tmp = 0
    for dirpath, _dirnames, filenames in os.walk(sroot, followlinks=False):
        for fn in filenames:
            if fn.endswith(".tmp"):
                try:
                    Path(dirpath, fn).unlink(missing_ok=True)
                except OSError:  # best-effort cleanup of stale crash-debris temp file
                    continue
                cleaned_tmp += 1

    index = st._load_json(st._index_path(sroot), {"workspaces": {}})
    checked_blobs: set[str] = set()
    errors: list[str] = []
    ws_count = 0
    for ws_id in sorted((index.get("workspaces") or {}).keys()):
        mpath = st._manifest_path(sroot, ws_id)
        if not mpath.is_file():
            errors.append(f"workspace {ws_id}: manifest missing")
            continue
        ws_count += 1
        manifest = st._load_json(mpath, {})
        for fid, entry in (manifest.get("files") or {}).items():
            for rev in (entry.get("revisions") or []):
                if rev.get("deleted"):
                    continue
                sha = str(rev.get("sha256") or "")
                if not sha or sha in checked_blobs:
                    continue
                checked_blobs.add(sha)
                bpath = st._blob_path(sroot, sha)
                if not bpath.is_file():
                    errors.append(f"workspace {ws_id} file {fid} rev {rev.get('revision')}: blob {sha[:12]} missing")
                elif sha256_file(bpath) != sha:
                    errors.append(f"workspace {ws_id} file {fid} rev {rev.get('revision')}: blob {sha[:12]} corrupt")
    return {
        "status": "ok" if not errors else "corrupt",
        "ok": not errors,
        "workspaces_checked": ws_count,
        "blobs_verified": len(checked_blobs),
        "cleaned_tmp_files": cleaned_tmp,
        "errors": errors,
    }


def backup_archive(backup_path: Path, *, root: Path | None = None) -> dict[str, Any]:
    """Create a verified, atomic 0600 tar.gz snapshot of the shared workspace archive."""
    st = _st()
    sroot = st.shared_root(root)
    dest = Path(backup_path).expanduser().resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + f".{os.getpid()}.tmp")
    files_manifest: dict[str, str] = {}

    with st._file_lock(sroot / ".index.lock"):
        integrity = verify_integrity_and_recover(sroot)
        if not integrity["ok"]:
            raise SharedWorkspaceError(f"refusing backup of corrupt store: {integrity['errors'][:3]}", code="CORRUPT_STORE")
        with tarfile.open(tmp, "w:gz") as tf:
            for rel_dir in ("index.json", "links.json", "public_policy.json", "workspaces", "blobs"):
                src = sroot / rel_dir
                if not src.exists() or src.is_symlink():
                    continue
                if src.is_file():
                    files_manifest[rel_dir] = sha256_file(src)
                    tf.add(src, arcname=rel_dir, recursive=False)
                elif src.is_dir():
                    for cur, _dirs, fns in os.walk(src, followlinks=False):
                        for fn in sorted(fns):
                            if fn.endswith((".tmp", ".lock")):
                                continue
                            fp = Path(cur) / fn
                            if fp.is_symlink() or not fp.is_file():
                                continue
                            arc = fp.relative_to(sroot).as_posix()
                            files_manifest[arc] = sha256_file(fp)
                            tf.add(fp, arcname=arc, recursive=False)
            manifest_bytes = json.dumps(
                {"created_at": now_iso(), "files": files_manifest},
                sort_keys=True, indent=2,
            ).encode("utf-8")
            info = tarfile.TarInfo(name="backup_manifest.json")
            info.size = len(manifest_bytes)
            info.mode = 0o600
            tf.addfile(info, io.BytesIO(manifest_bytes))
        os.chmod(tmp, stat.S_IRUSR | stat.S_IWUSR)
        os.replace(tmp, dest)

    return {
        "status": "ok",
        "backup_path": str(dest),
        "backup_sha256": sha256_file(dest),
        "files_archived": len(files_manifest),
    }


def restore_archive(backup_path: Path, *, target_root: Path) -> dict[str, Any]:
    """Safely restore a backup archive into ``target_root`` and verify all checksums."""
    st = _st()
    src = Path(backup_path).expanduser().resolve()
    if not src.is_file():
        raise SharedWorkspaceError("backup archive not found", code="NOT_FOUND")
    dest_root = st.shared_root(target_root)
    manifest_data: dict[str, Any] = {}
    restored = 0
    with tarfile.open(src, "r:gz") as tf:
        for member in tf.getmembers():
            if not member.isfile():
                continue
            rel = validate_rel_path(member.name) if member.name != "backup_manifest.json" else "backup_manifest.json"
            fh = tf.extractfile(member)
            if fh is None:
                continue
            content = fh.read()
            if rel == "backup_manifest.json":
                manifest_data = json.loads(content.decode("utf-8"))
                continue
            out_path = ensure_no_symlink_chain(dest_root, dest_root / rel)
            write_private_atomic(out_path, content)
            restored += 1

    expected_files = manifest_data.get("files") or {}
    mismatches: list[str] = []
    for rel, exp_sha in expected_files.items():
        fp = ensure_no_symlink_chain(dest_root, dest_root / rel)
        if not fp.is_file() or sha256_file(fp) != exp_sha:
            mismatches.append(rel)
    integrity = verify_integrity_and_recover(dest_root)
    if mismatches or not integrity["ok"]:
        raise SharedWorkspaceError(
            f"restored archive failed verification: mismatches={mismatches[:5]} errors={integrity['errors'][:5]}",
            code="CORRUPT_STORE",
        )
    return {
        "status": "ok",
        "files_restored": restored,
        "integrity": integrity,
    }
