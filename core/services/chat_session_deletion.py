"""Chat-session deletion and scoped attachment cleanup."""
from __future__ import annotations


def delete_chat_session(session_id: str) -> bool:
    # Keep the existing hook and its ordering before any deletion.
    try:
        from core.services import lifecycle_hooks
        if 'SessionEnd' in lifecycle_hooks.WIRED_EVENTS and lifecycle_hooks.hooks_for('SessionEnd'):
            if lifecycle_hooks.fire('SessionEnd', {'session_id': str(session_id or '')}).get('action') == 'block':
                return False
    except Exception:
        pass
    normalized = (session_id or '').strip()
    if not normalized:
        return False
    # Resolve at call time to retain the historical monkeypatchable API.
    from core.services.chat_sessions import connect
    with connect() as conn:
        # Keep lookup and ordinary deletion in the same writer transaction so
        # a replacement session cannot appear between them.
        conn.execute('BEGIN IMMEDIATE')
        columns = {row[1] for row in conn.execute('PRAGMA table_info(chat_sessions)')}
        row = (conn.execute('SELECT owner_user_id, discord_dm_binding, id FROM chat_sessions WHERE session_id=?', (normalized,)).fetchone()
               if 'discord_dm_binding' in columns else None)
        if not row or not row[1]:
            conn.execute('DELETE FROM chat_messages WHERE session_id = ?', (normalized,))
            conn.execute('DELETE FROM chat_sessions WHERE session_id = ?', (normalized,))
            return True
    if row and row[1]:
        owner = str(row[0] or '').strip()
        if not owner:
            return False
        from core.services.discord_dm_attachments import delete_session
        return delete_session(normalized, owner, expected_generation=int(row[2]))
    return False
