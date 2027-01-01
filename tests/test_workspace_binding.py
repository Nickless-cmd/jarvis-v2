"""No history reconstruction during stream admission or workspace trust binding."""
import asyncio

import pytest
from fastapi import HTTPException


def _session(monkeypatch):
    from core.services import chat_sessions
    sid = chat_sessions.create_chat_session(
        title="Desk", kind="code", workspace_kind="container", workspace_root="/synthetic/a",
    )["id"]
    chat_sessions.append_chat_message(session_id=sid, role="user", content="older message")
    monkeypatch.setattr(chat_sessions, "_client_session",
                        lambda *a, **kw: pytest.fail("whole conversation read for metadata"))
    return sid


def test_admission_checks_existence_then_access_without_loading_messages(isolated_runtime, monkeypatch):
    from apps.api.jarvis_api.routes import chat_stream_v2 as route
    from core.identity import session_access
    sid = _session(monkeypatch)
    checked = []
    monkeypatch.setattr(session_access, "maa_tilgaa_session", lambda s: checked.append(s) or False)
    for which, status in [("gone", 404), (sid, 403)]:
        with pytest.raises(HTTPException) as exc:
            asyncio.run(route.chat_stream_v2(route.ChatStreamRequest(session_id=which, message="test")))
        assert exc.value.status_code == status
    assert checked == [sid]


def test_warm_skips_missing_session_without_history(isolated_runtime, monkeypatch):
    from apps.api.jarvis_api.routes import chat_stream_v2 as route
    _session(monkeypatch)
    result = asyncio.run(route.chat_warm(route._WarmBody(session_id="missing")))
    assert result == {"status": "skipped", "reason": "unknown-session"}


def test_code_uses_fresh_workspace_and_user_trust_without_history(isolated_runtime, monkeypatch):
    from core.services import chat_sessions, visible_runs, workspace_trust as trust
    from core.services.visible_run_types import VisibleRun
    sid = _session(monkeypatch)
    trust.set_trusted("a", "container", "/synthetic/a", True)

    class AtCommand(Exception):
        pass

    def stop(run):
        raise AtCommand(trust.current_trust_context(), trust.guard_code_write("write_file"))

    monkeypatch.setattr(visible_runs, "_handle_compact_command", stop)

    async def start(uid, scope):
        run = VisibleRun("check", "primary", "deepseek", "deepseek-v4-flash", "/compact", session_id=sid)
        trust.set_trust_context(kind="stale", root="/stale", trusted=True)
        with pytest.raises(AtCommand) as found:
            await anext(visible_runs._stream_visible_run(run, force_user_id=uid, tool_scope=scope))
        return found.value.args

    expected = {"kind": "container", "root": "/synthetic/a", "trusted": True}
    assert asyncio.run(start("a", "code")) == (expected, None)
    ctx, denied = asyncio.run(start("b", "code"))
    assert ctx == {**expected, "trusted": False}
    assert denied and "/synthetic/a" in denied
    chat_sessions.set_session_workspace(sid, kind="container", root="/synthetic/b")
    ctx, denied = asyncio.run(start("a", "code"))
    assert ctx == {**expected, "root": "/synthetic/b", "trusted": False}
    assert denied and "/synthetic/b" in denied
    assert asyncio.run(start("a", "chat")) == ({}, None)
