"""Attachment authority derived from a fenced background routine run."""
from __future__ import annotations

from contextvars import ContextVar
from datetime import UTC, datetime

_binding: ContextVar[tuple[str, str, int, str] | None] = ContextVar('routine_attachment_binding', default=None)


def _claim(conn, run_id: str, holder: str, generation: int):
    row = conn.execute(
        'SELECT rr.owner_user_id, rr.routine_id, rr.status, rr.lease_holder, '
        'rr.lease_generation, rr.lease_expires_at, r.owner_user_id, r.deleted_at '
        'FROM routine_runs rr JOIN routines r ON r.routine_id=rr.routine_id WHERE rr.run_id=?',
        (run_id,),
    ).fetchone()
    if (row is None or row[2] != 'running' or row[3] != holder or row[4] != generation
            or not row[5] or row[5] <= datetime.now(UTC).isoformat()
            or not row[0] or row[0] != row[6] or row[7]):
        raise ValueError('routine claim is not current')
    return str(row[0]), str(row[1])


def ensure_claimed_session(run_id: str, holder: str, generation: int, title: str) -> str:
    """Stamp only a newly created session using the owner from a live claim."""
    from core.runtime.db_core import connect
    from core.runtime.db import _ensure_chat_session_workspace_columns
    from core.services.chat_sessions import _sikr_flag_kolonner
    from core.services.routine_session import routine_session_id

    with connect() as conn:
        _ensure_chat_session_workspace_columns(conn)
        _sikr_flag_kolonner(conn)
        conn.commit()
        conn.execute('BEGIN IMMEDIATE')
        owner, routine_id = _claim(conn, run_id, holder, generation)
        sid = routine_session_id(routine_id)
        now = datetime.now(UTC).isoformat()
        from core.services import session_owner as _so
        if _so.kanonisk_session_ejer(owner) != owner:   # invariant: kanonisk ejer ved persistens
            raise ValueError('routine session owner is not canonical')
        conn.execute(
            'INSERT INTO chat_sessions (session_id, title, created_at, updated_at, owner_user_id) '
            'SELECT ?, ?, ?, ?, ? WHERE NOT EXISTS (SELECT 1 FROM chat_sessions WHERE session_id=?)',
            (sid, ('Rutine · ' + (title or routine_id))[:200], now, now, owner, sid),
        )
        # Never change an existing legacy or foreign owner stamp.
        existing = conn.execute('SELECT owner_user_id FROM chat_sessions WHERE session_id=?', (sid,)).fetchone()
        if existing is None or str(existing[0] or '') != owner:
            raise ValueError('routine session owner is unverified')
        return sid


def bind(run_id: str, holder: str, generation: int, session_id: str):
    return _binding.set((run_id, holder, generation, session_id))


def reset(token) -> None:
    _binding.reset(token)


def bound_session() -> str:
    value = _binding.get()
    return value[3] if value else ''


def principal() -> str | None:
    """None means no routine binding; empty means a rejected routine binding."""
    value = _binding.get()
    if value is None:
        return None
    run_id, holder, generation, session_id = value
    try:
        from core.runtime.db_core import connect
        from core.runtime.db import get_user_row
        from core.services.routine_session import routine_session_id
        from core.identity.workspace_context import current_session_id
        with connect() as conn:
            owner, routine_id = _claim(conn, run_id, holder, generation)
            row = conn.execute('SELECT owner_user_id FROM chat_sessions WHERE session_id=?', (session_id,)).fetchone()
        user = get_user_row(owner)
        if (session_id != routine_session_id(routine_id) or current_session_id() != session_id
                or row is None or str(row[0] or '') != owner or not user or user.get('deleted_at')):
            return ''
        return owner
    except Exception:
        return ''
