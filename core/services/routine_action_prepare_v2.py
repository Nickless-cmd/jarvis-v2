"""Unwired server producer for a source-bound routine archive intention.

No tool, HTTP or UI entrypoint invokes this module. It cannot execute a change.
The caller and run must already carry the ordinary verified chat authority.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import time
import uuid
from contextlib import closing
from datetime import UTC, datetime

from core.services import routine_action_manifest_v2 as manifests
from core.services import routine_pause_transaction as pause


def prepare_archive(routine_id: str) -> str:
    from core.runtime import config
    from core.runtime.db_session_ledger import storage_mode
    from core.services import chat_crypto, keyring_store, routine_mutation_generation, routine_pause_run_scope
    from core.services.chat_message_write import insert_prepared_legacy_row
    from core.services.tool_execution_trace import current_execution_scope
    from core.tools.tool_scoping import current_tool_scope

    bound = current_execution_scope()
    scope = routine_pause_run_scope.current.get()
    if not bound or current_tool_scope() != 'chat' or not isinstance(routine_id, str) or not routine_id or len(routine_id) > 200:
        raise PermissionError('action unavailable')
    run_id, session_id, call_id, name = bound
    if (name != 'prepare_routine_archive' or not re.fullmatch(r'visible-[0-9a-f]{32}', run_id or '')
            or not isinstance(call_id, str) or not 1 <= len(call_id) <= 200):
        raise PermissionError('action unavailable')
    claims = pause._claims()
    if claims[1] != 'owner':
        raise PermissionError('action unavailable')
    with closing(pause._connect()) as conn, conn:
        conn.execute('BEGIN IMMEDIATE')
        pause._verify_schema(conn)
        manifests.verify_schema(conn)
        if not routine_pause_run_scope.verify(conn, scope, claims, session_id):
            raise PermissionError('action unavailable')
        if storage_mode(session_id, conn=conn) != 'legacy':
            raise PermissionError('action unavailable')
        row, key = pause._routine(conn, claims, routine_id)
        if row['status'] not in {'paused', 'stopped'}:
            raise PermissionError('action unavailable')
        generation = routine_mutation_generation.current(conn, routine_id)
        digest = hmac.new(key, b'jarvis:routine-action-call:v2\0' + (run_id + '\0' + call_id).encode(), hashlib.sha256).hexdigest()
        base = dict(principal=claims[0], workspace=claims[4], session_id=session_id,
                    session_epoch=scope.session_epoch, run_id=run_id, call_digest=digest,
                    action='archive', routine_id=routine_id, generation=generation, revision=1)
        existing = conn.execute('''SELECT action_id,source_message_id,source_digest,expires FROM routine_action_manifest_v2
            WHERE principal=? AND workspace=? AND session_id=? AND session_epoch=? AND run_id=?''',
            (claims[0], claims[4], session_id, scope.session_epoch, run_id)).fetchone()
        if existing:
            source_id, source_digest = existing['source_message_id'], existing['source_digest']
            message = conn.execute('''SELECT role,session_id,run_id,user_id,workspace_name,content,content_json
                FROM chat_messages WHERE message_id=?''', (source_id,)).fetchone()
            if (not message or message['role'] != 'approval_request' or message['session_id'] != session_id
                    or message['run_id'] != run_id or message['user_id'] != claims[0]
                    or message['workspace_name'] != claims[4] or message['content_json'] is not None
                    or not isinstance(message['content'], str)
                    or not hmac.compare_digest(hashlib.sha256(message['content'].encode()).hexdigest(), source_digest)):
                raise PermissionError('action unavailable')
            if time.time() >= existing['expires']:
                raise PermissionError('action unavailable')
            values = dict(base, source_message_id=source_id, source_digest=source_digest, expires=existing['expires'])
            manifests.verify(conn, existing['action_id'], key=key, **values)
            action_id = existing['action_id']
        else:
            source_id = 'message-' + uuid.uuid4().hex
            member = chat_crypto.medlem_for_raekke(user_id=claims[0], workspace_name=claims[4], conn=conn)
            text = 'Godkendelse af rutinearkivering afventer.'
            if member:
                key_id = member[len(chat_crypto._CANONICAL_KEY):] if member.startswith(chat_crypto._CANONICAL_KEY) else member
                message_key = keyring_store.read_existing_headless_user_key(key_id, conn=conn, settings_file=config.SETTINGS_FILE)
                if not isinstance(message_key, bytes) or len(message_key) != 32:
                    raise PermissionError('action unavailable')
                text = chat_crypto.krypter(text, member, key=message_key, conn=conn)
            timestamp = datetime.now(UTC).isoformat()
            insert_prepared_legacy_row(conn, message_id=source_id, session_id=session_id, role='approval_request',
                content=text, user_id=claims[0], workspace_name=claims[4], reasoning_content='', content_json=None,
                created_at=timestamp, encrypted=int(bool(member)), run_id=run_id)
            conn.execute('UPDATE chat_sessions SET updated_at=? WHERE session_id=?', (timestamp, session_id))
            values = dict(base, source_message_id=source_id, source_digest=hashlib.sha256(text.encode()).hexdigest(), expires=time.time() + 600)
            action_id = manifests.issue(conn, key=key, **values)
        if time.time() >= claims[3] or time.time() >= values['expires']:
            raise PermissionError('action unavailable')
        return action_id
