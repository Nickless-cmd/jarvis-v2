"""Private and public share links + owner standing public-share mandate for Nexus Shared Workspaces.

HARD BOUNDARIES
---------------
* Access to a file NEVER implies publication rights: ``share_private``,
  ``share_public``, and ``revoke`` are separate capabilities.
* Default private; version-bound by default (``target_mode="revision"``);
  ``target_mode="live"`` only when explicitly requested (and permitted by
  policy for public links).
* Public links require BOTH ``nexus.shared.share_public`` AND an active owner
  standing public-share mandate (unless created directly by the verified human
  owner). Standing policy defaults to DENY ALL.
* Raw public tokens (256-bit random) are returned ONCE on creation and stored
  ONLY as SHA-256 hashes. Tokens are NEVER written to disk in plaintext, NEVER
  returned by list operations, and NEVER emitted to logs or audit events.
* Private links require an authenticated principal and perform a live ongoing
  authorization check (active/unrevoked principal, live explicit recipient or
  live Nexus room membership) on EVERY access.
* Public links are read-only, single-file, rate-limited, safe-header-enforced,
  and refuse secrets, executables, and active web content (HTML/SVG/JS/XML).
* Revocation blocks future access immediately and explicitly states that
  already-downloaded copies are not removed.
"""
from __future__ import annotations

import logging
import threading
import time
import uuid
from collections import deque
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from core.services.nexus_shared_security import (
    SAFE_PUBLIC_TOKEN_RE,
    SharedWorkspaceError,
    check_public_content_safety,
    constant_time_equal,
    ensure_no_symlink_chain,
    generate_share_token,
    hash_share_token,
    now_iso,
    safe_download_headers,
    scan_blob_for_malware,
    validate_file_id,
    validate_link_id,
    validate_workspace_id,
)
from core.services import nexus_shared_store as store

logger = logging.getLogger(__name__)

REVOCATION_NOTICE = (
    "Revoking a share link prevents all future access via this link, "
    "but does not delete copies that recipients have already downloaded."
)

DEFAULT_PRIVATE_TTL_S = 7 * 86400
MAX_PRIVATE_TTL_S = 90 * 86400
DEFAULT_PUBLIC_TTL_S = 3600
MAX_PUBLIC_TTL_S = 30 * 86400
MIN_TTL_S = 10
MAX_LINKS_PER_WORKSPACE = 500
MAX_ALLOWED_PRINCIPALS = 25

# Sliding-window rate limiter for public link access (per token hash & per client IP).
PUBLIC_RATE_LIMIT_MAX = 60
PUBLIC_RATE_LIMIT_WINDOW_S = 60.0

_RATE_LOCK = threading.Lock()
_RATE_BUCKETS: dict[str, deque[float]] = {}


def reset_rate_limits() -> None:
    """Clear in-memory public link rate-limit buckets (for isolated tests)."""
    with _RATE_LOCK:
        _RATE_BUCKETS.clear()


def _check_public_rate_limit(key: str, *, now: float | None = None, limit: int | None = None) -> None:
    ts = time.monotonic() if now is None else float(now)
    cap = PUBLIC_RATE_LIMIT_MAX if limit is None else int(limit)
    with _RATE_LOCK:
        bucket = _RATE_BUCKETS.setdefault(key, deque())
        cutoff = ts - PUBLIC_RATE_LIMIT_WINDOW_S
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= cap:
            raise SharedWorkspaceError("public link rate limit exceeded", code="RATE_LIMITED")
        bucket.append(ts)
        if len(_RATE_BUCKETS) > 4096:
            _RATE_BUCKETS.clear()


def _links_path(root: Path) -> Path:
    return ensure_no_symlink_chain(root, root / "links.json")


def _policy_path(root: Path) -> Path:
    return ensure_no_symlink_chain(root, root / "public_policy.json")


def _load_links(root: Path) -> dict[str, dict[str, Any]]:
    data = store._load_json(_links_path(root), {"links": {}})
    if not isinstance(data, dict) or not isinstance(data.get("links"), dict):
        return {}
    return data["links"]


def _save_links(root: Path, links: dict[str, dict[str, Any]]) -> None:
    store._save_json(_links_path(root), {"schema_version": 1, "links": links})


def _load_policy(root: Path) -> dict[str, Any]:
    default = {"schema_version": 1, "enabled": False, "grants": {}}
    data = store._load_json(_policy_path(root), default)
    if not isinstance(data, dict):
        return default
    if not isinstance(data.get("grants"), dict):
        data["grants"] = {}
    return data


