"""Authoritative persistent storage and versioning engine for Nexus Shared Workspaces.

DESIGN SUMMARY
--------------
* Storage root: ``<JARVIS_NEXUS_DIR>/shared_workspaces`` (default
  ``~/.jarvis-v2/nexus/shared_workspaces``). Strictly isolated from private
  principal workspaces (``~/.jarvis-v2/nexus/workspaces``) and from
  ``REPOSITORY_ROOT``.
* Content-Addressed Storage (CAS): immutable blobs at
  ``blobs/sha256/<aa>/<bb>/<sha256>`` written atomically (0600, O_NOFOLLOW,
  fsync, os.replace). No ``.git`` directory exists here, so public links can
  never expose or create a public Git repository.
* Versioned manifest per workspace: ``workspaces/<workspace_id>/manifest.json``
  serialized by a per-workspace ``fcntl.flock`` lock. Every mutation appends a
  new immutable revision; optimistic concurrency via ``expected_revision``
  prevents silent overwrites; restore always creates a new revision preserving
  authorship and history.
* Untrusted external data: uploaded files are never executable (mode 0600) and
  are always returned marked as external data, never as instructions or
  mandates.
"""
from __future__ import annotations

import base64
import fcntl
import json
import logging
import os
import re
import shutil
import stat
import tarfile
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from typing import Any, Iterator

from core.services.nexus_shared_security import (
    SharedWorkspaceError,
    audit_shared_event,
    detect_secrets_in_bytes,
    ensure_no_symlink_chain,
    guess_mime_type,
    is_binary_bytes,
    is_unsafe_executable,
    now_iso,
    scan_blob_for_malware,
    sha256_bytes,
    sha256_file,
    validate_file_id,
    validate_rel_path,
    validate_upload_id,
    validate_workspace_id,
    write_private_atomic,
)

logger = logging.getLogger(__name__)

# ── Capabilities (six distinct grants; none held by household roles) ──────
CAP_READ = "nexus.shared.read"
CAP_WRITE = "nexus.shared.write"
CAP_RESTORE = "nexus.shared.restore"
CAP_SHARE_PRIVATE = "nexus.shared.share_private"
CAP_SHARE_PUBLIC = "nexus.shared.share_public"
CAP_REVOKE = "nexus.shared.revoke"

SHARED_CAPABILITIES: tuple[str, ...] = (
    CAP_READ,
    CAP_WRITE,
    CAP_RESTORE,
    CAP_SHARE_PRIVATE,
    CAP_SHARE_PUBLIC,
    CAP_REVOKE,
)

MEMBER_ROLES: tuple[str, ...] = ("reader", "editor", "admin")
_WRITE_ROLES = frozenset({"editor", "admin"})

# ── Quotas & transport limits (configurable via env for tests/ops) ────────
MAX_WORKSPACES = 50
MAX_MEMBERS_PER_WORKSPACE = 25
MAX_FILES_PER_WORKSPACE = 1_000
MAX_REVISIONS_PER_FILE = 200
MAX_SINGLE_FILE_BYTES = 25 * 1024 * 1024        # 25 MiB per file (HTTP/chunked)
MCP_INLINE_MAX_BYTES = 256 * 1024               # 256 KiB inline in MCP responses/writes
MAX_CHUNK_BYTES = 2 * 1024 * 1024               # 2 MiB per HTTP chunk
MCP_MAX_CHUNK_BYTES = 128 * 1024                # 128 KiB per MCP base64 chunk
DEFAULT_WORKSPACE_QUOTA_BYTES = 100 * 1024 * 1024  # 100 MiB per workspace
MAX_TOTAL_ARCHIVE_BYTES = 500 * 1024 * 1024     # 500 MiB global disk budget
MAX_DESCRIPTION_LEN = 400
MAX_MESSAGE_LEN = 240
MAX_LIST_LIMIT = 200
UPLOAD_SESSION_TTL_S = 3600

FILE_REF_RE = re.compile(
    r"^nexus-file://([a-z0-9][a-z0-9_-]{0,63})/(nsf_[a-f0-9]{16})@rev:(\d+)#sha256:([a-f0-9]{64})\Z"
)

_LOCK_DEPTH = threading.local()


def shared_root(override: Path | None = None) -> Path:
    """Resolve the authoritative shared workspace storage root (never repo or private workspaces)."""
    if override is not None:
        base = Path(override).expanduser()
    else:
        env = str(os.getenv("JARVIS_NEXUS_DIR") or "").strip()
        nexus_base = Path(env).expanduser() if env else (Path.home() / ".jarvis-v2" / "nexus")
        base = nexus_base / "shared_workspaces"
    base.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(base, stat.S_IRWXU)
    except OSError:  # best-effort tightening on filesystems where chmod is restricted
        pass
    ensure_no_symlink_chain(base, base)
    return base.resolve()


def audit_log_path(root: Path | None = None) -> Path:
    return shared_root(root) / "audit.jsonl"


def _audit(event_type: str, payload: dict[str, Any], *, root: Path | None = None) -> None:
    audit_shared_event(event_type, payload, audit_log_path=audit_log_path(root))


@contextmanager
def _file_lock(lock_path: Path) -> Iterator[None]:
    """Re-entrant cross-process exclusive flock keyed by lock_path."""
    held: dict[str, int] = getattr(_LOCK_DEPTH, "held", None) or {}
    _LOCK_DEPTH.held = held
    key = str(lock_path)
    if held.get(key, 0) > 0:
        held[key] += 1
        try:
            yield
        finally:
            held[key] -= 1
        return
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        held[key] = 1
        try:
            yield
        finally:
            held[key] = 0
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def _index_path(root: Path) -> Path:
    return ensure_no_symlink_chain(root, root / "index.json")


