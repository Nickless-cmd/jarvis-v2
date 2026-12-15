"""Experimental versioned headless-key creation; not an erasure attestation.

No production caller is wired. A stamp proves only this atomic SQLite write,
not that older workers or another OS keyring cannot create additional keys.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import sqlite3
from datetime import UTC, datetime


class ProvenanceError(RuntimeError):
    pass


# Pure SQLite triggers keep unrelated runtime-state writes compatible with old
# connections. They fence known old writers, not hostile processes able to
# drop schema objects or write an independent OS keyring.
_TRIGGERS = {
    'key_provenance_insert_guard': "CREATE TRIGGER key_provenance_insert_guard BEFORE INSERT ON runtime_state_kv WHEN EXISTS (SELECT 1 FROM user_key_backend_provenance p WHERE NEW.key='user_dek:' || p.user_id) BEGIN SELECT RAISE(ABORT, 'protected key'); END",
    'key_provenance_update_guard': "CREATE TRIGGER key_provenance_update_guard BEFORE UPDATE ON runtime_state_kv WHEN EXISTS (SELECT 1 FROM user_key_backend_provenance p WHERE OLD.key='user_dek:' || p.user_id OR NEW.key='user_dek:' || p.user_id) BEGIN SELECT RAISE(ABORT, 'protected key'); END",
    'key_provenance_delete_guard': "CREATE TRIGGER key_provenance_delete_guard BEFORE DELETE ON runtime_state_kv WHEN EXISTS (SELECT 1 FROM user_key_backend_provenance p WHERE OLD.key='user_dek:' || p.user_id) BEGIN SELECT RAISE(ABORT, 'protected key'); END",
    'key_provenance_stamp_insert_guard': "CREATE TRIGGER key_provenance_stamp_insert_guard BEFORE INSERT ON user_key_backend_provenance WHEN EXISTS (SELECT 1 FROM user_key_backend_provenance p WHERE p.user_id=NEW.user_id) BEGIN SELECT RAISE(ABORT, 'protected key stamp'); END",
    'key_provenance_stamp_update_guard': "CREATE TRIGGER key_provenance_stamp_update_guard BEFORE UPDATE ON user_key_backend_provenance BEGIN SELECT RAISE(ABORT, 'protected key stamp'); END",
    'key_provenance_stamp_delete_guard': "CREATE TRIGGER key_provenance_stamp_delete_guard BEFORE DELETE ON user_key_backend_provenance BEGIN SELECT RAISE(ABORT, 'protected key stamp'); END",
}

# Only this exact prior fence is eligible for transactional migration.
_LEGACY_TRIGGERS = _TRIGGERS.copy()
for _name, _references in {
    'key_provenance_insert_guard': ('NEW',),
    'key_provenance_update_guard': ('OLD', 'NEW'),
    'key_provenance_delete_guard': ('OLD',),
}.items():
    _predicates = [
        f"(substr({_ref}.key,1,9)='user_dek:' AND EXISTS (SELECT 1 FROM user_key_backend_provenance p WHERE p.user_id=substr({_ref}.key,10)))"
        for _ref in _references
    ]
    _operation = _name.split('_')[2].upper()
    _TRIGGERS[_name] = (f"CREATE TRIGGER {_name} BEFORE {_operation} ON runtime_state_kv WHEN "
                        + ' OR '.join(_predicates)
                        + " BEGIN SELECT RAISE(ABORT, 'protected key'); END")


def _check_or_install_fence(conn):
    rows = conn.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger' AND name LIKE 'key_provenance_%_guard'").fetchall()
    found = {row[0]: row[1] for row in rows}
    if not found and not conn.execute('SELECT 1 FROM user_key_backend_provenance LIMIT 1').fetchone():
        for sql in _TRIGGERS.values():
            conn.execute(sql)
    elif found == _LEGACY_TRIGGERS:
        _remove_fence(conn)
        _install_fence(conn)
    elif found != _TRIGGERS:
        raise ProvenanceError('writer fence unavailable')


def _remove_fence(conn):
    for name in _TRIGGERS:
        conn.execute(f'DROP TRIGGER {name}')


def _install_fence(conn):
    for sql in _TRIGGERS.values():
        conn.execute(sql)


def create_headless_key(user_id: str) -> bytes:
    from core.runtime import db_core
    from core.runtime.secrets import read_runtime_key
    from core.services.encryption import encrypt
    uid = str(user_id or '').strip()
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', uid):
        raise ProvenanceError('invalid owner')
    try:
        kek = bytes.fromhex(str(read_runtime_key('encryption_kek', env_override='JARVISX_ENCRYPTION_KEK')))
        if len(kek) != 32:
            raise ValueError('invalid key')
    except (ValueError, RuntimeError, OSError) as exc:
        raise ProvenanceError('existing key encryption key unavailable') from exc
    key = os.urandom(32)
    wrapped = json.dumps(base64.b64encode(encrypt(key, kek)).decode('ascii'))
    conn = sqlite3.connect(str(db_core.DB_PATH), timeout=5)
    try:
        conn.execute('BEGIN IMMEDIATE')
        if conn.execute('SELECT 1 FROM runtime_state_kv WHERE key=?', ('user_dek:' + uid,)).fetchone():
            raise ProvenanceError('existing key is not eligible')
        conn.execute('''CREATE TABLE IF NOT EXISTS user_key_backend_provenance (
            user_id TEXT PRIMARY KEY, backend TEXT NOT NULL, version INTEGER NOT NULL,
            state TEXT NOT NULL, created_at TEXT NOT NULL, wrapped_digest TEXT NOT NULL)''')
        if conn.execute('SELECT 1 FROM user_key_backend_provenance WHERE user_id=?', (uid,)).fetchone():
            raise ProvenanceError('existing provenance is not eligible')
        _check_or_install_fence(conn)
        now = datetime.now(UTC).isoformat()
        conn.execute('INSERT INTO runtime_state_kv(key,value_json,updated_at) VALUES (?,?,?)', ('user_dek:' + uid, wrapped, now))
        conn.execute('INSERT INTO user_key_backend_provenance VALUES (?, ?, ?, ?, ?, ?)', (uid, 'headless', 1, 'active', now, hashlib.sha256(wrapped.encode('utf-8')).hexdigest()))
        conn.commit()
    finally:
        conn.close()
    db_core.clear_runtime_state_cache()
    return key


def erase_headless_key(user_id: str) -> str:
    """Erase the stamped SQLite copy only; never certifies global erasure.

    This prototype has no production caller and must not run while legacy
    writers can recreate keys. OS backends and all ciphertext stores are outside
    this operation's evidence.
    """
    from core.runtime import db_core
    uid = str(user_id or '').strip()
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', uid):
        raise ProvenanceError('invalid owner')
    conn = sqlite3.connect(str(db_core.DB_PATH), timeout=5)
    try:
        conn.execute('BEGIN IMMEDIATE')
        _check_or_install_fence(conn)
        row = conn.execute('SELECT backend,version,state,wrapped_digest FROM user_key_backend_provenance WHERE user_id=?', (uid,)).fetchone()
        if not row or row[0] != 'headless' or row[1] != 1 or row[2] not in ('active', 'erased'):
            raise ProvenanceError('backend identity unavailable')
        key_row = conn.execute('SELECT value_json FROM runtime_state_kv WHERE key=?', ('user_dek:' + uid,)).fetchone()
        exists = bool(key_row)
        if exists and hashlib.sha256(str(key_row[0]).encode('utf-8')).hexdigest() != row[3]:
            raise ProvenanceError('stamped key changed')
        if row[2] == 'erased' and exists:
            raise ProvenanceError('key recreated after erasure')
        if row[2] == 'active':
            # SQLite DDL is transactional: concurrent writers cannot see the
            # brief removal, and a crash rolls it back with the key changes.
            _remove_fence(conn)
            conn.execute('DELETE FROM runtime_state_kv WHERE key=?', ('user_dek:' + uid,))
            conn.execute("UPDATE user_key_backend_provenance SET state='erased' WHERE user_id=?", (uid,))
            _install_fence(conn)
        conn.commit()
    finally:
        conn.close()
    db_core.clear_runtime_state_cache()
    return 'deleted' if exists else 'already_absent'
