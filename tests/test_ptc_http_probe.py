"""Exercise the V2 request-to-worker boundaries with real PTC and synthetic SSE."""

import io
import json
import secrets
import threading
import urllib.request

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.mark.strikt_session_ejer
def test_owner_code_bash_read_across_v2_frames(isolated_runtime, tmp_path, monkeypatch):
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import (
        jarvisx_user_routing_middleware,
    )
    from apps.api.jarvis_api.routes import chat, chat_stream_v2
    from core.auth import profiles

    from core.runtime import db_core, jarvisx_auth

    from scripts import run_isolated_api

    config = isolated_runtime.config
    path = run_isolated_api.resolve_db_path(str(db_core.DB_PATH))
    assert path.is_relative_to(tmp_path) and config.CONFIG_DIR.is_relative_to(tmp_path)
    monkeypatch.setattr(profiles, "AUTH_PROFILES_DIR", config.AUTH_PROFILES_DIR)
    assert profiles.AUTH_PROFILES_DIR.is_relative_to(tmp_path)
    monkeypatch.setenv("JARVISX_AUTH_REQUIRED", "1")
    monkeypatch.setenv("JARVISX_AUTH_SECRET", secrets.token_hex(32))
    settings = {
        "visible_model_provider": "ollama",
        "visible_model_name": "deepseek-v4.1-flash:cloud",
        "server_authoritative_runs": True,
        "encryption_kek": secrets.token_hex(32),
    }
    config.SETTINGS_FILE.write_text(json.dumps(settings))
    defaults = chat_stream_v2.load_settings()
    assert (defaults.visible_model_provider, defaults.visible_model_name) == (
        "ollama",
        "deepseek-v4.1-flash:cloud",
    )
    uid = "external-test"
    from tests.test_db_agent_integration_alias import identity
    from core.services import workspace_trust

    identity("account", uid, "eval", "owner")
    workspace_trust.set_trusted(uid, "container", "repo", True)
    for profile in ("default", "deepseek"):
        profiles.save_provider_credentials(
            profile=profile,
            provider="deepseek",
            credentials={"api_key": secrets.token_hex(32)},
        )
    token = jarvisx_auth.issue_token(user_id="account", role="owner")["token"]
    sample = config.PROJECT_ROOT / "core/services/ptc_bash_read.py"
    script = f"""
    const path = {json.dumps(str(sample))};
    const values = await Promise.all(['bytes', 'lines'].map(op => tools.bash_read({{op, path}})));
    inspect(values.map(r => parseInt(r.text)));
    """
    args = {"code": script, "description": "Count bytes and lines"}
    tc = {
        "index": 0,
        "id": "call_batch",
        "type": "function",
        "function": {"name": "run_code", "arguments": json.dumps(args)},
    }
    prompts, results = [], {}

    def frame(delta, reason=None):
        d = {"choices": [{"index": 0, "delta": delta, "finish_reason": reason}]}
        return f"data: {json.dumps(d)}\n\n"

    def record(payload):
        system = "\n".join(
            m["content"] for m in payload["messages"] if m["role"] == "system"
        )
        prompts.append("tools.bash_read({" in system)
        for msg in payload["messages"]:
            if msg["role"] == "tool" and msg.get("tool_call_id") in {"call_batch", "call_next"}:
                results[msg["tool_call_id"]] = json.JSONDecoder().raw_decode(msg["content"])[0]

    def synthetic_http(self, request):
        if request.url.host != "api.deepseek.com":
            raise httpx.ConnectError("offline")
        record(json.loads(request.content))
        data = frame({"role": "assistant", "tool_calls": [tc]}) + frame(
            {}, "tool_calls"
        )
        return httpx.Response(
            200,
            content=data + "data: [DONE]\n\n",
            headers={"Content-Type": "text/event-stream"},
        )

    guarded_open = urllib.request.urlopen

    def synthetic_follow(req, *args, **kwargs):
        if not getattr(req, "full_url", "").startswith("https://api.deepseek.com/"):
            return guarded_open(req, *args, **kwargs)
        record(json.loads(req.data))
        if len(prompts) == 2:
            # Exercise dispatch again after the V2 relay has advanced frames.
            follow_args = {"description": "Count reversed", "code": script.replace("'bytes', 'lines'", "'lines', 'bytes'")}
            second = {**tc, "id": "call_next",
                      "function": {"name": "run_code", "arguments": json.dumps(follow_args)}}
            data = frame({"role": "assistant", "tool_calls": [second]}) + frame({}, "tool_calls")
            return io.BytesIO((data + "data: [DONE]\n\n").encode())
        data = frame({"role": "assistant", "content": "Optælling klar."}) + frame(
            {}, "stop"
        )
        return io.BytesIO((data + "data: [DONE]\n\n").encode())

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", synthetic_http)
    monkeypatch.setattr(urllib.request, "urlopen", synthetic_follow)
    app = FastAPI()
    app.middleware("http")(jarvisx_user_routing_middleware)
    app.include_router(chat.router)
    app.include_router(chat_stream_v2.router)
    prior_workers = set(threading.enumerate())
    with TestClient(app, headers={"Authorization": f"Bearer {token}"}) as client:
        r = client.post(
            "/chat/sessions",
            json={
                "kind": "code",
                "workspace_kind": "container",
                "workspace_root": "repo",
            },
        )
        assert r.status_code == 200
        sid = r.json()["session"]["id"]
        try:
            resp = client.post(
                "/chat/stream/v2",
                json={
                    "message": "Count file sizes and lines",
                    "mode": "code",
                    "surface": "desk",
                    "provider_choice": "deepseek",
                    "model": "deepseek-flash",
                    "session_id": sid,
                },
            )
        finally:
            for prefix in ("jarvis-user-run", "outcome-persist-"):
                for worker in threading.enumerate():
                    if worker not in prior_workers and worker.name.startswith(prefix):
                        worker.join(timeout=10)
                        assert not worker.is_alive()
        assert prompts == [True, True, True]
        expected = [sample.stat().st_size, sample.read_bytes().count(b"\n")]
        for cid, values in (("call_batch", expected), ("call_next", expected[::-1])):
            assert results[cid]["exit_code"] == 0 and results[cid]["subcalls"] == 2
            assert results[cid]["inspected"] == [values]
        assert (
            resp.status_code == 200
            and "message_stop" in resp.text
            and "Opt" in resp.text
        )
