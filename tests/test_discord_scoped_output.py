"""Scoped Discord output exercises the real run log and fake transport."""
import asyncio
import queue
import sqlite3
import subprocess
import sys
import threading
from types import SimpleNamespace
import pytest


@pytest.fixture
def dm_scope(isolated_runtime, monkeypatch):
    from core.identity import user_db, users
    from core.runtime import db_users
    from core.runtime.db_core import set_runtime_state_value
    from core.services import discord_dm_authority as authority, keyring_store

    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    monkeypatch.setattr(authority, '_binding_secret', lambda: b's' * 32)
    user = user_db.create_user(email='dm-output@example.test', name='A', password='password123')
    db_users.update_user_row(user['user_id'], {'discord_id_enc': user_db._enc(user['user_id'], '42')})
    users.add_user(discord_id='42', name='A', workspace=user['workspace'], role='member')
    set_runtime_state_value('attachment_scope_pilot', True)
    set_runtime_state_value('discord_dm_scope_pilot', True)
    dm = authority.reserve_dm_session(bot_id='1', channel_id='2', author_id='42')
    return dm, user


def test_scoped_preview_is_suppressed_until_release_classification(dm_scope, monkeypatch):
    from core.runtime import db_users
    from core.services import discord_gateway as gateway, discord_scoped_output as output, run_event_log
    dm, user = dm_scope
    ticket = output.begin(dm)
    assert output.start(ticket, 'run-one')
    run_event_log.create('run-one', dm.session_id)
    run_event_log.append('run-one', 'event: content_block_delta\ndata: {"delta":{"type":"text_delta","text":"first"}}\n\n')
    sent = []

    class Channel:
        async def send(self, content=None):
            sent.append(content)
            db_users.update_user_row(user['user_id'], {'role': 'guest'})
            run_event_log.append('run-one', 'event: content_block_delta\ndata: {"delta":{"type":"text_delta","text":"secret"}}\n\n')
            run_event_log.mark_done('run-one')
            return self
        async def edit(self, content=None):
            sent.append(content)

    class Client:
        def get_channel(self, channel_id):
            return Channel()

    monkeypatch.setattr(gateway, '_client', Client())
    monkeypatch.setattr(gateway, '_STREAM_POLL_S', 0)
    monkeypatch.setattr(gateway, '_STREAM_EDIT_INTERVAL_S', 0)
    monkeypatch.setattr(gateway, '_STREAM_MIN_GROWTH_CHARS', 0)
    asyncio.run(gateway._stream_run_to_discord(2, dm.session_id, scoped=ticket))
    assert sent == []