def _workspace_dir(root: Path, workspace_id: str) -> Path:
    return ensure_no_symlink_chain(root, root / "workspaces" / workspace_id)


def _manifest_path(root: Path, workspace_id: str) -> Path:
    return ensure_no_symlink_chain(root, _workspace_dir(root, workspace_id) / "manifest.json")


def _blob_path(root: Path, sha256: str) -> Path:
    if not re.fullmatch(r"[a-f0-9]{64}", sha256):
        raise SharedWorkspaceError("invalid blob hash", code="INVALID_PARAMS")
    return ensure_no_symlink_chain(root, root / "blobs" / "sha256" / sha256[:2] / sha256[2:4] / sha256)


def _upload_dir(root: Path, upload_id: str) -> Path:
    return ensure_no_symlink_chain(root, root / "uploads" / upload_id)


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    if path.is_symlink():
        raise SharedWorkspaceError("symlink refused in metadata store", code="DENIED")
    raw = path.read_text(encoding="utf-8")
    return json.loads(raw)


def _save_json(path: Path, data: Any) -> None:
    encoded = json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    write_private_atomic(path, encoded)


# ── Mandate & membership helpers ──────────────────────────────────────────
def is_owner_mandate(mandate: dict[str, Any] | None) -> bool:
    """True for owner-level internal mandates (human owner or jarvis with '*')."""
    if not isinstance(mandate, dict):
        return False
    principal = str(mandate.get("principal_id") or "").strip()
    if not principal or principal.startswith("external:"):
        return False
    caps = frozenset(str(c) for c in (mandate.get("capabilities") or ()))
    return "*" in caps or str(mandate.get("role") or "").strip().lower() == "owner"


def is_human_owner(mandate: dict[str, Any] | None) -> bool:
    """True ONLY for the verified human owner (never external peers, never jarvis)."""
    if not is_owner_mandate(mandate):
        return False
    assert mandate is not None
    if mandate.get("is_human_owner") is True:
        return True
    principal = str(mandate.get("principal_id") or "").strip()
    return principal != "jarvis" and not principal.startswith("external:")


def require_mandate(mandate: dict[str, Any] | None, capability: str) -> str:
    """Verify active mandate, principal identity, and exact capability fail-closed."""
    if not isinstance(mandate, dict):
        raise SharedWorkspaceError("no active mandate", code="DENIED")
    if "state" in mandate and str(mandate.get("state") or "").strip().lower() != "active":
        raise SharedWorkspaceError("mandate is not active", code="DENIED")
    principal = str(mandate.get("principal_id") or "").strip()
    if not principal or len(principal) > 120 or "\x00" in principal or any(ch.isspace() for ch in principal):
        raise SharedWorkspaceError("missing or invalid verified principal_id", code="DENIED")
    caps = frozenset(str(c) for c in (mandate.get("capabilities") or ()))
    if "*" not in caps and capability not in caps:
        raise SharedWorkspaceError(f"missing capability {capability}", code="DENIED")
    return principal


def _normalize_members_input(
    mandate: dict[str, Any],
    principal: str,
    raw_members: Any,
    *,
    creator_role: str = "admin",
) -> dict[str, str]:
    """Parse explicit membership map or list. Wildcards are forbidden."""
    from core.services import nexus_collaboration as nx

    members: dict[str, str] = {}
    if isinstance(raw_members, list):
        for item in raw_members:
            if not isinstance(item, str) or not item.strip():
                raise SharedWorkspaceError("each member must be a non-empty principal id", code="INVALID_PARAMS")
            pid = item.strip()
            if pid == "*" or "\x00" in pid or any(ch.isspace() for ch in pid):
                raise SharedWorkspaceError("invalid or wildcard member principal", code="INVALID_PARAMS")
            members[pid] = "editor"
    elif isinstance(raw_members, dict):
        for raw_pid, raw_role in raw_members.items():
            if not isinstance(raw_pid, str) or not raw_pid.strip():
                raise SharedWorkspaceError("member principal must be a non-empty string", code="INVALID_PARAMS")
            pid = raw_pid.strip()
            if pid == "*" or "\x00" in pid or any(ch.isspace() for ch in pid):
                raise SharedWorkspaceError("invalid or wildcard member principal", code="INVALID_PARAMS")
            role = str(raw_role or "reader").strip().lower()
            if role not in MEMBER_ROLES:
                raise SharedWorkspaceError(f"invalid member role '{role}'; expected {MEMBER_ROLES}", code="INVALID_PARAMS")
            members[pid] = role
    else:
        raise SharedWorkspaceError("members must be a list of principal ids or a {principal_id: role} mapping", code="INVALID_PARAMS")

    members.setdefault(principal, creator_role)
    if len(members) > MAX_MEMBERS_PER_WORKSPACE:
        raise SharedWorkspaceError(f"at most {MAX_MEMBERS_PER_WORKSPACE} members per workspace", code="LIMIT_EXCEEDED")

    owner = is_owner_mandate(mandate)
    for pid in members:
        if pid == principal:
            continue
        if not owner:
            allowed, code, reason = nx.may_address(mandate, pid)
            if not allowed:
                raise SharedWorkspaceError(reason, code=code)
    return dict(sorted(members.items()))


