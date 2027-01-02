"""Wire format for the shared streaming adapter, before any provider I/O."""
from types import SimpleNamespace

import pytest


@pytest.mark.parametrize("provider", ["deepseek", "groq"])
def test_profile_scope_and_full_request_reach_transport_unchanged(monkeypatch, provider):
    from core.services import cheap_provider_runtime as cheap, turn_spans
    from core.services import visible_stream_request
    from core.services import turens_vaerktoejer as tv

    messages = [{"role": "system", "content": "identity"}, {"role": "user", "content": "hej"}]
    tools = [{"type": "function", "function": {"name": "read_file"}}]
    seen, notes = [], []
    monkeypatch.setattr(cheap, "provider_runtime_defaults", lambda _: {"base_url": "http://test"})
    monkeypatch.setattr("core.runtime.provider_router.load_provider_router_registry", lambda: {
        "providers": [{"provider": "deepseek", "auth_profile": "profile1"}]})
    monkeypatch.setattr("core.tools.simple_tools.get_tool_definitions", lambda: tools)
    monkeypatch.setattr("core.services.unconscious_modulation.compute_unconscious_modulation",
                        lambda **kw: (.4, .75))
    monkeypatch.setattr(turn_spans, "note_request", notes.append)
    monkeypatch.setattr(tv, "vaerktoejer_for_turen", lambda catalog, **kw: seen.append(kw) or catalog)
    result = visible_stream_request.build_request(
        provider=provider, model="test", session_id="s", message="hej", thinking_mode="fast",
        controller=SimpleNamespace(is_cancelled=lambda: False),
        build_messages=lambda **kw: messages,
    )
    assert notes == [result["messages"]] == [messages]
    assert seen == [{"user_message": "hej", "session_id": "s"}]
    assert result["tools"] == tools
    assert (result["temperature"], result["top_p"]) == (.4, .75)
    assert result["provider"] == provider and result["base_url"] == "http://test"
    if provider == "deepseek":
        assert result["auth_profile"] == "profile1"
        assert result["extra_body"]["thinking"]["type"] == "disabled"
    else:
        assert result["auth_profile"] == "groq" and result["extra_body"] is None
