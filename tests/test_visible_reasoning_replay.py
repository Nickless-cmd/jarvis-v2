"""Actual stream -> DB -> next-turn transcript. Only provider I/O is synthetic."""
import logging

import pytest

from core.services import chat_sessions, visible_runs as vr, visible_runs_outcomes
from core.services.visible_model_types import VisibleModelDelta, VisibleModelResult, VisibleModelStreamDone
from tests.test_visible_delivery_runtime import runtime  # noqa: F401


@pytest.mark.asyncio
@pytest.mark.parametrize("trace,observed,expected", [
    ("direct turn trace", "deepseek-flash", "direct turn trace"),
    ("", "deepseek-flash", ""),
    ("other model", "deepseek-v4-pro", ""),
])
async def test_direct_answer_keeps_its_own_trace(runtime, isolated_runtime, monkeypatch, trace, observed, expected):
    monkeypatch.setattr(vr, "_persist_session_assistant_message",
                        visible_runs_outcomes._persist_session_assistant_message)
    monkeypatch.setattr(vr, "append_chat_message", chat_sessions.append_chat_message)
    session = chat_sessions.create_chat_session()["id"]
    text = "Det er onsdag."

    def answer(**kw):
        yield VisibleModelDelta(text)
        yield VisibleModelStreamDone(VisibleModelResult(
            text, 10, 4, 0, reasoning_content=trace, observed_model=observed))

    monkeypatch.setattr(vr, "stream_visible_model", answer)
    run = vr.VisibleRun(run_id="visible-" + "7"*32, session_id=session, lane="primary",
                        provider="deepseek", model="deepseek-v4-flash", user_message="Hvilken dag?")
    _ = [frame async for frame in vr._stream_visible_run(run)]
    rows = chat_sessions.chat_session_messages_since_last_compact(session)
    assert [(r["content"], r["reasoning_content"]) for r in rows if r["role"] == "assistant"] == [
        (text, expected)]


def test_replay_diagnostic_separates_compaction_history_and_current_exchange(monkeypatch, caplog):
    from core.services import visible_followup as vf
    from core.services.reasoning_continuity import MISSING_PLACEHOLDER
    sent = []
    def inspect_request(self, **kw):
        sent.extend(kw["messages"])
        raise RuntimeError("local transport stop")
    monkeypatch.setattr(vf.OpenAICompatFollowupAdapter, "_build_request", inspect_request)
    base = [dict(role="system", content="Rules"),
            dict(role="user", content="[Komprimeret historik fra tidligere i samtalen:\nsummary]"),
            dict(role="assistant", content="Forstået."),
            dict(role="user", content="old"), dict(role="assistant", content="Forstået."),
            dict(role="user", content="next")]
    ex = vf.ToolExchange(text="work", tool_calls=[{"id": "test", "type": "function",
        "function": {"name": "read", "arguments": "{}"}}],
        results=[vf.ToolResult(tool_call_id="test", tool_name="read", content="ok")])
    with caplog.at_level(logging.INFO):
        list(vf.stream_visible_followup(provider="deepseek", model="deepseek-v4-flash",
             base_messages=base, exchanges=[ex], tool_definitions=[], run_id="test", round_index=1))
    assert [m["reasoning_content"] for m in sent if m["role"] == "assistant"] == [MISSING_PLACEHOLDER]*3
    assert "history_missing=1 compact_ack=1 exchange_missing=1" in caplog.text


def test_no_direct_trace_on_rewrites_placeholders_or_foreign_provider():
    from types import SimpleNamespace
    from core.services.reasoning_continuity import MISSING_PLACEHOLDER
    from core.services.visible_reasoning_replay import direct_trace
    run = SimpleNamespace(provider="deepseek", model="deepseek-flash")
    result = VisibleModelResult("answer", 1, 2, 0, reasoning_content="original")
    assert direct_trace(run, result, "replacement") == ""
    assert direct_trace(run, result, "answer") == "original"
    result.reasoning_content = MISSING_PLACEHOLDER
    assert direct_trace(run, result, "answer") == ""
    result.reasoning_content = "other"
    run.provider = "other"
    assert direct_trace(run, result, "answer") == ""