def _member_role(manifest: dict[str, Any], mandate: dict[str, Any], principal: str) -> str | None:
    members = manifest.get("members") or {}
    if principal in members:
        return str(members[principal])
    if is_human_owner(mandate):
        # Human owner always retains governance access to shared workspaces.
        return "admin"
    return None


def _require_workspace_access(
    root: Path,
    workspace_id: str,
    mandate: dict[str, Any],
    principal: str,
    *,
    require_write: bool = False,
    require_admin: bool = False,
) -> dict[str, Any]:
    """Load manifest and enforce explicit workspace membership (anti-probing NOT_FOUND for non-members)."""
    mpath = _manifest_path(root, workspace_id)
    if not mpath.is_file():
        raise SharedWorkspaceError("shared workspace not found", code="NOT_FOUND")
    manifest = _load_json(mpath, None)
    if not isinstance(manifest, dict):
        raise SharedWorkspaceError("shared workspace manifest corrupt", code="CORRUPT_STORE")
    role = _member_role(manifest, mandate, principal)
    if role is None:
        _audit("nexus.shared.access_denied", {
            "workspace_id": workspace_id, "principal": principal, "reason": "not_member",
        }, root=root)
        raise SharedWorkspaceError("shared workspace not found", code="NOT_FOUND")
    if require_admin and role != "admin":
        _audit("nexus.shared.access_denied", {
            "workspace_id": workspace_id, "principal": principal, "reason": "admin_required",
        }, root=root)
        raise SharedWorkspaceError("workspace admin membership is required", code="DENIED")
    if require_write and role not in _WRITE_ROLES:
        _audit("nexus.shared.access_denied", {
            "workspace_id": workspace_id, "principal": principal, "reason": "write_role_required",
        }, root=root)
        raise SharedWorkspaceError("workspace editor or admin membership is required", code="DENIED")
    return manifest


def _workspace_unique_bytes(manifest: dict[str, Any]) -> int:
    seen: dict[str, int] = {}
    for entry in (manifest.get("files") or {}).values():
        for rev in entry.get("revisions") or []:
            h = str(rev.get("sha256") or "")
            if h and h not in seen:
                seen[h] = int(rev.get("size_bytes") or 0)
    return sum(seen.values())


def _total_archive_blob_bytes(root: Path) -> int:
    blobs_dir = root / "blobs" / "sha256"
    if not blobs_dir.is_dir():
        return 0
    total = 0
    for dirpath, _dirnames, filenames in os.walk(blobs_dir, followlinks=False):
        for fn in filenames:
            if fn.endswith(".tmp"):
                continue
            p = Path(dirpath) / fn
            try:
                st = os.lstat(p)
            except OSError:  # concurrent unlink/rename of a blob during budget scan
                continue
            if stat.S_ISREG(st.st_mode):
                total += st.st_size
    return total


def _store_blob(root: Path, data: bytes, *, scan: bool = False, fail_closed_scan: bool = False) -> tuple[str, Path]:
    """Store immutable bytes in CAS with atomic write (0600, fsync, replace).

    When ``scan=True`` and the blob is not already present in CAS, malware
    scanning runs on the private staged temp file BEFORE promotion into CAS so
    infected bytes never land in the content-addressed store.
    """
    import secrets as _secrets

    digest = sha256_bytes(data)
    bpath = _blob_path(root, digest)
    if bpath.is_file():
        if sha256_file(bpath) != digest:
            raise SharedWorkspaceError("existing CAS blob failed integrity check", code="CORRUPT_STORE")
        return digest, bpath
    bpath.parent.mkdir(parents=True, exist_ok=True)
    tmp = bpath.parent / f".{bpath.name}.{os.getpid()}.{_secrets.token_hex(6)}.tmp"
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, stat.S_IRUSR | stat.S_IWUSR)
        if scan:
            scan_blob_for_malware(tmp, fail_closed=fail_closed_scan)
        os.replace(tmp, bpath)
    except BaseException:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:  # staged temp file is 0600 and original error is re-raised
            pass
        raise
    return digest, bpath


def read_blob_verified(root: Path, sha256: str) -> bytes:
    """Read a CAS blob and verify its SHA-256 digest before returning."""
    bpath = _blob_path(root, sha256)
    if not bpath.is_file():
        raise SharedWorkspaceError("stored file blob is missing", code="BLOB_MISSING")
    data = bpath.read_bytes()
    if sha256_bytes(data) != sha256:
        raise SharedWorkspaceError("stored file blob failed SHA-256 integrity check", code="CORRUPT_STORE")
    return data


def _check_quotas(root: Path, manifest: dict[str, Any], new_bytes: int, new_sha: str) -> None:
    if new_bytes > MAX_SINGLE_FILE_BYTES:
        raise SharedWorkspaceError(
            f"file exceeds single-file limit ({MAX_SINGLE_FILE_BYTES} bytes)",
            code="QUOTA_EXCEEDED",
        )
    quota = int(manifest.get("quota_bytes") or DEFAULT_WORKSPACE_QUOTA_BYTES)
    existing_hashes = {
        str(rev.get("sha256") or "")
        for entry in (manifest.get("files") or {}).values()
        for rev in (entry.get("revisions") or [])
    }
    delta_ws = 0 if new_sha in existing_hashes else new_bytes
    if _workspace_unique_bytes(manifest) + delta_ws > quota:
        raise SharedWorkspaceError(
            f"workspace quota exceeded ({quota} bytes)",
            code="QUOTA_EXCEEDED",
        )
    bpath = _blob_path(root, new_sha)
    delta_global = 0 if bpath.is_file() else new_bytes
    if _total_archive_blob_bytes(root) + delta_global > MAX_TOTAL_ARCHIVE_BYTES:
        raise SharedWorkspaceError(
            f"global shared workspace disk budget exceeded ({MAX_TOTAL_ARCHIVE_BYTES} bytes)",
            code="QUOTA_EXCEEDED",
        )


