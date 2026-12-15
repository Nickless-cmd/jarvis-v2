"""Server-owned widget/live binding for the opt-in owner-only pilot."""
from __future__ import annotations

import json
from fastapi import HTTPException


def enabled() -> bool:
    from core.runtime.db_core import connect
    try:
        with connect() as conn:
            row = conn.execute('SELECT value_json FROM runtime_state_kv WHERE key=?', ('widget_live_scope_pilot',)).fetchone()
        if row is None:
            return False
        value = json.loads(row[0])
        return value if isinstance(value, bool) else True
    except Exception:
        return True


def _schema(conn) -> None:
    conn.execute('''CREATE TABLE IF NOT EXISTS widget_live_bindings (
        instance_id TEXT PRIMARY KEY, attachment_id TEXT NOT NULL,
        session_id TEXT NOT NULL, workspace TEXT NOT NULL, source TEXT NOT NULL
    )''')
    conn.execute('''CREATE TRIGGER IF NOT EXISTS widget_live_binding_session_delete
        AFTER DELETE ON chat_sessions BEGIN
            DELETE FROM widget_live_bindings WHERE session_id = OLD.session_id;
        END''')
    conn.execute('''CREATE TRIGGER IF NOT EXISTS widget_live_binding_attachment_delete
        AFTER DELETE ON channel_attachments BEGIN
            DELETE FROM widget_live_bindings WHERE attachment_id = OLD.attachment_id;
        END''')


def register(instance: str, source: str, attachment: str, session: str, workspace: str) -> None:
    from core.runtime.db_core import connect
    if not all((instance, source, attachment, session, workspace)):
        raise ValueError('incomplete live binding')
    with connect() as conn:
        _schema(conn)
        row = conn.execute('SELECT a.session_id, a.mime_type FROM channel_attachments a '
                           'JOIN chat_sessions s ON s.session_id=a.session_id '
                           'WHERE a.attachment_id=?', (attachment,)).fetchone()
        if row is None or row[0] != session or row[1] != 'text/html':
            raise ValueError('attachment binding unavailable')
        conn.execute('INSERT INTO widget_live_bindings VALUES (?,?,?,?,?)', (instance, attachment, session, workspace, source))


def authorize(credential: str, principal: str, workspace: str, instance: str, source: str, attachment: str) -> None:
    """Revalidate bearer, current account, attachment and session at every read."""
    from core.runtime.jarvisx_auth import verify_token
    from core.identity.user_db import _REVOKED_KEY
    from core.runtime.db_core import connect
    from core.runtime.db import get_user_row
    from core.services.routine_migration import resolve_canonical_identity
    from core.services.attachment_authorization import require_session_owner
    try:
        if source != 'system':
            raise ValueError('source is not scoped')
        claims = verify_token(credential)
        jti = str(claims.get('jti') or '')
        if not jti or claims.get('sub') != principal or not workspace:
            raise ValueError('invalid credential')
        canonical = resolve_canonical_identity(principal)
        user = get_user_row(canonical) if canonical else None
        if not user or user.get('deleted_at') or user.get('role') != 'owner' or user.get('workspace') != workspace:
            raise ValueError('account no longer authorized')
        with connect() as conn:
            row = conn.execute('SELECT value_json FROM runtime_state_kv WHERE key=?', (_REVOKED_KEY,)).fetchone()
            revoked = json.loads(row[0]) if row else []
            if not isinstance(revoked, list) or jti in revoked:
                raise ValueError('credential revoked')
            binding = conn.execute(
                'SELECT b.session_id FROM widget_live_bindings b JOIN channel_attachments a '
                'ON a.attachment_id=b.attachment_id AND a.session_id=b.session_id '
                'WHERE b.instance_id=? AND b.source=? AND b.workspace=? AND a.mime_type=? AND b.attachment_id=?',
                (instance, source, workspace, 'text/html', attachment),
            ).fetchone()
        if not binding:
            raise ValueError('binding unavailable')
        require_session_owner(str(binding[0]), principal)
    except Exception as exc:
        raise HTTPException(status_code=403, detail='Live-fladen er ikke længere tilgængelig.') from exc


def acquire(principal: str, *, capacity: int, per_principal: int) -> str:
    """Reserve one short-lived cross-worker stream slot in SQLite."""
    import time
    import uuid
    from core.runtime.db_core import connect
    ticket = uuid.uuid4().hex
    try:
        with connect() as conn:
            conn.execute('CREATE TABLE IF NOT EXISTS widget_live_leases '
                         '(ticket TEXT PRIMARY KEY, principal TEXT NOT NULL, expires REAL NOT NULL)')
            conn.commit()
            conn.execute('BEGIN IMMEDIATE')
            now = time.time()
            conn.execute('DELETE FROM widget_live_leases WHERE expires<=?', (now,))
            total, own = conn.execute('SELECT COUNT(*), SUM(CASE WHEN principal=? THEN 1 ELSE 0 END) '
                                      'FROM widget_live_leases', (principal,)).fetchone()
            if total >= capacity or (own or 0) >= per_principal:
                raise HTTPException(status_code=429, detail='For mange live-flader.', headers={'Retry-After': '5'})
            conn.execute('INSERT INTO widget_live_leases VALUES (?,?,?)', (ticket, principal, now + 15))
        return ticket
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail='Live-fladen kunne ikke reserveres.') from exc


def renew(ticket: str) -> bool:
    import time
    from core.runtime.db_core import connect
    try:
        now = time.time()
        with connect() as conn:
            result = conn.execute('UPDATE widget_live_leases SET expires=? WHERE ticket=? AND expires>?',
                                  (now + 15, ticket, now))
            return result.rowcount == 1
    except Exception:
        return False


def release(ticket: str) -> None:
    from core.runtime.db_core import connect
    try:
        with connect() as conn:
            conn.execute('DELETE FROM widget_live_leases WHERE ticket=?', (ticket,))
    except Exception:
        pass  # The short lease expires if the database is unavailable.
