"""Followup helpers: image message, ordering, tool_call normalization."""
import json

from core.services import visible_followup_adapter_utils as u


def test_billed_besked_none_without_image():
    assert u._billed_besked(object()) is None


def test_billed_besked_builds_user_message():
    tr = type("T", (), {"image_data_url": "data:image/png;base64,AAA"})()
    msg = u._billed_besked(tr)
    assert msg["role"] == "user"
    assert msg["content"][1]["image_url"]["url"] == "data:image/png;base64,AAA"


def test_billeder_appended_after_tool_responses():
    messages = [{"role": "tool", "content": "x"}]
    billeder = [{"role": "user", "content": []}]
    u._billeder_efter_tool_svarene(messages, billeder)
    assert messages[-1] is billeder[0]


def test_normalize_sets_type_and_encodes_dict_args():
    out = u.normalize_assistant_tool_calls([{"function": {"name": "f", "arguments": {"a": 1}}}])
    assert out[0]["type"] == "function"
    assert json.loads(out[0]["function"]["arguments"]) == {"a": 1}


def test_normalize_lifts_flat_name_and_arguments():
    out = u.normalize_assistant_tool_calls([{"name": "f", "arguments": {"a": 1}}])
    assert out[0]["function"]["name"] == "f"
    assert "name" not in out[0] and "arguments" not in out[0]


def test_normalize_none_arguments_becomes_empty_object():
    out = u.normalize_assistant_tool_calls([{"function": {"name": "f", "arguments": None}}])
    assert out[0]["function"]["arguments"] == "{}"


def test_normalize_keeps_string_arguments():
    out = u.normalize_assistant_tool_calls([{"function": {"name": "f", "arguments": '{"a":1}'}}])
    assert out[0]["function"]["arguments"] == '{"a":1}'


def test_dt_ind_swallows_errors(monkeypatch):
    monkeypatch.setattr("core.services.delta_trace.taendt", lambda: (_ for _ in ()).throw(RuntimeError("x")))
    u._dt_ind("s1", "tekst")
