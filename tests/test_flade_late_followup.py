"""Late failure is an authorized idempotent append, never an old-answer edit."""
import hashlib
import json
import subprocess
import sys
import os
import time
import sqlite3

import pytest
from core.services.canonical_token_authority import active_generation
from core.services.flade_render_ack_state import RunScope, Ticket


@pytest.mark.parametrize('replace_account', [False, True])
def test_late_followup_rechecks_account_generation_under_write_lock(isolated_runtime, monkeypatch, replace_account):
    from core.identity import user_db, users, workspace_context
    from core.runtime import db_core, jarvisx_auth
    from core.services import chat_sessions
    from core.services.flade_late_tickets import capture_generation, initialize, issue, finish
    from core.services.flade_late_followup import deliver
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    user = user_db.create_user(email='late-generation@example.test', name='render', password='synthetic-password')
    uid, workspace = user['user_id'], user['workspace']
    users.add_user(discord_id=uid, name='render', workspace=workspace)
    context = workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member')
    try:
        sid = chat_sessions.create_chat_session(title='Synthetic')['id']
        surface = '```jarvis-ui\n{"type":"stats","items":[{"label":"Tal","value":"42"}]}\n```'
        chat_sessions.append_chat_message(session_id=sid, role='assistant', content=surface, run_id='run')
        scope, ticket = RunScope(uid, workspace, sid, 'run'), Ticket('surface-id', 1, 'synthetic-nonce')
        initialize()
        assert issue(scope, 'connection', ticket, hashlib.sha256(surface.encode()).hexdigest(), expected_generation=capture_generation(scope))
        assert finish(scope, 'connection', terminal=True)
        with sqlite3.connect(str(db_core.DB_PATH)) as conn:
            generation = conn.execute('SELECT id FROM users WHERE user_id=?', (uid,)).fetchone()[0]
        signed = jarvisx_auth.issue_token(user_id=uid, role='member', canonical_generation=generation)
        legacy = jarvisx_auth.issue_token(user_id=uid, role='member')
        assert deliver('Bearer ' + legacy['token'], scope, 'connection', ticket) == 'rejected'
        original_verify = jarvisx_auth.verify_token
        def verified_before_account_change(auth):
            claims = original_verify(auth)
            with sqlite3.connect(str(db_core.DB_PATH)) as conn:
                if replace_account:
                    columns = [row[1] for row in conn.execute('PRAGMA table_info(users)')]
                    row = list(conn.execute('SELECT * FROM users WHERE user_id=?', (uid,)).fetchone())
                    row[columns.index('id')] += 10000
                    conn.execute('DELETE FROM users WHERE user_id=?', (uid,))
                    conn.execute('INSERT INTO users (' + ','.join(columns) + ') VALUES (' + ','.join('?' for _ in row) + ')', row)
                else:
                    conn.execute('UPDATE users SET id=id+10000 WHERE user_id=?', (uid,))
            return claims
        monkeypatch.setattr(jarvisx_auth, 'verify_token', verified_before_account_change)
        assert deliver('Bearer ' + signed['token'], scope, 'connection', ticket) == 'rejected'
    finally:
        workspace_context.reset_context(context)



