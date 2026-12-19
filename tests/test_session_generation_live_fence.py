"""A transaction-scoped capability must not survive pooled connection reuse."""
import sqlite3
import subprocess
import sys

import pytest


def test_scoped_live_fence_rejects_old_worker_and_resets_pooled_connection(isolated_runtime):
    from core.runtime import db_core
    from core.runtime.session_generation_live_fence import authorize

    sid, uid, workspace = 'synthetic-live-fence', 'synthetic-owner', 'synthetic-workspace'
    with db_core.connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?, 'x', 'x', 'x', ?)", (sid, uid))
        generation = conn.execute('SELECT id FROM chat_sessions WHERE session_id=?', (sid,)).fetchone()[0]
        conn.execute("""CREATE TRIGGER synthetic_live_fence BEFORE UPDATE ON chat_sessions
                     WHEN jarvis_session_write_allowed('chat_sessions','UPDATE',OLD.session_id,OLD.id,OLD.owner_user_id,'synthetic-workspace') != 1
                     BEGIN SELECT RAISE(ABORT, 'scope denied'); END""")
    script = '''import sqlite3,sys
c=sqlite3.connect(sys.argv[1])
try:
 c.execute("UPDATE chat_sessions SET title='old' WHERE session_id=?",(sys.argv[2],)); c.commit()
except sqlite3.Error:
 print('blocked')
else:
 print('wrote')
'''
    result = subprocess.run([sys.executable, '-c', script, str(db_core.DB_PATH), sid], capture_output=True, text=True, check=True, timeout=5)
    assert result.stdout.strip() == 'blocked'
    with db_core.connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        with authorize(conn, table='chat_sessions', operation='UPDATE', session_id=sid,
                       generation=generation, owner=uid, workspace=workspace):
            conn.execute("UPDATE chat_sessions SET title='new' WHERE session_id=?", (sid,))
        conn.commit()
    with db_core.connect() as reused:
        assert reused is conn
        with pytest.raises(sqlite3.IntegrityError, match='scope denied'):
            reused.execute("UPDATE chat_sessions SET title='leaked' WHERE session_id=?", (sid,))
        assert reused.execute('SELECT title FROM chat_sessions WHERE session_id=?', (sid,)).fetchone()[0] == 'new'


def test_capability_is_transaction_bound_and_wrong_scope_fails(isolated_runtime):
    from core.runtime.db_core import connect
    from core.runtime.session_generation_live_fence import authorize
    with connect() as conn:
        with pytest.raises(RuntimeError, match='transaction'):
            with authorize(conn, table='chat_sessions', operation='UPDATE', session_id='s', generation=1, owner='u', workspace='w'):
                pass
        conn.execute('BEGIN IMMEDIATE')
        with authorize(conn, table='chat_sessions', operation='UPDATE', session_id='s', generation=1, owner='u', workspace='w'):
            args = ('chat_sessions', 'UPDATE', 's', 1, 'u', 'w')
            assert conn.execute('SELECT jarvis_session_write_allowed(?,?,?,?,?,?)', args).fetchone()[0] == 1
            assert conn.execute('SELECT jarvis_session_write_allowed(?,?,?,?,?,?)', ('chat_sessions', 'DELETE', 's', 1, 'u', 'w')).fetchone()[0] == 0
            assert conn.execute('SELECT jarvis_session_write_allowed(?,?,?,?,?,?)', ('chat_sessions', 'UPDATE', 's', 2, 'u', 'w')).fetchone()[0] == 0
            assert conn.execute('SELECT jarvis_session_write_allowed(?,?,?,?,?,?)', ('chat_sessions', 'UPDATE', 'other', 1, 'u', 'w')).fetchone()[0] == 0
            assert conn.execute('SELECT jarvis_session_write_allowed(?,?,?,?,?,?)', ('chat_sessions', 'UPDATE', 's', 1, 'other', 'w')).fetchone()[0] == 0
            assert conn.execute('SELECT jarvis_session_write_allowed(?,?,?,?,?,?)', ('chat_sessions', 'UPDATE', 's', 1, 'u', 'other')).fetchone()[0] == 0
            assert conn.execute('SELECT jarvis_session_write_allowed(?,?,?,?,?,?)', ('chat_messages', 'UPDATE', 's', 1, 'u', 'w')).fetchone()[0] == 0
            with pytest.raises(sqlite3.DatabaseError):
                conn.execute('COMMIT')
            assert conn.in_transaction
        conn.rollback()


def test_nested_pool_checkout_revokes_capability_and_rolls_back(isolated_runtime):
    from core.runtime.db_core import connect
    from core.runtime.session_generation_live_fence import authorize
    with connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        with authorize(conn, table='chat_sessions', operation='UPDATE', session_id='s', generation=1, owner='u', workspace='w'):
            same = connect()
            assert same is conn
            assert not same.in_transaction
            same.execute('BEGIN IMMEDIATE')
            assert same.execute("SELECT jarvis_session_write_allowed('chat_sessions','UPDATE','s',1,'u','w')").fetchone()[0] == 0
            same.rollback()


