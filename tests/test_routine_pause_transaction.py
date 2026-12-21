"""A closed pilot for server-owned Routine pause decisions."""

import pytest


def test_approved_pause_is_atomic_scoped_and_replay_safe(isolated_runtime, monkeypatch):
    from core.identity import user_db, workspace_context
    from core.runtime import db_core, db_routines
    issue_token = _canonical_test_token
    from core.services import attachment_authorization, chat_sessions, keyring_store, routine_mutation_generation
    from core.services import routine_pause_transaction as pause
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'z' * 64)
    monkeypatch.setattr(keyring_store, 'get_user_key', lambda owner: b'x' * 32)
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    monkeypatch.setattr(keyring_store, 'read_existing_headless_user_key', lambda *args, **kwargs: b'x' * 32)
    user = user_db.create_user(email='pause-owner@example.test', name='A', password='password123', role='owner')
    other = user_db.create_user(email='pause-other@example.test', name='B', password='password123')
    ctx = workspace_context.set_context(user_id=user['user_id'], workspace_name=user['workspace'], role=user['role'])
    credential = attachment_authorization.bind_verified_principal(issue_token(user_id=user['user_id'], role=user['role'])['token'])
    try:
        sid = chat_sessions.create_chat_session()['id']
        def create(name):
            return _create_bound_routine(session_id=sid, owner_user_id=user['user_id'], access_scope='user_private', name=name,
                instruction=b'PRIVATE_SENTINEL', capability_scope='chat', trigger_kind='manual', trigger_config={},
                permission_policy={}, delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={},
                workspace_name=user['workspace'])['routine_id']
        rid = create('A')
        routine_mutation_generation.install()
        pause.install()
        from core.services import routine_pause_run_scope
        assert routine_pause_run_scope.capture_if_enabled(sid) is None
        with pytest.raises(PermissionError):
            pause.prepare(sid, rid)
        db_core.set_runtime_state_value('routine_pause_approval_pilot', True)
        assert routine_pause_run_scope.capture_if_enabled(sid) is None
        db_core.set_runtime_state_value('tool_client_projection_pilot', True)
        db_core.set_runtime_state_value('chat_crypto_v2_write_pilot', True)
        from core.services.tool_execution_trace import bind_execution
        run_scope = routine_pause_run_scope.capture(sid)
        scope_token = routine_pause_run_scope.current.set(run_scope)
        try:
            from core.tools.tool_scoping import tool_scope
            with tool_scope('chat'), bind_execution('call-one', None, run_id='visible-' + 'a' * 32,
                                session_id=sid, tool_name='prepare_routine_pause'):
                tool_intent = pause.prepare_from_tool(rid)
                assert pause.prepare_from_tool(rid) == tool_intent
                from core.tools.simple_tools import execute_tool
                result = execute_tool('prepare_routine_pause', {'routine_id': rid})
                assert result.get('status') == 'approval_pending'
                assert tool_intent['approval_id'] not in repr(result) and rid not in repr(result)
                with db_core.connect() as conn:
                    source = conn.execute('SELECT m.role,m.session_id,m.run_id FROM routine_pause_tool_calls c JOIN chat_messages m ON m.message_id=c.message_id WHERE c.approval_id=?', (tool_intent['approval_id'],)).fetchone()
                    assert tuple(source) == ('approval_request', sid, 'visible-' + 'a' * 32)
                    saved = conn.execute('SELECT m.message_id,m.content FROM routine_pause_tool_calls c JOIN chat_messages m ON m.message_id=c.message_id WHERE c.approval_id=?', (tool_intent['approval_id'],)).fetchone()
                    conn.execute('UPDATE chat_messages SET content=? WHERE message_id=?', ('changed', saved[0]))
                with pytest.raises(PermissionError):
                    pause.read_surface(tool_intent['approval_id'])
                with pytest.raises(PermissionError):
                    pause.decide(tool_intent['approval_id'], approved=True, revision=1)
                with db_core.connect() as conn:
                    conn.execute('UPDATE chat_messages SET content=? WHERE message_id=?', (saved[1], saved[0]))
                import sqlite3
                with pytest.raises(sqlite3.IntegrityError):
                    with db_core.connect() as conn:
                        conn.execute('UPDATE routine_pause_tool_calls SET routine_id=? WHERE approval_id=?', ('changed', tool_intent['approval_id']))
                with pytest.raises(ValueError):
                    pause.prepare_from_tool('different-routine')
                # Key rotation cannot turn a replay into a new intention.
                monkeypatch.setattr(keyring_store, 'read_existing_headless_user_key', lambda *args, **kwargs: b'y' * 32)
                try:
                    with pytest.raises(ValueError):
                        pause.prepare_from_tool(rid)
                finally:
                    monkeypatch.setattr(keyring_store, 'read_existing_headless_user_key', lambda *args, **kwargs: b'x' * 32)
        finally:
            routine_pause_run_scope.current.reset(scope_token)
        from core.tools.tool_scoping import tool_scope
        with tool_scope('chat'), bind_execution('call-one', None, run_id='visible-' + 'a' * 32,
                                                session_id=sid, tool_name='prepare_routine_pause'):
            with pytest.raises(PermissionError):
                pause.prepare_from_tool(rid)
        scope_token = routine_pause_run_scope.current.set(run_scope)
        try:
            with tool_scope('chat'), bind_execution('call-two', None, run_id='visible-' + 'c' * 32,
                                                    session_id=sid, tool_name='prepare_routine_pause'):
                result = execute_tool('prepare_routine_pause', {'routine_id': rid})
                assert result == {'status': 'approval_pending'}
                with db_core.connect() as conn:
                    assert conn.execute("SELECT count(*) FROM routine_pause_tool_calls WHERE run_id=?", ('visible-' + 'c' * 32,)).fetchone()[0] == 1
                db_core.set_runtime_state_value('routine_pause_approval_pilot', False)
                assert execute_tool('prepare_routine_pause', {'routine_id': rid}).get('status') == 'error'
                db_core.set_runtime_state_value('routine_pause_approval_pilot', True)
        finally:
            routine_pause_run_scope.current.reset(scope_token)
        device_token = attachment_authorization.bind_verified_principal(issue_token(
            user_id=user['user_id'], role=user['role'], extra_claims={'enhed': 'phone-fixture'})['token'])
        try:
            with pytest.raises(PermissionError):
                pause.prepare(sid, rid)
        finally:
            attachment_authorization.reset_verified_principal(device_token)
        intent = pause.prepare(sid, rid)
        db_core.set_runtime_state_value('tool_client_projection_pilot', False)
        with pytest.raises(PermissionError):
            pause.decide(intent['approval_id'], approved=True, revision=1)
        assert db_routines.get_routine(rid)['status'] == 'active'
        db_core.set_runtime_state_value('tool_client_projection_pilot', True)
        assert intent['name'] == 'A' and 'PRIVATE_SENTINEL' not in repr(intent)
        assert intent['surface_id'] == intent['approval_id'] and intent['revision'] == 1
        assert pause.read_surface(intent['surface_id']) == intent
        denied_rid = create('Declined')
        denied_intent = pause.prepare(sid, denied_rid)
        with db_core.connect() as conn:
            conn.execute("CREATE TRIGGER fail_denial_proof BEFORE INSERT ON routine_pause_denial_provenance BEGIN SELECT RAISE(ABORT, 'fixture'); END")
        with pytest.raises(Exception):
            pause.decide(denied_intent['approval_id'], approved=False, revision=1)
        with db_core.connect() as conn:
            assert conn.execute('SELECT state FROM routine_pause_intents WHERE approval_id=?', (denied_intent['approval_id'],)).fetchone()[0] == 'pending'
            assert conn.execute('SELECT count(*) FROM routine_pause_denial_provenance WHERE approval_id=?', (denied_intent['approval_id'],)).fetchone()[0] == 0
            conn.execute('DROP TRIGGER fail_denial_proof')
        assert pause.decide(denied_intent['approval_id'], approved=False, revision=1) == 'denied'
        assert pause.decide(denied_intent['approval_id'], approved=False, revision=1) == 'denied'
        assert pause.read_surface(denied_intent['approval_id'])['status'] == 'denied'
        assert db_routines.get_routine(denied_rid)['status'] == 'active'
        with db_core.connect() as conn:
            assert conn.execute('SELECT count(*) FROM routine_pause_events WHERE approval_id=?', (denied_intent['approval_id'],)).fetchone()[0] == 0
            with pytest.raises(PermissionError):
                pause._enable_writer(conn)
        with pause._connect() as conn:
            pause._enable_writer(conn)
            conn.execute('UPDATE routine_pause_denial_provenance SET mac=? WHERE approval_id=?', ('forged', denied_intent['approval_id']))
        with pytest.raises(PermissionError):
            pause.read_surface(denied_intent['approval_id'])
        with pytest.raises(PermissionError):
            pause.decide(denied_intent['approval_id'], approved=False, revision=1)
        # A connection from an older worker must not be able to forge either
        # the decision transition or its durable event after the migration.
        import sqlite3
        with pytest.raises(sqlite3.OperationalError):
            with db_core.connect() as conn:
                conn.execute("UPDATE routine_pause_intents SET state='delivered' WHERE approval_id=?", (intent['approval_id'],))
        with pytest.raises(sqlite3.OperationalError):
            with db_core.connect() as conn:
                conn.execute("INSERT INTO routine_pause_events (approval_id,owner_user_id,routine_id,event_type,event_id) VALUES (?,?,?,'paused',?)", (intent['approval_id'], user['user_id'], rid, 'forged'))
        assert pause.decide(intent['approval_id'], approved=True, revision=2) == 'conflict'
        assert db_routines.get_routine(rid)['status'] == 'active'
        from core.services import visible_runs_approvals
        db_core.set_runtime_state_value('tool_client_projection_pilot', True)
        assert visible_runs_approvals.resolve_pending_approval(
            intent['approval_id'], approved=True, surface_revision=2)['status'] == 'error'
        import sqlite3
        with pytest.raises(sqlite3.IntegrityError):
            with pause._connect() as conn:
                pause._enable_writer(conn)
                conn.execute('UPDATE routine_pause_intents SET routine_id=? WHERE approval_id=?', ('changed', intent['approval_id']))
        with pytest.raises(sqlite3.IntegrityError):
            with pause._connect() as conn:
                pause._enable_writer(conn)
                conn.execute('UPDATE routine_pause_intents SET revision=2 WHERE approval_id=?', (intent['approval_id'],))
        assert pause.decide(intent['approval_id'], approved=True, revision=1) == 'delivered'
        assert pause.decide(intent['approval_id'], approved=True, revision=1) == 'delivered'
        delivered_surface = pause.read_surface(intent['approval_id'])
        assert delivered_surface['status'] == 'delivered' and delivered_surface['current_paused'] is True
        db_routines.transition_routine(rid, to_status='active')
        assert pause.read_surface(intent['approval_id'])['current_paused'] is False
        db_routines.transition_routine(rid, to_status='paused')
        assert pause.read_surface(intent['approval_id'])['current_paused'] is False
        assert db_routines.get_routine(rid)['status'] == 'paused'
        from core.runtime import db_inbox
        from core.services.routine_pause_reconciliation import reconcile
        # A writer-capable connection cannot make a modified event valid by
        # changing its content while retaining the original provenance.
        with pause._connect() as conn:
            pause._enable_writer(conn)
            event = conn.execute('SELECT event_id FROM routine_pause_events WHERE approval_id=?', (intent['approval_id'],)).fetchone()[0]
            conn.execute('UPDATE routine_pause_events SET event_id=? WHERE approval_id=?', ('forged-event', intent['approval_id']))
            conn.commit()
        with pytest.raises(PermissionError):
            reconcile(intent['approval_id'])
        with pytest.raises(PermissionError):
            pause.decide(intent['approval_id'], approved=True, revision=1)
        with pause._connect() as conn:
            pause._enable_writer(conn)
            conn.execute('UPDATE routine_pause_events SET event_id=? WHERE approval_id=?', (event, intent['approval_id']))
            conn.commit()
        db_routines.set_inbox_preference(user['user_id'], routine_id=rid, policy={'paused': True})
        foreign_ctx = workspace_context.set_context(user_id=other['user_id'], workspace_name=other['workspace'], role=other['role'])
        foreign_credential = attachment_authorization.bind_verified_principal(issue_token(user_id=other['user_id'], role=other['role'])['token'])
        try:
            with pytest.raises(PermissionError):
                reconcile(intent['approval_id'])
        finally:
            attachment_authorization.reset_verified_principal(foreign_credential)
            workspace_context.reset_context(foreign_ctx)
        # A failure before acknowledging the outbox must not leave an inbox item.
        monkeypatch.setattr(db_inbox, '_skema_klar', False)
        with db_core.connect() as conn:
            db_inbox._ensure_skema(conn)
            conn.execute("CREATE TRIGGER fail_pause_outbox BEFORE INSERT ON routine_pause_event_receipts BEGIN SELECT RAISE(ABORT, 'fixture'); END")
        with pytest.raises(Exception):
            reconcile(intent['approval_id'])
        with db_core.connect() as conn:
            assert conn.execute("SELECT count(*) FROM inbox_items WHERE bruger_id=?", (user['user_id'],)).fetchone()[0] == 0
            conn.execute('DROP TRIGGER fail_pause_outbox')
        # A token expiring after the first authority check cannot commit the
        # projection or its receipt.
        original_routine, original_time = pause._routine, pause.time.time
        def expire_during_read(*args):
            value = original_routine(*args)
            monkeypatch.setattr(pause.time, 'time', lambda: original_time() + 10_000_000)
            return value
        monkeypatch.setattr(pause, '_routine', expire_during_read)
        try:
            with pytest.raises(PermissionError):
                reconcile(intent['approval_id'])
        finally:
            monkeypatch.setattr(pause.time, 'time', original_time)
            monkeypatch.setattr(pause, '_routine', original_routine)
        with db_core.connect() as conn:
            assert conn.execute("SELECT count(*) FROM inbox_items WHERE bruger_id=?", (user['user_id'],)).fetchone()[0] == 0
            assert conn.execute('SELECT count(*) FROM routine_pause_event_receipts WHERE approval_id=?', (intent['approval_id'],)).fetchone()[0] == 0
        import concurrent.futures, contextvars
        contexts = [contextvars.copy_context() for _ in range(8)]
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            outcomes = list(pool.map(lambda context: context.run(reconcile, intent['approval_id']), contexts))
        assert sorted(outcomes) == ['already_processed'] * 7 + ['projected']
        assert reconcile(intent['approval_id']) == 'already_processed'
        with db_core.connect() as conn:
            item = conn.execute("SELECT status, kraever_handling, beskrivelse FROM inbox_items WHERE bruger_id=?", (user['user_id'],)).fetchone()
            assert tuple(item) == ('aaben', 0, 'Routinehændelse: paused')
            conn.execute("UPDATE inbox_items SET status='drop' WHERE bruger_id=?", (user['user_id'],))
        assert reconcile(intent['approval_id']) == 'already_processed'
        with db_core.connect() as conn:
            assert conn.execute("SELECT status FROM inbox_items WHERE bruger_id=?", (user['user_id'],)).fetchone()[0] == 'drop'
        with db_core.connect() as conn:
            events = conn.execute('SELECT event_type FROM routine_pause_events WHERE approval_id=?', (intent['approval_id'],)).fetchall()
            assert [row[0] for row in events] == ['paused']
        assert pause.decide(intent['approval_id'], approved=False, revision=1) == 'conflict'
        stale = pause.prepare(sid, create('B'))
        db_routines.transition_routine(stale['routine_id'], to_status='paused')
        db_routines.transition_routine(stale['routine_id'], to_status='active')
        with pytest.raises(PermissionError):
            pause.read_surface(stale['surface_id'])
        assert pause.decide(stale['approval_id'], approved=True, revision=1) == 'stale'
        # A failure after the status UPDATE but before receipt must roll both back.
        crash_rid = create('C')
        crash = pause.prepare(sid, crash_rid)
        with db_core.connect() as conn:
            conn.execute("CREATE TRIGGER fail_pause_receipt BEFORE UPDATE OF state ON routine_pause_intents WHEN NEW.state='delivered' BEGIN SELECT RAISE(ABORT, 'fixture'); END")
        with pytest.raises(Exception):
            pause.decide(crash['approval_id'], approved=True, revision=1)
        assert db_routines.get_routine(crash_rid)['status'] == 'active'
        with db_core.connect() as conn:
            assert conn.execute('SELECT COUNT(*) FROM routine_pause_events WHERE approval_id=?', (crash['approval_id'],)).fetchone()[0] == 0
            conn.execute('DROP TRIGGER fail_pause_receipt')
            conn.execute("CREATE TRIGGER fail_pause_provenance BEFORE INSERT ON routine_pause_event_provenance BEGIN SELECT RAISE(ABORT, 'fixture'); END")
        with pytest.raises(Exception):
            pause.decide(crash['approval_id'], approved=True, revision=1)
        assert db_routines.get_routine(crash_rid)['status'] == 'active'
        with db_core.connect() as conn:
            assert conn.execute('SELECT COUNT(*) FROM routine_pause_events WHERE approval_id=?', (crash['approval_id'],)).fetchone()[0] == 0
            assert conn.execute('SELECT COUNT(*) FROM routine_pause_event_provenance WHERE approval_id=?', (crash['approval_id'],)).fetchone()[0] == 0
            conn.execute('DROP TRIGGER fail_pause_provenance')
        assert pause.decide(crash['approval_id'], approved=True, revision=1) == 'delivered'
        # Competing requests with the same server-issued intention share a
        # single real mutation and observe its committed receipt.
        import concurrent.futures, contextvars
        race_rid = create('Race')
        race = pause.prepare(sid, race_rid)
        def replay(context):
            return context.run(pause.decide, race['approval_id'], approved=True, revision=1)
        contexts = [contextvars.copy_context() for _ in range(8)]
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            assert list(pool.map(replay, contexts)) == ['delivered'] * 8
        with db_core.connect() as conn:
            assert routine_mutation_generation.current(conn, race_rid) == race['generation'] + 1
        other_ctx = workspace_context.set_context(user_id=other['user_id'], workspace_name=other['workspace'], role=other['role'])
        other_token = attachment_authorization.bind_verified_principal(issue_token(user_id=other['user_id'], role=other['role'])['token'])
        try:
            with pytest.raises(PermissionError):
                pause.read_surface(intent['surface_id'])
            with pytest.raises(PermissionError):
                pause.decide(intent['approval_id'], approved=True, revision=1)
        finally:
            attachment_authorization.reset_verified_principal(other_token)
            workspace_context.reset_context(other_ctx)
        # Reusing a deleted session's string ID cannot revive its approval.
        recreated_rid = create('Session generation')
        old_intent = pause.prepare(sid, recreated_rid)
        captured = routine_pause_run_scope.capture(sid)
        with pause._connect() as conn:
            assert routine_pause_run_scope.verify(conn, captured, pause._claims(), sid)
        assert chat_sessions.delete_chat_session(sid)
        new_sid = chat_sessions.create_chat_session()['id']
        with db_core.connect() as conn:
            conn.execute('UPDATE chat_sessions SET session_id=? WHERE session_id=?', (sid, new_sid))
        with pause._connect() as conn:
            assert not routine_pause_run_scope.verify(conn, captured, pause._claims(), sid)
        token = routine_pause_run_scope.current.set(captured)
        try:
            with tool_scope('chat'), bind_execution('new-call', None, run_id='visible-' + 'b' * 32,
                                                    session_id=sid, tool_name='prepare_routine_pause'):
                with pytest.raises(PermissionError):
                    pause.prepare_from_tool(recreated_rid)
        finally:
            routine_pause_run_scope.current.reset(token)
        with pytest.raises(PermissionError):
            pause.decide(old_intent['approval_id'], approved=True, revision=1)
        assert db_routines.get_routine(recreated_rid)['status'] == 'active'
        revoked_rid = create('D')
        revoked_intent = pause.prepare(sid, revoked_rid)
        from core.runtime.token_renewal import revoke_user_tokens
        revoke_user_tokens(user['user_id'])
        with pytest.raises(PermissionError):
            pause.decide(revoked_intent['approval_id'], approved=True, revision=1)
        assert db_routines.get_routine(revoked_rid)['status'] == 'active'
    finally:
        attachment_authorization.reset_verified_principal(credential)
        workspace_context.reset_context(ctx)


