"""Closed Nexus gateway operation table for Shared Workspaces and Share Links.

Lifted into ``core/services/nexus_operations.py`` and bound 1-to-1 against
``core/services/mcp_capabilities.py`` (``OPERATION_CAPABILITIES``). No new
top-level MCP tools are added: external principals, Jarvis, and owner reach
every operation through the existing ``nexus_discover``, ``nexus_read``, and
``nexus_act`` gateway doors.

Inline MCP payloads are capped at ``MCP_INLINE_MAX_BYTES`` (256 KiB) to avoid
inflating model context with large base64 blobs; larger files use the
authorized binary HTTP service under ``/nexus-files/...`` or chunked uploads.
"""
from __future__ import annotations

import base64
from typing import Any

from core.services.nexus_operation_contract import Operation
from core.services import nexus_shared_links as links
from core.services import nexus_shared_store as store
from core.services.nexus_shared_security import SharedWorkspaceError


def _params(raw: Any) -> dict[str, Any]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise SharedWorkspaceError("params must be an object", code="INVALID_PARAMS")
    return raw


def _decode_content(p: dict[str, Any], *, max_bytes: int) -> bytes:
    encoding = str(p.get("encoding") or "utf-8").strip().lower()
    raw = p.get("content")
    if not isinstance(raw, str):
        raise SharedWorkspaceError("content must be a string", code="INVALID_PARAMS")
    if encoding == "utf-8":
        data = raw.encode("utf-8")
    elif encoding == "base64":
        try:
            data = base64.b64decode(raw.encode("ascii"), validate=True)
        except Exception as exc:
            raise SharedWorkspaceError("invalid base64 content", code="INVALID_PARAMS") from exc
    else:
        raise SharedWorkspaceError("encoding must be 'utf-8' or 'base64'", code="INVALID_PARAMS")
    if len(data) > max_bytes:
        raise SharedWorkspaceError(
            f"inline payload exceeds MCP limit ({max_bytes} bytes); use chunked upload or HTTP binary upload",
            code="LIMIT_EXCEEDED",
        )
    return data


