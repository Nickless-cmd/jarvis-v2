"""Transactional, owner-scoped reconciliation of a pause outbox entry.

User-triggered reconciliation requires a verified HTTP principal. The bounded
system recovery path separately verifies committed event provenance and the
current database authority before projecting anything.
"""
from __future__ import annotations

import json
import time
from contextlib import closing
from datetime import UTC, datetime

from core.services import routine_pause_transaction as pause


def reconcile(approval_id: str, *, require_source: bool = False) -> str:
    """Project one committed event and its receipt in the same transaction."""
    claims = pause._claims()
    with closing(pause._connect()) as conn, conn:
        pause._enable_writer(conn)
        conn.execute('BEGIN IMMEDIATE')
        pause._verify_schema(conn)
        intent = conn.execute('SELECT * FROM routine_pause_intents WHERE approval_id=?', (approval_id,)).fetchone()
        if not intent or intent['principal'] != claims[0] or intent['workspace'] != claims[4]:
            raise PermissionError('event unavailable')
        if (pause._authority(conn, claims, intent['session_id']) != intent['session_epoch']
                or pause.authority_epoch.current(conn, intent['session_id']) != intent['authority_epoch']):
            raise PermissionError('event unavailable')
        pause._check_bound_source(conn, intent, required=require_source)
        routine, key = pause._routine(conn, claims, intent['routine_id'])
        return _project_locked(conn, intent, claims, routine, key, lambda: time.time() < claims[3])


def _project_locked(conn, intent, claims, routine, key, authority_valid):
    from core.services.encryption import decrypt
    from core.services.inbox_importance import normalize_importance
    approval_id = intent['approval_id']
    if intent['state'] != 'delivered':
        raise ValueError('event unavailable')
    event = conn.execute('SELECT * FROM routine_pause_events WHERE approval_id=?', (approval_id,)).fetchone()
    if (not event or event['owner_user_id'] != claims[0]
            or event['routine_id'] != intent['routine_id'] or event['event_type'] != 'paused'):
        raise ValueError('event unavailable')
    pause.verify_event_provenance(conn, intent, event, key)
    receipt = conn.execute('SELECT event_id, outcome FROM routine_pause_event_receipts WHERE approval_id=?', (approval_id,)).fetchone()
    if receipt:
        if receipt['event_id'] != event['event_id'] or receipt['outcome'] not in {'projected', 'suppressed'}:
            raise ValueError('invalid event receipt')
        if not authority_valid():
            raise PermissionError('event authority expired')
        return 'already_processed'
    pref = conn.execute('SELECT policy_enc FROM routine_inbox_preferences WHERE owner_user_id=? AND routine_id=?',
                        (claims[0], intent['routine_id'])).fetchone()
    policy = json.loads(decrypt(bytes(pref[0]), key)) if pref else {}
    if not isinstance(policy, dict):
        raise ValueError('invalid inbox policy')
    outcome = 'suppressed'
    if policy.get('paused') is True:
        delivery = json.loads(decrypt(bytes(routine['delivery_policy_enc']), key))
        if not isinstance(delivery, dict) or not isinstance(delivery.get('classification', {}), dict):
            raise ValueError('invalid delivery classification')
        importance = normalize_importance(delivery.get('classification', {}).get('importance'))
        description = ('Routinehændelse: paused' if importance in {'low', 'normal'}
                       else f'Rutinehændelse [{importance}]: paused')
        # INSERT OR IGNORE never reopens an item the user has dismissed.
        # Missing or outdated inbox schema fails the whole transaction.
        # Samme identitets-/dedup-invarianter som db_inbox.opret_eller_hent, MEN i den fremmede transaktion (BEGIN IMMEDIATE ejes af
        # kalderen: vi begynder/committer/ruller intet). Findes hændelsen allerede under et verificeret alias, genbruges den;
        # er nøglen tvetydig (``None``) findes posten allerede under aliaser, og intet indsættes.
        from core.runtime import db_inbox_alias
        owner = db_inbox_alias.skrivende_ejer(conn, claims[0], event['event_id'], kildetype='routine_event')
        if owner is not None:
            conn.execute('''INSERT OR IGNORE INTO inbox_items
                (bruger_id,kildetype,kilde_id,verificeret_ejer,kraever_handling,status,
                 beskrivelse,created_at,bloker,importance)
                VALUES (?, 'routine_event', ?, 'jarvis', 0, 'aaben', ?, ?, 0, ?)''',
                (owner, event['event_id'], description, datetime.now(UTC).isoformat(), importance))
            if not conn.execute('SELECT 1 FROM inbox_items WHERE bruger_id=? AND kildetype=? AND kilde_id=?',
                                (owner, 'routine_event', event['event_id'])).fetchone():
                raise RuntimeError('event projection unavailable')
        outcome = 'projected'
    conn.execute('INSERT INTO routine_pause_event_receipts VALUES (?,?,?)',
                 (approval_id, event['event_id'], outcome))
    if not authority_valid():
        raise PermissionError('event authority expired')
    return outcome