def test_100_real_pause_mutations_and_replays(isolated_runtime, monkeypatch):
    from core.identity import user_db, workspace_context
    from core.runtime import db_core, db_routines
    issue_token = _canonical_test_token
    from core.services import attachment_authorization, chat_sessions, keyring_store, routine_mutation_generation
    from core.services import routine_pause_transaction as pause
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'z' * 64)
    monkeypatch.setattr(keyring_store, 'get_user_key', lambda owner: b'x' * 32)
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    monkeypatch.setattr(keyring_store, 'read_existing_headless_user_key', lambda *args, **kwargs: b'x' * 32)
    user = user_db.create_user(email='pause-100@example.test', name='A', password='password123')
    ctx = workspace_context.set_context(user_id=user['user_id'], workspace_name=user['workspace'], role=user['role'])
    credential = attachment_authorization.bind_verified_principal(issue_token(user_id=user['user_id'], role=user['role'])['token'])
    try:
        sid = chat_sessions.create_chat_session()['id']
        rid = _create_bound_routine(session_id=sid, owner_user_id=user['user_id'], access_scope='user_private', name='A',
            instruction=b'private', capability_scope='chat', trigger_kind='manual', trigger_config={},
            permission_policy={}, delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={},
            workspace_name=user['workspace'])['routine_id']
        routine_mutation_generation.install()
        pause.install()
        db_core.set_runtime_state_value('routine_pause_approval_pilot', True)
        db_core.set_runtime_state_value('tool_client_projection_pilot', True)
        for _ in range(100):
            intent = pause.prepare(sid, rid)
            assert pause.decide(intent['approval_id'], approved=True, revision=1) == 'delivered'
            assert db_routines.get_routine(rid)['status'] == 'paused'
            db_routines.transition_routine(rid, to_status='active')
            for _retry in range(2):
                assert pause.decide(intent['approval_id'], approved=True, revision=1) == 'delivered'
                assert db_routines.get_routine(rid)['status'] == 'active'
        with db_core.connect() as conn:
            assert conn.execute("SELECT COUNT(*) FROM routine_pause_intents WHERE state='delivered'").fetchone()[0] == 100
            assert conn.execute('SELECT COUNT(*) FROM routine_pause_events').fetchone()[0] == 100
            assert routine_mutation_generation.current(conn, rid) == 201
    finally:
        attachment_authorization.reset_verified_principal(credential)
        workspace_context.reset_context(ctx)


