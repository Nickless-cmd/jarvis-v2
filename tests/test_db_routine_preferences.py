"""Owner-scoped routine inbox preferences."""
import json
import sqlite3

import pytest

from core.runtime import db_routines as facade
from core.runtime import db_routine_preferences as prefs


class _Ctx:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self.conn

    def __exit__(self, *args):
        self.conn.commit()
        return False


@pytest.fixture
def conn(monkeypatch):
    c = sqlite3.connect(":memory:")
    c.execute(
        "CREATE TABLE routine_inbox_preferences (owner_user_id TEXT, routine_id TEXT, "
        "policy_enc BLOB, created_at TEXT, updated_at TEXT, PRIMARY KEY(owner_user_id, routine_id))"
    )
    monkeypatch.setattr(facade, "connect", lambda: _Ctx(c))
    monkeypatch.setattr(facade, "_ensure_tables", lambda c: None)
    monkeypatch.setattr(facade, "_now", lambda: "now")
    monkeypatch.setattr(facade, "seal", lambda owner, blob: blob)
    monkeypatch.setattr(facade, "_json_bytes", lambda policy: json.dumps(dict(policy)).encode())
    monkeypatch.setattr(facade, "_open_json", lambda owner, blob: json.loads(blob))
    return c


def test_requires_owner(conn):
    with pytest.raises(ValueError):
        prefs.set_inbox_preference("", policy={"quiet": True})
    assert prefs.get_inbox_preference("") == {}


def test_roundtrip_and_overwrite(conn):
    prefs.set_inbox_preference("u1", policy={"quiet": True})
    assert prefs.get_inbox_preference("u1") == {"quiet": True}
    prefs.set_inbox_preference("u1", policy={"quiet": False})
    assert prefs.get_inbox_preference("u1") == {"quiet": False}


def test_missing_row_returns_empty_dict(conn):
    assert prefs.get_inbox_preference("u1") == {}


def test_routine_scope_is_separate(conn):
    prefs.set_inbox_preference("u1", routine_id="r1", policy={"a": 1})
    prefs.set_inbox_preference("u1", routine_id="r2", policy={"a": 2})
    assert prefs.get_inbox_preference("u1", routine_id="r1") == {"a": 1}
    assert prefs.get_inbox_preference("u1", routine_id="r2") == {"a": 2}
