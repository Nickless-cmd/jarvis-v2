"""Durable terminal tickets carry no raw bearer, nonce or surface text."""
import multiprocessing
import os
import sqlite3
import time

import pytest

from core.services.flade_render_ack_state import RunScope, Ticket


def _record_then_crash(auth, scope, connection, ticket, broker):
    from core.services.flade_ack_authority import record_scoped
    result = record_scoped(auth, scope, connection, ticket, 'rendered', broker)
    os._exit(0 if result == 'accepted' else 1)


def _crash_before_observation_commit(auth, scope, connection, ticket, broker):
    from core.services.flade_ack_authority import record_scoped
    original_connect = sqlite3.connect
    class CrashOnCommit:
        def __init__(self, conn):
            self.conn = conn
        def __getattr__(self, name):
            return getattr(self.conn, name)
        def commit(self):
            os._exit(0)
    def connect(*args, **kwargs):
        conn = original_connect(*args, **kwargs)
        return CrashOnCommit(conn) if kwargs.get('isolation_level', 'default') is None else conn
    sqlite3.connect = connect
    record_scoped(auth, scope, connection, ticket, 'rendered', broker)
    os._exit(1)


def _crash_after_observation_commit(auth, scope, connection, ticket, broker):
    from core.services.flade_ack_authority import record_scoped
    original_connect = sqlite3.connect
    class CrashAfterCommit:
        def __init__(self, conn):
            self.conn = conn
        def __getattr__(self, name):
            return getattr(self.conn, name)
        def commit(self):
            self.conn.commit()
            os._exit(0)
    def connect(*args, **kwargs):
        conn = original_connect(*args, **kwargs)
        return CrashAfterCommit(conn) if kwargs.get('isolation_level', 'default') is None else conn
    sqlite3.connect = connect
    record_scoped(auth, scope, connection, ticket, 'render_failed', broker)
    os._exit(1)


def _read_in_fresh_process(path, scope, connection, ticket, result):
    from core.services.flade_late_tickets import lookup_locked
    with sqlite3.connect(path) as conn:
        result.put(lookup_locked(conn, scope, connection, ticket, now=time.time()))


def _canonical_scope(name):
    from core.identity import user_db
    from core.runtime import db_core
    user = user_db.create_user(email=f'{name}@example.test', name='render', password='synthetic-password')
    session = f'synthetic-{name}'
    with db_core.connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?, 'x', 'x', 'x', ?)", (session, user['user_id']))
    return RunScope(user['user_id'], user['workspace'], session, 'run')


def test_terminal_ticket_survives_process_restart_and_disconnect_revokes(isolated_runtime, monkeypatch):
    from core.runtime import db_core
    from core.services.flade_late_tickets import capture_generation, initialize, issue, finish

    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    scope = _canonical_scope('restart')
    ticket = Ticket('surface', 1, 'secret-nonce')
    initialize()
    assert issue(scope, 'connection', ticket, 'a' * 64, expected_generation=capture_generation(scope))
    assert finish(scope, 'connection', terminal=True)
    queue = multiprocessing.Queue()
    child = multiprocessing.Process(target=_read_in_fresh_process,
        args=(str(db_core.DB_PATH), scope, 'connection', ticket, queue))
    child.start()
    child.join(3)
    tag = queue.get(timeout=1)
    assert child.exitcode == 0 and tag and tag != 'a' * 64
    disconnected = Ticket('other', 1, 'other-secret-nonce')
    assert issue(scope, 'closed-connection', disconnected, 'b' * 64, expected_generation=capture_generation(scope))
    assert finish(scope, 'closed-connection', terminal=False)
    child = multiprocessing.Process(target=_read_in_fresh_process,
        args=(str(db_core.DB_PATH), scope, 'closed-connection', disconnected, queue))
    child.start()
    child.join(3)
    assert child.exitcode == 0 and queue.get(timeout=1) is None
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        rows = conn.execute('SELECT * FROM flade_late_tickets').fetchall()
    assert 'secret-nonce' not in repr(rows) and 'a' * 64 not in repr(rows)


