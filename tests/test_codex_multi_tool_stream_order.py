"""Codex Responses streams may finish interleaved calls out of output order."""
import json

import pytest

from core.services import cheap_provider_runtime_streaming as streaming
from core.services.visible_model_sse import (
    _finalize_openai_tool_calls,
    _merge_openai_tool_call_deltas,
)


class _Response:
    status_code = 200
    headers = {}

    def __init__(self, events):
        self.events = events

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def iter_lines(self):
        for event in self.events:
            yield "data: " + json.dumps(event)
        yield "data: [DONE]"


@pytest.mark.parametrize("count", [1, 2, 4])
def test_codex_interleaved_calls_keep_output_order_and_ids(monkeypatch, count):
    from core.auth import openai_oauth
    from core.services import visible_model_fence_seam

    monkeypatch.setattr(openai_oauth, "get_openai_bearer_token", lambda **_kw: "fixture-token")
    monkeypatch.setattr(visible_model_fence_seam, "assert_request_allowed", lambda **_kw: None)
    events = []
    for i in range(count):
        events.append({"type": "response.output_item.added", "output_index": i,
                       "item": {"type": "function_call", "id": f"item-{i}",
                                "call_id": f"call-{i}", "name": "read_file", "arguments": ""}})
    for i in reversed(range(count)):
        events.append({"type": "response.function_call_arguments.delta", "item_id": f"item-{i}",
                       "output_index": i, "delta": '{"path":"/tmp/'})
    for i in range(count):
        events.append({"type": "response.function_call_arguments.delta", "item_id": f"item-{i}",
                       "output_index": i, "delta": f'{i}"}}'})
    for i in reversed(range(count)):
        events.append({"type": "response.output_item.done", "output_index": i,
                       "item": {"type": "function_call", "id": f"item-{i}",
                                "call_id": f"call-{i}", "name": "read_file"}})
    events.append({"type": "response.completed", "response": {"model": "fixture", "usage": {}}})
    monkeypatch.setattr(streaming.httpx, "stream", lambda *_a, **_kw: _Response(events))

    emitted = list(streaming._iter_openai_codex_chat_events(
        model="fixture", auth_profile="fixture", base_url="http://fixture.invalid",
        message="read files", tools=None,
    ))
    calls = [e for e in emitted if e["kind"] == "tool_call"]
    assert [c["id"] for c in calls] == [f"call-{i}" for i in range(count)]
    assert [json.loads(c["arguments"]) for c in calls] == [
        {"path": f"/tmp/{i}"} for i in range(count)
    ]
    assert emitted[-1]["kind"] == "done"


@pytest.mark.parametrize("count", [1, 2, 4])
def test_chat_completion_interleaved_deltas_keep_index_and_id(count):
    accumulator = {}
    for i in reversed(range(count)):
        _merge_openai_tool_call_deltas(accumulator, {"choices": [{"delta": {
            "tool_calls": [{"index": i, "id": f"chat-{i}",
                            "function": {"name": "read_file", "arguments": '{"path":"'}}]
        }}]})
    for i in range(count):
        _merge_openai_tool_call_deltas(accumulator, {"choices": [{"delta": {
            "tool_calls": [{"index": i, "function": {"arguments": f'/tmp/{i}"}}'}}]
        }}]})
    calls = _finalize_openai_tool_calls([accumulator[i] for i in sorted(accumulator)])
    assert [call["id"] for call in calls] == [f"chat-{i}" for i in range(count)]
    assert [call["function"]["arguments"] for call in calls] == [
        {"path": f"/tmp/{i}"} for i in range(count)]