def reconcile_committed(approval_id: str) -> str:
    """Recover a committed source-bound event using current database authority.

    This is a system projection, not a user decision and never mutates a
    routine. The original owner, workspace and session generation must still
    exist and match while this transaction holds the write lock.
    """
    with closing(pause._connect()) as conn, conn:
        pause._enable_writer(conn)
        conn.execute('BEGIN IMMEDIATE')
        pause._verify_schema(conn)
        intent = conn.execute('SELECT * FROM routine_pause_intents WHERE approval_id=?', (approval_id,)).fetchone()
        if not intent or intent['state'] != 'delivered':
            raise PermissionError('event unavailable')
        from core.services.flade_ui_kill_switch import is_active as _ui_kill_active
        if _ui_kill_active(conn):
            raise PermissionError('event unavailable')
        flags = [conn.execute('SELECT value_json FROM runtime_state_kv WHERE key=?', (name,)).fetchone()
                 for name in ('routine_pause_approval_pilot', 'tool_client_projection_pilot')]
        if any(not flag or json.loads(flag[0]) is not True for flag in flags):
            raise PermissionError('event unavailable')
        user = conn.execute('SELECT role, workspace, deleted_at FROM users WHERE user_id=?', (intent['principal'],)).fetchone()
        session = conn.execute('SELECT id, owner_user_id FROM chat_sessions WHERE session_id=?', (intent['session_id'],)).fetchone()
        if (not user or user['role'] != 'owner' or user['workspace'] != intent['workspace']
                or user['deleted_at'] is not None or not session
                or session['id'] != intent['session_epoch'] or session['owner_user_id'] != intent['principal']
                or pause.authority_epoch.current(conn, intent['session_id']) != intent['authority_epoch']):
            raise PermissionError('event unavailable')
        pause._check_bound_source(conn, intent, required=True)
        # _routine only uses user and workspace to validate/decrypt its row;
        # this tuple is database scope, never a credential or user claim.
        scope = (intent['principal'], user['role'], '', 0, intent['workspace'])
        routine, key = pause._routine(conn, scope, intent['routine_id'])
        return _project_locked(conn, intent, scope, routine, key, lambda: True)


def reconcile_batch(after: str = '', *, limit: int = 32, should_stop=None) -> tuple[str, int]:
    """Advance a bounded cursor even when individual events are invalid."""
    if not isinstance(after, str) or type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError('invalid recovery cursor')
    if should_stop and should_stop():
        return after, 0
    with closing(pause._connect()) as conn:
        try:
            from core.services.flade_ui_kill_switch import is_active as _ui_kill_active
            if _ui_kill_active(conn):
                return '', 0
            flags = [conn.execute('SELECT value_json FROM runtime_state_kv WHERE key=?', (name,)).fetchone()
                     for name in ('routine_pause_approval_pilot', 'tool_client_projection_pilot')]
            if any(not flag or json.loads(flag[0]) is not True for flag in flags):
                return '', 0
        except (ValueError, TypeError) as exc:
            import logging
            logging.getLogger(__name__).warning("routine_pause_reconciliation.reconcile_batch ugyldigt flag: %s", exc)
            return '', 0
        pause._verify_schema(conn)
        rows = conn.execute('''SELECT e.approval_id FROM routine_pause_events e
            LEFT JOIN routine_pause_event_receipts r ON r.approval_id=e.approval_id
            WHERE r.approval_id IS NULL AND e.approval_id>? ORDER BY e.approval_id LIMIT ?''',
            (after, limit)).fetchall()
    if not rows:
        return '', 0
    completed = 0
    last = after
    for row in rows:
        if should_stop and should_stop():
            break
        last = row['approval_id']
        try:
            reconcile_committed(row['approval_id'])
            completed += 1
        except Exception:
            # Unknown or revoked events remain in the outbox; no raw payload,
            # exception or identity is sent to logs or another audience.
            continue
    return last, completed
