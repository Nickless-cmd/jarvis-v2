"""The explicit session-generation stop is a write outage, never automatic."""
import sqlite3

import pytest

from core.runtime import session_generation_stop as stop

_TABLES = stop._TABLES


def _conn():
    conn = sqlite3.connect(":memory:")
    for table in _TABLES:
        conn.execute(f"CREATE TABLE {table} (id TEXT)")
    conn.commit()
    return conn


def test_engage_requires_caller_transaction():
    conn = _conn()
    with pytest.raises(ValueError, match="caller transaction required"):
        stop.engage(conn)


def test_engage_refuses_when_tables_are_missing():
    conn = sqlite3.connect(":memory:")
    conn.execute("BEGIN")
    with pytest.raises(RuntimeError, match="not initialized"):
        stop.engage(conn)


def test_engage_refuses_when_a_reserved_trigger_exists():
    conn = _conn()
    conn.execute("CREATE TRIGGER session_generation_stop_chat_sessions_insert "
                 "BEFORE INSERT ON chat_sessions BEGIN SELECT 1; END")
    conn.execute("BEGIN")
    with pytest.raises(RuntimeError, match="reserved stop trigger already exists"):
        stop.engage(conn)


def test_engage_installs_one_trigger_per_table_and_operation():
    conn = _conn()
    conn.execute("BEGIN")
    stop.engage(conn)
    names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
    assert len(names) == len(_TABLES) * len(stop._OPERATIONS)
    assert "session_generation_stop_chat_messages_delete" in names


def test_engage_blocks_writes_with_the_stop_message():
    conn = _conn()
    conn.execute("BEGIN")
    stop.engage(conn)
    with pytest.raises(sqlite3.IntegrityError, match="session generation stop"):
        conn.execute("INSERT INTO chat_sessions (id) VALUES ('x')")


def test_release_refuses_outside_a_transaction():
    conn = _conn()
    with pytest.raises(ValueError, match="caller transaction required"):
        stop.release(conn)


def test_release_is_unavailable_even_inside_a_transaction():
    conn = _conn()
    conn.execute("BEGIN")
    with pytest.raises(RuntimeError, match="safe live fence unavailable"):
        stop.release(conn)
