"""Read-only legacy erasure inventory — classification only, never mutation."""
from __future__ import annotations

import json
import sqlite3

from core.services.legacy_erasure_inventory import inspect_subject


def _db(tmp_path, *, users=(), audit=None):
    p = tmp_path / "jarvis.db"
    conn = sqlite3.connect(p)
    conn.execute("CREATE TABLE users (user_id TEXT, workspace TEXT, deleted_at TEXT)")
    conn.execute("CREATE TABLE runtime_state_kv (key TEXT, value_json TEXT)")
    for u in users:
        conn.execute("INSERT INTO users (user_id, workspace) VALUES (?, ?)", (u, "w1"))
    if audit is not None:
        conn.execute(
            "INSERT INTO runtime_state_kv (key, value_json) VALUES ('user_audit_log', ?)",
            (json.dumps(audit),),
        )
    conn.commit()
    conn.close()
    return p


def test_invalid_user_id_is_unknown(tmp_path):
    out = inspect_subject("bad id!", registry_path=tmp_path / "users.json")
    assert out == {"classification": "unknown", "mutation_performed": False}


def test_present_user_is_canonical(tmp_path, monkeypatch):
    from core.runtime import db_core

    p = _db(tmp_path, users=["u1"])
    monkeypatch.setattr(db_core, "DB_PATH", p)
    out = inspect_subject("u1", registry_path=tmp_path / "users.json")
    assert out["classification"] == "active_or_present_canonical"
    assert out["mutation_performed"] is False


def test_deleted_user_with_audit_and_registry_collision(tmp_path, monkeypatch):
    from core.runtime import db_core

    p = _db(tmp_path, audit=[{"user_id": "u1", "action": "delete:hard"}])
    monkeypatch.setattr(db_core, "DB_PATH", p)
    reg = tmp_path / "users.json"
    reg.write_text(json.dumps({"users": [{"discord_id": "u1"}]}))
    out = inspect_subject("u1", registry_path=reg)
    assert out["classification"] == "legacy_collision"


def test_deleted_user_with_audit_and_no_collision_is_candidate(tmp_path, monkeypatch):
    from core.runtime import db_core

    p = _db(tmp_path, audit=[{"user_id": "u1", "action": "delete:hard"}])
    monkeypatch.setattr(db_core, "DB_PATH", p)
    reg = tmp_path / "users.json"
    reg.write_text(json.dumps({"users": [{"discord_id": "other"}]}))
    out = inspect_subject("u1", registry_path=reg)
    assert out["classification"] == "historical_candidate"


def test_audit_without_hard_delete_is_unknown(tmp_path, monkeypatch):
    from core.runtime import db_core

    p = _db(tmp_path, audit=[{"user_id": "u1", "action": "delete:soft"}])
    monkeypatch.setattr(db_core, "DB_PATH", p)
    reg = tmp_path / "users.json"
    reg.write_text(json.dumps({"users": []}))
    assert inspect_subject("u1", registry_path=reg)["classification"] == "unknown"
