"""Experimental immutable action manifests; deliberately not wired to dispatch.

Callers must supply authority verified inside the same locked transaction. This
module does not authenticate callers, install itself, or perform any action.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import math
import re
import sqlite3
import uuid

_ACTIONS = frozenset({'pause', 'archive'})
_FIELDS = ('principal', 'workspace', 'session_id', 'session_epoch', 'run_id', 'source_message_id', 'source_digest', 'call_digest', 'action', 'routine_id', 'generation', 'revision', 'expires')
_CREATE = '''CREATE TABLE routine_action_manifest_v2 (
    action_id TEXT PRIMARY KEY, principal TEXT NOT NULL, workspace TEXT NOT NULL,
    session_id TEXT NOT NULL, session_epoch INTEGER NOT NULL, run_id TEXT NOT NULL,
    source_message_id TEXT NOT NULL, source_digest TEXT NOT NULL, call_digest TEXT NOT NULL, action TEXT NOT NULL,
    routine_id TEXT NOT NULL, generation INTEGER NOT NULL, revision INTEGER NOT NULL, expires REAL NOT NULL,
    mac TEXT NOT NULL, UNIQUE(principal, workspace, session_id, session_epoch, run_id))'''
_TRIGGERS = (
    "CREATE TRIGGER routine_action_manifest_v2_no_update BEFORE UPDATE ON routine_action_manifest_v2 BEGIN SELECT RAISE(ABORT, 'immutable action'); END",
    "CREATE TRIGGER routine_action_manifest_v2_no_delete BEFORE DELETE ON routine_action_manifest_v2 BEGIN SELECT RAISE(ABORT, 'immutable action'); END",
    "CREATE TRIGGER routine_action_manifest_v2_no_replace BEFORE INSERT ON routine_action_manifest_v2 WHEN EXISTS (SELECT 1 FROM routine_action_manifest_v2 WHERE action_id=NEW.action_id OR (principal=NEW.principal AND workspace=NEW.workspace AND session_id=NEW.session_id AND session_epoch=NEW.session_epoch AND run_id=NEW.run_id)) BEGIN SELECT RAISE(ABORT, 'immutable action'); END",
)
_AUX_TABLES = {
    'routine_action_receipt_v2': '''CREATE TABLE routine_action_receipt_v2 (
        action_id TEXT PRIMARY KEY, approved INTEGER NOT NULL, outcome TEXT NOT NULL,
        event_id TEXT NOT NULL, mac TEXT NOT NULL)''',
    'routine_action_outbox_v2': '''CREATE TABLE routine_action_outbox_v2 (
        action_id TEXT PRIMARY KEY, event_id TEXT NOT NULL UNIQUE, event_type TEXT NOT NULL)''',
}
_AUX_TRIGGERS = tuple(
    f"CREATE TRIGGER {table}_no_{operation.lower()} BEFORE {operation} ON {table} BEGIN SELECT RAISE(ABORT, 'immutable action receipt'); END"
    for table in _AUX_TABLES for operation in ('UPDATE', 'DELETE')
) + tuple(
    f"CREATE TRIGGER {table}_no_replace BEFORE INSERT ON {table} WHEN EXISTS (SELECT 1 FROM {table} WHERE action_id=NEW.action_id" + (" OR event_id=NEW.event_id" if table == 'routine_action_outbox_v2' else "") + ") BEGIN SELECT RAISE(ABORT, 'immutable action receipt'); END"
    for table in _AUX_TABLES
)


def _locked(conn):
    if not conn.in_transaction:
        raise RuntimeError('caller must hold the migration or action transaction')


def install(conn):
    """Install on an empty v2 namespace; never migrate or bless v1 rows."""
    _locked(conn)
    existing = conn.execute("SELECT 1 FROM sqlite_master WHERE name='routine_action_manifest_v2'").fetchone()
    if existing:
        verify_schema(conn)
        return
    conn.execute(_CREATE)
    for sql in _AUX_TABLES.values():
        conn.execute(sql)
    for trigger in (*_TRIGGERS, *_AUX_TRIGGERS):
        conn.execute(trigger)
    verify_schema(conn)


def verify_schema(conn):
    row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='routine_action_manifest_v2'").fetchone()
    if not row or ' '.join(row[0].lower().split()) != ' '.join(_CREATE.lower().split()):
        raise RuntimeError('action manifest schema unavailable')
    for name, sql in _AUX_TABLES.items():
        row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()
        if not row or ' '.join(row[0].lower().split()) != ' '.join(sql.lower().split()):
            raise RuntimeError('action receipt schema unavailable')
    for sql in (*_TRIGGERS, *_AUX_TRIGGERS):
        name = sql.split()[2]
        row = conn.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name=?", (name,)).fetchone()
        if not row or ' '.join(row[0].lower().split()) != ' '.join(sql.lower().split()):
            raise RuntimeError('action manifest fence unavailable')


def _validate(key, values):
    if not isinstance(key, bytes) or len(key) != 32:
        raise ValueError('action key unavailable')
    for field in ('principal', 'workspace', 'session_id', 'run_id', 'source_message_id', 'source_digest', 'call_digest', 'routine_id'):
        value = values.get(field)
        if not isinstance(value, str) or not value or len(value) > 200:
            raise ValueError('invalid action scope')
    for field in ('session_epoch', 'generation', 'revision'):
        if type(values.get(field)) is not int or values[field] <= 0:
            raise ValueError('invalid action revision')
    if values.get('revision') != 1 or values.get('action') not in _ACTIONS:
        raise ValueError('unsupported action')
    if type(values.get('expires')) is not float or not math.isfinite(values['expires']) or values['expires'] <= 0:
        raise ValueError('invalid action expiry')
    if not re.fullmatch(r'visible-[0-9a-f]{32}', values['run_id']) or not re.fullmatch(r'message-[0-9a-f]{32}', values['source_message_id']) or not re.fullmatch(r'[0-9a-f]{64}', values['source_digest']) or not re.fullmatch(r'[0-9a-f]{64}', values['call_digest']):
        raise ValueError('invalid action source')


def _mac(key, action_id, values):
    body = json.dumps([action_id, *[values[field] for field in _FIELDS]], ensure_ascii=True,
                      separators=(',', ':'), allow_nan=False).encode()
    return hmac.new(key, b'jarvis:routine-action-manifest:v2\0' + body, hashlib.sha256).hexdigest()


def issue(conn, *, key, **values):
    _locked(conn)
    verify_schema(conn)
    if set(values) != set(_FIELDS):
        raise ValueError('unexpected action fields')
    _validate(key, values)
    existing = conn.execute('''SELECT action_id FROM routine_action_manifest_v2
        WHERE principal=? AND workspace=? AND session_id=? AND session_epoch=? AND run_id=?''',
        tuple(values[field] for field in ('principal', 'workspace', 'session_id', 'session_epoch', 'run_id'))).fetchone()
    if existing:
        verify(conn, existing[0], key=key, **values)
        return existing[0]
    action_id = 'ram2-' + uuid.uuid4().hex
    conn.execute('INSERT INTO routine_action_manifest_v2 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                 (action_id, *[values[field] for field in _FIELDS], _mac(key, action_id, values)))
    return action_id


def verify(conn, action_id, *, key, **values):
    _locked(conn)
    verify_schema(conn)
    if not isinstance(action_id, str) or not re.fullmatch(r'ram2-[0-9a-f]{32}', action_id) or set(values) != set(_FIELDS):
        raise PermissionError('action unavailable')
    try:
        _validate(key, values)
        row = conn.execute('SELECT * FROM routine_action_manifest_v2 WHERE action_id=?', (action_id,)).fetchone()
        if row is None:
            raise ValueError('missing')
        stored = dict(zip(('action_id', *_FIELDS, 'mac'), row))
        if any(stored[field] != values[field] for field in _FIELDS):
            raise ValueError('scope changed')
        if not hmac.compare_digest(stored['mac'], _mac(key, action_id, values)):
            raise ValueError('proof changed')
    except (TypeError, ValueError):
        raise PermissionError('action unavailable') from None
    return True
