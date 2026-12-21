"""Unexposed, default-OFF SQLite pilot for one immutable pause decision.

This is not a flade/approval integration. Install only with all old workers
stopped; legacy entry points remain outside this contract. No external effects
are dispatched by this module.
"""
from __future__ import annotations

import json
import hashlib
import hmac
import math
import re
import sqlite3
import time
import uuid
from contextlib import closing
from datetime import UTC, datetime

from core.services import routine_mutation_generation as generations
from core.services import routine_pause_authority_epoch as authority_epoch

_TRIGGER = '''CREATE TRIGGER routine_pause_intent_immutable
    BEFORE UPDATE OF approval_id, principal, workspace, session_id, session_epoch, authority_epoch,
    routine_id, generation, revision, expires ON routine_pause_intents
    BEGIN SELECT RAISE(ABORT, 'immutable pause intent'); END'''
_TOOL_TRIGGER = '''CREATE TRIGGER routine_pause_tool_call_immutable
    BEFORE UPDATE ON routine_pause_tool_calls
    BEGIN SELECT RAISE(ABORT, 'immutable pause tool call'); END'''
_WRITER_TRIGGERS = tuple(
    f'''CREATE TRIGGER routine_pause_v1_{table}_{operation.lower()}
    BEFORE {operation} ON {table}
    WHEN routine_pause_writer_v1() != 1
    BEGIN SELECT RAISE(ABORT, 'pause writer unavailable'); END'''
    for table, operations in (
        ('routine_pause_intents', ('INSERT', 'UPDATE', 'DELETE')),
        ('routine_pause_events', ('INSERT', 'UPDATE', 'DELETE')),
        ('routine_pause_tool_calls', ('INSERT', 'DELETE')),
        ('routine_pause_event_provenance', ('INSERT', 'UPDATE', 'DELETE')),
        ('routine_pause_event_receipts', ('INSERT', 'UPDATE', 'DELETE')),
        ('routine_pause_denial_provenance', ('INSERT', 'UPDATE', 'DELETE')),
    )
    for operation in operations
)


def _enable_writer(conn):
    # Only the transaction that creates or decides an intention registers the
    # connection-local capability. Old worker connections cannot fire triggers.
    if not isinstance(conn, _PauseConnection):
        raise PermissionError('dedicated pause connection required')
    conn.create_function('routine_pause_writer_v1', 0, lambda: 1)


def _install_writer_barrier(conn):
    present = conn.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND name='routine_pause_v1_routine_pause_events_insert'").fetchone()
    if not present:
        # Existing events have no proven provenance. Do not silently bless them.
        for table in ('routine_pause_intents', 'routine_pause_events', 'routine_pause_tool_calls', 'routine_pause_event_provenance', 'routine_pause_event_receipts', 'routine_pause_denial_provenance'):
            if conn.execute(f'SELECT 1 FROM {table} LIMIT 1').fetchone():
                raise RuntimeError('pause writer migration requires empty stores')
        for trigger in _WRITER_TRIGGERS:
            conn.execute(trigger)


class _PauseConnection(sqlite3.Connection):
    """Dedicated, unpooled connection whose writer capability is not reused."""


def _connect():
    from core.runtime import db_core
    conn = sqlite3.connect(str(db_core.DB_PATH), timeout=5, factory=_PauseConnection)
    conn.row_factory = sqlite3.Row
    return conn