def _save_policy(root: Path, policy: dict[str, Any]) -> None:
    store._save_json(_policy_path(root), policy)


def _parse_iso_ts(value: str) -> float | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:  # malformed ISO-8601 timestamp -> caller treats None as invalid
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.timestamp()


def _require_human_owner(mandate: dict[str, Any] | None) -> str:
    if not store.is_human_owner(mandate):
        raise SharedWorkspaceError(
            "only the verified human owner may manage standing public-share mandates",
            code="OWNER_REQUIRED",
        )
    assert mandate is not None
    return str(mandate.get("principal_id") or "owner").strip()


# ── Owner standing public-share mandate policy ────────────────────────────
def get_public_policy(mandate: dict[str, Any] | None, *, root: Path | None = None) -> dict[str, Any]:
    """Read the standing public-share mandate policy (owner only)."""
    _require_human_owner(mandate)
    sroot = store.shared_root(root)
    return {"status": "ok", "policy": _load_policy(sroot)}


def set_public_policy(
    mandate: dict[str, Any] | None,
    *,
    enabled: bool = True,
    principal_id: str | None = None,
    allowed_workspaces: list[str] | None = None,
    allow_live_links: bool = False,
    max_ttl_seconds: int = DEFAULT_PUBLIC_TTL_S,
    expires_at: str = "",
    root: Path | None = None,
) -> dict[str, Any]:
    """Configure the owner's standing public-share mandate (owner only).

    Standing mandates avoid manual per-share approval for explicitly allowed
    principals and workspaces while keeping default-deny for everything else.
    """
    owner_id = _require_human_owner(mandate)
    sroot = store.shared_root(root)
    if not isinstance(enabled, bool) or not isinstance(allow_live_links, bool):
        raise SharedWorkspaceError("enabled and allow_live_links must be booleans", code="INVALID_PARAMS")
    if isinstance(max_ttl_seconds, bool) or not isinstance(max_ttl_seconds, int):
        raise SharedWorkspaceError("max_ttl_seconds must be an integer", code="INVALID_PARAMS")
    bounded_ttl = max(MIN_TTL_S, min(max_ttl_seconds, MAX_PUBLIC_TTL_S))

    exp_str = str(expires_at or "").strip()
    if exp_str and _parse_iso_ts(exp_str) is None:
        raise SharedWorkspaceError("expires_at must be a valid ISO-8601 UTC timestamp", code="INVALID_PARAMS")

    with store._file_lock(sroot / ".policy.lock"):
        policy = _load_policy(sroot)
        policy["enabled"] = enabled
        policy["updated_by"] = owner_id
        policy["updated_at"] = now_iso()

        if principal_id is not None:
            pid = str(principal_id).strip()
            if not pid or pid == "*" or "\x00" in pid or any(ch.isspace() for ch in pid):
                raise SharedWorkspaceError("principal_id must be a concrete principal id", code="INVALID_PARAMS")
            ws_list: list[str] = []
            for raw_ws in (allowed_workspaces or []):
                if raw_ws == "*":
                    raise SharedWorkspaceError("wildcard workspaces are forbidden in public-share mandate", code="INVALID_PARAMS")
                ws_list.append(validate_workspace_id(raw_ws))
            policy.setdefault("grants", {})[pid] = {
                "principal_id": pid,
                "enabled": True,
                "allowed_workspaces": sorted(set(ws_list)),
                "allow_live_links": allow_live_links,
                "max_ttl_seconds": bounded_ttl,
                "expires_at": exp_str,
                "granted_by": owner_id,
                "updated_at": now_iso(),
            }
        _save_policy(sroot, policy)

    store._audit("nexus.shared.public_policy_updated", {
        "actor": owner_id,
        "enabled": policy["enabled"],
        "target_principal": str(principal_id or ""),
    }, root=sroot)
    return {"status": "ok", "policy": policy}


def revoke_public_policy(
    mandate: dict[str, Any] | None,
    *,
    principal_id: str,
    root: Path | None = None,
) -> dict[str, Any]:
    """Revoke one principal's standing public-share mandate immediately (owner only)."""
    owner_id = _require_human_owner(mandate)
    pid = str(principal_id or "").strip()
    if not pid:
        raise SharedWorkspaceError("principal_id is required", code="INVALID_PARAMS")
    sroot = store.shared_root(root)
    with store._file_lock(sroot / ".policy.lock"):
        policy = _load_policy(sroot)
        existed = pid in (policy.get("grants") or {})
        (policy.get("grants") or {}).pop(pid, None)
        policy["updated_by"] = owner_id
        policy["updated_at"] = now_iso()
        _save_policy(sroot, policy)
    store._audit("nexus.shared.public_policy_revoked", {
        "actor": owner_id, "target_principal": pid, "existed": existed,
    }, root=sroot)
    return {"status": "ok", "revoked": existed, "principal_id": pid}


