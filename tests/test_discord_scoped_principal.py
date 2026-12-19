"""Discord ingress authority tests use a fake transport and an isolated runtime."""
from __future__ import annotations

import asyncio
import sys
import threading
from types import SimpleNamespace


def test_private_dm_preserves_canonical_identity_before_autonomous_guard(isolated_runtime, monkeypatch, tmp_path):
    from core.identity import user_db, users
    from core.runtime import db_users
    from core.runtime.db_core import set_runtime_state_value
    from core.services import discord_dm_authority, discord_gateway as gw, keyring_store, visible_autonomous_run
    from core.services import visible_runs
    import core.services.chat_sessions as chat_sessions
    import core.identity.owner_resolver as owner_resolver

    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    monkeypatch.setattr(discord_dm_authority, '_binding_secret', lambda: b's' * 32)
    user = user_db.create_user(email='discord-principal@example.test', name='A', password='password123')
    author = '987654321'
    db_users.update_user_row(user['user_id'], {'discord_id_enc': user_db._enc(user['user_id'], author)})
    users.add_user(discord_id=author, name='A', workspace=user['workspace'], role='member')
    set_runtime_state_value('attachment_scope_pilot', True)
    set_runtime_state_value('discord_dm_scope_pilot', True)
    observed = []
    streamed = []
    responses = []
    reached = threading.Event()
    original_guard = visible_autonomous_run._session_ejer_tilladt
    def guard(session, force_user_id=''):
        observed.append((session, force_user_id))
        return original_guard(session, force_user_id)
    monkeypatch.setattr(visible_autonomous_run, '_session_ejer_tilladt', guard)
    monkeypatch.setattr(owner_resolver, 'owner_user_id', lambda: 'house-owner')
    monkeypatch.setattr('core.services.run_guard.blokeringsgrund', lambda *args, **kwargs: '')
    monkeypatch.setattr(visible_runs, 'load_settings', lambda: SimpleNamespace(primary_model_lane='visible', visible_model_provider='p', visible_model_name='m', autonomous_model_provider='p', autonomous_model_name='m'))
    async def stream(run, **kwargs):
        from core.services.attachment_authorization import current_verified_principal
        from core.identity.workspace_context import current_role, current_workspace_name
        from core.services.attachment_service import _db_store
        from core.tools.attachment_tools import _exec_read_attachment
        path = tmp_path / 'fixture.txt'
        path.write_text('private fixture')
        _db_store(attachment_id='dm-file', session_id=run.session_id, channel_type='upload', filename='fixture.txt', mime_type='text/plain', size_bytes=15, local_path=str(path), source_url='')
        result = _exec_read_attachment({'attachment_id': 'dm-file'})
        streamed.append((run.session_id, run.user_id, kwargs.get('force_user_id'), current_verified_principal(), result.get('status'), current_role(), current_workspace_name()))
        reached.set()
        yield 'data: {}\n\n'
    monkeypatch.setattr(visible_runs, '_stream_visible_run', stream)
    monkeypatch.setattr(chat_sessions, 'append_chat_message', lambda **kwargs: {'id': 'message-test'})
    monkeypatch.setattr(gw, '_announce_user_message_appended', lambda *args: None)
    monkeypatch.setattr(gw, '_persist_status', lambda: None)
    monkeypatch.setattr(gw, 'send_discord_message', lambda channel, message: responses.append(message))
    async def idle(*args):
        return None
    monkeypatch.setattr(gw, '_send_outbound_loop', idle)
    monkeypatch.setattr(gw, '_typing_loop', idle)
    monkeypatch.setattr(gw, '_stream_run_to_discord', idle)
    class DMChannel:
        id = 42
        recipient = SimpleNamespace(id=int(author))
    class Client:
        user = SimpleNamespace(id=1)
        def __init__(self, **kwargs): self.handlers = {}
        def event(self, function):
            self.handlers[function.__name__] = function
            return function
        async def start(self, token):
            message = SimpleNamespace(id=1122334455, author=SimpleNamespace(id=int(author)),
                                      channel=DMChannel(), guild=None, content='hello', attachments=[])
            await self.handlers['on_message'](message)
            await asyncio.to_thread(reached.wait, 2)
            wrong_channel = DMChannel()
            wrong_channel.recipient = SimpleNamespace(id=123)
            forged = SimpleNamespace(id=1122334456, author=SimpleNamespace(id=int(author)),
                                     channel=wrong_channel, guild=None, content='forged', attachments=[])
            await self.handlers['on_message'](forged)
            with_attachment = SimpleNamespace(id=1122334457, author=SimpleNamespace(id=int(author)),
                                               channel=DMChannel(), guild=None, content='image', attachments=[object()])
            await self.handlers['on_message'](with_attachment)
    discord = SimpleNamespace(Intents=SimpleNamespace(all=lambda: object()), Client=Client, DMChannel=DMChannel)
    monkeypatch.setitem(sys.modules, 'discord', discord)
    asyncio.run(gw._run_client({'bot_token': 'fake', 'guild_id': 1, 'owner_discord_id': author}))
    assert len(observed) == 1 and observed[0][1] == user['user_id']
    assert streamed == [(observed[0][0], user['user_id'], user['user_id'], user['user_id'], 'ok', 'member', user['workspace'])]
    assert len(responses) == 2
    assert 'verificeres sikkert' in responses[0]
    assert 'Vedhæftninger' in responses[1]
    from core.runtime.db_core import connect
    with connect() as conn:
        row = conn.execute('SELECT owner_user_id FROM chat_sessions WHERE session_id=?', (observed[0][0],)).fetchone()
    assert row and row[0] == user['user_id']