def test_capability_refuses_existing_authorizer_and_cannot_replace_it(isolated_runtime):
    from core.runtime.db_core import connect
    from core.runtime.session_generation_live_fence import authorize
    with connect() as conn:
        existing = lambda *_: sqlite3.SQLITE_OK
        conn.set_authorizer(existing)
        conn.execute('BEGIN IMMEDIATE')
        try:
            with pytest.raises(RuntimeError, match='authorizer'):
                with authorize(conn, table='chat_sessions', operation='UPDATE', session_id='s', generation=1, owner='u', workspace='w'):
                    pass
        finally:
            conn.rollback()
            conn.set_authorizer(None)
        conn.execute('BEGIN IMMEDIATE')
        with authorize(conn, table='chat_sessions', operation='UPDATE', session_id='s', generation=1, owner='u', workspace='w'):
            with pytest.raises(RuntimeError, match='authorizer'):
                conn.set_authorizer(None)
        conn.rollback()


def test_exception_revokes_capability_before_connection_reuse(isolated_runtime):
    from core.runtime.db_core import connect
    from core.runtime.session_generation_live_fence import authorize
    with pytest.raises(ValueError, match='synthetic'):
        with connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            with authorize(conn, table='chat_sessions', operation='UPDATE', session_id='s', generation=1, owner='u', workspace='w'):
                raise ValueError('synthetic')
    with connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        assert conn.execute("SELECT jarvis_session_write_allowed('chat_sessions','UPDATE','s',1,'u','w')").fetchone()[0] == 0
        conn.rollback()


def test_authoritative_insert_transaction_holds_real_write_lock(isolated_runtime):
    from core.identity import user_db
    from core.runtime import db_core, db_session_ledger
    from core.runtime.session_generation_live_fence import event_insert_transaction
    user = user_db.create_user(email='synthetic-live-authority@example.test', name='S', password='synthetic-password')
    uid, workspace, sid = user['user_id'], user['workspace'], 'synthetic-live-authority'
    token = db_session_ledger.acquire_write_lease(sid, owner='worker')
    with db_core.connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?, 'x', 'x', 'x', ?)", (sid, uid))
        generation = conn.execute('SELECT id FROM chat_sessions WHERE session_id=?', (sid,)).fetchone()[0]
        conn.execute("""CREATE TRIGGER synthetic_event_fence BEFORE INSERT ON session_events
                     WHEN jarvis_session_write_allowed('session_events','INSERT',NEW.session_id,NEW.session_generation,NEW.session_owner,NEW.session_workspace) != 1
                     BEGIN SELECT RAISE(ABORT, 'scope denied'); END""")
    with db_core.connect() as conn:
        with event_insert_transaction(conn, session_id=sid, generation=generation, owner=uid,
                                      workspace=workspace, lease_owner='worker', lease_token=token):
            with sqlite3.connect(str(db_core.DB_PATH), timeout=.05) as other:
                with pytest.raises(sqlite3.OperationalError, match='locked'):
                    other.execute("UPDATE chat_sessions SET title='race' WHERE session_id=?", (sid,))
            conn.execute("INSERT INTO session_events (session_id,seq,event_id,kind,payload_json,created_at,session_generation,session_owner,session_workspace) VALUES (?,1,'event','synthetic','{}','now',?,?,?)",
                         (sid, generation, uid, workspace))
    with db_core.connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM session_events WHERE session_id=?', (sid,)).fetchone()[0] == 1
        with pytest.raises(RuntimeError, match='authority'):
            with event_insert_transaction(conn, session_id=sid, generation=generation + 1, owner=uid,
                                          workspace=workspace, lease_owner='worker', lease_token=token):
                pass
        assert not conn.in_transaction
        with pytest.raises(RuntimeError, match='authority'):
            with event_insert_transaction(conn, session_id=sid, generation=generation, owner=uid,
                                          workspace=workspace, lease_owner='worker', lease_token=token):
                conn.execute("UPDATE session_write_leases SET expires_at='2000-01-01T00:00:00+00:00' WHERE session_id=?", (sid,))
        assert not conn.in_transaction


