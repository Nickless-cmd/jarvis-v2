"""Read-only, deliberately incomplete v2-to-v1 rekey feasibility check.

This never rekeys. The caller must quiesce all writers and choose the actual
headless backend; no inspection can prove the process/fleet backend here.
"""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path

from core.services.encryption import DecryptionError, decrypt, encrypt
from core.services.keyring_store import read_existing_headless_user_key

_MARKER = 'enc:v2:'
_FIELDS = ('content', 'reasoning_content', 'content_json')


def _quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _require_write_gate_off(conn) -> None:
    row = conn.execute('SELECT value_json FROM runtime_state_kv WHERE key=?', ('chat_crypto_v2_write_pilot',)).fetchone()
    if row and json.loads(row[0]) is not False:
        raise ValueError('v2 writes must be disabled')


def _check_pastes(root: Path) -> None:
    if root.is_symlink() or not root.is_dir():
        raise ValueError('paste store unavailable')
    def fail(exc):
        raise exc
    for directory, dirs, files in os.walk(root, followlinks=False, onerror=fail):
        for name in dirs + files:
            path = Path(directory) / name
            if path.is_symlink():
                raise ValueError('paste store contains a link')
        for name in files:
            # The paste format and its hash-derived references need their own
            # transactional migration. Do not infer safety from raw byte scans.
            raise ValueError('paste store needs a separate migration')


def _member_keys(conn, uid: str, workspace: str, users: list, settings_file):
    row = conn.execute('SELECT role, workspace, deleted_at, discord_id_enc FROM users WHERE user_id=?', (uid,)).fetchone()
    if not row or row[2] or row[0] not in ('member', 'partner', 'guest') or not workspace or row[1] != workspace:
        raise ValueError('account binding unavailable')
    if conn.execute('SELECT count(*) FROM users WHERE workspace=? AND deleted_at IS NULL', (workspace,)).fetchone()[0] != 1:
        raise ValueError('workspace binding ambiguous')
    canonical = read_existing_headless_user_key(uid, conn=conn, settings_file=settings_file)
    if not canonical or not row[3]:
        raise ValueError('canonical key or alias unavailable')
    try:
        alias = decrypt(bytes(row[3]), canonical).decode('utf-8')
    except Exception as exc:
        raise ValueError('canonical alias unavailable') from exc
    # Old readers resolve workspace first and do not require DB identity.
    candidates = [u for u in users if isinstance(u, dict) and str(u.get('name') or '').strip()
                  and str(u.get('role') or 'member').strip().lower() != 'owner'
                  and str(u.get('workspace') or '').strip() == workspace
                  and str(u.get('discord_id') or '').strip()]
    if len(candidates) != 1 or str(candidates[0]['discord_id']).strip() != alias:
        raise ValueError('legacy workspace alias ambiguous')
    if sum(1 for u in users if isinstance(u, dict) and str(u.get('discord_id') or '').strip() == alias) != 1:
        raise ValueError('legacy alias ambiguous')
    legacy = read_existing_headless_user_key(alias, conn=conn, settings_file=settings_file)
    if not legacy:
        raise ValueError('legacy key unavailable')
    return canonical, legacy, alias


def _check_session_alias(conn, session_id: str, uid: str, alias: str, users: list) -> None:
    # Legacy session reads collect every registered member found in the rows.
    session = conn.execute('SELECT owner_user_id FROM chat_sessions WHERE session_id=?', (session_id,)).fetchone()
    if not session or session[0] != uid:
        raise ValueError('session owner unavailable or mismatched')
    valid = [u for u in users if isinstance(u, dict) and str(u.get('name') or '').strip()
             and str(u.get('discord_id') or '').strip() and str(u.get('workspace') or '').strip()
             and str(u.get('role') or 'member').strip().lower() != 'owner']
    found = set()
    for ws, uid in conn.execute('SELECT DISTINCT workspace_name, user_id FROM chat_messages WHERE session_id=?', (session_id,)):
        by_ws = [u for u in valid if str(u.get('workspace') or '').strip() == str(ws or '').strip()]
        by_uid = [u for u in valid if str(u.get('discord_id') or '').strip() == str(uid or '').strip()]
        matches = by_ws if by_ws else by_uid
        if len(matches) > 1:
            raise ValueError('legacy session identity ambiguous')
        if matches:
            found.add(str(matches[0]['discord_id']).strip())
    if found != {alias}:
        raise ValueError('legacy session identity mismatch')