def test_scope_expiry_and_session_deletion_fail_closed(isolated_runtime, monkeypatch):
    from core.runtime import db_core
    from core.services import chat_sessions
    from core.services.flade_late_tickets import capture_generation, initialize, issue, finish, lookup_locked, prune_expired
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    scope = _canonical_scope('expiry')
    session = scope.session
    ticket = Ticket('surface', 1, 'secret-nonce')
    initialize()
    assert issue(scope, 'connection', ticket, 'a' * 64, expected_generation=capture_generation(scope))
    assert finish(scope, 'connection', terminal=True)
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        assert lookup_locked(conn, RunScope('foreign', 'w', session, 'run'), 'connection', ticket, now=time.time()) is None
        assert lookup_locked(conn, scope, 'connection', Ticket('surface', 1, 'wrong'), now=time.time()) is None
        conn.execute('UPDATE flade_late_tickets SET expires=?', (time.time() - 1,))
    assert prune_expired() == 1
    assert issue(scope, 'connection', ticket, 'a' * 64, expected_generation=capture_generation(scope))
    assert chat_sessions.delete_chat_session(session)
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        assert conn.execute('SELECT COUNT(*) FROM flade_late_tickets').fetchone()[0] == 0


def test_surface_tag_is_scoped_and_key_rotation_fails_closed(monkeypatch):
    from core.services.flade_late_tickets import surface_tag
    scope = RunScope('p', 'w', 'session', 'run')
    other = RunScope('p', 'w', 'other-session', 'run')
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    tag = surface_tag(scope, 'a' * 64)
    assert tag != surface_tag(other, 'a' * 64)
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-other-test-signing-secret')
    assert tag != surface_tag(scope, 'a' * 64)


def test_user_soft_delete_removes_ticket(isolated_runtime, monkeypatch):
    from core.runtime import db_core
    from core.services.flade_late_tickets import capture_generation, initialize, issue
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    scope = _canonical_scope('deactivate')
    initialize()
    assert issue(scope, 'connection', Ticket('surface', 1, 'secret-nonce'), 'a' * 64, expected_generation=capture_generation(scope))
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        conn.execute('UPDATE users SET deleted_at=? WHERE user_id=?', ('synthetic', scope.principal))
        assert conn.execute('SELECT COUNT(*) FROM flade_late_tickets').fetchone()[0] == 0


def test_scoped_ticket_cannot_be_issued_after_delete_and_recreate(isolated_runtime, monkeypatch):
    from core.identity import user_db
    from core.runtime import db_core
    from core.services.flade_late_tickets import capture_generation, initialize, issue
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    user = user_db.create_user(email='ticket-generation@example.test', name='render', password='synthetic-password')
    scope = RunScope(user['user_id'], user['workspace'], 'synthetic-ticket-session', 'run')
    initialize()
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?, 'x', 'x', 'x', ?)", (scope.session, scope.principal))
        generation = conn.execute('SELECT id FROM chat_sessions WHERE session_id=?', (scope.session,)).fetchone()[0]
    stamp = capture_generation(scope)
    assert stamp is not None and stamp.generation == generation
    assert not issue(scope, 'unscoped', Ticket('surface', 1, 'secret-nonce'), 'a' * 64)
    assert issue(scope, 'before-delete', Ticket('surface', 1, 'secret-nonce'), 'a' * 64,
                 expected_generation=stamp)
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        conn.execute('DELETE FROM chat_sessions WHERE session_id=?', (scope.session,))
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?, 'x', 'x', 'x', ?)", (scope.session, scope.principal))
    assert not issue(scope, 'connection', Ticket('surface', 1, 'secret-nonce'), 'a' * 64,
                     expected_generation=stamp)
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        assert conn.execute('SELECT COUNT(*) FROM flade_late_tickets').fetchone()[0] == 0


def test_scoped_ticket_rejects_tombstone_and_writer_contention(isolated_runtime, monkeypatch):
    from core.identity import user_db
    from core.runtime import db_core
    from core.services.flade_late_tickets import capture_generation, initialize, issue
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    user = user_db.create_user(email='ticket-contention@example.test', name='render', password='synthetic-password')
    scope = RunScope(user['user_id'], user['workspace'], 'synthetic-locked-session', 'run')
    initialize()
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?, 'x', 'x', 'x', ?)", (scope.session, scope.principal))
    generation = capture_generation(scope)
    assert generation is not None
    ticket = Ticket('surface', 1, 'secret-nonce')
    with sqlite3.connect(str(db_core.DB_PATH), isolation_level=None) as deletion:
        deletion.execute('BEGIN IMMEDIATE')
        deletion.execute('UPDATE users SET deleted_at=? WHERE user_id=?', ('synthetic', scope.principal))
        # A concurrent issuer must neither bypass the write lock nor write a row.
        assert not issue(scope, 'connection', ticket, 'a' * 64, expected_generation=generation)
        deletion.commit()
    assert capture_generation(scope) is None
    assert not issue(scope, 'connection', ticket, 'a' * 64, expected_generation=generation)
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        assert conn.execute('SELECT COUNT(*) FROM flade_late_tickets').fetchone()[0] == 0