@pytest.mark.parametrize('message', [False, True])
def test_real_session_handle_uses_authoritative_insert_capability(isolated_runtime, monkeypatch, message):
    from core.identity import user_db, users
    from core.runtime import db_core
    from core.runtime import session_generation_live_fence as fence
    from core.runtime.session_handle import open_for_write
    from core.services import keyring_store
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', '01' * 32)
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='synthetic-live-handle@example.test', name='S', password='synthetic-password')
    users.add_user(discord_id=user['user_id'], name='S', workspace=user['workspace'])
    sid = 'synthetic-live-handle'
    with db_core.connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?, 'x', 'x', 'x', ?)", (sid, user['user_id']))
    handle = open_for_write(sid, owner='worker')
    try:
        with db_core.connect() as conn:
            conn.execute("""CREATE TRIGGER synthetic_handle_fence BEFORE INSERT ON session_events
                         WHEN jarvis_session_write_allowed('session_events','INSERT',NEW.session_id,NEW.session_generation,NEW.session_owner,NEW.session_workspace) != 1
                         BEGIN SELECT RAISE(ABORT, 'scope denied'); END""")
        monkeypatch.setattr(fence, 'pilot_enabled', lambda: True)
        event = ({'event_id': 'event', 'kind': 'message', 'payload': {'role': 'assistant', 'content': 'private',
                  'user_id': user['user_id'], 'workspace_name': user['workspace']}} if message else
                 {'event_id': 'event', 'kind': 'synthetic', 'payload': {'value': 1}})
        handle.append(event)
        handle.flush()
        with db_core.connect() as conn:
            assert conn.execute('SELECT COUNT(*) FROM session_events WHERE session_id=?', (sid,)).fetchone()[0] == 1
            if message:
                payload = conn.execute('SELECT payload_json FROM session_events WHERE session_id=?', (sid,)).fetchone()[0]
                assert 'private' not in payload and 'enc:v1:' in payload
    finally:
        handle._pending.clear()
        handle.close()


def test_real_event_fence_blocks_old_writers_and_accepts_scoped_handle(isolated_runtime, monkeypatch):
    from core.identity import user_db
    from core.runtime import db_core, db_session_ledger
    from core.runtime import session_generation_live_fence as fence
    from core.runtime.session_generation_live_schema import install_event_fence
    from core.runtime.session_handle import open_for_write
    user = user_db.create_user(email='synthetic-schema-fence@example.test', name='S', password='synthetic-password')
    sid = 'synthetic-schema-fence'
    with db_core.connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?, 'x', 'x', 'x', ?)", (sid, user['user_id']))
    handle = open_for_write(sid, owner='worker')
    try:
        with db_core.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            install_event_fence(conn)
            conn.commit()
        monkeypatch.setattr(fence, 'pilot_enabled', lambda: True)
        handle.append({'event_id': 'event', 'kind': 'synthetic', 'payload': {'value': 1}})
        handle.flush()
        with sqlite3.connect(str(db_core.DB_PATH)) as old:
            for sql in ("UPDATE session_events SET payload_json='{}' WHERE session_id=?",
                        'DELETE FROM session_events WHERE session_id=?'):
                with pytest.raises(sqlite3.IntegrityError, match='session event fenced'):
                    old.execute(sql, (sid,))
            with pytest.raises(sqlite3.OperationalError, match='jarvis_session_write_allowed'):
                old.execute("INSERT INTO session_events (session_id,seq,event_id,kind,payload_json,created_at,session_generation,session_owner,session_workspace) SELECT session_id,2,'forged','synthetic','{}','now',session_generation,session_owner,session_workspace FROM session_events WHERE session_id=?", (sid,))
        with db_core.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            conn.execute("UPDATE users SET deleted_at='synthetic' WHERE user_id=?", (user['user_id'],))
            with fence.authorize(conn, table='session_events', operation='INSERT', session_id=sid,
                                 generation=handle.session_generation, owner=user['user_id'], workspace=user['workspace']):
                with pytest.raises(sqlite3.IntegrityError, match='session event fenced'):
                    conn.execute("INSERT INTO session_events (session_id,seq,event_id,kind,payload_json,created_at,session_generation,session_owner,session_workspace) VALUES (?,2,'forged','synthetic','{}','now',?,?,?)",
                                 (sid, handle.session_generation, user['user_id'], user['workspace']))
            conn.rollback()
    finally:
        handle._pending.clear()
        handle.close()


def test_install_event_fence_rollback_leaves_no_partial_triggers(isolated_runtime):
    from core.runtime import db_core, db_session_ledger
    from core.runtime.session_generation_live_schema import install_event_fence

    with db_core.connect() as conn:
        db_session_ledger._ensure_session_ledger_table(conn)
        conn.execute('BEGIN IMMEDIATE')
        install_event_fence(conn)
        assert conn.execute("SELECT count(*) FROM sqlite_master WHERE type='trigger' AND name LIKE 'session_generation_event_%'").fetchone()[0] == 3
        conn.rollback()
        assert conn.execute("SELECT count(*) FROM sqlite_master WHERE type='trigger' AND name LIKE 'session_generation_event_%'").fetchone()[0] == 0


def test_install_event_fence_rejects_reserved_preplanted_trigger(isolated_runtime):
    from core.runtime import db_core, db_session_ledger
    from core.runtime.session_generation_live_schema import install_event_fence

    with db_core.connect() as conn:
        db_session_ledger._ensure_session_ledger_table(conn)
        conn.execute('BEGIN IMMEDIATE')
        conn.execute('CREATE TRIGGER session_generation_event_insert BEFORE INSERT ON session_events BEGIN SELECT 1; END')
        with pytest.raises(RuntimeError, match='reserved event fence exists'):
            install_event_fence(conn)
        assert conn.execute("SELECT count(*) FROM sqlite_master WHERE type='trigger' AND name LIKE 'session_generation_event_%'").fetchone()[0] == 1
        conn.rollback()
