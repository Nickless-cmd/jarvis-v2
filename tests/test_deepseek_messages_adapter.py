"""Tests for udgående DeepSeek Anthropic Messages-adapter med native reasoning replay.

Dækker:
1. DSH-konfigurationsarv (``x-api-key``, ``DEEPSEEK_API_KEY``, ``DEEPSEEK_BASE_URL``,
   ``thinking`` + ``output_config.effort``).
2. ``provider_adapter`` & ``HarnessProfile`` integration (``api_family="messages"``,
   kryds-provider failover, signatur-stripping ved failover, bevarelse på samme rute).
3. Native reasoning replay (``{"type": "thinking", "thinking": ..., "signature"?: ...}``
   frem for flad assistant-tekst, plus lokal ``tool_use``/``tool_result``-validering).
4. Tool discovery & ``ptc_toolbox``-skemaparitet (navne, ``required``, ``properties``).
5. Verbatim parsing af målte DeepSeek Messages non-stream + SSE svar og
   ``DeepSeekMessagesFollowupAdapter`` via ``stream_visible_followup``.
6. Bevarelse af Jarvis' budget-ledger (``record_cost`` + ``compute_cost_usd``),
   kørselsidentitet og system-prompt.
"""
from __future__ import annotations

import json
from contextlib import contextmanager
from typing import Any

import pytest

from core.services import deepseek_messages_adapter as dma
from core.services import harness_profile as hp
from core.services import provider_adapter as pa
from core.services import reasoning_continuity as rc
from core.services import visible_followup as vf
from core.services.llm_pricing import compute_cost_usd
from core.services.prompt_sections.ptc_toolbox import _toolbox
from core.services.visible_followup_events import (
    FollowupDelta,
    FollowupDone,
    FollowupReasoningDelta,
    FollowupToolCalls,
    ToolExchange,
    ToolResult,
)


class _FakeHttpxPostResponse:
    def __init__(self, status_code: int, body: dict[str, Any], headers: dict[str, str] | None = None) -> None:
        self.status_code = status_code
        self._body = body
        self.headers = headers or {"content-type": "application/json"}
        self.text = json.dumps(body, ensure_ascii=False)

    def json(self) -> dict[str, Any]:
        return dict(self._body)


class _FakeHttpxStreamResponse:
    def __init__(self, lines: list[str], status_code: int = 200) -> None:
        self.status_code = status_code
        self.headers = {"content-type": "text/event-stream"}
        self._lines = list(lines)

    def iter_lines(self):
        return iter(self._lines)

    def iter_bytes(self):
        return iter(line.encode("utf-8") for line in self._lines)


# ── 1. DSH-konfigurationsarv ──────────────────────────────────────────────────


def test_headers_use_x_api_key_never_bearer() -> None:
    headers = dma.build_headers(
        "stub-test-key",  # pragma: allowlist secret
        extra_headers={"Authorization": "Bearer should-be-dropped", "x-custom": "1"},
    )
    assert headers["x-api-key"] == "stub-test-key"
    assert "Authorization" not in headers
    assert "authorization" not in {k.lower() for k in headers}
    assert headers["anthropic-version"] == "2023-06-01"
    assert headers["content-type"] == "application/json"
    assert headers["x-custom"] == "1"

    redacted = dma.redact_headers(headers)
    assert redacted["x-api-key"] == "[REDACTED]"


def test_resolve_messages_url_honors_deepseek_base_url_env(monkeypatch) -> None:
    monkeypatch.delenv("DEEPSEEK_BASE_URL", raising=False)
    assert dma.resolve_messages_url() == "https://api.deepseek.com/anthropic/v1/messages"

    monkeypatch.setenv("DEEPSEEK_BASE_URL", "https://proxy.example.test/anthropic/")
    assert dma.resolve_messages_url() == "https://proxy.example.test/anthropic/v1/messages"

    assert dma.resolve_messages_url("https://proxy.example.test/anthropic/v1") == (
        "https://proxy.example.test/anthropic/v1/messages"
    )
    assert dma.resolve_messages_url("https://proxy.example.test/anthropic/v1/messages") == (
        "https://proxy.example.test/anthropic/v1/messages"
    )