def _verify_schema(conn):
    generations.verify(conn)
    authority_epoch.verify(conn)
    for trigger in _WRITER_TRIGGERS:
        name = trigger.split()[2]
        row = conn.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name=?", (name,)).fetchone()
        if not row or ' '.join(row[0].lower().split()) != ' '.join(trigger.lower().split()):
            raise RuntimeError('pause writer barrier unavailable')
    row = conn.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name='routine_pause_intent_immutable'").fetchone()
    if not row or ' '.join(row[0].lower().split()) != ' '.join(_TRIGGER.lower().split()):
        raise RuntimeError('pause approval barrier unavailable')
    columns = {row[1] for row in conn.execute('PRAGMA table_info(routine_pause_events)')}
    if columns != {'approval_id', 'owner_user_id', 'routine_id', 'event_type', 'event_id'}:
        raise RuntimeError('pause event outbox unavailable')
    columns = {row[1] for row in conn.execute('PRAGMA table_info(routine_pause_event_provenance)')}
    if columns != {'approval_id', 'mac'}:
        raise RuntimeError('pause event provenance unavailable')
    columns = {row[1] for row in conn.execute('PRAGMA table_info(routine_pause_denial_provenance)')}
    if columns != {'approval_id', 'mac'}:
        raise RuntimeError('pause denial provenance unavailable')
    columns = {row[1] for row in conn.execute('PRAGMA table_info(routine_pause_event_receipts)')}
    if columns != {'approval_id', 'event_id', 'outcome'}:
        raise RuntimeError('pause event receipt store unavailable')
    columns = {row[1] for row in conn.execute('PRAGMA table_info(routine_pause_tool_calls)')}
    if columns != {'principal', 'session_id', 'session_epoch', 'run_id', 'call_hash', 'routine_id', 'approval_id', 'message_id', 'content_hash'}:
        raise RuntimeError('pause tool binding unavailable')
    row = conn.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name='routine_pause_tool_call_immutable'").fetchone()
    if not row or ' '.join(row[0].lower().split()) != ' '.join(_TOOL_TRIGGER.lower().split()):
        raise RuntimeError('pause tool binding barrier unavailable')
    unique_indexes = []
    for index in conn.execute('PRAGMA index_list(routine_pause_tool_calls)'):
        if index[2]:
            unique_indexes.append(tuple(r[2] for r in conn.execute('SELECT * FROM pragma_index_info(?)', (index[1],))))
    if ('principal', 'session_id', 'session_epoch', 'run_id') not in unique_indexes:
        raise RuntimeError('pause tool run uniqueness unavailable')


def install():
    """Install the immutable store after the generation migration, with workers stopped."""
    with closing(_connect()) as conn, conn:
        conn.execute('BEGIN IMMEDIATE')
        generations.verify(conn)
        authority_epoch.install(conn)
        exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='routine_pause_intents'").fetchone()
        conn.execute('''CREATE TABLE IF NOT EXISTS routine_pause_event_receipts (
            approval_id TEXT PRIMARY KEY, event_id TEXT NOT NULL UNIQUE,
            outcome TEXT NOT NULL CHECK(outcome IN ('projected', 'suppressed')))''')
        provenance_exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='routine_pause_event_provenance'").fetchone()
        if not provenance_exists and exists and conn.execute('SELECT 1 FROM routine_pause_events LIMIT 1').fetchone():
            raise RuntimeError('pause event migration requires empty outbox')
        conn.execute('''CREATE TABLE IF NOT EXISTS routine_pause_event_provenance (
            approval_id TEXT PRIMARY KEY, mac TEXT NOT NULL)''')
        denial_exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='routine_pause_denial_provenance'").fetchone()
        if not denial_exists and exists and conn.execute('SELECT 1 FROM routine_pause_intents LIMIT 1').fetchone():
            raise RuntimeError('pause denial migration requires empty intentions')
        conn.execute('''CREATE TABLE IF NOT EXISTS routine_pause_denial_provenance (
            approval_id TEXT PRIMARY KEY, mac TEXT NOT NULL)''')
        conn.execute('''CREATE TABLE IF NOT EXISTS routine_pause_tool_calls (
            principal TEXT NOT NULL, session_id TEXT NOT NULL, session_epoch INTEGER NOT NULL,
            run_id TEXT NOT NULL, call_hash TEXT NOT NULL, routine_id TEXT NOT NULL,
            approval_id TEXT NOT NULL UNIQUE, message_id TEXT NOT NULL UNIQUE, content_hash TEXT NOT NULL,
            PRIMARY KEY(principal,session_id,session_epoch,run_id,call_hash),
            UNIQUE(principal,session_id,session_epoch,run_id))''')
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND name='routine_pause_tool_call_immutable'").fetchone():
            conn.execute(_TOOL_TRIGGER)
        if exists:
            columns = {row[1] for row in conn.execute('PRAGMA table_info(routine_pause_intents)')}
            if 'authority_epoch' not in columns:
                # Old intentions were created without this provenance and stay unreadable.
                conn.execute('ALTER TABLE routine_pause_intents ADD COLUMN authority_epoch INTEGER')
                conn.execute('DROP TRIGGER routine_pause_intent_immutable')
                conn.execute(_TRIGGER)
            _install_writer_barrier(conn)
            _verify_schema(conn)
            return
        conn.execute('''CREATE TABLE routine_pause_intents (
            approval_id TEXT PRIMARY KEY, principal TEXT NOT NULL, workspace TEXT NOT NULL,
            session_id TEXT NOT NULL, session_epoch INTEGER NOT NULL, authority_epoch INTEGER NOT NULL, routine_id TEXT NOT NULL,
            generation INTEGER NOT NULL, revision INTEGER NOT NULL CHECK(revision=1),
            expires REAL NOT NULL, state TEXT NOT NULL DEFAULT 'pending')''')
        conn.execute('''CREATE TABLE routine_pause_events (
            approval_id TEXT PRIMARY KEY, owner_user_id TEXT NOT NULL, routine_id TEXT NOT NULL,
            event_type TEXT NOT NULL, event_id TEXT NOT NULL UNIQUE)''')
        conn.execute(_TRIGGER)
        _install_writer_barrier(conn)
        _verify_schema(conn)