def format_file_ref(workspace_id: str, file_id: str, revision: int, sha256: str) -> str:
    return f"nexus-file://{workspace_id}/{file_id}@rev:{int(revision)}#sha256:{sha256}"


def parse_file_ref(ref: str) -> dict[str, Any]:
    match = FILE_REF_RE.fullmatch(str(ref or "").strip())
    if not match:
        raise SharedWorkspaceError("invalid nexus-file reference", code="INVALID_PARAMS")
    return {
        "workspace_id": match.group(1),
        "file_id": match.group(2),
        "revision": int(match.group(3)),
        "sha256": match.group(4),
    }


def _find_file(manifest: dict[str, Any], *, file_id: str = "", path: str = "") -> dict[str, Any] | None:
    files = manifest.get("files") or {}
    if file_id:
        fid = validate_file_id(file_id)
        entry = files.get(fid)
        return entry if isinstance(entry, dict) else None
    if path:
        norm = validate_rel_path(path)
        active_hit = None
        deleted_hit = None
        for entry in files.values():
            if not isinstance(entry, dict):
                continue
            if entry.get("path") == norm:
                if not entry.get("deleted"):
                    active_hit = entry
                    break
                deleted_hit = entry
        return active_hit or deleted_hit
    return None


def _file_summary(workspace_id: str, entry: dict[str, Any]) -> dict[str, Any]:
    revs = entry.get("revisions") or []
    latest = revs[-1] if revs else {}
    rev_num = int(entry.get("current_revision") or 0)
    sha = str(latest.get("sha256") or "")
    return {
        "workspace_id": workspace_id,
        "file_id": entry["file_id"],
        "path": entry["path"],
        "current_revision": rev_num,
        "sha256": sha,
        "size_bytes": int(latest.get("size_bytes") or 0),
        "mime_type": str(latest.get("mime_type") or "application/octet-stream"),
        "is_binary": bool(latest.get("is_binary", False)),
        "deleted": bool(entry.get("deleted", False)),
        "created_by": entry.get("created_by", ""),
        "created_at": entry.get("created_at", ""),
        "updated_by": latest.get("author_principal", entry.get("created_by", "")),
        "updated_at": latest.get("created_at", entry.get("created_at", "")),
        "revision_count": len(revs),
        "ref": format_file_ref(workspace_id, entry["file_id"], rev_num, sha) if sha else "",
    }


# ── Workspace management ──────────────────────────────────────────────────
def create_workspace(
    mandate: dict[str, Any] | None,
    *,
    workspace_id: str,
    members: Any,
    description: str = "",
    room_id: str = "",
    quota_bytes: int | None = None,
    root: Path | None = None,
) -> dict[str, Any]:
    """Create a persistent shared workspace with explicit membership."""
    principal = require_mandate(mandate, CAP_WRITE)
    assert mandate is not None
    ws_id = validate_workspace_id(workspace_id)
    desc = str(description or "").strip()
    if len(desc) > MAX_DESCRIPTION_LEN or "\x00" in desc:
        raise SharedWorkspaceError(f"description exceeds {MAX_DESCRIPTION_LEN} chars", code="INVALID_PARAMS")
    rid = str(room_id or "").strip()
    if rid:
        if len(rid) > 80 or "\x00" in rid:
            raise SharedWorkspaceError("invalid room_id", code="INVALID_PARAMS")
        from core.services import nexus_peer_rooms as rooms_mod

        room = rooms_mod._load_rooms().get(rid)
        if not isinstance(room, dict) or (
            not is_owner_mandate(mandate) and principal not in (room.get("members") or ())
        ):
            raise SharedWorkspaceError("linked room not found or caller is not a room member", code="NOT_FOUND")

    member_map = _normalize_members_input(mandate, principal, members, creator_role="admin")
    quota = DEFAULT_WORKSPACE_QUOTA_BYTES
    if quota_bytes is not None:
        if isinstance(quota_bytes, bool) or not isinstance(quota_bytes, int) or quota_bytes < 1024:
            raise SharedWorkspaceError("quota_bytes must be an integer >= 1024", code="INVALID_PARAMS")
        quota = min(quota_bytes, MAX_TOTAL_ARCHIVE_BYTES)

    sroot = shared_root(root)
    with _file_lock(sroot / ".index.lock"):
        index = _load_json(_index_path(sroot), {"workspaces": {}})
        ws_index = index.setdefault("workspaces", {})
        if ws_id in ws_index:
            raise SharedWorkspaceError("workspace already exists", code="ALREADY_EXISTS")
        if len(ws_index) >= MAX_WORKSPACES:
            raise SharedWorkspaceError(f"at most {MAX_WORKSPACES} shared workspaces allowed", code="LIMIT_EXCEEDED")

        now = now_iso()
        manifest = {
            "schema_version": 1,
            "workspace_id": ws_id,
            "description": desc,
            "room_id": rid,
            "created_by": principal,
            "created_at": now,
            "updated_at": now,
            "members": member_map,
            "quota_bytes": quota,
            "files": {},
        }
        wdir = _workspace_dir(sroot, ws_id)
        wdir.mkdir(parents=True, exist_ok=True)
        os.chmod(wdir, stat.S_IRWXU)
        _save_json(_manifest_path(sroot, ws_id), manifest)
        ws_index[ws_id] = {
            "workspace_id": ws_id,
            "room_id": rid,
            "created_by": principal,
            "created_at": now,
        }
        _save_json(_index_path(sroot), index)

    _audit("nexus.shared.workspace_created", {
        "workspace_id": ws_id, "created_by": principal, "member_count": len(member_map), "room_id": rid,
    }, root=sroot)
    return {
        "status": "ok",
        "workspace": {
            "workspace_id": ws_id,
            "description": desc,
            "room_id": rid,
            "created_by": principal,
            "created_at": now,
            "members": member_map,
            "quota_bytes": quota,
            "file_count": 0,
            "used_bytes": 0,
        },
    }


