"""Desk må se arbejdet, selv når modellen svarer med to mellemrum."""
import json

import pytest

from core.services import visible_followup as vf, visible_runs as vr
from core.services.visible_followup_events import FollowupDelta, FollowupDone, FollowupToolCalls, ToolResult
from core.services.visible_model_types import VisibleModelResult, VisibleModelStreamDone, VisibleModelToolCalls
from core.services.visible_runs_sse_v2 import translate_to_v2
from tests.test_visible_delivery_runtime import parse, runtime  # noqa: F401
from tests.test_visible_followup_recovery import _call, _row


@pytest.mark.asyncio
@pytest.mark.parametrize("pause,rounds", [("  ", 32), ("Jeg har fundet den første dato.", 10)])
async def test_progress_through_real_loop_and_v2(runtime, monkeypatch, pause, rounds):  # noqa: F811
    answer = "Datoerne i de to kilder stemmer overens."
    calls, requests = [], []

    def call(i):
        c = _call(str(i))
        c["function"]["arguments"] = json.dumps({"topic": f"{rounds}-{i}"})
        return c

    def first_pass(**kw):
        yield VisibleModelToolCalls([call(0)])
        yield VisibleModelStreamDone(VisibleModelResult("", 10, 5, 0))

    def execute(batch, **kw):
        calls.extend(c["id"] for c in batch)
        return [_row(c["id"], "PRIVATE_" + c["id"]) for c in batch]

    def model(**kw):
        requests.append((kw["tool_choice"], str(kw["trailing_messages"]), len(kw["exchanges"])))
        i = len(requests)
        if i < rounds and i % 9:
            yield FollowupToolCalls([call(i)])
            yield FollowupDone("")
        else:
            text = pause if i < rounds else answer
            yield FollowupDelta(text)
            yield FollowupDone(text, finish_reason="stop")

    monkeypatch.setattr(vr, "stream_visible_model", first_pass)
    monkeypatch.setattr(vr, "_execute_simple_tool_calls", execute)
    monkeypatch.setattr("core.services.simple_tool_executor._execute_simple_tool_calls", execute)
    monkeypatch.setattr(vr, "_update_cognitive_systems_async", lambda *a, **k: None)
    monkeypatch.setattr(vf, "stream_visible_followup", model)
    monkeypatch.setattr("core.services.affect_modulation.compute_agentic_loop_budget",
                        lambda **kw: dict(max_rounds=45, max_empty_text_rounds=20, max_tool_only_rounds=20))
    run = vr.VisibleRun(run_id=f"r-progress-{rounds}", session_id=f"s-progress-{rounds}", lane="primary",
                        provider="deepseek", model="visible-model", user_message="Sammenlign datoerne")
    frames = [parse(f) async for f in translate_to_v2(
        vr._stream_visible_run(run), run_id=run.run_id, session_id=run.session_id)]
    assert len(requests) == rounds
    assert calls == ["0"] + [str(n) for n in range(1, rounds) if n % 9]
    assert requests[-1][2] == len(calls)
    pauses = list(range(9, rounds, 9))
    assert [i for i, (choice, _, _) in enumerate(requests, 1) if choice == "none"] == pauses
    assert [i for i, (_, note, _) in enumerate(requests, 1) if "kort mellemstatus" in note] == pauses
    steps = [d["payload"] for k, d in frames if k == "system_event" and d.get("kind") == "working_step"
             and d["payload"].get("action") == "progress"]
    assert steps[0]["detail"].startswith("2 værktøjsresultater")
    assert all("PRIVATE" not in str(step) and step["run_id"] == run.run_id for step in steps)
    assert sum(step["detail"].startswith("9 værktøjsresultater") for step in steps) == (1 if pause.strip() else 2)
    visible = "".join(d["delta"]["text"] for kind, d in frames
                      if kind == "content_block_delta" and d["delta"]["type"] == "text_delta")
    # Desk viser selvstændige blokke. Ingen tomme tekstblokke i stream eller historik.
    starts = {d["index"]: d["content_block"] for k, d in frames
              if k == "content_block_start" and d["content_block"]["type"] == "text"}
    texts = ["".join(d["delta"]["text"] for k, d in frames
                     if k == "content_block_delta" and d["index"] == index) for index in starts]
    expected = ([pause] if pause.strip() else []) + [answer]
    assert texts == expected
    assert visible == "".join(expected)
    assert [b["text"] for b in runtime[0][1]["blocks"] if b["type"] == "text"] == expected
    assert sum(k == "message_stop" for k, _ in frames) == 1
    assert len(runtime) == 1 and runtime[0][0].endswith(answer)
    assert "værktøjsresultater" not in str(runtime[0])
    assert [b["text"] for b in runtime[0][1]["blocks"] if b.get("delivery") == "terminal"] == [answer]


def test_short_text_and_failures():
    from core.services.visible_runs_sections.silent_progress import SilentProgress

    status = SilentProgress("r")
    row = ToolResult("id", "PRIVATE", "PRIVATE", status="denied")
    status.observe("  ", [row])
    assert status.step(2, 2)["action"] == "thinking"
    status.observe("Kort.", [row])
    status.observe("", [row])
    assert status.step(4, 4)["action"] == "thinking"
    status.observe(" ", [row])
    step = status.step(5, 5)
    assert step["action"] == "progress" and "4" in step["detail"]
    assert "PRIVATE" not in step["detail"] and "fejl" in step["detail"]
    status.observe("Jeg fandt datoen.", [])
    assert status.step(6, 6)["action"] == "thinking"


def test_pause_keeps_initial_whitespace_when_real_text_follows():
    from core.services.visible_runs_sections.silent_progress import PauseText
    from core.services.visible_followup_events import FollowupReasoningDelta

    pause = PauseText()
    thought = FollowupReasoningDelta("PRIVATE")
    assert pause.feed(FollowupDelta("  ")) is None
    assert pause.feed(thought) is thought
    assert pause.feed(FollowupDelta("Linje")).delta == "  Linje"
    assert pause.feed(FollowupDelta(" ")).delta == " "
    done = FollowupDone("  Linje ", finish_reason="stop")
    assert pause.feed(done) is done
    blank = PauseText().feed(FollowupDone("  ", finish_reason="length", reasoning_content="PRIVATE"))
    assert not blank.text and blank.finish_reason == "length" and blank.reasoning_content == "PRIVATE"
