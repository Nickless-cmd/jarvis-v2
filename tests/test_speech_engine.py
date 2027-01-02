"""Offline Speech Engine contract tests. No provider, microphone or deployment."""
import asyncio
import hashlib
import time
from unittest.mock import AsyncMock

import httpx
import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from apps.api.jarvis_api.routes import speech_engine as relay, voice_live
from core.runtime import jarvisx_auth

PREFIX = "/voice/engine"
BASE = "fixture-for-offline-tests"
CID = "conv_synthetic"


def _signed(**overrides):
    now = int(time.time())
    claims = {"iss": "https://api.elevenlabs.io/convai/speech-engine",
              "sub": "convai_speech_engine_upstream", "iat": now, "exp": now + 60, **overrides}
    return jwt.encode(claims, hashlib.sha256(BASE.encode()).digest(), algorithm="HS256")


@pytest.fixture
def client(monkeypatch):
    async def fake_get(self, address, **kw):
        assert address == "https://api.elevenlabs.io/v1/convai/conversation/token"
        assert kw["params"] == {"agent_id": "seng_fixture"}
        assert kw["headers"] == {"xi-api-key": BASE + "_residency_eu"}
        return httpx.Response(200, json={"token": "test-provider-token", "conversation_id": CID},
                              request=httpx.Request("GET", address))

    def fake_verify(raw):
        return {"role": "owner" if raw == "Bearer owner-test" else "member"}

    monkeypatch.setattr(relay, "read_runtime_key", lambda name: "seng_fixture")
    monkeypatch.setattr(relay, "_get_elevenlabs_key", lambda: BASE + "_residency_eu")
    monkeypatch.setattr(jarvisx_auth, "verify_token", fake_verify)
    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)
    monkeypatch.setattr(relay, "_CALLS", {})
    app = FastAPI()
    app.include_router(voice_live.router)
    with TestClient(app) as http:
        yield http


def _ticket(client):
    response = client.post(PREFIX + "/token", headers={"Authorization": "Bearer owner-test"}, json={})
    assert response.status_code == 200 and "no-store" in response.headers["cache-control"]
    assert set(response.json()) == {"ticket", "token", "conversation_id"}
    assert response.json()["conversation_id"] == CID
    return response.json()["ticket"]


def _provider(client):
    return client.websocket_connect(PREFIX + "/ws", headers={relay._HEADER: "Bearer " + _signed()})


def _mobile(client):
    return client.websocket_connect(PREFIX + "/mobile")


def _bind(ws, ticket):
    ws.send_json({"type": "bind", "ticket": ticket})
    assert ws.receive_json() == {"type": "bound"}


def _init(ws):
    ws.send_json({"type": "init", "conversation_id": CID})
    assert ws.receive_json() == {"type": "init_ack", "auth_scheme": "hs256"}


def _turn(i, text):
    return {"type": "user_transcript", "event_id": i, "user_transcript": [
        {"role": "user", "content": "earlier"}, {"role": "agent", "content": "past answer"},
        {"role": "user", "content": text},
    ]}


def test_owner_only_no_provider_error_leak(client, monkeypatch, caplog):
    issue = AsyncMock(side_effect=RuntimeError("test-sensitive-details"))
    monkeypatch.setattr(httpx.AsyncClient, "get", issue)
    assert client.post(PREFIX + "/token", json={}).status_code == 401
    assert client.post(PREFIX + "/token", headers={"Authorization": "Bearer member-test"}).status_code == 403
    issue.assert_not_called()
    response = client.post(PREFIX + "/token", headers={"Authorization": "Bearer owner-test"}, json={})
    assert response.status_code == 502
    assert "test-sensitive-details" not in response.text + caplog.text
    assert not relay._CALLS


def test_verifies_signature_claims_and_live_socket_before_accept(client):
    for raw in ("", "garbage", _signed(iss="other"), _signed(sub="other"),
                _signed(iat=1, exp=2), _signed(iat=int(time.time()) + 500),
                _signed().rsplit(".", 1)[0] + ".AAA"):
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect(PREFIX + "/ws", headers={relay._HEADER: raw}):
                pytest.fail("unverified connection accepted")