def _check_standing_public_mandate(
    sroot: Path,
    mandate: dict[str, Any],
    principal: str,
    workspace_id: str,
    *,
    target_mode: str,
    ttl_seconds: int,
    now_ts: float | None = None,
) -> None:
    """Enforce owner's standing public-share mandate for non-human-owner principals."""
    if store.is_human_owner(mandate):
        return
    now = time.time() if now_ts is None else float(now_ts)
    policy = _load_policy(sroot)
    if not policy.get("enabled"):
        store._audit("nexus.shared.public_share_denied", {
            "actor": principal, "workspace_id": workspace_id, "reason": "standing_policy_disabled",
        }, root=sroot)
        raise SharedWorkspaceError(
            "public sharing is disabled: owner standing public-share mandate is required",
            code="PUBLIC_MANDATE_REQUIRED",
        )
    grant = (policy.get("grants") or {}).get(principal)
    if not isinstance(grant, dict) or not grant.get("enabled"):
        store._audit("nexus.shared.public_share_denied", {
            "actor": principal, "workspace_id": workspace_id, "reason": "no_principal_grant",
        }, root=sroot)
        raise SharedWorkspaceError(
            f"principal '{principal}' has no active owner standing public-share mandate",
            code="PUBLIC_MANDATE_REQUIRED",
        )
    exp = _parse_iso_ts(str(grant.get("expires_at") or ""))
    if exp is not None and now > exp:
        store._audit("nexus.shared.public_share_denied", {
            "actor": principal, "workspace_id": workspace_id, "reason": "standing_grant_expired",
        }, root=sroot)
        raise SharedWorkspaceError("standing public-share mandate has expired", code="PUBLIC_MANDATE_EXPIRED")
    if workspace_id not in (grant.get("allowed_workspaces") or ()):
        store._audit("nexus.shared.public_share_denied", {
            "actor": principal, "workspace_id": workspace_id, "reason": "workspace_not_in_grant",
        }, root=sroot)
        raise SharedWorkspaceError(
            f"workspace '{workspace_id}' is not covered by standing public-share mandate",
            code="PUBLIC_MANDATE_REQUIRED",
        )
    if target_mode == "live" and not grant.get("allow_live_links"):
        store._audit("nexus.shared.public_share_denied", {
            "actor": principal, "workspace_id": workspace_id, "reason": "live_links_not_allowed",
        }, root=sroot)
        raise SharedWorkspaceError(
            "live public links are not permitted by the standing public-share mandate",
            code="PUBLIC_MANDATE_REQUIRED",
        )
    max_ttl = int(grant.get("max_ttl_seconds") or DEFAULT_PUBLIC_TTL_S)
    if ttl_seconds > max_ttl:
        raise SharedWorkspaceError(
            f"requested expires_in_seconds ({ttl_seconds}) exceeds standing mandate limit ({max_ttl})",
            code="INVALID_PARAMS",
        )


def _public_link_projection(rec: dict[str, Any]) -> dict[str, Any]:
    """Safe metadata projection for list/create responses. NEVER carries raw token or hash."""
    return {
        "link_id": rec["link_id"],
        "visibility": rec["visibility"],
        "workspace_id": rec["workspace_id"],
        "file_id": rec["file_id"],
        "path": rec["path"],
        "target_mode": rec["target_mode"],
        "bound_revision": rec.get("bound_revision"),
        "bound_sha256": rec.get("bound_sha256", ""),
        "allowed_principals": list(rec.get("allowed_principals") or []),
        "allowed_room_id": rec.get("allowed_room_id", ""),
        "created_by": rec["created_by"],
        "created_at": rec["created_at"],
        "expires_at": rec["expires_at"],
        "revoked": bool(rec.get("revoked", False)),
        "revoked_at": rec.get("revoked_at", ""),
        "revoked_by": rec.get("revoked_by", ""),
        "access_count": int(rec.get("access_count") or 0),
        "private_url": f"/nexus-files/private/{rec['link_id']}" if rec["visibility"] == "private" else "",
    }


