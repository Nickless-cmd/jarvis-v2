"""Experimental event-table fence: install guard rails, never installed automatically."""
from __future__ import annotations

import pytest

from core.runtime.session_generation_live_schema import install_event_fence


class _Res:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return list(self._rows)

    def __iter__(self):
        return iter(self._rows)


class _Conn:
    def __init__(self, *, in_transaction=True, triggers=(), columns=()):
        self.in_transaction = in_transaction
        self.triggers = list(triggers)
        self.columns = list(columns)
        self.executed = []

    def execute(self, sql, params=()):
        self.executed.append(sql)
        if "sqlite_master" in sql:
            return _Res([(t,) for t in self.triggers])
        if "PRAGMA table_info" in sql:
            return _Res([(i, c, "", 0, None, 0) for i, c in enumerate(self.columns)])
        return _Res([])


_COLS = ("session_id", "session_generation", "session_owner", "session_workspace")


def test_requires_caller_transaction():
    conn = _Conn(in_transaction=False, columns=_COLS)
    with pytest.raises(ValueError, match="caller transaction required"):
        install_event_fence(conn)


def test_refuses_when_reserved_trigger_exists():
    conn = _Conn(triggers=("session_generation_event_insert",), columns=_COLS)
    with pytest.raises(RuntimeError, match="reserved event fence exists"):
        install_event_fence(conn)


def test_refuses_when_scope_columns_missing():
    conn = _Conn(columns=("session_id",))
    with pytest.raises(RuntimeError, match="session event scope unavailable"):
        install_event_fence(conn)


def test_installs_three_triggers():
    conn = _Conn(columns=_COLS)
    install_event_fence(conn)
    created = [s for s in conn.executed if "CREATE TRIGGER" in s]
    assert len(created) == 3
    joined = " ".join(created)
    assert "session_generation_event_insert" in joined
    assert "session_generation_event_update" in joined
    assert "session_generation_event_delete" in joined
