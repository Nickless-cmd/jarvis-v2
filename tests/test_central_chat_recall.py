"""Chat ranks must never cross a local transaction or temporary shadow table."""
import sqlite3
from contextlib import closing

import pytest

from core.services.prompt_sections import central_chat_recall as chat


@pytest.mark.parametrize("table", ["chat_messages", "chat_messages_fts", "recall_ownership_quarantine"])
def test_no_share_with_local_shadow_or_pending_transaction(monkeypatch, table):
    with closing(sqlite3.connect(":memory:")) as conn:
        monkeypatch.setattr(chat.versions, "connection_stamp", lambda *_: ("db", 1))
        conn.executescript("""
            CREATE TABLE chat_messages_fts_data(id INTEGER PRIMARY KEY, block BLOB);
            INSERT INTO chat_messages_fts_data VALUES(1,x'01'),(10,x'02');
        """)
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
