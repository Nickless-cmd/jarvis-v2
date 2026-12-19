"""Atomic pilot authorization against concurrent changes in another process."""
import json
import multiprocessing
import sqlite3
import time

import pytest
from core.services.canonical_token_authority import active_generation
from core.services.flade_ack_connections import AckConnections
from core.services.flade_render_ack_state import RunScope


def _durable_offer(scope, broker, connection, surface):
    from core.services.flade_late_tickets import initialize, capture_generation, issue
    initialize()
    ticket = broker.offer(connection, surface, 1)
    stamp = capture_generation(scope)
    if stamp is not None:
        assert issue(scope, connection, ticket, 'a' * 64, expected_generation=stamp)
    return ticket


def test_unbacked_ram_offer_cannot_authorize_active_report(isolated_runtime, monkeypatch):
    from core.identity import user_db, users, workspace_context
    from core.runtime.jarvisx_auth import issue_token
    from core.services.chat_sessions import create_chat_session
    from core.services.flade_ack_authority import record_scoped
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    user = user_db.create_user(email='unbacked@example.test', name='render', password='synthetic-password')
    uid, workspace = user['user_id'], user['workspace']
    users.add_user(discord_id=uid, name='render', workspace=workspace)
    context = workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member')
    try:
        sid = create_chat_session(title='render')['id']
    finally:
        workspace_context.reset_context(context)
    auth = 'Bearer ' + issue_token(user_id=uid, role='member', canonical_generation=active_generation(uid))['token']
    scope = RunScope(uid, workspace, sid, 'run')
    broker = AckConnections()
    connection = broker.open(scope)
    ticket = broker.offer(connection, 'surface', 1)
    assert record_scoped(auth, scope, connection, ticket, 'render_failed', broker) == 'rejected'
    assert broker.consume_failure(scope, {'surface'}) is None


@pytest.mark.parametrize('replace_account', [False, True])
def test_account_generation_changes_after_token_verification_are_rejected(isolated_runtime, monkeypatch, replace_account):
    from core.identity import user_db, users, workspace_context
    from core.runtime import db_core, jarvisx_auth
    from core.services.chat_sessions import create_chat_session
    from core.services.flade_ack_authority import record_scoped
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    user = user_db.create_user(email='generation-ack@example.test', name='render', password='synthetic-password')
    uid, workspace = user['user_id'], user['workspace']
    users.add_user(discord_id=uid, name='render', workspace=workspace)
    context = workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member')
    try:
        sid = create_chat_session(title='render')['id']
    finally:
        workspace_context.reset_context(context)
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        generation = conn.execute('SELECT id FROM users WHERE user_id=?', (uid,)).fetchone()[0]
    signed = jarvisx_auth.issue_token(user_id=uid, role='member', canonical_generation=generation)
    legacy = jarvisx_auth.issue_token(user_id=uid, role='member')
    scope = RunScope(uid, workspace, sid, 'run')
    broker = AckConnections()
    connection = broker.open(scope)
    ticket = _durable_offer(scope, broker, connection, 'surface')
    assert record_scoped('Bearer ' + legacy['token'], scope, connection, ticket, 'rendered', broker) == 'rejected'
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
    assert record_scoped('Bearer ' + signed['token'], scope, connection, ticket, 'rendered', broker) == 'rejected'


def _change(path, kind, principal, session, jti, start, attempted, complete):
    start.wait(5)
    conn = sqlite3.connect(path, timeout=3)
    attempted.set()
    try:
        if kind == 'revocation':
            conn.execute('INSERT OR REPLACE INTO runtime_state_kv (key,value_json,updated_at) VALUES (?,?,?)',
                         ('revoked_api_tokens', json.dumps([jti]), 'synthetic'))
        elif kind == 'generation':
            conn.execute('UPDATE users SET id=id+10000 WHERE user_id=?', (principal,))
        else:
            conn.execute('UPDATE chat_sessions SET owner_user_id=? WHERE session_id=?', ('changed', session))
        conn.commit()
        complete.set()
    finally:
        conn.close()


@pytest.mark.parametrize('kind', ['revocation', 'owner', 'generation'])
def test_authorization_and_record_are_serialized_against_other_process(isolated_runtime, monkeypatch, kind):
    from core.identity import user_db, users, workspace_context
    from core.runtime import db_core
    from core.runtime.jarvisx_auth import issue_token
    from core.services.chat_sessions import create_chat_session
    from core.services.flade_ack_authority import record_scoped

    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    user = user_db.create_user(email=f'{kind}@example.test', name='render', password='synthetic-password')
    uid, workspace = user['user_id'], user['workspace']
    users.add_user(discord_id=uid, name='render', workspace=workspace)
    ctx = workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member')
    try:
        sid = create_chat_session(title='render')['id']
    finally:
        workspace_context.reset_context(ctx)
    signed = issue_token(user_id=uid, role='member', canonical_generation=active_generation(uid))
    scope = RunScope(uid, workspace, sid, 'run')
    broker = AckConnections()
    connection = broker.open(scope)
    ticket = _durable_offer(scope, broker, connection, 'surface')
    start, attempted, complete = (multiprocessing.Event() for _ in range(3))
    process = multiprocessing.Process(target=_change, args=(str(db_core.DB_PATH), kind, uid, sid, signed['jti'], start, attempted, complete))
    process.start()
    real_record = broker.record
    def record(*args, **kwargs):
        start.set()
        assert attempted.wait(2)
        assert not complete.wait(.2), 'authority changed before acknowledgement was recorded'
        return real_record(*args, **kwargs)
    broker.record = record
    try:
        assert record_scoped('Bearer ' + signed['token'], scope, connection, ticket, 'rendered', broker) == 'accepted'
        assert complete.wait(3)
        later = broker.offer(connection, 'later', 1)
        assert record_scoped('Bearer ' + signed['token'], scope, connection, later, 'rendered', broker) == 'rejected'
    finally:
        start.set()
        process.join(3)
        if process.is_alive():
            process.terminate()
            process.join()
    assert process.exitcode == 0


