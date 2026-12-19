"""Experimental archive transaction. This module has no public entrypoint.

The immutable manifest, decision, mutation and outbox row share one SQLite
transaction. This is not a migration or a cross-version deployment barrier.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
import uuid
from contextlib import closing
from datetime import UTC, datetime

from core.services import routine_action_manifest_v2 as manifests
from core.services import routine_mutation_generation as generations
from core.services import routine_pause_transaction as pause


def _receipt_mac(key, action, approved, outcome, event_id, event_type):
    body = json.dumps([action['action_id'], action['mac'], approved, outcome, event_id, event_type],
                      separators=(',', ':'), ensure_ascii=True).encode()
    return hmac.new(key, b'jarvis:routine-action-receipt:v2\0' + body, hashlib.sha256).hexdigest()


def decide(action_id: str, *, approved: bool) -> str:
    if type(approved) is not bool:
        raise PermissionError('action unavailable')
    claims = pause._claims()
    if claims[1] != 'owner':
        raise PermissionError('action unavailable')
    with closing(pause._connect()) as conn, conn:
        conn.execute('BEGIN IMMEDIATE')
        pause._verify_schema(conn)
        manifests.verify_schema(conn)
        action = conn.execute('SELECT * FROM routine_action_manifest_v2 WHERE action_id=?', (action_id,)).fetchone()
        if (not action or action['principal'] != claims[0] or action['workspace'] != claims[4]
                or action['action'] != 'archive'
                or pause._authority(conn, claims, action['session_id']) != action['session_epoch']):
            raise PermissionError('action unavailable')
        routine, key = pause._routine(conn, claims, action['routine_id'])
        values = {field: action[field] for field in manifests._FIELDS}
        manifests.verify(conn, action_id, key=key, **values)
        binding = dict(session_id=action['session_id'], run_id=action['run_id'], principal=action['principal'],
                       message_id=action['source_message_id'], content_hash=action['source_digest'])
        if not pause._source_matches(conn, binding, claims[4]):
            raise PermissionError('action unavailable')
        receipt = conn.execute('SELECT * FROM routine_action_receipt_v2 WHERE action_id=?', (action_id,)).fetchone()
        if receipt:
            event = conn.execute('SELECT * FROM routine_action_outbox_v2 WHERE action_id=?', (action_id,)).fetchone()
            event_type = 'archived' if receipt['outcome'] == 'delivered' else ''
            if (receipt['approved'] not in (0, 1)
                    or (receipt['outcome'], receipt['approved']) not in {('delivered', 1), ('denied', 0)}
                    or (event_type and (not event or event['event_id'] != receipt['event_id'] or event['event_type'] != event_type))
                    or (not event_type and (event or receipt['event_id']))
                    or not hmac.compare_digest(receipt['mac'], _receipt_mac(key, action, receipt['approved'], receipt['outcome'], receipt['event_id'], event_type))):
                raise PermissionError('action unavailable')
            if time.time() >= claims[3]:
                raise PermissionError('action unavailable')
            return receipt['outcome'] if bool(receipt['approved']) == approved else 'conflict'
        if time.time() >= action['expires']:
            raise PermissionError('action unavailable')
        event_id, event_type = '', ''
        outcome = 'denied'
        if approved:
            if generations.current(conn, action['routine_id']) != action['generation'] or routine['status'] not in {'paused', 'stopped'}:
                raise PermissionError('action unavailable')
            now = datetime.now(UTC).isoformat()
            updated = conn.execute("UPDATE routines SET status='archived',updated_at=?,archived_at=? WHERE routine_id=? AND status=? AND version=?",
                                   (now, now, action['routine_id'], routine['status'], routine['version']))
            if updated.rowcount != 1:
                raise PermissionError('action unavailable')
            event_id, event_type, outcome = 'rae2-' + uuid.uuid4().hex, 'archived', 'delivered'
            conn.execute('INSERT INTO routine_action_outbox_v2 VALUES (?,?,?)', (action_id, event_id, event_type))
        mac = _receipt_mac(key, action, int(approved), outcome, event_id, event_type)
        conn.execute('INSERT INTO routine_action_receipt_v2 VALUES (?,?,?,?,?)', (action_id, int(approved), outcome, event_id, mac))
        if time.time() >= claims[3] or time.time() >= action['expires']:
            raise PermissionError('action unavailable')
        return outcome
