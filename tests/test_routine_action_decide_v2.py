"""Experimental archive transaction refuses anything but a valid owner decision."""
from types import SimpleNamespace

import pytest

from core.services import routine_action_decide_v2 as decide_v2


def test_non_bool_approved_is_refused():
    with pytest.raises(PermissionError, match="action unavailable"):
        decide_v2.decide("a1", approved="yes")


def test_non_owner_is_refused(monkeypatch):
    from core.services import routine_pause_transaction as pause
    monkeypatch.setattr(pause, "_claims", lambda: ("u1", "member", "s1", 0, "w1"))
    with pytest.raises(PermissionError, match="action unavailable"):
        decide_v2.decide("a1", approved=True)


class _Conn:
    def __init__(self):
        self.statements = []

    def execute(self, sql, params=()):
        self.statements.append(sql)
        return SimpleNamespace(fetchone=lambda: None, rowcount=0)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def close(self):
        pass


def test_missing_manifest_row_is_refused_inside_a_writer_transaction(monkeypatch):
    from core.services import routine_action_manifest_v2 as manifests
    from core.services import routine_pause_transaction as pause
    conn = _Conn()
    monkeypatch.setattr(pause, "_claims", lambda: ("u1", "owner", "s1", 9e9, "w1"))
    monkeypatch.setattr(pause, "_connect", lambda: conn)
    monkeypatch.setattr(pause, "_verify_schema", lambda c: None)
    monkeypatch.setattr(manifests, "verify_schema", lambda c: None)
    with pytest.raises(PermissionError, match="action unavailable"):
        decide_v2.decide("a1", approved=True)
    assert "BEGIN IMMEDIATE" in conn.statements


def test_receipt_mac_binds_the_decision_and_the_event():
    action = {"action_id": "a1", "mac": "m1"}
    delivered = decide_v2._receipt_mac(b"k", action, 1, "delivered", "e1", "archived")
    denied = decide_v2._receipt_mac(b"k", action, 0, "denied", "", "")
    assert delivered != denied
    assert len(delivered) == 64
    assert delivered == decide_v2._receipt_mac(b"k", action, 1, "delivered", "e1", "archived")
