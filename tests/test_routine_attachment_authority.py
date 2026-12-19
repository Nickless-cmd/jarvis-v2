"""Routine attachment authority must originate in the durable run claim."""

import pytest


def test_claimed_routine_has_owned_session_and_live_principal(isolated_runtime, monkeypatch, tmp_path):
    from core.identity import user_db
    from core.runtime import db_routines
    from core.runtime.db_core import connect, set_runtime_state_value
    from core.services import keyring_store
    from core.services.agentic_execution import AgenticTurn
    from core.services.attachment_authorization import current_verified_principal
    from core.services.routine_runner import RoutineRunner
    from core.services.session_context_resolve import aktiv_session_id

    monkeypatch.setattr(keyring_store, 'get_user_key', lambda _owner: b'x' * 32)
    user = user_db.create_user(email='routine-proof@example.test', name='Routine', password='password123')
    uid = user['user_id']
    routine = db_routines.create_routine(
        owner_user_id=uid, access_scope='user_private', name='Routine', instruction=b'test',
        capability_scope='chat', trigger_kind='manual', trigger_config={}, permission_policy={},
        delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={},
    )
    run = db_routines.create_run(routine_id=routine['routine_id'], idempotency_key='test')
    set_runtime_state_value('attachment_scope_pilot', True)
    set_runtime_state_value('chat_crypto_v2_write_pilot', True)
    seen = []

    class Driver:
        def complete(self, _request):
            sid = aktiv_session_id()
            with connect() as conn:
                owner = conn.execute('SELECT owner_user_id FROM chat_sessions WHERE session_id=?', (sid,)).fetchone()
            seen.append((sid, owner[0] if owner else None, current_verified_principal()))
            from core.services.attachment_service import _db_store
            from core.tools.attachment_tools import _exec_read_attachment
            image = tmp_path / 'routine.txt'
            image.write_text('routine private data')
            _db_store(attachment_id='routine-file', session_id=sid, channel_type='upload',
                      filename='routine.txt', mime_type='text/plain', size_bytes=20,
                      local_path=str(image), source_url='')
            from core.services.routine_runner import _ejer_kontekst
            with _ejer_kontekst(uid, run_id=run['run_id']):
                assert _exec_read_attachment({'attachment_id': 'routine-file'})['status'] == 'ok'
            from core.services import routine_attachment_authority as authority
            with connect() as conn:
                live = conn.execute('SELECT lease_holder, lease_generation FROM routine_runs WHERE run_id=?', (run['run_id'],)).fetchone()
            forged = authority.bind(run['run_id'], live[0], live[1] + 1, sid)
            try:
                assert current_verified_principal() == ''
            finally:
                authority.reset(forged)
            with connect() as conn:
                conn.execute('UPDATE routine_runs SET lease_expires_at=? WHERE run_id=?', ('2000-01-01T00:00:00+00:00', run['run_id']))
            assert current_verified_principal() == ''
            with connect() as conn:
                conn.execute('UPDATE routine_runs SET lease_expires_at=? WHERE run_id=?', ('2099-01-01T00:00:00+00:00', run['run_id']))
            assert current_verified_principal() == uid
            from core.runtime.db import update_user_row
            update_user_row(uid, {'deleted_at': '2026-01-01T00:00:00Z'})
            assert current_verified_principal() == ''
            update_user_row(uid, {'deleted_at': None})
            assert current_verified_principal() == uid
            return AgenticTurn(text='done')

    RoutineRunner(driver=Driver()).run_once(run['run_id'])
    assert seen == [('routine-' + routine['routine_id'], uid, uid)]
    assert current_verified_principal() == ''
    from core.services import chat_crypto
    with connect() as conn:
        messages = [dict(r) for r in conn.execute('SELECT * FROM chat_messages WHERE session_id=? ORDER BY id', (seen[0][0],)).fetchall()]
        assert all(r['content'].startswith('enc:v2:') for r in messages)
        decrypted = chat_crypto.dekrypter_sessionsraekker(messages, seen[0][0], conn=conn)
    assert [(r['role'], r['content']) for r in decrypted] == [('user', 'test'), ('assistant', 'done')]


@pytest.mark.parametrize('stored_owner', ['', 'foreign-owner'])
def test_legacy_session_is_not_upgraded_or_granted_authority(isolated_runtime, monkeypatch, stored_owner):
    from core.identity import user_db
    from core.runtime import db_routines
    from core.runtime.db_core import connect, set_runtime_state_value
    from core.services import keyring_store
    from core.services.agentic_execution import AgenticTurn
    from core.services.attachment_authorization import current_verified_principal
    from core.services.routine_runner import RoutineRunner
    from core.services.routine_session import ensure_routine_session

    monkeypatch.setattr(keyring_store, 'get_user_key', lambda _owner: b'x' * 32)
    user = user_db.create_user(email='routine-legacy@example.test', name='Legacy', password='password123')
    uid = user['user_id']
    routine = db_routines.create_routine(
        owner_user_id=uid, access_scope='user_private', name='Legacy', instruction=b'test',
        capability_scope='chat', trigger_kind='manual', trigger_config={}, permission_policy={},
        delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={},
    )
    sid = ensure_routine_session(routine['routine_id'], title='Legacy')
    with connect() as conn:
        conn.execute('UPDATE chat_sessions SET owner_user_id=? WHERE session_id=?', (stored_owner, sid))
    run = db_routines.create_run(routine_id=routine['routine_id'], idempotency_key='test')
    set_runtime_state_value('attachment_scope_pilot', True)
    seen = []

    class Driver:
        def complete(self, _request):
            seen.append(current_verified_principal())
            return AgenticTurn(text='done')

    RoutineRunner(driver=Driver()).run_once(run['run_id'])
    with connect() as conn:
        owner = conn.execute('SELECT owner_user_id FROM chat_sessions WHERE session_id=?', (sid,)).fetchone()[0]
    assert owner == stored_owner
    assert seen == ['']
    with connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM chat_messages WHERE session_id=?', (sid,)).fetchone()[0] == 0