def test_resolve_api_key_prefers_env_then_runtime_key(monkeypatch) -> None:
    monkeypatch.setenv("DEEPSEEK_API_KEY", "env-key-stub")  # pragma: allowlist secret
    assert dma.resolve_api_key() == "env-key-stub"

    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setattr(
        "core.runtime.secrets.read_runtime_key",
        lambda key, env_override=None: "runtime-key-stub",  # pragma: allowlist secret
    )
    assert dma.resolve_api_key() == "runtime-key-stub"


def test_thinking_params_support_dsh_effort_and_jarvis_modes() -> None:
    assert dma.build_thinking_params("deepseek-v4-flash", reasoning_effort="max") == {
        "thinking": {"type": "enabled"},
        "output_config": {"effort": "max"},
    }
    assert dma.build_thinking_params("deepseek-v4-flash", reasoning_effort="off") == {
        "thinking": {"type": "disabled"},
    }
    assert dma.build_thinking_params("deepseek-v4-flash", thinking_mode="think") == {
        "thinking": {"type": "enabled"},
        "output_config": {"effort": "high"},
    }
    assert dma.build_thinking_params("deepseek-v4-flash", thinking_mode="deep") == {
        "thinking": {"type": "enabled"},
        "output_config": {"effort": "max"},
    }
    assert dma.build_thinking_params("deepseek-v4-flash", thinking_mode="fast") == {
        "thinking": {"type": "disabled"},
    }
    assert dma.build_thinking_params("deepseek-v4-pro", thinking_mode="fast") == {
        "thinking": {"type": "enabled"},
    }


# ── 2. HarnessProfile + provider_adapter integration ─────────────────────────


def test_harness_profile_resolves_deepseek_official_messages_capabilities() -> None:
    prof = hp.resolve("deepseek-official", "deepseek-v4-flash")
    assert prof.api_family == "messages"
    assert prof.native_tools == "supported"
    assert prof.reasoning_continuity == "native"
    assert prof.requires_reasoning_replay == "required"
    assert prof.reasoning_field == "thinking"
    assert prof.prompt_cache == "prefix"
    assert prof.usage_in_stream == "supported"


def test_provider_adapter_failover_messages_strips_opaque_signature_and_translates_tools() -> None:
    src = hp.resolve("deepseek-official", "deepseek-v4-flash")
    dst_groq = hp.resolve("groq", "llama-3.3-70b-versatile")
    dst_ds_chat = hp.resolve("deepseek", "deepseek-v4-flash")

    msgs = [
        {"role": "user", "content": "tjek"},
        {
            "role": "assistant",
            "content": [
                {"type": "thinking", "thinking": "hemmelig tanke", "signature": "sig-abc"},
                {"type": "tool_use", "id": "call_1", "name": "read_file", "input": {"path": "a.py"}},
            ],
        },
        {
            "role": "user",
            "content": [{"type": "tool_result", "tool_use_id": "call_1", "content": "ok"}],
        },
    ]

    # Failover til svagere provider (Groq): fjerner thinking-blok + signatur, markerer oversat.
    adapted_groq = pa.adapt_messages_for_profile(
        msgs, target_profile=dst_groq, source_profile=src, has_tools=True, strict=True,
    )
    assert adapted_groq.decision is not None
    assert adapted_groq.decision.allowed is True
    assert "tool_use->tool_calls" in adapted_groq.decision.translated_fields
    assert "tool_result->tool_messages" in adapted_groq.decision.translated_fields
    assert adapted_groq.decision.cache_invalidated is True
    asst_blocks = adapted_groq.messages[1]["content"]
    assert all(b.get("type") != "thinking" for b in asst_blocks)
    assert adapted_groq.messages[1][rc.PROVENANCE_KEY] == rc.TRANSLATED

    # Failover fra DeepSeek Messages -> DeepSeek chat-completions: fremmed thinking erstattes af translated placeholder.
    adapted_chat = pa.adapt_messages_for_profile(
        msgs, target_profile=dst_ds_chat, source_profile=src, has_tools=True, strict=True,
    )
    assert adapted_chat.decision is not None
    assert adapted_chat.decision.allowed is True
    assert adapted_chat.messages[1]["reasoning_content"] == rc.TRANSLATED_PLACEHOLDER
    assert adapted_chat.messages[1][rc.PROVENANCE_KEY] == rc.TRANSLATED
    assert all(b.get("type") != "thinking" for b in adapted_chat.messages[1]["content"])

    # Omvendt: DeepSeek chat-completions -> DeepSeek Messages annoncerer tool_calls->tool_use.
    rev_decision = pa.evaluate_failover(dst_ds_chat, src, has_tools=True, has_exchanges=True)
    assert rev_decision.allowed is True
    assert "tool_calls->tool_use" in rev_decision.translated_fields
    assert "tool_messages->tool_result" in rev_decision.translated_fields