def test_cold_headless_key_is_read_without_creating_or_opening_another_connection(isolated_runtime, monkeypatch):
    from core.identity import user_db, workspace_context
    from core.runtime import db_core, db_routines
    issue_token = _canonical_test_token
    from core.services import attachment_authorization, chat_sessions, keyring_store, routine_mutation_generation
    from core.services import routine_pause_transaction as pause
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'z' * 64)
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', 'ab' * 32)
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='pause-dek@example.test', name='A', password='password123')
    ctx = workspace_context.set_context(user_id=user['user_id'], workspace_name=user['workspace'], role=user['role'])
    credential = attachment_authorization.bind_verified_principal(issue_token(user_id=user['user_id'], role=user['role'])['token'])
    try:
        sid = chat_sessions.create_chat_session()['id']
        rid = _create_bound_routine(session_id=sid, owner_user_id=user['user_id'], access_scope='user_private', name='A',
            instruction=b'private', capability_scope='chat', trigger_kind='manual', trigger_config={},
            permission_policy={}, delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={},
            workspace_name=user['workspace'])['routine_id']
        routine_mutation_generation.install()
        pause.install()
        db_core.set_runtime_state_value('routine_pause_approval_pilot', True)
        db_core.set_runtime_state_value('tool_client_projection_pilot', True)
        db_core.clear_runtime_state_cache()
        def must_not_create(_owner):
            raise AssertionError('key creating lookup called inside transaction')
        monkeypatch.setattr(keyring_store, 'get_user_key', must_not_create)
        monkeypatch.setattr(keyring_store, '_keyring', lambda: object())
        with pytest.raises(PermissionError):
            pause.prepare(sid, rid)
        monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
        intent = pause.prepare(sid, rid)
        assert pause.decide(intent['approval_id'], approved=True, revision=1) == 'delivered'
        db_routines.transition_routine(rid, to_status='active')
        key_id = keyring_store._DEK_DB_PREFIX + user['user_id']
        with db_core.connect() as conn:
            conn.execute('DELETE FROM runtime_state_kv WHERE key=?', (key_id,))
        with pytest.raises(PermissionError):
            pause.prepare(sid, rid)
        with db_core.connect() as conn:
            assert conn.execute('SELECT 1 FROM runtime_state_kv WHERE key=?', (key_id,)).fetchone() is None
    finally:
        attachment_authorization.reset_verified_principal(credential)
        workspace_context.reset_context(ctx)


