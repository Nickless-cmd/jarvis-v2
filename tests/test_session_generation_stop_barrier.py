"""The migration stop must fence old SQL writers across connections."""
import sqlite3
import subprocess
import sys

import pytest


def test_stop_barrier_survives_restart_and_rejects_old_worker_sql(isolated_runtime):
    from core.runtime import db_core, db_session_ledger
    from core.services import projection_runtime
    from core.runtime.session_generation_stop import engage, release
    path = str(db_core.DB_PATH)
    sid = 'synthetic-stop-barrier'
    with sqlite3.connect(path) as c:
        c.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at) VALUES (?, 'x', 'x', 'x')", (sid,))
        c.execute("INSERT INTO chat_messages (message_id,session_id,role,content,created_at) VALUES ('before',?,'assistant','x','now')", (sid,))
        c.execute("INSERT INTO tool_router_decisions (session_id,lane) VALUES (?,'synthetic')", (sid,))
    db_session_ledger.acquire_write_lease(sid, owner='old')
    projection_runtime.checkpoint(sid, 'chat_messages')
    with sqlite3.connect(path) as c:
        c.execute("INSERT INTO session_events (session_id,seq,event_id,kind,payload_json,created_at) VALUES (?,1,'before','message','{}','now')", (sid,))
        c.execute("INSERT INTO projection_checkpoints (session_id,projection,version,as_of_seq,updated_at) VALUES (?,'before','1',1,'now')", (sid,))
    with sqlite3.connect(path, isolation_level=None) as conn:
        conn.execute('BEGIN IMMEDIATE')
        engage(conn)
        conn.commit()
    script = '''import sqlite3,sys
c=sqlite3.connect(sys.argv[1])
try:
 c.execute("INSERT INTO session_events (session_id,seq,event_id,kind,payload_json,created_at) VALUES (?,1,'e','message','{}','now')", (sys.argv[2],))
 c.commit()
except sqlite3.IntegrityError:
 print('blocked')
else:
 print('wrote')
'''
    result = subprocess.run([sys.executable, '-c', script, path, sid], capture_output=True, text=True, timeout=5, check=True)
    assert result.stdout.strip() == 'blocked'
    with sqlite3.connect(path) as conn:
        for sql, args in [
            ("UPDATE chat_sessions SET title='unsafe' WHERE session_id=?", (sid,)),
            ("INSERT INTO chat_messages (message_id,session_id,role,content,created_at) VALUES ('old',?,'assistant','old','now')", (sid,)),
            ("UPDATE session_write_leases SET owner='other' WHERE session_id=?", (sid,)),
            ("INSERT INTO projection_checkpoints (session_id,projection,version,as_of_seq,updated_at) VALUES (?,'chat_messages','1',1,'now')", (sid,)),
            ("INSERT INTO tool_router_decisions (session_id,lane) VALUES (?,'synthetic')", (sid,)),
            *[(f'DELETE FROM {table} WHERE session_id=?', (sid,)) for table in (
                'chat_sessions', 'chat_messages', 'session_events', 'session_write_leases',
                'projection_checkpoints', 'tool_router_decisions')],
        ]:
            with pytest.raises(sqlite3.IntegrityError, match='session generation stop'):
                conn.execute(sql, args)
    with sqlite3.connect(path, isolation_level=None) as conn:
        conn.execute('BEGIN IMMEDIATE')
        with pytest.raises(RuntimeError, match='safe live fence unavailable'):
            release(conn)
        conn.rollback()
    with sqlite3.connect(path) as conn:
        with pytest.raises(sqlite3.IntegrityError, match='session generation stop'):
            conn.execute("UPDATE chat_sessions SET title='unsafe' WHERE session_id=?", (sid,))


def test_stop_barrier_installation_requires_a_caller_transaction(isolated_runtime):
    from core.runtime import db_core
    from core.runtime.session_generation_stop import engage
    with sqlite3.connect(str(db_core.DB_PATH), isolation_level=None) as conn:
        with pytest.raises(ValueError, match='transaction'):
            engage(conn)


def test_rolled_back_stop_does_not_leave_partial_fence(isolated_runtime):
    from core.runtime import db_core, db_session_ledger
    from core.services import projection_runtime
    from core.runtime.session_generation_stop import engage
    path = str(db_core.DB_PATH)
    db_session_ledger.acquire_write_lease('synthetic', owner='test')
    projection_runtime.checkpoint('synthetic', 'chat_messages')
    with sqlite3.connect(path, isolation_level=None) as conn:
        conn.execute('BEGIN IMMEDIATE')
        engage(conn)
        conn.rollback()
        assert conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='trigger' AND name LIKE 'session_generation_stop_%'").fetchone()[0] == 0


def test_stop_refuses_a_preexisting_trigger_with_the_reserved_name(isolated_runtime):
    from core.runtime import db_core, db_session_ledger
    from core.services import projection_runtime
    from core.runtime.session_generation_stop import engage
    path = str(db_core.DB_PATH)
    db_session_ledger.acquire_write_lease('synthetic', owner='test')
    projection_runtime.checkpoint('synthetic', 'chat_messages')
    with sqlite3.connect(path, isolation_level=None) as conn:
        conn.execute("CREATE TRIGGER session_generation_stop_chat_messages_insert BEFORE INSERT ON chat_messages BEGIN SELECT 1; END")
        conn.execute('BEGIN IMMEDIATE')
        with pytest.raises(RuntimeError, match='reserved stop trigger'):
            engage(conn)
        conn.rollback()
