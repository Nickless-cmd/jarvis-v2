"""Discord DM-levering: sti-normalisering, ejer-vagt og fejlgrener."""
from core.services import discord_direct_message as ddm


class _FakeGateway:
    def __init__(self, *, owner=True, connected=False):
        self._owner = owner
        self._status = {"connected": connected}
        self._client = None
        self._loop = None
        self.dispatched = []
        self.sent = []

    def _is_gateway_owner(self):
        return self._owner

    def _dispatch_to_runtime(self, name, payload):
        self.dispatched.append((name, payload))
        return {"status": "dispatched"}

    def _normaliser_stier(self, file_path):
        return ddm._normaliser_stier(file_path)

    def _open_dm_and_send(self, *a, **kw):
        self.sent.append((a, kw))
        return {"status": "sent"}


def test_normaliser_stier_always_returns_a_list():
    assert ddm._normaliser_stier(None) == []
    assert ddm._normaliser_stier("") == []
    assert ddm._normaliser_stier("a.png") == ["a.png"]
    assert ddm._normaliser_stier(["a.png", " b.png ", ""]) == ["a.png", "b.png"]
    assert ddm._normaliser_stier(("a.png",)) == ["a.png"]


def test_send_dm_to_owner_is_skipped_in_the_test_env():
    assert ddm.send_dm_to_owner("hello") == {"status": "skipped", "reason": "pytest"}


def test_send_dm_to_user_dispatches_over_the_bridge(monkeypatch):
    gw = _FakeGateway(owner=False)
    monkeypatch.setattr(ddm, "_gateway", lambda: gw)
    res = ddm.send_dm_to_user("123", "hi", file_path=["a.png", "b.png"])
    assert res == {"status": "dispatched"}
    name, payload = gw.dispatched[0]
    assert name == "send_dm_to_user"
    assert payload["file_paths"] == ["a.png", "b.png"]
    assert payload["recipient_discord_id"] == "123"


def test_send_dm_to_user_refuses_an_unknown_recipient(monkeypatch):
    gw = _FakeGateway(owner=True)
    monkeypatch.setattr(ddm, "_gateway", lambda: gw)
    monkeypatch.setattr("core.identity.users.load_users", lambda: [])
    res = ddm.send_dm_to_user("999", "hi")
    assert res["status"] == "error"
    assert "unknown-recipient" in res["reason"]
    assert gw.sent == []


def test_send_dm_to_user_names_a_known_recipient(monkeypatch):
    gw = _FakeGateway(owner=True)
    monkeypatch.setattr(ddm, "_gateway", lambda: gw)
    user = type("U", (), {"discord_id": "123", "name": "Mikkel"})()
    monkeypatch.setattr("core.identity.users.load_users", lambda: [user])
    res = ddm.send_dm_to_user("123", "hi")
    assert res["status"] == "sent" and res["recipient_name"] == "Mikkel"


def test_open_dm_and_send_reports_a_disconnected_gateway(monkeypatch):
    gw = _FakeGateway(owner=True, connected=False)
    monkeypatch.setattr(ddm, "_gateway", lambda: gw)
    res = ddm._open_dm_and_send(123, "hi", 1.0, max_retries=1)
    assert res == {"status": "error", "reason": "discord-not-connected"}