def test_dm_session_binding_is_owner_scoped_atomic_and_never_resurrects_deleted_session(isolated_runtime, monkeypatch):
    from core.identity import user_db, users
    from core.runtime import db_users
    from core.runtime.db_core import connect, set_runtime_state_value
    from core.services import discord_dm_authority, keyring_store
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    monkeypatch.setattr(discord_dm_authority, '_binding_secret', lambda: b's' * 32)
    set_runtime_state_value('discord_dm_scope_pilot', True)
    a = user_db.create_user(email='dm-a@example.test', name='A', password='password123')
    b = user_db.create_user(email='dm-b@example.test', name='B', password='password123')
    db_users.update_user_row(a['user_id'], {'discord_id_enc': user_db._enc(a['user_id'], '42')})
    db_users.update_user_row(b['user_id'], {'discord_id_enc': user_db._enc(b['user_id'], '43')})
    users.add_user(discord_id='42', name='A', workspace=a['workspace'], role='member')
    users.add_user(discord_id='43', name='B', workspace=b['workspace'], role='member')
    with connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES ('legacy-dm', 'Discord DM — 42', 'now', 'now', '')")
        conn.commit()
    original = discord_dm_authority.reserve_dm_session(bot_id='1', channel_id='2', author_id='42')
    assert original.principal == a['user_id']
    assert original.session_id != 'legacy-dm'
    with connect() as conn:
        assert conn.execute("SELECT owner_user_id FROM chat_sessions WHERE session_id='legacy-dm'").fetchone()[0] == ''
    assert discord_dm_authority.reserve_dm_session(bot_id='1', channel_id='2', author_id='42') == original
    from core.runtime import db_core
    with connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        with monkeypatch.context() as patch:
            patch.setattr(db_core, 'connect', lambda: (_ for _ in ()).throw(AssertionError('nested connection')))
            assert discord_dm_authority.validate(original, conn=conn)
        conn.rollback()
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=4) as executor:
        retried = list(executor.map(lambda _: discord_dm_authority.reserve_dm_session(bot_id='1', channel_id='2', author_id='42'), range(8)))
    assert all(value == original for value in retried)
    from core.identity.workspace_context import set_context, reset_context
    from core.services.attachment_authorization import current_verified_principal
    context = set_context(user_id='42', workspace_name=a['workspace'], role='member', session_id=original.session_id)
    binding = discord_dm_authority.bind(original)
    try:
        assert current_verified_principal() == a['user_id']
        db_users.update_user_row(a['user_id'], {'role': 'partner'})
        assert current_verified_principal() == ''
        from core.tools.tool_execution_gateway import execute_tool_call, execute_force_tool_call
        calls = []
        for gateway in (execute_tool_call, execute_force_tool_call):
            denied = gateway('fixture', {}, execute=lambda: calls.append('executed') or {'status': 'ok'}, internal=True)
            assert denied.get('status') == 'error'
        assert calls == []
        db_users.update_user_row(a['user_id'], {'role': 'member'})
        from core.services import composite_tools
        from core.tools import simple_tools
        with monkeypatch.context() as patch:
            patch.setattr(composite_tools, '_db_get', lambda name: {'status': 'approved', 'steps': [{'tool': 'list_attachments'}, {'tool': 'list_attachments'}]})
            patch.setitem(simple_tools._TOOL_HANDLERS, 'list_attachments', lambda args: (calls.append('first'), db_users.update_user_row(a['user_id'], {'role': 'partner'}), {'status': 'ok'})[2])
            assert composite_tools.invoke('fixture', {})['status'] == 'error'
            assert calls == ['first']
            calls.clear()
        db_users.update_user_row(a['user_id'], {'role': 'member'})
        from core.services import visible_runs_capabilities, visible_runs
        capability_calls = []
        def capability(cap_id, **kwargs):
            capability_calls.append(cap_id)
            db_users.update_user_row(a['user_id'], {'role': 'partner'})
            return {'status': 'executed', 'result': {}}
        with monkeypatch.context() as patch:
            patch.setattr(visible_runs_capabilities, 'invoke_workspace_capability', capability)
            patch.setattr(visible_runs, '_update_visible_execution_trace', lambda *args: None)
            patch.setattr(visible_runs, 'set_last_visible_capability_use', lambda *args, **kwargs: None)
            run = SimpleNamespace(run_id='fixture', user_message='', lane='test', provider='test', model='test')
            entries = [{'capability_id': 'first', 'arguments': {}}, {'capability_id': 'second', 'arguments': {}}]
            visible_runs_capabilities._execute_visible_capability_entries(run, all_capabilities=entries)
            # No XML capability has a documented DM audience contract.
            assert capability_calls == []
        db_users.update_user_row(a['user_id'], {'role': 'member'})
        from core.services import tool_contract_shadow
        with monkeypatch.context() as patch:
            patch.setattr(tool_contract_shadow, 'observe', lambda *args: (db_users.update_user_row(a['user_id'], {'role': 'partner'}), [])[1])
            denied = execute_tool_call('list_attachments', {}, execute=lambda: calls.append('internal') or {'status': 'ok'}, internal=True)
            assert denied.get('status') == 'error'
            assert calls == []
        db_users.update_user_row(a['user_id'], {'role': 'member'})
        from core.services import tool_lifecycle_hooks
        def revoke_in_hook(name, arguments, execute):
            db_users.update_user_row(a['user_id'], {'role': 'partner'})
            return execute()
        with monkeypatch.context() as patch:
            patch.setattr(tool_lifecycle_hooks, 'execute_with_hooks', revoke_in_hook)
            for gateway in (execute_tool_call, execute_force_tool_call):
                db_users.update_user_row(a['user_id'], {'role': 'member'})
                denied = gateway('list_attachments', {}, execute=lambda: calls.append('executed') or {'status': 'ok'}, internal=False)
                assert denied.get('status') == 'error'
                assert calls == []
        db_users.update_user_row(a['user_id'], {'role': 'member'})
        db_users.update_user_row(a['user_id'], {'deleted_at': '2026-01-01T00:00:00Z'})
        for gateway in (execute_tool_call, execute_force_tool_call):
            denied = gateway('fixture', {}, execute=lambda: calls.append('executed') or {'status': 'ok'}, internal=True)
            assert denied.get('status') == 'error'
        assert calls == []
        db_users.update_user_row(a['user_id'], {'deleted_at': None})
        db_users.update_user_row(a['user_id'], {'workspace': 'different-workspace'})
        assert current_verified_principal() == ''
        db_users.update_user_row(a['user_id'], {'workspace': a['workspace']})
        with connect() as conn:
            conn.execute("UPDATE runtime_state_kv SET value_json='false' WHERE key='discord_dm_scope_pilot'")
            conn.commit()
        assert current_verified_principal() == ''
        set_runtime_state_value('discord_dm_scope_pilot', True)
        monkeypatch.setattr(discord_dm_authority, '_binding_secret', lambda: b't' * 32)
        assert current_verified_principal() == ''
        monkeypatch.setattr(discord_dm_authority, '_binding_secret', lambda: b's' * 32)
        db_users.update_user_row(a['user_id'], {'discord_id_enc': user_db._enc(a['user_id'], '44')})
        assert current_verified_principal() == ''
        db_users.update_user_row(a['user_id'], {'discord_id_enc': user_db._enc(a['user_id'], '42')})
        with connect() as conn:
            conn.execute('UPDATE chat_sessions SET owner_user_id=? WHERE session_id=?', (b['user_id'], original.session_id))
            conn.commit()
        assert current_verified_principal() == ''
        with connect() as conn:
            conn.execute('UPDATE chat_sessions SET owner_user_id=? WHERE session_id=?', (a['user_id'], original.session_id))
            conn.commit()
        changed = set_context(user_id='42', workspace_name=a['workspace'], role='member', session_id='other-session')
        try:
            assert current_verified_principal() == ''
        finally:
            reset_context(changed)
    finally:
        discord_dm_authority.reset(binding)
        reset_context(context)
    assert current_verified_principal() == ''
    foreign = discord_dm_authority.reserve_dm_session(bot_id='1', channel_id='2', author_id='43')
    assert foreign.principal == b['user_id'] and foreign.session_id != original.session_id
    with connect() as conn:
        conn.execute('DELETE FROM chat_sessions WHERE session_id=?', (original.session_id,))
        conn.commit()
    replacement = discord_dm_authority.reserve_dm_session(bot_id='1', channel_id='2', author_id='42')
    assert replacement.session_id != original.session_id
    db_users.update_user_row(a['user_id'], {'discord_id_enc': user_db._enc(a['user_id'], '44')})
    import pytest
    with pytest.raises(ValueError):
        discord_dm_authority.reserve_dm_session(bot_id='1', channel_id='2', author_id='42')


