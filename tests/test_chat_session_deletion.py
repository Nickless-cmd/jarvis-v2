"""Chat-session deletion: hook order, writer transaction and DM cleanup."""
from core.services import chat_session_deletion as deletion


class _Result:
    def __init__(self, rows=None, one=None):
        self._rows = rows or []
        self._one = one

    def fetchall(self):
        return self._rows

    def __iter__(self):
        return iter(self._rows)

    def fetchone(self):
        return self._one


class _Conn:
    def __init__(self, columns=(), row=None):
        self.columns = columns
        self.row = row
        self.executed = []

    def execute(self, sql, params=()):
        self.executed.append((sql, params))
        if "PRAGMA table_info(chat_sessions)" in sql:
            return _Result(rows=[(0, name, "", 0, None, 0) for name in self.columns])
        if sql.startswith("SELECT owner_user_id"):
            return _Result(one=self.row)
        return _Result()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _patch_connect(monkeypatch, conn):
    from core.services import chat_sessions
    monkeypatch.setattr(chat_sessions, "connect", lambda: conn)


def test_empty_session_id_returns_false_without_touching_the_db(monkeypatch):
    called = []
    from core.services import chat_sessions
    monkeypatch.setattr(chat_sessions, "connect", lambda: called.append(1) or None)
    assert deletion.delete_chat_session("   ") is False
    assert called == []


def test_plain_session_is_deleted_in_one_writer_transaction(monkeypatch):
    conn = _Conn(columns=("owner_user_id", "discord_dm_binding", "id"), row=None)
    _patch_connect(monkeypatch, conn)
    assert deletion.delete_chat_session("s1") is True
    statements = [sql for sql, _ in conn.executed]
    assert "BEGIN IMMEDIATE" in statements[0]
    assert any("DELETE FROM chat_messages" in s for s in statements)
    assert any("DELETE FROM chat_sessions" in s for s in statements)


def test_blocked_session_end_hook_stops_the_deletion(monkeypatch):
    from core.services import lifecycle_hooks
    monkeypatch.setattr(lifecycle_hooks, "WIRED_EVENTS", ["SessionEnd"])
    monkeypatch.setattr(lifecycle_hooks, "hooks_for", lambda name: [{"name": "guard"}])
    monkeypatch.setattr(lifecycle_hooks, "fire", lambda name, payload: {"action": "block"})
    called = []
    from core.services import chat_sessions
    monkeypatch.setattr(chat_sessions, "connect", lambda: called.append(1) or None)
    assert deletion.delete_chat_session("s1") is False
    assert called == []


def test_discord_dm_session_without_owner_is_refused(monkeypatch):
    conn = _Conn(columns=("owner_user_id", "discord_dm_binding", "id"), row=("", "chan-1", 4))
    _patch_connect(monkeypatch, conn)
    assert deletion.delete_chat_session("s1") is False


def test_discord_dm_session_delegates_to_attachment_cleanup(monkeypatch):
    conn = _Conn(columns=("owner_user_id", "discord_dm_binding", "id"), row=("owner-1", "chan-1", 7))
    _patch_connect(monkeypatch, conn)
    seen = {}
    from core.services import discord_dm_attachments
    monkeypatch.setattr(
        discord_dm_attachments, "delete_session",
        lambda sid, owner, expected_generation=None: seen.update(
            sid=sid, owner=owner, gen=expected_generation) or True,
    )
    assert deletion.delete_chat_session(" s1 ") is True
    assert seen == {"sid": "s1", "owner": "owner-1", "gen": 7}


def test_table_without_dm_binding_column_still_deletes(monkeypatch):
    conn = _Conn(columns=("owner_user_id", "id"), row=None)
    _patch_connect(monkeypatch, conn)
    assert deletion.delete_chat_session("s1") is True
    assert any("DELETE FROM chat_sessions" in s for s, _ in conn.executed)
