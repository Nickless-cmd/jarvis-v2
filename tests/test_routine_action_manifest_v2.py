"""The versioned action manifest is not yet attached to a gateway."""
import sqlite3

import pytest

from core.services import routine_action_manifest_v2 as manifest


def test_immutable_manifest_binds_action_payload_scope_revision_and_key():
    conn = sqlite3.connect(':memory:')
    conn.row_factory = sqlite3.Row
    conn.execute('BEGIN IMMEDIATE')
    manifest.install(conn)
    key = b'x' * 32
    expected = dict(principal='owner', workspace='workspace', session_id='chat', session_epoch=9,
                    run_id='visible-' + 'a' * 32, source_message_id='message-' + 'b' * 32, source_digest='d' * 64, call_digest='c' * 64,
                    action='archive', routine_id='routine', generation=3, revision=1, expires=1000.0)
    identity = manifest.issue(conn, key=key, **expected)
    assert manifest.issue(conn, key=key, **expected) == identity
    with pytest.raises(PermissionError):
        manifest.issue(conn, key=key, **{**expected, 'routine_id': 'other'})
    assert manifest.verify(conn, identity, key=key, **expected) is True
    for field, value in [('principal', 'other'), ('workspace', 'other'), ('session_id', 'other'),
                         ('session_epoch', 10), ('run_id', 'visible-' + 'd' * 32), ('source_message_id', 'message-' + 'e' * 32),
                         ('source_digest', 'e' * 64), ('call_digest', 'f' * 64), ('action', 'pause'), ('routine_id', 'other'),
                         ('generation', 4), ('revision', 2), ('expires', 1001.0)]:
        changed = {**expected, field: value}
        with pytest.raises(PermissionError):
            manifest.verify(conn, identity, key=key, **changed)
    with pytest.raises(PermissionError):
        manifest.verify(conn, identity, key=b'y' * 32, **expected)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE routine_action_manifest_v2 SET action='pause' WHERE action_id=?", (identity,))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute('DELETE FROM routine_action_manifest_v2 WHERE action_id=?', (identity,))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute('INSERT OR REPLACE INTO routine_action_manifest_v2 SELECT * FROM routine_action_manifest_v2 WHERE action_id=?', (identity,))
    with pytest.raises(ValueError):
        manifest.issue(conn, key=key, **{**expected, 'action': 'arbitrary_tool'})


def test_schema_and_issue_roll_back_together_without_touching_legacy():
    conn = sqlite3.connect(':memory:')
    conn.execute('CREATE TABLE legacy_intent (id TEXT)')
    conn.commit()
    conn.execute('BEGIN IMMEDIATE')
    manifest.install(conn)
    manifest.issue(conn, key=b'x' * 32, principal='owner', workspace='workspace', session_id='chat',
                   session_epoch=1, run_id='visible-' + 'a' * 32, source_message_id='message-' + 'b' * 32,
                   source_digest='d' * 64, call_digest='c' * 64, action='archive', routine_id='routine', generation=1, revision=1, expires=1000.0)
    conn.rollback()
    assert conn.execute("SELECT 1 FROM sqlite_master WHERE name='routine_action_manifest_v2'").fetchone() is None
    assert conn.execute("SELECT 1 FROM sqlite_master WHERE name='legacy_intent'").fetchone() is not None


def test_outbox_replace_cannot_remove_another_actions_event():
    conn = sqlite3.connect(':memory:')
    conn.execute('BEGIN IMMEDIATE')
    manifest.install(conn)
    conn.execute("INSERT INTO routine_action_outbox_v2 VALUES ('first', 'event', 'archived')")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT OR REPLACE INTO routine_action_outbox_v2 VALUES ('second', 'event', 'archived')")
    assert conn.execute('SELECT action_id FROM routine_action_outbox_v2').fetchall() == [('first',)]


def test_concurrent_retries_share_one_manifest(tmp_path):
    import concurrent.futures
    path = tmp_path / 'actions.sqlite'
    with sqlite3.connect(path) as conn:
        conn.execute('BEGIN IMMEDIATE')
        manifest.install(conn)
    expected = dict(principal='owner', workspace='workspace', session_id='chat', session_epoch=9,
                    run_id='visible-' + 'a' * 32, source_message_id='message-' + 'b' * 32, source_digest='d' * 64, call_digest='c' * 64,
                    action='archive', routine_id='routine', generation=3, revision=1, expires=1000.0)
    def issue(_):
        with sqlite3.connect(path, timeout=5) as conn:
            conn.execute('BEGIN IMMEDIATE')
            return manifest.issue(conn, key=b'x' * 32, **expected)
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        identities = list(pool.map(issue, range(16)))
    assert len(set(identities)) == 1
    with sqlite3.connect(path) as conn:
        assert conn.execute('SELECT count(*) FROM routine_action_manifest_v2').fetchone()[0] == 1