@pytest.mark.parametrize('change', ['owner', 'expired'])
def test_changed_session_owner_or_expired_lease_never_receives_transcript(isolated_runtime, monkeypatch, change):
    from core.identity import user_db
    from core.runtime import db_routines
    from core.runtime.db_core import connect, set_runtime_state_value
    from core.services import keyring_store
    from core.services.agentic_execution import AgenticTurn
    from core.services.routine_runner import RoutineRunner
    from core.services.routine_session import routine_session_id

    monkeypatch.setattr(keyring_store, 'get_user_key', lambda _owner: b'x' * 32)
    user = user_db.create_user(email='routine-change@example.test', name='Routine', password='password123')
    routine = db_routines.create_routine(
        owner_user_id=user['user_id'], access_scope='user_private', name='Routine', instruction=b'test',
        capability_scope='chat', trigger_kind='manual', trigger_config={}, permission_policy={},
        delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={},
    )
    run = db_routines.create_run(routine_id=routine['routine_id'], idempotency_key='test')
    sid = routine_session_id(routine['routine_id'])
    set_runtime_state_value('attachment_scope_pilot', True)

    class Driver:
        def complete(self, _request):
            with connect() as conn:
                if change == 'owner':
                    conn.execute('UPDATE chat_sessions SET owner_user_id=? WHERE session_id=?', ('foreign', sid))
                else:
                    conn.execute('UPDATE routine_runs SET lease_expires_at=? WHERE run_id=?',
                                 ('2000-01-01T00:00:00+00:00', run['run_id']))
            return AgenticTurn(text='private result')

    if change == 'expired':
        from core.services.routine_runner import StaleRoutineLease
        with pytest.raises(StaleRoutineLease):
            RoutineRunner(driver=Driver()).run_once(run['run_id'])
    else:
        RoutineRunner(driver=Driver()).run_once(run['run_id'])
    with connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM chat_messages WHERE session_id=?', (sid,)).fetchone()[0] == 0


@pytest.mark.parametrize("fail_delivery", [False, True])
def test_headless_uncached_keyring_preserves_complete_success(isolated_runtime, monkeypatch, fail_delivery):
    from core.identity import user_db
    from core.runtime import db_routines
    from core.runtime.db_core import connect
    from core.services import keyring_store

    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='headless-atomic@example.test', name='Headless', password='password123')
    routine = db_routines.create_routine(
        owner_user_id=user['user_id'], access_scope='user_private', name='Routine', instruction=b'test',
        capability_scope='chat', trigger_kind='manual', trigger_config={}, permission_policy={},
        delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={},
    )
    run = db_routines.create_run(routine_id=routine['routine_id'], idempotency_key='test')
    claim = db_routines.claim_run(run['run_id'], holder='worker', lease_seconds=90)
    # Model independent cache misses for each key lookup, as after TTL expiry.
    from core.runtime import db_core
    real_get_key = keyring_store.get_user_key
    def uncached_key(owner):
        db_core.clear_runtime_state_cache()
        return real_get_key(owner)
    monkeypatch.setattr(keyring_store, 'get_user_key', uncached_key)
    if fail_delivery:
        with connect() as conn:
            conn.execute("CREATE TRIGGER reject_delivery BEFORE INSERT ON routine_deliveries BEGIN SELECT RAISE(ABORT, 'forced failure'); END")
        with pytest.raises(Exception, match='forced failure'):
            db_routines.complete_run_success(run['run_id'], expected_generation=claim['lease_generation'],
                                             result=b'private', delivery_channel='desk')
    else:
        db_routines.complete_run_success(run['run_id'], expected_generation=claim['lease_generation'],
                                         result=b'private', delivery_channel='desk')
    with connect() as conn:
        status = conn.execute('SELECT status FROM routine_runs WHERE run_id=?', (run['run_id'],)).fetchone()[0]
        deliveries = conn.execute('SELECT COUNT(*) FROM routine_deliveries WHERE run_id=?', (run['run_id'],)).fetchone()[0]
        terminal = conn.execute("SELECT COUNT(*) FROM routine_run_events WHERE run_id=? AND kind='succeeded'", (run['run_id'],)).fetchone()[0]
    assert (status, deliveries, terminal) == (('running', 0, 0) if fail_delivery else ('succeeded', 1, 1))


def test_complete_success_rejects_owner_change_during_preparation(isolated_runtime, monkeypatch):
    from core.identity import user_db
    from core.runtime import db_routines
    from core.runtime.db_core import connect
    from core.services import keyring_store

    monkeypatch.setattr(keyring_store, 'get_user_key', lambda _owner: b'x' * 32)
    user = user_db.create_user(email='headless-owner-race@example.test', name='Headless', password='password123')
    routine = db_routines.create_routine(
        owner_user_id=user['user_id'], access_scope='user_private', name='Routine', instruction=b'test',
        capability_scope='chat', trigger_kind='manual', trigger_config={}, permission_policy={},
        delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={},
    )
    run = db_routines.create_run(routine_id=routine['routine_id'], idempotency_key='test')
    claim = db_routines.claim_run(run['run_id'], holder='worker', lease_seconds=90)
    original = db_routines.seal
    calls = []
    def change_owner(owner, payload):
        encrypted = original(owner, payload)
        calls.append(owner)
        if len(calls) == 1:
            with connect() as conn:
                conn.execute('UPDATE routine_runs SET owner_user_id=? WHERE run_id=?', ('changed-owner', run['run_id']))
        return encrypted
    monkeypatch.setattr(db_routines, 'seal', change_owner)
    with pytest.raises(ValueError, match='stale routine lease'):
        db_routines.complete_run_success(run['run_id'], expected_generation=claim['lease_generation'],
                                         result=b'private', delivery_channel='desk')
    with connect() as conn:
        row = conn.execute('SELECT status, result_enc FROM routine_runs WHERE run_id=?', (run['run_id'],)).fetchone()
        assert row[0] == 'running' and row[1] is None
        assert conn.execute('SELECT COUNT(*) FROM routine_deliveries WHERE run_id=?', (run['run_id'],)).fetchone()[0] == 0