def test_account_cleanup_includes_only_its_stamped_dm_sessions_and_retries(isolated_runtime, monkeypatch):
    from core.identity import user_db, users
    from core.runtime import db_users
    from core.runtime.db_core import connect
    from core.services import discord_dm_authority, keyring_store, chat_sessions
    from core.services.account_data_controls import delete_sessions
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    monkeypatch.setattr(discord_dm_authority, '_binding_secret', lambda: b's' * 32)
    a = user_db.create_user(email='cleanup-a@example.test', name='A', password='password123')
    b = user_db.create_user(email='cleanup-b@example.test', name='B', password='password123')
    for user, alias in ((a, '42'), (b, '43')):
        db_users.update_user_row(user['user_id'], {'discord_id_enc': user_db._enc(user['user_id'], alias)})
        users.add_user(discord_id=alias, name=user['name'], workspace=user['workspace'], role='member')
    empty = discord_dm_authority.reserve_dm_session(bot_id='1', channel_id='2', author_id='42')
    populated = discord_dm_authority.reserve_dm_session(bot_id='1', channel_id='3', author_id='42')
    foreign = discord_dm_authority.reserve_dm_session(bot_id='1', channel_id='4', author_id='43')
    with connect() as conn:
        conn.execute('UPDATE chat_sessions SET archived=1 WHERE session_id=?', (empty.session_id,))
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES ('legacy-shared', 'shared', 'now', 'now', ?)", (b['user_id'],))
        conn.execute("INSERT INTO chat_messages (message_id, session_id, role, content, user_id, workspace_name, created_at) VALUES ('shared-msg', 'legacy-shared', 'user', 'hello', ?, ?, 'now')", (a['user_id'], a['workspace']))
        conn.execute("INSERT INTO chat_messages (message_id, session_id, role, content, user_id, workspace_name, created_at) VALUES ('cleanup-msg', ?, 'user', 'hello', ?, ?, 'now')", (populated.session_id, a['user_id'], a['workspace']))
        conn.commit()
    original_delete = discord_dm_authority.delete_owned_dm_session
    failed_once = set()
    def flaky(sid, owner):
        if sid == empty.session_id and sid not in failed_once:
            failed_once.add(sid)
            raise OSError('simulated delete failure')
        return original_delete(sid, owner)
    monkeypatch.setattr(discord_dm_authority, 'delete_owned_dm_session', flaky)
    first = delete_sessions(a['user_id'])
    assert first['failed'] == 1 and first['deleted'] == 1
    second = delete_sessions(a['user_id'])
    assert second['failed'] == 0 and second['deleted'] == 1
    with connect() as conn:
        ids = {row[0] for row in conn.execute('SELECT session_id FROM chat_sessions')}
    assert empty.session_id not in ids and populated.session_id not in ids
    assert foreign.session_id in ids
    assert 'legacy-shared' in ids


