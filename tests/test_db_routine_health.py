"""Routine execution health counters."""
import sqlite3

import pytest

from core.runtime import db_routines as facade
from core.runtime import db_routine_health as health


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
    c.execute("CREATE TABLE routines (routine_id TEXT PRIMARY KEY, consecutive_failures INTEGER DEFAULT 0, updated_at TEXT)")
    c.execute("INSERT INTO routines (routine_id, consecutive_failures) VALUES ('r1', 0)")
    monkeypatch.setattr(facade, "connect", lambda: _Ctx(c))
    monkeypatch.setattr(facade, "_ensure_tables", lambda c: None)
    monkeypatch.setattr(facade, "_now", lambda: "now")
    return c


def test_failure_increments_and_success_resets(conn):
    assert health.update_execution_failure_count("r1", success=False) == 1
    assert health.update_execution_failure_count("r1", success=False) == 2
    assert health.update_execution_failure_count("r1", success=True) == 0
    assert health.get_execution_failure_count("r1") == 0


def test_missing_routine_raises_keyerror(conn):
    with pytest.raises(KeyError):
        health.get_execution_failure_count("missing")
    with pytest.raises(KeyError):
        health.update_execution_failure_count("missing", success=False)