def _resolve_target_file_and_revision(
    sroot: Path,
    mandate: dict[str, Any],
    principal: str,
    workspace_id: str,
    *,
    file_id: str,
    path: str,
    target_mode: str,
    revision: int | None,
) -> tuple[dict[str, Any], dict[str, Any], bytes]:
    manifest = store._require_workspace_access(sroot, workspace_id, mandate, principal)
    entry = store._find_file(manifest, file_id=file_id, path=path)
    if entry is None:
        raise SharedWorkspaceError("file not found", code="NOT_FOUND")
    revs = entry.get("revisions") or []
    if not revs:
        raise SharedWorkspaceError("file has no revisions", code="NOT_FOUND")
    if target_mode == "live":
        if entry.get("deleted"):
            raise SharedWorkspaceError("cannot create live link to a deleted file", code="NOT_FOUND")
        target_rev = revs[-1]
    else:
        if revision is not None:
            target_rev = next((r for r in revs if int(r["revision"]) == int(revision)), None)
        else:
            if entry.get("deleted"):
                raise SharedWorkspaceError("file is deleted; specify an explicit prior revision", code="NOT_FOUND")
            target_rev = revs[-1]
        if target_rev is None or target_rev.get("deleted"):
            raise SharedWorkspaceError("target revision not found or deleted", code="NOT_FOUND")
    raw = store.read_blob_verified(sroot, str(target_rev["sha256"]))
    return entry, target_rev, raw


# ── Link creation, listing, revocation ────────────────────────────────────
def create_private_link(
    mandate: dict[str, Any] | None,
    *,
    workspace_id: str,
    file_id: str = "",
    path: str = "",
    allowed_principals: list[str] | None = None,
    allowed_room_id: str = "",
    target_mode: str = "revision",
    revision: int | None = None,
    expires_in_seconds: int = DEFAULT_PRIVATE_TTL_S,
    now_ts: float | None = None,
    root: Path | None = None,
) -> dict[str, Any]:
    """Create a private/closed share link requiring explicit authenticated recipients or room."""
    from core.services import nexus_collaboration as nx
    from core.services import nexus_peer_rooms as rooms_mod

    principal = store.require_mandate(mandate, store.CAP_SHARE_PRIVATE)
    assert mandate is not None
    ws_id = validate_workspace_id(workspace_id)
    mode = str(target_mode or "revision").strip().lower()
    if mode not in ("revision", "live"):
        raise SharedWorkspaceError("target_mode must be 'revision' or 'live'", code="INVALID_PARAMS")
    if isinstance(expires_in_seconds, bool) or not isinstance(expires_in_seconds, int):
        raise SharedWorkspaceError("expires_in_seconds must be an integer", code="INVALID_PARAMS")
    ttl = max(MIN_TTL_S, min(expires_in_seconds, MAX_PRIVATE_TTL_S))

    recipients: list[str] = []
    if allowed_principals is not None:
        if not isinstance(allowed_principals, list):
            raise SharedWorkspaceError("allowed_principals must be a list", code="INVALID_PARAMS")
        for r in allowed_principals:
            if not isinstance(r, str) or not r.strip():
                raise SharedWorkspaceError("every recipient must be a non-empty principal id", code="INVALID_PARAMS")
            pid = r.strip()
            if pid == "*" or "\x00" in pid or any(ch.isspace() for ch in pid):
                raise SharedWorkspaceError("wildcard or invalid recipient is forbidden", code="INVALID_PARAMS")
            if pid not in recipients:
                recipients.append(pid)
    if len(recipients) > MAX_ALLOWED_PRINCIPALS:
        raise SharedWorkspaceError(f"at most {MAX_ALLOWED_PRINCIPALS} recipients", code="LIMIT_EXCEEDED")

    rid = str(allowed_room_id or "").strip()
    if not recipients and not rid:
        raise SharedWorkspaceError(
            "private link requires explicit allowed_principals and/or allowed_room_id",
            code="INVALID_PARAMS",
        )
    owner = store.is_owner_mandate(mandate)
    for pid in recipients:
        if pid != principal and not owner:
            ok, code, reason = nx.may_address(mandate, pid)
            if not ok:
                raise SharedWorkspaceError(reason, code=code)
    if rid:
        room = rooms_mod._load_rooms().get(rid)
        if not isinstance(room, dict) or (not owner and principal not in (room.get("members") or ())):
            raise SharedWorkspaceError("allowed_room_id not found or caller is not a room member", code="NOT_FOUND")

    sroot = store.shared_root(root)
    entry, target_rev, _raw = _resolve_target_file_and_revision(
        sroot, mandate, principal, ws_id,
        file_id=file_id, path=path, target_mode=mode, revision=revision,
    )

    now = time.time() if now_ts is None else float(now_ts)
    exp_iso = datetime.fromtimestamp(now + ttl, tz=UTC).isoformat().replace("+00:00", "Z")
    link_id = f"nsl_{uuid.uuid4().hex[:16]}"
    record = {
        "link_id": link_id,
        "visibility": "private",
        "workspace_id": ws_id,
        "file_id": entry["file_id"],
        "path": entry["path"],
        "target_mode": mode,
        "bound_revision": int(target_rev["revision"]) if mode == "revision" else None,
        "bound_sha256": str(target_rev["sha256"]) if mode == "revision" else "",
        "allowed_principals": sorted(recipients),
        "allowed_room_id": rid,
        "token_hash": "",
        "created_by": principal,
        "created_at": now_iso(),
        "expires_at": exp_iso,
        "expires_ts": now + ttl,
        "revoked": False,
        "revoked_at": "",
        "revoked_by": "",
        "access_count": 0,
    }
    with store._file_lock(sroot / ".links.lock"):
        links = _load_links(sroot)
        ws_links = sum(1 for item in links.values() if item.get("workspace_id") == ws_id and not item.get("revoked"))
        if ws_links >= MAX_LINKS_PER_WORKSPACE:
            raise SharedWorkspaceError("workspace link quota exceeded", code="QUOTA_EXCEEDED")
        links[link_id] = record
        _save_links(sroot, links)

    store._audit("nexus.shared.link_created", {
        "link_id": link_id,
        "visibility": "private",
        "workspace_id": ws_id,
        "file_id": entry["file_id"],
        "target_mode": mode,
        "bound_revision": record["bound_revision"],
        "allowed_principals": record["allowed_principals"],
        "allowed_room_id": rid,
        "actor": principal,
        "expires_at": exp_iso,
    }, root=sroot)
    return {
        "status": "ok",
        "link": _public_link_projection(record),
        "revocation_notice": REVOCATION_NOTICE,
    }


