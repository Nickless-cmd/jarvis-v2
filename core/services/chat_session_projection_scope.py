"""Authorization and cache identity for the projected session endpoint."""
from __future__ import annotations

import hashlib

from fastapi import HTTPException


def authorized_cache_scope(session_id: str) -> str:
    from core.identity.workspace_context import current_user_id, current_workspace_name
    from core.runtime.db_core import connect
    from core.services.attachment_authorization import current_verified_principal, require_session_owner

    principal = current_verified_principal()
    workspace = str(current_workspace_name() or '')
    if not principal or principal != current_user_id() or not workspace:
        raise HTTPException(status_code=403, detail='Access denied')
    require_session_owner(session_id, principal)
    with connect() as conn:
        row = conn.execute('SELECT id FROM chat_sessions WHERE session_id=? AND owner_user_id=?',
                           (session_id, principal)).fetchone()
    if not row:
        # An alias or legacy owner is not a sufficient cache identity here.
        raise HTTPException(status_code=403, detail='Access denied')
    material = f'{principal}\0{workspace}\0{row[0]}'.encode()
    return hashlib.sha256(material).hexdigest()