def test_locked_database_fails_closed_promptly(isolated_runtime, monkeypatch):
    from core.identity import user_db, users, workspace_context
    from core.runtime import db_core
    from core.runtime.jarvisx_auth import issue_token
    from core.services.chat_sessions import create_chat_session
    from core.services.flade_ack_authority import record_scoped
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    user = user_db.create_user(email='locked@example.test', name='render', password='synthetic-password')
    uid, workspace = user['user_id'], user['workspace']
    users.add_user(discord_id=uid, name='render', workspace=workspace)
    token = workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member')
    try:
        sid = create_chat_session(title='render')['id']
    finally:
        workspace_context.reset_context(token)
    signed = issue_token(user_id=uid, role='member', canonical_generation=active_generation(uid))
    scope = RunScope(uid, workspace, sid, 'run')
    broker = AckConnections()
    connection = broker.open(scope)
    ticket = _durable_offer(scope, broker, connection, 'surface')
    with sqlite3.connect(str(db_core.DB_PATH), isolation_level=None) as conn:
        conn.execute('BEGIN IMMEDIATE')
        before = time.monotonic()
        assert record_scoped('Bearer ' + signed['token'], scope, connection, ticket, 'rendered', broker) == 'rejected'
        assert time.monotonic() - before < 1
        conn.rollback()
    assert broker.record(scope, connection, ticket, 'rendered') == 'accepted'


@pytest.mark.parametrize('role', ['owner', 'member'])
def test_exact_owner_or_member_session_is_allowed_but_foreign_is_denied(isolated_runtime, monkeypatch, role):
    from core.identity import user_db, users, workspace_context
    from core.runtime import db_core
    from core.runtime.jarvisx_auth import issue_token
    from core.services.chat_sessions import create_chat_session
    from core.services.flade_ack_authority import record_scoped
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    user = user_db.create_user(email=f'{role}@example.test', name=role, password='synthetic-password')
    uid, workspace = user['user_id'], user['workspace']
    with db_core.connect() as conn:
        conn.execute('UPDATE users SET role=? WHERE user_id=?', (role, uid))
    users.add_user(discord_id=uid, name=role, workspace=workspace)
    token = workspace_context.set_context(workspace_name=workspace, user_id=uid, role=role)
    try:
        own = create_chat_session(title='own')['id']
        other = create_chat_session(title='other')['id']
    finally:
        workspace_context.reset_context(token)
    with db_core.connect() as conn:
        conn.execute('UPDATE chat_sessions SET owner_user_id=? WHERE session_id=?', ('other-user', other))
    auth = 'Bearer ' + issue_token(user_id=uid, role=role, canonical_generation=active_generation(uid))['token']
    broker = AckConnections()
    for session, expected in [(own, 'accepted'), (other, 'rejected')]:
        scope = RunScope(uid, workspace, session, 'run')
        connection = broker.open(scope)
        ticket = _durable_offer(scope, broker, connection, 'surface')
        assert record_scoped(auth, scope, connection, ticket, 'rendered', broker) == expected


def test_expiry_is_rechecked_after_lock(isolated_runtime, monkeypatch):
    from core.identity import user_db, users, workspace_context
    from core.runtime.jarvisx_auth import issue_token
    from core.services.chat_sessions import create_chat_session
    from core.services.flade_ack_authority import record_scoped
    from core.runtime import jarvisx_auth
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    user = user_db.create_user(email='expired@example.test', name='render', password='synthetic-password')
    uid, workspace = user['user_id'], user['workspace']
    users.add_user(discord_id=uid, name='render', workspace=workspace)
    token = workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member')
    try:
        sid = create_chat_session(title='render')['id']
    finally:
        workspace_context.reset_context(token)
    signed = issue_token(user_id=uid, role='member', canonical_generation=active_generation(uid))
    claims = jarvisx_auth.verify_token(signed['token'])
    # Model successful signature verification immediately before the lock,
    # with expiry passing before authorization is recorded.
    monkeypatch.setattr(jarvisx_auth, 'verify_token', lambda _: {**claims, 'exp': 1})
    scope = RunScope(uid, workspace, sid, 'run')
    broker = AckConnections()
    connection = broker.open(scope)
    ticket = _durable_offer(scope, broker, connection, 'surface')
    assert record_scoped('Bearer ' + signed['token'], scope, connection, ticket, 'rendered', broker) == 'rejected'
    assert broker.record(scope, connection, ticket, 'rendered') == 'accepted'