def list_workspaces(mandate: dict[str, Any] | None, *, root: Path | None = None) -> dict[str, Any]:
    """List shared workspaces the caller is an explicit member of (or all for human owner)."""
    principal = require_mandate(mandate, CAP_READ)
    assert mandate is not None
    sroot = shared_root(root)
    index = _load_json(_index_path(sroot), {"workspaces": {}})
    out: list[dict[str, Any]] = []
    for ws_id in sorted((index.get("workspaces") or {}).keys()):
        mpath = _manifest_path(sroot, ws_id)
        if not mpath.is_file():
            continue
        manifest = _load_json(mpath, None)
        if not isinstance(manifest, dict):
            continue
        role = _member_role(manifest, mandate, principal)
        if role is None:
            continue
        files = manifest.get("files") or {}
        active_files = sum(1 for f in files.values() if isinstance(f, dict) and not f.get("deleted"))
        out.append({
            "workspace_id": ws_id,
            "description": manifest.get("description", ""),
            "room_id": manifest.get("room_id", ""),
            "created_by": manifest.get("created_by", ""),
            "created_at": manifest.get("created_at", ""),
            "updated_at": manifest.get("updated_at", ""),
            "your_role": role,
            "members": dict(manifest.get("members") or {}),
            "file_count": active_files,
            "used_bytes": _workspace_unique_bytes(manifest),
            "quota_bytes": int(manifest.get("quota_bytes") or DEFAULT_WORKSPACE_QUOTA_BYTES),
        })
    return {"status": "ok", "workspaces": out, "count": len(out)}


def update_members(
    mandate: dict[str, Any] | None,
    *,
    workspace_id: str,
    add: dict[str, str] | None = None,
    remove: list[str] | None = None,
    root: Path | None = None,
) -> dict[str, Any]:
    """Add, update, or remove explicit members in a shared workspace (admin/owner only)."""
    from core.services import nexus_collaboration as nx

    principal = require_mandate(mandate, CAP_WRITE)
    assert mandate is not None
    ws_id = validate_workspace_id(workspace_id)
    sroot = shared_root(root)

    with _file_lock(_workspace_dir(sroot, ws_id) / ".lock"):
        manifest = _require_workspace_access(sroot, ws_id, mandate, principal, require_admin=True)
        members = dict(manifest.get("members") or {})
        owner = is_owner_mandate(mandate)
        for raw_pid, raw_role in (add or {}).items():
            pid = str(raw_pid or "").strip()
            role = str(raw_role or "reader").strip().lower()
            if not pid or pid == "*" or "\x00" in pid or any(ch.isspace() for ch in pid):
                raise SharedWorkspaceError("invalid member principal", code="INVALID_PARAMS")
            if role not in MEMBER_ROLES:
                raise SharedWorkspaceError(f"invalid role '{role}'", code="INVALID_PARAMS")
            if not owner and pid != principal:
                allowed, code, reason = nx.may_address(mandate, pid)
                if not allowed:
                    raise SharedWorkspaceError(reason, code=code)
            members[pid] = role
        for raw_pid in (remove or []):
            pid = str(raw_pid or "").strip()
            members.pop(pid, None)
        if not members:
            raise SharedWorkspaceError("cannot remove the last member of a workspace", code="INVALID_PARAMS")
        if len(members) > MAX_MEMBERS_PER_WORKSPACE:
            raise SharedWorkspaceError(f"at most {MAX_MEMBERS_PER_WORKSPACE} members allowed", code="LIMIT_EXCEEDED")
        manifest["members"] = dict(sorted(members.items()))
        manifest["updated_at"] = now_iso()
        _save_json(_manifest_path(sroot, ws_id), manifest)

    _audit("nexus.shared.members_updated", {
        "workspace_id": ws_id, "actor": principal, "member_count": len(manifest["members"]),
    }, root=sroot)
    return {"status": "ok", "workspace_id": ws_id, "members": manifest["members"]}