# ── 3. Native reasoning replay + lokal validering ────────────────────────────


def test_native_reasoning_replay_preserves_thinking_blocks_never_plain_text() -> None:
    composed = dma.compose_messages_request(
        messages=[
            {"role": "system", "content": "Du er Jarvis."},
            {"role": "user", "content": "Læg 17 og 19 sammen."},
            {
                "role": "assistant",
                "content": [
                    {
                        "type": "thinking",
                        "thinking": "7. primtal er 17 og 8. er 19.",
                        "signature": "2c847a3d-f96c-4583-b7f5-d5c4cffee464",
                    },
                    {
                        "type": "tool_use",
                        "id": "call_00_1",
                        "name": "add_numbers",
                        "input": {"a": 17, "b": 19},
                    },
                ],
            },
            {
                "role": "tool",
                "tool_call_id": "call_00_1",
                "name": "add_numbers",
                "content": "36",
            },
        ],
        model="deepseek-v4-flash",
        reasoning_effort="max",
        tools=[{
            "type": "function",
            "function": {
                "name": "add_numbers",
                "description": "Add two integers.",
                "parameters": {
                    "type": "object",
                    "properties": {"a": {"type": "integer"}, "b": {"type": "integer"}},
                    "required": ["a", "b"],
                },
            },
        }],
        api_key="stub-key",  # pragma: allowlist secret
    )

    assert composed.adapted.report.state == rc.PRESERVED
    assert composed.adapted.report.lost == 0

    payload = composed.payload
    assert payload["system"] == "Du er Jarvis."
    assert payload["thinking"] == {"type": "enabled"}
    assert payload["output_config"] == {"effort": "max"}

    asst_msg = payload["messages"][1]
    assert asst_msg["role"] == "assistant"
    # Ingen interne provenance-nøgler på wire.
    assert rc.PROVENANCE_KEY not in asst_msg
    assert "reasoning_content" not in asst_msg

    blocks = asst_msg["content"]
    assert blocks[0] == {
        "type": "thinking",
        "thinking": "7. primtal er 17 og 8. er 19.",
        "signature": "2c847a3d-f96c-4583-b7f5-d5c4cffee464",
    }
    assert blocks[1] == {
        "type": "tool_use",
        "id": "call_00_1",
        "name": "add_numbers",
        "input": {"a": 17, "b": 19},
    }
    # Thinking må ALDRIG blive til almindelig text-blok.
    assert not any(b.get("type") == "text" for b in blocks)

    # Tool-svar mappes til user-besked med tool_result-blok.
    user_res = payload["messages"][2]
    assert user_res["role"] == "user"
    assert user_res["content"] == [
        {"type": "tool_result", "tool_use_id": "call_00_1", "content": "36"}
    ]


def test_signed_empty_thinking_block_counts_as_preserved() -> None:
    """Målt på live DeepSeek: simpelt tool-kald returnerer tom thinking + UUID signature."""
    msg = {
        "role": "assistant",
        "content": [
            {"type": "thinking", "thinking": "", "signature": "f1852af3-3a1a-40fe-bbec-8312b1507b29"},
            {"type": "tool_use", "id": "call_1", "name": "add_numbers", "input": {"a": 17, "b": 25}},
        ],
    }
    prof = hp.resolve("deepseek-official", "deepseek-v4-flash")
    out, report = rc.ensure_continuity([msg], profile=prof)
    assert report.preserved == 1
    assert report.lost == 0
    assert out[0][rc.PROVENANCE_KEY] == rc.PRESERVED