def _claims():
    from core.services.attachment_authorization import _verified_credential
    from core.runtime.jarvisx_auth import verify_token
    from core.identity.workspace_context import current_user_id, current_workspace_name
    credential = _verified_credential.get()
    if not credential:
        raise PermissionError('verified HTTP credential required')
    try:
        claims = verify_token(credential)
        uid, role, jti = str(claims.get('sub') or ''), str(claims.get('role') or ''), str(claims.get('jti') or '')
        exp = claims.get('exp')
        generation = claims.get('canonical_generation')
        workspace = str(current_workspace_name() or '')
        if (not uid or uid != current_user_id() or not role or not jti or not workspace
                or claims.get('enhed') or type(generation) is not int or generation <= 0
                or type(exp) not in (int, float) or not math.isfinite(exp)):
            raise ValueError('invalid scope')
        return uid, role, jti, float(exp), workspace, generation
    except Exception as exc:
        raise PermissionError('verified HTTP credential required') from exc


def _authority(conn, claims, session_id):
    from core.identity.user_db import _REVOKED_KEY
    from core.services.flade_ui_kill_switch import is_active as _ui_kill_active
    uid, role, jti, exp, workspace, generation = claims
    if _ui_kill_active(conn):
        raise PermissionError('pause authority unavailable')
    flag = conn.execute("SELECT value_json FROM runtime_state_kv WHERE key='routine_pause_approval_pilot'").fetchone()
    projection_flag = conn.execute("SELECT value_json FROM runtime_state_kv WHERE key='tool_client_projection_pilot'").fetchone()
    revoked = conn.execute('SELECT value_json FROM runtime_state_kv WHERE key=?', (_REVOKED_KEY,)).fetchone()
    try:
        if (not flag or json.loads(flag[0]) is not True or not projection_flag
                or json.loads(projection_flag[0]) is not True):
            raise ValueError('pilot off')
        revoked_list = json.loads(revoked[0]) if revoked else []
        if (not isinstance(revoked_list, list)
                or not all(isinstance(value, str) for value in revoked_list)
                or jti in revoked_list or time.time() >= exp):
            raise ValueError('credential revoked')
        user = conn.execute('SELECT id,role,workspace,deleted_at FROM users WHERE user_id=?', (uid,)).fetchone()
        session = conn.execute('SELECT id,owner_user_id,archived FROM chat_sessions WHERE session_id=?', (session_id,)).fetchone()
        if not user or user['id'] != generation or user['role'] != role or user['workspace'] != workspace or user['deleted_at'] is not None:
            raise ValueError('account changed')
        if not session or session['archived'] or session['owner_user_id'] != uid:
            raise ValueError('session denied')
        return int(session['id'])
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        raise PermissionError('pause authority unavailable') from exc


def _routine(conn, claims, routine_id):
    from core.runtime import config
    from core.services import keyring_store
    from core.services.encryption import decrypt
    uid, workspace = claims[0], claims[4]
    row = conn.execute('SELECT * FROM routines WHERE routine_id=?', (routine_id,)).fetchone()
    if not row or row['owner_user_id'] != uid or row['access_scope'] != 'user_private':
        raise PermissionError('routine unavailable')
    try:
        # A key-creating lookup can write using a different connection while
        # this connection holds BEGIN IMMEDIATE. Read only the existing headless
        # key through this exact transaction; an OS-keyring backend is unknown.
        if keyring_store._keyring() is not None:
            raise ValueError('headless key required')
        key = keyring_store.read_existing_headless_user_key(uid, conn=conn, settings_file=config.SETTINGS_FILE)
        if not isinstance(key, bytes) or len(key) != 32:
            raise ValueError('existing key required')
        ws = json.loads(decrypt(bytes(row['workspace_enc']), key).decode('utf-8'))
        if not isinstance(ws, dict) or ws.get('name') != workspace:
            raise ValueError('workspace changed')
    except Exception as exc:
        raise PermissionError('routine unavailable') from exc
    return row, key