@pytest.mark.parametrize('approved', [True, False])
def test_archive_producer_requires_verified_run_scope_and_creates_one_source(isolated_runtime, monkeypatch, approved):
    from core.identity import user_db, workspace_context
    from core.runtime import db_core, db_routines
    issue_token = _canonical_test_token
    from core.services import attachment_authorization, chat_sessions, keyring_store, routine_mutation_generation
    from core.services import routine_pause_run_scope as run_scope, routine_pause_transaction as pause
    from core.services.routine_action_prepare_v2 import prepare_archive
    from core.services.routine_action_decide_v2 import decide
    from core.services.tool_execution_trace import bind_execution
    from core.tools.tool_scoping import tool_scope
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'z' * 64)
    monkeypatch.setattr(keyring_store, 'get_user_key', lambda owner: b'x' * 32)
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    monkeypatch.setattr(keyring_store, 'read_existing_headless_user_key', lambda *args, **kwargs: b'x' * 32)
    user = user_db.create_user(email='action-archive@example.test', name='A', password='password123', role='owner')
    ctx = workspace_context.set_context(user_id=user['user_id'], workspace_name=user['workspace'], role='owner')
    credential = attachment_authorization.bind_verified_principal(issue_token(user_id=user['user_id'], role='owner')['token'])
    try:
        sid = chat_sessions.create_chat_session()['id']
        rid = db_routines.create_routine(owner_user_id=user['user_id'], access_scope='user_private', name='A',
            instruction=b'PRIVATE_SENTINEL', capability_scope='chat', trigger_kind='manual', trigger_config={},
            permission_policy={}, delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={},
            workspace_name=user['workspace'])['routine_id']
        db_routines.transition_routine(rid, to_status='paused')
        routine_mutation_generation.install()
        pause.install()
        db_core.set_runtime_state_value('routine_pause_approval_pilot', True)
        db_core.set_runtime_state_value('tool_client_projection_pilot', True)
        db_core.set_runtime_state_value('chat_crypto_v2_write_pilot', True)
        with pause._connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            manifest.install(conn)
            conn.commit()
        with pytest.raises(PermissionError):
            prepare_archive(rid)
        token = run_scope.current.set(run_scope.capture(sid))
        try:
            with tool_scope('chat'), bind_execution('archive-call', None, run_id='visible-' + 'e' * 32,
                                                    session_id=sid, tool_name='prepare_routine_archive'):
                action = prepare_archive(rid)
                assert prepare_archive(rid) == action
                with pytest.raises((ValueError, PermissionError)):
                    prepare_archive('other-routine')
                import time
                now = time.time
                with monkeypatch.context() as elapsed:
                    elapsed.setattr(time, 'time', lambda: now() + 601)
                    with pytest.raises(PermissionError):
                        prepare_archive(rid)
        finally:
            run_scope.current.reset(token)
        with pause._connect() as conn:
            assert conn.execute('SELECT count(*) FROM routine_action_manifest_v2').fetchone()[0] == 1
            assert conn.execute("SELECT count(*) FROM chat_messages WHERE role='approval_request'").fetchone()[0] == 1
        assert db_routines.get_routine(rid)['status'] == 'paused'
        with monkeypatch.context() as broken_source:
            broken_source.setattr(pause, '_source_matches', lambda *args: False)
            with pytest.raises(PermissionError):
                decide(action, approved=approved)
        if approved:
            with monkeypatch.context() as stale:
                stale.setattr(routine_mutation_generation, 'current', lambda *args: -1)
                with pytest.raises(PermissionError):
                    decide(action, approved=True)
            # The bearer expires after the SQL mutation, before commit: both
            # the routine and the outbox/receipt must roll back together.
            import types
            from core.services import routine_action_decide_v2
            instant = time.time()
            times = iter((instant, instant + 10**9))
            with monkeypatch.context() as expired:
                expired.setattr(routine_action_decide_v2, 'time', types.SimpleNamespace(time=lambda: next(times)))
                with pytest.raises(PermissionError):
                    decide(action, approved=True)
            assert db_routines.get_routine(rid)['status'] == 'paused'
        with pause._connect() as conn:
            assert conn.execute('SELECT count(*) FROM routine_action_receipt_v2').fetchone()[0] == 0
            assert conn.execute('SELECT count(*) FROM routine_action_outbox_v2').fetchone()[0] == 0
        import concurrent.futures
        import contextvars
        expected = 'delivered' if approved else 'denied'
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            futures = [pool.submit(contextvars.copy_context().run, decide, action, approved=approved) for _ in range(24)]
            assert [future.result() for future in futures] == [expected] * 24
        assert decide(action, approved=not approved) == 'conflict'
        assert db_routines.get_routine(rid)['status'] == ('archived' if approved else 'paused')
        with pause._connect() as conn:
            assert conn.execute('SELECT count(*) FROM routine_action_receipt_v2').fetchone()[0] == 1
            assert conn.execute('SELECT count(*) FROM routine_action_outbox_v2').fetchone()[0] == int(approved)
            with pytest.raises(sqlite3.IntegrityError):
                conn.execute('UPDATE routine_action_receipt_v2 SET outcome=? WHERE action_id=?', ('delivered', action))
    finally:
        attachment_authorization.reset_verified_principal(credential)
        workspace_context.reset_context(ctx)


def _canonical_test_token(*, user_id, **kwargs):
    from core.runtime.db_core import connect
    from core.runtime.jarvisx_auth import issue_token
    with connect() as conn:
        row = conn.execute('SELECT id FROM users WHERE user_id=? AND deleted_at IS NULL', (user_id,)).fetchone()
    if not row:
        raise ValueError('test account unavailable')
    return issue_token(user_id=user_id, canonical_generation=int(row[0]), **kwargs)