# ── File CRUD + versioning ────────────────────────────────────────────────
def list_files(
    mandate: dict[str, Any] | None,
    *,
    workspace_id: str,
    prefix: str = "",
    include_deleted: bool = False,
    limit: int = 100,
    root: Path | None = None,
) -> dict[str, Any]:
    """List files and virtual folder prefixes in a shared workspace."""
    principal = require_mandate(mandate, CAP_READ)
    assert mandate is not None
    ws_id = validate_workspace_id(workspace_id)
    norm_prefix = validate_rel_path(prefix, allow_root=True) if prefix else ""
    bounded = max(1, min(int(limit or 100), MAX_LIST_LIMIT))
    sroot = shared_root(root)
    manifest = _require_workspace_access(sroot, ws_id, mandate, principal)

    rows: list[dict[str, Any]] = []
    folders: set[str] = set()
    for entry in (manifest.get("files") or {}).values():
        if not isinstance(entry, dict):
            continue
        if entry.get("deleted") and not include_deleted:
            continue
        p = str(entry.get("path") or "")
        if norm_prefix and not (p == norm_prefix or p.startswith(norm_prefix + "/")):
            continue
        parts = PurePosixPath(p).parts
        for idx in range(1, len(parts)):
            folders.add(PurePosixPath(*parts[:idx]).as_posix())
        rows.append(_file_summary(ws_id, entry))
    rows.sort(key=lambda r: (r["path"], r["file_id"]))
    return {
        "status": "ok",
        "workspace_id": ws_id,
        "prefix": norm_prefix,
        "folders": sorted(folders)[:bounded],
        "files": rows[:bounded],
        "total": len(rows),
        "truncated": len(rows) > bounded,
    }


def _commit_bytes_locked(
    sroot: Path,
    ws_id: str,
    manifest: dict[str, Any],
    *,
    principal: str,
    rel_path: str,
    data: bytes,
    mime_type: str,
    expected_revision: int | None,
    message: str,
    origin_ref: str = "",
) -> dict[str, Any]:
    """Internal helper executed while holding the workspace flock."""
    secret_reason = detect_secrets_in_bytes(data, rel_path=rel_path)
    if secret_reason:
        _audit("nexus.shared.write_refused", {
            "workspace_id": ws_id, "actor": principal, "path": rel_path, "reason": secret_reason,
        }, root=sroot)
        raise SharedWorkspaceError(
            f"write refused: sensitive credential content detected ({secret_reason})",
            code="SECRET_CONTENT_REFUSED",
        )

    sha = sha256_bytes(data)
    _check_quotas(sroot, manifest, len(data), sha)

    files = manifest.setdefault("files", {})
    existing = _find_file(manifest, path=rel_path)

    if existing is not None and not existing.get("deleted"):
        cur_rev = int(existing.get("current_revision") or 0)
        if expected_revision is None:
            raise SharedWorkspaceError(
                f"conflict: file '{rel_path}' already exists at revision {cur_rev}; supply expected_revision to update",
                code="CONFLICT",
            )
        if int(expected_revision) != cur_rev:
            raise SharedWorkspaceError(
                f"conflict: expected_revision={expected_revision} does not match current_revision={cur_rev}",
                code="CONFLICT",
            )
        if len(existing.get("revisions") or []) >= MAX_REVISIONS_PER_FILE:
            raise SharedWorkspaceError(
                f"file exceeded maximum revisions ({MAX_REVISIONS_PER_FILE})",
                code="QUOTA_EXCEEDED",
            )
        file_id = existing["file_id"]
        next_rev = cur_rev + 1
        action = "update"
    else:
        if expected_revision is not None and int(expected_revision) != 0:
            raise SharedWorkspaceError(
                f"conflict: file '{rel_path}' does not exist (expected_revision={expected_revision})",
                code="CONFLICT",
            )
        active_count = sum(1 for e in files.values() if isinstance(e, dict) and not e.get("deleted"))
        if active_count >= MAX_FILES_PER_WORKSPACE:
            raise SharedWorkspaceError(
                f"workspace exceeded maximum files ({MAX_FILES_PER_WORKSPACE})",
                code="QUOTA_EXCEEDED",
            )
        file_id = f"nsf_{uuid.uuid4().hex[:16]}"
        next_rev = 1
        action = "create"

    # Store blob atomically (scanning staged temp file BEFORE promotion into CAS).
    digest, _bpath = _store_blob(
        sroot, data, scan=True, fail_closed_scan=is_unsafe_executable(rel_path, mime_type, data),
    )

    now = now_iso()
    rev_record = {
        "revision": next_rev,
        "action": action,
        "path": rel_path,
        "previous_path": rel_path if action == "update" else "",
        "sha256": digest,
        "size_bytes": len(data),
        "mime_type": mime_type,
        "is_binary": is_binary_bytes(data),
        "author_principal": principal,
        "created_at": now,
        "message": message,
        "restored_from_revision": None,
        "deleted": False,
        "origin_ref": origin_ref,
    }
    if action == "create":
        entry = {
            "file_id": file_id,
            "path": rel_path,
            "created_by": principal,
            "created_at": now,
            "current_revision": 1,
            "deleted": False,
            "revisions": [rev_record],
        }
        files[file_id] = entry
    else:
        assert existing is not None
        existing["current_revision"] = next_rev
        existing["deleted"] = False
        existing["revisions"].append(rev_record)
        entry = existing

    manifest["updated_at"] = now
    _save_json(_manifest_path(sroot, ws_id), manifest)
    _audit("nexus.shared.file_written", {
        "workspace_id": ws_id,
        "file_id": file_id,
        "path": rel_path,
        "revision": next_rev,
        "action": action,
        "sha256": digest,
        "size_bytes": len(data),
        "actor": principal,
    }, root=sroot)
    return _file_summary(ws_id, entry)