def test_local_tool_pairing_validation_rejects_orphan_and_duplicate_ids() -> None:
    with pytest.raises(dma.MessagesValidationError, match="matcher intet aktivt tool_use"):
        dma.serialize_messages_for_api([
            {"role": "user", "content": "hej"},
            {"role": "tool", "tool_call_id": "orphan_1", "content": "data"},
        ])

    with pytest.raises(dma.MessagesValidationError, match="Dubleret tool_use.id"):
        dma.serialize_messages_for_api([
            {"role": "user", "content": "hej"},
            {
                "role": "assistant",
                "content": [
                    {"type": "tool_use", "id": "dup_1", "name": "a", "input": {}},
                    {"type": "tool_use", "id": "dup_1", "name": "b", "input": {}},
                ],
            },
        ])


# ── 4. Tool discovery & ptc_toolbox-paritet ──────────────────────────────────


def test_toolbox_schema_parity_between_ptc_toolbox_and_messages_tools() -> None:
    """Alle værktøjer i ptc_toolbox konverteres tabsfrit til Messages input_schema."""
    navne, defs = _toolbox()
    assert len(navne) > 0
    ordered_defs = sorted(
        defs, key=lambda d: str((d.get("function") or {}).get("name") or "")
    )
    msg_tools = dma.normalize_tools_for_messages(ordered_defs)
    assert len(msg_tools) == len(ordered_defs)
    for t in msg_tools:
        assert {"name", "description", "input_schema"} <= set(t.keys())
        assert t["input_schema"]["type"] == "object"
        assert "parameters" not in t

    parity = dma.verify_toolbox_schema_parity(msg_tools, ordered_defs)
    assert parity["ok"] is True
    assert parity["missing_in_messages"] == []
    assert parity["signature_mismatches"] == []
    assert parity["toolbox_count"] == len(navne)


# ── 5. Verbatim response-parsing, streaming & FollowupAdapter ────────────────


def test_parse_measured_non_stream_response_and_replay_roundtrip() -> None:
    measured_body = {
        "id": "f1852af3-3a1a-40fe-bbec-8312b1507b29",
        "type": "message",
        "role": "assistant",
        "model": "deepseek-v4-flash",
        "content": [
            {
                "type": "thinking",
                "thinking": "Jeg bruger add_numbers.",
                "signature": "f1852af3-3a1a-40fe-bbec-8312b1507b29",
            },
            {
                "type": "tool_use",
                "id": "call_00_ET_nmAESBn7F7tcjurxFQUP3711",
                "name": "add_numbers",
                "input": {"a": 17, "b": 25},
            },
        ],
        "stop_reason": "tool_use",
        "stop_sequence": None,
        "usage": {
            "input_tokens": 141,
            "cache_creation_input_tokens": 0,
            "cache_read_input_tokens": 256,
            "output_tokens": 54,
            "service_tier": "standard",
            "output_tokens_details": {"thinking_tokens": 19},
        },
    }
    parsed = dma.parse_messages_response(measured_body)
    assert parsed.stop_reason == "tool_use"
    assert parsed.thinking_text == "Jeg bruger add_numbers."
    assert parsed.thinking_signature == "f1852af3-3a1a-40fe-bbec-8312b1507b29"
    assert len(parsed.tool_calls) == 1
    assert parsed.tool_calls[0]["function"]["name"] == "add_numbers"
    assert json.loads(parsed.tool_calls[0]["function"]["arguments"]) == {"a": 17, "b": 25}
    assert parsed.usage.total_input_tokens == 397
    assert parsed.usage.cache_read_input_tokens == 256
    assert parsed.usage.thinking_tokens == 19
    assert parsed.cost_usd > 0.0

    replay_msg = dma.build_replay_assistant_message(parsed)
    assert replay_msg["role"] == "assistant"
    assert replay_msg["content"][0] == {
        "type": "thinking",
        "thinking": "Jeg bruger add_numbers.",
        "signature": "f1852af3-3a1a-40fe-bbec-8312b1507b29",
    }
    assert replay_msg["content"][1]["type"] == "tool_use"


