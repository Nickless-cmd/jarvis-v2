"""Prompt capture is serialized with the classified-source pilot switch."""
import json

from core.services import prompt_capture_guard
from core.services.routine_classified_provider_scope import private_provider_call


class _Conn:
    def __init__(self, row):
        self.row = row
        self.rolled_back = False

    def execute(self, sql, params=()):
        return self

    def fetchone(self):
        return self.row

    def rollback(self):
        self.rolled_back = True

    def close(self):
        pass


def test_private_provider_call_is_denied():
    token = private_provider_call.set(True)
    try:
        with prompt_capture_guard.allowed() as ok:
            assert ok is False
    finally:
        private_provider_call.reset(token)


def test_missing_switch_row_allows_capture(monkeypatch):
    conn = _Conn(None)
    monkeypatch.setattr("core.runtime.db_core.connect", lambda: conn)
    with prompt_capture_guard.allowed() as ok:
        assert ok is True
    assert conn.rolled_back is True


def test_enabled_pilot_denies_capture(monkeypatch):
    conn = _Conn((json.dumps(True),))
    monkeypatch.setattr("core.runtime.db_core.connect", lambda: conn)
    with prompt_capture_guard.allowed() as ok:
        assert ok is False
    assert conn.rolled_back is True