def test_authority_changes_revoke_tickets_even_if_values_are_restored(isolated_runtime, monkeypatch):
    from core.runtime import db_core
    from core.services.flade_late_tickets import capture_generation, initialize, issue
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    scope = _canonical_scope('authority-change')
    initialize()
    generation = capture_generation(scope)
    assert issue(scope, 'connection', Ticket('surface', 1, 'secret-nonce'), 'a' * 64,
                 expected_generation=generation)
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        conn.execute('UPDATE chat_sessions SET owner_user_id=? WHERE session_id=?', ('foreign', scope.session))
        conn.execute('UPDATE chat_sessions SET owner_user_id=? WHERE session_id=?', (scope.principal, scope.session))
        assert conn.execute('SELECT COUNT(*) FROM flade_late_tickets').fetchone()[0] == 0
    generation = capture_generation(scope)
    assert issue(scope, 'connection', Ticket('surface', 1, 'secret-nonce'), 'a' * 64,
                 expected_generation=generation)
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        conn.execute('UPDATE users SET workspace=? WHERE user_id=?', ('foreign', scope.principal))
        conn.execute('UPDATE users SET workspace=? WHERE user_id=?', (scope.workspace, scope.principal))
        assert conn.execute('SELECT COUNT(*) FROM flade_late_tickets').fetchone()[0] == 0
    generation = capture_generation(scope)
    assert issue(scope, 'connection', Ticket('surface', 1, 'secret-nonce'), 'a' * 64,
                 expected_generation=generation)
    with sqlite3.connect(str(db_core.DB_PATH), isolation_level=None) as conn:
        role = conn.execute('SELECT role FROM users WHERE user_id=?', (scope.principal,)).fetchone()[0]
        conn.execute('BEGIN IMMEDIATE')
        conn.execute('UPDATE users SET role=? WHERE user_id=?', ('foreign', scope.principal))
        assert conn.execute('SELECT COUNT(*) FROM flade_late_tickets').fetchone()[0] == 0
        conn.rollback()
        assert conn.execute('SELECT role FROM users WHERE user_id=?', (scope.principal,)).fetchone()[0] == role
        assert conn.execute('SELECT COUNT(*) FROM flade_late_tickets').fetchone()[0] == 1
        conn.execute('UPDATE users SET role=? WHERE user_id=?', ('foreign', scope.principal))
        conn.execute('UPDATE users SET role=? WHERE user_id=?', (role, scope.principal))
        assert conn.execute('SELECT COUNT(*) FROM flade_late_tickets').fetchone()[0] == 0




@pytest.mark.parametrize('change', ['owner', 'workspace', 'role', 'user_id', 'session_id', 'row_id'])
def test_authority_aba_before_issue_invalidates_captured_stamp(isolated_runtime, monkeypatch, change):
    from core.runtime import db_core
    from core.services.flade_late_tickets import capture_generation, initialize, issue
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    scope = _canonical_scope('authority-aba')
    initialize()
    stamp = capture_generation(scope)
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        if change == 'owner':
            conn.execute('UPDATE chat_sessions SET owner_user_id=? WHERE session_id=?', ('foreign', scope.session))
            conn.execute('UPDATE chat_sessions SET owner_user_id=? WHERE session_id=?', (scope.principal, scope.session))
        elif change == 'session_id':
            conn.execute('UPDATE chat_sessions SET session_id=? WHERE session_id=?', ('foreign', scope.session))
            conn.execute('UPDATE chat_sessions SET session_id=? WHERE session_id=?', (scope.session, 'foreign'))
        elif change == 'row_id':
            original = conn.execute('SELECT id FROM chat_sessions WHERE session_id=?', (scope.session,)).fetchone()[0]
            conn.execute('UPDATE chat_sessions SET id=? WHERE session_id=?', (original + 10000, scope.session))
            conn.execute('UPDATE chat_sessions SET id=? WHERE session_id=?', (original, scope.session))
        elif change == 'user_id':
            conn.execute('UPDATE users SET user_id=? WHERE user_id=?', ('foreign', scope.principal))
            conn.execute('UPDATE users SET user_id=? WHERE user_id=?', (scope.principal, 'foreign'))
        else:
            original = conn.execute(f'SELECT {change} FROM users WHERE user_id=?', (scope.principal,)).fetchone()[0]
            conn.execute(f'UPDATE users SET {change}=? WHERE user_id=?', ('foreign', scope.principal))
            conn.execute(f'UPDATE users SET {change}=? WHERE user_id=?', (original, scope.principal))
    assert not issue(scope, 'connection', Ticket('surface', 1, 'secret-nonce'), 'a' * 64,
                     expected_generation=stamp)