def test_mobile_first_stream_interrupt_dedup_and_replay(client, caplog):
    ticket = _ticket(client)
    with _mobile(client) as phone:
        _bind(phone, ticket)
        with _mobile(client) as duplicate:
            duplicate.send_json({"type": "bind", "ticket": ticket})
            with pytest.raises(WebSocketDisconnect):
                duplicate.receive_json()
        with _provider(client) as provider:
            _init(provider)
            assert phone.receive_json() == {"type": "ready"}
            provider.send_json({"type": "ping"})
            assert provider.receive_json() == {"type": "pong"}
            provider.send_json(_turn(0, "private user turn"))
            original = phone.receive_json()
            assert original == {"type": "turn", "text": "private user turn", "id": original["id"]}
            phone.send_json({"type": "answer", "id": original["id"], "text": "Hej ", "final": False})
            assert provider.receive_json() == {
                "type": "agent_response", "event_id": 0, "content": "Hej ", "is_final": False,
            }
            provider.send_json(_turn(0, "duplicate"))
            provider.send_json(_turn(1, "stop"))
            current = phone.receive_json()
            assert current["text"] == "stop" and current["id"] != original["id"]
            provider.send_json(_turn(0, "late"))
            phone.send_json({"type": "answer", "id": original["id"], "text": "obsolete", "final": True})
            phone.send_json({"type": "answer", "id": current["id"], "text": "Okay", "final": True})
            assert provider.receive_json() == {
                "type": "agent_response", "event_id": 1, "content": "Okay", "is_final": False,
            }
            assert provider.receive_json() == {
                "type": "agent_response", "event_id": 1, "content": "", "is_final": True,
            }
            phone.send_json({"type": "answer", "id": current["id"], "text": "late", "final": True})
            phone.send_json({"type": "ping"})
            assert phone.receive_json() == {"type": "pong"}
            provider.send_json({"type": "close"})
            with pytest.raises(WebSocketDisconnect):
                phone.receive_json()
    assert not relay._CALLS
    assert ticket not in caplog.text and "private user turn" not in caplog.text


def test_provider_first_only_newest_turn_relayed_and_disconnect_drops_pair(client):
    ticket = _ticket(client)
    with _provider(client) as provider:
        _init(provider)
        provider.send_json(_turn(1, "interrupted"))
        provider.send_json(_turn(2, "ny besked"))
        provider.send_json({"type": "ping"})
        assert provider.receive_json() == {"type": "pong"}
        with _mobile(client) as phone:
            _bind(phone, ticket)
            assert phone.receive_json() == {"type": "ready"}
            assert phone.receive_json()["text"] == "ny besked"
            phone.close()
            with pytest.raises(WebSocketDisconnect):
                provider.receive_json()
    assert not relay._CALLS


def test_wrong_conversation_cannot_attach_or_take_over(client):
    ticket = _ticket(client)
    with _provider(client) as stranger:
        stranger.send_json({"type": "init", "conversation_id": "not-the-issued-id"})
        with pytest.raises(WebSocketDisconnect):
            stranger.receive_json()
    with _provider(client) as provider, _mobile(client) as phone:
        _init(provider)
        with _provider(client) as other:
            other.send_json({"type": "init", "conversation_id": CID})
            with pytest.raises(WebSocketDisconnect):
                other.receive_json()
        _bind(phone, ticket)
        assert phone.receive_json() == {"type": "ready"}


def test_unclaimed_ticket_expires(client, monkeypatch):
    monkeypatch.setattr(relay, "_BIND_SECONDS", 0.02)
    ticket = _ticket(client)
    client.portal.call(asyncio.sleep, 0.05)
    assert not relay._CALLS
    with _mobile(client) as phone:
        phone.send_json({"type": "bind", "ticket": ticket})
        with pytest.raises(WebSocketDisconnect):
            phone.receive_json()