def test_dm_binding_secret_is_persistent_read_only_and_rotation_sensitive(isolated_runtime, monkeypatch):
    import json
    import os
    import subprocess
    import sys
    import pytest
    from core.runtime.config import SETTINGS_FILE
    from core.services import discord_dm_authority
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    monkeypatch.delenv('JARVISX_AUTH_SECRET', raising=False)
    SETTINGS_FILE.write_text('{}')
    with pytest.raises(RuntimeError):
        discord_dm_authority._binding_secret()
    assert SETTINGS_FILE.read_text() == '{}'
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'e' * 64)
    env_tag = discord_dm_authority._tag('1', '2', '3', '4')
    env_child = subprocess.run([sys.executable, '-c', "from core.services.discord_dm_authority import _tag; print(_tag('1','2','3','4'))"], env=os.environ.copy(), check=True, text=True, capture_output=True)
    assert env_child.stdout.strip() == env_tag and SETTINGS_FILE.read_text() == '{}'
    monkeypatch.delenv('JARVISX_AUTH_SECRET')
    SETTINGS_FILE.write_text('{broken')
    with pytest.raises(RuntimeError):
        discord_dm_authority._binding_secret()
    assert SETTINGS_FILE.read_text() == '{broken'
    SETTINGS_FILE.write_text(json.dumps({'jarvisx_auth_secret': 'a' * 64}))
    first = discord_dm_authority._tag('1', '2', '3', '4')
    script = "from core.services.discord_dm_authority import _tag; print(_tag('1','2','3','4'))"
    child = subprocess.run([sys.executable, '-c', script], env=os.environ.copy(), check=True, text=True, capture_output=True)
    assert child.stdout.strip() == first
    SETTINGS_FILE.write_text(json.dumps({'jarvisx_auth_secret': 'b' * 64}))
    assert discord_dm_authority._tag('1', '2', '3', '4') != first


