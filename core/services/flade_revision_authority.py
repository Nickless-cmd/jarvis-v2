"""Revision scope pilot: verify the current principal and assistant source."""
from __future__ import annotations

import logging
import json

from fastapi import HTTPException

logger = logging.getLogger(__name__)


def enabled() -> bool:
    try:
        from core.runtime.db_core import connect
        with connect() as conn:
            row = conn.execute(
                "SELECT value_json FROM runtime_state_kv WHERE key=?", ("flade_revision_scope_pilot",),
            ).fetchone()
        value = json.loads(row[0]) if row else False
        if not isinstance(value, bool):
            raise ValueError("invalid revision scope pilot")
        return value
    except Exception:
        logger.warning("Revision scope pilot state unavailable")
        return True


def require_source(session_id: str, message_id: str, workspace: str, owner: str) -> bool:
    """Require current verified principal, stamped session and assistant message."""
    if not enabled():
        return False
    from core.identity.workspace_context import current_workspace_name
    from core.services.attachment_authorization import current_verified_principal, require_session_owner
    subject = current_verified_principal()
    actual_workspace = str(current_workspace_name() or "").strip()
    if not subject or subject != owner or not actual_workspace or actual_workspace != workspace:
        raise HTTPException(status_code=403, detail="Adgang afvist")
    require_session_owner(session_id, subject)
    try:
        from core.runtime.db_core import connect
        with connect() as conn:
            row = conn.execute(
                "SELECT role, workspace_name FROM chat_messages WHERE session_id=? AND message_id=?",
                (session_id, message_id),
            ).fetchone()
        if row and row[0] == "assistant" and str(row[1] or "") == workspace:
            return True
    except HTTPException:
        raise
    except Exception:
        logger.warning("Revision source could not be verified")
    raise HTTPException(status_code=403, detail="Adgang afvist")