def test_stale_success_does_not_resolve_key(isolated_runtime, monkeypatch):
    from core.identity import user_db
    from core.runtime import db_routines
    from core.services import keyring_store

    monkeypatch.setattr(keyring_store, 'get_user_key', lambda _owner: b'x' * 32)
    user = user_db.create_user(email='stale-completion@example.test', name='Stale', password='password123')
    routine = db_routines.create_routine(
        owner_user_id=user['user_id'], access_scope='user_private', name='Routine', instruction=b'test',
        capability_scope='chat', trigger_kind='manual', trigger_config={}, permission_policy={},
        delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={},
    )
    run = db_routines.create_run(routine_id=routine['routine_id'], idempotency_key='test')
    claim = db_routines.claim_run(run['run_id'], holder='worker', lease_seconds=90)
    def forbidden(_uid):
        raise AssertionError('stale completion resolved key')
    monkeypatch.setattr(keyring_store, 'get_user_key', forbidden)
    with pytest.raises(ValueError, match='stale routine lease'):
        db_routines.complete_run_success(run['run_id'], expected_generation=claim['lease_generation'] + 1,
                                         result=b'private', delivery_channel='desk')


def test_expired_run_lease_cannot_complete(isolated_runtime, monkeypatch):
    from core.identity import user_db
    from core.runtime import db_routines
    from core.runtime.db_core import connect
    from core.services import keyring_store

    monkeypatch.setattr(keyring_store, 'get_user_key', lambda _owner: b'x' * 32)
    user = user_db.create_user(email='expired-run@example.test', name='Expired', password='password123')
    routine = db_routines.create_routine(
        owner_user_id=user['user_id'], access_scope='user_private', name='Routine', instruction=b'test',
        capability_scope='chat', trigger_kind='manual', trigger_config={}, permission_policy={},
        delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={},
    )
    run = db_routines.create_run(routine_id=routine['routine_id'], idempotency_key='test')
    claim = db_routines.claim_run(run['run_id'], holder='worker', lease_seconds=90)
    with connect() as conn:
        conn.execute('UPDATE routine_runs SET lease_expires_at=? WHERE run_id=?',
                     ('2000-01-01T00:00:00+00:00', run['run_id']))
    with pytest.raises(ValueError, match='stale routine lease'):
        db_routines.complete_run_success(run['run_id'], expected_generation=claim['lease_generation'],
                                         result=b'private', delivery_channel='desk')
    with connect() as conn:
        assert conn.execute('SELECT status FROM routine_runs WHERE run_id=?', (run['run_id'],)).fetchone()[0] == 'running'


def test_shared_message_writer_uses_callers_transaction(isolated_runtime):
    from core.runtime.db_core import connect
    from core.services import chat_message_write, chat_sessions

    assert hasattr(chat_message_write, 'insert_prepared_legacy_row')
    sid = chat_sessions.create_chat_session(title='Transaction test')['id']
    with connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        chat_message_write.insert_prepared_legacy_row(conn, message_id='transaction-message', session_id=sid,
            role='assistant', content='prepared', user_id='', workspace_name='', reasoning_content='',
            content_json=None, created_at='2026-01-01T00:00:00+00:00', encrypted=0, run_id='')
        conn.rollback()
    with connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM chat_messages WHERE session_id=?', (sid,)).fetchone()[0] == 0


@pytest.mark.parametrize('role', ['owner', 'member'])
@pytest.mark.parametrize('mode', ['legacy', 'shadow', 'ledger'])
def test_fenced_routine_transcript_survives_all_storage_modes(isolated_runtime, monkeypatch, mode, role):
    from core.identity import user_db, users
    from core.runtime import db_routines, db_session_ledger
    from core.runtime.db_core import connect, set_runtime_state_value
    from core.services import chat_crypto, keyring_store
    from core.services.agentic_execution import AgenticTurn
    from core.services.routine_runner import RoutineRunner
    from core.services.routine_session import routine_session_id

    monkeypatch.setattr(users, 'load_users', lambda: [])
    monkeypatch.setattr(keyring_store, 'get_user_key', lambda _owner: b'x' * 32)
    user = user_db.create_user(email='routine-mode@example.test', name='Member', password='password123', role=role)
    routine = db_routines.create_routine(
        owner_user_id=user['user_id'], access_scope='user_private', name='Routine', instruction=b'test',
        capability_scope='chat', trigger_kind='manual', trigger_config={}, permission_policy={},
        delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={},
    )
    run = db_routines.create_run(routine_id=routine['routine_id'], idempotency_key='test')
    sid = routine_session_id(routine['routine_id'])
    set_runtime_state_value('attachment_scope_pilot', True)
    set_runtime_state_value('chat_crypto_v2_write_pilot', True)
    class Driver:
        def complete(self, _request):
            if mode != 'legacy':
                assert db_session_ledger.advance_storage_mode(sid, to='shadow')
            if mode == 'ledger':
                assert db_session_ledger.advance_storage_mode(sid, to='ledger')
            return AgenticTurn(text='done')
    result = RoutineRunner(driver=Driver()).run_once(run['run_id'])
    assert result.status == 'succeeded'
    with connect() as conn:
        rows = [dict(r) for r in conn.execute('SELECT * FROM chat_messages WHERE session_id=? ORDER BY id', (sid,)).fetchall()]
        assert len(rows) == 2
        if role == 'member':
            assert all(r['content'].startswith('enc:v2:') for r in rows)
        else:
            assert [r['content'] for r in rows] == ['test', 'done']
        decrypted = chat_crypto.dekrypter_sessionsraekker(rows, sid, conn=conn)
        assert [(r['role'], r['content']) for r in decrypted] == [('user', 'test'), ('assistant', 'done')]
        count = conn.execute('SELECT COUNT(*) FROM session_events WHERE session_id=?', (sid,)).fetchone()[0]
    assert count == (0 if mode == 'legacy' else 2)


