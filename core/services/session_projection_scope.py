"""Validate stamped ledger provenance under the projection write lock."""
from __future__ import annotations

import json


def prepare_current_event(event):
    """Compare a stamped event to a fresh ledger read before taking a lock."""
    if event.get('session_generation') is None:
        return None
    from core.runtime.db import connect
    from core.runtime.session_ledger_safe_reveal import reveal_stamped_event
    sid, event_id, seq = str(event.get('session_id') or ''), str(event.get('event_id') or ''), event.get('seq')
    if not sid or not event_id or type(seq) is not int or seq <= 0:
        raise RuntimeError('session event changed')
    with connect() as conn:
        row = conn.execute('SELECT kind,payload_json,created_at,session_generation,session_owner,session_workspace FROM session_events WHERE session_id=? AND seq=? AND event_id=?',
                           (sid, seq, event_id)).fetchone()
        account = (conn.execute('SELECT workspace,deleted_at FROM users WHERE user_id=?', (row[4],)).fetchone()
                   if row and row[5] is not None else None)
    if not row:
        raise RuntimeError('session event changed')
    if row[5] is not None and (not account or account[0] != row[5] or account[1] is not None):
        raise RuntimeError('session authority changed')
    proof = tuple(row)
    try:
        candidate = {'session_id': sid, 'event_id': event_id, 'seq': seq, 'kind': str(row[0]),
                     'payload': json.loads(str(row[1])), 'created_at': str(row[2]),
                     'session_generation': row[3], 'session_owner': row[4], 'session_workspace': row[5]}
        candidate = reveal_stamped_event(sid, candidate)
        keys = ('session_id', 'event_id', 'seq', 'kind', 'payload', 'created_at', 'session_generation', 'session_owner', 'session_workspace')
        canonical = lambda value: json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
        if canonical({k: candidate[k] for k in keys}) != canonical({k: event.get(k) for k in keys}):
            raise RuntimeError('session event changed')
    except (ValueError, TypeError, KeyError) as exc:
        raise RuntimeError('session event changed') from exc
    return proof, candidate


def require_current_event(conn, event, proof):
    """Reject detached or stale stamped events; legacy events have no stamp."""
    generation = event.get('session_generation')
    if generation is None:
        return
    owner, seq = event.get('session_owner'), event.get('seq')
    sid, event_id = str(event.get('session_id') or ''), str(event.get('event_id') or '')
    if (type(generation) is not int or generation <= 0 or not isinstance(owner, str)
            or type(seq) is not int or seq <= 0 or not sid or not event_id or not conn.in_transaction):
        raise RuntimeError('session generation changed')
    session = conn.execute("SELECT id,COALESCE(owner_user_id,'') FROM chat_sessions WHERE session_id=?", (sid,)).fetchone()
    stored = conn.execute('SELECT kind,payload_json,created_at,session_generation,session_owner,session_workspace FROM session_events WHERE session_id=? AND seq=? AND event_id=?',
                          (sid, seq, event_id)).fetchone()
    if (not session or int(session[0]) != generation or str(session[1]) != owner or not stored
            or tuple(stored) != proof or stored[3] != generation or stored[4] != owner):
        raise RuntimeError('session generation changed')
    workspace = event.get('session_workspace')
    if workspace is not None:
        account = conn.execute('SELECT workspace,deleted_at FROM users WHERE user_id=?', (owner,)).fetchone()
        if not account or account[0] != workspace or account[1] is not None:
            raise RuntimeError('session authority changed')