def plan_sqlite_rekey(conn, *, settings_file: Path, users_file: Path, paste_dir: Path, backend: str) -> dict:
    """Validate chat-message v2 cells only; reject every other v2 location.

    Return counts only. This is not a migration or a rollback certificate.
    Pass a dedicated connection; it is read under one SQLite snapshot.
    """
    if backend != 'headless':
        raise ValueError('unsupported key backend')
    try:
        data = json.loads(users_file.read_text(encoding='utf-8'))
        users = data['users']
        if not isinstance(users, list):
            raise ValueError('invalid user registry')
        _check_pastes(paste_dir)
        owned_transaction = not conn.in_transaction
        if owned_transaction:
            conn.execute('BEGIN')
        try:
            _require_write_gate_off(conn)
            total = 0
            tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()
            for (table,) in tables:
                columns = [row[1] for row in conn.execute('SELECT * FROM pragma_table_info(?)', (table,))]
                for column in columns:
                    sql = f'SELECT count(*) FROM {_quote(table)} WHERE instr(CAST({_quote(column)} AS TEXT), ?) > 0'
                    # Escaped JSON can conceal the marker. Until all formats
                    # have parsers, conservatively refuse unicode escapes.
                    if conn.execute(sql, ('\\u',)).fetchone()[0]:
                        raise ValueError('encoded database text needs inventory')
                    count = conn.execute(sql, (_MARKER,)).fetchone()[0]
                    if count and (table != 'chat_messages' or column not in _FIELDS):
                        raise ValueError('unsupported v2 storage location')
                    total += count
            checked = 0
            if total:
                for sid, uid, ws, *values in conn.execute('SELECT session_id, user_id, workspace_name, content, reasoning_content, content_json FROM chat_messages'):
                    for value in values:
                        if not isinstance(value, str) or _MARKER not in value:
                            continue
                        if not value.startswith(_MARKER):
                            raise ValueError('unsupported embedded ciphertext')
                        key_id, encoded = value[len(_MARKER):].split(':', 1)
                        if key_id != uid:
                            raise ValueError('ciphertext owner mismatch')
                        key, _, alias = _member_keys(conn, uid, ws, users, settings_file)
                        _check_session_alias(conn, sid, uid, alias, users)
                        decrypt(base64.b64decode(encoded, validate=True), key).decode('utf-8')
                        checked += 1
            if checked != total:
                raise ValueError('incomplete scan')
            return {'chat_message_cells': checked, 'safe_to_rollback': False}
        finally:
            if owned_transaction:
                conn.rollback()
    except (OSError, KeyError, TypeError, UnicodeError, DecryptionError) as exc:
        raise ValueError('rekey plan incomplete') from exc