def test_real_http_pause_surface_and_decision_are_scoped(isolated_runtime, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes.routine_pause_approval import router
    from apps.api.jarvis_api.routes.chat import router as chat_router
    from core.identity import user_db, workspace_context
    from core.runtime import db_core, db_routines, db_inbox
    issue_token = _canonical_test_token
    from core.services import attachment_authorization, chat_sessions, keyring_store, routine_mutation_generation
    from core.services import routine_pause_transaction as pause
    monkeypatch.setenv('JARVISX_AUTH_REQUIRED', '1')
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'z' * 64)
    monkeypatch.setattr(keyring_store, 'get_user_key', lambda owner: b'x' * 32)
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    monkeypatch.setattr(keyring_store, 'read_existing_headless_user_key', lambda *args, **kwargs: b'x' * 32)
    user = user_db.create_user(email='pause-http@example.test', name='A', password='password123', role='owner')
    other = user_db.create_user(email='pause-http-other@example.test', name='B', password='password123')
    own_token = issue_token(user_id=user['user_id'], role=user['role'])['token']
    other_token = issue_token(user_id=other['user_id'], role=other['role'])['token']
    ctx = workspace_context.set_context(user_id=user['user_id'], workspace_name=user['workspace'], role=user['role'])
    credential = attachment_authorization.bind_verified_principal(own_token)
    try:
        sid = chat_sessions.create_chat_session()['id']
        rid = _create_bound_routine(session_id=sid, owner_user_id=user['user_id'], access_scope='user_private', name='Daglig plan',
            instruction=b'PRIVATE_SENTINEL', capability_scope='chat', trigger_kind='manual', trigger_config={},
            permission_policy={}, delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={},
            workspace_name=user['workspace'])['routine_id']
        routine_mutation_generation.install()
        pause.install()
        db_core.set_runtime_state_value('routine_pause_approval_pilot', True)
        db_core.set_runtime_state_value('tool_client_projection_pilot', True)
        legacy_intent = pause.prepare(sid, rid)
        from core.services import routine_pause_run_scope
        from core.services.tool_execution_trace import bind_execution
        from core.tools.tool_scoping import tool_scope
        import uuid
        db_core.set_runtime_state_value('chat_crypto_v2_write_pilot', True)
        scope_token = routine_pause_run_scope.current.set(routine_pause_run_scope.capture(sid))
        try:
            with tool_scope('chat'), bind_execution('http-call', None, run_id='visible-' + uuid.uuid4().hex,
                                                    session_id=sid, tool_name='prepare_routine_pause'):
                intent = pause.prepare_from_tool(rid)
        finally:
            routine_pause_run_scope.current.reset(scope_token)
        db_routines.set_inbox_preference(user['user_id'], routine_id=rid, policy={'paused': True})
        monkeypatch.setattr(db_inbox, '_skema_klar', False)
        with db_core.connect() as conn:
            db_inbox._ensure_skema(conn)
    finally:
        attachment_authorization.reset_verified_principal(credential)
        workspace_context.reset_context(ctx)
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(router)
    app.include_router(chat_router)
    own = {'Authorization': 'Bearer ' + own_token}
    foreign = {'Authorization': 'Bearer ' + other_token}
    path = '/chat/routine-pause-approvals/' + intent['approval_id']
    with TestClient(app) as client:
        history = client.get('/chat/sessions/' + sid, headers=own)
        assert history.status_code == 200
        blocks = [b for m in history.json()['session']['messages'] for b in m.get('content_json', [])]
        approvals = [b for b in blocks if b.get('type') == 'routine_pause_approval']
        assert approvals == [{'type': 'routine_pause_approval', 'approval_id': intent['approval_id'], 'revision': 1, 'name': 'Daglig plan'}]
        assert rid not in history.text and 'PRIVATE_SENTINEL' not in history.text
        assert client.get('/chat/routine-pause-approvals/' + legacy_intent['approval_id'], headers=own).status_code == 404
        assert client.get(path, headers=foreign).status_code == 404
        surface = client.get(path, headers=own)
        assert surface.status_code == 200 and surface.json() == {
            'approval_id': intent['approval_id'], 'revision': 1, 'name': intent['name'], 'action': 'pause'}
        assert surface.headers.get('cache-control') == 'no-store'
        assert 'PRIVATE_SENTINEL' not in surface.text
        invalid = client.post(path + '/decision', headers=own, json={'approved': True, 'revision': 1, 'routine_id': 'PRIVATE_INPUT_SENTINEL'})
        assert invalid.status_code == 422 and 'PRIVATE_INPUT_SENTINEL' not in invalid.text
        oversized = client.post(path + '/decision', headers=own, content=iter([b' ' * 700, b' ' * 700]))
        assert oversized.status_code == 413
        assert client.post(path + '/decision', headers=own, json={'approved': True, 'revision': 2}).status_code == 409
        assert client.post(path + '/decision', headers=foreign, json={'approved': True, 'revision': 1}).status_code == 404
        with db_core.connect() as conn:
            conn.execute("CREATE TRIGGER fail_http_outbox BEFORE INSERT ON routine_pause_event_receipts BEGIN SELECT RAISE(ABORT, 'fixture'); END")
        decision = client.post(path + '/decision', headers=own, json={'approved': True, 'revision': 1})
        assert decision.json()['status'] == 'delivered'
        assert decision.headers.get('cache-control') == 'no-store'
        assert client.get(path, headers=own).json() == {
            'approval_id': intent['approval_id'], 'revision': 1, 'name': intent['name'],
            'action': 'pause', 'status': 'delivered', 'current_paused': True}
        with db_core.connect() as conn:
            assert conn.execute('SELECT count(*) FROM routine_pause_event_receipts WHERE approval_id=?', (intent['approval_id'],)).fetchone()[0] == 0
            assert conn.execute("SELECT count(*) FROM inbox_items WHERE bruger_id=?", (user['user_id'],)).fetchone()[0] == 0
            conn.execute('DROP TRIGGER fail_http_outbox')
        assert client.post(path + '/decision', headers=own, json={'approved': True, 'revision': 1}).json()['status'] == 'delivered'
        with db_core.connect() as conn:
            assert conn.execute("SELECT count(*) FROM inbox_items WHERE bruger_id=? AND kildetype='routine_event'", (user['user_id'],)).fetchone()[0] == 1
            assert conn.execute('SELECT count(*) FROM routine_pause_event_receipts WHERE approval_id=?', (intent['approval_id'],)).fetchone()[0] == 1
        assert db_routines.get_routine(rid)['status'] == 'paused'
        # A separate, source-bound denial survives HTTP history reload, and
        # never mutates its routine or creates a pause outbox event.
        deny_ctx = workspace_context.set_context(user_id=user['user_id'], workspace_name=user['workspace'], role=user['role'])
        deny_credential = attachment_authorization.bind_verified_principal(own_token)
        try:
            denied_rid = _create_bound_routine(session_id=sid, owner_user_id=user['user_id'], access_scope='user_private', name='Afvis',
                instruction=b'PRIVATE_SENTINEL', capability_scope='chat', trigger_kind='manual', trigger_config={},
                permission_policy={}, delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={},
                workspace_name=user['workspace'])['routine_id']
            scope_token = routine_pause_run_scope.current.set(routine_pause_run_scope.capture(sid))
            try:
                with tool_scope('chat'), bind_execution('http-deny', None, run_id='visible-' + uuid.uuid4().hex,
                                                        session_id=sid, tool_name='prepare_routine_pause'):
                    denial = pause.prepare_from_tool(denied_rid)
            finally:
                routine_pause_run_scope.current.reset(scope_token)
        finally:
            attachment_authorization.reset_verified_principal(deny_credential)
            workspace_context.reset_context(deny_ctx)
        deny_path = '/chat/routine-pause-approvals/' + denial['approval_id']
        assert client.post(deny_path + '/decision', headers=foreign, json={'approved': False, 'revision': 1}).status_code == 404
        assert client.post(deny_path + '/decision', headers=own, json={'approved': False, 'revision': 1}).json()['status'] == 'denied'
        assert client.post(deny_path + '/decision', headers=own, json={'approved': False, 'revision': 1}).json()['status'] == 'denied'
        assert client.get(deny_path, headers=own).json()['status'] == 'denied'
        reload_history = client.get('/chat/sessions/' + sid, headers=own).json()
        assert any(b.get('approval_id') == denial['approval_id'] for m in reload_history['session']['messages'] for b in m.get('content_json', []))
        assert db_routines.get_routine(denied_rid)['status'] == 'active'
        with db_core.connect() as conn:
            assert conn.execute('SELECT count(*) FROM routine_pause_events WHERE approval_id=?', (denial['approval_id'],)).fetchone()[0] == 0
        # Actual HTTP decisions and replays against SQLite. Intent creation is
        # still an internal fixture, so this is not browser/reconnect acceptance.
        ctx = workspace_context.set_context(user_id=user['user_id'], workspace_name=user['workspace'], role=user['role'])
        credential = attachment_authorization.bind_verified_principal(own_token)
        try:
            for _ in range(100):
                db_routines.transition_routine(rid, to_status='active')
                scope_token = routine_pause_run_scope.current.set(routine_pause_run_scope.capture(sid))
                try:
                    with tool_scope('chat'), bind_execution('http-call', None, run_id='visible-' + uuid.uuid4().hex,
                                                            session_id=sid, tool_name='prepare_routine_pause'):
                        next_intent = pause.prepare_from_tool(rid)
                finally:
                    routine_pause_run_scope.current.reset(scope_token)
                decision_path = '/chat/routine-pause-approvals/' + next_intent['approval_id'] + '/decision'
                for _ in range(2):
                    replay = client.post(decision_path, headers=own, json={'approved': True, 'revision': 1})
                    assert replay.status_code == 200 and replay.json()['status'] == 'delivered'
                with db_core.connect() as conn:
                    assert routine_mutation_generation.current(conn, rid) == next_intent['generation'] + 1
                    assert conn.execute('SELECT count(*) FROM routine_pause_event_receipts WHERE approval_id=?', (next_intent['approval_id'],)).fetchone()[0] == 1
        finally:
            attachment_authorization.reset_verified_principal(credential)
            workspace_context.reset_context(ctx)
        db_core.set_runtime_state_value('routine_pause_approval_pilot', False)
        assert client.post(path + '/decision', headers=own, json={'approved': True, 'revision': 1}).status_code == 404