def _prepare_locked(conn, claims, session_id: str, routine_id: str, epoch: int) -> dict:
    from core.services.encryption import decrypt
    row, key = _routine(conn, claims, routine_id)
    if row['status'] != 'active':
        raise ValueError('routine is not active')
    generation = generations.current(conn, routine_id)
    name = decrypt(bytes(row['name_enc']), key).decode('utf-8')
    if not name or len(name) > 160:
        raise ValueError('routine name is unavailable')
    aid = 'rpa-' + uuid.uuid4().hex
    conn.execute('INSERT INTO routine_pause_intents (approval_id,principal,workspace,session_id,session_epoch,authority_epoch,routine_id,generation,revision,expires) VALUES (?,?,?,?,?,?,?,?,?,?)',
                 (aid, claims[0], claims[4], session_id, epoch, authority_epoch.current(conn, session_id), routine_id, generation, 1, time.time() + 600))
    return {'approval_id': aid, 'surface_id': aid, 'revision': 1, 'routine_id': routine_id,
            'name': name, 'action': 'pause', 'generation': generation}


def prepare(session_id: str, routine_id: str) -> dict:
    claims = _claims()
    with closing(_connect()) as conn, conn:
        _enable_writer(conn)
        conn.execute('BEGIN IMMEDIATE')
        _verify_schema(conn)
        epoch = _authority(conn, claims, session_id)
        return _prepare_locked(conn, claims, session_id, routine_id, epoch)


def _source_matches(conn, binding, workspace: str) -> bool:
    from core.runtime.db_session_ledger import storage_mode
    if storage_mode(binding['session_id'], conn=conn) != 'legacy':
        return False
    row = conn.execute('SELECT role,session_id,run_id,user_id,workspace_name,content,content_json FROM chat_messages WHERE message_id=?',
                       (binding['message_id'],)).fetchone()
    if (not row or row['role'] != 'approval_request' or row['session_id'] != binding['session_id']
            or row['run_id'] != binding['run_id'] or row['user_id'] != binding['principal']
            or row['workspace_name'] != workspace or row['content_json'] is not None
            or not isinstance(row['content'], str)):
        return False
    return hmac.compare_digest(hashlib.sha256(row['content'].encode('utf-8')).hexdigest(), binding['content_hash'])


def _check_bound_source(conn, intent, *, required: bool = False) -> None:
    binding = conn.execute('SELECT * FROM routine_pause_tool_calls WHERE approval_id=?', (intent['approval_id'],)).fetchone()
    if (required and not binding) or (binding and (binding['principal'] != intent['principal'] or binding['session_id'] != intent['session_id']
                    or binding['session_epoch'] != intent['session_epoch'] or binding['routine_id'] != intent['routine_id']
                    or not _source_matches(conn, binding, intent['workspace']))):
        raise PermissionError('approval source unavailable')


def _event_mac(key: bytes, intent, event) -> str:
    # Explicit, versioned and length-safe serialization of the complete fixed
    # intent and the committed event; never hash low-entropy values unkeyed.
    import json
    fields = [intent[k] for k in ('approval_id', 'principal', 'workspace', 'session_id',
              'session_epoch', 'authority_epoch', 'routine_id', 'generation', 'revision', 'expires')]
    fields += [event[k] for k in ('approval_id', 'owner_user_id', 'routine_id', 'event_type', 'event_id')]
    body = json.dumps(fields, ensure_ascii=True, separators=(',', ':'), allow_nan=False).encode()
    return hmac.new(key, b'jarvis:pause-event:v1\0' + body, hashlib.sha256).hexdigest()


def verify_event_provenance(conn, intent, event, key: bytes) -> None:
    proof = conn.execute('SELECT mac FROM routine_pause_event_provenance WHERE approval_id=?', (intent['approval_id'],)).fetchone()
    if not proof or not isinstance(proof['mac'], str) or not hmac.compare_digest(proof['mac'], _event_mac(key, intent, event)):
        raise PermissionError('event provenance unavailable')


