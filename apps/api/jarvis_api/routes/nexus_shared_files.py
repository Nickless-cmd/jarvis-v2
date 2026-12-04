"""Authorized HTTP binary file service + private/public share link endpoints for Nexus Shared Workspaces.

WHY THIS ROUTER EXISTS
----------------------
MCP tool calls transport JSON and should not carry large binary blobs as base64
inside model context. This router exposes the SAME authoritative storage
(``nexus_shared_store``) and link engine (``nexus_shared_links``) over HTTP:

* Authenticated binary upload, chunked upload, and streaming download for
  owner, Jarvis, and authorized external principals (all judged by the same
  verified bearer token and Nexus mandate capabilities).
* Authenticated closed/private link download (``GET /nexus-files/private/{link_id}``)
  with live ongoing authorization check on every request.
* Unauthenticated read-only public link download (``GET/HEAD /nexus-files/public/{token}``)
  with constant-time hashed token lookup, dedicated rate limiting, safe
  attachment + CSP sandbox + nosniff headers, zero directory listing, zero
  arbitrary paths, and zero tokens in logs.
* Owner-only standing public-share mandate governance (``/nexus-files/public-policy``).

Blocking disk I/O is offloaded with ``asyncio.to_thread`` (uvicorn --workers 1).
"""
from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel

from core.services import nexus_collaboration as nx
from core.services import nexus_shared_links as links
from core.services import nexus_shared_store as store
from core.services.nexus_shared_security import SharedWorkspaceError

router = APIRouter(prefix="/nexus-files", tags=["nexus-shared-workspace"])


def _client_ip(request: Request) -> str:
    xff = (request.headers.get("x-forwarded-for") or "").strip()
    if xff:
        last = xff.split(",")[-1].strip()
        if last:
            return last
    return request.client.host if request.client else "unknown"


def _resolve_http_mandate(request: Request) -> dict[str, Any]:
    """Resolve verified caller mandate from middleware-populated request.state.

    Fail-closed:
    - Unauthenticated -> 401.
    - External principal -> `nexus_collaboration.resolve_external(uid)` (mandate only, no role fallback).
    - Internal `jarvis` -> `nexus_collaboration.resolve_principal("jarvis")`.
    - Verified human owner (`role == "owner"`, non-external, uid != "jarvis") -> explicit owner mandate with `is_human_owner=True`.
    - Household `member` / `partner` / `guest` -> ZERO `nexus.shared.*` capabilities -> 403.
    """
    uid = str(getattr(request.state, "jarvis_user_id", "") or "").strip()
    role = str(getattr(request.state, "jarvis_role", "") or "").strip().lower()
    if not uid:
        raise HTTPException(status_code=401, detail="authentication required")

    if nx.er_ekstern_principal(uid) or role == "external_peer":
        mandate = nx.resolve_external(uid)
        if mandate is None:
            raise HTTPException(status_code=403, detail="no active external Nexus mandate")
        return mandate

    if uid == "jarvis":
        mandate = nx.resolve_principal("jarvis")
        if mandate is None:
            raise HTTPException(status_code=403, detail="internal principal unavailable")
        return mandate

    if role == "owner":
        return {
            "principal_id": uid,
            "kind": "human_owner",
            "role": "owner",
            "display_name": "Owner",
            "state": "active",
            "is_human_owner": True,
            "capabilities": frozenset({"*", *store.SHARED_CAPABILITIES}),
        }

    raise HTTPException(status_code=403, detail="principal is not authorized for Nexus shared workspaces")


def _http_error(exc: SharedWorkspaceError) -> HTTPException:
    code_map = {
        "UNAUTHENTICATED": 401,
        "DENIED": 403,
        "OWNER_REQUIRED": 403,
        "PUBLIC_MANDATE_REQUIRED": 403,
        "PUBLIC_MANDATE_EXPIRED": 403,
        "NOT_FOUND": 404,
        "REVOKED": 410,
        "EXPIRED": 410,
        "CONFLICT": 409,
        "ALREADY_EXISTS": 409,
        "QUOTA_EXCEEDED": 413,
        "LIMIT_EXCEEDED": 413,
        "RATE_LIMITED": 429,
        "INVALID_PARAMS": 400,
        "INCOMPLETE_UPLOAD": 400,
        "CHECKSUM_MISMATCH": 400,
        "SECRET_CONTENT_REFUSED": 400,
        "UNSAFE_FILE_TYPE": 400,
        "UNSAFE_ACTIVE_CONTENT": 400,
        "MALWARE_REJECTED": 400,
    }
    status = code_map.get(exc.code, 400)
    return HTTPException(status_code=status, detail={"code": exc.code, "error": str(exc)})