def test_final_queue_revalidates_and_rejects_superseded_or_revoked_runs(dm_scope, monkeypatch):
    from core.runtime import db_users
    from core.services import discord_gateway as gateway, discord_scoped_output as output
    dm, user = dm_scope
    sent = []

    class Channel:
        async def send(self, content=None, **kwargs):
            sent.append(content)
    class Client:
        def get_channel(self, channel_id):
            return Channel()

    monkeypatch.setattr(gateway, '_client', Client())
    monkeypatch.setattr(gateway, '_outbound_queue', queue.Queue())
    monkeypatch.setattr(gateway, '_thread_running', True)
    monkeypatch.setattr(gateway, '_persist_status', lambda: None)

    async def drain():
        task = asyncio.create_task(gateway._send_outbound_loop())
        await asyncio.sleep(.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    first = output.begin(dm)
    assert output.start(first, 'first')
    gateway._finalize_stream_or_send(dm.session_id, 2, 'old', first)
    gateway._outbound_queue.put_nowait({'channel_id': 2, 'text': 'forged', 'scoped': 'bad'})
    second = output.begin(dm)
    assert output.start(second, 'second')
    gateway._finalize_stream_or_send(dm.session_id, 2, 'new', second)
    asyncio.run(drain())
    assert sent == [output.UNAVAILABLE]
    gateway._finalize_stream_or_send(dm.session_id, 2, 'revoked', second)
    db_users.update_user_row(user['user_id'], {'role': 'guest'})
    asyncio.run(drain())
    assert sent == [output.UNAVAILABLE]


def test_scoped_preview_never_releases_unclassified_tool_frame(dm_scope, monkeypatch):
    from core.services import discord_gateway as gateway, discord_scoped_output as output, run_event_log
    dm, _user = dm_scope
    ticket = output.begin(dm)
    assert output.start(ticket, 'unclassified')
    run_event_log.create('unclassified', dm.session_id)
    run_event_log.append('unclassified', 'event: tool_output_delta\ndata: {"type":"content_block_delta","delta":{"type":"text_delta","text":"INTERNAL_SENTINEL"}}\n\n')
    run_event_log.mark_done('unclassified')
    sent = []
    class Channel:
        async def send(self, content=None):
            sent.append(content)
            return self
    class Client:
        def get_channel(self, channel_id):
            return Channel()
    monkeypatch.setattr(gateway, '_client', Client())
    monkeypatch.setattr(gateway, '_STREAM_POLL_S', 0)
    asyncio.run(gateway._stream_run_to_discord(2, dm.session_id, scoped=ticket))
    assert sent == []


def test_subscriber_requires_matching_run_and_enqueues_only_neutral_content(dm_scope, monkeypatch):
    from core.eventbus.bus import event_bus
    from core.services import discord_gateway as gateway, discord_scoped_output as output
    dm, _user = dm_scope
    ticket = output.begin(dm)
    assert output.start(ticket, 'run-current')
    inbound = queue.Queue()
    outbound = queue.Queue()
    def message(run, text):
        return {'kind': 'channel.chat_message_appended', 'payload': {
            'session_id': dm.session_id, 'run_id': run, 'source': 'visible-run',
            'message': {'role': 'assistant', 'content': text}}}
    def completed(run):
        return {'kind': 'runtime.autonomous_run_completed', 'payload': {
            'session_id': dm.session_id, 'run_id': run}}
    for event in (message('run-old', 'STALE'), message('run-current', 'INTERNAL_SENTINEL'),
                  completed('run-old'), completed('run-current'), None):
        inbound.put(event)
    monkeypatch.setattr(event_bus, 'subscribe', lambda: inbound)
    monkeypatch.setattr(event_bus, 'unsubscribe', lambda sub: None)
    monkeypatch.setattr(gateway, '_sub_running', True)
    monkeypatch.setattr(gateway, '_outbound_queue', outbound)
    monkeypatch.setitem(gateway._discord_sessions, dm.session_id, 2)
    gateway._eventbus_subscriber_loop()
    item = outbound.get_nowait()
    assert item['text'] == output.UNAVAILABLE
    assert item['scoped'] is ticket
    assert outbound.empty()


def test_generated_file_is_not_sent_without_a_classified_dm_release(dm_scope, monkeypatch, tmp_path):
    from core.services import attachment_service, discord_gateway
    dm, _user = dm_scope
    path = tmp_path / 'generated.png'
    path.write_bytes(b'fixture')
    sent = []
    monkeypatch.setattr(discord_gateway, 'get_discord_channel_for_session', lambda sid: 2)
    monkeypatch.setattr(discord_gateway, 'send_discord_file', lambda *args, **kwargs: sent.append(args))
    attachment_service._send_generated_to_channel(dm.session_id, str(path))
    assert sent == []


def test_deleted_bound_dm_does_not_send_generated_file(dm_scope, monkeypatch, tmp_path):
    from core.runtime.db_core import connect
    from core.services import attachment_service, discord_gateway, discord_dm_authority as authority
    dm, _user = dm_scope
    path = tmp_path / 'generated.png'
    path.write_bytes(b'fixture')
    sent = []
    monkeypatch.setattr(discord_gateway, 'get_discord_channel_for_session', lambda sid: 2)
    monkeypatch.setattr(discord_gateway, 'send_discord_file', lambda *args, **kwargs: sent.append(args))
    with connect() as conn:
        conn.execute('DELETE FROM chat_sessions WHERE session_id=?', (dm.session_id,))
        conn.commit()
    token = authority.bind(dm)
    try:
        attachment_service._send_generated_to_channel(dm.session_id, str(path))
    finally:
        authority.reset(token)
    attachment_service._send_generated_to_channel(dm.session_id, str(path))
    assert sent == []


def test_scoped_queue_rejects_file_before_opening(dm_scope, monkeypatch, tmp_path):
    from core.services import discord_gateway as gateway, discord_scoped_output as output
    dm, _user = dm_scope
    ticket = output.begin(dm)
    assert output.start(ticket, 'run-file')
    path = tmp_path / 'secret.txt'
    path.write_text('INTERNAL_SENTINEL')
    opened, sent = [], []
    class Channel:
        async def send(self, **kwargs):
            sent.append(kwargs)
    class Client:
        def get_channel(self, channel_id):
            return Channel()
    monkeypatch.setitem(sys.modules, 'discord', SimpleNamespace(File=lambda p: opened.append(p) or p))
    monkeypatch.setattr(gateway, '_client', Client())
    monkeypatch.setattr(gateway, '_outbound_queue', queue.Queue())
    monkeypatch.setattr(gateway, '_thread_running', True)
    gateway._outbound_queue.put_nowait({'channel_id': 2, 'file_paths': [str(path)], 'scoped': ticket})
    async def drain():
        task = asyncio.create_task(gateway._send_outbound_loop())
        await asyncio.sleep(.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    asyncio.run(drain())
    assert opened == [] and sent == []


def test_unaccepted_run_does_not_supersede_existing_output(dm_scope):
    from core.services import discord_scoped_output as output
    dm, _user = dm_scope
    first = output.begin(dm)
    assert output.start(first, 'accepted')
    pending = output.begin(dm)
    assert output.valid(first)
    assert output.current(dm.session_id, 'accepted') is first
    assert not output.valid(pending)


def test_late_older_start_cannot_replace_newer_accepted_run(dm_scope):
    from core.services import discord_scoped_output as output
    dm, _user = dm_scope
    older = output.begin(dm)
    newer = output.begin(dm)
    assert output.start(newer, 'newer')
    assert not output.start(older, 'older')
    assert output.current(dm.session_id, 'newer') is newer


def test_direct_discord_send_is_blocked_in_scoped_dm(dm_scope, monkeypatch, tmp_path):
    from core.services import discord_gateway as gateway, discord_dm_authority as authority
    dm, _user = dm_scope
    queue_out = queue.Queue()
    monkeypatch.setattr(gateway, '_outbound_queue', queue_out)
    monkeypatch.setattr(gateway, '_is_gateway_owner', lambda: True)
    path = tmp_path / 'fixture.txt'
    path.write_text('fixture')
    monkeypatch.setattr(gateway, '_validate_send_path', lambda p: (True, ''))
    token = authority.bind(dm)
    try:
        gateway.send_discord_message(2, 'INTERNAL_SENTINEL')
        result = gateway.send_discord_file(2, '', str(path))
    finally:
        authority.reset(token)
    assert result['status'] == 'error'
    assert queue_out.empty()


def test_scoped_tool_gateway_blocks_direct_discord_output_even_internal(dm_scope):
    from core.identity.workspace_context import set_context, reset_context
    from core.services import discord_dm_authority as authority
    from core.tools import tool_execution_gateway as gateway
    dm, _user = dm_scope
    token = set_context(workspace_name=dm.workspace, user_id=dm.principal, user_display_name='A', role=dm.role, session_id=dm.session_id)
    dm_token = authority.bind(dm)
    calls = []
    try:
        for dispatch in (gateway.execute_tool_call, gateway.execute_force_tool_call):
            for name in ('send_discord_dm', 'discord_channel', 'notify_user', 'send_telegram_message', 'gmail_send',
                         'send_ntfy', 'send_webchat_message', 'send_mail', 'notify_out', 'send_push_notification',
                         'browser_navigate', 'browser_type', 'browser_submit', 'unknown_tool'):
                result = dispatch(name, {'action': 'send'}, execute=lambda: calls.append(name) or {'status': 'ok'}, internal=True)
                assert result['status'] == 'error'
        allowed = gateway.execute_tool_call('list_attachments', {}, execute=lambda: {'status': 'ok'}, internal=True)
        assert allowed['status'] == 'ok'
    finally:
        authority.reset(dm_token)
        reset_context(token)
    assert calls == []


def test_failed_scoped_run_without_assistant_event_gets_neutral_terminal(dm_scope, monkeypatch):
    from core.eventbus.bus import event_bus
    from core.services import discord_gateway as gateway, discord_scoped_output as output
    dm, _user = dm_scope
    ticket = output.begin(dm)
    assert output.start(ticket, 'run-failed')
    inbound, outbound = queue.Queue(), queue.Queue()
    inbound.put({'kind': 'runtime.autonomous_run_failed', 'payload': {'session_id': dm.session_id, 'run_id': 'run-failed', 'error': 'INTERNAL_SENTINEL'}})
    inbound.put(None)
    monkeypatch.setattr(event_bus, 'subscribe', lambda: inbound)
    monkeypatch.setattr(event_bus, 'unsubscribe', lambda sub: None)
    monkeypatch.setattr(gateway, '_sub_running', True)
    monkeypatch.setattr(gateway, '_outbound_queue', outbound)
    monkeypatch.setitem(gateway._discord_sessions, dm.session_id, 2)
    gateway._eventbus_subscriber_loop()
    item = outbound.get_nowait()
    assert item['text'] == output.UNAVAILABLE and item['scoped'] is ticket


def test_missing_session_table_does_not_authorize_legacy_fallback(monkeypatch, tmp_path):
    from core.runtime import db_core
    from core.services import discord_scoped_output as output
    path = tmp_path / 'empty.sqlite'
    monkeypatch.setattr(db_core, 'connect', lambda: sqlite3.connect(path))
    assert output.is_scoped_session('unknown-session')


def test_allowed_dm_attachment_listing_omits_storage_paths_and_source_urls(dm_scope, tmp_path):
    from core.identity.workspace_context import set_context, reset_context
    from core.services import attachment_service, discord_dm_authority as authority
    from core.tools.attachment_tools import _exec_list_attachments
    from core.tools.simple_tools import execute_tool
    dm, _user = dm_scope
    path = tmp_path / 'fixture.txt'
    path.write_text('fixture')
    attachment_service._db_store(attachment_id='dm-listed-file', session_id=dm.session_id,
        channel_type='upload', filename='fixture.txt', mime_type='text/plain', size_bytes=7,
        local_path=str(path), source_url='https://example.test/PRIVATE_TOKEN')
    token = set_context(workspace_name=dm.workspace, user_id=dm.principal, user_display_name='A', role=dm.role, session_id=dm.session_id)
    dm_token = authority.bind(dm)
    try:
        result = _exec_list_attachments({})
        dispatched = execute_tool('list_attachments', {})
    finally:
        authority.reset(dm_token)
        reset_context(token)
    assert result['status'] == 'ok' and result['count'] == 1
    assert result['attachments'][0]['attachment_id'] == 'dm-listed-file'
    assert 'local_path' not in result['attachments'][0] and 'source_url' not in result['attachments'][0]
    # Existing role policy does not permit this tool to a member.
    assert dispatched['status'] == 'error' and dispatched['error'] == 'tool_not_permitted'

    from core.identity import users
    from core.runtime import db_users
    db_users.update_user_row(dm.principal, {'role': 'owner'})
    assert users.set_role(discord_id=dm.author_id, role='owner')
    owner_dm = authority.reserve_dm_session(bot_id=dm.bot_id, channel_id=dm.channel_id, author_id=dm.author_id)
    token = set_context(workspace_name=owner_dm.workspace, user_id=owner_dm.principal, user_display_name='A', role=owner_dm.role, session_id=owner_dm.session_id)
    dm_token = authority.bind(owner_dm)
    try:
        owner_result = execute_tool('list_attachments', {})
    finally:
        authority.reset(dm_token)
        reset_context(token)
    assert owner_result['status'] == 'ok' and owner_result['count'] == 1, owner_result
    assert 'local_path' not in owner_result['attachments'][0] and 'source_url' not in owner_result['attachments'][0]


def test_direct_workspace_capability_is_blocked_before_workspace_or_event_side_effect(dm_scope, monkeypatch, tmp_path):
    from core.identity.workspace_context import set_context, reset_context
    from core.services import discord_dm_authority as authority
    from core.tools import workspace_capabilities
    dm, _user = dm_scope
    side_effects = []
    monkeypatch.setattr(workspace_capabilities.event_bus, 'publish', lambda *args, **kwargs: side_effects.append('event'))
    monkeypatch.setattr(workspace_capabilities, 'ensure_default_workspace', lambda **kwargs: side_effects.append('workspace') or tmp_path)
    monkeypatch.setattr(workspace_capabilities, 'load_workspace_capabilities', lambda **kwargs: {})
    token = set_context(workspace_name=dm.workspace, user_id=dm.principal, user_display_name='A', role=dm.role, session_id=dm.session_id)
    dm_token = authority.bind(dm)
    try:
        result = workspace_capabilities.invoke_workspace_capability('unknown')
    finally:
        authority.reset(dm_token)
        reset_context(token)
    assert result['status'] == 'blocked'
    assert side_effects == []


def test_dm_ingestion_requires_owner_journal_and_deletes_only_its_file(dm_scope, monkeypatch, tmp_path):
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime.db_core import connect
    from core.services import attachment_service, discord_dm_authority as authority
    dm, user = dm_scope
    monkeypatch.setattr(attachment_service, '_UPLOAD_ROOT', tmp_path / 'uploads')
    monkeypatch.setattr(attachment_service, '_http_download', lambda url, headers: b'dm fixture')
    monkeypatch.setattr(attachment_service, '_http_download_bounded', lambda url, headers: b'dm fixture', raising=False)
    token = set_context(workspace_name=dm.workspace, user_id=dm.principal, user_display_name='A', role=dm.role, session_id=dm.session_id)
    dm_token = authority.bind(dm)
    try:
        result = attachment_service.download_and_store(url='https://cdn.discordapp.com/attachments/1/2/file.txt',
            filename='file.txt', mime_type='text/plain', size_bytes=10, session_id=dm.session_id, channel_type='discord')
    finally:
        authority.reset(dm_token)
        reset_context(token)
    assert result['status'] == 'ok'
    assert 'local_path' not in result
    with connect() as conn:
        exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='discord_dm_attachment_journal'").fetchone()
        assert exists, 'DM bytes must have a durable owner-stamped journal'
        row = conn.execute('SELECT owner_user_id, session_id, state FROM discord_dm_attachment_journal WHERE attachment_id=?', (result['attachment_id'],)).fetchone()
        local_path = conn.execute('SELECT local_path FROM channel_attachments WHERE attachment_id=?', (result['attachment_id'],)).fetchone()[0]
    assert tuple(row) == (user['user_id'], dm.session_id, 'live')
    assert authority.delete_owned_dm_session(dm.session_id, user['user_id'])
    from pathlib import Path
    assert not Path(local_path).exists()


def test_dm_cleanup_failure_is_retryable_after_session_row_is_deleted(dm_scope, monkeypatch, tmp_path):
    from core.identity.workspace_context import set_context, reset_context
    from core.services import attachment_service, discord_dm_attachments as storage, discord_dm_authority as authority
    dm, user = dm_scope
    monkeypatch.setattr(attachment_service, '_UPLOAD_ROOT', tmp_path / 'uploads')
    monkeypatch.setattr(attachment_service, '_http_download_bounded', lambda url, headers: b'private')
    token = set_context(workspace_name=dm.workspace, user_id=dm.principal, user_display_name='A', role=dm.role, session_id=dm.session_id)
    dm_token = authority.bind(dm)
    try:
        result = attachment_service.download_and_store(url='https://cdn.discordapp.com/attachments/1/2/file.txt', filename='file.txt', mime_type='text/plain', size_bytes=7, session_id=dm.session_id, channel_type='discord')
    finally:
        authority.reset(dm_token)
        reset_context(token)
    assert result['status'] == 'ok'
    original = storage._sync_dir
    monkeypatch.setattr(storage, '_sync_dir', lambda root: (_ for _ in ()).throw(OSError('disk error')))
    assert not authority.delete_owned_dm_session(dm.session_id, user['user_id'])
    monkeypatch.setattr(storage, '_sync_dir', original)
    assert authority.delete_owned_dm_session(dm.session_id, user['user_id'])
    from core.runtime.db_core import connect
    with connect() as conn:
        assert conn.execute('SELECT 1 FROM discord_dm_attachment_journal WHERE attachment_id=?', (result['attachment_id'],)).fetchone() is None


def test_restart_recovers_incomplete_dm_stage_without_touching_live_files(dm_scope, monkeypatch, tmp_path):
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime.db_core import connect
    from core.services import attachment_service, discord_dm_attachments as storage, discord_dm_authority as authority
    dm, user = dm_scope
    monkeypatch.setattr(attachment_service, '_UPLOAD_ROOT', tmp_path / 'uploads')
    monkeypatch.setattr(attachment_service, '_http_download_bounded', lambda url, headers: b'private')
    token = set_context(workspace_name=dm.workspace, user_id=dm.principal, user_display_name='A', role=dm.role, session_id=dm.session_id)
    dm_token = authority.bind(dm)
    try:
        live = attachment_service.download_and_store(url='https://cdn.discordapp.com/attachments/1/2/file.txt', filename='file.txt', mime_type='text/plain', size_bytes=7, session_id=dm.session_id, channel_type='discord')
    finally:
        authority.reset(dm_token)
        reset_context(token)
    assert live['status'] == 'ok'
    with connect() as conn:
        live_path = conn.execute('SELECT local_path FROM channel_attachments WHERE attachment_id=?', (live['attachment_id'],)).fetchone()[0]
    crashed = 'a' * 32
    path = storage._root() / crashed
    path.write_bytes(b'partial')
    with connect() as conn:
        conn.execute('INSERT INTO discord_dm_attachment_journal VALUES (?, ?, ?, ?, ?)', (crashed, dm.session_id, user['user_id'], 'staging', 'now'))
        conn.commit()
    recovery = getattr(storage, 'recover', None)
    assert callable(recovery), 'startup must recover a process crash after a staged file'
    assert recovery()
    assert not path.exists()
    from pathlib import Path
    assert Path(live_path).exists()


def test_dm_ingestion_rechecks_both_pilots_after_download(dm_scope, monkeypatch, tmp_path):
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime.db_core import set_runtime_state_value
    from core.services import attachment_service, discord_dm_authority as authority
    dm, _user = dm_scope
    monkeypatch.setattr(attachment_service, '_UPLOAD_ROOT', tmp_path / 'uploads')
    def download(url, headers):
        set_runtime_state_value('attachment_scope_pilot', False)
        return b'private'
    monkeypatch.setattr(attachment_service, '_http_download_bounded', download)
    token = set_context(workspace_name=dm.workspace, user_id=dm.principal, user_display_name='A', role=dm.role, session_id=dm.session_id)
    dm_token = authority.bind(dm)
    try:
        result = attachment_service.download_and_store(url='https://cdn.discordapp.com/attachments/1/2/file.txt', filename='file.txt', mime_type='text/plain', size_bytes=7, session_id=dm.session_id, channel_type='discord')
    finally:
        authority.reset(dm_token)
        reset_context(token)
    assert result['status'] == 'error'
    from core.runtime.db_core import connect
    with connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM discord_dm_attachment_journal').fetchone()[0] == 0


def test_dm_ingestion_final_commit_uses_same_connection(dm_scope, monkeypatch, tmp_path):
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime import db_core
    from core.services import attachment_service, discord_dm_attachments as storage, discord_dm_authority as authority
    dm, _user = dm_scope
    monkeypatch.setattr(attachment_service, '_UPLOAD_ROOT', tmp_path / 'uploads')
    original_connect = db_core.connect
    original_flags, original_validate = storage._flags_enabled, authority.validate
    locked_connections = []
    def flags(conn):
        assert conn.in_transaction
        locked_connections.append(id(conn))
        return original_flags(conn)
    def validate(value, *, conn=None):
        if conn is not None:
            assert conn.in_transaction
            locked_connections.append(id(conn))
        return original_validate(value, conn=conn)
    monkeypatch.setattr(storage, '_flags_enabled', flags)
    monkeypatch.setattr(authority, 'validate', validate)
    def download(url, headers):
        monkeypatch.setattr(db_core, 'connect', lambda: (_ for _ in ()).throw(AssertionError('nested connection')))
        return b'private'
    monkeypatch.setattr(attachment_service, '_http_download_bounded', download)
    token = set_context(workspace_name=dm.workspace, user_id=dm.principal, user_display_name='A', role=dm.role, session_id=dm.session_id)
    dm_token = authority.bind(dm)
    try:
        result = attachment_service.download_and_store(url='https://cdn.discordapp.com/attachments/1/2/file.txt', filename='file.txt', mime_type='text/plain', size_bytes=7, session_id=dm.session_id, channel_type='discord')
    finally:
        monkeypatch.setattr(db_core, 'connect', original_connect)
        authority.reset(dm_token)
        reset_context(token)
    assert result['status'] == 'ok'
    assert len(locked_connections) == 4 and len(set(locked_connections)) == 1
    with original_connect() as conn:
        assert conn.execute("SELECT state FROM discord_dm_attachment_journal WHERE attachment_id=?", (result['attachment_id'],)).fetchone()[0] == 'live'


def test_slow_download_does_not_block_deletion_or_resurrect_attachment(dm_scope, monkeypatch, tmp_path):
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime.db_core import connect
    from core.services import attachment_service, discord_dm_authority as authority
    dm, user = dm_scope
    monkeypatch.setattr(attachment_service, '_UPLOAD_ROOT', tmp_path / 'uploads')
    finished = threading.Event()
    deleted = []
    def delete():
        deleted.append(authority.delete_owned_dm_session(dm.session_id, user['user_id']))
        finished.set()
    def download(url, headers):
        threading.Thread(target=delete, daemon=True).start()
        assert finished.wait(.8), 'network download must not hold the deletion lock'
        return b'private'
    monkeypatch.setattr(attachment_service, '_http_download_bounded', download)
    token = set_context(workspace_name=dm.workspace, user_id=dm.principal, user_display_name='A', role=dm.role, session_id=dm.session_id)
    dm_token = authority.bind(dm)
    try:
        result = attachment_service.download_and_store(url='https://cdn.discordapp.com/attachments/1/2/file.txt', filename='file.txt', mime_type='text/plain', size_bytes=7, session_id=dm.session_id, channel_type='discord')
    finally:
        authority.reset(dm_token)
        reset_context(token)
    assert deleted == [True] and result['status'] == 'error'
    with connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM discord_dm_attachment_journal WHERE session_id=?', (dm.session_id,)).fetchone()[0] == 0


def test_dm_cdn_download_enforces_total_stream_deadline(monkeypatch):
    import time
    import urllib.request
    from core.services import attachment_service
    clock = [0.0]
    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): return None
        def read(self, size): return b'old unbounded read'
        def read1(self, size):
            clock[0] += 11
            return b'x'
    class Opener:
        def open(self, request, timeout): return Response()
    monkeypatch.setattr(urllib.request, 'build_opener', lambda *args: Opener())
    monkeypatch.setattr(time, 'monotonic', lambda: clock[0])
    with pytest.raises(TimeoutError):
        attachment_service._http_download_bounded('https://cdn.discordapp.com/attachments/1/2/file.txt', None)


def test_common_session_delete_cleans_only_owned_dm_journal_file(dm_scope, monkeypatch, tmp_path):
    from core.identity.workspace_context import set_context, reset_context
    from core.services import attachment_service, chat_sessions, discord_dm_authority as authority
    dm, _user = dm_scope
    monkeypatch.setattr(attachment_service, '_UPLOAD_ROOT', tmp_path / 'uploads')
    monkeypatch.setattr(attachment_service, '_http_download_bounded', lambda url, headers: b'private')
    token = set_context(workspace_name=dm.workspace, user_id=dm.principal, user_display_name='A', role=dm.role, session_id=dm.session_id)
    dm_token = authority.bind(dm)
    try:
        result = attachment_service.download_and_store(url='https://cdn.discordapp.com/attachments/1/2/file.txt', filename='file.txt', mime_type='text/plain', size_bytes=7, session_id=dm.session_id, channel_type='discord')
    finally:
        authority.reset(dm_token)
        reset_context(token)
    assert result['status'] == 'ok'
    from core.runtime.db_core import connect
    with connect() as conn:
        local_path = conn.execute('SELECT local_path FROM channel_attachments WHERE attachment_id=?', (result['attachment_id'],)).fetchone()[0]
    untouched = tmp_path / 'other.txt'
    untouched.write_text('other user')
    assert chat_sessions.delete_chat_session(dm.session_id)
    from pathlib import Path
    assert not Path(local_path).exists()
    assert untouched.read_text() == 'other user'


def test_dm_ingestion_rejects_control_filename_and_classifies_actual_bytes(dm_scope, monkeypatch, tmp_path):
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime.db_core import connect
    from core.services import attachment_service, discord_dm_authority as authority
    dm, _user = dm_scope
    calls = []
    monkeypatch.setattr(attachment_service, '_UPLOAD_ROOT', tmp_path / 'uploads')
    monkeypatch.setattr(attachment_service, '_http_download_bounded', lambda url, headers: calls.append(url) or b'plain text')
    token = set_context(workspace_name=dm.workspace, user_id=dm.principal, user_display_name='A', role=dm.role, session_id=dm.session_id)
    dm_token = authority.bind(dm)
    try:
        invalid = attachment_service.download_and_store(url='https://cdn.discordapp.com/attachments/1/2/file.txt', filename='bad\nname.png', mime_type='image/png', size_bytes=10, session_id=dm.session_id, channel_type='discord')
        assert invalid['status'] == 'error' and calls == []
        result = attachment_service.download_and_store(url='https://cdn.discordapp.com/attachments/1/2/file.txt', filename='image.png', mime_type='image/png', size_bytes=10, session_id=dm.session_id, channel_type='discord')
    finally:
        authority.reset(dm_token)
        reset_context(token)
    assert result['status'] == 'ok' and 'local_path' not in result
    with connect() as conn:
        row = conn.execute('SELECT filename, mime_type, source_url FROM channel_attachments WHERE attachment_id=?', (result['attachment_id'],)).fetchone()
    assert tuple(row) == ('image.png', 'text/plain', '')


def test_direct_hard_user_delete_cleans_scoped_files(dm_scope, monkeypatch, tmp_path):
    from core.identity.workspace_context import set_context, reset_context
    from core.identity import user_db
    from core.runtime.db_core import connect
    from core.services import attachment_service, discord_dm_authority as authority
    dm, user = dm_scope
    monkeypatch.setattr(attachment_service, '_UPLOAD_ROOT', tmp_path / 'uploads')
    monkeypatch.setattr(attachment_service, '_http_download_bounded', lambda url, headers: b'private')
    token = set_context(workspace_name=dm.workspace, user_id=dm.principal, user_display_name='A', role=dm.role, session_id=dm.session_id)
    dm_token = authority.bind(dm)
    try:
        result = attachment_service.download_and_store(url='https://cdn.discordapp.com/attachments/1/2/file.txt', filename='file.txt', mime_type='text/plain', size_bytes=7, session_id=dm.session_id, channel_type='discord')
    finally:
        authority.reset(dm_token)
        reset_context(token)
    assert result['status'] == 'ok'
    with connect() as conn:
        path = conn.execute('SELECT local_path FROM channel_attachments WHERE attachment_id=?', (result['attachment_id'],)).fetchone()[0]
    assert user_db.delete_user(user['user_id'], mode='hard')
    from pathlib import Path
    assert not Path(path).exists()


def test_account_session_cleanup_retries_orphaned_dm_job(dm_scope, monkeypatch, tmp_path):
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime.db_core import connect
    from core.services import attachment_service, account_data_controls, discord_dm_attachments as storage, discord_dm_authority as authority
    dm, user = dm_scope
    monkeypatch.setattr(attachment_service, '_UPLOAD_ROOT', tmp_path / 'uploads')
    monkeypatch.setattr(attachment_service, '_http_download_bounded', lambda url, headers: b'private')
    token = set_context(workspace_name=dm.workspace, user_id=dm.principal, user_display_name='A', role=dm.role, session_id=dm.session_id)
    dm_token = authority.bind(dm)
    try:
        result = attachment_service.download_and_store(url='https://cdn.discordapp.com/attachments/1/2/file.txt', filename='file.txt', mime_type='text/plain', size_bytes=7, session_id=dm.session_id, channel_type='discord')
    finally:
        authority.reset(dm_token)
        reset_context(token)
    assert result['status'] == 'ok'
    original = storage._sync_dir
    monkeypatch.setattr(storage, '_sync_dir', lambda root: (_ for _ in ()).throw(OSError('disk error')))
    first = account_data_controls.delete_sessions(user['user_id'])
    assert first['failed'] >= 1
    monkeypatch.setattr(storage, '_sync_dir', original)
    second = account_data_controls.delete_sessions(user['user_id'])
    assert second['failed'] == 0
    with connect() as conn:
        assert conn.execute('SELECT 1 FROM discord_dm_attachment_journal WHERE attachment_id=?', (result['attachment_id'],)).fetchone() is None


def test_gateway_startup_runs_pending_dm_cleanup_before_connect(monkeypatch):
    from core.services import discord_gateway as gateway, discord_dm_attachments as storage
    steps = []
    monkeypatch.setattr(storage, 'recover', lambda: steps.append('recover') or True)
    class Client:
        def __init__(self, **kwargs): pass
        def event(self, function): return function
        async def start(self, token): steps.append('connect')
    discord = SimpleNamespace(Intents=SimpleNamespace(all=lambda: object()), Client=Client)
    monkeypatch.setitem(sys.modules, 'discord', discord)
    async def idle(): return None
    monkeypatch.setattr(gateway, '_send_outbound_loop', idle)
    asyncio.run(gateway._run_client({'bot_token': 'fixture', 'guild_id': 1, 'owner_discord_id': '42'}))
    assert steps == ['recover', 'connect']


def test_process_crash_during_real_ingestion_is_recovered_by_new_process(dm_scope, tmp_path):
    from core.runtime.db_core import connect
    dm, user = dm_scope
    upload_root = tmp_path / 'uploads'
    crash_script = r'''
import os, sys
from pathlib import Path
from core.identity.workspace_context import set_context
from core.services import attachment_service as service, discord_dm_attachments as storage, discord_dm_authority as authority, keyring_store
service._UPLOAD_ROOT = Path(sys.argv[1])
authority._binding_secret = lambda: b's' * 32
keyring_store._keyring = lambda: None
dm = authority.reserve_dm_session(bot_id='1', channel_id='2', author_id='42')
set_context(workspace_name=dm.workspace, user_id=dm.principal, user_display_name='A', role=dm.role, session_id=dm.session_id)
authority.bind(dm)
service._http_download_bounded = lambda url, headers: b'private'
storage._sync_dir = lambda root: os._exit(73)
service.download_and_store(url='https://cdn.discordapp.com/attachments/1/2/file.txt', filename='file.txt', mime_type='text/plain', size_bytes=7, session_id=dm.session_id, channel_type='discord')
os._exit(74)
'''
    child = subprocess.run([sys.executable, '-c', crash_script, str(upload_root)], timeout=15, capture_output=True)
    assert child.returncode == 73, child.stderr.decode(errors='replace')
    with connect() as conn:
        row = conn.execute("SELECT attachment_id, state FROM discord_dm_attachment_journal WHERE session_id=? AND owner_user_id=?", (dm.session_id, user['user_id'])).fetchone()
    assert row and row[1] == 'staging'
    path = upload_root / 'discord-dm-scoped' / row[0]
    assert path.exists()
    recovery_script = r'''
import sys
from pathlib import Path
from core.services import attachment_service, discord_dm_attachments
attachment_service._UPLOAD_ROOT = Path(sys.argv[1])
sys.exit(0 if discord_dm_attachments.recover() else 1)
'''
    child = subprocess.run([sys.executable, '-c', recovery_script, str(upload_root)], timeout=15, capture_output=True)
    assert child.returncode == 0, child.stderr.decode(errors='replace')
    assert not path.exists()
    with connect() as conn:
        assert conn.execute('SELECT 1 FROM discord_dm_attachment_journal WHERE attachment_id=?', (row[0],)).fetchone() is None


def test_process_download_racing_session_delete_never_commits_file(dm_scope, monkeypatch, tmp_path):
    import select
    from core.runtime.db_core import connect
    from core.services import attachment_service, discord_dm_authority as authority
    dm, user = dm_scope
    upload_root = tmp_path / 'uploads'
    monkeypatch.setattr(attachment_service, '_UPLOAD_ROOT', upload_root)
    script = r'''
import sys
from pathlib import Path
from core.identity.workspace_context import set_context
from core.services import attachment_service as service, discord_dm_authority as authority, keyring_store
service._UPLOAD_ROOT = Path(sys.argv[1])
authority._binding_secret = lambda: b's' * 32
keyring_store._keyring = lambda: None
dm = authority.reserve_dm_session(bot_id='1', channel_id='2', author_id='42')
set_context(workspace_name=dm.workspace, user_id=dm.principal, user_display_name='A', role=dm.role, session_id=dm.session_id)
authority.bind(dm)
def download(url, headers):
    print('ready', flush=True)
    sys.stdin.readline()
    return b'private'
service._http_download_bounded = download
result = service.download_and_store(url='https://cdn.discordapp.com/attachments/1/2/file.txt', filename='file.txt', mime_type='text/plain', size_bytes=7, session_id=dm.session_id, channel_type='discord')
print(result['status'], flush=True)
'''
    child = subprocess.Popen([sys.executable, '-c', script, str(upload_root)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        ready, _, _ = select.select([child.stdout], [], [], 10)
        assert ready and child.stdout.readline().strip() == 'ready'
        assert authority.delete_owned_dm_session(dm.session_id, user['user_id'])
        stdout, stderr = child.communicate('\n', timeout=10)
        assert child.returncode == 0 and stdout.strip() == 'error', stderr
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()
    with connect() as conn:
        assert conn.execute('SELECT 1 FROM discord_dm_attachment_journal WHERE session_id=?', (dm.session_id,)).fetchone() is None


def test_old_worker_can_write_unjournalled_scoped_attachment_mixed_version_is_blocked(dm_scope, monkeypatch, tmp_path):
    import json
    from pathlib import Path
    from core.runtime.db_core import connect, set_runtime_state_value
    from core.services import attachment_service, discord_dm_authority as authority
    dm, user = dm_scope
    upload_root = tmp_path / 'uploads'
    monkeypatch.setattr(attachment_service, '_UPLOAD_ROOT', upload_root)
    old = subprocess.run(['git', 'show', 'HEAD:core/services/attachment_service.py'], capture_output=True, check=True)
    old_file = tmp_path / 'old_attachment_service.py'
    old_file.write_bytes(old.stdout)
    script = r'''
import importlib.util, json, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location('old_attachment_service', sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module._UPLOAD_ROOT = Path(sys.argv[2])
module._http_download = lambda url, headers: b'old worker file'
result = module.download_and_store(url='https://cdn.discordapp.com/attachments/1/2/file.txt', filename='file.txt', mime_type='text/plain', size_bytes=15, session_id=sys.argv[3], channel_type='discord')
print(json.dumps(result))
'''
    paths = []
    for enabled in (True, False):
        set_runtime_state_value('discord_dm_scope_pilot', enabled)
        child = subprocess.run([sys.executable, '-c', script, str(old_file), str(upload_root), dm.session_id], timeout=15, capture_output=True, text=True)
        assert child.returncode == 0, child.stderr
        result = json.loads(child.stdout.strip())
        assert result['status'] == 'ok'
        paths.append(Path(result['local_path']))
        with connect() as conn:
            table = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='discord_dm_attachment_journal'").fetchone()
            assert not table or conn.execute('SELECT 1 FROM discord_dm_attachment_journal WHERE attachment_id=?', (result['attachment_id'],)).fetchone() is None
    assert authority.delete_owned_dm_session(dm.session_id, user['user_id'])
    assert all(path.exists() for path in paths), 'old unjournalled files demonstrate the unresolved mixed-version barrier'



def test_download_slots_cover_buffer_waiting_for_storage_across_processes(dm_scope, tmp_path, monkeypatch):
    import select
    from core.services import attachment_service, discord_dm_attachments as storage
    upload_root = tmp_path / 'uploads'
    monkeypatch.setattr(attachment_service, '_UPLOAD_ROOT', upload_root)
    script = r'''
import sys
from pathlib import Path
from core.identity.workspace_context import set_context
from core.services import attachment_service as service, discord_dm_attachments as storage, discord_dm_authority as authority, keyring_store
service._UPLOAD_ROOT = Path(sys.argv[1])
authority._binding_secret = lambda: b's' * 32
keyring_store._keyring = lambda: None
dm = authority.reserve_dm_session(bot_id='1', channel_id='2', author_id='42')
set_context(workspace_name=dm.workspace, user_id=dm.principal, user_display_name='A', role=dm.role, session_id=dm.session_id)
authority.bind(dm)
storage.recover = lambda: True
def download(url, headers):
    print('downloaded', flush=True)
    return b'private'
service._http_download_bounded = download
result = service.download_and_store(url='https://cdn.discordapp.com/attachments/1/2/file.txt', filename='file.txt', mime_type='text/plain', size_bytes=7, session_id=dm.session_id, channel_type='discord')
print(result['status'], flush=True)
'''
    children = []
    try:
        with storage._locked():
            for _ in range(4):
                child = subprocess.Popen([sys.executable, '-c', script, str(upload_root)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                children.append(child)
                ready, _, _ = select.select([child.stdout], [], [], 10)
                assert ready and child.stdout.readline().strip() == 'downloaded'
            fifth = subprocess.run([sys.executable, '-c', script, str(upload_root)], capture_output=True, text=True, timeout=10)
            assert fifth.returncode == 0 and fifth.stdout.strip() == 'error', fifth.stderr
        for child in children:
            stdout, stderr = child.communicate(timeout=10)
            assert child.returncode == 0 and stdout.strip() == 'ok', stderr
    finally:
        for child in children:
            if child.poll() is None:
                child.kill()
                child.wait()


def test_download_slot_released_on_exception_and_process_crash(tmp_path, monkeypatch):
    from core.services import attachment_service, discord_dm_attachments as storage
    root = tmp_path / 'uploads'
    monkeypatch.setattr(attachment_service, '_UPLOAD_ROOT', root)
    with pytest.raises(ValueError):
        with storage._download_slot():
            raise ValueError('fixture')
    with storage._download_slot():
        pass
    script = r'''
import os, sys
from pathlib import Path
from core.services import attachment_service, discord_dm_attachments
attachment_service._UPLOAD_ROOT = Path(sys.argv[1])
with discord_dm_attachments._download_slot():
    os._exit(73)
'''
    for _ in range(5):
        child = subprocess.run([sys.executable, '-c', script, str(root)], timeout=10)
        assert child.returncode == 73
    with storage._download_slot():
        pass


def test_erase_user_preserves_identity_and_retries_failed_dm_cleanup(dm_scope, tmp_path, monkeypatch):
    from core.identity.workspace_context import set_context, reset_context
    from core.identity import user_db
    from core.runtime.db_core import connect
    from core.services import (attachment_service, account_data_controls as controls,
                               connectors, data_erasure, discord_dm_attachments as storage,
                               discord_dm_authority as authority)
    dm, user = dm_scope
    monkeypatch.setattr(attachment_service, '_UPLOAD_ROOT', tmp_path / 'uploads')
    monkeypatch.setattr(attachment_service, '_http_download_bounded', lambda url, headers: b'private')
    monkeypatch.setattr(connectors, 'list_for_user', lambda uid: [])
    monkeypatch.setattr(data_erasure, '_wipe_workspace', lambda uid: True)
    for layer in ('senses', 'brain', 'identity'):
        monkeypatch.setitem(controls._DELETERS, layer, lambda uid: {'failed': 0})
    token = set_context(workspace_name=dm.workspace, user_id=dm.principal, user_display_name='A', role=dm.role, session_id=dm.session_id)
    dm_token = authority.bind(dm)
    try:
        result = attachment_service.download_and_store(url='https://cdn.discordapp.com/attachments/1/2/file.txt', filename='file.txt', mime_type='text/plain', size_bytes=7, session_id=dm.session_id, channel_type='discord')
    finally:
        authority.reset(dm_token)
        reset_context(token)
    assert result['status'] == 'ok'
    from core.services import lifecycle_hooks
    monkeypatch.setattr(lifecycle_hooks, 'WIRED_EVENTS', {'SessionEnd'})
    monkeypatch.setattr(lifecycle_hooks, 'hooks_for', lambda event: [object()])
    hook_calls = []
    monkeypatch.setattr(lifecycle_hooks, 'fire', lambda event, payload: hook_calls.append(payload['session_id']) or {'action': 'block'})
    blocked = data_erasure.erase_user(user['user_id'], mode='hard')
    assert blocked['status'] == 'error' and blocked['error'] == 'cleanup_incomplete'
    assert user_db.get_user(user['user_id']) is not None
    assert hook_calls == [dm.session_id]
    monkeypatch.setattr(lifecycle_hooks, 'fire', lambda event, payload: {'action': 'allow'})
    original = storage._sync_dir
    monkeypatch.setattr(storage, '_sync_dir', lambda root: (_ for _ in ()).throw(OSError('synthetic')))
    first = data_erasure.erase_user(user['user_id'], mode='hard')
    assert first['status'] == 'error' and first['error'] == 'cleanup_incomplete'
    assert user_db.get_user(user['user_id']) is not None
    with connect() as conn:
        assert conn.execute("SELECT 1 FROM discord_dm_attachment_journal WHERE attachment_id=? AND state='deleting'", (result['attachment_id'],)).fetchone()
    monkeypatch.setattr(storage, '_sync_dir', original)
    second = data_erasure.erase_user(user['user_id'], mode='hard')
    assert second['status'] == 'ok'
    with connect() as conn:
        assert conn.execute('SELECT 1 FROM discord_dm_attachment_journal WHERE attachment_id=?', (result['attachment_id'],)).fetchone() is None


def test_erase_user_workspace_failure_preserves_account_key_and_retries(isolated_runtime, monkeypatch, tmp_path):
    from core.identity import user_db
    from core.runtime import workspace_paths
    from core.runtime.db_core import get_runtime_state_value
    from core.services import account_data_controls as controls, connectors, data_erasure, keyring_store
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='erase-owner@example.test', name='A', password='password123')
    uid = user['user_id']
    keyring_store.get_user_key(uid)
    key_name = 'user_dek:' + uid
    before_key = get_runtime_state_value(key_name, '')
    workspace = tmp_path / 'workspaces' / 'private'
    workspace.mkdir(parents=True)
    (workspace / 'private.txt').write_text('private')
    monkeypatch.setattr(workspace_paths, 'workspace_dir', lambda user_id: workspace)
    monkeypatch.setattr(connectors, 'list_for_user', lambda user_id: [])
    for layer in ('sessions', 'senses', 'brain', 'identity'):
        monkeypatch.setitem(controls._DELETERS, layer, lambda uid: {'failed': 0})
    real_remove = data_erasure.shutil.rmtree
    monkeypatch.setattr(data_erasure.shutil, 'rmtree', lambda *args, **kwargs: (_ for _ in ()).throw(PermissionError('private path')))
    first = data_erasure.erase_user(uid, mode='hard')
    assert first['status'] == 'error' and first['error'] == 'cleanup_incomplete'
    assert user_db.get_user(uid) is not None
    assert get_runtime_state_value(key_name, '') == before_key
    assert (workspace / 'private.txt').exists()
    monkeypatch.setattr(data_erasure.shutil, 'rmtree', real_remove)
    second = data_erasure.erase_user(uid, mode='hard')
    assert second['status'] == 'ok'
    assert user_db.get_user(uid) is None
    assert not get_runtime_state_value(key_name, '')
    assert not workspace.exists()
