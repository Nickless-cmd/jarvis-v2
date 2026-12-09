"""Bounded read-only hints from durable events, authorized by current inbox ACLs.

No message body, event payload or foreign object reference leaves this projection.
Cursors are replay positions, never authority. Retention/restore gaps require a
fresh inbox snapshot. This does not claim complete delivery-status event coverage.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import sqlite3
from typing import Any

from core.runtime import db_core
from core.services import nexus_inbox
from core.services.nexus_operation_contract import Operation
from core.services.nexus_ops_inbox import _is_own_message, _require

logger = logging.getLogger(__name__)
KINDS = (
    'nexus.message_received', 'nexus.message_sent', 'nexus.peer_message_sent',
    'nexus.message_read', 'nexus.message_acknowledged',
)
MAX_SCAN = 500
MAX_PAYLOAD = 8192
_CURSOR = re.compile(r'v1:(0|[1-9][0-9]{0,18}):([a-f0-9]{24}|empty)\Z')
_ID = re.compile(r'[A-Za-z0-9_-]{1,120}\Z')


def _cursor(row: sqlite3.Row | None) -> str:
    if row is None:
        return 'v1:0:empty'
    # The anchor detects retention and replacement without exporting event data.
    raw = json.dumps([row['id'], row['kind'], row['created_at']], separators=(',', ':'))
    return f"v1:{row['id']}:{hashlib.sha256(raw.encode()).hexdigest()[:24]}"


def _error(code: str, message: str) -> dict[str, Any]:
    return {'status': 'error', 'code': code, 'error': message}


def read_changes(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    principal, error = _require(mandate, 'nexus.inbox.read')
    if error:
        return error
    if not isinstance(params, dict) or set(params) - {'cursor', 'limit'}:
        return _error('INVALID_PARAMS', 'Only cursor and limit are accepted.')
    limit = params.get('limit', 50)
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        return _error('INVALID_PARAMS', 'limit must be an integer from 1 to 100.')
    supplied = params.get('cursor')
    match = _CURSOR.fullmatch(supplied) if isinstance(supplied, str) else None
    if supplied is not None and (not match or int(match[1]) > 9223372036854775807):
        return _error('INVALID_PARAMS', 'Invalid replay cursor.')
    try:
        connection = sqlite3.connect(f'file:{db_core.DB_PATH}?mode=ro', uri=True, timeout=2)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute('PRAGMA query_only = ON')
            connection.execute('BEGIN')
            latest = connection.execute('SELECT id,kind,created_at FROM events ORDER BY id DESC LIMIT 1').fetchone()
            head = _cursor(latest)
            if supplied is None:
                return {'status': 'ok', 'changes': [], 'cursor': head, 'has_more': False,
                        'resync_required': True, 'reason': 'initial_snapshot'}
            after = int(match[1])
            anchor = connection.execute('SELECT id,kind,created_at FROM events WHERE id=?', (after,)).fetchone()
            if (after and (anchor is None or _cursor(anchor) != supplied)) or (not after and supplied != 'v1:0:empty'):
                return {'status': 'ok', 'changes': [], 'cursor': head, 'has_more': False,
                        'resync_required': True, 'reason': 'history_gap'}
            high = latest['id'] if latest else 0
            marks = ','.join('?' for _ in KINDS)
            rows = connection.execute(
                f'SELECT id,kind,created_at,substr(payload_json,1,?) AS payload_json FROM events '
                f'WHERE id>? AND id<=? AND kind IN ({marks}) ORDER BY id LIMIT ?',
                (MAX_PAYLOAD + 1, after, high, *KINDS, MAX_SCAN),
            ).fetchall()
        finally:
            connection.close()
        # Load the authoritative ACL after the event snapshot, not from stale event recipients.
        records = nexus_inbox._load() if rows else {}
        changes: list[dict[str, str]] = []
        position = None
        incomplete = False
        for row in rows:
            position = row
            raw = row['payload_json'] or ''
            try:
                payload = json.loads(raw) if len(raw) <= MAX_PAYLOAD else None
            except (TypeError, ValueError):  # corrupt event cannot identify an authorized object
                payload = None
            if not isinstance(payload, dict):
                incomplete = True
                continue
            message_id = payload.get('message_id')
            if not isinstance(message_id, str) or not _ID.fullmatch(message_id):
                incomplete = True
                continue
            if _is_own_message(records.get(message_id), principal):
                changes.append({'event_id': str(row['id']), 'kind': row['kind'], 'message_id': message_id})
            if len(changes) == limit:
                break
        more = bool(position and (len(rows) == MAX_SCAN or position['id'] != rows[-1]['id']))
        return {'status': 'ok', 'changes': changes, 'cursor': _cursor(position) if more else head,
                'has_more': more, 'resync_required': incomplete,
                'reason': 'unreadable_event' if incomplete else ''}
    except (sqlite3.Error, OSError):  # store unavailable is not an empty successful feed
        logger.warning('nexus inbox changes: durable source unavailable', exc_info=True)
        return _error('SOURCE_UNAVAILABLE', 'Message activity is temporarily unavailable.')


OPERATIONS = {'inbox.changes': Operation(
    id='inbox.changes', version='1', domain='inbox',
    summary='Replay bounded message activity hints within your current inbox scope',
    capability='nexus.inbox.read', mutation=False, approval='none',
    object_boundary='current sender/recipient ACL; no bodies or foreign event payloads',
    service='nexus_inbox_changes.read_changes',
    evidence='durable event ids, replay cursor and explicit snapshot resync requirement',
    input_schema={'type': 'object', 'properties': {
        'cursor': {'type': 'string', 'maxLength': 48},
        'limit': {'type': 'integer', 'minimum': 1, 'maximum': 100}}, 'additionalProperties': False},
    limits={'max_events_scanned': MAX_SCAN, 'max_changes': 100, 'max_payload_chars': MAX_PAYLOAD},
    status='tested', load=read_changes,
)}