@pytest.mark.parametrize('mode', ['legacy', 'shadow', 'ledger'])
def test_late_failure_preserves_facts_and_is_idempotent_after_retry(isolated_runtime, monkeypatch, mode):
    from core.identity import user_db, users, workspace_context
    from core.runtime import db_core, db_session_ledger
    from core.runtime.jarvisx_auth import issue_token
    from core.services import chat_sessions
    from core.services.flade_late_tickets import capture_generation, initialize, issue, finish
    from core.services.flade_late_followup import deliver

    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    user = user_db.create_user(email=f'late-{mode}@example.test', name='render', password='synthetic-password')
    uid, workspace = user['user_id'], user['workspace']
    users.add_user(discord_id=uid, name='render', workspace=workspace)
    token = workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member')
    try:
        sid = chat_sessions.create_chat_session(title='Synthetic')['id']
        if mode in {'shadow', 'ledger'}:
            assert db_session_ledger.advance_storage_mode(sid, to='shadow')
        if mode == 'ledger':
            assert db_session_ledger.advance_storage_mode(sid, to='ledger')
        surface = '```jarvis-ui\n{"type":"stats","title":"Måling","items":[{"label":"Tal","value":"42"}]}\n```'
        original = 'Svar først.\n' + surface
        chat_sessions.append_chat_message(session_id=sid, role='assistant', content=original, run_id='run')
        scope = RunScope(uid, workspace, sid, 'run')
        ticket = Ticket('surface-id', 1, 'synthetic-nonce')
        initialize()
        assert issue(scope, 'connection', ticket, hashlib.sha256(surface.encode()).hexdigest(), expected_generation=capture_generation(scope))
        assert finish(scope, 'connection', terminal=True)
        rejected = issue_token(user_id=uid, role='member', canonical_generation=active_generation(uid))
        from core.identity.user_db import _REVOKED_KEY
        with db_core.connect() as conn:
            conn.execute('INSERT OR REPLACE INTO runtime_state_kv (key,value_json,updated_at) VALUES (?,?,?)',
                         (_REVOKED_KEY, json.dumps([rejected['jti']]), 'synthetic'))
        assert deliver('Bearer ' + rejected['token'], scope, 'connection', ticket) == 'rejected'
        signed = issue_token(user_id=uid, role='member', canonical_generation=active_generation(uid))
        authorization = 'Bearer ' + signed['token']
        if mode == 'ledger':
            # Until scoped atomic materialization exists, never commit and
            # never report success, even for a repeated report.
            assert deliver(authorization, scope, 'connection', ticket) == 'unavailable'
            assert deliver(authorization, scope, 'connection', ticket) == 'unavailable'
            with sqlite3.connect(str(db_core.DB_PATH)) as check:
                assert check.execute('SELECT COUNT(*) FROM chat_messages WHERE session_id=?', (sid,)).fetchone()[0] == 1
                assert check.execute('SELECT followup_id FROM flade_late_tickets WHERE session_id=?', (sid,)).fetchone()[0] == ''
                # Simulate a prior process which committed its marker/event
                # before the ledger path was disabled.
                identity = json.dumps([uid, workspace, sid, 'run', ticket.surface_id, 1], separators=(',', ':'), ensure_ascii=False)
                event_id = 'message-render-' + hashlib.sha256(identity.encode()).hexdigest()
                next_seq = check.execute('SELECT COALESCE(MAX(seq),0)+1 FROM session_events WHERE session_id=?', (sid,)).fetchone()[0]
                check.execute('INSERT INTO session_events (session_id,seq,event_id,kind,payload_json,created_at) VALUES (?,?,?,?,?,?)',
                              (sid, next_seq, event_id, 'message', '{}', 'synthetic'))
                check.execute('UPDATE flade_late_tickets SET followup_id=? WHERE session_id=?', (event_id, sid))
            assert deliver(authorization, scope, 'connection', ticket) == 'unavailable'
            with sqlite3.connect(str(db_core.DB_PATH)) as check:
                assert check.execute('SELECT COUNT(*) FROM session_events WHERE session_id=? AND event_id=?', (sid, event_id)).fetchone()[0] == 1
                assert check.execute('SELECT COUNT(*) FROM chat_messages WHERE session_id=?', (sid,)).fetchone()[0] == 1
            return
        else:
            if mode == 'legacy':
                from core.services import chat_message_write
                real_insert = chat_message_write.insert_prepared_legacy_row
                def crash_inside_transaction(*args, **kwargs):
                    real_insert(*args, **kwargs)
                    raise RuntimeError('synthetic before commit')
                monkeypatch.setattr(chat_message_write, 'insert_prepared_legacy_row', crash_inside_transaction)
                assert deliver(authorization, scope, 'connection', ticket) == 'rejected'
                with sqlite3.connect(str(db_core.DB_PATH)) as check:
                    assert check.execute('SELECT COUNT(*) FROM chat_messages WHERE session_id=?', (sid,)).fetchone()[0] == 1
                monkeypatch.setattr(chat_message_write, 'insert_prepared_legacy_row', real_insert)
            assert deliver(authorization, scope, 'connection', ticket) == 'accepted'
        assert deliver(authorization, scope, 'connection', ticket) == 'duplicate'
        # Exercise the actual persisted late reply through history projection.
        from core.services.tool_client_projection import project_historical_session
        history = chat_sessions.get_chat_session(sid)
        projected = project_historical_session(history, session_id=sid)
        late_ids = [m.get('id') for m in projected['messages']
                    if 'Måling' in str(m.get('content') or '') and 'Data fra fladen' in str(m.get('content') or '')]
        assert len(late_ids) == 1 and late_ids[0].startswith('message-projected-')
        from core.identity.user_db import _REVOKED_KEY
        with db_core.connect() as conn:
            conn.execute('INSERT OR REPLACE INTO runtime_state_kv (key,value_json,updated_at) VALUES (?,?,?)',
                         (_REVOKED_KEY, json.dumps([signed['jti']]), 'synthetic'))
        assert deliver(authorization, scope, 'connection', ticket) == 'rejected'
        with sqlite3.connect(str(db_core.DB_PATH)) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute('SELECT * FROM chat_messages WHERE session_id=? ORDER BY id', (sid,)).fetchall()
        from core.services.chat_crypto import dekrypter_sessionsraekker
        restored = dekrypter_sessionsraekker([dict(r) for r in rows], sid)
        assert len(restored) == 2 and restored[0]['content'] == original
        assert 'Måling\n- Tal: 42' in restored[1]['content']
        # Sweeping the ticket does not change the scoped presentation ID.
        with db_core.connect() as conn:
            conn.execute('DELETE FROM flade_late_tickets WHERE session_id=?', (sid,))
        fallback = project_historical_session(chat_sessions.get_chat_session(sid), session_id=sid)
        fallback_again = project_historical_session(chat_sessions.get_chat_session(sid), session_id=sid)
        assert fallback['messages'][-1]['id'] == late_ids[0]
        assert fallback['messages'][-1]['id'] == fallback_again['messages'][-1]['id']
    finally:
        workspace_context.reset_context(token)