def _denial_mac(key: bytes, intent) -> str:
    import json
    fields = [intent[k] for k in ('approval_id', 'principal', 'workspace', 'session_id',
              'session_epoch', 'authority_epoch', 'routine_id', 'generation', 'revision', 'expires')]
    body = json.dumps(fields, ensure_ascii=True, separators=(',', ':'), allow_nan=False).encode()
    return hmac.new(key, b'jarvis:pause-denial:v1\0' + body, hashlib.sha256).hexdigest()


def _verify_denial(conn, intent, key: bytes) -> None:
    proof = conn.execute('SELECT mac FROM routine_pause_denial_provenance WHERE approval_id=?', (intent['approval_id'],)).fetchone()
    if not proof or not isinstance(proof['mac'], str) or not hmac.compare_digest(proof['mac'], _denial_mac(key, intent)):
        raise PermissionError('denial provenance unavailable')


_ALLOWED_PAUSE_TOOLS = frozenset({'prepare_routine_pause', 'routine_change'})


def _verify_pause_home(conn, claims, session_id: str, row, key: bytes, *,
                       expected_domain: str | None = None, require_booking: bool = True) -> None:
    from core.services.routine_scoped_mutation import verify_booked_home_on_conn
    try:
        verify_booked_home_on_conn(
            conn, owner_user_id=claims[0], workspace=claims[4], session_id=session_id,
            row=row, key=key, expected_domain=expected_domain, require_booking=require_booking,
        )
    except Exception as exc:
        raise PermissionError('routine home unavailable') from exc


