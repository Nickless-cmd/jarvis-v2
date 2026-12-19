"""Fail-closed authorization for attachments bound to a chat session.

Only a verified HTTP principal and the session's explicit owner stamp establish
authority. Historical messages are not evidence of a current grant.
"""
from __future__ import annotations

import logging
from contextvars import ContextVar, Token

from fastapi import HTTPException, Request

logger = logging.getLogger(__name__)
_verified_credential: ContextVar[str] = ContextVar("attachment_verified_credential", default="")


def pilot_enabled() -> bool:
    """Opt-in until authenticated channel identities are available for all runs."""
    try:
        from core.runtime.db_core import get_runtime_state_value_strict
        value = get_runtime_state_value_strict("attachment_scope_pilot", False)
        if not isinstance(value, bool):
            raise ValueError("invalid attachment scope pilot state")
        return value
    except Exception:
        logger.warning("Attachment scope pilot state unavailable")
        return True


def bind_verified_principal(credential: str) -> Token:
    """Keep the verified bearer in this run's private context for revalidation."""
    return _verified_credential.set(str(credential or "").strip())


def reset_verified_principal(token: Token) -> None:
    _verified_credential.reset(token)


def current_verified_principal() -> str:
    from core.services.routine_attachment_authority import principal as routine_principal
    routine = routine_principal()
    if routine is not None:
        return routine
    from core.services.discord_dm_authority import principal as discord_principal
    discord = discord_principal()
    if discord is not None:
        return discord
    credential = _verified_credential.get()
    if not credential:
        return ""
    try:
        from core.runtime.jarvisx_auth import verify_token
        from core.identity.user_db import _REVOKED_KEY
        from core.runtime.db_core import connect
        import json

        claims = verify_token(credential)
        subject = str(claims.get("sub") or "").strip()
        jti = str(claims.get("jti") or "").strip()
        if not subject or not jti:
            return ""
        # A detached run can outlive a revocation issued in another worker;
        # the shared runtime-state cache is not suitable for this boundary.
        with connect() as conn:
            row = conn.execute(
                "SELECT value_json FROM runtime_state_kv WHERE key = ?", (_REVOKED_KEY,),
            ).fetchone()
        revoked = json.loads(row[0]) if row else []
        if not isinstance(revoked, list) or jti in revoked:
            return ""
        return subject
    except Exception:
        logger.warning("Attachment credential is no longer valid")
        return ""

def verified_principal(request: Request | None) -> str:
    state = getattr(request, "state", None)
    metadata = getattr(state, "jarvis_token_metadata", None)
    subject = str(getattr(state, "jarvis_user_id", "") or "").strip()
    if (not subject or not isinstance(metadata, dict)
            or metadata.get("status") != "verified"
            or metadata.get("principal") != subject):
        raise HTTPException(status_code=403, detail="Verified identity required")
    return subject


def require_session_owner(session_id: str, principal: str) -> None:
    from core.runtime.db import connect, get_user_row
    from core.services.routine_migration import resolve_canonical_identity

    sid, subject = str(session_id or "").strip(), str(principal or "").strip()
    from core.services.routine_attachment_authority import bound_session
    routine_sid = bound_session()
    if routine_sid and sid != routine_sid:
        raise HTTPException(status_code=403, detail="Access denied")
    from core.services.discord_dm_authority import bound_session as discord_bound_session
    discord_sid = discord_bound_session()
    if discord_sid and sid != discord_sid:
        raise HTTPException(status_code=403, detail="Access denied")
    if not sid or not subject:
        raise HTTPException(status_code=403, detail="Access denied")
    try:
        with connect() as conn:
            row = conn.execute(
                "SELECT owner_user_id FROM chat_sessions WHERE session_id = ?", (sid,),
            ).fetchone()
        owner = str(row[0] or "").strip() if row else ""
        account = get_user_row(subject)
        if account and account.get("deleted_at"):
            raise HTTPException(status_code=403, detail="Access denied")
        canonical = resolve_canonical_identity(subject)
        if not canonical:
            from core.identity.users import find_user_by_discord_id
            if not find_user_by_discord_id(subject):
                raise HTTPException(status_code=403, detail="Access denied")
        if owner and owner == subject:
            return
        if owner:
            owner_id = resolve_canonical_identity(owner)
            if owner_id and owner_id == canonical:
                return
    except HTTPException:
        raise
    except Exception:
        # An unreadable identity or session record is not proof of authority.
        logger.warning("Attachment session authority could not be verified")
    raise HTTPException(status_code=403, detail="Access denied")


def require_session_attachments(session_id: str, principal: str, attachment_ids: list[str]) -> None:
    """Require every attachment to belong to the authorized target session."""
    from core.runtime.db import connect
    require_session_owner(session_id, principal)
    try:
        with connect() as conn:
            for attachment_id in attachment_ids:
                aid = str(attachment_id or "").strip()
                row = conn.execute(
                    "SELECT session_id FROM channel_attachments WHERE attachment_id = ?", (aid,),
                ).fetchone()
                if not aid or row is None or str(row[0]) != session_id:
                    raise HTTPException(status_code=403, detail="Access denied")
    except HTTPException:
        raise
    except Exception:
        logger.warning("Attachment binding could not be verified")
        raise HTTPException(status_code=403, detail="Access denied")


def list_authorized_images(principal: str, *, session_id: str = "", limit: int = 200) -> list[dict]:
    """List only images in explicitly owned sessions, including new empty chats."""
    from core.runtime.db import _ensure_channel_attachments_table, connect
    sid = str(session_id or "").strip()
    if sid:
        require_session_owner(sid, principal)
    count = max(1, min(int(limit or 200), 500))
    authorized: dict[str, bool] = {sid: True} if sid else {}
    items: list[dict] = []
    try:
        with connect() as conn:
            _ensure_channel_attachments_table(conn)
            rows = conn.execute(
                "SELECT attachment_id, session_id, filename, mime_type, created_at, channel_type "
                "FROM channel_attachments WHERE mime_type LIKE 'image/%' "
                "AND (? = '' OR session_id = ?) ORDER BY created_at DESC", (sid, sid),
            )
            for row in rows:
                image_session = str(row[1] or "")
                if image_session not in authorized:
                    try:
                        require_session_owner(image_session, principal)
                        authorized[image_session] = True
                    except HTTPException:
                        authorized[image_session] = False
                if authorized[image_session]:
                    items.append(dict(row))
                    if len(items) >= count:
                        break
    except Exception:
        logger.warning("Attachment gallery could not be verified")
        raise HTTPException(status_code=503, detail="Billedgalleriet kunne ikke indlæses sikkert")
    return items