@pytest.mark.parametrize('table', ['users', 'chat_sessions'])
def test_replace_same_identity_cannot_restore_old_ticket(isolated_runtime, monkeypatch, table):
    from core.runtime import db_core
    from core.services.flade_late_tickets import capture_generation, initialize, issue, finish, lookup_locked
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    scope = _canonical_scope('replace-' + table)
    ticket = Ticket('surface', 1, 'secret-nonce')
    initialize()
    assert issue(scope, 'connection', ticket, 'a' * 64, expected_generation=capture_generation(scope))
    assert finish(scope, 'connection', terminal=True)
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        conn.execute('PRAGMA recursive_triggers=OFF')
        column, value = ('user_id', scope.principal) if table == 'users' else ('session_id', scope.session)
        columns = [row[1] for row in conn.execute('PRAGMA table_info(' + table + ')')]
        row = conn.execute('SELECT * FROM ' + table + ' WHERE ' + column + '=?', (value,)).fetchone()
        try:
            conn.execute('INSERT OR REPLACE INTO ' + table + ' (' + ','.join(columns) + ') VALUES (' + ','.join('?' for _ in row) + ')', row)
        except sqlite3.IntegrityError:
            return  # the shared installation may reject replacement outright
        assert lookup_locked(conn, scope, 'connection', ticket, now=time.time()) is None


def test_retained_ticket_observations_are_partial_idempotent_and_deleted(isolated_runtime, monkeypatch):
    from core.runtime import db_core, jarvisx_auth
    from core.services.canonical_token_authority import active_generation
    from core.services.flade_ack_authority import record_scoped
    from core.services.flade_ack_connections import AckConnections
    from core.services.flade_late_tickets import capture_generation, initialize, issue, finish
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    scope = _canonical_scope('observations')
    initialize()
    auth = 'Bearer ' + jarvisx_auth.issue_token(user_id=scope.principal, role='member', canonical_generation=active_generation(scope.principal))['token']
    broker = AckConnections()
    connection = broker.open(scope)
    rendered = broker.offer(connection, 'rendered-surface', 1)
    unknown = broker.offer(connection, 'unknown-surface', 1)
    stamp = capture_generation(scope)
    assert issue(scope, connection, rendered, 'a' * 64, expected_generation=stamp)
    assert issue(scope, connection, unknown, 'b' * 64, expected_generation=stamp)
    assert record_scoped(auth, scope, connection, Ticket(unknown.surface_id, 1, 'forged-nonce'), 'rendered', broker) == 'rejected'
    assert record_scoped(auth, scope, connection, rendered, 'rendered', broker) == 'accepted'
    assert record_scoped(auth, scope, connection, rendered, 'rendered', broker) == 'duplicate'
    assert finish(scope, connection, terminal=True)
    assert finish(scope, connection, terminal=True)
    broker.close(connection)
    assert record_scoped(auth, scope, connection, unknown, 'rendered', broker) == 'rejected'
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        from core.services.flade_ack_observation import retained_cohort_locked
        from dataclasses import replace
        conn.execute('BEGIN')
        snapshot = retained_cohort_locked(conn, scope)
        assert snapshot == {'coverage': 'partial', 'total_offers': None, 'retained': 2,
                            'client_reports': {'unknown': 1, 'rendered': 1, 'interactive_ready': 0, 'render_failed': 0}}
        assert retained_cohort_locked(conn, replace(scope, principal='foreign'))['retained'] == 0
        assert 'secret-nonce' not in repr(snapshot) and 'rendered-surface' not in repr(snapshot)
        rows = conn.execute('SELECT surface_id, observation FROM flade_late_tickets WHERE session_id=? ORDER BY surface_id', (scope.session,)).fetchall()
        assert rows == [('rendered-surface', 'rendered'), ('unknown-surface', 'unknown')]
        conn.execute('UPDATE flade_late_tickets SET expires=0 WHERE session_id=? AND surface_id=?', (scope.session, 'unknown-surface'))
        assert retained_cohort_locked(conn, scope)['retained'] == 1
        conn.execute('DELETE FROM chat_sessions WHERE session_id=?', (scope.session,))
        assert not conn.execute('SELECT 1 FROM flade_late_tickets WHERE session_id=?', (scope.session,)).fetchone()