def apply_sqlite_rekey(conn, *, operation_id: str, settings_file: Path, users_file: Path,
                       paste_dir: Path, backend: str) -> int:
    """Rekey only proven chat cells and journal ciphertext in the same transaction.

    This is an offline primitive, not a rollout or a complete migration tool.
    Caller must drain every writer and retain v2-capable readers and backups.
    """
    operation_id = str(operation_id or '').strip()
    if not operation_id or len(operation_id) > 128 or conn.in_transaction or backend != 'headless':
        raise ValueError('operation needs an id and an idle connection')
    users_before, settings_before = users_file.read_bytes(), settings_file.read_bytes()
    env_before = os.environ.get('JARVISX_ENCRYPTION_KEK')
    conn.execute('BEGIN IMMEDIATE')
    try:
        _require_write_gate_off(conn)
        exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='chat_rekey_operations'").fetchone()
        if exists:
            op = conn.execute('SELECT status, cell_count FROM chat_rekey_operations WHERE operation_id=?', (operation_id,)).fetchone()
            if op and op[0] == 'applied':
                _check_pastes(paste_dir)
                users = json.loads(users_before)['users']
                if not isinstance(users, list):
                    raise ValueError('invalid user registry')
                for (table,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
                    if table in ('chat_rekey_journal', 'chat_rekey_operations'):
                        continue
                    for column in conn.execute('SELECT name FROM pragma_table_info(?)', (table,)):
                        if conn.execute(f'SELECT 1 FROM {_quote(table)} WHERE instr(CAST({_quote(column[0])} AS TEXT), ?) > 0 LIMIT 1', ('\\u',)).fetchone():
                            raise ValueError('encoded database text needs inventory')
                        if conn.execute(f'SELECT 1 FROM {_quote(table)} WHERE instr(CAST({_quote(column[0])} AS TEXT), ?) > 0 LIMIT 1', (_MARKER,)).fetchone():
                            raise ValueError('new v2 data outside journal')
                entries = conn.execute('SELECT row_id, column_name, session_id, user_id, workspace_name, before_value, after_value FROM chat_rekey_journal WHERE operation_id=?', (operation_id,)).fetchall()
                if len(entries) != op[1]:
                    raise ValueError('incomplete journal')
                for row_id, column, sid, uid, ws, before, after in entries:
                    if column not in _FIELDS:
                        raise ValueError('invalid journal')
                    row = conn.execute(f'SELECT {_quote(column)} FROM chat_messages WHERE id=? AND session_id=? AND user_id=? AND workspace_name=?', (row_id, sid, uid, ws)).fetchone()
                    if not row or row[0] != after:
                        raise ValueError('journal no longer matches')
                    canonical, legacy, alias = _member_keys(conn, uid, ws, users, settings_file)
                    _check_session_alias(conn, sid, uid, alias, users)
                    if not before.startswith(_MARKER + uid + ':') or not after.startswith('enc:v1:'):
                        raise ValueError('invalid journal ciphertext')
                    old = decrypt(base64.b64decode(before[len(_MARKER + uid + ':'):], validate=True), canonical)
                    new = decrypt(base64.b64decode(after[len('enc:v1:'):], validate=True), legacy)
                    if old != new:
                        raise ValueError('journal plaintext mismatch')
                conn.rollback()
                return int(op[1])
            raise ValueError('existing rekey journal requires recovery')
        report = plan_sqlite_rekey(conn, settings_file=settings_file, users_file=users_file,
                                   paste_dir=paste_dir, backend=backend)
        users = json.loads(users_before)['users']
        conn.execute('CREATE TABLE chat_rekey_operations (operation_id TEXT PRIMARY KEY, status TEXT NOT NULL, cell_count INTEGER NOT NULL)')
        conn.execute('CREATE TABLE chat_rekey_journal (operation_id TEXT NOT NULL, row_id INTEGER NOT NULL, column_name TEXT NOT NULL, session_id TEXT NOT NULL, user_id TEXT NOT NULL, workspace_name TEXT NOT NULL, before_value TEXT NOT NULL, after_value TEXT NOT NULL, PRIMARY KEY (operation_id, row_id, column_name))')
        conn.execute('INSERT INTO chat_rekey_operations VALUES (?, ?, ?)', (operation_id, 'applied', report['chat_message_cells']))
        count = 0
        rows = conn.execute('SELECT id, session_id, user_id, workspace_name, content, reasoning_content, content_json FROM chat_messages').fetchall()
        for row_id, sid, uid, ws, *values in rows:
            for column, value in zip(_FIELDS, values):
                if not isinstance(value, str) or not value.startswith(_MARKER):
                    continue
                canonical, legacy, alias = _member_keys(conn, uid, ws, users, settings_file)
                _check_session_alias(conn, sid, uid, alias, users)
                key_id, encoded = value[len(_MARKER):].split(':', 1)
                if key_id != uid:
                    raise ValueError('ciphertext owner mismatch')
                plain = decrypt(base64.b64decode(encoded, validate=True), canonical)
                after = 'enc:v1:' + base64.b64encode(encrypt(plain, legacy)).decode('ascii')
                conn.execute('INSERT INTO chat_rekey_journal VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                             (operation_id, row_id, column, sid, uid, ws, value, after))
                changed = conn.execute(f'UPDATE chat_messages SET {_quote(column)}=? WHERE id=? AND session_id=? AND user_id=? AND workspace_name=? AND {_quote(column)}=?',
                                       (after, row_id, sid, uid, ws, value)).rowcount
                if changed != 1:
                    raise ValueError('source row changed')
                count += 1
        if count != report['chat_message_cells'] or users_file.read_bytes() != users_before or settings_file.read_bytes() != settings_before or os.environ.get('JARVISX_ENCRYPTION_KEK') != env_before:
            raise ValueError('rekey inputs changed')
        _check_pastes(paste_dir)
        conn.commit()
        return count
    except BaseException:
        conn.rollback()
        raise


def rollback_sqlite_rekey(conn, *, operation_id: str) -> int:
    """Restore journalled v2 ciphertext if every migrated row is unchanged."""
    if conn.in_transaction or not str(operation_id or '').strip():
        raise ValueError('rollback needs an id and an idle connection')
    conn.execute('BEGIN IMMEDIATE')
    try:
        op = conn.execute('SELECT status, cell_count FROM chat_rekey_operations WHERE operation_id=?', (operation_id,)).fetchone()
        if not op or op[0] != 'applied':
            raise ValueError('operation is not applied')
        entries = conn.execute('SELECT row_id, column_name, session_id, user_id, workspace_name, before_value, after_value FROM chat_rekey_journal WHERE operation_id=?', (operation_id,)).fetchall()
        if len(entries) != op[1]:
            raise ValueError('incomplete journal')
        for row_id, column, sid, uid, ws, before, after in entries:
            if column not in _FIELDS or not before.startswith(_MARKER) or not after.startswith('enc:v1:'):
                raise ValueError('invalid journal')
            owner = conn.execute('SELECT owner_user_id FROM chat_sessions WHERE session_id=?', (sid,)).fetchone()
            if not owner or owner[0] != uid:
                raise ValueError('session owner changed')
            changed = conn.execute(f'UPDATE chat_messages SET {_quote(column)}=? WHERE id=? AND session_id=? AND user_id=? AND workspace_name=? AND {_quote(column)}=?',
                                   (before, row_id, sid, uid, ws, after)).rowcount
            if changed != 1:
                raise ValueError('migrated row changed')
        conn.execute('UPDATE chat_rekey_operations SET status=? WHERE operation_id=?', ('rolled_back', operation_id))
        conn.commit()
        return len(entries)
    except BaseException:
        conn.rollback()
        raise