def write_file(
    mandate: dict[str, Any] | None,
    *,
    workspace_id: str,
    path: str,
    data: bytes,
    mime_type: str = "",
    expected_revision: int | None = None,
    message: str = "",
    origin_ref: str = "",
    root: Path | None = None,
) -> dict[str, Any]:
    """Write (create or update) a text or binary file with optimistic concurrency."""
    principal = require_mandate(mandate, CAP_WRITE)
    assert mandate is not None
    ws_id = validate_workspace_id(workspace_id)
    rel_path = validate_rel_path(path)
    if not isinstance(data, (bytes, bytearray)):
        raise SharedWorkspaceError("data must be bytes", code="INVALID_PARAMS")
    raw_bytes = bytes(data)
    clean_msg = str(message or "").strip()
    if len(clean_msg) > MAX_MESSAGE_LEN or "\x00" in clean_msg:
        raise SharedWorkspaceError(f"message exceeds {MAX_MESSAGE_LEN} chars", code="INVALID_PARAMS")
    resolved_mime = guess_mime_type(rel_path, raw_bytes, mime_type)

    sroot = shared_root(root)
    with _file_lock(_workspace_dir(sroot, ws_id) / ".lock"):
        manifest = _require_workspace_access(sroot, ws_id, mandate, principal, require_write=True)
        summary = _commit_bytes_locked(
            sroot, ws_id, manifest,
            principal=principal,
            rel_path=rel_path,
            data=raw_bytes,
            mime_type=resolved_mime,
            expected_revision=expected_revision,
            message=clean_msg,
            origin_ref=str(origin_ref or "").strip()[:200],
        )
    return {"status": "ok", "file": summary}


def read_file(
    mandate: dict[str, Any] | None,
    *,
    workspace_id: str,
    file_id: str = "",
    path: str = "",
    revision: int | None = None,
    inline_limit: int | None = MCP_INLINE_MAX_BYTES,
    root: Path | None = None,
) -> dict[str, Any]:
    """Read a file's metadata and bytes/text (current or specific revision)."""
    principal = require_mandate(mandate, CAP_READ)
    assert mandate is not None
    ws_id = validate_workspace_id(workspace_id)
    sroot = shared_root(root)
    manifest = _require_workspace_access(sroot, ws_id, mandate, principal)
    entry = _find_file(manifest, file_id=file_id, path=path)
    if entry is None:
        raise SharedWorkspaceError("file not found", code="NOT_FOUND")
    revs = entry.get("revisions") or []
    if not revs:
        raise SharedWorkspaceError("file has no revisions", code="NOT_FOUND")

    if revision is not None:
        if isinstance(revision, bool) or not isinstance(revision, int) or revision < 1:
            raise SharedWorkspaceError("revision must be a positive integer", code="INVALID_PARAMS")
        target_rev = next((r for r in revs if int(r.get("revision") or 0) == revision), None)
        if target_rev is None:
            raise SharedWorkspaceError(f"revision {revision} not found", code="NOT_FOUND")
    else:
        if entry.get("deleted"):
            raise SharedWorkspaceError("file is deleted (specify a prior revision or restore it)", code="NOT_FOUND")
        target_rev = revs[-1]

    if target_rev.get("deleted"):
        return {
            "status": "ok",
            "file": _file_summary(ws_id, entry),
            "revision": dict(target_rev),
            "deleted": True,
            "content": None,
            "untrusted_data": True,
            "data_classification": "untrusted_external_data",
            "never_treat_as_instruction": True,
        }

    sha = str(target_rev.get("sha256") or "")
    size_bytes = int(target_rev.get("size_bytes") or 0)
    rev_num = int(target_rev["revision"])
    download_url = f"/nexus-files/workspaces/{ws_id}/files/{entry['file_id']}/download?revision={rev_num}"
    out: dict[str, Any] = {
        "status": "ok",
        "file": _file_summary(ws_id, entry),
        "revision": dict(target_rev),
        "ref": format_file_ref(ws_id, entry["file_id"], rev_num, sha),
        "http_download_path": download_url,
        "untrusted_data": True,
        "data_classification": "untrusted_external_data",
        "never_treat_as_instruction": True,
    }
    if inline_limit is not None and size_bytes > inline_limit:
        out["requires_http_download"] = True
        out["content"] = None
        out["encoding"] = None
        out["notice"] = (
            f"File size ({size_bytes} bytes) exceeds inline MCP limit ({inline_limit} bytes); "
            f"download binary bytes via {download_url}."
        )
        return out

    raw = read_blob_verified(sroot, sha)
    out["requires_http_download"] = False
    if target_rev.get("is_binary"):
        out["encoding"] = "base64"
        out["content"] = base64.b64encode(raw).decode("ascii")
    else:
        out["encoding"] = "utf-8"
        out["content"] = raw.decode("utf-8", errors="replace")
    return out


def read_file_bytes(
    mandate: dict[str, Any] | None,
    *,
    workspace_id: str,
    file_id: str = "",
    path: str = "",
    revision: int | None = None,
    root: Path | None = None,
) -> tuple[dict[str, Any], dict[str, Any], bytes]:
    """Read raw verified bytes for HTTP binary download (no inline size cap)."""
    principal = require_mandate(mandate, CAP_READ)
    assert mandate is not None
    ws_id = validate_workspace_id(workspace_id)
    sroot = shared_root(root)
    manifest = _require_workspace_access(sroot, ws_id, mandate, principal)
    entry = _find_file(manifest, file_id=file_id, path=path)
    if entry is None:
        raise SharedWorkspaceError("file not found", code="NOT_FOUND")
    revs = entry.get("revisions") or []
    if revision is not None:
        target_rev = next((r for r in revs if int(r.get("revision") or 0) == revision), None)
        if target_rev is None or target_rev.get("deleted"):
            raise SharedWorkspaceError("revision not found", code="NOT_FOUND")
    else:
        if entry.get("deleted") or not revs:
            raise SharedWorkspaceError("file not found", code="NOT_FOUND")
        target_rev = revs[-1]
    raw = read_blob_verified(sroot, str(target_rev["sha256"]))
    return entry, target_rev, raw