@pytest.mark.parametrize('race', ['session_owner', 'session_lease', 'second_insert', 'foreign_collision', 'ledger_collision', 'account_stamp', 'deleted_account', 'workspace_change'])
def test_fenced_routine_transcript_rejects_races_without_partial_rows(isolated_runtime, monkeypatch, caplog, race):
    from core.identity import user_db, users
    from core.runtime import db_routines
    from core.runtime.db_core import connect, set_runtime_state_value
    from core.services import keyring_store, routine_transcript_write
    from core.services.agentic_execution import AgenticTurn
    from core.services.routine_runner import RoutineRunner
    from core.services.routine_session import routine_session_id

    monkeypatch.setattr(users, 'load_users', lambda: [])
    monkeypatch.setattr(keyring_store, 'get_user_key', lambda _owner: b'x' * 32)
    user = user_db.create_user(email='routine-race@example.test', name='Member', password='password123')
    routine = db_routines.create_routine(
        owner_user_id=user['user_id'], access_scope='user_private', name='Routine', instruction=b'test',
        capability_scope='chat', trigger_kind='manual', trigger_config={}, permission_policy={},
        delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={},
    )
    run = db_routines.create_run(routine_id=routine['routine_id'], idempotency_key='test')
    sid = routine_session_id(routine['routine_id'])
    set_runtime_state_value('attachment_scope_pilot', True)
    set_runtime_state_value('chat_crypto_v2_write_pilot', True)
    original = routine_transcript_write.prepare
    def race_after_preparation(*args):
        job = original(*args)
        with connect() as conn:
            if race == 'session_owner':
                conn.execute('UPDATE chat_sessions SET owner_user_id=? WHERE session_id=?', ('foreign', sid))
            elif race == 'session_lease':
                conn.execute('UPDATE session_write_leases SET expires_at=? WHERE session_id=?',
                             ('2000-01-01T00:00:00+00:00', sid))
            elif race == 'second_insert':
                conn.execute("CREATE TRIGGER reject_assistant BEFORE INSERT ON chat_messages WHEN NEW.role='assistant' BEGIN SELECT RAISE(ABORT, 'private-sentinel-9827'); END")
            elif race == 'account_stamp':
                conn.execute('UPDATE users SET discord_id_enc=? WHERE user_id=?', (b'changed', user['user_id']))
            elif race == 'deleted_account':
                conn.execute('UPDATE users SET deleted_at=? WHERE user_id=?', ('2026-01-01', user['user_id']))
            elif race == 'workspace_change':
                conn.execute('UPDATE users SET workspace=? WHERE user_id=?', ('foreign-workspace', user['user_id']))
            elif race == 'foreign_collision':
                conn.execute("INSERT INTO chat_messages (message_id, session_id, role, content, created_at) VALUES (?, ?, ?, ?, ?)",
                             (job.events[0]['event_id'], 'foreign-session', 'user', 'foreign', '2026-01-01'))
            else:
                conn.execute("INSERT INTO session_events (session_id, seq, event_id, kind, payload_json, created_at) VALUES (?,1,?,'message','{}','2026-01-01')",
                             (sid, job.events[0]['event_id']))
        return job
    monkeypatch.setattr(routine_transcript_write, 'prepare', race_after_preparation)
    class Driver:
        def complete(self, _request):
            return AgenticTurn(text='private result')
    result = RoutineRunner(driver=Driver()).run_once(run['run_id'])
    assert result.status == 'succeeded'
    with connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM chat_messages WHERE session_id=?', (sid,)).fetchone()[0] == 0
        assert conn.execute('SELECT status FROM routine_runs WHERE run_id=?', (run['run_id'],)).fetchone()[0] == 'succeeded'

    assert 'private-sentinel-9827' not in caplog.text


@pytest.mark.parametrize('mode', ['legacy', 'shadow', 'ledger'])
def test_failed_success_commit_rolls_back_whole_routine_transcript(isolated_runtime, monkeypatch, mode):
    from core.identity import user_db, users
    from core.runtime import db_routines, db_session_ledger
    from core.runtime.db_core import connect, set_runtime_state_value
    from core.services import keyring_store
    from core.services.agentic_execution import AgenticTurn
    from core.services.routine_runner import RoutineRunner
    from core.services.routine_session import routine_session_id

    monkeypatch.setattr(users, 'load_users', lambda: [])
    monkeypatch.setattr(keyring_store, 'get_user_key', lambda _owner: b'x' * 32)
    user = user_db.create_user(email='routine-rollback@example.test', name='Member', password='password123')
    routine = db_routines.create_routine(
        owner_user_id=user['user_id'], access_scope='user_private', name='Routine', instruction=b'test',
        capability_scope='chat', trigger_kind='manual', trigger_config={}, permission_policy={},
        delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={},
    )
    run = db_routines.create_run(routine_id=routine['routine_id'], idempotency_key='test')
    sid = routine_session_id(routine['routine_id'])
    set_runtime_state_value('attachment_scope_pilot', True)
    set_runtime_state_value('chat_crypto_v2_write_pilot', True)
    class Driver:
        def complete(self, _request):
            if mode != 'legacy':
                db_session_ledger.advance_storage_mode(sid, to='shadow')
            if mode == 'ledger':
                db_session_ledger.advance_storage_mode(sid, to='ledger')
            with connect() as conn:
                conn.execute("CREATE TRIGGER reject_delivery AFTER INSERT ON routine_deliveries BEGIN SELECT RAISE(ABORT, 'delivery failure'); END")
            return AgenticTurn(text='private result')
    with pytest.raises(Exception, match='delivery failure'):
        RoutineRunner(driver=Driver()).run_once(run['run_id'])
    with connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM chat_messages WHERE session_id=?', (sid,)).fetchone()[0] == 0
        assert conn.execute('SELECT COUNT(*) FROM session_events WHERE session_id=?', (sid,)).fetchone()[0] == 0
        assert conn.execute('SELECT status FROM routine_runs WHERE run_id=?', (run['run_id'],)).fetchone()[0] == 'running'
        assert conn.execute('SELECT COUNT(*) FROM session_write_leases WHERE session_id=?', (sid,)).fetchone()[0] == 0


def test_fenced_routine_finish_failure_preserves_success_result(isolated_runtime, monkeypatch):
    from core.identity import user_db, users
    from core.runtime import db_routines
    from core.runtime.db_core import connect, set_runtime_state_value
    from core.services import keyring_store, routine_transcript_write
    from core.services.agentic_execution import AgenticTurn
    from core.services.routine_runner import RoutineRunner

    monkeypatch.setattr(users, 'load_users', lambda: [])
    monkeypatch.setattr(keyring_store, 'get_user_key', lambda _owner: b'x' * 32)
    user = user_db.create_user(email='routine-finish@example.test', name='Member', password='password123')
    routine = db_routines.create_routine(
        owner_user_id=user['user_id'], access_scope='user_private', name='Routine', instruction=b'test',
        capability_scope='chat', trigger_kind='manual', trigger_config={}, permission_policy={},
        delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={},
    )
    run = db_routines.create_run(routine_id=routine['routine_id'], idempotency_key='test')
    set_runtime_state_value('attachment_scope_pilot', True)
    set_runtime_state_value('chat_crypto_v2_write_pilot', True)
    def fail(_self):
        raise RuntimeError('private exception')
    monkeypatch.setattr(routine_transcript_write.PreparedRoutineTranscript, 'finish', fail)
    class Driver:
        def complete(self, _request):
            return AgenticTurn(text='done')
    result = RoutineRunner(driver=Driver()).run_once(run['run_id'])
    assert result.status == 'succeeded'
    with connect() as conn:
        assert conn.execute('SELECT status FROM routine_runs WHERE run_id=?', (run['run_id'],)).fetchone()[0] == 'succeeded'


