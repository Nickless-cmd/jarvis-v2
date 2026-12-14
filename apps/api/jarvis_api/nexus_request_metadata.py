"""Non-secret credential lifetime metadata from the verified request only."""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any


def verified_token_metadata(claims: dict[str, Any] | None) -> dict[str, Any]:
    """Project already verified claims; never retain the bearer, jti or signing data."""
    if not claims:
        return {"status": "unknown"}
    result: dict[str, Any] = {
        "status": "verified", "principal": str(claims.get("sub") or ""),
        "kind": "jit" if claims.get("nexus_jit") is True else "jwt",
    }
    for claim, field in (("exp", "expires_at"), ("iat", "issued_at")):
        value = claims.get(claim)
        result[field] = None
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            try:
                result[field] = datetime.fromtimestamp(value, UTC).isoformat()
            except (ValueError, OverflowError, OSError):
                # Malformed optional metadata must not change auth decisions.
                pass
    return result


def current_token_metadata(principal: str) -> dict[str, Any]:
    """Bind metadata to the same verified principal used by the Nexus mandate."""
    try:
        from fastmcp.server.dependencies import get_http_request
        request = get_http_request()
    except Exception:
        # Non-HTTP calls have no current credential to describe.
        return {"status": "unknown"}
    metadata = getattr(request.state, "jarvis_token_metadata", None)
    if (not principal or str(getattr(request.state, "jarvis_user_id", "")) != principal
            or not isinstance(metadata, dict) or metadata.get("principal") != principal
            or metadata.get("status") != "verified"):
        return {"status": "unknown"}
    return {key: metadata.get(key) for key in ("status", "kind", "expires_at", "issued_at")}
