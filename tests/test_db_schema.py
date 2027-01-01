import sqlite3
from core.runtime.db_schema import _ensure_chat_messages_content_json_column


def test_adds_content_json_column_idempotently():
    conn = sqlite3.connect(":memory:")
    conn.execute(
        "CREATE TABLE chat_messages (id INTEGER PRIMARY KEY, message_id TEXT, "
        "session_id TEXT, role TEXT, content TEXT)"
    )
    _ensure_chat_messages_content_json_column(conn)
    _ensure_chat_messages_content_json_column(conn)  # idempotent — must not raise
    cols = [r[1] for r in conn.execute("PRAGMA table_info(chat_messages)").fetchall()]
    assert "content_json" in cols


def test_matrix_assistant_index_on_existing_db(isolated_runtime, monkeypatch):
    from core.identity import workspace_context
    from core.runtime import db_core, db_schema
    from core.services import central_analyst, central_ghost, central_persephone

    monkeypatch.setattr(workspace_context, "current_workspace_name", lambda: "local")
    with db_core.connect() as c:
        c.execute("DROP INDEX IF EXISTS idx_chat_assistant_workspace")
        c.executemany(
            "INSERT INTO chat_messages(message_id,session_id,role,workspace_name,content,created_at) "
            "VALUES(?,?,?,?,?,'2026-01-01')",
            [("m1", "desk", "assistant", "local", "first"),
             ("m2", "auto-test", "assistant", "local", "background"),
             ("m3", "desk", "assistant", "local", "latest"),
             ("m4", "desk", "user", "local", "question"),
             ("m5", "other", "assistant", "foreign", "private")],
        )

    def read():
        return (central_persephone._recent_assistant_texts(2), central_ghost._recent_texts(2),
                central_analyst._texts(autonomous=True), central_analyst._texts(autonomous=False))

    before = read()
    assert before == (["latest", "background"], ["latest", "background"], ["background"], ["latest", "first"])
    db_schema.init_db()
    db_schema.init_db()
    assert read() == before
    with db_core.connect() as c:
        for predicate in ("", " AND session_id LIKE ?", " AND session_id NOT LIKE ?", " AND content != ''"):
            args = ["local"] + (["auto-%"] if "?" in predicate else []) + [60]
            sql = ("SELECT content FROM chat_messages WHERE role='assistant' AND workspace_name = ?"
                   + predicate + " ORDER BY id DESC LIMIT ?")
            plan = [r[3] for r in c.execute("EXPLAIN QUERY PLAN " + sql, args)]
            assert any("idx_chat_assistant_workspace" in step for step in plan), plan
            assert not any("TEMP B-TREE" in step for step in plan)
        c.execute("UPDATE chat_messages SET content='edited' WHERE message_id='m1'")
        c.execute("UPDATE chat_messages SET workspace_name='other' WHERE message_id='m3'")
        c.execute("DELETE FROM chat_messages WHERE message_id='m2'")
    assert read() == (["edited"], ["edited"], [], ["edited"])


def test_recent_conversation_order_updates_without_scanning_or_resorting(isolated_runtime):
    from datetime import UTC, datetime, timedelta

    from core.runtime import db_core, db_schema
    from core.services.prompt_sections.cross_session_arc import _fetch_recent_arc

    now = datetime.now(UTC)
    date = now.isoformat()
    old = (now - timedelta(days=12)).isoformat()
    with db_core.connect() as c:
        c.execute("DROP INDEX IF EXISTS idx_chat_session_recency")
        c.executemany("INSERT INTO chat_sessions(session_id,title,created_at,updated_at) VALUES(?,?,?,?)", [
            ("a", "Samme tidspunkt A", old, date), ("z", "Samme tidspunkt Z", old, date),
            ("b", "Gammel samtale", old, old), ("p", "probe-1", old, date),
        ])
    before = _fetch_recent_arc()
    assert [r["session_id"] for r in before[0]] == ["a", "z"] and before[1] == 3
    db_schema.init_db()
    db_schema.init_db()
    assert _fetch_recent_arc() == before
    with db_core.connect() as c:
        plan = list(c.execute("EXPLAIN QUERY PLAN SELECT session_id, title, created_at, updated_at "
                              "FROM chat_sessions WHERE updated_at >= ? ORDER BY updated_at DESC LIMIT 30",
                              (old,)))
        assert any("SEARCH chat_sessions" in r[3] for r in plan)
        assert not any("TEMP B-TREE" in r[3] for r in plan)
        c.execute("UPDATE chat_sessions SET updated_at=? WHERE session_id='b'",
                  ((now + timedelta(seconds=1)).isoformat(),))
        c.execute("DELETE FROM chat_sessions WHERE session_id='a'")
    after, total = _fetch_recent_arc()
    assert [r["session_id"] for r in after] == ["b", "z"] and total == 3


def test_private_chat_lookup_work_does_not_scale_with_unrelated_plaintext(isolated_runtime):
    """The owner check still runs, without scanning every conversation in the account."""
    from core.runtime import db_core, db_fts, db_schema

    db_schema.init_db()
    with db_core.connect() as conn:
        def cost():
            calls = []
            conn.set_progress_handler(lambda: calls.append(1) or 0, 100)
            try:
                assert db_fts._search_encrypted_for_owner(
                    conn, query="havn", limit=8, session_id=None, role=None, principals=("me", "alias"),
                ) == []
            finally:
                conn.set_progress_handler(None, 0)
            return len(calls)

        conn.execute(
            "INSERT INTO chat_messages (message_id, session_id, role, content, user_id, created_at, encrypted) "
            "VALUES ('foreign', 'foreign', 'user', 'opaque', 'other', 'now', 1)"
        )
        initial = cost()
        conn.executemany(
            "INSERT INTO chat_messages (message_id, session_id, role, content, user_id, created_at) "
            "VALUES (?, ?, 'user', 'havn', 'me', 'now')",
            [(f"m{i}", f"s{i % 50}") for i in range(2500)],
        )
        assert cost() <= initial + 10


def test_foreign_chat_owner_check_uses_only_index_and_tracks_revocations(isolated_runtime):
    from core.runtime import db_core, db_schema

    db_schema.init_db()
    db_schema.init_db()
    with db_core.connect() as conn:
        conn.executemany(
            "INSERT INTO chat_messages (message_id, session_id, role, content, user_id, created_at) "
            "VALUES (?, ?, 'user', 'havn', ?, 'now')",
            [(f"m{i}", "s", who) for i, who in enumerate(("me", "alias", ""))]
            + [("other", "other", "else")],
        )
        sql = ("SELECT 1 FROM chat_messages f WHERE f.session_id=? "
               "AND f.user_id IS NOT NULL AND f.user_id<>'' AND f.user_id NOT IN (?,?) LIMIT 1")
        args = ("s", "me", "alias")
        assert conn.execute(sql, args).fetchone() is None
        plan = list(conn.execute("EXPLAIN QUERY PLAN " + sql, args))
        assert any("COVERING INDEX idx_chat_session_named_owner" in r[3] for r in plan), [
            r[3] for r in plan]
        conn.execute("UPDATE chat_messages SET user_id='else' WHERE message_id='m2'")
        assert conn.execute(sql, args).fetchone() is not None
        conn.execute("DELETE FROM chat_messages WHERE message_id='m2'")
        assert conn.execute(sql, args).fetchone() is None