def test_routine_owner_context_restores_parent_run_after_exception(isolated_runtime):
    from core.identity import user_db
    from core.services import run_autonomy_context
    from core.services.routine_runner import _ejer_kontekst

    user = user_db.create_user(email='routine-context@example.test', name='Context', password='password123')
    with run_autonomy_context.run_identity_scope('parent-run', 'interactive'):
        with pytest.raises(RuntimeError, match='controlled'):
            with _ejer_kontekst(user['user_id'], run_id='child-run'):
                assert run_autonomy_context.current_run_id() == 'child-run'
                raise RuntimeError('controlled')
        assert run_autonomy_context.current_run_id() == 'parent-run'


@pytest.mark.parametrize('mode', ['legacy', 'shadow', 'ledger'])
def test_headless_uncached_routine_transcript_roundtrip(isolated_runtime, monkeypatch, mode):
    from core.identity import user_db, users
    from core.runtime import db_core, db_routines, db_session_ledger
    from core.runtime.db_core import connect, set_runtime_state_value
    from core.services import chat_crypto, keyring_store
    from core.services.agentic_execution import AgenticTurn
    from core.services.routine_runner import RoutineRunner
    from core.services.routine_session import routine_session_id

    monkeypatch.setattr(users, 'load_users', lambda: [])
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='routine-headless@example.test', name='Member', password='password123')
    routine = db_routines.create_routine(
        owner_user_id=user['user_id'], access_scope='user_private', name='Routine', instruction=b'test',
        capability_scope='chat', trigger_kind='manual', trigger_config={}, permission_policy={},
        delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={},
    )
    run = db_routines.create_run(routine_id=routine['routine_id'], idempotency_key='test')
    sid = routine_session_id(routine['routine_id'])
    set_runtime_state_value('attachment_scope_pilot', True)
    set_runtime_state_value('chat_crypto_v2_write_pilot', True)
    actual_key = keyring_store.get_user_key
    def uncached(owner):
        db_core.clear_runtime_state_cache()
        return actual_key(owner)
    monkeypatch.setattr(keyring_store, 'get_user_key', uncached)
    class Driver:
        def complete(self, _request):
            if mode != 'legacy':
                db_session_ledger.advance_storage_mode(sid, to='shadow')
            if mode == 'ledger':
                db_session_ledger.advance_storage_mode(sid, to='ledger')
            return AgenticTurn(text='done')
    result = RoutineRunner(driver=Driver()).run_once(run['run_id'])
    assert result.status == 'succeeded'
    with connect() as conn:
        raw = [dict(r) for r in conn.execute('SELECT * FROM chat_messages WHERE session_id=? ORDER BY id', (sid,)).fetchall()]
        assert len(raw) == 2
        rows = chat_crypto.dekrypter_sessionsraekker(raw, sid, conn=conn)
    assert [r['content'] for r in rows] == ['test', 'done']


@pytest.mark.parametrize('mode', ['legacy', 'shadow', 'ledger'])
def test_fenced_routine_changes_session_version_for_scoped_poll(isolated_runtime, monkeypatch, mode):
    from core.identity import user_db, users
    from core.runtime import db_routines, db_session_ledger
    from core.runtime.db_core import set_runtime_state_value
    from core.services import keyring_store
    from core.services.agentic_execution import AgenticTurn
    from core.services.chat_sessions import session_version
    from core.services.routine_runner import RoutineRunner
    from core.services.routine_session import routine_session_id

    monkeypatch.setattr(users, 'load_users', lambda: [])
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='routine-poll@example.test', name='Member', password='password123')
    routine = db_routines.create_routine(
        owner_user_id=user['user_id'], access_scope='user_private', name='Routine', instruction=b'test',
        capability_scope='chat', trigger_kind='manual', trigger_config={}, permission_policy={},
        delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={},
    )
    run = db_routines.create_run(routine_id=routine['routine_id'], idempotency_key='test')
    sid = routine_session_id(routine['routine_id'])
    set_runtime_state_value('attachment_scope_pilot', True)
    set_runtime_state_value('chat_crypto_v2_write_pilot', True)
    versions = []
    class Driver:
        def complete(self, _request):
            if mode != 'legacy':
                assert db_session_ledger.advance_storage_mode(sid, to='shadow')
            if mode == 'ledger':
                assert db_session_ledger.advance_storage_mode(sid, to='ledger')
            versions.append(session_version(sid))
            return AgenticTurn(text='done')
    assert RoutineRunner(driver=Driver()).run_once(run['run_id']).status == 'succeeded'
    assert versions[0] is not None
    assert session_version(sid) != versions[0]


