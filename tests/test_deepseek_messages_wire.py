"""Direkte unit-tests for ren wire-serialisering i ``deepseek_messages_wire.py``."""
from __future__ import annotations

import pytest

from core.services import deepseek_messages_wire as wire
from core.services import provider_adapter as pa


def test_map_stop_reason_to_finish_reason() -> None:
    assert wire.map_stop_reason_to_finish_reason("end_turn") == "stop"
    assert wire.map_stop_reason_to_finish_reason("stop_sequence") == "stop"
    assert wire.map_stop_reason_to_finish_reason("max_tokens") == "length"
    assert wire.map_stop_reason_to_finish_reason("tool_use") == "tool_calls"
    assert wire.map_stop_reason_to_finish_reason("custom") == "custom"


def test_serialize_merges_consecutive_tool_results_into_single_user_turn() -> None:
    system, msgs = wire.serialize_messages_for_api([
        {"role": "system", "content": "sys-1"},
        {"role": "developer", "content": "sys-2"},
        {"role": "user", "content": "kør to værktøjer"},
        {
            "role": "assistant",
            "thinking": "skal køre a og b",
            "tool_calls": [
                {"id": "c1", "type": "function", "function": {"name": "a", "arguments": "{}"}},
                {"id": "c2", "type": "function", "function": {"name": "b", "arguments": '{"x":1}'}},
            ],
        },
        {"role": "tool", "tool_call_id": "c1", "content": "res-a"},
        {"role": "tool", "tool_call_id": "c2", "content": "res-b"},
    ])
    assert system == "sys-1\n\nsys-2"
    assert [m["role"] for m in msgs] == ["user", "assistant", "user"]
    asst_blocks = msgs[1]["content"]
    assert asst_blocks[0] == {"type": "thinking", "thinking": "skal køre a og b"}
    assert [b["type"] for b in asst_blocks] == ["thinking", "tool_use", "tool_use"]
    assert msgs[2]["content"] == [
        {"type": "tool_result", "tool_use_id": "c1", "content": "res-a"},
        {"type": "tool_result", "tool_use_id": "c2", "content": "res-b"},
    ]


def test_validate_tool_pairing_rejects_missing_or_duplicate_tool_result() -> None:
    with pytest.raises(wire.MessagesValidationError, match="Manglende tool_result"):
        wire.serialize_messages_for_api([
            {"role": "user", "content": "kør"},
            {
                "role": "assistant",
                "content": [
                    {"type": "tool_use", "id": "c1", "name": "a", "input": {}},
                    {"type": "tool_use", "id": "c2", "name": "b", "input": {}},
                ],
            },
            {"role": "tool", "tool_call_id": "c1", "content": "kun c1"},
        ])

    with pytest.raises(wire.MessagesValidationError, match="Dubleret tool_result"):
        wire.serialize_messages_for_api([
            {"role": "user", "content": "kør"},
            {
                "role": "assistant",
                "content": [{"type": "tool_use", "id": "c1", "name": "a", "input": {}}],
            },
            {"role": "tool", "tool_call_id": "c1", "content": "1"},
            {"role": "tool", "tool_call_id": "c1", "content": "2"},
        ])


def test_compose_messages_request_wires_provider_adapter_and_tool_choice(monkeypatch) -> None:
    spy: list[str] = []
    orig_adapt = pa.adapt_messages_for_profile
    orig_opts = pa.request_options_for_profile

    def _spy_adapt(*a, **kw):
        spy.append("adapt")
        return orig_adapt(*a, **kw)

    def _spy_opts(*a, **kw):
        spy.append("opts")
        return orig_opts(*a, **kw)

    monkeypatch.setattr(pa, "adapt_messages_for_profile", _spy_adapt)
    monkeypatch.setattr(pa, "request_options_for_profile", _spy_opts)

    composed = wire.compose_messages_request(
        messages=[{"role": "user", "content": "hej"}],
        tools=[{"name": "ls", "description": "list", "input_schema": {"type": "object", "properties": {}}}],
        tool_choice="auto",
        reasoning_effort="low",
        api_key="stub-wire-key",  # pragma: allowlist secret
    )
    assert "adapt" in spy and "opts" in spy
    assert composed.payload["tool_choice"] == {"type": "auto"}
    assert composed.payload["output_config"] == {"effort": "low"}
    assert composed.redacted_headers()["x-api-key"] == "[REDACTED]"


def test_invalid_reasoning_effort_raises_value_error() -> None:
    with pytest.raises(ValueError, match="Ugyldig reasoning_effort"):
        wire.build_thinking_params("deepseek-v4-flash", reasoning_effort="turbo")
