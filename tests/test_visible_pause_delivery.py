"""Visible pause_and_ask question through the real steer API and v2 relay."""
import asyncio
import json

import pytest
from fastapi import HTTPException

from core.services import visible_followup as vf, visible_runs as vr
from core.services.visible_followup_events import FollowupDelta, FollowupDone, FollowupToolCalls
from core.services.visible_model_types import VisibleModelResult, VisibleModelStreamDone, VisibleModelToolCalls
from core.services.visible_runs_sections.run_control_state import _set_visible_run_control
from core.services.visible_runs_sse_v2 import translate_to_v2
from core.services.simple_tool_executor import _execute_simple_tool_calls
from tests.test_visible_delivery_runtime import parse, runtime  # noqa: F401
from tests.test_visible_steer_idempotency import post

QUESTION = "Hvor skal filen ligge?"
DISMISS = "Lukket uden svar — fortsæt som du vurderer bedst."


@pytest.mark.asyncio
@pytest.mark.parametrize("later", [False, True])
@pytest.mark.parametrize("reply", ["I arkivet", DISMISS, None, "cancel-button", "stop"])
async def test_pause(runtime, isolated_runtime, monkeypatch, later, reply):  # noqa: F811
    run = vr.VisibleRun(run_id="r-ask", session_id="s", lane="primary",
                        provider="deepseek", model="visible-model", user_message="Placér filen")
    control = {"run_id": run.run_id, "session_id": "s", "active": True}
    _set_visible_run_control(run.run_id, control)
    observed = []
    ask = {"id": "q", "type": "function", "function": {
        "name": "pause_and_ask", "arguments": json.dumps({"question": QUESTION})}}
    read = {"id": "r", "type": "function", "function": {"name": "read_file", "arguments": "{}"}}

    def first_pass(**kw):
        yield VisibleModelToolCalls([read if later else ask])
        yield VisibleModelStreamDone(VisibleModelResult("", 10, 5, 0))

    def execute(calls, **kw):
        if calls[0]["function"]["name"] == "pause_and_ask":
            return _execute_simple_tool_calls(calls, **kw)
        return [{"tool_name": "read_file", "call_id": "r", "arguments": {},
                 "result": {"status": "ok", "text": "data"}, "result_text": "data", "status": "ok"}]

    def model(**kw):
        observed.append([e.user_message for e in kw["exchanges"] if e.user_message])
        if later and len(observed) == 1:
            yield FollowupToolCalls([ask])
            yield FollowupDone("")
        else:
            yield FollowupDelta("Filen ligger nu i arkivet.")
            yield FollowupDone("Filen ligger nu i arkivet.")

    monkeypatch.setattr(vr, "stream_visible_model", first_pass)
    monkeypatch.setattr(vr, "_execute_simple_tool_calls", execute)
    monkeypatch.setattr("core.services.simple_tool_executor._execute_simple_tool_calls", execute)
    monkeypatch.setattr(vr, "_update_cognitive_systems_async", lambda *a, **k: None)
    monkeypatch.setattr(vf, "stream_visible_followup", model)
    from core.services import visible_run_steers
    monkeypatch.setattr(visible_run_steers, "WAIT_SECONDS", 1 if reply else .06, raising=False)
    monkeypatch.setattr(visible_run_steers, "POLL_SECONDS", .01, raising=False)
    frames = []
    seen = False
    async with asyncio.timeout(6):
        async for frame in translate_to_v2(vr._stream_visible_run(run), run_id=run.run_id, session_id="s"):
            kind, data = parse(frame)
            frames.append((kind, data))
            if not seen and QUESTION in str(data) and "asked" in str(data):
                seen = True
                await asyncio.sleep(.035)
                assert len(observed) == int(later)
                if reply == "cancel-button":
                    _set_visible_run_control(run.run_id, {**control, "cancelled": True})
                elif reply:
                    assert post(run.run_id, "ask:q", reply)["queued"]
                    assert post(run.run_id, "ask:q", reply)["queued"]
    assert seen
    if reply in ("cancel-button", "stop"):
        assert observed == ([[]] if later else [])
        assert not any("arkivet" in text for text, _ in runtime)
        return
    assert observed == ([[]] if later else []) + ([[reply]] if reply else [])
    assert sum(kind == "message_stop" for kind, _ in frames) == 1
    assert len(runtime) == 1
    if reply:
        assert "arkivet" in runtime[0][0]
    else:
        assert runtime[0][0] == QUESTION
        assert [data["delta"]["text"] for kind, data in frames
                if kind == "content_block_delta" and data["delta"]["type"] == "text_delta"] == [QUESTION]
        _set_visible_run_control(run.run_id, control)
        with pytest.raises(HTTPException) as exc:
            post(run.run_id, "ask:q", "for sent")
        assert exc.value.status_code == 404


def test_only_interactive_success_waits():
    from types import SimpleNamespace
    from core.services.visible_run_steers import pending_question

    run = SimpleNamespace(autonomous=False, session_id="s")
    row = {"tool_name": "pause_and_ask", "status": "asked",
           "result": {"status": "asked", "kind": "pause_and_ask", "question": QUESTION}}
    assert pending_question(run, [row]) == QUESTION
    assert not pending_question(run, [{**row, "status": "error"}])
    assert not pending_question(run, [{**row, "tool_name": "read_file"}])
    assert not pending_question(run, [{**row, "result": json.dumps(row["result"])}])
    run.autonomous = True
    assert not pending_question(run, [row])


def test_reply_wins_deadline_and_other_session_cannot_consume(isolated_runtime):
    from core.services.visible_runs_sections import run_control_state, steer_queue

    _set_visible_run_control("r", {"session_id": "s", "active": True})
    key = run_control_state._visible_run_control_key("r")
    post("r", "ask:q", "arkiv")
    assert steer_queue.poll(key, session="other", expire=True) == ("inactive", [])
    status, rows = steer_queue.poll(key, session="s", expire=True)
    assert status == "answered" and len(rows) == 1 and rows[0]["content"] == "arkiv"
    assert post("r", "ask:q", "arkiv")["queued"]
    assert steer_queue.poll(key, session="s") == ("waiting", [])
    assert post("r", "ask:q2", "andet")["queued"]