# ── Pydantic request models ───────────────────────────────────────────────
class CreateWorkspaceBody(BaseModel):
    workspace_id: str
    members: list[str] | dict[str, str]
    description: str = ""
    room_id: str = ""
    quota_bytes: int | None = None


class InitUploadBody(BaseModel):
    path: str
    total_size: int
    expected_sha256: str = ""
    expected_revision: int | None = None
    mime_type: str = ""
    message: str = ""


class RestoreBody(BaseModel):
    target_revision: int | None = None
    expected_revision: int | None = None
    message: str = ""


class PrivateLinkBody(BaseModel):
    file_id: str = ""
    path: str = ""
    allowed_principals: list[str] | None = None
    allowed_room_id: str = ""
    target_mode: str = "revision"
    revision: int | None = None
    expires_in_seconds: int = links.DEFAULT_PRIVATE_TTL_S


class PublicLinkBody(BaseModel):
    file_id: str = ""
    path: str = ""
    target_mode: str = "revision"
    revision: int | None = None
    expires_in_seconds: int = links.DEFAULT_PUBLIC_TTL_S


class PublicPolicyBody(BaseModel):
    enabled: bool = True
    principal_id: str | None = None
    allowed_workspaces: list[str] | None = None
    allow_live_links: bool = False
    max_ttl_seconds: int = links.DEFAULT_PUBLIC_TTL_S
    expires_at: str = ""


# ── Authenticated workspace & file endpoints ──────────────────────────────
@router.get("/workspaces")
async def http_list_workspaces(request: Request) -> dict[str, Any]:
    mandate = _resolve_http_mandate(request)
    try:
        return await asyncio.to_thread(store.list_workspaces, mandate)
    except SharedWorkspaceError as exc:
        raise _http_error(exc)


@router.post("/workspaces")
async def http_create_workspace(request: Request, body: CreateWorkspaceBody) -> dict[str, Any]:
    mandate = _resolve_http_mandate(request)
    try:
        return await asyncio.to_thread(
            store.create_workspace,
            mandate,
            workspace_id=body.workspace_id,
            members=body.members,
            description=body.description,
            room_id=body.room_id,
            quota_bytes=body.quota_bytes,
        )
    except SharedWorkspaceError as exc:
        raise _http_error(exc)


@router.get("/workspaces/{workspace_id}/files")
async def http_list_files(
    request: Request,
    workspace_id: str,
    prefix: str = "",
    include_deleted: bool = False,
    limit: int = Query(default=100, ge=1, le=store.MAX_LIST_LIMIT),
) -> dict[str, Any]:
    mandate = _resolve_http_mandate(request)
    try:
        return await asyncio.to_thread(
            store.list_files,
            mandate,
            workspace_id=workspace_id,
            prefix=prefix,
            include_deleted=include_deleted,
            limit=limit,
        )
    except SharedWorkspaceError as exc:
        raise _http_error(exc)


@router.put("/workspaces/{workspace_id}/files")
async def http_upload_file_binary(
    request: Request,
    workspace_id: str,
    path: str = Query(...),
    expected_revision: int | None = Query(default=None),
    message: str = Query(default=""),
    mime_type: str = Query(default=""),
) -> dict[str, Any]:
    """Direct binary HTTP upload (avoids base64 inflation in model context)."""
    mandate = _resolve_http_mandate(request)
    data = await request.body()
    if len(data) > store.MAX_SINGLE_FILE_BYTES:
        raise HTTPException(
            status_code=413,
            detail={"code": "QUOTA_EXCEEDED", "error": f"file exceeds {store.MAX_SINGLE_FILE_BYTES} bytes"},
        )
    resolved_mime = mime_type or (request.headers.get("content-type") or "")
    try:
        return await asyncio.to_thread(
            store.write_file,
            mandate,
            workspace_id=workspace_id,
            path=path,
            data=data,
            mime_type=resolved_mime,
            expected_revision=expected_revision,
            message=message,
        )
    except SharedWorkspaceError as exc:
        raise _http_error(exc)


