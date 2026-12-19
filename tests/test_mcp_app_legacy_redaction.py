"""Disabled MCP App descriptors are removed from historical client data."""
import json

from core.services.mcp_app_legacy_redaction import is_mcp_profile, redact, redact_frame


def test_profile_detection():
    assert is_mcp_profile("text/html; profile=mcp-app") is True
    assert is_mcp_profile('text/html; profile="mcp-app"') is True
    assert is_mcp_profile("text/html") is False
    assert is_mcp_profile(None) is False


def test_mcp_app_dict_becomes_fallback():
    out = redact({"mcp_app": {"x": 1}})
    assert out == {"type": "text", "text": "MCP App er midlertidigt utilgængelig."}


def test_metadata_mcp_app_and_profile_are_redacted():
    assert redact({"metadata": {"mcp_app": {}}})["type"] == "text"
    assert redact({"mime_type": "text/html; profile=mcp-app"})["type"] == "text"


def test_nested_content_json_is_parsed_and_redacted():
    inner = json.dumps({"mcp_app": {"secret": 1}})
    out = redact({"content_json": inner})
    parsed = json.loads(out["content_json"])
    assert parsed["type"] == "text"


def test_plain_values_survive():
    assert redact({"a": [1, {"b": "c"}]}) == {"a": [1, {"b": "c"}]}


def test_redact_frame_rewrites_data_line():
    frame = 'event: x\ndata: {"mcp_app": {"x": 1}}\n\n'
    out = redact_frame(frame)
    assert "event: x" in out
    assert "mcp_app" not in out
    assert "data: " in out


def test_redact_frame_unparseable_mcp_is_dropped():
    assert redact_frame("data: {broken mcp_app") == ""
    assert redact_frame("data: {broken plain") == "data: {broken plain"