@pytest.mark.parametrize('role', ['owner', 'member'])
@pytest.mark.parametrize('mode', ['legacy', 'ledger'])
def test_scoped_routine_poll_http_owner_revoke_and_owner_change(isolated_runtime, monkeypatch, role, mode):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes.chat_run_streams import router
    from core.identity import user_db, users
    from core.runtime import db_routines
    from core.runtime.db_core import connect, set_runtime_state_value
    from core.runtime.jarvisx_auth import issue_token, verify_token
    from core.services import keyring_store
    from core.services.agentic_execution import AgenticTurn
    from core.services.routine_runner import RoutineRunner
    from core.services.routine_session import routine_session_id
    monkeypatch.setattr(users, 'load_users', lambda: [])
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    a = user_db.create_user(email='poll-a@example.test', name='A', password='password123', role=role)
    b = user_db.create_user(email='poll-b@example.test', name='B', password='password123')
    routine = db_routines.create_routine(owner_user_id=a['user_id'], access_scope='user_private', name='Routine', instruction=b'private instruction', capability_scope='chat', trigger_kind='manual', trigger_config={}, permission_policy={}, delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={})
    run = db_routines.create_run(routine_id=routine['routine_id'], idempotency_key='test')
    sid = routine_session_id(routine['routine_id'])
    set_runtime_state_value('attachment_scope_pilot', True)
    set_runtime_state_value('chat_crypto_v2_write_pilot', True)
    class Driver:
        def complete(self, _request):
            if mode == 'ledger':
                from core.runtime import db_session_ledger
                assert db_session_ledger.advance_storage_mode(sid, to='shadow')
                assert db_session_ledger.advance_storage_mode(sid, to='ledger')
            return AgenticTurn(text='visible result')
    assert RoutineRunner(driver=Driver()).run_once(run['run_id']).status == 'succeeded'
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(router)
    client = TestClient(app)
    from core.services.canonical_token_authority import active_generation
    token_a = issue_token(user_id=a['user_id'], role=role, canonical_generation=active_generation(a['user_id']))['token']
    token_b = issue_token(user_id=b['user_id'], role='member', canonical_generation=active_generation(b['user_id']))['token']
    path = f'/chat/sessions/{sid}/routine-updates'
    unstamped = issue_token(user_id=a['user_id'], role=role)['token']
    assert client.get(path, headers={'Authorization': f'Bearer {unstamped}'}).status_code == 403
    response = client.get(path, headers={'Authorization': f'Bearer {token_a}'})
    assert response.status_code == 200
    assert response.json()['mode'] == 'scoped'
    assert [m['content'] for m in response.json()['messages']] == ['visible result']
    assert 'private instruction' not in response.text
    set_runtime_state_value('attachment_scope_pilot', False)
    legacy = client.get(path, headers={'Authorization': f'Bearer {token_a}'})
    assert legacy.status_code == 200 and legacy.json()['mode'] == 'legacy'
    assert [m['content'] for m in legacy.json()['messages']] == ['visible result']
    assert 'private instruction' not in legacy.text
    set_runtime_state_value('attachment_scope_pilot', True)
    assert client.get(path, headers={'Authorization': f'Bearer {token_b}'}).status_code == 403
    with connect() as conn:
        conn.execute("UPDATE chat_sessions SET kind='code' WHERE session_id=?", (sid,))
        conn.commit()
    assert client.get(path, headers={'Authorization': f'Bearer {token_a}'}).status_code == 403
    with connect() as conn:
        conn.execute("UPDATE chat_sessions SET kind='chat' WHERE session_id=?", (sid,))
        conn.execute('UPDATE chat_sessions SET owner_user_id=? WHERE session_id=?', (b['user_id'], sid))
        conn.commit()
    assert client.get(path, headers={'Authorization': f'Bearer {token_a}'}).status_code == 403
    assert client.get(path, headers={'Authorization': f'Bearer {token_b}'}).status_code == 403
    with connect() as conn:
        conn.execute('UPDATE chat_sessions SET owner_user_id=? WHERE session_id=?', (a['user_id'], sid))
        conn.commit()
    set_runtime_state_value('revoked_api_tokens', [verify_token(token_a)['jti']])
    assert client.get(path, headers={'Authorization': f'Bearer {token_a}'}).status_code in (401, 403)


def test_scoped_routine_poll_flag_off_does_not_change_legacy_session(isolated_runtime):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.routes.chat_run_streams import router
    app = FastAPI()
    app.include_router(router)
    response = TestClient(app).get('/chat/sessions/routine-legacy/routine-updates')
    assert response.status_code == 403


def test_scoped_poll_does_not_expose_unclassified_model_result_or_raw_widget(isolated_runtime, monkeypatch):
    from core.identity import user_db, users
    from core.runtime import db_routines
    from core.runtime.db_core import set_runtime_state_value
    from core.services import keyring_store
    from core.services.agentic_execution import AgenticTurn
    from core.services.routine_runner import RoutineRunner
    from core.services.routine_session import routine_session_id
    from core.services.routine_update_poll import read_updates
    monkeypatch.setattr(users, 'load_users', lambda: [])
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='poll-projection@example.test', name='A', password='password123')
    routine = db_routines.create_routine(owner_user_id=user['user_id'], access_scope='user_private', name='Routine', instruction=b'test', capability_scope='chat', trigger_kind='manual', trigger_config={}, permission_policy={}, delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={})
    run = db_routines.create_run(routine_id=routine['routine_id'], idempotency_key='test')
    sid = routine_session_id(routine['routine_id'])
    set_runtime_state_value('attachment_scope_pilot', True)
    set_runtime_state_value('chat_crypto_v2_write_pilot', True)
    class Driver:
        def complete(self, _request): return AgenticTurn(text='secret-tool-result\n```jarvis-ui\n{broken\n```')
    assert RoutineRunner(driver=Driver()).run_once(run['run_id']).status == 'succeeded'
    set_runtime_state_value('tool_client_projection_pilot', True)
    output = str(read_updates(sid, user['user_id']))
    assert 'secret-tool-result' not in output
    assert 'jarvis-ui' not in output


