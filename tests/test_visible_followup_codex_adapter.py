"""Codex Responses API adapter: input-array shape and call_id binding."""
import json

from core.services.visible_followup_events import ToolExchange
from core.services import visible_followup_adapters  # noqa: F401  (bryder cirkulær import)
from core.services.visible_followup_codex_adapter import CodexFollowupAdapter


def _exch(text="", tool_calls=(), results=()):
    return ToolExchange(text=text, tool_calls=list(tool_calls), results=list(results))


def test_provider_id_is_openai_codex():
    assert CodexFollowupAdapter.provider_id == "openai-codex"


def test_base_messages_become_typed_items():
    a = CodexFollowupAdapter()
    items = a._build_input([{"role": "user", "content": "hej"},
                            {"role": "assistant", "content": "svar"}], [])
    assert items[0] == {"role": "user", "content": [{"type": "input_text", "text": "hej"}]}
    assert items[1] == {"role": "assistant", "content": [{"type": "output_text", "text": "svar"}]}


def test_empty_content_is_skipped():
    a = CodexFollowupAdapter()
    assert a._build_input([{"role": "user", "content": ""}], []) == []


def test_tool_call_becomes_function_call_item():
    a = CodexFollowupAdapter()
    ex = _exch(tool_calls=[{"id": "call-1", "function": {"name": "bash", "arguments": {"cmd": "ls"}}}])
    items = a._build_input([], [ex])
    fc = [i for i in items if i.get("type") == "function_call"][0]
    assert fc["call_id"] == "call-1"
    assert fc["name"] == "bash"
    assert json.loads(fc["arguments"]) == {"cmd": "ls"}


def test_tool_result_becomes_function_call_output():
    a = CodexFollowupAdapter()
    tr = type("TR", (), {"tool_call_id": "call-1", "content": "ok"})()
    items = a._build_input([], [_exch(results=[tr])])
    out = [i for i in items if i.get("type") == "function_call_output"][0]
    assert out["call_id"] == "call-1" and out["output"] == "ok"


def test_four_calls_and_results_replay_with_exact_ids():
    a = CodexFollowupAdapter()
    calls = [{"id": f"call-{i}", "function": {"name": "read_file",
              "arguments": {"path": f"/tmp/{i}"}}} for i in range(4)]
    results = [type("TR", (), {"tool_call_id": f"call-{i}",
              "content": f"result-{i}"})() for i in range(4)]
    items = a._build_input([{"role": "user", "content": "Læs fire filer"}],
                           [_exch(tool_calls=calls, results=results)])
    assert [item["call_id"] for item in items if item.get("type") == "function_call"] == [
        f"call-{i}" for i in range(4)]
    assert [(item["call_id"], item["output"]) for item in items
            if item.get("type") == "function_call_output"] == [
        (f"call-{i}", f"result-{i}") for i in range(4)]


def test_trailing_messages_come_last():
    a = CodexFollowupAdapter()
    items = a._build_input([{"role": "user", "content": "a"}], [],
                           trailing_messages=[{"role": "user", "content": "hale"}])
    assert items[-1]["content"][0]["text"] == "hale"


def test_none_arguments_become_empty_object_string():
    a = CodexFollowupAdapter()
    ex = _exch(tool_calls=[{"id": "c", "function": {"name": "f", "arguments": None}}])
    fc = [i for i in a._build_input([], [ex]) if i.get("type") == "function_call"][0]
    assert fc["arguments"] == "{}"
