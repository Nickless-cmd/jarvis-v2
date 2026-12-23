"""P1: chat_sessions.owner_user_id-migration — klassificering, apply, rollback."""
from __future__ import annotations

import json
import sqlite3

import pytest

from core.runtime import db_core
from core.services import chat_session_owner_migration as mig
from core.services import routine_migration


@pytest.fixture()
def temp_db(tmp_path, monkeypatch):
    path = tmp_path / "jarvis.db"
    conn = sqlite3.connect(str(path))
    conn.execute("CREATE TABLE users (user_id TEXT PRIMARY KEY, workspace TEXT, deleted_at TEXT)")
    conn.execute(
        "CREATE TABLE chat_sessions (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT UNIQUE,"
        " owner_user_id TEXT NOT NULL DEFAULT '', flade_authority_epoch INTEGER NOT NULL DEFAULT 0)"
    )
    conn.execute("INSERT INTO users (user_id, workspace) VALUES ('kanon-bjorn','bjorn')")
    conn.execute("INSERT INTO users (user_id, workspace) VALUES ('kanon-mikkel','mikkel')")
    conn.execute("INSERT INTO chat_sessions (session_id, owner_user_id) VALUES ('s1','discord-bjorn')")
    conn.execute("INSERT INTO chat_sessions (session_id, owner_user_id) VALUES ('s2','discord-bjorn')")
    conn.execute("INSERT INTO chat_sessions (session_id, owner_user_id) VALUES ('s3','discord-mikkel')")
    conn.execute("INSERT INTO chat_sessions (session_id, owner_user_id) VALUES ('s4','kanon-bjorn')")
    conn.execute("INSERT INTO chat_sessions (session_id, owner_user_id) VALUES ('s5','')")
    conn.execute("INSERT INTO chat_sessions (session_id, owner_user_id) VALUES ('s6','system')")
    conn.execute("INSERT INTO chat_sessions (session_id, owner_user_id) VALUES ('s7','ukendt-ekstern')")
    conn.commit()
    conn.close()
    monkeypatch.setattr(db_core, "DB_PATH", path)
    mapping = {"discord-bjorn": "kanon-bjorn", "discord-mikkel": "kanon-mikkel"}
    monkeypatch.setattr(routine_migration, "resolve_canonical_identity", lambda t: mapping.get(str(t)))
    return path


def _owners(path):
    conn = sqlite3.connect(str(path))
    try:
        return dict(conn.execute("SELECT session_id, owner_user_id FROM chat_sessions"))
    finally:
        conn.close()


def test_classify_henfoerer_kun_entydige(temp_db):
    plan = mig.classify()
    assert plan["total"] == 7
    assert len(plan["moves"]) == 3
    assert plan["skips"] == {"allerede_kanonisk": 1, "tom": 1, "kan_ikke_henfoeres": 2}
    assert {m["session_id"] for m in plan["moves"]} == {"s1", "s2", "s3"}


def test_apply_opdaterer_og_er_idempotent(temp_db):
    first = mig.apply()
    assert first["updated"] == 3
    assert first["already_applied"] is False
    assert first["by_owner"] == {"kanon-bjorn": 2, "kanon-mikkel": 1}
    owners = _owners(temp_db)
    assert owners["s1"] == "kanon-bjorn" and owners["s2"] == "kanon-bjorn"
    assert owners["s3"] == "kanon-mikkel"
    # uenighed røres ikke
    assert owners["s4"] == "kanon-bjorn"
    assert owners["s5"] == ""
    assert owners["s6"] == "system"
    assert owners["s7"] == "ukendt-ekstern"
    report = json.loads(open(first["report"], encoding="utf-8").read())
    assert len(report["moves"]) == 3
    second = mig.apply()
    assert second["updated"] == 0 and second["already_applied"] is True


def test_rollback_gendanner_fra_rapport(temp_db):
    applied = mig.apply()
    result = mig.rollback(applied["report"])
    assert result["restored"] == 3
    owners = _owners(temp_db)
    assert owners["s1"] == "discord-bjorn" and owners["s2"] == "discord-bjorn"
    assert owners["s3"] == "discord-mikkel"