def test_stream_visible_followup_deepseek_official_replays_thinking_and_records_cost(
    monkeypatch,
) -> None:
    captured_requests: list[dict[str, Any]] = []
    recorded_costs: list[dict[str, Any]] = []

    sse_lines = [
        'event: message_start',
        'data: {"type":"message_start","message":{"id":"m-2","type":"message","role":"assistant","model":"deepseek-v4-flash","content":[],"stop_reason":null,"stop_sequence":null,"usage":{"input_tokens":141,"cache_creation_input_tokens":0,"cache_read_input_tokens":256,"output_tokens":0,"service_tier":"standard"}}}',
        'event: content_block_start',
        'data: {"type":"content_block_start","index":0,"content_block":{"type":"thinking","thinking":"","signature":""}}',
        'event: content_block_delta',
        'data: {"type":"content_block_delta","index":0,"delta":{"type":"thinking_delta","thinking":"Sum is 36."}}',
        'event: content_block_delta',
        'data: {"type":"content_block_delta","index":0,"delta":{"type":"signature_delta","signature":"sig-m2"}}',
        'event: content_block_stop',
        'data: {"type":"content_block_stop","index":0}',
        'event: content_block_start',
        'data: {"type":"content_block_start","index":1,"content_block":{"type":"text","text":""}}',
        'event: content_block_delta',
        'data: {"type":"content_block_delta","index":1,"delta":{"type":"text_delta","text":"Resultatet er 36."}}',
        'event: content_block_stop',
        'data: {"type":"content_block_stop","index":1}',
        'event: message_delta',
        'data: {"type":"message_delta","delta":{"stop_reason":"end_turn","stop_sequence":null},"usage":{"input_tokens":141,"cache_creation_input_tokens":0,"cache_read_input_tokens":256,"output_tokens":12,"service_tier":"standard","output_tokens_details":{"thinking_tokens":4}}}',
        'event: message_stop',
        'data: {"type":"message_stop"}',
    ]

    @contextmanager
    def _fake_stream(method, url, *, headers=None, json=None, timeout=None):  # noqa: A002
        captured_requests.append({"method": method, "url": url, "headers": headers, "payload": json})
        yield _FakeHttpxStreamResponse(sse_lines)

    monkeypatch.setenv("DEEPSEEK_API_KEY", "stub-stream-key")  # pragma: allowlist secret
    monkeypatch.setattr(dma.httpx, "stream", _fake_stream)
    monkeypatch.setattr(
        "core.costing.ledger.record_cost",
        lambda **kw: recorded_costs.append(kw),
    )

    exchanges = [
        ToolExchange(
            text="",
            tool_calls=[{
                "id": "call_00_1",
                "type": "function",
                "function": {"name": "add_numbers", "arguments": '{"a": 17, "b": 19}'},
            }],
            results=[ToolResult(tool_call_id="call_00_1", tool_name="add_numbers", content="36")],
            reasoning_content="Jeg finder 7. og 8. primtal.",
            reasoning_signature="sig-m1",
        )
    ]

    events = list(
        vf.stream_visible_followup(
            provider="deepseek-official",
            model="deepseek-v4-flash",
            base_messages=[
                {"role": "system", "content": "Du er Jarvis."},
                {"role": "user", "content": "Læg 7. og 8. primtal sammen."},
            ],
            exchanges=exchanges,
            tool_definitions=[{
                "type": "function",
                "function": {
                    "name": "add_numbers",
                    "description": "Add two integers.",
                    "parameters": {"type": "object", "properties": {"a": {"type": "integer"}, "b": {"type": "integer"}}},
                },
            }],
            thinking_mode="deep",
            run_id="run-test-1",
        )
    )

    assert len(captured_requests) == 1
    req = captured_requests[0]
    assert req["url"].endswith("/v1/messages")
    assert req["headers"]["x-api-key"] == "stub-stream-key"
    assert "authorization" not in {k.lower() for k in req["headers"]}
    assert req["payload"]["system"] == "Du er Jarvis."
    assert req["payload"]["messages"][1]["content"][0] == {
        "type": "thinking",
        "thinking": "Jeg finder 7. og 8. primtal.",
        "signature": "sig-m1",
    }

    reasoning_events = [e for e in events if isinstance(e, FollowupReasoningDelta)]
    text_events = [e for e in events if isinstance(e, FollowupDelta)]
    done_events = [e for e in events if isinstance(e, FollowupDone)]
    assert [e.delta for e in reasoning_events] == ["Sum is 36."]
    assert [e.delta for e in text_events] == ["Resultatet er 36."]
    assert len(done_events) == 1
    assert done_events[0].text == "Resultatet er 36."
    assert done_events[0].reasoning_content == "Sum is 36."
    assert done_events[0].reasoning_signature == "sig-m2"
    assert done_events[0].finish_reason == "stop"

    # Budget-ledger + identitet bevaret.
    assert len(recorded_costs) == 1
    cost_row = recorded_costs[0]
    assert cost_row["provider"] == "deepseek-official"
    assert cost_row["input_tokens"] == 397
    assert cost_row["cache_hit_tokens"] == 256
    assert cost_row["cache_miss_tokens"] == 141
    assert cost_row["output_tokens"] == 12
    assert cost_row["reasoning_tokens"] == 4
    assert cost_row["cost_usd"] > 0.0
    assert cost_row["run_id"] == "run-test-1"
    assert cost_row["attempt_id"]


