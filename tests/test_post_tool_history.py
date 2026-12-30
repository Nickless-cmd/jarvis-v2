"""Regression at the typed-input → follow-up → provider boundary, no live requests."""
import json
from types import SimpleNamespace

import pytest

from core.services import provider_adapter as adapter
from core.services import reasoning_continuity as rc
from core.services import visible_model as visible
from core.services.ollama_visible_prompt import serialize_ollama_chat_messages


@pytest.fixture
def history(monkeypatch, isolated_runtime):
    from core.services import visible_chat_pragmatics

    rows = [
        dict(role="user", content="earlier", reasoning_content="never-user"),
        dict(role="assistant", content="answer", reasoning_content="synthetic-field"),
        dict(role="user", content="current"),
    ]
    assembly = SimpleNamespace(text="instruction", transcript_messages=rows)
    monkeypatch.setattr(visible, "_build_visible_prompt_assembly", lambda **kw: assembly)
    monkeypatch.setattr(visible, "_member_context_user_id", lambda: "synthetic")
    monkeypatch.setattr(visible, "_giv_modellen_oejne", lambda *a, **kw: None)
    monkeypatch.setattr(visible_chat_pragmatics, "build_chat_mode_dynamic_tail", lambda *a, **kw: "")
    return rows


def _build(phase="post_tool", provider="deepseek", model="deepseek-v4-flash"):
    items = visible._build_visible_input(
        "current", session_id="test", provider=provider, model=model, caller_phase=phase,
    )
    messages = serialize_ollama_chat_messages(items)
    for data in items, messages:
        assert "synthetic-field" not in json.dumps(data) and "never-user" not in repr(data)
    return messages


def _send(messages, provider="deepseek", model="deepseek-v4-flash"):
    return adapter.adapt_messages_for_profile(
        messages, target_profile=adapter.resolve_profile(provider, model), has_tools=True, strict=False,
    ).messages


def test_rebuild_keeps_the_same_historical_answer_and_field_across_rounds(history):
    initial = visible._build_visible_chat_messages_for_github(
        "current", session_id="test", provider="deepseek", model="deepseek-v4-flash",
    )
    expected = _send(initial)
    assert expected[2] == dict(role="assistant", content="answer",
                               reasoning_content="synthetic-field", reasoning_provenance="preserved")
    assert "never-user" not in json.dumps(expected)
    rebuilt = _build()
    assert _send(rebuilt) == expected
    assert _send(list(rebuilt), model="deepseek-flash") == expected
    assert _send(rebuilt) == expected
    assert "synthetic-field" not in json.dumps(rebuilt)


@pytest.mark.parametrize("provider, model", [
    ("ollama", "deepseek-v4-flash"), ("deepseek", "unrecognised"),
    ("deepseek", "deepseek-v4-pro"), ("deepseek-official", "deepseek-v4-flash"),
])
def test_another_target_never_receives_the_field(history, provider, model):
    rebuilt = _build()
    assert "synthetic-field" not in json.dumps(_send(rebuilt, provider, model))
    assert "synthetic-field" not in json.dumps(_send(_build(provider=provider, model=model)))
    assert _send(rebuilt)[2]["reasoning_content"] == "synthetic-field"


@pytest.mark.parametrize("phase", ["initial", "delivery"])
def test_other_paths_remain_plain(history, phase):
    assert _send(_build(phase=phase))[2]["reasoning_provenance"] == "lost"


@pytest.mark.parametrize("mark", ["lost", "translated"])
def test_existing_provenance_is_not_upgraded(history, mark):
    history[1]["reasoning_provenance"] = mark
    result = _send(_build())[2]
    assert result["reasoning_provenance"] == mark
    assert result["content"] == "answer"


def test_absent_trace_and_replaced_text_are_not_reconstructed(history):
    rebuilt = _build()
    rebuilt[2]["content"] = "replacement"
    assert _send(rebuilt)[2]["reasoning_content"] == rc.MISSING_PLACEHOLDER
    history[1].pop("reasoning_content")
    assert _send(_build())[2]["reasoning_content"] == rc.MISSING_PLACEHOLDER


def test_actual_followup_dispatch_preserves_history_and_tool_exchange(history, monkeypatch):
    from core.services import visible_followup as vf

    captured = []
    def stop_before_network(self, **kwargs):
        captured.extend(kwargs["messages"])
        raise RuntimeError("local request inspection")

    monkeypatch.setattr(vf.OpenAICompatFollowupAdapter, "_build_request", stop_before_network)
    exchange = vf.ToolExchange(text="work", reasoning_content="current-field",
                               tool_calls=[{"id": "test", "type": "function",
                                            "function": {"name": "read", "arguments": "{}"}}],
                               results=[vf.ToolResult(tool_call_id="test", tool_name="read", content="ok")])
    list(vf.stream_visible_followup(provider="deepseek", model="deepseek-v4-flash",
                                    base_messages=_build(), exchanges=[exchange]))
    answers = [m for m in captured if m["role"] == "assistant"]
    assert [(m["content"], m["reasoning_content"], m["reasoning_provenance"]) for m in answers] == [
        ("answer", "synthetic-field", "preserved"), ("work", "current-field", "preserved"),
    ]
    assert any(m["role"] == "tool" and m["content"] == "ok" for m in captured)
