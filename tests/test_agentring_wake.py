"""Tests for agentring_wake — SMS-svar → self-wakeup i den rette session."""
from __future__ import annotations

import json

import pytest

from core.services import agentring_wake as aw


@pytest.fixture(autouse=True)
def _state_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_AGENTRING_STATE_DIR", str(tmp_path))
    return tmp_path


def _fake_mcp(monkeypatch, *, replies=None, send_msg_id="msg_send_1"):
    kald: list[tuple] = []

    def fake_call(navn, vaerktoej, arguments=None):
        kald.append((navn, vaerktoej, arguments))
        if vaerktoej == "send_message":
            return {"structuredContent": {"msg_id": send_msg_id}}
        if vaerktoej == "get_replies":
            return {"structuredContent": {"replies": list(replies or [])}}
        return {"status": "error", "error": f"ukendt værktøj {vaerktoej}"}

    from core.services import mcp_manager
    monkeypatch.setattr(mcp_manager, "call", fake_call)
    return kald


def _fake_wake(monkeypatch):
    kald: list[dict] = []

    def fake_schedule(**kwargs):
        kald.append(kwargs)
        return {"status": "ok", "wakeup_id": "wake-test"}

    from core.services import self_wakeup
    monkeypatch.setattr(self_wakeup, "schedule_self_wakeup", fake_schedule)
    return kald


def test_send_message_binder_msg_id_til_session(monkeypatch):
    _fake_mcp(monkeypatch)
    res = aw.send_message(
        "hej", session_id="sess-1", user_id="u1", workspace_name="bjorn",
    )
    assert res["status"] == "ok" and res["bound"] is True
    bindings = json.loads((aw._state_dir() / aw._BINDINGS).read_text())
    assert bindings["msg_send_1"]["session_id"] == "sess-1"


def test_svar_paa_bundet_besked_vaekker_sessionen(monkeypatch):
    _fake_mcp(monkeypatch)
    wakes = _fake_wake(monkeypatch)
    aw.send_message("hej", session_id="sess-1", user_id="u1", workspace_name="bjorn")

    _fake_mcp(monkeypatch, replies=[{
        "msg_id": "msg_reply_1", "text": "modtaget",
        "answers_msg_id": "msg_send_1",
    }])
    res = aw.poll_once(force=True)

    assert res["status"] == "ok" and res["nye"] == 1
    assert len(wakes) == 1
    assert wakes[0]["session_id"] == "sess-1"
    assert wakes[0]["user_id"] == "u1"
    assert "modtaget" in wakes[0]["prompt"]


def test_svar_uden_binding_vaekker_ingen_men_gemmes(monkeypatch):
    _fake_mcp(monkeypatch, replies=[{
        "msg_id": "msg_reply_ukendt", "text": "hej",
        "answers_msg_id": "msg_ukendt",
    }])
    wakes = _fake_wake(monkeypatch)
    res = aw.poll_once(force=True)

    assert wakes == []
    assert res["unbound"] == ["msg_reply_ukendt"]
    log = (aw._state_dir() / aw._REPLIES).read_text().strip().splitlines()
    assert len(log) == 1 and json.loads(log[0])["msg_id"] == "msg_reply_ukendt"


def test_samme_svar_to_gange_vaekker_kun_en_gang(monkeypatch):
    _fake_mcp(monkeypatch)
    wakes = _fake_wake(monkeypatch)
    aw.send_message("hej", session_id="sess-1", user_id="u1", workspace_name="bjorn")

    reply = {"msg_id": "msg_reply_1", "text": "ok", "answers_msg_id": "msg_send_1"}
    _fake_mcp(monkeypatch, replies=[reply])
    aw.poll_once(force=True)
    aw.poll_once(force=True)

    assert len(wakes) == 1


def test_throttle_springer_kald_over(monkeypatch):
    kald = _fake_mcp(monkeypatch, replies=[])
    aw.poll_once(force=True)
    res = aw.poll_once()
    assert res["status"] == "skipped"
    assert len([k for k in kald if k[1] == "get_replies"]) == 1