def _op_workspace_create(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    p = _params(params)
    return store.create_workspace(
        mandate,
        workspace_id=p.get("workspace_id", ""),
        members=p.get("members"),
        description=p.get("description", ""),
        room_id=p.get("room_id", ""),
        quota_bytes=p.get("quota_bytes"),
    )


def _op_workspace_list(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    _params(params)
    return store.list_workspaces(mandate)


def _op_workspace_members(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    p = _params(params)
    return store.update_members(
        mandate,
        workspace_id=p.get("workspace_id", ""),
        add=p.get("add"),
        remove=p.get("remove"),
    )


def _op_file_list(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    p = _params(params)
    return store.list_files(
        mandate,
        workspace_id=p.get("workspace_id", ""),
        prefix=p.get("prefix", ""),
        include_deleted=bool(p.get("include_deleted", False)),
        limit=int(p.get("limit") or 100),
    )


def _op_file_read(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    p = _params(params)
    return store.read_file(
        mandate,
        workspace_id=p.get("workspace_id", ""),
        file_id=p.get("file_id", ""),
        path=p.get("path", ""),
        revision=p.get("revision"),
        inline_limit=store.MCP_INLINE_MAX_BYTES,
    )


def _op_file_write(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    p = _params(params)
    data = _decode_content(p, max_bytes=store.MCP_INLINE_MAX_BYTES)
    return store.write_file(
        mandate,
        workspace_id=p.get("workspace_id", ""),
        path=p.get("path", ""),
        data=data,
        mime_type=p.get("mime_type", ""),
        expected_revision=p.get("expected_revision"),
        message=p.get("message", ""),
        origin_ref=p.get("origin_ref", ""),
    )


def _op_file_move(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    p = _params(params)
    exp = p.get("expected_revision")
    if isinstance(exp, bool) or not isinstance(exp, int):
        raise SharedWorkspaceError("expected_revision integer is required", code="INVALID_PARAMS")
    return store.move_file(
        mandate,
        workspace_id=p.get("workspace_id", ""),
        file_id=p.get("file_id", ""),
        path=p.get("path", ""),
        new_path=p.get("new_path", ""),
        expected_revision=exp,
        message=p.get("message", ""),
    )


def _op_file_delete(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    p = _params(params)
    exp = p.get("expected_revision")
    if isinstance(exp, bool) or not isinstance(exp, int):
        raise SharedWorkspaceError("expected_revision integer is required", code="INVALID_PARAMS")
    return store.delete_file(
        mandate,
        workspace_id=p.get("workspace_id", ""),
        file_id=p.get("file_id", ""),
        path=p.get("path", ""),
        expected_revision=exp,
        message=p.get("message", ""),
    )


def _op_file_history(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    p = _params(params)
    return store.file_history(
        mandate,
        workspace_id=p.get("workspace_id", ""),
        file_id=p.get("file_id", ""),
        path=p.get("path", ""),
    )


def _op_file_version(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    p = _params(params)
    return store.lookup_version(
        mandate,
        workspace_id=p.get("workspace_id", ""),
        file_id=p.get("file_id", ""),
        path=p.get("path", ""),
        revision=p.get("revision"),
        sha256=p.get("sha256", ""),
        include_content=bool(p.get("include_content", False)),
    )


def _op_file_restore(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    p = _params(params)
    return store.restore_file(
        mandate,
        workspace_id=p.get("workspace_id", ""),
        file_id=p.get("file_id", ""),
        path=p.get("path", ""),
        target_revision=p.get("target_revision"),
        expected_revision=p.get("expected_revision"),
        message=p.get("message", ""),
    )


def _op_file_ref(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    p = _params(params)
    return store.resolve_file_ref(mandate, ref=p.get("ref", ""))


def _op_file_stage_input(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    p = _params(params)
    rev = p.get("revision")
    if isinstance(rev, bool) or not isinstance(rev, int) or rev < 1:
        raise SharedWorkspaceError("revision must be a positive integer", code="INVALID_PARAMS")
    return store.stage_versioned_input(
        mandate,
        workspace_id=p.get("workspace_id", ""),
        file_id=p.get("file_id", ""),
        revision=rev,
        target_private_workspace_id=p.get("target_private_workspace_id", ""),
    )


def _op_upload_init(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    p = _params(params)
    return store.init_chunked_upload(
        mandate,
        workspace_id=p.get("workspace_id", ""),
        path=p.get("path", ""),
        total_size=p.get("total_size"),
        expected_sha256=p.get("expected_sha256", ""),
        expected_revision=p.get("expected_revision"),
        mime_type=p.get("mime_type", ""),
        message=p.get("message", ""),
    )


def _op_upload_chunk(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    p = _params(params)
    raw = p.get("chunk_base64")
    if not isinstance(raw, str):
        raise SharedWorkspaceError("chunk_base64 must be a base64 string", code="INVALID_PARAMS")
    try:
        chunk_bytes = base64.b64decode(raw.encode("ascii"), validate=True)
    except Exception as exc:
        raise SharedWorkspaceError("invalid base64 in chunk_base64", code="INVALID_PARAMS") from exc
    if len(chunk_bytes) > store.MCP_MAX_CHUNK_BYTES:
        raise SharedWorkspaceError(
            f"MCP chunk exceeds {store.MCP_MAX_CHUNK_BYTES} bytes",
            code="LIMIT_EXCEEDED",
        )
    return store.append_upload_chunk(
        mandate,
        upload_id=p.get("upload_id", ""),
        offset=p.get("offset"),
        chunk=chunk_bytes,
    )


def _op_upload_commit(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    p = _params(params)
    return store.commit_chunked_upload(mandate, upload_id=p.get("upload_id", ""))


def _op_link_create_private(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    p = _params(params)
    return links.create_private_link(
        mandate,
        workspace_id=p.get("workspace_id", ""),
        file_id=p.get("file_id", ""),
        path=p.get("path", ""),
        allowed_principals=p.get("allowed_principals"),
        allowed_room_id=p.get("allowed_room_id", ""),
        target_mode=p.get("target_mode", "revision"),
        revision=p.get("revision"),
        expires_in_seconds=p.get("expires_in_seconds", links.DEFAULT_PRIVATE_TTL_S),
    )


def _op_link_create_public(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    p = _params(params)
    return links.create_public_link(
        mandate,
        workspace_id=p.get("workspace_id", ""),
        file_id=p.get("file_id", ""),
        path=p.get("path", ""),
        target_mode=p.get("target_mode", "revision"),
        revision=p.get("revision"),
        expires_in_seconds=p.get("expires_in_seconds", links.DEFAULT_PUBLIC_TTL_S),
    )


def _op_link_list(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    p = _params(params)
    return links.list_links(
        mandate,
        workspace_id=p.get("workspace_id", ""),
        include_revoked=bool(p.get("include_revoked", False)),
    )


def _op_link_revoke(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    p = _params(params)
    return links.revoke_link(mandate, link_id=p.get("link_id", ""))


def _schema(props: dict[str, Any], *, required: list[str] | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {"type": "object", "properties": props, "additionalProperties": False}
    if required:
        out["required"] = required
    return out


def _op(
    op_id: str,
    summary: str,
    capability: str,
    *,
    mutation: bool,
    boundary: str,
    service: str,
    evidence: str,
    input_schema: dict[str, Any],
    limits: dict[str, Any] | None = None,
    load: Any,
) -> Operation:
    return Operation(
        id=op_id,
        version="1",
        domain="shared_workspace",
        summary=summary,
        capability=capability,
        mutation=mutation,
        approval="none",
        object_boundary=boundary,
        service=service,
        evidence=evidence,
        input_schema=input_schema,
        output_schema={"type": "object"},
        limits=limits or {},
        status="tested",
        load=load,
    )


_WS_ID = {"type": "string", "pattern": "^[a-z0-9][a-z0-9_-]{0,63}$"}
_FILE_ID = {"type": "string", "pattern": "^nsf_[a-f0-9]{16}$"}
_LINK_ID = {"type": "string", "pattern": "^nsl_[a-f0-9]{16}$"}
_UPLOAD_ID = {"type": "string", "pattern": "^nsu_[a-f0-9]{16}$"}
_PATH = {"type": "string", "maxLength": 240}

OPERATIONS: dict[str, Operation] = {
    op.id: op
    for op in [
        _op(
            "shared.workspace.create",
            "Create a persistent shared Nexus workspace with explicit membership",
            store.CAP_WRITE,
            mutation=True,
            boundary="isolated shared_workspaces root; explicit members bounded by caller mandate; never repo or private workspaces",
            service="nexus_shared_store.create_workspace",
            evidence="atomic workspace manifest + audit event",
            input_schema=_schema({
                "workspace_id": _WS_ID,
                "members": {"oneOf": [{"type": "array"}, {"type": "object"}]},
                "description": {"type": "string", "maxLength": store.MAX_DESCRIPTION_LEN},
                "room_id": {"type": "string", "maxLength": 80},
                "quota_bytes": {"type": "integer", "minimum": 1024},
            }, required=["workspace_id", "members"]),
            limits={"max_workspaces": store.MAX_WORKSPACES, "max_members": store.MAX_MEMBERS_PER_WORKSPACE},
            load=_op_workspace_create,
        ),
        _op(
            "shared.workspace.list",
            "List shared Nexus workspaces you are an explicit member of",
            store.CAP_READ,
            mutation=False,
            boundary="only shared workspaces where caller is an explicit member (or all for human owner)",
            service="nexus_shared_store.list_workspaces",
            evidence="workspace metadata + quota usage",
            input_schema=_schema({}),
            load=_op_workspace_list,
        ),
        _op(
            "shared.workspace.members",
            "Add, update or remove explicit members of a shared workspace (admin/owner only)",
            store.CAP_WRITE,
            mutation=True,
            boundary="explicit principal ids only; wildcards forbidden; bounded by caller mandate",
            service="nexus_shared_store.update_members",
            evidence="updated member map + audit event",
            input_schema=_schema({
                "workspace_id": _WS_ID,
                "add": {"type": "object"},
                "remove": {"type": "array", "items": {"type": "string"}},
            }, required=["workspace_id"]),
            load=_op_workspace_members,
        ),
        _op(
            "shared.file.list",
            "List folders and files in a shared workspace",
            store.CAP_READ,
            mutation=False,
            boundary="explicit workspace members only; anti-probing NOT_FOUND for non-members",
            service="nexus_shared_store.list_files",
            evidence="file_id, path, revision, sha256, size_bytes, author metadata",
            input_schema=_schema({
                "workspace_id": _WS_ID,
                "prefix": _PATH,
                "include_deleted": {"type": "boolean"},
                "limit": {"type": "integer", "minimum": 1, "maximum": store.MAX_LIST_LIMIT},
            }, required=["workspace_id"]),
            limits={"max_entries": store.MAX_LIST_LIMIT},
            load=_op_file_list,
        ),
        _op(
            "shared.file.read",
            "Read a text or small binary file (or HTTP download pointer for large files) from a shared workspace",
            store.CAP_READ,
            mutation=False,
            boundary="explicit members only; SHA-256 verified CAS read; content tagged as untrusted external data",
            service="nexus_shared_store.read_file",
            evidence="revision metadata + SHA-256 + content or http_download_path",
            input_schema=_schema({
                "workspace_id": _WS_ID,
                "file_id": _FILE_ID,
                "path": _PATH,
                "revision": {"type": "integer", "minimum": 1},
            }, required=["workspace_id"]),
            limits={"mcp_inline_max_bytes": store.MCP_INLINE_MAX_BYTES},
            load=_op_file_read,
        ),
        _op(
            "shared.file.write",
            "Create or update a file in a shared workspace with optimistic revision conflict control",
            store.CAP_WRITE,
            mutation=True,
            boundary="editor/admin members only; CAS 0600 atomic write; secrets refused; expected_revision required on update",
            service="nexus_shared_store.write_file",
            evidence="file_id + new revision + SHA-256 + audit event",
            input_schema=_schema({
                "workspace_id": _WS_ID,
                "path": _PATH,
                "content": {"type": "string"},
                "encoding": {"type": "string", "enum": ["utf-8", "base64"]},
                "mime_type": {"type": "string", "maxLength": 120},
                "expected_revision": {"type": "integer", "minimum": 0},
                "message": {"type": "string", "maxLength": store.MAX_MESSAGE_LEN},
                "origin_ref": {"type": "string", "maxLength": 200},
            }, required=["workspace_id", "path", "content"]),
            limits={"mcp_inline_max_bytes": store.MCP_INLINE_MAX_BYTES, "max_file_bytes": store.MAX_SINGLE_FILE_BYTES},
            load=_op_file_write,
        ),
        _op(
            "shared.file.move",
            "Move or rename a file while preserving its stable file_id and revision history",
            store.CAP_WRITE,
            mutation=True,
            boundary="editor/admin members only; expected_revision conflict control",
            service="nexus_shared_store.move_file",
            evidence="new revision with previous_path + audit event",
            input_schema=_schema({
                "workspace_id": _WS_ID,
                "file_id": _FILE_ID,
                "path": _PATH,
                "new_path": _PATH,
                "expected_revision": {"type": "integer", "minimum": 1},
                "message": {"type": "string", "maxLength": store.MAX_MESSAGE_LEN},
            }, required=["workspace_id", "new_path", "expected_revision"]),
            load=_op_file_move,
        ),
        _op(
            "shared.file.delete",
            "Soft-delete a file (recoverable via shared.file.restore; history preserved)",
            store.CAP_WRITE,
            mutation=True,
            boundary="editor/admin members only; creates tombstone revision; expected_revision required",
            service="nexus_shared_store.delete_file",
            evidence="tombstone revision + recoverable=true + audit event",
            input_schema=_schema({
                "workspace_id": _WS_ID,
                "file_id": _FILE_ID,
                "path": _PATH,
                "expected_revision": {"type": "integer", "minimum": 1},
                "message": {"type": "string", "maxLength": store.MAX_MESSAGE_LEN},
            }, required=["workspace_id", "expected_revision"]),
            load=_op_file_delete,
        ),
        _op(
            "shared.file.history",
            "Inspect full immutable revision history and authorship of a shared file",
            store.CAP_READ,
            mutation=False,
            boundary="explicit workspace members only",
            service="nexus_shared_store.file_history",
            evidence="ordered revision list with action, author, timestamp and SHA-256",
            input_schema=_schema({
                "workspace_id": _WS_ID,
                "file_id": _FILE_ID,
                "path": _PATH,
            }, required=["workspace_id"]),
            load=_op_file_history,
        ),
        _op(
            "shared.file.version",
            "Look up one specific revision by revision number or SHA-256 hash",
            store.CAP_READ,
            mutation=False,
            boundary="explicit workspace members only; SHA-256 verified",
            service="nexus_shared_store.lookup_version",
            evidence="exact revision metadata + canonical nexus-file ref",
            input_schema=_schema({
                "workspace_id": _WS_ID,
                "file_id": _FILE_ID,
                "path": _PATH,
                "revision": {"type": "integer", "minimum": 1},
                "sha256": {"type": "string", "pattern": "^[a-f0-9]{64}$"},
                "include_content": {"type": "boolean"},
            }, required=["workspace_id"]),
            load=_op_file_version,
        ),
        _op(
            "shared.file.restore",
            "Restore a prior file revision or soft-deleted file as a NEW revision",
            store.CAP_RESTORE,
            mutation=True,
            boundary="requires separate nexus.shared.restore capability + editor/admin membership; preserves history",
            service="nexus_shared_store.restore_file",
            evidence="new revision pointing to verified CAS blob + restored_from_revision + audit event",
            input_schema=_schema({
                "workspace_id": _WS_ID,
                "file_id": _FILE_ID,
                "path": _PATH,
                "target_revision": {"type": "integer", "minimum": 1},
                "expected_revision": {"type": "integer", "minimum": 1},
                "message": {"type": "string", "maxLength": store.MAX_MESSAGE_LEN},
            }, required=["workspace_id"]),
            load=_op_file_restore,
        ),
        _op(
            "shared.file.ref",
            "Resolve and verify a canonical nexus-file://<ws>/<file_id>@rev:<n>#sha256:<hash> reference",
            store.CAP_READ,
            mutation=False,
            boundary="explicit workspace members only; verifies SHA-256 matches stored revision",
            service="nexus_shared_store.resolve_file_ref",
            evidence="verified=true + immutable revision record",
            input_schema=_schema({"ref": {"type": "string", "maxLength": 240}}, required=["ref"]),
            load=_op_file_ref,
        ),
        _op(
            "shared.file.stage_input",
            "Copy ONE explicit immutable file revision into your own private isolated workspace under inputs/",
            store.CAP_READ,
            mutation=True,
            boundary="also requires nexus.workspace.write; shared workspace is never mounted into any execution sandbox",
            service="nexus_shared_store.stage_versioned_input",
            evidence="0600 staged copy + provenance manifest in caller's own private workspace",
            input_schema=_schema({
                "workspace_id": _WS_ID,
                "file_id": _FILE_ID,
                "revision": {"type": "integer", "minimum": 1},
                "target_private_workspace_id": _WS_ID,
            }, required=["workspace_id", "file_id", "revision", "target_private_workspace_id"]),
            load=_op_file_stage_input,
        ),
        _op(
            "shared.upload.init",
            "Initialize a chunked upload session for binary or larger files",
            store.CAP_WRITE,
            mutation=True,
            boundary="editor/admin members only; bounded by single-file and workspace quotas",
            service="nexus_shared_store.init_chunked_upload",
            evidence="upload_id + chunk limits",
            input_schema=_schema({
                "workspace_id": _WS_ID,
                "path": _PATH,
                "total_size": {"type": "integer", "minimum": 0, "maximum": store.MAX_SINGLE_FILE_BYTES},
                "expected_sha256": {"type": "string", "pattern": "^[a-f0-9]{64}$"},
                "expected_revision": {"type": "integer", "minimum": 0},
                "mime_type": {"type": "string", "maxLength": 120},
                "message": {"type": "string", "maxLength": store.MAX_MESSAGE_LEN},
            }, required=["workspace_id", "path", "total_size"]),
            limits={"max_file_bytes": store.MAX_SINGLE_FILE_BYTES, "mcp_max_chunk_bytes": store.MCP_MAX_CHUNK_BYTES},
            load=_op_upload_init,
        ),
        _op(
            "shared.upload.chunk",
            "Append one sequential base64 chunk to your own active chunked upload session",
            store.CAP_WRITE,
            mutation=True,
            boundary="upload session creator only; sequential offset verification",
            service="nexus_shared_store.append_upload_chunk",
            evidence="received_bytes + remaining_bytes",
            input_schema=_schema({
                "upload_id": _UPLOAD_ID,
                "offset": {"type": "integer", "minimum": 0},
                "chunk_base64": {"type": "string"},
            }, required=["upload_id", "offset", "chunk_base64"]),
            limits={"mcp_max_chunk_bytes": store.MCP_MAX_CHUNK_BYTES},
            load=_op_upload_chunk,
        ),
        _op(
            "shared.upload.commit",
            "Verify SHA-256 and security checks, then atomically commit a completed chunked upload",
            store.CAP_WRITE,
            mutation=True,
            boundary="upload session creator only; atomic CAS + expected_revision check",
            service="nexus_shared_store.commit_chunked_upload",
            evidence="file_id + revision + SHA-256 + audit event",
            input_schema=_schema({"upload_id": _UPLOAD_ID}, required=["upload_id"]),
            load=_op_upload_commit,
        ),
        _op(
            "shared.link.create_private",
            "Create a private/closed share link for explicit authenticated recipients or a Nexus room",
            store.CAP_SHARE_PRIVATE,
            mutation=True,
            boundary="requires nexus.shared.share_private; default version-bound; live ongoing recipient/room check on every access",
            service="nexus_shared_links.create_private_link",
            evidence="link_id + private_url + audit event",
            input_schema=_schema({
                "workspace_id": _WS_ID,
                "file_id": _FILE_ID,
                "path": _PATH,
                "allowed_principals": {"type": "array", "items": {"type": "string"}},
                "allowed_room_id": {"type": "string", "maxLength": 80},
                "target_mode": {"type": "string", "enum": ["revision", "live"]},
                "revision": {"type": "integer", "minimum": 1},
                "expires_in_seconds": {"type": "integer", "minimum": links.MIN_TTL_S, "maximum": links.MAX_PRIVATE_TTL_S},
            }, required=["workspace_id"]),
            load=_op_link_create_private,
        ),
        _op(
            "shared.link.create_public",
            "Create an explicit public read-only share link (requires share_public capability + owner standing mandate)",
            store.CAP_SHARE_PUBLIC,
            mutation=True,
            boundary="requires nexus.shared.share_public AND owner standing public-share mandate; refuses secrets/executables/active web content; token hashed server-side",
            service="nexus_shared_links.create_public_link",
            evidence="link_id + one-time public_url + token-free audit event + revocation_notice",
            input_schema=_schema({
                "workspace_id": _WS_ID,
                "file_id": _FILE_ID,
                "path": _PATH,
                "target_mode": {"type": "string", "enum": ["revision", "live"]},
                "revision": {"type": "integer", "minimum": 1},
                "expires_in_seconds": {"type": "integer", "minimum": links.MIN_TTL_S, "maximum": links.MAX_PUBLIC_TTL_S},
            }, required=["workspace_id"]),
            load=_op_link_create_public,
        ),
        _op(
            "shared.link.list",
            "List share links in a shared workspace (metadata only; never raw tokens)",
            store.CAP_READ,
            mutation=False,
            boundary="explicit workspace members only; tokens never returned",
            service="nexus_shared_links.list_links",
            evidence="link metadata without token material",
            input_schema=_schema({
                "workspace_id": _WS_ID,
                "include_revoked": {"type": "boolean"},
            }, required=["workspace_id"]),
            load=_op_link_list,
        ),
        _op(
            "shared.link.revoke",
            "Revoke a private or public share link immediately",
            store.CAP_REVOKE,
            mutation=True,
            boundary="requires nexus.shared.revoke; creator, workspace admin or owner only",
            service="nexus_shared_links.revoke_link",
            evidence="revoked=true + revocation_notice + token-free audit event",
            input_schema=_schema({"link_id": _LINK_ID}, required=["link_id"]),
            load=_op_link_revoke,
        ),
    ]
}