def test_legacy_late_box_followup_preserves_child_facts_after_reload(isolated_runtime, monkeypatch):
    from core.identity import user_db, users, workspace_context
    from core.runtime.jarvisx_auth import issue_token
    from core.services import chat_sessions
    from core.services.flade_late_tickets import capture_generation, initialize, issue, finish
    from core.services.flade_late_followup import deliver
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    user = user_db.create_user(email='late-box@example.test', name='render', password='synthetic-password')
    uid, workspace = user['user_id'], user['workspace']
    users.add_user(discord_id=uid, name='render', workspace=workspace)
    context = workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member')
    try:
        sid = chat_sessions.create_chat_session(title='Synthetic')['id']
        data = {'type': 'box', 'title': 'Overblik', 'children': [
            {'type': 'stats', 'items': [{'label': 'Antal', 'value': '42'}]},
            {'type': 'callout', 'body': 'Færdig'}]}
        surface = '```jarvis-ui\n' + json.dumps(data, ensure_ascii=False) + '\n```'
        chat_sessions.append_chat_message(session_id=sid, role='assistant', content=surface, run_id='run')
        scope, ticket = RunScope(uid, workspace, sid, 'run'), Ticket('surface', 1, 'synthetic-nonce')
        initialize()
        assert issue(scope, 'connection', ticket, hashlib.sha256(surface.encode()).hexdigest(), expected_generation=capture_generation(scope))
        assert finish(scope, 'connection', terminal=True)
        authorization = 'Bearer ' + issue_token(user_id=uid, role='member', canonical_generation=active_generation(uid))['token']
        assert deliver(authorization, scope, 'connection', ticket) == 'accepted'
        assert deliver(authorization, scope, 'connection', ticket) == 'duplicate'
        history = chat_sessions.get_chat_session(sid)
        contents = [str(message.get('content') or '') for message in history['messages']]
        assert sum('Antal: 42' in content and 'Færdig' in content for content in contents) == 1
    finally:
        workspace_context.reset_context(context)