def test_committed_observation_survives_abrupt_producer_exit(isolated_runtime, monkeypatch):
    from core.runtime import db_core, jarvisx_auth
    from core.services.canonical_token_authority import active_generation
    from core.services.flade_ack_connections import AckConnections
    from core.services.flade_late_tickets import capture_generation, initialize, issue
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    scope = _canonical_scope('observation-crash')
    initialize()
    auth = 'Bearer ' + jarvisx_auth.issue_token(user_id=scope.principal, role='member', canonical_generation=active_generation(scope.principal))['token']
    broker = AckConnections()
    connection = broker.open(scope)
    ticket = broker.offer(connection, 'surface', 1)
    assert issue(scope, connection, ticket, 'a' * 64, expected_generation=capture_generation(scope))
    process = multiprocessing.get_context('fork').Process(target=_record_then_crash, args=(auth, scope, connection, ticket, broker))
    process.start()
    process.join(5)
    assert process.exitcode == 0
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        assert conn.execute('SELECT observation FROM flade_late_tickets WHERE session_id=?', (scope.session,)).fetchone() == ('rendered',)


def test_process_exit_before_observation_commit_leaves_unknown(isolated_runtime, monkeypatch):
    from core.runtime import db_core, jarvisx_auth
    from core.services.canonical_token_authority import active_generation
    from core.services.flade_ack_connections import AckConnections
    from core.services.flade_late_tickets import capture_generation, initialize, issue
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    scope = _canonical_scope('observation-crash-before-commit')
    initialize()
    auth = 'Bearer ' + jarvisx_auth.issue_token(user_id=scope.principal, role='member', canonical_generation=active_generation(scope.principal))['token']
    broker = AckConnections()
    connection = broker.open(scope)
    ticket = broker.offer(connection, 'surface', 1)
    assert issue(scope, connection, ticket, 'a' * 64, expected_generation=capture_generation(scope))
    process = multiprocessing.get_context('fork').Process(target=_crash_before_observation_commit, args=(auth, scope, connection, ticket, broker))
    process.start()
    process.join(5)
    assert process.exitcode == 0
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        assert conn.execute('SELECT observation FROM flade_late_tickets WHERE session_id=?', (scope.session,)).fetchone() == ('unknown',)


def test_exit_after_observation_commit_does_not_prove_recovery(isolated_runtime, monkeypatch):
    from core.runtime import db_core, jarvisx_auth
    from core.services.canonical_token_authority import active_generation
    from core.services.flade_ack_connections import AckConnections
    from core.services.flade_late_tickets import capture_generation, initialize, issue
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    scope = _canonical_scope('observation-crash-after-commit')
    initialize()
    auth = 'Bearer ' + jarvisx_auth.issue_token(user_id=scope.principal, role='member', canonical_generation=active_generation(scope.principal))['token']
    broker = AckConnections()
    connection = broker.open(scope)
    ticket = broker.offer(connection, 'surface', 1)
    assert issue(scope, connection, ticket, 'a' * 64, expected_generation=capture_generation(scope))
    process = multiprocessing.get_context('fork').Process(target=_crash_after_observation_commit, args=(auth, scope, connection, ticket, broker))
    process.start()
    process.join(5)
    assert process.exitcode == 0
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        assert conn.execute('SELECT observation FROM flade_late_tickets WHERE session_id=?', (scope.session,)).fetchone() == ('render_failed',)
    assert broker.consume_failure(scope, {'surface'}) is None