@pytest.mark.parametrize('race', ['owner', 'token', 'workspace', 'role', 'discord', 'pilot', 'pilot_on'])
def test_scoped_poll_rechecks_authority_after_snapshot(isolated_runtime, monkeypatch, race):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes.chat_run_streams import router
    from core.identity import user_db, users
    from core.runtime import db_routines
    from core.runtime.db_core import connect, set_runtime_state_value
    from core.runtime.jarvisx_auth import issue_token, verify_token
    from core.services import keyring_store, routine_update_poll
    from core.services.agentic_execution import AgenticTurn
    from core.services.routine_runner import RoutineRunner
    from core.services.routine_session import routine_session_id
    monkeypatch.setattr(users, 'load_users', lambda: [])
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='poll-race@example.test', name='A', password='password123')
    routine = db_routines.create_routine(owner_user_id=user['user_id'], access_scope='user_private', name='Routine', instruction=b'test', capability_scope='chat', trigger_kind='manual', trigger_config={}, permission_policy={}, delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={})
    run = db_routines.create_run(routine_id=routine['routine_id'], idempotency_key='test')
    sid = routine_session_id(routine['routine_id'])
    set_runtime_state_value('attachment_scope_pilot', True)
    set_runtime_state_value('chat_crypto_v2_write_pilot', True)
    class Driver:
        def complete(self, _request): return AgenticTurn(text='not-after-revoke')
    assert RoutineRunner(driver=Driver()).run_once(run['run_id']).status == 'succeeded'
    from core.services.canonical_token_authority import active_generation
    token = issue_token(user_id=user['user_id'], role='member', canonical_generation=active_generation(user['user_id']))['token']
    if race == 'pilot_on':
        set_runtime_state_value('attachment_scope_pilot', False)
    original = routine_update_poll.read_updates
    def changed(*args):
        output = original(*args)
        if race == 'owner':
            with connect() as conn:
                conn.execute("UPDATE chat_sessions SET owner_user_id='other' WHERE session_id=?", (sid,))
                conn.commit()
        elif race == 'token':
            set_runtime_state_value('revoked_api_tokens', [verify_token(token)['jti']])
        elif race in ('pilot', 'pilot_on'):
            set_runtime_state_value('attachment_scope_pilot', race == 'pilot_on')
        else:
            with connect() as conn:
                if race == 'workspace':
                    conn.execute("UPDATE users SET workspace='other' WHERE user_id=?", (user['user_id'],))
                elif race == 'discord':
                    conn.execute('UPDATE users SET discord_id_enc=? WHERE user_id=?', (user_db._enc(user['user_id'], 'changed'), user['user_id']))
                else:
                    conn.execute("UPDATE users SET role='partner' WHERE user_id=?", (user['user_id'],))
                conn.commit()
        return output
    monkeypatch.setattr(routine_update_poll, 'read_updates', changed)
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(router)
    response = TestClient(app).get(f'/chat/sessions/{sid}/routine-updates', headers={'Authorization': f'Bearer {token}'})
    assert response.status_code == 403
    assert 'not-after-revoke' not in response.text


def test_scoped_poll_reads_proven_legacy_member_key_without_opening_foreign_alias(isolated_runtime, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes.chat_run_streams import router
    from core.identity import user_db, users
    from core.runtime import db_routines, db_users
    from core.runtime.db_core import set_runtime_state_value
    from core.runtime.jarvisx_auth import issue_token
    from core.services import keyring_store, routine_update_poll
    from core.services.agentic_execution import AgenticTurn
    from core.services.routine_runner import RoutineRunner
    from core.services.routine_session import routine_session_id
    from core.services.routine_update_poll import read_updates
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='poll-v1@example.test', name='A', password='password123')
    alias = 'discord-verified-legacy'
    db_users.update_user_row(user['user_id'], {'discord_id_enc': user_db._enc(user['user_id'], alias)})
    users.add_user(discord_id=alias, name='A', workspace=user['workspace'], role='member')
    routine = db_routines.create_routine(owner_user_id=user['user_id'], access_scope='user_private', name='Routine', instruction=b'test', capability_scope='chat', trigger_kind='manual', trigger_config={}, permission_policy={}, delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={})
    run = db_routines.create_run(routine_id=routine['routine_id'], idempotency_key='test')
    sid = routine_session_id(routine['routine_id'])
    set_runtime_state_value('attachment_scope_pilot', True)
    class Driver:
        def complete(self, _request): return AgenticTurn(text='verified-v1-result')
    assert RoutineRunner(driver=Driver()).run_once(run['run_id']).status == 'succeeded'
    messages, _, _, _, _ = read_updates(sid, user['user_id'])
    assert [m['content'] for m in messages] == ['verified-v1-result']
    class UnavailableOSKeyring:
        def get_password(self, *args):
            raise AssertionError('OS keyring must not be accessed')
        def set_password(self, *args):
            raise AssertionError('OS keyring must not be modified')
    monkeypatch.setattr(keyring_store, '_keyring', lambda: UnavailableOSKeyring())
    messages, _, _, _, _ = read_updates(sid, user['user_id'])
    assert messages == []
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    from core.runtime.db_core import connect
    with connect() as conn:
        legacy_row = conn.execute('SELECT value_json FROM runtime_state_kv WHERE key=?', (keyring_store._DEK_DB_PREFIX + alias,)).fetchone()
        conn.execute('DELETE FROM runtime_state_kv WHERE key=?', (keyring_store._DEK_DB_PREFIX + alias,))
        conn.commit()
    messages, _, _, _, _ = read_updates(sid, user['user_id'])
    assert messages == []
    with connect() as conn:
        assert conn.execute('SELECT 1 FROM runtime_state_kv WHERE key=?', (keyring_store._DEK_DB_PREFIX + alias,)).fetchone() is None
        conn.execute('INSERT INTO runtime_state_kv (key, value_json, updated_at) VALUES (?, ?, ?)', (keyring_store._DEK_DB_PREFIX + alias, legacy_row[0], 'now'))
        conn.commit()
    original = routine_update_poll.read_updates
    registry_path = users._users_file()
    original_registry = registry_path.read_text()
    def removed_alias(*args):
        output = original(*args)
        registry_path.write_text('{"users": []}')
        return output
    monkeypatch.setattr(routine_update_poll, 'read_updates', removed_alias)
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(router)
    from core.services.canonical_token_authority import active_generation
    token = issue_token(user_id=user['user_id'], role='member', canonical_generation=active_generation(user['user_id']))['token']
    response = TestClient(app).get(f'/chat/sessions/{sid}/routine-updates', headers={'Authorization': f'Bearer {token}'})
    assert response.status_code == 403
    assert 'verified-v1-result' not in response.text
    monkeypatch.setattr(routine_update_poll, 'read_updates', original)
    registry_path.write_text(original_registry)
    import json
    registry = json.loads(registry_path.read_text())
    registry['users'].append({'discord_id': alias, 'workspace': 'other'})
    registry_path.write_text(json.dumps(registry))
    assert read_updates(sid, user['user_id'])[0] == []
    registry['users'].pop()
    registry_path.write_text(json.dumps(registry))
    duplicate = user_db.create_user(email='poll-v1-duplicate@example.test', name='B', password='password123')
    db_users.update_user_row(duplicate['user_id'], {'discord_id_enc': user_db._enc(duplicate['user_id'], alias)})
    messages, _, _, _, _ = read_updates(sid, user['user_id'])
    assert messages == []
    db_users.update_user_row(duplicate['user_id'], {'discord_id_enc': b'corrupt-ciphertext'})
    messages, _, _, _, _ = read_updates(sid, user['user_id'])
    assert messages == []
    db_users.update_user_row(duplicate['user_id'], {'discord_id_enc': b''})
    from core.runtime.db_core import connect
    with connect() as conn:
        conn.execute("INSERT INTO users (user_id, email_hash, email_enc, name, workspace, created_at, updated_at, discord_id_enc) VALUES ('missing-key', 'missing-key-hash', x'', 'x', 'x', 'now', 'now', x'010203')")
        conn.commit()
    messages, _, _, _, _ = read_updates(sid, user['user_id'])
    assert messages == []
    with connect() as conn:
        assert conn.execute("SELECT 1 FROM runtime_state_kv WHERE key=?", (keyring_store._DEK_DB_PREFIX + 'missing-key',)).fetchone() is None
        conn.execute("DELETE FROM users WHERE user_id='missing-key'")
        conn.commit()
    with connect() as conn:
        conn.executemany("INSERT INTO users (user_id, email_hash, email_enc, name, workspace, created_at, updated_at) VALUES (?, ?, x'', 'x', 'x', 'now', 'now')",
                         [(f'extra-{i}', f'extra-hash-{i}') for i in range(128)])
        conn.commit()
    messages, _, _, _, _ = read_updates(sid, user['user_id'])
    assert messages == []
    with connect() as conn:
        conn.execute("DELETE FROM users WHERE user_id LIKE 'extra-%'")
        conn.commit()
    db_users.update_user_row(user['user_id'], {'discord_id_enc': user_db._enc(user['user_id'], 'foreign-alias')})
    messages, _, _, _, _ = read_updates(sid, user['user_id'])
    assert messages == []