def test_pricing_parity_for_deepseek_official() -> None:
    ts = "2026-10-01T12:00:00+00:00"
    p_std = compute_cost_usd(
        "deepseek", "deepseek-v4-flash",
        cache_hit_tokens=256, cache_miss_tokens=141, output_tokens=50, at=ts,
    )
    p_off = compute_cost_usd(
        "deepseek-official", "deepseek-v4-flash",
        cache_hit_tokens=256, cache_miss_tokens=141, output_tokens=50, at=ts,
    )
    assert p_off > 0.0
    assert p_off == p_std


def test_send_messages_request_sync_records_budget(monkeypatch) -> None:
    recorded_costs: list[dict[str, Any]] = []
    monkeypatch.setenv("DEEPSEEK_API_KEY", "stub-sync-key")  # pragma: allowlist secret
    monkeypatch.setattr(
        dma.httpx,
        "post",
        lambda url, *, headers=None, json=None, timeout=None: _FakeHttpxPostResponse(
            200,
            {
                "id": "m-sync-1",
                "type": "message",
                "role": "assistant",
                "model": "deepseek-v4-flash",
                "content": [
                    {"type": "thinking", "thinking": "Tænker kort.", "signature": "sig-sync-1"},
                    {"type": "text", "text": "Klar."},
                ],
                "stop_reason": "end_turn",
                "stop_sequence": None,
                "usage": {
                    "input_tokens": 50,
                    "cache_creation_input_tokens": 0,
                    "cache_read_input_tokens": 0,
                    "output_tokens": 10,
                    "service_tier": "standard",
                    "output_tokens_details": {"thinking_tokens": 5},
                },
            },
        ),
    )
    monkeypatch.setattr(
        "core.costing.ledger.record_cost",
        lambda **kw: recorded_costs.append(kw),
    )

    resp = dma.send_messages_request(
        messages=[{"role": "user", "content": "Hej"}],
        model="deepseek-v4-flash",
        reasoning_effort="low",
        run_id="run-sync-1",
    )
    assert resp.http_status == 200
    assert resp.text == "Klar."
    assert resp.thinking_text == "Tænker kort."
    assert resp.thinking_signature == "sig-sync-1"
    assert len(recorded_costs) == 1
    assert recorded_costs[0]["reasoning_tokens"] == 5
    assert recorded_costs[0]["cost_usd"] > 0.0