def test_observation_failure_stays_unknown_and_retry_repairs_it(isolated_runtime, monkeypatch):
    from core.runtime import db_core, jarvisx_auth
    from core.services import flade_late_tickets
    from core.services.canonical_token_authority import active_generation
    from core.services.flade_ack_connections import AckConnections
    from core.services.flade_ack_authority import record_scoped
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    scope = _canonical_scope('observation-rollback')
    flade_late_tickets.initialize()
    auth = 'Bearer ' + jarvisx_auth.issue_token(user_id=scope.principal, role='member', canonical_generation=active_generation(scope.principal))['token']
    broker = AckConnections()
    connection = broker.open(scope)
    ticket = broker.offer(connection, 'surface', 1)
    assert flade_late_tickets.issue(scope, connection, ticket, 'a' * 64, expected_generation=flade_late_tickets.capture_generation(scope))
    real_hash = flade_late_tickets._nonce_hash
    calls = [0]
    def fail_copy(_):
        calls[0] += 1
        if calls[0] == 1:
            return real_hash(_)
        raise RuntimeError('synthetic observation failure')
    monkeypatch.setattr(flade_late_tickets, '_nonce_hash', fail_copy)
    assert record_scoped(auth, scope, connection, ticket, 'rendered', broker) == 'rejected'
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        assert conn.execute('SELECT observation FROM flade_late_tickets WHERE session_id=?', (scope.session,)).fetchone() == ('unknown',)
    monkeypatch.setattr(flade_late_tickets, '_nonce_hash', real_hash)
    assert record_scoped(auth, scope, connection, ticket, 'rendered', broker) == 'accepted'
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        assert conn.execute('SELECT observation FROM flade_late_tickets WHERE session_id=?', (scope.session,)).fetchone() == ('rendered',)


def test_failed_observation_commit_does_not_publish_failure_to_recovery(isolated_runtime, monkeypatch):
    """Failed durable publication must not expose a failed render."""
    from core.runtime import db_core, jarvisx_auth
    from core.services import flade_late_tickets
    from core.services.canonical_token_authority import active_generation
    from core.services.flade_ack_connections import AckConnections
    from core.services.flade_ack_authority import record_scoped
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    scope = _canonical_scope('failure-observation-rollback')
    flade_late_tickets.initialize()
    auth = 'Bearer ' + jarvisx_auth.issue_token(user_id=scope.principal, role='member', canonical_generation=active_generation(scope.principal))['token']
    broker = AckConnections()
    connection = broker.open(scope)
    ticket = broker.offer(connection, 'surface', 1)
    assert flade_late_tickets.issue(scope, connection, ticket, 'a' * 64, expected_generation=flade_late_tickets.capture_generation(scope))
    real_hash = flade_late_tickets._nonce_hash
    calls = [0]
    def fail_copy(value):
        calls[0] += 1
        if calls[0] == 1:
            return real_hash(value)
        raise RuntimeError('synthetic observation failure')
    monkeypatch.setattr(flade_late_tickets, '_nonce_hash', fail_copy)
    assert record_scoped(auth, scope, connection, ticket, 'render_failed', broker) == 'rejected'
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        assert conn.execute('SELECT observation FROM flade_late_tickets WHERE session_id=?', (scope.session,)).fetchone() == ('unknown',)
    assert broker.consume_failure(scope, {'surface'}) is None


def test_recovery_waits_for_observation_commit(isolated_runtime, monkeypatch):
    import threading
    from concurrent.futures import ThreadPoolExecutor
    from core.runtime import jarvisx_auth
    from core.services import flade_late_tickets
    from core.services.canonical_token_authority import active_generation
    from core.services.flade_ack_connections import AckConnections
    from core.services.flade_ack_authority import record_scoped
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    scope = _canonical_scope('observation-lock')
    flade_late_tickets.initialize()
    auth = 'Bearer ' + jarvisx_auth.issue_token(user_id=scope.principal, role='member', canonical_generation=active_generation(scope.principal))['token']
    broker = AckConnections()
    connection = broker.open(scope)
    ticket = broker.offer(connection, 'surface', 1)
    assert flade_late_tickets.issue(scope, connection, ticket, 'a' * 64, expected_generation=flade_late_tickets.capture_generation(scope))
    entered, release, attempted = threading.Event(), threading.Event(), threading.Event()
    real_hash, calls = flade_late_tickets._nonce_hash, [0]
    def blocking_hash(value):
        calls[0] += 1
        if calls[0] == 2:
            entered.set()
            assert release.wait(5)
        return real_hash(value)
    def consume():
        attempted.set()
        return broker.consume_failure(scope, {'surface'})
    monkeypatch.setattr(flade_late_tickets, '_nonce_hash', blocking_hash)
    with ThreadPoolExecutor(max_workers=2) as pool:
        report = pool.submit(record_scoped, auth, scope, connection, ticket, 'render_failed', broker)
        try:
            assert entered.wait(5)
            recovery = pool.submit(consume)
            assert attempted.wait(5)
            assert not recovery.done()
        finally:
            release.set()
        assert report.result(timeout=5) == 'accepted'
        assert recovery.result(timeout=5) == 'surface'