def create_public_link(
    mandate: dict[str, Any] | None,
    *,
    workspace_id: str,
    file_id: str = "",
    path: str = "",
    target_mode: str = "revision",
    revision: int | None = None,
    expires_in_seconds: int = DEFAULT_PUBLIC_TTL_S,
    now_ts: float | None = None,
    root: Path | None = None,
) -> dict[str, Any]:
    """Create an explicit public read-only link (requires share_public capability + standing mandate)."""
    principal = store.require_mandate(mandate, store.CAP_SHARE_PUBLIC)
    assert mandate is not None
    ws_id = validate_workspace_id(workspace_id)
    mode = str(target_mode or "revision").strip().lower()
    if mode not in ("revision", "live"):
        raise SharedWorkspaceError("target_mode must be 'revision' or 'live'", code="INVALID_PARAMS")
    if isinstance(expires_in_seconds, bool) or not isinstance(expires_in_seconds, int):
        raise SharedWorkspaceError("expires_in_seconds must be an integer", code="INVALID_PARAMS")
    ttl = max(MIN_TTL_S, min(expires_in_seconds, MAX_PUBLIC_TTL_S))

    sroot = store.shared_root(root)
    _check_standing_public_mandate(
        sroot, mandate, principal, ws_id,
        target_mode=mode, ttl_seconds=ttl, now_ts=now_ts,
    )

    entry, target_rev, raw = _resolve_target_file_and_revision(
        sroot, mandate, principal, ws_id,
        file_id=file_id, path=path, target_mode=mode, revision=revision,
    )

    # Mandatory content safety gate before public exposure.
    try:
        check_public_content_safety(entry["path"], str(target_rev.get("mime_type") or ""), raw)
        bpath = store._blob_path(sroot, str(target_rev["sha256"]))
        scan_blob_for_malware(bpath, fail_closed=False)
    except SharedWorkspaceError as exc:
        store._audit("nexus.shared.public_share_denied", {
            "actor": principal,
            "workspace_id": ws_id,
            "file_id": entry["file_id"],
            "reason": exc.code,
        }, root=sroot)
        raise

    raw_token = generate_share_token()
    token_hash = hash_share_token(raw_token)
    now = time.time() if now_ts is None else float(now_ts)
    exp_iso = datetime.fromtimestamp(now + ttl, tz=UTC).isoformat().replace("+00:00", "Z")
    link_id = f"nsl_{uuid.uuid4().hex[:16]}"
    record = {
        "link_id": link_id,
        "visibility": "public",
        "workspace_id": ws_id,
        "file_id": entry["file_id"],
        "path": entry["path"],
        "target_mode": mode,
        "bound_revision": int(target_rev["revision"]) if mode == "revision" else None,
        "bound_sha256": str(target_rev["sha256"]) if mode == "revision" else "",
        "allowed_principals": [],
        "allowed_room_id": "",
        "token_hash": token_hash,
        "created_by": principal,
        "created_at": now_iso(),
        "expires_at": exp_iso,
        "expires_ts": now + ttl,
        "revoked": False,
        "revoked_at": "",
        "revoked_by": "",
        "access_count": 0,
    }
    with store._file_lock(sroot / ".links.lock"):
        links = _load_links(sroot)
        ws_links = sum(1 for item in links.values() if item.get("workspace_id") == ws_id and not item.get("revoked"))
        if ws_links >= MAX_LINKS_PER_WORKSPACE:
            raise SharedWorkspaceError("workspace link quota exceeded", code="QUOTA_EXCEEDED")
        links[link_id] = record
        _save_links(sroot, links)

    # NEVER pass raw_token into audit!
    store._audit("nexus.shared.link_created", {
        "link_id": link_id,
        "visibility": "public",
        "workspace_id": ws_id,
        "file_id": entry["file_id"],
        "target_mode": mode,
        "bound_revision": record["bound_revision"],
        "actor": principal,
        "expires_at": exp_iso,
    }, root=sroot)
    return {
        "status": "ok",
        "link": _public_link_projection(record),
        "public_url": f"/nexus-files/public/{raw_token}",
        "token_once": raw_token,
        "token_notice": (  # noqa: literal-credential — user-facing notice, not a secret
            "Save this public URL now; the raw token is hashed server-side and cannot be retrieved again."
        ),
        "revocation_notice": REVOCATION_NOTICE,
    }