def test_mobile_keepalive_and_orphan_cleanup(client, monkeypatch):
    monkeypatch.setattr(relay, "_PING_SECONDS", 0.1)
    ticket = _ticket(client)
    with _provider(client) as provider, _mobile(client) as phone:
        _init(provider)
        _bind(phone, ticket)
        assert phone.receive_json() == {"type": "ready"}
        assert phone.receive_json() == {"type": "ping"}
        phone.send_json({"type": "pong"})
        assert phone.receive_json() == {"type": "ping"}
        with pytest.raises(WebSocketDisconnect):
            provider.receive_json()
        with pytest.raises(WebSocketDisconnect):
            phone.receive_json()
    assert not relay._CALLS


def test_revised_punctuation_cannot_start_a_second_job(client):
    ticket = _ticket(client)
    with _mobile(client) as phone, _provider(client) as provider:
        _bind(phone, ticket)
        _init(provider)
        assert phone.receive_json()["type"] == "ready"
        provider.send_json(_turn(1, "Hej, Jarvis. Hvilken farve har bilen?"))
        first = phone.receive_json()
        provider.send_json(_turn(2, "Hej Jarvis. Hvilken farve har bilen?"))
        provider.send_json({"type": "ping"})
        assert provider.receive_json()["type"] == "pong"
        phone.send_json({"type": "answer", "id": first["id"], "text": "Den er blå.", "final": True})
        assert provider.receive_json() == {"type": "agent_response", "event_id": 2, "content": "Den er blå.", "is_final": False}
        assert provider.receive_json()["is_final"]
        provider.send_json(_turn(3, "..."))
        provider.send_json(_turn(4, "…"))
        provider.send_json(_turn(5, "Hvad er klokken?"))
        assert phone.receive_json()["text"] == "Hvad er klokken?"


def test_silence_releases_the_engine_without_starting_or_replacing_a_job(client):
    ticket = _ticket(client)
    with _mobile(client) as phone, _provider(client) as provider:
        _bind(phone, ticket)
        _init(provider)
        assert phone.receive_json()["type"] == "ready"
        provider.send_json(_turn(1, "..."))
        assert provider.receive_json() == {"type": "agent_response", "event_id": 1, "content": "", "is_final": True}
        provider.send_json(_turn(2, "Tjek bilen"))
        first = phone.receive_json()
        assert first["text"] == "Tjek bilen"
        provider.send_json(_turn(3, "…"))
        phone.send_json({"type": "answer", "id": first["id"], "text": "Bilen er blå.", "final": True})
        assert provider.receive_json()["content"] == "Bilen er blå."
        assert provider.receive_json()["is_final"]


def test_fast_danish_revisions_deliver_one_complete_request(client):
    ticket = _ticket(client)
    with _mobile(client) as phone, _provider(client) as provider:
        _bind(phone, ticket)
        _init(provider)
        assert phone.receive_json()["type"] == "ready"
        for index, words in enumerate((
            "Hej Jarvis.", "Hej Jarvis. Kan du fortælle mig lidt mere?",
            "Hej Jarvis. Kan du fortælle mig lidt om vores børn?",
            "Hej Jarvis. Kan du fortælle mig lidt om vores blå bil?",
        )):
            provider.send_json(_turn(index, words))
        provider.send_json({"type": "ping"})
        assert provider.receive_json()["type"] == "pong"
        first = phone.receive_json()
        assert first["text"] == "Hej Jarvis. Kan du fortælle mig lidt om vores blå bil?"
        phone.send_json({"type": "answer", "id": first["id"], "text": "Ja.", "final": True})
        assert provider.receive_json()["event_id"] == 3
        assert provider.receive_json()["is_final"]
        phone.send_json({"type": "ping"})
        assert phone.receive_json() == {"type": "pong"}


def test_pending_revision_cannot_escape_after_hangup(client):
    ticket = _ticket(client)
    with _mobile(client) as phone, _provider(client) as provider:
        _bind(phone, ticket)
        _init(provider)
        assert phone.receive_json()["type"] == "ready"
        provider.send_json(_turn(1, "Hej Jarvis."))
        provider.send_json({"type": "close"})
        with pytest.raises(WebSocketDisconnect):
            phone.receive_json()
    assert not relay._CALLS