def prepare_from_tool(routine_id: str, *, expected_tool: str | None = None,
                      expected_version: int | None = None) -> dict:
    """Create one private intention for an authenticated native Chat/Code tool call.

    The bound legacy chat message is committed atomically with the intention.
    The return value is for trusted server code and must not be sent as a model
    tool result.
    """
    from core.identity.workspace_context import current_session_id
    from core.runtime import config
    from core.services import chat_crypto, keyring_store, routine_pause_run_scope
    from core.runtime.db_session_ledger import storage_mode
    from core.services.chat_message_write import insert_prepared_legacy_row
    from core.services.encryption import decrypt
    from core.services.tool_execution_trace import current_execution_scope
    from core.tools.tool_scoping import current_tool_scope

    bound = current_execution_scope()
    scope = routine_pause_run_scope.current.get()
    mode = current_tool_scope()
    if not bound or mode not in {'chat', 'code'} or not isinstance(routine_id, str) or not routine_id:
        raise PermissionError('tool authority unavailable')
    run_id, session_id, call_id, name = bound
    cur_sid = current_session_id()
    if (name not in _ALLOWED_PAUSE_TOOLS
            or (expected_tool is not None and name != expected_tool)
            or (cur_sid and cur_sid != session_id)
            or not re.fullmatch(r'visible-[0-9a-f]{32}', run_id or '')
            or not isinstance(call_id, str) or not call_id or len(call_id) > 200):
        raise PermissionError('tool authority unavailable')
    claims = _claims()
    if claims[1] != 'owner':
        raise PermissionError('tool authority unavailable')
    with closing(_connect()) as conn, conn:
        _enable_writer(conn)
        conn.execute('BEGIN IMMEDIATE')
        _verify_schema(conn)
        if not routine_pause_run_scope.verify(conn, scope, claims, session_id):
            raise PermissionError('tool authority unavailable')
        if keyring_store._keyring() is not None:
            raise PermissionError('tool authority unavailable')
        key = keyring_store.read_existing_headless_user_key(claims[0], conn=conn, settings_file=config.SETTINGS_FILE)
        if not isinstance(key, bytes) or len(key) != 32:
            raise PermissionError('tool authority unavailable')
        call_hash = hmac.new(key, b'jarvis:pause-tool-call:v1\0' + call_id.encode('utf-8'), hashlib.sha256).hexdigest()
        existing_rows = conn.execute('SELECT * FROM routine_pause_tool_calls WHERE principal=? AND session_id=? AND session_epoch=? AND run_id=?',
                                     (claims[0], session_id, scope.session_epoch, run_id)).fetchall()
        if existing_rows:
            if len(existing_rows) != 1:
                raise ValueError('tool call binding unavailable')
            existing = existing_rows[0]
            if existing['routine_id'] != routine_id or not hmac.compare_digest(existing['call_hash'], call_hash):
                raise ValueError('tool call payload changed')
            intent = conn.execute('SELECT * FROM routine_pause_intents WHERE approval_id=?', (existing['approval_id'],)).fetchone()
            row, key = _routine(conn, claims, routine_id)
            _verify_pause_home(conn, claims, session_id, row, key, expected_domain=mode, require_booking=True)
            if expected_version is not None and int(row['version']) != int(expected_version):
                raise ValueError('stale routine version')
            if (not intent or intent['principal'] != claims[0] or intent['workspace'] != claims[4]
                    or intent['session_id'] != session_id or intent['session_epoch'] != scope.session_epoch
                    or intent['authority_epoch'] != scope.authority_epoch
                    or intent['routine_id'] != routine_id or intent['revision'] != 1
                    or not _source_matches(conn, existing, claims[4])
                    or intent['state'] != 'pending' or time.time() >= intent['expires']
                    or row['status'] != 'active' or generations.current(conn, routine_id) != intent['generation']):
                raise PermissionError('tool intention unavailable')
            result = {'approval_id': intent['approval_id'], 'surface_id': intent['approval_id'],
                      'revision': intent['revision'], 'routine_id': routine_id,
                      'name': decrypt(bytes(row['name_enc']), key).decode('utf-8'),
                      'action': 'pause', 'generation': intent['generation']}
        else:
            row, row_key = _routine(conn, claims, routine_id)
            _verify_pause_home(conn, claims, session_id, row, row_key, expected_domain=mode, require_booking=True)
            if expected_version is not None and int(row['version']) != int(expected_version):
                raise ValueError('stale routine version')
            # Ledger/shadow publication requires a fenced ledger append and
            # authoritative materialisation; until then only legacy is safe.
            if storage_mode(session_id, conn=conn) != 'legacy':
                raise PermissionError('tool surface unavailable')
            result = _prepare_locked(conn, claims, session_id, routine_id, scope.session_epoch)
            message_id = 'message-' + uuid.uuid4().hex
            member = chat_crypto.medlem_for_raekke(user_id=claims[0], workspace_name=claims[4], conn=conn)
            if claims[1] in {'member', 'partner', 'guest'} and not member:
                raise PermissionError('tool surface unavailable')
            text = 'Godkendelse af rutinepause afventer.'
            if member:
                key_id = member[len(chat_crypto._CANONICAL_KEY):] if member.startswith(chat_crypto._CANONICAL_KEY) else member
                message_key = keyring_store.read_existing_headless_user_key(key_id, conn=conn, settings_file=config.SETTINGS_FILE)
                if not isinstance(message_key, bytes) or len(message_key) != 32:
                    raise PermissionError('tool surface unavailable')
                text = chat_crypto.krypter(text, member, key=message_key, conn=conn)
            timestamp = datetime.now(UTC).isoformat()
            insert_prepared_legacy_row(conn, message_id=message_id, session_id=session_id,
                                       role='approval_request', content=text, user_id=claims[0],
                                       workspace_name=claims[4], reasoning_content='', content_json=None,
                                       created_at=timestamp, encrypted=int(bool(member)), run_id=run_id)
            conn.execute('UPDATE chat_sessions SET updated_at=? WHERE session_id=?', (timestamp, session_id))
            content_hash = hashlib.sha256(text.encode('utf-8')).hexdigest()
            conn.execute('INSERT INTO routine_pause_tool_calls VALUES (?,?,?,?,?,?,?,?,?)',
                         (claims[0], session_id, scope.session_epoch, run_id, call_hash, routine_id,
                          result['approval_id'], message_id, content_hash))
        if time.time() >= claims[3]:
            raise PermissionError('tool authority expired')
        return result