def test_dm_session_rebinds_only_from_fresh_authority_after_process_restart(isolated_runtime, monkeypatch):
    import os
    import subprocess
    import sys
    from core.identity import user_db, users
    from core.runtime import db_users
    from core.runtime.jarvisx_auth import issue_token
    from core.runtime import config, jarvisx_auth
    from core.services import discord_dm_authority, keyring_store
    # The auth module may already have been imported by an earlier isolated
    # fixture. Both secret readers must target this test's runtime directory.
    monkeypatch.setattr(jarvisx_auth, '_SETTINGS_FILE', config.SETTINGS_FILE)
    monkeypatch.delenv('JARVISX_AUTH_SECRET', raising=False)
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='dm-restart@example.test', name='A', password='password123')
    db_users.update_user_row(user['user_id'], {'discord_id_enc': user_db._enc(user['user_id'], '42')})
    users.add_user(discord_id='42', name='A', workspace=user['workspace'], role='member')
    issue_token(user_id=user['user_id'], role='member')
    first = discord_dm_authority.reserve_dm_session(bot_id='1', channel_id='2', author_id='42')
    script = ("from core.services import keyring_store, discord_dm_authority as d; "
              "keyring_store._keyring=lambda:None; "
              "print(d.reserve_dm_session(bot_id='1', channel_id='2', author_id='42').session_id)")
    child = subprocess.run([sys.executable, '-c', script], env=os.environ.copy(), text=True, capture_output=True)
    assert child.returncode == 0, child.stderr
    assert child.stdout.strip() == first.session_id
    db_users.update_user_row(user['user_id'], {'discord_id_enc': user_db._enc(user['user_id'], '43')})
    child = subprocess.run([sys.executable, '-c', script], env=os.environ.copy(), text=True, capture_output=True)
    assert child.returncode != 0
    assert first.session_id not in child.stdout


def test_owned_dm_deletion_rechecks_owner_in_delete_transaction(isolated_runtime, monkeypatch):
    from core.identity import user_db, users
    from core.runtime import db_users
    from core.runtime.db_core import connect
    from core.services import discord_dm_authority, keyring_store
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    monkeypatch.setattr(discord_dm_authority, '_binding_secret', lambda: b's' * 32)
    a = user_db.create_user(email='fence-a@example.test', name='A', password='password123')
    b = user_db.create_user(email='fence-b@example.test', name='B', password='password123')
    db_users.update_user_row(a['user_id'], {'discord_id_enc': user_db._enc(a['user_id'], '42')})
    users.add_user(discord_id='42', name='A', workspace=a['workspace'], role='member')
    dm = discord_dm_authority.reserve_dm_session(bot_id='1', channel_id='2', author_id='42')
    from core.services.account_data_controls import delete_sessions
    original_delete = discord_dm_authority.delete_owned_dm_session
    def owner_changed_after_selection(sid, owner):
        with connect() as conn:
            conn.execute('UPDATE chat_sessions SET owner_user_id=? WHERE session_id=?', (b['user_id'], sid))
            conn.commit()
        return original_delete(sid, owner)
    monkeypatch.setattr(discord_dm_authority, 'delete_owned_dm_session', owner_changed_after_selection)
    result = delete_sessions(a['user_id'])
    assert result['failed'] == 1 and result['deleted'] == 0
    with connect() as conn:
        assert conn.execute('SELECT owner_user_id FROM chat_sessions WHERE session_id=?', (dm.session_id,)).fetchone()[0] == b['user_id']