def test_scoped_poll_v2_missing_key_never_creates_new_key(isolated_runtime, monkeypatch):
    from core.identity import user_db, users
    from core.runtime import db_routines
    from core.runtime.db_core import connect, set_runtime_state_value
    from core.services import keyring_store
    from core.services.agentic_execution import AgenticTurn
    from core.services.routine_runner import RoutineRunner
    from core.services.routine_session import routine_session_id
    from core.services.routine_update_poll import read_updates
    monkeypatch.setattr(users, 'load_users', lambda: [])
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='v2-poll-missing@example.test', name='A', password='password123')
    routine = db_routines.create_routine(owner_user_id=user['user_id'], access_scope='user_private', name='Routine', instruction=b'test', capability_scope='chat', trigger_kind='manual', trigger_config={}, permission_policy={}, delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={})
    run = db_routines.create_run(routine_id=routine['routine_id'], idempotency_key='test')
    sid = routine_session_id(routine['routine_id'])
    set_runtime_state_value('attachment_scope_pilot', True)
    set_runtime_state_value('chat_crypto_v2_write_pilot', True)
    class Driver:
        def complete(self, _request): return AgenticTurn(text='v2-poll-result')
    assert RoutineRunner(driver=Driver()).run_once(run['run_id']).status == 'succeeded'
    assert [m['content'] for m in read_updates(sid, user['user_id'])[0]] == ['v2-poll-result']
    db_key = keyring_store._DEK_DB_PREFIX + user['user_id']
    with connect() as conn:
        conn.execute('DELETE FROM runtime_state_kv WHERE key=?', (db_key,))
        conn.commit()
    assert read_updates(sid, user['user_id'])[0] == []
    with connect() as conn:
        assert conn.execute('SELECT 1 FROM runtime_state_kv WHERE key=?', (db_key,)).fetchone() is None
    class LockedKeyring:
        def get_password(self, *args): raise AssertionError('must not access OS keyring')
        def set_password(self, *args): raise AssertionError('must not write OS keyring')
    monkeypatch.setattr(keyring_store, '_keyring', lambda: LockedKeyring())
    assert read_updates(sid, user['user_id'])[0] == []


@pytest.mark.parametrize('changed_table', ['users', 'chat_sessions'])
def test_routine_poll_rejects_recreated_scope_after_last_bearer_check(isolated_runtime, monkeypatch, changed_table):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes.chat_run_streams import router
    from core.identity import user_db, users
    from core.runtime import db_routines
    from core.runtime.db_core import connect, set_runtime_state_value
    from core.runtime.jarvisx_auth import issue_token
    from core.services import keyring_store, routine_update_poll
    from core.services.agentic_execution import AgenticTurn
    from core.services.canonical_token_authority import active_generation
    from core.services.routine_runner import RoutineRunner
    from core.services.routine_session import routine_session_id
    monkeypatch.setattr(users, 'load_users', lambda: [])
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='poll-generation@example.test', name='A', password='pw')
    uid = user['user_id']
    routine = db_routines.create_routine(owner_user_id=uid, access_scope='user_private', name='Routine', instruction=b'test', capability_scope='chat', trigger_kind='manual', trigger_config={}, permission_policy={}, delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={})
    run = db_routines.create_run(routine_id=routine['routine_id'], idempotency_key='test')
    sid = routine_session_id(routine['routine_id'])
    set_runtime_state_value('attachment_scope_pilot', True)
    set_runtime_state_value('chat_crypto_v2_write_pilot', True)
    class Driver:
        def complete(self, _request): return AgenticTurn(text='not-after-recreation')
    assert RoutineRunner(driver=Driver()).run_once(run['run_id']).status == 'succeeded'
    token = issue_token(user_id=uid, role='member', canonical_generation=active_generation(uid))['token']
    original = routine_update_poll.confirm_scope
    def recreate(*args, **kwargs):
        key, value = ('user_id', uid) if changed_table == 'users' else ('session_id', sid)
        with connect() as conn:
            columns = [row[1] for row in conn.execute(f'PRAGMA table_info({changed_table})') if row[1] != 'id']
            row = conn.execute(f'SELECT {",".join(columns)} FROM {changed_table} WHERE {key}=?', (value,)).fetchone()
            conn.execute(f'DELETE FROM {changed_table} WHERE {key}=?', (value,))
            conn.execute(f'INSERT INTO {changed_table} ({",".join(columns)}) VALUES ({",".join("?" for _ in columns)})', tuple(row))
        return original(*args, **kwargs)
    monkeypatch.setattr(routine_update_poll, 'confirm_scope', recreate)
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(router)
    response = TestClient(app).get(f'/chat/sessions/{sid}/routine-updates', headers={'Authorization': f'Bearer {token}'})
    assert response.status_code == 403
    assert 'not-after-recreation' not in response.text
