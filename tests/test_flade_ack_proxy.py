"""Loopback ACK forwarding never claims success on an unknown owner."""
import asyncio
from types import SimpleNamespace

from core.services import flade_ack_proxy


def _location(**overrides):
    base = dict(local_available=False, lifecycle="running", producer_process="api",
                run_id="run-1", session_id="sess-1")
    base.update(overrides)
    return SimpleNamespace(**base)


def _scope(**overrides):
    base = dict(run="run-1", session="sess-1", principal="p1", workspace="w1")
    base.update(overrides)
    return SimpleNamespace(**base)


def _run(location, scope, authorization="Bearer token", body=None):
    return asyncio.run(flade_ack_proxy.forward_to_owner(location, scope, authorization, body or {}))


def test_local_or_foreign_location_is_not_forwarded():
    scope = _scope()
    assert _run(_location(local_available=True), scope) is False
    assert _run(_location(lifecycle="stopped"), scope) is False
    assert _run(_location(producer_process="worker"), scope) is False
    assert _run(_location(run_id="other-run"), scope) is False
    assert _run(_location(session_id="other-session"), scope) is False


def test_missing_internal_token_is_not_forwarded(monkeypatch):
    monkeypatch.setattr("core.services.jarvisx_bridge.internal_dispatch_token", lambda: "")
    assert _run(_location(), _scope()) is False


class _FakeResponse:
    def __init__(self, status_code):
        self.status_code = status_code


class _FakeClient:
    status_code = 204
    calls = []

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, url, headers=None, json=None):
        _FakeClient.calls.append((url, headers, json))
        return _FakeResponse(_FakeClient.status_code)


def test_ack_status_mapping_and_payload(monkeypatch):
    monkeypatch.setattr("core.services.jarvisx_bridge.internal_dispatch_token", lambda: "tok")
    monkeypatch.setattr("core.services.jarvisx_bridge._port_for_process", lambda proc: 8080)
    monkeypatch.setattr("httpx.AsyncClient", _FakeClient)
    scope = _scope()
    _FakeClient.calls = []
    _FakeClient.status_code = 204
    assert _run(_location(), scope) is True
    _FakeClient.status_code = 425
    assert _run(_location(), scope) == "pending_terminal"
    _FakeClient.status_code = 500
    assert _run(_location(), scope) is False
    url, headers, payload = _FakeClient.calls[-1]
    assert url.endswith("/api/internal/run-render-ack")
    assert payload["principal"] == "p1"
    assert payload["workspace"] == "w1"


def test_transport_error_is_false(monkeypatch):
    monkeypatch.setattr("core.services.jarvisx_bridge.internal_dispatch_token", lambda: "tok")

    class _Boom:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            raise RuntimeError("nede")

        async def __aexit__(self, *args):
            return False

    monkeypatch.setattr("httpx.AsyncClient", _Boom)
    assert _run(_location(), _scope()) is False
