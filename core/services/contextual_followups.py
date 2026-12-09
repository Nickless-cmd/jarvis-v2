"""Same-turn follow-up metadata in the existing composer suggestion store."""
from __future__ import annotations

import json
from uuid import uuid4

from core.runtime.db_core import connect, _now_iso
from core.runtime.db_composer_jarvis import _sikr_tabel


def _schema(conn):
    _sikr_tabel(conn)
    columns = {r[1] for r in conn.execute('PRAGMA table_info(composer_jarvis_forslag)')}
    for name, declaration in (
        ('followups_json', "TEXT NOT NULL DEFAULT '[]'"),
        ('source_run_id', "TEXT NOT NULL DEFAULT ''"),
        ('scope_user_id', "TEXT NOT NULL DEFAULT ''"),
        ('claimed_at', "TEXT NOT NULL DEFAULT ''"),
    ):
        if name not in columns:
            conn.execute(f'ALTER TABLE composer_jarvis_forslag ADD COLUMN {name} {declaration}')


def save_followups(*, session_id: str, user_id: str, run_id: str, suggestions: list) -> dict:
    """Store zero to three optional choices without invoking another model."""
    from core.services.chat_flow_preferences import get_chat_flow_state
    if not session_id or not user_id or not run_id:
        return {'status': 'error', 'error': 'authenticated visible turn required'}
    if not isinstance(suggestions, list) or len(suggestions) > 3 or any(
        not isinstance(s, str) or not s.strip() or len(s) > 120 or '\n' in s or s.strip().startswith('/')
        for s in suggestions
    ):
        return {'status': 'error', 'error': 'expected zero to three short ordinary messages'}
    suggestions = list(dict.fromkeys(s.strip() for s in suggestions))
    if not get_chat_flow_state(f'user:{user_id}')['followups_enabled']:
        return {'status': 'disabled'}
    with connect() as conn:
        _schema(conn)
        conn.execute('BEGIN IMMEDIATE')
        run = conn.execute(
            "SELECT run_id FROM visible_runs WHERE run_id=? AND session_id=? AND user_id=? "
            "AND status='running' AND finished_at='' AND tool_scope IN ('chat','code')",
            (run_id, session_id, user_id),
        ).fetchone()
        if not run:
            return {'status': 'error', 'error': 'active visible turn required'}
        conn.execute('DELETE FROM composer_jarvis_forslag WHERE session_id=?', (session_id,))
        if suggestions:
            conn.execute(
                'INSERT INTO composer_jarvis_forslag '
                '(forslag_id,session_id,forslag,kilde_besked_id,skrevet_at,followups_json,source_run_id,scope_user_id) '
                "VALUES (?,?,?,'',?,?,?,?)",
                ('cf-'+uuid4().hex,session_id,'',_now_iso(),json.dumps(suggestions),run_id,user_id),
            )
        conn.commit()
    return {'status': 'ok', 'count': len(suggestions)}


def bind_followups(message_id: str, run_id: str) -> None:
    """Called by the existing authoritative message/run persistence boundary."""
    with connect() as conn:
        _schema(conn)
        conn.execute(
            'UPDATE composer_jarvis_forslag SET kilde_besked_id=? WHERE source_run_id=? '
            "AND session_id IN (SELECT session_id FROM chat_messages WHERE message_id=? AND role='assistant')",
            (message_id,run_id,message_id),
        )
        conn.commit()


def read_followups(*, session_id: str, user_id: str) -> dict:
    """Only offer the current completed answer; replay is read-only."""
    from core.services.chat_flow_preferences import get_chat_flow_state
    empty = {'suggestions': []}
    if not user_id or not get_chat_flow_state(f'user:{user_id}')['followups_enabled']:
        return empty
    with connect() as conn:
        _schema(conn)
        return _read_current(conn, session_id, user_id)


def _read_current(conn, session_id: str, user_id: str) -> dict:
    row = conn.execute(
        'SELECT f.* FROM composer_jarvis_forslag f '
        'JOIN visible_runs r ON r.run_id=f.source_run_id '
        'JOIN chat_messages m ON m.message_id=f.kilde_besked_id '
        "WHERE f.session_id=? AND f.scope_user_id=? AND f.claimed_at='' "
        "AND r.status='completed' AND r.finished_at<>'' AND r.user_id=f.scope_user_id "
        "AND r.session_id=f.session_id AND m.session_id=f.session_id AND m.role='assistant' "
        "AND julianday(f.skrevet_at)>julianday('now','-1 day') "
        'AND NOT EXISTS (SELECT 1 FROM chat_messages newer WHERE newer.session_id=f.session_id '
        "AND newer.role IN ('user','assistant') AND newer.rowid>m.rowid) "
        'ORDER BY f.rowid DESC LIMIT 1', (session_id,user_id),
    ).fetchone()
    if not row:
        return {'suggestions': []}
    return {'suggestions': json.loads(row['followups_json']), 'id': row['forslag_id'],
            'message_id': row['kilde_besked_id']}


def claim_followup(*, session_id: str, user_id: str, suggestion_id: str, index: int) -> dict:
    """One cross-client claim. It returns text; it never submits a turn or approval."""
    with connect() as conn:
        _schema(conn)
        conn.execute('BEGIN IMMEDIATE')
        preference = conn.execute(
            "SELECT followups_enabled FROM chat_flow_preferences WHERE principal_id=?",
            (f'user:{user_id}',),
        ).fetchone()
        if not preference or not preference['followups_enabled']:
            return {'status': 'stale'}
        current = _read_current(conn, session_id, user_id)
        choices = current['suggestions']
        if current.get('id') != suggestion_id or not 0 <= index < len(choices):
            return {'status': 'stale'}
        changed = conn.execute(
            "UPDATE composer_jarvis_forslag SET claimed_at=? WHERE forslag_id=? AND scope_user_id=? AND claimed_at=''",
            (_now_iso(),suggestion_id,user_id),
        ).rowcount
        conn.commit()
    return {'status': 'ok', 'text': choices[index]} if changed else {'status': 'stale'}