def test_legacy_late_followup_rejects_key_deleted_after_preparation(isolated_runtime, monkeypatch):
    from core.identity import user_db, users, workspace_context
    from core.runtime import db_core, session_ledger_crypto
    from core.runtime.jarvisx_auth import issue_token
    from core.services import chat_sessions, keyring_store
    from core.services.flade_late_tickets import capture_generation, initialize, issue, finish
    from core.services.flade_late_followup import deliver
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', '01' * 32)
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='late-key-race@example.test', name='render', password='synthetic-password')
    uid, workspace = user['user_id'], user['workspace']
    users.add_user(discord_id=uid, name='render', workspace=workspace)
    context = workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member')
    try:
        sid = chat_sessions.create_chat_session(title='Synthetic')['id']
        surface = '```jarvis-ui\n{"type":"stats","items":[{"label":"Tal","value":"42"}]}\n```'
        chat_sessions.append_chat_message(session_id=sid, role='assistant', content=surface, run_id='run')
        scope, ticket = RunScope(uid, workspace, sid, 'run'), Ticket('surface', 1, 'synthetic-nonce')
        initialize()
        assert issue(scope, 'connection', ticket, hashlib.sha256(surface.encode()).hexdigest(), expected_generation=capture_generation(scope))
        assert finish(scope, 'connection', terminal=True)
        authorization = 'Bearer ' + issue_token(user_id=uid, role='member', canonical_generation=active_generation(uid))['token']
        original = session_ledger_crypto.prepare_event_keys
        def remove_after_prepare(*args, **kwargs):
            result = original(*args, **kwargs)
            with db_core.connect() as conn:
                conn.execute('DELETE FROM runtime_state_kv WHERE key=?', ('user_dek:' + uid,))
            return result
        monkeypatch.setattr(session_ledger_crypto, 'prepare_event_keys', remove_after_prepare)
        assert deliver(authorization, scope, 'connection', ticket) == 'rejected'
        with db_core.connect() as conn:
            assert conn.execute('SELECT COUNT(*) FROM chat_messages WHERE session_id=?', (sid,)).fetchone()[0] == 1
            assert conn.execute('SELECT followup_id FROM flade_late_tickets WHERE session_id=?', (sid,)).fetchone()[0] == ''
    finally:
        workspace_context.reset_context(context)


