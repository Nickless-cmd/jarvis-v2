"""Reconciliation: owner-scoped, fail-closed on missing intent or authority."""
import pytest

from core.services import routine_pause_reconciliation as rec


class _Row(dict):
    def __getitem__(self, k):
        return dict.__getitem__(self, k)


class _Conn:
    def __init__(self, intent=None):
        self.intent = intent
        self.executed = []
    def execute(self, sql, *a):
        self.executed.append(sql)
        if "routine_pause_intents" in sql:
            intent = self.intent
            return type("R", (), {"fetchone": lambda self: intent})()
        return type("R", (), {"fetchone": lambda self: None, "fetchall": lambda self: []})()
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def close(self): pass
    def rollback(self): pass


def test_reconcile_rejects_missing_intent(monkeypatch):
    conn = _Conn(intent=None)
    monkeypatch.setattr("core.services.routine_pause_transaction._claims", lambda: ("p", "owner", "s", 0, "w"))
    monkeypatch.setattr("core.services.routine_pause_transaction._connect", lambda: conn)
    monkeypatch.setattr("core.services.routine_pause_transaction._enable_writer", lambda c: None)
    monkeypatch.setattr("core.services.routine_pause_transaction._verify_schema", lambda c: None)
    with pytest.raises(PermissionError):
        rec.reconcile("ap-1")


def test_reconcile_rejects_foreign_principal(monkeypatch):
    intent = _Row(principal="other", workspace="w", session_id="s", session_epoch=1,
                  authority_epoch=1, routine_id="r1", approval_id="ap-1")
    conn = _Conn(intent=intent)
    monkeypatch.setattr("core.services.routine_pause_transaction._claims", lambda: ("p", "owner", "s", 0, "w"))
    monkeypatch.setattr("core.services.routine_pause_transaction._connect", lambda: conn)
    monkeypatch.setattr("core.services.routine_pause_transaction._enable_writer", lambda c: None)
    monkeypatch.setattr("core.services.routine_pause_transaction._verify_schema", lambda c: None)
    with pytest.raises(PermissionError):
        rec.reconcile("ap-1")


def test_reconcile_committed_rejects_missing_intent(monkeypatch):
    conn = _Conn(intent=None)
    monkeypatch.setattr("core.services.routine_pause_transaction._connect", lambda: conn)
    monkeypatch.setattr("core.services.routine_pause_transaction._enable_writer", lambda c: None)
    monkeypatch.setattr("core.services.routine_pause_transaction._verify_schema", lambda c: None)
    with pytest.raises(PermissionError):
        rec.reconcile_committed("ap-1")


def test_reconcile_committed_rejects_non_delivered(monkeypatch):
    intent = _Row(state="pending", principal="p", workspace="w", session_id="s",
                  session_epoch=1, authority_epoch=1, routine_id="r1", approval_id="ap-1")
    conn = _Conn(intent=intent)
    monkeypatch.setattr("core.services.routine_pause_transaction._connect", lambda: conn)
    monkeypatch.setattr("core.services.routine_pause_transaction._enable_writer", lambda c: None)
    monkeypatch.setattr("core.services.routine_pause_transaction._verify_schema", lambda c: None)
    with pytest.raises(PermissionError):
        rec.reconcile_committed("ap-1")


def test_reconcile_batch_empty_returns_after_and_zero(monkeypatch):
    class C:
        def execute(self, sql, *a):
            return type("R", (), {"fetchall": lambda self: [], "fetchone": lambda self: None})()
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def close(self): pass
        def rollback(self): pass
    monkeypatch.setattr("core.services.routine_pause_transaction._connect", lambda: C())
    monkeypatch.setattr("core.services.routine_pause_transaction._enable_writer", lambda c: None)
    monkeypatch.setattr("core.services.routine_pause_transaction._verify_schema", lambda c: None)
    after, count = rec.reconcile_batch("", limit=5)
    assert after == "" and count == 0