@pytest.mark.parametrize('outcome', ['rendered', 'render_failed'])
@pytest.mark.parametrize('change', ['owner', 'workspace', 'session_id', 'user_id'])
def test_active_offer_cannot_survive_session_owner_aba(isolated_runtime, monkeypatch, outcome, change):
    from core.runtime import db_core, jarvisx_auth
    from core.services import flade_late_tickets
    from core.services.canonical_token_authority import active_generation
    from core.services.flade_ack_connections import AckConnections
    from core.services.flade_ack_authority import record_scoped
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    scope = _canonical_scope('active-owner-aba')
    flade_late_tickets.initialize()
    auth = 'Bearer ' + jarvisx_auth.issue_token(user_id=scope.principal, role='member', canonical_generation=active_generation(scope.principal))['token']
    broker = AckConnections()
    connection = broker.open(scope)
    ticket = broker.offer(connection, 'surface', 1)
    assert flade_late_tickets.issue(scope, connection, ticket, 'a' * 64, expected_generation=flade_late_tickets.capture_generation(scope))
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        if change == 'owner':
            conn.execute('UPDATE chat_sessions SET owner_user_id=? WHERE session_id=?', ('foreign', scope.session))
            conn.execute('UPDATE chat_sessions SET owner_user_id=? WHERE session_id=?', (scope.principal, scope.session))
        elif change == 'session_id':
            conn.execute('UPDATE chat_sessions SET session_id=? WHERE session_id=?', ('foreign', scope.session))
            conn.execute('UPDATE chat_sessions SET session_id=? WHERE session_id=?', (scope.session, 'foreign'))
        elif change == 'user_id':
            conn.execute('UPDATE users SET user_id=? WHERE user_id=?', ('foreign', scope.principal))
            conn.execute('UPDATE users SET user_id=? WHERE user_id=?', (scope.principal, 'foreign'))
        else:
            conn.execute('UPDATE users SET workspace=? WHERE user_id=?', ('foreign', scope.principal))
            conn.execute('UPDATE users SET workspace=? WHERE user_id=?', (scope.workspace, scope.principal))
    assert record_scoped(auth, scope, connection, ticket, outcome, broker) == 'rejected'
    assert broker.consume_failure(scope, {'surface'}) is None


def test_legacy_or_old_worker_ticket_without_generation_is_unknown(isolated_runtime, monkeypatch):
    from core.runtime import db_core
    from core.services.flade_late_tickets import capture_generation, initialize, issue, finish, lookup_locked
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    scope = _canonical_scope('legacy-generation')
    ticket = Ticket('surface', 1, 'secret-nonce')
    initialize()
    assert issue(scope, 'connection', ticket, 'a' * 64, expected_generation=capture_generation(scope))
    assert finish(scope, 'connection', terminal=True)
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        assert lookup_locked(conn, scope, 'connection', ticket, now=time.time())
        conn.execute('UPDATE flade_late_tickets SET session_generation=NULL WHERE session_id=?', (scope.session,))
        assert lookup_locked(conn, scope, 'connection', ticket, now=time.time()) is None