@pytest.mark.parametrize('change', ['revocation', 'generation'])
def test_concurrent_revocation_cannot_win_between_authority_and_followup(isolated_runtime, monkeypatch, tmp_path, change):
    from core.identity import user_db, users, workspace_context
    from core.runtime import db_core, db_session_ledger
    from core.runtime.jarvisx_auth import issue_token
    from core.services import chat_sessions
    from core.services.flade_late_tickets import capture_generation, initialize, issue, finish
    from core.services.flade_late_followup import deliver

    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    user = user_db.create_user(email='late-race@example.test', name='render', password='synthetic-password')
    uid, workspace = user['user_id'], user['workspace']
    users.add_user(discord_id=uid, name='render', workspace=workspace)
    token = workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member')
    process = None
    try:
        sid = chat_sessions.create_chat_session(title='Synthetic')['id']
        surface = '```jarvis-ui\n{"type":"stats","items":[{"label":"Tal","value":"42"}]}\n```'
        chat_sessions.append_chat_message(session_id=sid, role='assistant', content=surface, run_id='run')
        scope, ticket = RunScope(uid, workspace, sid, 'run'), Ticket('surface', 1, 'synthetic-nonce')
        initialize()
        assert issue(scope, 'connection', ticket, hashlib.sha256(surface.encode()).hexdigest(), expected_generation=capture_generation(scope))
        assert finish(scope, 'connection', terminal=True)
        signed = issue_token(user_id=uid, role='member', canonical_generation=active_generation(uid))
        authorization = 'Bearer ' + signed['token']
        attempted, done = tmp_path / 'attempted', tmp_path / 'done'
        script = '''import json, pathlib, sqlite3, sys
p = json.load(sys.stdin)
pathlib.Path(p['attempted']).touch()
with sqlite3.connect(p['db'], timeout=5) as conn:
    if p['change'] == 'generation':
        conn.execute('UPDATE users SET id=id+10000 WHERE user_id=?', (p['uid'],))
    else:
        conn.execute('INSERT OR REPLACE INTO runtime_state_kv (key,value_json,updated_at) VALUES (?,?,?)',
                     (p['key'], json.dumps([p['jti']]), 'synthetic'))
pathlib.Path(p['done']).touch()
'''
        from core.identity.user_db import _REVOKED_KEY
        original = db_session_ledger.append_prepared_events
        def at_commit(*args, **kwargs):
            nonlocal process
            process = subprocess.Popen([sys.executable, '-c', script], stdin=subprocess.PIPE, text=True)
            process.stdin.write(json.dumps({'db':str(db_core.DB_PATH), 'key':_REVOKED_KEY, 'jti':signed['jti'],
                                            'change':change, 'uid':uid,
                                            'attempted':str(attempted), 'done':str(done)}))
            process.stdin.close()
            deadline = time.monotonic() + 2
            while not attempted.exists() and time.monotonic() < deadline:
                time.sleep(.01)
            assert attempted.exists()
            time.sleep(.1)
            assert not done.exists(), 'revocation crossed the authorization transaction'
            return original(*args, **kwargs)
        monkeypatch.setattr(db_session_ledger, 'append_prepared_events', at_commit)
        assert deliver(authorization, scope, 'connection', ticket) == 'accepted'
        assert process.wait(timeout=3) == 0 and done.exists()
        assert deliver(authorization, scope, 'connection', ticket) == 'rejected'
    finally:
        if process and process.poll() is None:
            process.terminate()
            process.wait(timeout=3)
        workspace_context.reset_context(token)


def test_source_run_changed_after_read_fails_closed(isolated_runtime, monkeypatch):
    from core.identity import user_db, users, workspace_context
    from core.runtime import db_core
    from core.runtime.jarvisx_auth import issue_token
    from core.services import chat_sessions, flade_late_followup
    from core.services.flade_late_tickets import capture_generation, initialize, issue, finish

    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    user = user_db.create_user(email='late-source-race@example.test', name='render', password='synthetic-password')
    uid, workspace = user['user_id'], user['workspace']
    users.add_user(discord_id=uid, name='render', workspace=workspace)
    context = workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member')
    try:
        sid = chat_sessions.create_chat_session(title='Synthetic')['id']
        surface = '```jarvis-ui\n{"type":"stats","items":[{"label":"Tal","value":"42"}]}\n```'
        chat_sessions.append_chat_message(session_id=sid, role='assistant', content=surface, run_id='run')
        scope, ticket = RunScope(uid, workspace, sid, 'run'), Ticket('surface', 1, 'synthetic-nonce')
        initialize()
        assert issue(scope, 'connection', ticket, hashlib.sha256(surface.encode()).hexdigest(), expected_generation=capture_generation(scope))
        assert finish(scope, 'connection', terminal=True)
        original = flade_late_followup._projected_facts
        def change_source(*args):
            result = original(*args)
            with sqlite3.connect(str(db_core.DB_PATH)) as conn:
                conn.execute('UPDATE chat_messages SET run_id=? WHERE session_id=?', ('other-run', sid))
            return result
        monkeypatch.setattr(flade_late_followup, '_projected_facts', change_source)
        token = issue_token(user_id=uid, role='member', canonical_generation=active_generation(uid))['token']
        assert flade_late_followup.deliver('Bearer ' + token, scope, 'connection', ticket) == 'rejected'
    finally:
        workspace_context.reset_context(context)