def list_links(
    mandate: dict[str, Any] | None,
    *,
    workspace_id: str,
    include_revoked: bool = False,
    root: Path | None = None,
) -> dict[str, Any]:
    """List share links for a shared workspace (metadata only; never raw tokens)."""
    principal = store.require_mandate(mandate, store.CAP_READ)
    assert mandate is not None
    ws_id = validate_workspace_id(workspace_id)
    sroot = store.shared_root(root)
    store._require_workspace_access(sroot, ws_id, mandate, principal)

    links = _load_links(sroot)
    out = []
    for rec in links.values():
        if not isinstance(rec, dict) or rec.get("workspace_id") != ws_id:
            continue
        if rec.get("revoked") and not include_revoked:
            continue
        out.append(_public_link_projection(rec))
    out.sort(key=lambda item: (item["created_at"], item["link_id"]), reverse=True)
    return {"status": "ok", "workspace_id": ws_id, "links": out, "count": len(out)}


def revoke_link(
    mandate: dict[str, Any] | None,
    *,
    link_id: str,
    root: Path | None = None,
) -> dict[str, Any]:
    """Revoke a private or public share link immediately."""
    principal = store.require_mandate(mandate, store.CAP_REVOKE)
    assert mandate is not None
    lid = validate_link_id(link_id)
    sroot = store.shared_root(root)

    with store._file_lock(sroot / ".links.lock"):
        links = _load_links(sroot)
        rec = links.get(lid)
        if not isinstance(rec, dict):
            raise SharedWorkspaceError("share link not found", code="NOT_FOUND")
        ws_id = str(rec["workspace_id"])
        manifest = store._require_workspace_access(sroot, ws_id, mandate, principal)
        role = store._member_role(manifest, mandate, principal)
        if not store.is_human_owner(mandate) and role != "admin" and rec.get("created_by") != principal:
            store._audit("nexus.shared.link_revoke_denied", {
                "link_id": lid, "actor": principal, "reason": "not_creator_or_admin",
            }, root=sroot)
            raise SharedWorkspaceError("only the link creator, workspace admin, or owner may revoke this link", code="DENIED")
        rec["revoked"] = True
        rec["revoked_at"] = now_iso()
        rec["revoked_by"] = principal
        links[lid] = rec
        _save_links(sroot, links)

    store._audit("nexus.shared.link_revoked", {
        "link_id": lid,
        "visibility": rec["visibility"],
        "workspace_id": rec["workspace_id"],
        "file_id": rec["file_id"],
        "actor": principal,
    }, root=sroot)
    return {
        "status": "ok",
        "link": _public_link_projection(rec),
        "revocation_notice": REVOCATION_NOTICE,
    }


