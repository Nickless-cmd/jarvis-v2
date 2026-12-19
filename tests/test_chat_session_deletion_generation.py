"""Session deletion must not erase a replacement generation after lookup."""
import sqlite3
import pytest


def test_delete_serializes_lookup_and_legacy_delete(isolated_runtime, monkeypatch):
    from core.runtime import db_core
    from core.services import chat_sessions
    sid = 'synthetic-delete-generation'
    real_connect = chat_sessions.connect
    with real_connect() as conn:
        if 'discord_dm_binding' not in {row[1] for row in conn.execute('PRAGMA table_info(chat_sessions)')}:
            conn.execute('ALTER TABLE chat_sessions ADD COLUMN discord_dm_binding TEXT')
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?, 'old', 'x', 'x', 'old-owner')", (sid,))
    attempts = []

    class Observed:
        def __init__(self):
            self.conn = real_connect()
        def __enter__(self):
            self.conn.__enter__()
            return self
        def __exit__(self, *args):
            return self.conn.__exit__(*args)
        def execute(self, sql, args=()):
            result = self.conn.execute(sql, args)
            if 'SELECT owner_user_id, discord_dm_binding' in sql:
                try:
                    with sqlite3.connect(str(db_core.DB_PATH), timeout=.05) as other:
                        other.execute('DELETE FROM chat_sessions WHERE session_id=?', (sid,))
                        other.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?, 'new', 'x', 'x', 'new-owner')", (sid,))
                    attempts.append('replaced')
                except sqlite3.OperationalError:
                    attempts.append('locked')
            return result

    monkeypatch.setattr(chat_sessions, 'connect', Observed)
    assert chat_sessions.delete_chat_session(sid)
    assert attempts == ['locked']


def test_delete_rolls_back_messages_when_session_delete_fails(isolated_runtime):
    from core.services import chat_sessions
    sid = 'synthetic-delete-rollback'
    with chat_sessions.connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at) VALUES (?, 'x', 'x', 'x')", (sid,))
        conn.execute("INSERT INTO chat_messages (message_id,session_id,role,content,created_at) VALUES ('m',?,'assistant','x','x')", (sid,))
        conn.execute("CREATE TRIGGER synthetic_delete_abort BEFORE DELETE ON chat_sessions BEGIN SELECT RAISE(ABORT, 'synthetic failure'); END")
    with pytest.raises(sqlite3.IntegrityError, match='synthetic failure'):
        chat_sessions.delete_chat_session(sid)
    with chat_sessions.connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM chat_sessions WHERE session_id=?', (sid,)).fetchone()[0] == 1
        assert conn.execute('SELECT COUNT(*) FROM chat_messages WHERE session_id=?', (sid,)).fetchone()[0] == 1


def test_discord_delete_rejects_recreated_session_with_same_owner(isolated_runtime, monkeypatch, tmp_path):
    from core.services import chat_sessions, discord_dm_attachments
    sid, owner = 'synthetic-discord-generation', 'synthetic-owner'
    monkeypatch.setattr(discord_dm_attachments, '_root', lambda: tmp_path / 'dm')
    with chat_sessions.connect() as conn:
        if 'discord_dm_binding' not in {row[1] for row in conn.execute('PRAGMA table_info(chat_sessions)')}:
            conn.execute('ALTER TABLE chat_sessions ADD COLUMN discord_dm_binding TEXT')
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id,discord_dm_binding) VALUES (?, 'old', 'x', 'x', ?, 'binding')", (sid, owner))
        generation = conn.execute('SELECT id FROM chat_sessions WHERE session_id=?', (sid,)).fetchone()[0]
        conn.execute('DELETE FROM chat_sessions WHERE session_id=?', (sid,))
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id,discord_dm_binding) VALUES (?, 'new', 'x', 'x', ?, 'binding')", (sid, owner))
    assert not discord_dm_attachments.delete_session(sid, owner, expected_generation=generation)
    with chat_sessions.connect() as conn:
        assert conn.execute('SELECT title FROM chat_sessions WHERE session_id=?', (sid,)).fetchone()[0] == 'new'
