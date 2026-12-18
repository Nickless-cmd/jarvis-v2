"""Fail-closed, owner-only pilot for one registered, immutable surface action.

Only a complete single-node fenced surface in a persisted assistant message can
produce a manifest. The allowlist contains read-only operations without args;
the routine operation also requires its own pilot flag. No external metadata or
model-provided string can add permissions.
"""
from __future__ import annotations

import hashlib
import json
import re

from fastapi import HTTPException, Request

#: Every tool a pilot receipt may stand for (always with ``{}`` arguments). Old
#: receipts do not record which one, so entries must never be removed.
PILOT_TOOLS = frozenset({'list_side_tasks', 'list_my_routines'})


def enabled() -> bool:
    try:
        from core.runtime.db_core import connect
        from core.services.flade_ui_kill_switch import is_active_strict
        with connect() as conn:
            if is_active_strict(conn):
                return False
            row = conn.execute("SELECT value_json FROM runtime_state_kv WHERE key=?",
                               ('flade_action_manifest_pilot',)).fetchone()
        if not row:
            return False
        value = json.loads(str(row[0]))
        if not isinstance(value, bool):
            raise ValueError('invalid pilot flag')
        return value
    except Exception as exc:
        raise HTTPException(status_code=503, detail='Handlingsindstillingen kan ikke verificeres.') from exc


def _revalidate_authority(request: Request, principal: str, workspace: str, session_id: str) -> None:
    """Re-read token, revocation, account and session; cached middleware is insufficient."""
    from core.identity.user_db import _REVOKED_KEY
    from core.runtime.db_core import connect
    from core.runtime.jarvisx_auth import verify_token
    try:
        bearer = str(request.headers.get('authorization') or '')
        if not bearer.lower().startswith('bearer '):
            raise ValueError('missing credential')
        claims = verify_token(bearer)
        jti = claims.get('jti')
        if claims.get('sub') != principal or claims.get('role') != 'owner' or not isinstance(jti, str) or not jti:
            raise ValueError('credential changed')
        with connect() as conn:
            revoked_row = conn.execute('SELECT value_json FROM runtime_state_kv WHERE key=?', (_REVOKED_KEY,)).fetchone()
            user = conn.execute('SELECT role,workspace,deleted_at FROM users WHERE user_id=?', (principal,)).fetchone()
            session = conn.execute('SELECT owner_user_id FROM chat_sessions WHERE session_id=?', (session_id,)).fetchone()
        revoked = json.loads(revoked_row[0]) if revoked_row else []
        if (not isinstance(revoked, list) or not all(isinstance(item, str) for item in revoked)
                or jti in revoked or not user or user['role'] != 'owner' or user['workspace'] != workspace
                or user['deleted_at'] is not None or not session or session['owner_user_id'] != principal):
            raise ValueError('authority changed')
    except Exception:
        raise HTTPException(status_code=403, detail='Handlingen er ikke tilgængelig.') from None


def resolve(request: Request, workspace: str, session_id: str, message_id: str) -> dict:
    from core.services.attachment_authorization import verified_principal, require_session_owner
    from core.runtime.db_core import connect

    principal = verified_principal(request)
    if not enabled() or not workspace or getattr(request.state, 'jarvis_role', '') != 'owner':
        raise HTTPException(status_code=403, detail='Handlingen er ikke tilgængelig.')
    require_session_owner(session_id, principal)
    _revalidate_authority(request, principal, workspace, session_id)
    with connect() as conn:
        row = conn.execute('SELECT content, user_id, workspace_name FROM chat_messages WHERE message_id=? AND session_id=? AND role=?',
                           (message_id, session_id, 'assistant')).fetchone()
        if row:
            if row['user_id'] != principal or row['workspace_name'] != workspace:
                raise HTTPException(status_code=403, detail='Fladen kan ikke verificeres.')
            source = tuple(row)
            from core.services.chat_crypto import dekrypter_sessionsraekker
            row = dekrypter_sessionsraekker([dict(row)], session_id, conn=conn)[0]
    if not row:
        raise HTTPException(status_code=404, detail='Fladen findes ikke.')
    content = str(row['content'] or '')
    if len(content) > 16000:
        raise HTTPException(status_code=403, detail='Fladen kan ikke verificeres.')
    match = re.fullmatch(r'\s*```jarvis-ui\s*\n(.*?)\n```\s*', content, flags=re.DOTALL)
    try:
        node = json.loads(match.group(1)) if match else None
    except (ValueError, RecursionError):
        node = None
    if (not isinstance(node, dict) or set(node) - {'type', 'tool', 'arguments', 'label', 'title'}
            or node.get('type') != 'tool' or node.get('tool') not in PILOT_TOOLS
            or node.get('arguments') != {} or not isinstance(node.get('label'), str)
            or not node['label'].strip()):
        raise HTTPException(status_code=403, detail='Fladens handling kan ikke verificeres.')
    if node['tool'] == 'list_my_routines':
        from core.tools.routine_readonly_tool import enabled as routine_pilot_enabled
        if not routine_pilot_enabled():
            raise HTTPException(status_code=403, detail='Fladens handling kan ikke verificeres.')
    _revalidate_authority(request, principal, workspace, session_id)
    if not enabled():
        raise HTTPException(status_code=403, detail='Handlingen er ikke tilgængelig.')
    with connect() as conn:
        current = conn.execute('SELECT content, user_id, workspace_name FROM chat_messages WHERE message_id=? AND session_id=? AND role=?',
                               (message_id, session_id, 'assistant')).fetchone()
    if not current or tuple(current) != source:
        raise HTTPException(status_code=403, detail='Fladen kan ikke verificeres.')
    raw = json.dumps([principal, workspace, session_id, message_id, content], ensure_ascii=False,
                     separators=(',', ':')).encode('utf-8')
    return {'id': hashlib.sha256(raw).hexdigest(), 'tool': node['tool'], 'arguments': {}}


def project(raw: dict, *, principal: str) -> str:
    """Registered side-task projection for a verified owner."""
    from core.services.tool_presentation_registry import project_side_tasks
    return project_side_tasks(raw, principal=principal)