def test_pause_router_is_registered_on_real_app(isolated_runtime):
    from apps.api.jarvis_api.app import app
    paths = {getattr(route, 'path', '') for route in app.routes}
    assert '/chat/routine-pause-approvals/{approval_id}' in paths
    assert '/chat/routine-pause-approvals/{approval_id}/decision' in paths


def test_system_recovery_uses_committed_bound_provenance_without_user_bearer(isolated_runtime, monkeypatch):
    from core.identity import user_db, workspace_context
    from core.runtime import db_core, db_routines, db_inbox
    issue_token = _canonical_test_token
    from core.services import attachment_authorization, chat_sessions, keyring_store, routine_mutation_generation
    from core.services import routine_pause_transaction as pause, routine_pause_run_scope
    from core.services.tool_execution_trace import bind_execution
    from core.tools.tool_scoping import tool_scope
    from core.services.routine_pause_reconciliation import reconcile_batch, reconcile_committed
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'z' * 64)
    monkeypatch.setattr(keyring_store, 'get_user_key', lambda owner: b'x' * 32)
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    monkeypatch.setattr(keyring_store, 'read_existing_headless_user_key', lambda *args, **kwargs: b'x' * 32)
    user = user_db.create_user(email='recovery-owner@example.test', name='A', password='password123', role='owner')
    ctx = workspace_context.set_context(user_id=user['user_id'], workspace_name=user['workspace'], role='owner')
    cred = attachment_authorization.bind_verified_principal(issue_token(user_id=user['user_id'], role='owner')['token'])
    try:
        sid = chat_sessions.create_chat_session()['id']
        rid = _create_bound_routine(session_id=sid, owner_user_id=user['user_id'], access_scope='user_private', name='A',
            instruction=b'PRIVATE_SENTINEL', capability_scope='chat', trigger_kind='manual', trigger_config={},
            permission_policy={}, delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={},
            workspace_name=user['workspace'])['routine_id']
        routine_mutation_generation.install()
        pause.install()
        db_core.set_runtime_state_value('routine_pause_approval_pilot', True)
        db_core.set_runtime_state_value('tool_client_projection_pilot', True)
        db_core.set_runtime_state_value('chat_crypto_v2_write_pilot', True)
        db_routines.set_inbox_preference(user['user_id'], routine_id=rid, policy={'paused': True})
        monkeypatch.setattr(db_inbox, '_skema_klar', False)
        with db_core.connect() as conn:
            db_inbox._ensure_skema(conn)
        scope = routine_pause_run_scope.current.set(routine_pause_run_scope.capture(sid))
        try:
            with tool_scope('chat'), bind_execution('call', None, run_id='visible-' + 'd' * 32,
                                                    session_id=sid, tool_name='prepare_routine_pause'):
                intent = pause.prepare_from_tool(rid)
        finally:
            routine_pause_run_scope.current.reset(scope)
        assert pause.decide(intent['approval_id'], approved=True, revision=1, require_source=True) == 'delivered'
    finally:
        attachment_authorization.reset_verified_principal(cred)
        workspace_context.reset_context(ctx)
    db_core.set_runtime_state_value('routine_pause_approval_pilot', False)
    with pytest.raises(PermissionError):
        reconcile_committed(intent['approval_id'])
    assert reconcile_batch() == ('', 0)
    db_core.set_runtime_state_value('routine_pause_approval_pilot', True)
    # Even a connection which can write outbox rows cannot forge the HMAC.
    with pause._connect() as conn:
        pause._enable_writer(conn)
        original = conn.execute('SELECT event_id FROM routine_pause_events WHERE approval_id=?', (intent['approval_id'],)).fetchone()[0]
        conn.execute('UPDATE routine_pause_events SET event_id=? WHERE approval_id=?', ('changed', intent['approval_id']))
        conn.commit()
    with pytest.raises(PermissionError):
        reconcile_committed(intent['approval_id'])
    with pause._connect() as conn:
        pause._enable_writer(conn)
        conn.execute('UPDATE routine_pause_events SET event_id=? WHERE approval_id=?', (original, intent['approval_id']))
        conn.execute('INSERT INTO routine_pause_events VALUES (?,?,?,?,?)', ('rpa-' + '0' * 32, user['user_id'], rid, 'paused', 'invalid'))
        conn.commit()
    cursor, count = reconcile_batch(limit=1)
    assert cursor == 'rpa-' + '0' * 32 and count == 0
    assert reconcile_batch(after=cursor, limit=1, should_stop=lambda: True) == (cursor, 0)
    # The scanner advances past the invalid row instead of starving the valid
    # event. Stub the second projection so the real worker below can recover it.
    from core.services import routine_pause_reconciliation as recovery
    with monkeypatch.context() as m:
        attempted = []
        m.setattr(recovery, 'reconcile_committed', lambda aid: attempted.append(aid))
        next_cursor, count = reconcile_batch(after=cursor, limit=1)
    assert next_cursor == intent['approval_id'] and count == 1 and attempted == [intent['approval_id']]
    with pause._connect() as conn:
        pause._enable_writer(conn)
        conn.execute('DELETE FROM routine_pause_events WHERE approval_id=?', (cursor,))
        conn.commit()
    # Exercise the actual reconciler thread, with unrelated scheduler/runner
    # services replaced; only the real outbox projection writes state.
    import threading
    from core.services.routine_runtime import RoutineRuntime
    completed = threading.Event()
    observed = []
    def observe_batch(after='', **kwargs):
        value = reconcile_batch(after, **kwargs)
        observed.append(value)
        if value[1]:
            completed.set()
        return value
    monkeypatch.setattr(recovery, 'reconcile_batch', observe_batch)
    class Idle:
        def run_next(self): pass
        def deliver_next(self): pass
        def reconcile_once(self): pass
        def sweep_retention(self): pass
    worker = RoutineRuntime(runner=Idle(), reconciler=Idle(), delivery=Idle(),
                            poll_seconds=0.01, reconcile_seconds=0.01)
    monkeypatch.setattr('core.services.routine_scheduler.fire_due', lambda: None)
    worker.start()
    try:
        assert completed.wait(3)
    finally:
        worker.stop()
    assert (intent['approval_id'], 1) in observed
    assert reconcile_committed(intent['approval_id']) == 'already_processed'
    with db_core.connect() as conn:
        assert conn.execute("SELECT count(*) FROM inbox_items WHERE bruger_id=?", (user['user_id'],)).fetchone()[0] == 1