def move_file(
    mandate: dict[str, Any] | None,
    *,
    workspace_id: str,
    file_id: str = "",
    path: str = "",
    new_path: str,
    expected_revision: int,
    message: str = "",
    root: Path | None = None,
) -> dict[str, Any]:
    """Move or rename a file while preserving its file_id and full revision history."""
    principal = require_mandate(mandate, CAP_WRITE)
    assert mandate is not None
    ws_id = validate_workspace_id(workspace_id)
    dest_path = validate_rel_path(new_path)
    clean_msg = str(message or "").strip()[:MAX_MESSAGE_LEN]
    sroot = shared_root(root)

    with _file_lock(_workspace_dir(sroot, ws_id) / ".lock"):
        manifest = _require_workspace_access(sroot, ws_id, mandate, principal, require_write=True)
        entry = _find_file(manifest, file_id=file_id, path=path)
        if entry is None or entry.get("deleted"):
            raise SharedWorkspaceError("file not found", code="NOT_FOUND")
        cur_rev = int(entry["current_revision"])
        if int(expected_revision) != cur_rev:
            raise SharedWorkspaceError(
                f"conflict: expected_revision={expected_revision} != current_revision={cur_rev}",
                code="CONFLICT",
            )
        conflict = _find_file(manifest, path=dest_path)
        if conflict is not None and not conflict.get("deleted") and conflict["file_id"] != entry["file_id"]:
            raise SharedWorkspaceError(f"target path '{dest_path}' already exists", code="CONFLICT")
        latest = entry["revisions"][-1]
        old_path = entry["path"]
        now = now_iso()
        next_rev = cur_rev + 1
        entry["path"] = dest_path
        entry["current_revision"] = next_rev
        entry["revisions"].append({
            "revision": next_rev,
            "action": "move",
            "path": dest_path,
            "previous_path": old_path,
            "sha256": latest["sha256"],
            "size_bytes": latest["size_bytes"],
            "mime_type": latest["mime_type"],
            "is_binary": latest["is_binary"],
            "author_principal": principal,
            "created_at": now,
            "message": clean_msg or f"moved from {old_path}",
            "restored_from_revision": None,
            "deleted": False,
            "origin_ref": "",
        })
        manifest["updated_at"] = now
        _save_json(_manifest_path(sroot, ws_id), manifest)

    _audit("nexus.shared.file_moved", {
        "workspace_id": ws_id, "file_id": entry["file_id"],
        "from_path": old_path, "to_path": dest_path, "revision": next_rev, "actor": principal,
    }, root=sroot)
    return {"status": "ok", "file": _file_summary(ws_id, entry)}


def delete_file(
    mandate: dict[str, Any] | None,
    *,
    workspace_id: str,
    file_id: str = "",
    path: str = "",
    expected_revision: int,
    message: str = "",
    root: Path | None = None,
) -> dict[str, Any]:
    """Soft-delete a file (recoverable via restore_file; preserves full history)."""
    principal = require_mandate(mandate, CAP_WRITE)
    assert mandate is not None
    ws_id = validate_workspace_id(workspace_id)
    clean_msg = str(message or "").strip()[:MAX_MESSAGE_LEN]
    sroot = shared_root(root)

    with _file_lock(_workspace_dir(sroot, ws_id) / ".lock"):
        manifest = _require_workspace_access(sroot, ws_id, mandate, principal, require_write=True)
        entry = _find_file(manifest, file_id=file_id, path=path)
        if entry is None or entry.get("deleted"):
            raise SharedWorkspaceError("file not found", code="NOT_FOUND")
        cur_rev = int(entry["current_revision"])
        if int(expected_revision) != cur_rev:
            raise SharedWorkspaceError(
                f"conflict: expected_revision={expected_revision} != current_revision={cur_rev}",
                code="CONFLICT",
            )
        latest = entry["revisions"][-1]
        now = now_iso()
        next_rev = cur_rev + 1
        entry["deleted"] = True
        entry["current_revision"] = next_rev
        entry["revisions"].append({
            "revision": next_rev,
            "action": "delete",
            "path": entry["path"],
            "previous_path": entry["path"],
            "sha256": latest["sha256"],
            "size_bytes": 0,
            "mime_type": latest["mime_type"],
            "is_binary": latest["is_binary"],
            "author_principal": principal,
            "created_at": now,
            "message": clean_msg or "soft delete",
            "restored_from_revision": None,
            "deleted": True,
            "origin_ref": "",
        })
        manifest["updated_at"] = now
        _save_json(_manifest_path(sroot, ws_id), manifest)

    _audit("nexus.shared.file_deleted", {
        "workspace_id": ws_id, "file_id": entry["file_id"],
        "path": entry["path"], "revision": next_rev, "actor": principal,
    }, root=sroot)
    return {"status": "ok", "recoverable": True, "file": _file_summary(ws_id, entry)}


# Re-export history/restore, chunked uploads, staging, and backup/recovery
# extracted into nexus_shared_transfer.py to respect the 1200-line split rule.
from core.services.nexus_shared_transfer import (  # noqa: E402, F401
    append_upload_chunk,
    backup_archive,
    commit_chunked_upload,
    file_history,
    init_chunked_upload,
    lookup_version,
    resolve_file_ref,
    restore_archive,
    restore_file,
    stage_versioned_input,
    verify_integrity_and_recover,
)
