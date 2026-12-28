"""Refusing an unpaired Code client must leave the conversation unchanged."""
import asyncio

import pytest
from fastapi import HTTPException

from apps.api.jarvis_api.routes import chat_stream_v2 as route
from apps.api.jarvis_api.routes.chat import ChatStreamRequest
from core.identity import kode_adgang, session_access


@pytest.mark.parametrize("mode", ["code", " Code "])
def test_unpaired_code_turn_rejected_before_write(monkeypatch, mode):
    checks = []
    monkeypatch.setattr(route, "get_chat_session", lambda sid: {"session_id": sid})
    monkeypatch.setattr(session_access, "maa_tilgaa_session", lambda sid: True)
    monkeypatch.setattr(kode_adgang, "kode_tilladt", lambda sid: checks.append(sid) or False)
    monkeypatch.setattr(route, "append_chat_message", lambda **kw: pytest.fail("message persisted before admission"))
    req = ChatStreamRequest(session_id="test-code", message="Test", mode=mode)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(route.chat_stream_v2(req))
    assert exc.value.status_code == 403
    assert exc.value.detail == kode_adgang.KODE_NAEGTET
    assert checks == ["test-code"]


def test_paired_code_turn_still_reaches_persistence(monkeypatch, isolated_runtime):
    checks = []
    monkeypatch.setattr(route, "get_chat_session", lambda sid: {"session_id": sid})
    monkeypatch.setattr(session_access, "maa_tilgaa_session", lambda sid: True)
    monkeypatch.setattr(kode_adgang, "kode_tilladt", lambda sid: checks.append(sid) or True)

    class ReachedWrite(Exception):
        pass

    def observe(**kw):
        assert kw["session_id"] == "test-code"
        assert kw["role"] == "user"
        raise ReachedWrite

    monkeypatch.setattr(route, "append_chat_message", observe)
    req = ChatStreamRequest(session_id="test-code", message="Test", mode="code")
    with pytest.raises(ReachedWrite):
        asyncio.run(route.chat_stream_v2(req))
    assert checks == ["test-code"]
