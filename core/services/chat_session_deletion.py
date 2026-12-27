"""Chat-session deletion and scoped attachment cleanup."""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def _ryd_kontinuitet(session_id: str) -> None:
    """Ryd kontinuitetstabellen for den slettede session.

    Rydningen er en sideeffekt af sletningen: fejler den, er samtalen stadig
    slettet, men fejlen logges så den ikke forsvinder.
    """
    try:
        from core.services import contextual_resolution_continuity as kk

        res = kk.purge_session(session_id)
        if not res.ok:
            logger.warning("session-deletion: kontinuitet ikke ryddet (%s)", res.error)
    except Exception:  # sletningen selv er lykkedes — rydning maa ikke vaelte den
        logger.warning("session-deletion: kontinuitet kunne ikke ryddes", exc_info=True)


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
            from core.services.derived_data_erasure import erase_session_memory_links_locked

            erase_session_memory_links_locked(conn, normalized)
            conn.execute('DELETE FROM chat_messages WHERE session_id = ?', (normalized,))
            conn.execute('DELETE FROM chat_sessions WHERE session_id = ?', (normalized,))
            slettet = True
        else:
            slettet = False
    if slettet:
        # Rydningen hører til sletningen selv — ikke til en tilfældig kalder.
        # Målt 25/12-2026: hooket fandtes, men blev aldrig kaldt ad denne vej,
        # så kontinuitetsrækkerne blev liggende efter en slettet session.
        _ryd_kontinuitet(normalized)
        return True
    if row and row[1]:
        owner = str(row[0] or '').strip()
        if not owner:
            return False
        from core.services.discord_dm_attachments import delete_session
        if not delete_session(normalized, owner, expected_generation=int(row[2])):
            return False
        _ryd_kontinuitet(normalized)
        return True
    return False