def test_legacy_ticket_table_migrates_without_promoting_old_rows(isolated_runtime, monkeypatch):
    import hashlib
    from core.runtime import db_core
    from core.services.flade_late_tickets import initialize, lookup_locked, surface_tag
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    scope = _canonical_scope('legacy-migration')
    ticket = Ticket('surface', 1, 'secret-nonce')
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        conn.execute('''CREATE TABLE flade_late_tickets (
            principal TEXT NOT NULL, workspace TEXT NOT NULL, session_id TEXT NOT NULL, run_id TEXT NOT NULL,
            producer_run TEXT NOT NULL, connection_id TEXT NOT NULL, surface_id TEXT NOT NULL,
            revision INTEGER NOT NULL, nonce_hash BLOB NOT NULL, surface_hash TEXT NOT NULL,
            terminal INTEGER NOT NULL DEFAULT 0, followup_id TEXT NOT NULL DEFAULT '', expires REAL NOT NULL,
            PRIMARY KEY (connection_id, surface_id, revision))''')
        conn.execute('INSERT INTO flade_late_tickets VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                     (scope.principal, scope.workspace, scope.session, scope.run, scope.run, 'connection',
                      ticket.surface_id, ticket.revision, hashlib.sha256(ticket.nonce.encode()).digest(),
                      surface_tag(scope, 'a' * 64), 1, '', time.time() + 60))
    initialize()
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        assert conn.execute('SELECT session_generation FROM flade_late_tickets').fetchone()[0] is None
        assert lookup_locked(conn, scope, 'connection', ticket, now=time.time()) is None

def test_missing_or_unreadable_durable_key_cannot_issue_ticket(isolated_runtime, monkeypatch):
    from core.runtime import secrets
    from core.services.flade_late_tickets import capture_generation, initialize, issue

    scope = _canonical_scope('no-key')
    monkeypatch.delenv('JARVISX_AUTH_SECRET', raising=False)
    monkeypatch.setattr(secrets, 'read_runtime_key', lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError('unavailable')))
    initialize()
    assert not issue(scope, 'connection', Ticket('surface', 1, 'secret-nonce'), 'a' * 64,
                     expected_generation=capture_generation(scope))


def test_surface_tag_uses_same_durable_key_after_process_restart_and_rotates(monkeypatch):
    import os
    import subprocess
    import sys
    from core.services.flade_late_tickets import surface_tag

    scope = RunScope('p', 'w', 'session', 'run')
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    expected = surface_tag(scope, 'a' * 64)
    code = ("from core.services.flade_late_tickets import surface_tag; "
            "from core.services.flade_render_ack_state import RunScope; "
            "print(surface_tag(RunScope('p','w','session','run'), 'a'*64))")
    def child_tag():
        return subprocess.check_output([sys.executable, '-c', code], env=os.environ.copy(), text=True).strip()
    assert child_tag() == expected
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-other-test-signing-secret')
    assert child_tag() != expected


def test_active_recovery_does_not_emit_after_owner_aba(isolated_runtime, monkeypatch):
    from types import SimpleNamespace
    from core.identity import workspace_context
    from core.runtime import db_core, jarvisx_auth
    from core.services import flade_ack_connections, flade_late_tickets, flade_render_ack_state
    from core.services.canonical_token_authority import active_generation
    from core.services.flade_ack_authority import record_scoped
    from core.services.flade_active_recovery import active_render_notice
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    monkeypatch.setattr(flade_render_ack_state, 'enabled', lambda: True)
    scope = _canonical_scope('recovery-owner-aba')
    flade_late_tickets.initialize()
    auth = 'Bearer ' + jarvisx_auth.issue_token(user_id=scope.principal, role='member', canonical_generation=active_generation(scope.principal))['token']
    broker = flade_ack_connections.AckConnections()
    monkeypatch.setattr(flade_ack_connections, 'connections', broker)
    connection = broker.open(scope)
    ticket = broker.offer(connection, 'surface', 1)
    assert flade_late_tickets.issue(scope, connection, ticket, 'a' * 64, expected_generation=flade_late_tickets.capture_generation(scope))
    assert record_scoped(auth, scope, connection, ticket, 'render_failed', broker) == 'accepted'
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        conn.execute('UPDATE chat_sessions SET owner_user_id=? WHERE session_id=?', ('foreign', scope.session))
        conn.execute('UPDATE chat_sessions SET owner_user_id=? WHERE session_id=?', (scope.principal, scope.session))
    run = SimpleNamespace(user_id=scope.principal, session_id=scope.session, run_id=scope.run)
    turn = SimpleNamespace(render_surface_ids={'surface'}, render_surface_fallbacks={'surface':'Private fact'})
    ctx = workspace_context.set_context(workspace_name=scope.workspace, user_id=scope.principal, role='member')
    try:
        assert active_render_notice(run, turn) == '\n\nFladens visning kan ikke bekræftes.'
    finally:
        workspace_context.reset_context(ctx)
