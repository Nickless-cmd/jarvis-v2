"""get_or_create_named_session: ingen migrations-forsøg (ALTER) når kolonnerne findes, og den dovne migration kører når INSERT viser at `owner_user_id` mangler."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager


def _proxy(monkeypatch, chat_sessions, *, mangler_foerste_gang: bool):
    from core.runtime.db_core import connect
    log: list[str] = []
    state = {"fejlet": False}

    @contextmanager
    def proxied():
        with connect() as conn:
            class P:
                def execute(self, sql, *a, **k):
                    s = " ".join(str(sql).split())
                    log.append(s[:40])
                    if mangler_foerste_gang and s.startswith("INSERT INTO chat_sessions") and not state["fejlet"]:
                        state["fejlet"] = True
                        raise sqlite3.OperationalError("table chat_sessions has no column named owner_user_id")
                    return conn.execute(sql, *a, **k)

                def __getattr__(self, n):
                    return getattr(conn, n)
            yield P()
    monkeypatch.setattr(chat_sessions, "connect", proxied)
    return log


def test_ingen_alter_forsoeg_naar_kolonnerne_findes(isolated_runtime, monkeypatch):
    from core.services import chat_sessions, flade_late_tickets
    flade_late_tickets.initialize()
    chat_sessions.get_or_create_named_session("silo-a", "A")
    log = _proxy(monkeypatch, chat_sessions, mangler_foerste_gang=False)
    chat_sessions.get_or_create_named_session("silo-a", "A igen")
    assert [l for l in log if l.startswith("ALTER TABLE chat_sessions ADD COLUMN")] == []


def test_manglende_owner_kolonne_koerer_den_dovne_migration_og_proever_igen(isolated_runtime, monkeypatch):
    from core.runtime.db_core import connect
    from core.services import chat_sessions, flade_late_tickets
    flade_late_tickets.initialize()
    log = _proxy(monkeypatch, chat_sessions, mangler_foerste_gang=True)
    assert chat_sessions.get_or_create_named_session("silo-b", "B") == "silo-b"
    assert any(l.startswith("ALTER TABLE chat_sessions ADD COLUMN") for l in log)          # migrationen blev kørt
    assert len([l for l in log if l.startswith("INSERT INTO chat_sessions")]) == 2         # og INSERT'en blev prøvet igen
    with connect() as c:
        assert c.execute("SELECT COUNT(*) FROM chat_sessions WHERE session_id='silo-b'").fetchone()[0] == 1
