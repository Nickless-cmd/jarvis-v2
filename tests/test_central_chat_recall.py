"""Chat ranks must never cross a local transaction or temporary shadow table."""
import sqlite3
from contextlib import closing

import pytest

from core.services.prompt_sections import central_chat_recall as chat


@pytest.fixture
def indexed(tmp_path, monkeypatch):
    from core.runtime import db_core

    path = tmp_path / "chat.db"
    monkeypatch.setattr(db_core, "DB_PATH", path)
    with closing(sqlite3.connect(path)) as conn:
        conn.executescript("""
            CREATE TABLE chat_messages(id INTEGER PRIMARY KEY);
            CREATE TABLE session_summaries(id INTEGER PRIMARY KEY);
            CREATE TABLE recall_ownership_quarantine(id INTEGER PRIMARY KEY);
            CREATE TABLE cognitive_chronicle_entries(id INTEGER PRIMARY KEY);
            CREATE TABLE chat_messages_fts_data(id INTEGER PRIMARY KEY, block BLOB);
            INSERT INTO chat_messages_fts_data VALUES(1,x'01'),(10,x'02');
        """)
        assert chat.versions.install(conn)
        yield conn


@pytest.mark.parametrize("table", ["chat_messages", "chat_messages_fts", "recall_ownership_quarantine"])
def test_no_share_with_local_shadow_or_pending_transaction(indexed, table):
    conn = indexed
    before = chat._index_stamp(conn)
    assert before is not None
    conn.execute("BEGIN")
    assert chat._index_stamp(conn) is None
    conn.rollback()
    conn.execute("UPDATE chat_messages_fts_data SET block=x'03' WHERE id=10")
    conn.commit()
    assert chat._index_stamp(conn) not in (before, None)
    conn.execute(f"CREATE TEMP TABLE {table}(id INTEGER)")
    assert chat._index_stamp(conn) is None


def test_one_consistent_query_for_chat_search_version(indexed):
    conn = indexed
    calls = []
    conn.set_trace_callback(calls.append)
    before = chat._index_stamp(conn)
    assert before is not None
    assert len([s for s in calls if not s.startswith("--")]) == 1
    conn.execute("INSERT INTO chat_messages VALUES(1)")
    conn.commit()
    assert chat._index_stamp(conn) not in (before, None)
    conn.execute("DROP TRIGGER central_recall_chat_messages_insert")
    assert chat._index_stamp(conn) is None


def test_reload_in_one_sqlite_result_preserves_order_text_and_original_ranks():
    with closing(sqlite3.connect(":memory:")) as conn:
        conn.execute("CREATE TABLE chat_messages(id INTEGER PRIMARY KEY, message_id, "
                     "session_id, role, content, created_at, user_id)")
        rows = [(i, f"id{i}", "s", "user", 'æø\x00😀\n"', "2026", "u") for i in range(1, 16)]
        conn.executemany("INSERT INTO chat_messages VALUES(?,?,?,?,?,?,?)", rows)
        trace = []
        conn.set_trace_callback(trace.append)
        ranks = [(row[0], -row[0] / 17) for row in reversed(rows)]
        actual = chat._live_rows(conn, ranks, ("u",))
        assert actual == [(*r[:6], -r[0] / 17) for r in reversed(rows)]
        assert any("json_group_array" in sql.lower() for sql in trace)
        conn.execute("UPDATE chat_messages SET user_id='v' WHERE id=2")
        assert chat._live_rows(conn, ranks, ("u",)) is None