# ── Link resolution (private authenticated & public unauthenticated) ──────
def _fetch_link_payload(sroot: Path, rec: dict[str, Any], *, public: bool) -> dict[str, Any]:
    ws_id = str(rec["workspace_id"])
    mpath = store._manifest_path(sroot, ws_id)
    if not mpath.is_file():
        raise SharedWorkspaceError("shared workspace not found", code="NOT_FOUND")
    manifest = store._load_json(mpath, {})
    entry = (manifest.get("files") or {}).get(rec["file_id"])
    if not isinstance(entry, dict):
        raise SharedWorkspaceError("shared file not found", code="NOT_FOUND")
    revs = entry.get("revisions") or []
    if rec.get("target_mode") == "live":
        if entry.get("deleted") or not revs:
            raise SharedWorkspaceError("shared file is no longer available", code="NOT_FOUND")
        target_rev = revs[-1]
    else:
        bound = int(rec.get("bound_revision") or 0)
        target_rev = next((r for r in revs if int(r["revision"]) == bound), None)
        if target_rev is None or target_rev.get("deleted"):
            raise SharedWorkspaceError("bound revision is no longer available", code="NOT_FOUND")

    sha = str(target_rev["sha256"])
    if rec.get("target_mode") == "revision" and rec.get("bound_sha256") and sha != rec["bound_sha256"]:
        raise SharedWorkspaceError("bound revision checksum mismatch", code="CORRUPT_STORE")
    raw = store.read_blob_verified(sroot, sha)
    if public:
        check_public_content_safety(entry["path"], str(target_rev.get("mime_type") or ""), raw)

    safe_mime, headers = safe_download_headers(
        entry["path"],
        str(target_rev.get("mime_type") or ""),
        sha256=sha,
        revision=int(target_rev["revision"]),
        file_id=entry["file_id"],
        public=public,
    )
    return {
        "entry": entry,
        "revision": target_rev,
        "data": raw,
        "media_type": safe_mime,
        "headers": headers,
    }


def resolve_private_link(
    mandate: dict[str, Any] | None,
    *,
    link_id: str,
    now_ts: float | None = None,
    root: Path | None = None,
) -> dict[str, Any]:
    """Resolve a closed/private share link with live ongoing authorization checks."""
    from core.services import nexus_collaboration as nx
    from core.services import nexus_peer_rooms as rooms_mod

    if not isinstance(mandate, dict):
        raise SharedWorkspaceError("authentication required for private link", code="UNAUTHENTICATED")
    principal = str(mandate.get("principal_id") or "").strip()
    if not principal:
        raise SharedWorkspaceError("authentication required for private link", code="UNAUTHENTICATED")

    sroot = store.shared_root(root)
    # Ongoing check: verify caller is still active / not revoked.
    if not store.is_human_owner(mandate):
        if nx.resolve_principal(principal) is None:
            store._audit("nexus.shared.link_access_denied", {
                "link_id": str(link_id), "actor": principal, "reason": "principal_inactive_or_revoked",
            }, root=sroot)
            raise SharedWorkspaceError("principal is inactive or revoked", code="DENIED")

    lid = validate_link_id(link_id)
    now = time.time() if now_ts is None else float(now_ts)

    with store._file_lock(sroot / ".links.lock"):
        links = _load_links(sroot)
        rec = links.get(lid)
        if not isinstance(rec, dict) or rec.get("visibility") != "private":
            store._audit("nexus.shared.link_access_denied", {
                "link_id": lid, "actor": principal, "reason": "not_found",
            }, root=sroot)
            raise SharedWorkspaceError("share link not found", code="NOT_FOUND")
        if rec.get("revoked"):
            store._audit("nexus.shared.link_access_denied", {
                "link_id": lid, "actor": principal, "reason": "revoked",
            }, root=sroot)
            raise SharedWorkspaceError("share link has been revoked", code="REVOKED")
        if now > float(rec.get("expires_ts") or 0):
            store._audit("nexus.shared.link_access_denied", {
                "link_id": lid, "actor": principal, "reason": "expired",
            }, root=sroot)
            raise SharedWorkspaceError("share link has expired", code="EXPIRED")

        # Ongoing check: if creator was an external principal and is now revoked, fail closed.
        creator = str(rec.get("created_by") or "")
        if creator.startswith("external:") and nx.resolve_external(creator) is None:
            store._audit("nexus.shared.link_access_denied", {
                "link_id": lid, "actor": principal, "reason": "creator_revoked",
            }, root=sroot)
            raise SharedWorkspaceError("share link creator is no longer active", code="DENIED")

        # Live recipient/group authorization check.
        authorized = store.is_human_owner(mandate) or principal in (rec.get("allowed_principals") or ())
        rid = str(rec.get("allowed_room_id") or "")
        if not authorized and rid:
            room = rooms_mod._load_rooms().get(rid)
            if isinstance(room, dict) and room.get("state") == "active" and principal in (room.get("members") or ()):
                authorized = True
        if not authorized:
            store._audit("nexus.shared.link_access_denied", {
                "link_id": lid, "actor": principal, "reason": "recipient_not_authorized",
            }, root=sroot)
            raise SharedWorkspaceError("caller is not authorized for this private share link", code="DENIED")

        payload = _fetch_link_payload(sroot, rec, public=False)
        rec["access_count"] = int(rec.get("access_count") or 0) + 1
        links[lid] = rec
        _save_links(sroot, links)

    store._audit("nexus.shared.link_accessed", {
        "link_id": lid,
        "visibility": "private",
        "workspace_id": rec["workspace_id"],
        "file_id": rec["file_id"],
        "revision": payload["revision"]["revision"],
        "sha256": payload["revision"]["sha256"],
        "actor": principal,
    }, root=sroot)
    return {"status": "ok", "link": _public_link_projection(rec), **payload}