def test_legacy_rows_are_not_silently_adopted_by_pause_writer_migration(isolated_runtime):
    from core.runtime import db_core, db_routines
    from core.services import routine_mutation_generation, routine_pause_transaction as pause
    with db_core.connect() as conn:
        db_routines._ensure_tables(conn)
    routine_mutation_generation.install()
    pause.install()
    with pause._connect() as conn:
        pause._enable_writer(conn)
        conn.execute("INSERT INTO routine_pause_intents (approval_id,principal,workspace,session_id,session_epoch,authority_epoch,routine_id,generation,revision,expires,state) VALUES (?,?,?,?,?,0,?,?,?,?,'pending')",
                     ('rpa-' + '1' * 32, 'owner', 'workspace', 'session', 1, 'routine', 1, 1, 1.0))
        conn.execute('DROP TRIGGER routine_pause_v1_routine_pause_events_insert')
        conn.commit()
    with pytest.raises(RuntimeError, match='requires empty stores'):
        pause.install()
    # The migration transaction does not bless or modify the old row.
    with pause._connect() as conn:
        assert conn.execute('SELECT state FROM routine_pause_intents').fetchone()[0] == 'pending'
        assert not conn.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND name='routine_pause_v1_routine_pause_events_insert'").fetchone()


def _canonical_test_token(*, user_id, **kwargs):
    from core.runtime.db_core import connect
    from core.runtime.jarvisx_auth import issue_token
    with connect() as conn:
        row = conn.execute('SELECT id FROM users WHERE user_id=? AND deleted_at IS NULL', (user_id,)).fetchone()
    if not row:
        raise ValueError('test account unavailable')
    return issue_token(user_id=user_id, canonical_generation=int(row[0]), **kwargs)


def _create_bound_routine(*, session_id, owner_user_id, **values):
    """Use production booking authority/store; these tests exercise pause publication separately."""
    from uuid import uuid4
    from core.runtime import db_routines
    from core.services.routine_booking import capture_booking, prepare_booking_home
    from core.services.routine_service import _apply_classification
    from core.services.routine_identity import resolve_principal
    values.update(home_choice='CURRENT_SESSION', booking_key=uuid4().hex,
                  origin_session_id=session_id, wake_allowed=True)
    actor, origin, choice, key, wake, digest = capture_booking(
        resolve_principal(owner_user_id), values)
    values = _apply_classification(values)
    return db_routines.create_booked_routine(
        owner_user_id=owner_user_id, booking_key=key, booking_payload_hash=digest,
        values=values,
        prepare_home=lambda conn, rid: prepare_booking_home(
            conn, rid, origin_scope=origin, choice=choice, title=values['name'],
            role=actor.role, wake_allowed=wake, delivery_policy=values['delivery_policy']))