@router.post("/workspaces/{workspace_id}/uploads")
async def http_init_chunked_upload(
    request: Request,
    workspace_id: str,
    body: InitUploadBody,
) -> dict[str, Any]:
    mandate = _resolve_http_mandate(request)
    try:
        return await asyncio.to_thread(
            store.init_chunked_upload,
            mandate,
            workspace_id=workspace_id,
            path=body.path,
            total_size=body.total_size,
            expected_sha256=body.expected_sha256,
            expected_revision=body.expected_revision,
            mime_type=body.mime_type,
            message=body.message,
        )
    except SharedWorkspaceError as exc:
        raise _http_error(exc)


@router.put("/workspaces/{workspace_id}/uploads/{upload_id}/chunks")
async def http_append_chunk_binary(
    request: Request,
    workspace_id: str,
    upload_id: str,
    offset: int = Query(..., ge=0),
) -> dict[str, Any]:
    del workspace_id
    mandate = _resolve_http_mandate(request)
    chunk = await request.body()
    try:
        return await asyncio.to_thread(
            store.append_upload_chunk,
            mandate,
            upload_id=upload_id,
            offset=offset,
            chunk=chunk,
        )
    except SharedWorkspaceError as exc:
        raise _http_error(exc)


@router.post("/workspaces/{workspace_id}/uploads/{upload_id}/commit")
async def http_commit_chunked_upload(
    request: Request,
    workspace_id: str,
    upload_id: str,
) -> dict[str, Any]:
    del workspace_id
    mandate = _resolve_http_mandate(request)
    try:
        return await asyncio.to_thread(store.commit_chunked_upload, mandate, upload_id=upload_id)
    except SharedWorkspaceError as exc:
        raise _http_error(exc)


@router.get("/workspaces/{workspace_id}/files/{file_id}/download")
async def http_download_file_binary(
    request: Request,
    workspace_id: str,
    file_id: str,
    revision: int | None = Query(default=None, ge=1),
) -> Response:
    """Authenticated binary HTTP download with strict XSS/attachment headers."""
    from core.services.nexus_shared_security import safe_download_headers

    mandate = _resolve_http_mandate(request)
    try:
        entry, rev, raw = await asyncio.to_thread(
            store.read_file_bytes,
            mandate,
            workspace_id=workspace_id,
            file_id=file_id,
            revision=revision,
        )
    except SharedWorkspaceError as exc:
        raise _http_error(exc)
    safe_mime, headers = safe_download_headers(
        entry["path"],
        str(rev.get("mime_type") or ""),
        sha256=str(rev["sha256"]),
        revision=int(rev["revision"]),
        file_id=entry["file_id"],
        public=False,
    )
    return Response(content=raw, media_type=safe_mime, headers=headers)


@router.get("/workspaces/{workspace_id}/files/{file_id}/history")
async def http_file_history(request: Request, workspace_id: str, file_id: str) -> dict[str, Any]:
    mandate = _resolve_http_mandate(request)
    try:
        return await asyncio.to_thread(store.file_history, mandate, workspace_id=workspace_id, file_id=file_id)
    except SharedWorkspaceError as exc:
        raise _http_error(exc)


@router.post("/workspaces/{workspace_id}/files/{file_id}/restore")
async def http_file_restore(
    request: Request,
    workspace_id: str,
    file_id: str,
    body: RestoreBody,
) -> dict[str, Any]:
    mandate = _resolve_http_mandate(request)
    try:
        return await asyncio.to_thread(
            store.restore_file,
            mandate,
            workspace_id=workspace_id,
            file_id=file_id,
            target_revision=body.target_revision,
            expected_revision=body.expected_revision,
            message=body.message,
        )
    except SharedWorkspaceError as exc:
        raise _http_error(exc)


# ── Share link management & download endpoints ────────────────────────────
@router.post("/workspaces/{workspace_id}/links/private")
async def http_create_private_link(
    request: Request,
    workspace_id: str,
    body: PrivateLinkBody,
) -> dict[str, Any]:
    mandate = _resolve_http_mandate(request)
    try:
        return await asyncio.to_thread(
            links.create_private_link,
            mandate,
            workspace_id=workspace_id,
            file_id=body.file_id,
            path=body.path,
            allowed_principals=body.allowed_principals,
            allowed_room_id=body.allowed_room_id,
            target_mode=body.target_mode,
            revision=body.revision,
            expires_in_seconds=body.expires_in_seconds,
        )
    except SharedWorkspaceError as exc:
        raise _http_error(exc)


