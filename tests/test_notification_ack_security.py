"""Security tests for transport/escalation ack ownership enforcement (rev3 §12.4)."""
from fastapi import FastAPI
from fastapi.testclient import TestClient

import apps.api.jarvis_api.routes.presence as presence_routes
import core.services.notification_router as nr


class _DummyTimer:
    def __init__(self) -> None:
        self.cancel_count = 0

    def cancel(self) -> None:
        self.cancel_count += 1


def _client(monkeypatch, uid):
    monkeypatch.setattr(presence_routes, "_current_user", lambda: uid)
    app = FastAPI()
    app.include_router(presence_routes.router)
    return TestClient(app)


def test_http_ack_missing_principal_returns_401_and_preserves_pending(monkeypatch):
    nr.reset_delivery()
    t = _DummyTimer()
    nr._PENDING["n1"] = {"user_id": "bjorn", "payload": {}, "kind": "x", "remaining": [], "timer": t}
    try:
        for absent in (None, "", "   "):
            c = _client(monkeypatch, absent)
            r = c.post("/notifications/ack", json={"notif_id": "n1"})
            assert r.status_code == 401
        assert "n1" in nr._PENDING
        assert t.cancel_count == 0
    finally:
        nr.reset_delivery()


def test_http_ack_foreign_and_unknown_return_identical_denial(monkeypatch):
    nr.reset_delivery()
    t = _DummyTimer()
    nr._PENDING["n-bjorn"] = {"user_id": "bjorn", "payload": {}, "kind": "x", "remaining": [], "timer": t}
    try:
        c = _client(monkeypatch, "alice")
        r_foreign = c.post("/notifications/ack", json={"notif_id": "n-bjorn"})
        r_unknown = c.post("/notifications/ack", json={"notif_id": "n-missing"})
        r_spoofed = c.post("/notifications/ack", json={"notif_id": "n-bjorn", "user_id": "bjorn"})

        assert r_foreign.status_code == r_unknown.status_code == r_spoofed.status_code == 200
        assert r_foreign.json() == r_unknown.json() == r_spoofed.json() == {"ok": False}
        assert "n-bjorn" in nr._PENDING
        assert t.cancel_count == 0
    finally:
        nr.reset_delivery()


def test_http_ack_authorized_cancels_timer_and_repeat_returns_false(monkeypatch):
    nr.reset_delivery()
    t_own = _DummyTimer()
    t_other = _DummyTimer()
    nr._PENDING["n1"] = {"user_id": "bjorn", "payload": {}, "kind": "x", "remaining": [], "timer": t_own}
    nr._PENDING["n2"] = {"user_id": "alice", "payload": {}, "kind": "x", "remaining": [], "timer": t_other}
    try:
        c = _client(monkeypatch, "bjorn")
        r1 = c.post("/notifications/ack", json={"notif_id": "n1"})
        assert r1.status_code == 200 and r1.json() == {"ok": True}
        assert "n1" not in nr._PENDING
        assert t_own.cancel_count == 1
        assert "n2" in nr._PENDING
        assert t_other.cancel_count == 0

        r2 = c.post("/notifications/ack", json={"notif_id": "n1"})
        assert r2.status_code == 200 and r2.json() == {"ok": False}
        assert t_own.cancel_count == 1
    finally:
        nr.reset_delivery()


def test_direct_ack_missing_principal_or_unknown_id_does_not_mutate():
    nr.reset_delivery()
    t = _DummyTimer()
    nr._PENDING["n1"] = {"user_id": "bjorn", "payload": {}, "kind": "x", "remaining": [], "timer": t}
    try:
        assert nr.ack("n1", "") is False
        assert nr.ack("n1", "   ") is False
        assert nr.ack("n1", None) is False
        assert nr.ack("", "bjorn") is False
        assert nr.ack("unknown", "bjorn") is False
        assert "n1" in nr._PENDING
        assert t.cancel_count == 0
    finally:
        nr.reset_delivery()


def test_direct_ack_foreign_owner_does_not_pop_or_cancel_timer():
    nr.reset_delivery()
    t = _DummyTimer()
    nr._PENDING["n1"] = {"user_id": "bjorn", "payload": {}, "kind": "x", "remaining": [], "timer": t}
    try:
        assert nr.ack("n1", "alice") is False
        assert "n1" in nr._PENDING
        assert t.cancel_count == 0
    finally:
        nr.reset_delivery()


def test_direct_ack_cancels_timer_only_for_authorized_item_and_repeat_false():
    nr.reset_delivery()
    t_target = _DummyTimer()
    t_sibling = _DummyTimer()
    t_foreign = _DummyTimer()
    nr._PENDING["n-target"] = {"user_id": "bjorn", "payload": {}, "kind": "x", "remaining": [], "timer": t_target}
    nr._PENDING["n-sibling"] = {"user_id": "bjorn", "payload": {}, "kind": "x", "remaining": [], "timer": t_sibling}
    nr._PENDING["n-foreign"] = {"user_id": "alice", "payload": {}, "kind": "x", "remaining": [], "timer": t_foreign}
    try:
        assert nr.ack("n-target", "bjorn") is True
        assert "n-target" not in nr._PENDING
        assert t_target.cancel_count == 1
        assert "n-sibling" in nr._PENDING and t_sibling.cancel_count == 0
        assert "n-foreign" in nr._PENDING and t_foreign.cancel_count == 0

        assert nr.ack("n-target", "bjorn") is False
        assert t_target.cancel_count == 1
    finally:
        nr.reset_delivery()


def test_ack_does_not_settle_inbox_or_feed_source(isolated_runtime, monkeypatch):
    from core.services import notifikationer as lager

    monkeypatch.setattr(nr, "_deliver_to_channel", lambda *a, **k: True)
    monkeypatch.setattr(nr, "is_quiet_hours", lambda *a, **k: False)

    res = nr.route_proactive_notification(
        "bjorn", "reach_out", {"preview": "hej", "body": "Skal ikke afsluttes af ack"},
        importance="normal",
    )
    assert res["delivered"] is True
    before = lager.aabne("bjorn", er_owner=True)
    assert len(before) == 1

    nr.reset_delivery()
    t = _DummyTimer()
    nr._PENDING["n-feed"] = {"user_id": "bjorn", "payload": {}, "kind": "reach_out", "remaining": [], "timer": t}
    try:
        assert nr.ack("n-feed", "bjorn") is True
        assert t.cancel_count == 1
        assert nr.ack("n-feed", "bjorn") is False
        after = lager.aabne("bjorn", er_owner=True)
        assert after == before
    finally:
        nr.reset_delivery()
