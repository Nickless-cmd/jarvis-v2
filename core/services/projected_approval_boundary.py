"""Fail-closed boundary until legacy approvals have a client-safe contract."""
from __future__ import annotations

from fastapi import HTTPException


def pending_status(session_id: str = '') -> dict:
    from core.identity.workspace_context import current_user_id
    from core.services.attachment_authorization import current_verified_principal, require_session_owner
    from core.services.approval_runtime import pending_for_owner, pending_for_session

    principal = current_verified_principal()
    if not principal or principal != current_user_id():
        raise HTTPException(status_code=403, detail='Access denied')
    if session_id:
        require_session_owner(session_id, principal)
        card = pending_for_session(session_id)
    else:
        card = pending_for_owner(principal)
        if card:
            require_session_owner(str(card.get('session_id') or ''), principal)
    if card and str(card.get('owner_user_id') or '') != principal:
        raise HTTPException(status_code=403, detail='Access denied')
    return {'approval': None, 'approval_unavailable': bool(card)}


def require_decision_contract() -> None:
    from core.services.tool_client_projection import _enabled
    if _enabled():
        raise HTTPException(status_code=503, detail='Godkendelsen kan ikke vises sikkert endnu.')