def resolve_public_link(
    token: str,
    *,
    client_ip: str = "",
    now_ts: float | None = None,
    rate_limit_max: int | None = None,
    root: Path | None = None,
) -> dict[str, Any]:
    """Resolve an unauthenticated public share link by raw token (NEVER logged!)."""
    sroot = store.shared_root(root)
    ip_key = f"ip:{str(client_ip or 'unknown')[:64]}"
    _check_public_rate_limit(ip_key, limit=rate_limit_max)

    raw = str(token or "").strip()
    if not SAFE_PUBLIC_TOKEN_RE.fullmatch(raw):
        store._audit("nexus.shared.link_access_denied", {
            "visibility": "public", "reason": "malformed_token",
        }, root=sroot)
        raise SharedWorkspaceError("share link not found", code="NOT_FOUND")

    want_hash = hash_share_token(raw)
    _check_public_rate_limit(f"tok:{want_hash[:16]}", limit=rate_limit_max)

    now = time.time() if now_ts is None else float(now_ts)
    with store._file_lock(sroot / ".links.lock"):
        links = _load_links(sroot)
        matched_id = ""
        matched_rec: dict[str, Any] | None = None
        for lid, rec in links.items():
            if not isinstance(rec, dict) or rec.get("visibility") != "public":
                continue
            stored_hash = str(rec.get("token_hash") or "")
            if stored_hash and constant_time_equal(stored_hash, want_hash):
                matched_id = lid
                matched_rec = rec
                break

        if matched_rec is None:
            store._audit("nexus.shared.link_access_denied", {
                "visibility": "public", "reason": "not_found",
            }, root=sroot)
            raise SharedWorkspaceError("share link not found", code="NOT_FOUND")

        if matched_rec.get("revoked"):
            store._audit("nexus.shared.link_access_denied", {
                "link_id": matched_id, "visibility": "public", "reason": "revoked",
            }, root=sroot)
            raise SharedWorkspaceError("share link has been revoked", code="REVOKED")

        if now > float(matched_rec.get("expires_ts") or 0):
            store._audit("nexus.shared.link_access_denied", {
                "link_id": matched_id, "visibility": "public", "reason": "expired",
            }, root=sroot)
            raise SharedWorkspaceError("share link has expired", code="EXPIRED")

        payload = _fetch_link_payload(sroot, matched_rec, public=True)
        matched_rec["access_count"] = int(matched_rec.get("access_count") or 0) + 1
        links[matched_id] = matched_rec
        _save_links(sroot, links)

    # Audit event carries link_id + hash of file, NEVER raw token!
    store._audit("nexus.shared.link_accessed", {
        "link_id": matched_id,
        "visibility": "public",
        "workspace_id": matched_rec["workspace_id"],
        "file_id": matched_rec["file_id"],
        "revision": payload["revision"]["revision"],
        "sha256": payload["revision"]["sha256"],
        "actor": "anonymous",
    }, root=sroot)
    return {"status": "ok", "link": _public_link_projection(matched_rec), **payload}