@router.post("/workspaces/{workspace_id}/links/public")
async def http_create_public_link(
    request: Request,
    workspace_id: str,
    body: PublicLinkBody,
) -> dict[str, Any]:
    mandate = _resolve_http_mandate(request)
    try:
        return await asyncio.to_thread(
            links.create_public_link,
            mandate,
            workspace_id=workspace_id,
            file_id=body.file_id,
            path=body.path,
            target_mode=body.target_mode,
            revision=body.revision,
            expires_in_seconds=body.expires_in_seconds,
        )
    except SharedWorkspaceError as exc:
        raise _http_error(exc)


@router.get("/workspaces/{workspace_id}/links")
async def http_list_links(
    request: Request,
    workspace_id: str,
    include_revoked: bool = False,
) -> dict[str, Any]:
    mandate = _resolve_http_mandate(request)
    try:
        return await asyncio.to_thread(
            links.list_links, mandate, workspace_id=workspace_id, include_revoked=include_revoked
        )
    except SharedWorkspaceError as exc:
        raise _http_error(exc)


@router.post("/links/{link_id}/revoke")
async def http_revoke_link(request: Request, link_id: str) -> dict[str, Any]:
    mandate = _resolve_http_mandate(request)
    try:
        return await asyncio.to_thread(links.revoke_link, mandate, link_id=link_id)
    except SharedWorkspaceError as exc:
        raise _http_error(exc)


@router.get("/private/{link_id}")
async def http_download_private_link(request: Request, link_id: str) -> Response:
    """Closed/private share link download (authenticated + live ongoing recipient/room check)."""
    mandate = _resolve_http_mandate(request)
    try:
        resolved = await asyncio.to_thread(links.resolve_private_link, mandate, link_id=link_id)
    except SharedWorkspaceError as exc:
        raise _http_error(exc)
    return Response(content=resolved["data"], media_type=resolved["media_type"], headers=resolved["headers"])


@router.api_route("/public/{token}", methods=["GET", "HEAD"])
async def http_download_public_link(request: Request, token: str) -> Response:
    """Unauthenticated read-only single-file public share link download.

    * Single path segment only; no directory listing; no arbitrary paths.
    * Constant-time SHA-256 token lookup; raw token is never logged.
    * Dedicated rate limiting + safe attachment/CSP/nosniff headers.
    """
    ip = _client_ip(request)
    try:
        resolved = await asyncio.to_thread(links.resolve_public_link, token, client_ip=ip)
    except SharedWorkspaceError as exc:
        raise _http_error(exc)
    body = b"" if request.method == "HEAD" else resolved["data"]
    return Response(content=body, media_type=resolved["media_type"], headers=resolved["headers"])


# ── Owner-only standing public-share mandate endpoints ────────────────────
@router.get("/public-policy")
async def http_get_public_policy(request: Request) -> dict[str, Any]:
    mandate = _resolve_http_mandate(request)
    try:
        return await asyncio.to_thread(links.get_public_policy, mandate)
    except SharedWorkspaceError as exc:
        raise _http_error(exc)


@router.put("/public-policy")
async def http_set_public_policy(request: Request, body: PublicPolicyBody) -> dict[str, Any]:
    mandate = _resolve_http_mandate(request)
    try:
        return await asyncio.to_thread(
            links.set_public_policy,
            mandate,
            enabled=body.enabled,
            principal_id=body.principal_id,
            allowed_workspaces=body.allowed_workspaces,
            allow_live_links=body.allow_live_links,
            max_ttl_seconds=body.max_ttl_seconds,
            expires_at=body.expires_at,
        )
    except SharedWorkspaceError as exc:
        raise _http_error(exc)


@router.delete("/public-policy/{principal_id}")
async def http_revoke_public_policy(request: Request, principal_id: str) -> dict[str, Any]:
    mandate = _resolve_http_mandate(request)
    try:
        return await asyncio.to_thread(links.revoke_public_policy, mandate, principal_id=principal_id)
    except SharedWorkspaceError as exc:
        raise _http_error(exc)
