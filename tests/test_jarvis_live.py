"""Offline WebRTC offer/answer contract. No provider or device access."""
from unittest.mock import AsyncMock, Mock

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from apps.api.jarvis_api.routes import jarvis_live as live, voice_live
from core.runtime import jarvisx_auth

PATH = "/voice/jarvis-live/call"
OWNER = {"Authorization": "Bearer synthetic-owner"}
VOICE = "voice_synthetic"
KEY = "provider-credential-fixture"
OFFER = ("v=0\r\nm=audio 9 UDP/TLS/RTP/SAVPF 111\r\n"
         "a=ice-pwd:synthetic-offer-password\r\nm=application 9 UDP/DTLS/SCTP webrtc-datachannel\r\n")
ANSWER = OFFER.replace("synthetic-offer", "synthetic-answer")
BODY = {"mode": "chat", "probe": False, "sdp": OFFER}


@pytest.fixture
def relay(monkeypatch):
    def verify(raw):
        return {"role": "owner" if raw == OWNER["Authorization"] else "member"}

    config = Mock(side_effect={"openai_api_key": KEY, "openai_jarvis_live_voice_id": VOICE}.__getitem__)
    upstream = AsyncMock(return_value=httpx.Response(201, json={
        "session": {"id": "private-live-id"},
        "transport": {"type": "webrtc", "sdp": ANSWER},
    }))
    monkeypatch.setattr(jarvisx_auth, "verify_token", verify)
    monkeypatch.setattr(live, "read_runtime_key", config)
    monkeypatch.setattr(httpx.AsyncClient, "post", upstream)
    app = FastAPI()
    app.include_router(voice_live.router)
    with TestClient(app) as client:
        yield client, config, upstream


@pytest.mark.parametrize("mode,probe", [("chat", False), ("code", False), ("chat", True)])
def test_private_client_delegation_webrtc(relay, mode, probe, caplog):
    client, config, upstream = relay
    response = client.post(PATH, headers=OWNER, json={**BODY, "mode": mode, "probe": probe})
    assert response.status_code == 200 and response.json() == {"sdp": ANSWER}
    assert "no-store" in response.headers["cache-control"]
    assert config.call_count == 2
    upstream.assert_awaited_once()
    args, kwargs = upstream.await_args
    assert args == ("https://api.openai.com/v1/live/sessions",)
    assert kwargs["headers"] == {"Authorization": "Bearer " + KEY}
    assert kwargs["json"] == {"session": live.build_session(VOICE, mode, probe),
                               "transport": {"type": "webrtc", "sdp": OFFER}}
    session = kwargs["json"]["session"]
    assert session["model"] == "gpt-live-1.2"
    assert session["delegation"] == {"type": "client"}
    assert session["store"] is False
    assert session["audio"] == {"output": {"voice": {"id": VOICE}}}
    assert "tools" not in session and "responses" not in session
    assert live._VOICE in session["instructions"]
    if probe:
        assert "Jeg hører dig" in session["instructions"]
        assert "Delegér intet" in session["instructions"] and live._DELEGATION not in session["instructions"]
    else:
        assert "session.commentary.append" in session["instructions"]
        assert mode.title() in session["instructions"] and live._DELEGATION in session["instructions"]
    assert "synthetic-owner" not in str(kwargs)
    assert all(value not in caplog.text for value in (KEY, "synthetic-offer", "synthetic-answer", VOICE))


def test_requires_authenticated_owner_before_issuing_call(relay):
    client, config, upstream = relay
    assert client.post(PATH, json=BODY).status_code == 401
    assert client.post(PATH, headers={"Authorization": "Bearer member"}, json=BODY).status_code == 403
    config.assert_not_called()
    upstream.assert_not_called()


@pytest.mark.parametrize("patch", [
    {"mode": "admin"}, {"sdp": "invalid"}, {"sdp": OFFER.split("m=application")[0]},
    {"sdp": "x" * 65537}, {"probe": "false"}, {"key": "other-credential"},
    {"delegation": {"type": "responses"}}, {"store": True}, {"voice": "marin"},
])
def test_bad_input_and_overrides_rejected_without_reflecting_credentials(relay, patch, caplog):
    client, config, upstream = relay
    response = client.post(PATH, headers=OWNER, json={**BODY, **patch})
    assert response.status_code == 422
    assert "synthetic-offer" not in response.text + caplog.text
    assert "other-credential" not in response.text + caplog.text
    config.assert_not_called()
    upstream.assert_not_called()


@pytest.mark.parametrize("setting", [("", VOICE), (KEY, None), (KEY, "marin"), RuntimeError(KEY)])
def test_unconfigured_never_substitutes_another_voice(relay, setting, caplog):
    client, config, upstream = relay
    config.side_effect = setting
    response = client.post(PATH, headers=OWNER, json=BODY)
    assert response.status_code == 503
    assert KEY not in response.text + caplog.text
    upstream.assert_not_called()


@pytest.mark.parametrize("result,status", [
    (httpx.Response(403, text=KEY), 502), (httpx.Response(201, text=KEY), 502),
    (httpx.Response(201, json={"transport": {"type": "webrtc", "sdp": KEY}}), 502),
    (httpx.Response(201, json={"transport": {"type": "websocket", "sdp": ANSWER}}), 502),
    (httpx.ReadTimeout(KEY), 504), (RuntimeError(KEY), 502),
])
def test_provider_failure_does_not_log_or_reflect_provider_details(relay, result, status, caplog):
    client, _, upstream = relay
    if isinstance(result, Exception):
        upstream.side_effect = result
    else:
        upstream.return_value = result
    response = client.post(PATH, headers=OWNER, json=BODY)
    assert response.status_code == status
    assert all(v not in response.text + caplog.text for v in (KEY, "synthetic-answer", "synthetic-offer"))
    upstream.assert_awaited_once()