def test_recreated_source_generation_cannot_receive_old_failure(isolated_runtime, monkeypatch):
    from core.identity import user_db, users, workspace_context
    from core.runtime import db_core
    from core.runtime.jarvisx_auth import issue_token
    from core.services import chat_sessions, flade_late_followup
    from core.services.flade_late_tickets import capture_generation, initialize, issue, finish

    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    user = user_db.create_user(email='late-generation-race@example.test', name='render', password='synthetic-password')
    uid, workspace = user['user_id'], user['workspace']
    users.add_user(discord_id=uid, name='render', workspace=workspace)
    context = workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member')
    try:
        sid = chat_sessions.create_chat_session(title='Synthetic')['id']
        surface = '```jarvis-ui\n{"type":"stats","items":[{"label":"Tal","value":"42"}]}\n```'
        chat_sessions.append_chat_message(session_id=sid, role='assistant', content=surface, run_id='run')
        scope, ticket = RunScope(uid, workspace, sid, 'run'), Ticket('surface', 1, 'synthetic-nonce')
        initialize()
        assert issue(scope, 'connection', ticket, hashlib.sha256(surface.encode()).hexdigest(), expected_generation=capture_generation(scope))
        assert finish(scope, 'connection', terminal=True)
        original = flade_late_followup._projected_facts

        def recreate_after_source_read(*args):
            result = original(*args)
            with sqlite3.connect(str(db_core.DB_PATH)) as conn:
                for table in ('chat_sessions', 'chat_messages'):
                    cols = [row[1] for row in conn.execute(f'PRAGMA table_info({table})') if row[1] != 'id']
                    values = conn.execute(f"SELECT {','.join(cols)} FROM {table} WHERE session_id=?", (sid,)).fetchone()
                    conn.execute(f'DELETE FROM {table} WHERE session_id=?', (sid,))
                    conn.execute(f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' for _ in cols)})", values)
            # Simulate an old unfenced worker reissuing identical evidence.
            assert issue(scope, 'connection', ticket, hashlib.sha256(surface.encode()).hexdigest(), expected_generation=capture_generation(scope))
            assert finish(scope, 'connection', terminal=True)
            return result

        monkeypatch.setattr(flade_late_followup, '_projected_facts', recreate_after_source_read)
        authorization = 'Bearer ' + issue_token(user_id=uid, role='member', canonical_generation=active_generation(uid))['token']
        assert flade_late_followup.deliver(authorization, scope, 'connection', ticket) == 'rejected'
        with sqlite3.connect(str(db_core.DB_PATH)) as conn:
            assert conn.execute('SELECT COUNT(*) FROM chat_messages WHERE session_id=?', (sid,)).fetchone()[0] == 1
    finally:
        workspace_context.reset_context(context)


@pytest.mark.parametrize('matches', [False, True])
def test_source_must_occur_in_structured_visible_text(isolated_runtime, monkeypatch, matches):
    from core.identity import user_db, users, workspace_context
    from core.runtime.jarvisx_auth import issue_token
    from core.services import chat_sessions
    from core.services.flade_late_tickets import capture_generation, initialize, issue, finish
    from core.services.flade_late_followup import deliver

    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    user = user_db.create_user(email='late-structured-source@example.test', name='render', password='synthetic-password')
    uid, workspace = user['user_id'], user['workspace']
    users.add_user(discord_id=uid, name='render', workspace=workspace)
    context = workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member')
    try:
        sid = chat_sessions.create_chat_session(title='Synthetic')['id']
        surface = '```jarvis-ui\n{"type":"stats","items":[{"label":"Tal","value":"42"}]}\n```'
        chat_sessions.append_chat_message(session_id=sid, role='assistant', content=surface, run_id='run',
                                          content_json=json.dumps([{'type': 'text', 'text': surface if matches else 'Et andet synligt svar'}]))
        scope, ticket = RunScope(uid, workspace, sid, 'run'), Ticket('surface', 1, 'synthetic-nonce')
        initialize()
        assert issue(scope, 'connection', ticket, hashlib.sha256(surface.encode()).hexdigest(),
                     expected_generation=capture_generation(scope))
        assert finish(scope, 'connection', terminal=True)
        authorization = 'Bearer ' + issue_token(user_id=uid, role='member', canonical_generation=active_generation(uid))['token']
        assert deliver(authorization, scope, 'connection', ticket) == ('accepted' if matches else 'rejected')
    finally:
        workspace_context.reset_context(context)


def test_fence_inside_code_example_is_not_a_visible_surface(isolated_runtime, monkeypatch):
    from core.identity import user_db, users, workspace_context
    from core.runtime.jarvisx_auth import issue_token
    from core.services import chat_sessions
    from core.services.flade_late_tickets import capture_generation, initialize, issue, finish
    from core.services.flade_late_followup import deliver

    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    user = user_db.create_user(email='late-code-example@example.test', name='render', password='synthetic-password')
    uid, workspace = user['user_id'], user['workspace']
    users.add_user(discord_id=uid, name='render', workspace=workspace)
    context = workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member')
    try:
        sid = chat_sessions.create_chat_session(title='Synthetic')['id']
        surface = '```jarvis-ui\n{"type":"stats","items":[{"label":"Tal","value":"42"}]}\n```'
        text = '~~~markdown\n' + surface + '\n~~~'
        chat_sessions.append_chat_message(session_id=sid, role='assistant', content=text, run_id='run')
        scope, ticket = RunScope(uid, workspace, sid, 'run'), Ticket('surface', 1, 'synthetic-nonce')
        initialize()
        assert issue(scope, 'connection', ticket, hashlib.sha256(surface.encode()).hexdigest(),
                     expected_generation=capture_generation(scope))
        assert finish(scope, 'connection', terminal=True)
        authorization = 'Bearer ' + issue_token(user_id=uid, role='member', canonical_generation=active_generation(uid))['token']
        assert deliver(authorization, scope, 'connection', ticket) == 'rejected'
    finally:
        workspace_context.reset_context(context)


@pytest.mark.parametrize('column', ['user_id', 'workspace_name'])
def test_source_with_foreign_row_scope_is_not_authoritative(isolated_runtime, monkeypatch, column):
    from core.identity import user_db, users, workspace_context
    from core.runtime import db_core
    from core.runtime.jarvisx_auth import issue_token
    from core.services import chat_sessions
    from core.services.flade_late_tickets import capture_generation, initialize, issue, finish
    from core.services.flade_late_followup import deliver

    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    user = user_db.create_user(email='late-foreign-source@example.test', name='render', password='synthetic-password')
    uid, workspace = user['user_id'], user['workspace']
    users.add_user(discord_id=uid, name='render', workspace=workspace)
    context = workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member')
    try:
        sid = chat_sessions.create_chat_session(title='Synthetic')['id']
        surface = '```jarvis-ui\n{"type":"stats","items":[{"label":"Tal","value":"42"}]}\n```'
        chat_sessions.append_chat_message(session_id=sid, role='assistant', content=surface, run_id='run')
        with sqlite3.connect(str(db_core.DB_PATH)) as conn:
            conn.execute(f'UPDATE chat_messages SET {column}=? WHERE session_id=?', ('foreign', sid))
        scope, ticket = RunScope(uid, workspace, sid, 'run'), Ticket('surface', 1, 'synthetic-nonce')
        initialize()
        assert issue(scope, 'connection', ticket, hashlib.sha256(surface.encode()).hexdigest(),
                     expected_generation=capture_generation(scope))
        assert finish(scope, 'connection', terminal=True)
        authorization = 'Bearer ' + issue_token(user_id=uid, role='member', canonical_generation=active_generation(uid))['token']
        assert deliver(authorization, scope, 'connection', ticket) == 'rejected'
    finally:
        workspace_context.reset_context(context)


def test_unsupported_surface_late_failure_has_safe_generic_notice(isolated_runtime, monkeypatch):
    from core.identity import user_db, users, workspace_context
    from core.runtime.jarvisx_auth import issue_token
    from core.services import chat_sessions
    from core.services.flade_late_tickets import capture_generation, initialize, issue, finish
    from core.services.flade_late_followup import deliver
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    user = user_db.create_user(email='late-generic@example.test', name='render', password='synthetic-password')
    uid, workspace = user['user_id'], user['workspace']
    users.add_user(discord_id=uid, name='render', workspace=workspace)
    context = workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member')
    try:
        sid = chat_sessions.create_chat_session(title='Synthetic')['id']
        surface = '```jarvis-ui\n{"type":"html","html":"<p>SYNTHETIC-HIDDEN</p>"}\n```'
        chat_sessions.append_chat_message(session_id=sid, role='assistant', content=surface, run_id='run')
        scope, ticket = RunScope(uid, workspace, sid, 'run'), Ticket('surface', 1, 'synthetic-nonce')
        initialize()
        assert issue(scope, 'connection', ticket, hashlib.sha256(surface.encode()).hexdigest(), expected_generation=capture_generation(scope))
        assert finish(scope, 'connection', terminal=True)
        authorization = 'Bearer ' + issue_token(user_id=uid, role='member', canonical_generation=active_generation(uid))['token']
        assert deliver(authorization, scope, 'connection', ticket) == 'accepted'
        assert deliver(authorization, scope, 'connection', ticket) == 'duplicate'
        messages = chat_sessions.get_chat_session(sid)['messages']
        assert len(messages) == 2
        assert 'Fladen kunne ikke tegnes' in messages[-1]['content']
        assert 'SYNTHETIC-HIDDEN' not in messages[-1]['content']
    finally:
        workspace_context.reset_context(context)


def test_location_late_recovery_preserves_visible_address_without_coordinates(isolated_runtime, monkeypatch):
    from core.identity import user_db, users, workspace_context
    from core.runtime.jarvisx_auth import issue_token
    from core.services import chat_sessions
    from core.services.canonical_token_authority import active_generation
    from core.services.flade_late_followup import deliver
    from core.services.flade_late_tickets import capture_generation, initialize, issue, finish
    from core.services.flade_stream_gate import FladeReleaseGate
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    user = user_db.create_user(email='location-late@example.test', name='render', password='synthetic-password')
    uid, workspace = user['user_id'], user['workspace']
    users.add_user(discord_id=uid, name='render', workspace=workspace)
    ctx = workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member')
    try:
        sid = chat_sessions.create_chat_session(title='Synthetic')['id']
        fence = '```jarvis-ui\n' + json.dumps({'type':'location', 'title':'Sted', 'address':'Torvet 4', 'latitude':55.1, 'longitude':12.1}) + '\n```'
        released = FladeReleaseGate(identity_enabled=True, fail_closed=True).feed_structured(fence)
        assert len(released.surfaces) == 1
        chat_sessions.append_chat_message(session_id=sid, role='assistant', content=released.text, run_id='run')
        scope = RunScope(uid, workspace, sid, 'run')
        ticket = Ticket('location-surface', 1, 'synthetic-nonce')
        initialize()
        assert issue(scope, 'connection', ticket, hashlib.sha256(released.text.encode()).hexdigest(), expected_generation=capture_generation(scope))
        assert finish(scope, 'connection', terminal=True)
        authorization = 'Bearer ' + issue_token(user_id=uid, role='member', canonical_generation=active_generation(uid))['token']
        assert deliver(authorization, scope, 'connection', ticket) == 'accepted'
        assert deliver(authorization, scope, 'connection', ticket) == 'duplicate'
        from core.services.tool_client_projection import project_historical_session
        history = project_historical_session(chat_sessions.get_chat_session(sid), session_id=sid)
        followups = [str(m.get('content') or '') for m in history['messages'] if 'Data fra fladen:' in str(m.get('content') or '')]
        assert len(followups) == 1
        assert 'Sted\nTorvet 4\nKortet kan ikke åbnes her.' in followups[0]
        assert '55.1' not in followups[0] and '12.1' not in followups[0]
    finally:
        workspace_context.reset_context(ctx)