def read_surface(surface_id: str, *, require_source: bool = False) -> dict:
    """Rebuild the fixed approval view from its server-owned immutable row."""
    from core.services.encryption import decrypt
    claims = _claims()
    with closing(_connect()) as conn, conn:
        conn.execute('BEGIN IMMEDIATE')
        _verify_schema(conn)
        intent = conn.execute('SELECT * FROM routine_pause_intents WHERE approval_id=?', (surface_id,)).fetchone()
        if not intent or intent['principal'] != claims[0] or intent['workspace'] != claims[4]:
            raise PermissionError('approval unavailable')
        if (_authority(conn, claims, intent['session_id']) != intent['session_epoch']
                or authority_epoch.current(conn, intent['session_id']) != intent['authority_epoch']):
            raise PermissionError('approval unavailable')
        _check_bound_source(conn, intent, required=require_source)
        row, key = _routine(conn, claims, intent['routine_id'])
        has_binding = conn.execute('SELECT 1 FROM routine_pause_tool_calls WHERE approval_id=?', (surface_id,)).fetchone() is not None
        if has_binding and claims[1] != 'owner':
            raise PermissionError('approval unavailable')
        _verify_pause_home(conn, claims, intent['session_id'], row, key, require_booking=has_binding)
        generation = generations.current(conn, intent['routine_id'])
        if intent['state'] == 'pending':
            if time.time() >= intent['expires'] or row['status'] != 'active' or generation != intent['generation']:
                raise PermissionError('approval unavailable')
        elif intent['state'] == 'delivered':
            event = conn.execute('SELECT * FROM routine_pause_events WHERE approval_id=?', (surface_id,)).fetchone()
            if not event or event['owner_user_id'] != claims[0] or event['routine_id'] != intent['routine_id'] or event['event_type'] != 'paused':
                raise PermissionError('approval unavailable')
            verify_event_provenance(conn, intent, event, key)
        elif intent['state'] == 'denied':
            _verify_denial(conn, intent, key)
        else:
            raise PermissionError('approval unavailable')
        name = decrypt(bytes(row['name_enc']), key).decode('utf-8')
        if not name or len(name) > 160:
            raise PermissionError('approval unavailable')
        if time.time() >= claims[3]:
            raise PermissionError('approval unavailable')
        result = {'approval_id': intent['approval_id'], 'surface_id': intent['approval_id'],
                'revision': intent['revision'], 'routine_id': intent['routine_id'],
                'name': name, 'action': 'pause', 'generation': intent['generation']}
        if intent['state'] == 'delivered':
            result.update(status='delivered', current_paused=row['status'] == 'paused' and generation == intent['generation'] + 1)
        elif intent['state'] == 'denied':
            result.update(status='denied')
        return result


def read_surface_for_message(session_id: str, message_id: str) -> dict:
    """Resolve a persisted message only through the server-owned binding."""
    if not isinstance(message_id, str) or not re.fullmatch(r'message-[0-9a-f]{32}', message_id):
        raise PermissionError('approval unavailable')
    with closing(_connect()) as conn:
        row = conn.execute('SELECT approval_id FROM routine_pause_tool_calls WHERE session_id=? AND message_id=?',
                           (session_id, message_id)).fetchone()
    if not row:
        raise PermissionError('approval unavailable')
    return read_surface(row['approval_id'], require_source=True)


def has_live_tool_surface(*, session_id: str, run_id: str, call_id: str) -> bool:
    """Verify a producer binding without releasing its approval identifier."""
    from core.runtime import config
    from core.services import keyring_store, routine_pause_run_scope
    try:
        scope, claims = routine_pause_run_scope.current.get(), _claims()
        if claims[1] != 'owner' or not isinstance(call_id, str) or not call_id or len(call_id) > 200:
            return False
        with closing(_connect()) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            _verify_schema(conn)
            if not routine_pause_run_scope.verify(conn, scope, claims, session_id):
                return False
            key = keyring_store.read_existing_headless_user_key(claims[0], conn=conn, settings_file=config.SETTINGS_FILE)
            if not isinstance(key, bytes) or len(key) != 32:
                return False
            call_hash = hmac.new(key, b'jarvis:pause-tool-call:v1\0' + call_id.encode('utf-8'), hashlib.sha256).hexdigest()
            binding = conn.execute('SELECT * FROM routine_pause_tool_calls WHERE principal=? AND session_id=? AND session_epoch=? AND run_id=? AND call_hash=?',
                                   (claims[0], session_id, scope.session_epoch, run_id, call_hash)).fetchone()
            if not binding:
                return False
            intent = conn.execute('SELECT * FROM routine_pause_intents WHERE approval_id=?', (binding['approval_id'],)).fetchone()
            if not intent or intent['state'] != 'pending' or time.time() >= intent['expires']:
                return False
            _check_bound_source(conn, intent, required=True)
            row, row_key = _routine(conn, claims, intent['routine_id'])
            _verify_pause_home(conn, claims, session_id, row, row_key, require_booking=True)
            return (row['status'] == 'active' and generations.current(conn, intent['routine_id']) == intent['generation']
                    and time.time() < claims[3])
    except Exception as exc:
        import logging
        logging.getLogger(__name__).warning("routine_pause_transaction.has_active_tool_call fail-closed: %s", exc)
        return False


def decide(approval_id: str, *, approved: bool, revision: int, require_source: bool = False) -> str:
    if type(approved) is not bool or type(revision) is not int:
        raise ValueError('decision and revision are required')
    claims = _claims()
    with closing(_connect()) as conn, conn:
        _enable_writer(conn)
        conn.execute('BEGIN IMMEDIATE')
        _verify_schema(conn)
        intent = conn.execute('SELECT * FROM routine_pause_intents WHERE approval_id=?', (approval_id,)).fetchone()
        if not intent or intent['principal'] != claims[0] or intent['workspace'] != claims[4]:
            raise PermissionError('approval unavailable')
        epoch = _authority(conn, claims, intent['session_id'])
        if epoch != intent['session_epoch'] or authority_epoch.current(conn, intent['session_id']) != intent['authority_epoch']:
            raise PermissionError('approval unavailable')
        _check_bound_source(conn, intent, required=require_source)
        if revision != intent['revision']:
            return 'conflict'
        row, _key = _routine(conn, claims, intent['routine_id'])
        has_binding = conn.execute('SELECT 1 FROM routine_pause_tool_calls WHERE approval_id=?', (approval_id,)).fetchone() is not None
        if has_binding and claims[1] != 'owner':
            raise PermissionError('approval unavailable')
        _verify_pause_home(conn, claims, intent['session_id'], row, _key, require_booking=has_binding)
        state = intent['state']
        if state != 'pending':
            if approved and state == 'delivered':
                event = conn.execute('SELECT * FROM routine_pause_events WHERE approval_id=?', (approval_id,)).fetchone()
                if not event:
                    raise PermissionError('event provenance unavailable')
                verify_event_provenance(conn, intent, event, _key)
                if time.time() >= claims[3]:
                    raise PermissionError('pause authority expired')
            if not approved and state == 'denied':
                _verify_denial(conn, intent, _key)
                if time.time() >= claims[3]:
                    raise PermissionError('pause authority expired')
            return state if (approved and state in {'delivered', 'stale'} or not approved and state == 'denied') else 'conflict'
        if time.time() >= intent['expires']:
            conn.execute("UPDATE routine_pause_intents SET state='expired' WHERE approval_id=?", (approval_id,))
            return 'expired'
        if not approved:
            conn.execute("UPDATE routine_pause_intents SET state='denied' WHERE approval_id=?", (approval_id,))
            conn.execute('INSERT INTO routine_pause_denial_provenance VALUES (?,?)', (approval_id, _denial_mac(_key, intent)))
            if time.time() >= claims[3] or time.time() >= intent['expires']:
                raise PermissionError('pause authority expired')
            return 'denied'
        if generations.current(conn, intent['routine_id']) != intent['generation'] or row['status'] != 'active':
            conn.execute("UPDATE routine_pause_intents SET state='stale' WHERE approval_id=?", (approval_id,))
            return 'stale'
        if time.time() >= claims[3] or time.time() >= intent['expires']:
            raise PermissionError('pause authority expired')
        updated_at = datetime.now(UTC).isoformat()
        changed = conn.execute("UPDATE routines SET status='paused',updated_at=? WHERE routine_id=? AND status='active'",
                               (updated_at, intent['routine_id']))
        if changed.rowcount != 1:
            raise RuntimeError('pause CAS failed')
        conn.execute("UPDATE routine_pause_intents SET state='delivered' WHERE approval_id=? AND state='pending'", (approval_id,))
        conn.execute('INSERT INTO routine_pause_events VALUES (?,?,?,?,?)',
                     (approval_id, claims[0], intent['routine_id'], 'paused',
                      f"{intent['routine_id']}:paused:{updated_at}"))
        event = conn.execute('SELECT * FROM routine_pause_events WHERE approval_id=?', (approval_id,)).fetchone()
        conn.execute('INSERT INTO routine_pause_event_provenance VALUES (?,?)',
                     (approval_id, _event_mac(_key, intent, event)))
        if time.time() >= claims[3] or time.time() >= intent['expires']:
            raise PermissionError('pause authority expired')
        return 'delivered'
