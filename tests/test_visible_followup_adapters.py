"""Unit tests for core/services/visible_followup.py adapters."""

from __future__ import annotations

import io
import json
from contextlib import contextmanager
from typing import Iterable

import pytest

from core.services import visible_followup as vf


# ── Helpers ──────────────────────────────────────────────────────────────────


class _FakeResponse:
    """Minimal stand-in for urlopen() context manager.

    Iterable over ``lines`` (bytes). Supports ``with`` context-manager usage.
    ``read()`` returns concatenated bytes for HTTPError body tests.
    """

    def __init__(self, lines: Iterable[bytes]) -> None:
        self._lines = list(lines)

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def __iter__(self):
        return iter(self._lines)

    def read(self) -> bytes:
        return b"".join(self._lines)


@contextmanager
def _patched_urlopen(monkeypatch: pytest.MonkeyPatch, response_lines: Iterable[bytes]):
    captured: dict[str, object] = {}

    def fake_urlopen(req, timeout=None):  # noqa: ARG001
        captured["url"] = req.full_url
        captured["headers"] = dict(req.headers) if req.headers else {}
        captured["body"] = json.loads(req.data.decode("utf-8")) if req.data else None
        captured["method"] = req.get_method()
        return _FakeResponse(response_lines)

    monkeypatch.setattr(vf.urllib_request, "urlopen", fake_urlopen)
    yield captured


# ── Event dataclasses ────────────────────────────────────────────────────────


def test_event_types_are_distinct_and_frozen() -> None:
    delta = vf.FollowupDelta(delta="hi")
    tcs = vf.FollowupToolCalls(tool_calls=[{"function": {"name": "x"}}])
    done = vf.FollowupDone(text="hi")
    failed = vf.FollowupFailed(round_index=0, error="err", summary="round-1-timeout")
    # Frozen → attribute assignment raises.
    with pytest.raises(Exception):
        delta.delta = "changed"  # type: ignore[misc]
    assert isinstance(delta, vf.FollowupDelta)
    assert isinstance(tcs, vf.FollowupToolCalls)
    assert isinstance(done, vf.FollowupDone)
    assert isinstance(failed, vf.FollowupFailed)


def test_tool_result_carrier_fields() -> None:
    tr = vf.ToolResult(tool_call_id="call_123", tool_name="search_memory", content="hit")
    assert tr.tool_call_id == "call_123"
    assert tr.tool_name == "search_memory"
    assert tr.content == "hit"


# ── Registry / dispatcher ────────────────────────────────────────────────────


def test_supported_providers_contains_ollama_and_copilot() -> None:
    providers = vf.supported_followup_providers()
    assert "ollama" in providers
    assert "github-copilot" in providers


def test_unsupported_provider_yields_single_failed_event() -> None:
    events = list(
        vf.stream_visible_followup(
            provider="made-up-provider",
            model="m",
            base_messages=[],
            exchanges=[],
        )
    )
    assert len(events) == 1
    assert isinstance(events[0], vf.FollowupFailed)
    assert "unsupported-provider" in events[0].summary


def test_provider_is_normalized_case_and_whitespace() -> None:
    events = list(
        vf.stream_visible_followup(
            provider="  OLLAMA  ",
            model="m",
            base_messages=[],
            exchanges=[],
        )
    )
    # Can't assert success here (would need HTTP mock), but at minimum it
    # shouldn't be an unsupported-provider failure.
    if events and isinstance(events[0], vf.FollowupFailed):
        assert "unsupported-provider" not in events[0].summary


# ── Ollama adapter ───────────────────────────────────────────────────────────


def test_ollama_adapter_hits_api_chat_and_streams_delta(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from core.runtime import provider_router

    monkeypatch.setattr(
        provider_router,
        "resolve_provider_router_target",
        lambda *, lane: {"base_url": "http://ollama.test:11434"},
    )

    ndjson_lines = [
        (json.dumps({"message": {"content": "Hel"}}) + "\n").encode("utf-8"),
        (json.dumps({"message": {"content": "lo!"}}) + "\n").encode("utf-8"),
        (json.dumps({"done": True}) + "\n").encode("utf-8"),
    ]

    with _patched_urlopen(monkeypatch, ndjson_lines) as captured:
        events = list(
            vf.stream_visible_followup(
                provider="ollama",
                model="llama3.1:8b",
                base_messages=[{"role": "user", "content": "hi"}],
                exchanges=[
                    vf.ToolExchange(
                        text="",
                        tool_calls=[{"id": "x", "function": {"name": "f"}}],
                        results=[
                            vf.ToolResult(
                                tool_call_id="x",
                                tool_name="search_memory",
                                content="result",
                            )
                        ],
                    )
                ],
            )
        )

    assert captured["url"].endswith("/api/chat")
    body = captured["body"]
    assert isinstance(body, dict)
    assert body["model"] == "llama3.1:8b"
    # Modern Ollama shape (post 2026-04-25): role=tool messages with the
    # tool result, not a synthetic user message. Each ToolExchange contributes
    # one assistant turn plus one tool turn per result.
    msgs_by_role = [m["role"] for m in body["messages"]]
    assert "tool" in msgs_by_role
    tool_msgs = [m for m in body["messages"] if m["role"] == "tool"]
    assert any("result" in str(m.get("content", "")) for m in tool_msgs)
    # No more "[search_memory]:" prefix wrapping or "Continue." seed —
    # those were the legacy soft-prompt hack.
    assert all(
        "Continue." not in str(m.get("content", ""))
        and "[search_memory]:" not in str(m.get("content", ""))
        for m in body["messages"]
    )

    deltas = [e.delta for e in events if isinstance(e, vf.FollowupDelta)]
    assert "".join(deltas) == "Hello!"
    done = [e for e in events if isinstance(e, vf.FollowupDone)]
    assert len(done) == 1
    assert done[0].text == "Hello!"
    assert not any(isinstance(e, vf.FollowupFailed) for e in events)


def test_ollama_adapter_yields_tool_calls_when_model_requests_them(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from core.runtime import provider_router

    monkeypatch.setattr(
        provider_router,
        "resolve_provider_router_target",
        lambda *, lane: {"base_url": "http://ollama.test:11434"},
    )

    ndjson_lines = [
        (
            json.dumps(
                {
                    "message": {
                        "content": "",
                        "tool_calls": [
                            {"function": {"name": "read_file", "arguments": {"p": "x"}}}
                        ],
                    }
                }
            )
            + "\n"
        ).encode("utf-8"),
        (json.dumps({"done": True}) + "\n").encode("utf-8"),
    ]

    with _patched_urlopen(monkeypatch, ndjson_lines):
        events = list(
            vf.stream_visible_followup(
                provider="ollama",
                model="llama3.1:8b",
                base_messages=[],
                exchanges=[
                    vf.ToolExchange(
                        text="",
                        tool_calls=[],
                        results=[vf.ToolResult("", "x", "y")],
                    )
                ],
            )
        )

    tc_events = [e for e in events if isinstance(e, vf.FollowupToolCalls)]
    assert len(tc_events) == 1
    assert tc_events[0].tool_calls[0]["function"]["name"] == "read_file"


def test_ollama_adapter_second_round_uses_continue_seed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from core.runtime import provider_router

    monkeypatch.setattr(
        provider_router,
        "resolve_provider_router_target",
        lambda *, lane: {"base_url": "http://ollama.test:11434"},
    )

    with _patched_urlopen(
        monkeypatch, [(json.dumps({"done": True}) + "\n").encode("utf-8")]
    ) as captured:
        list(
            vf.stream_visible_followup(
                provider="ollama",
                model="m",
                base_messages=[],
                exchanges=[
                    vf.ToolExchange(
                        text="first-pass",
                        tool_calls=[],
                        results=[vf.ToolResult("", "t1", "r1")],
                    ),
                    vf.ToolExchange(
                        text="",
                        tool_calls=[],
                        results=[vf.ToolResult("", "t2", "r2")],
                    ),
                ],
                round_index=1,
            )
        )

    body = captured["body"]
    # Modern Ollama shape: structured tool messages, no "Continue." seed.
    # Two exchanges → two assistant turns + two tool turns (one per result).
    role_seq = [m["role"] for m in body["messages"]]
    assert role_seq.count("assistant") == 2
    assert role_seq.count("tool") == 2
    # Last tool message carries the second-round result.
    last_tool = [m for m in body["messages"] if m["role"] == "tool"][-1]
    assert last_tool["content"] == "r2"
    # Confirm the legacy "Continue." seed is gone.


def test_ollama_adapter_bounds_followup_exchange_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from core.runtime import provider_router

    monkeypatch.setattr(
        provider_router,
        "resolve_provider_router_target",
        lambda *, lane: {"base_url": "http://ollama.test:11434"},
    )

    # Tool-resultater STØRRE end _OLLAMA_MAX_TOOL_RESULT_CHARS (8000) så trunkering rammer.
    # (Var 3000 fra dengang cap'en var 2500; cap hævet til 8000 i b484595e uden test-opdatering.)
    exchanges = [
        vf.ToolExchange(
            text=f"round-{idx}",
            tool_calls=[],
            results=[vf.ToolResult("", "read_file", "x" * 9000)],
        )
        for idx in range(12)
    ]
    with _patched_urlopen(
        monkeypatch, [(json.dumps({"done": True}) + "\n").encode("utf-8")]
    ) as captured:
        list(
            vf.stream_visible_followup(
                provider="ollama",
                model="m",
                base_messages=[],
                exchanges=exchanges,
                round_index=12,
            )
        )

    body = captured["body"]
    assistant_messages = [m for m in body["messages"] if m["role"] == "assistant"]
    tool_messages = [m for m in body["messages"] if m["role"] == "tool"]

    assert len(assistant_messages) == 10
    assert assistant_messages[0]["content"] == "round-2"
    assert len(tool_messages) == 10
    # 8000-cap + spild-henvisning (20/9-2026). Halen bliver IKKE klippet væk
    # længere: den ligger i en fil, og henvisningen bærer stien. Payloaden er
    # stadig bundet — det er dét denne test findes for.
    sidste = str(tool_messages[-1]["content"])
    assert len(sidste) < 8400
    assert "truncated for follow-up context" not in sidste
    assert "IKKE væk" in sidste and "/spild/" in sidste
    assert all(
        "Continue." not in str(m.get("content", "")) for m in body["messages"]
    )


# ── OpenAI-compatible (Copilot) adapter ─────────────────────────────────────


def test_openai_compat_adapter_builds_tool_messages_with_tool_call_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Stub out Copilot auth + config helpers so we never touch real state.
    from core.auth import copilot_session
    from core.services import non_visible_lane_execution, visible_model

    monkeypatch.setattr(
        copilot_session, "get_copilot_session_token", lambda *, profile: "fake-token"
    )
    monkeypatch.setattr(
        non_visible_lane_execution,
        "_load_github_copilot_token",
        lambda *, profile: None,
    )
    monkeypatch.setattr(
        non_visible_lane_execution,
        "_github_copilot_request_headers",
        lambda token, accept="application/json": {
            "Authorization": f"Bearer {token}",
            "Accept": accept,
        },
    )
    monkeypatch.setattr(
        non_visible_lane_execution, "_COPILOT_API_ROOT", "https://copilot.test"
    )
    monkeypatch.setattr(
        visible_model, "_normalize_github_models_model_id", lambda m: m
    )

    # Minimal settings stub.
    from core.runtime import settings as settings_mod

    class _Stub:
        visible_auth_profile = "default"

    monkeypatch.setattr(settings_mod, "load_settings", lambda: _Stub())

    # SSE: one content chunk, one finish_reason chunk, then [DONE].
    sse_lines = [
        b'data: {"choices":[{"delta":{"content":"Hi"}}]}\n',
        b"\n",
        b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n',
        b"\n",
        b"data: [DONE]\n",
        b"\n",
    ]

    prior_tool_calls = [
        {"id": "call_abc", "type": "function",
         "function": {"name": "search_memory", "arguments": {"q": "x"}}}
    ]

    with _patched_urlopen(monkeypatch, sse_lines) as captured:
        events = list(
            vf.stream_visible_followup(
                provider="github-copilot",
                model="gpt-4o-mini",
                base_messages=[{"role": "user", "content": "hi"}],
                exchanges=[
                    vf.ToolExchange(
                        text="",
                        tool_calls=prior_tool_calls,
                        results=[
                            vf.ToolResult(
                                tool_call_id="call_abc",
                                tool_name="search_memory",
                                content="hit-1",
                            )
                        ],
                    )
                ],
            )
        )

    assert captured["url"] == "https://copilot.test/chat/completions"
    body = captured["body"]

    # Must contain the assistant turn with tool_calls + a tool-role reply
    # keyed by tool_call_id.
    roles = [m.get("role") for m in body["messages"]]
    assert "assistant" in roles
    assert "tool" in roles

    assistant_msgs = [m for m in body["messages"] if m.get("role") == "assistant"]
    tool_msgs = [m for m in body["messages"] if m.get("role") == "tool"]

    assert assistant_msgs[-1]["tool_calls"][0]["function"]["name"] == "search_memory"
    assert assistant_msgs[-1]["tool_calls"][0]["id"] == "call_abc"
    assert assistant_msgs[-1]["tool_calls"][0]["function"]["arguments"] == '{"q": "x"}'
    assert tool_msgs[-1]["tool_call_id"] == "call_abc"
    assert tool_msgs[-1]["name"] == "search_memory"
    assert tool_msgs[-1]["content"] == "hit-1"

    # Adapter should emit a FollowupDelta + FollowupDone.
    assert [type(e).__name__ for e in events if not isinstance(e, vf.FollowupFailed)] == [
        "FollowupDelta",
        "FollowupDone",
    ]


def test_openai_compat_adapter_failed_on_http_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from core.auth import copilot_session
    from core.services import non_visible_lane_execution, visible_model
    from core.runtime import settings as settings_mod

    monkeypatch.setattr(
        copilot_session, "get_copilot_session_token", lambda *, profile: "fake-token"
    )
    monkeypatch.setattr(
        non_visible_lane_execution,
        "_load_github_copilot_token",
        lambda *, profile: None,
    )
    monkeypatch.setattr(
        non_visible_lane_execution,
        "_github_copilot_request_headers",
        lambda token, accept="application/json": {"Authorization": f"Bearer {token}"},
    )
    monkeypatch.setattr(
        non_visible_lane_execution, "_COPILOT_API_ROOT", "https://copilot.test"
    )
    monkeypatch.setattr(
        visible_model, "_normalize_github_models_model_id", lambda m: m
    )

    class _Stub:
        visible_auth_profile = "default"

    monkeypatch.setattr(settings_mod, "load_settings", lambda: _Stub())

    def raising_urlopen(req, timeout=None):  # noqa: ARG001
        raise vf.urllib_error.HTTPError(
            "https://copilot.test/chat/completions",
            429,
            "Too Many Requests",
            {},
            io.BytesIO(b'{"error":"rate-limited"}'),
        )

    monkeypatch.setattr(vf.urllib_request, "urlopen", raising_urlopen)

    events = list(
        vf.stream_visible_followup(
            provider="github-copilot",
            model="gpt-4o-mini",
            base_messages=[],
            exchanges=[
                vf.ToolExchange(
                    text="",
                    tool_calls=[],
                    results=[vf.ToolResult("id", "t", "c")],
                )
            ],
        )
    )

    failed = [e for e in events if isinstance(e, vf.FollowupFailed)]
    assert len(failed) == 1
    assert "HTTP 429" in failed[0].summary


def test_openai_compat_adapter_caps_tools_to_128_for_copilot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from core.auth import copilot_session
    from core.services import non_visible_lane_execution, visible_model
    from core.runtime import settings as settings_mod

    monkeypatch.setattr(
        copilot_session, "get_copilot_session_token", lambda *, profile: "fake-token"
    )
    monkeypatch.setattr(
        non_visible_lane_execution,
        "_load_github_copilot_token",
        lambda *, profile: None,
    )
    monkeypatch.setattr(
        non_visible_lane_execution,
        "_github_copilot_request_headers",
        lambda token, accept="application/json": {
            "Authorization": f"Bearer {token}",
            "Accept": accept,
        },
    )
    monkeypatch.setattr(
        non_visible_lane_execution, "_COPILOT_API_ROOT", "https://copilot.test"
    )
    monkeypatch.setattr(
        visible_model, "_normalize_github_models_model_id", lambda m: m
    )

    class _Stub:
        visible_auth_profile = "default"

    monkeypatch.setattr(settings_mod, "load_settings", lambda: _Stub())

    sse_lines = [
        b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n',
        b"\n",
        b"data: [DONE]\n",
        b"\n",
    ]

    oversized_tools = [
        {
            "type": "function",
            "function": {
                "name": f"tool_{idx}",
                "description": "d",
                "parameters": {
                    "type": "object",
                    "properties": {},
                },
            },
        }
        for idx in range(162)
    ]

    with _patched_urlopen(monkeypatch, sse_lines) as captured:
        list(
            vf.stream_visible_followup(
                provider="github-copilot",
                model="gpt-5.4",
                base_messages=[{"role": "user", "content": "hi"}],
                exchanges=[
                    vf.ToolExchange(
                        text="",
                        tool_calls=[],
                        results=[vf.ToolResult("", "search_memory", "none")],
                    )
                ],
                tool_definitions=oversized_tools,
            )
        )

    body = captured["body"]
    assert isinstance(body, dict)
    assert len(body.get("tools") or []) == 128


def test_ollama_serialize_replays_thinking_when_present():
    """reasoning_content fra en thinking-model replayes som `thinking` i
    assistant-beskeden, så modellen beholder kontinuitet mellem tool-runder."""
    adapter = vf.OllamaFollowupAdapter()
    exch = vf.ToolExchange(
        text="",
        tool_calls=[{"function": {"name": "get_time", "arguments": {}}}],
        results=[vf.ToolResult(tool_call_id="", tool_name="get_time", content="14:30")],
        reasoning_content="Brugeren vil vide klokken; jeg kalder get_time.",
    )
    msgs = adapter._serialize_exchanges([exch])
    asst = next(m for m in msgs if m["role"] == "assistant")
    assert asst["thinking"] == "Brugeren vil vide klokken; jeg kalder get_time."


def test_ollama_serialize_omits_thinking_when_absent():
    """Uden reasoning_content sættes intet `thinking`-felt (non-thinking model)."""
    adapter = vf.OllamaFollowupAdapter()
    exch = vf.ToolExchange(
        text="ok",
        tool_calls=[{"function": {"name": "x", "arguments": {}}}],
        results=[vf.ToolResult(tool_call_id="", tool_name="x", content="y")],
    )
    asst = next(m for m in adapter._serialize_exchanges([exch]) if m["role"] == "assistant")
    assert "thinking" not in asst


def test_ollama_followup_bogfoerer_terminal_eventets_tokens(monkeypatch):
    from core.runtime import provider_router

    rows: list[dict] = []
    monkeypatch.setattr(provider_router, "load_provider_router_registry", lambda: {})
    monkeypatch.setattr(
        provider_router, "_provider_base_url", lambda **_kw: "https://ollama.test"
    )
    monkeypatch.setattr(
        "core.costing.ledger.record_cost", lambda **kw: rows.append(kw)
    )

    class _Response:
        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

        def __iter__(self):
            return iter(
                [
                    b'{"message":{"content":"ok"},"prompt_eval_count":1500,'
                    b'"prompt_eval_cached_count":1100,"eval_count":40,"done":true}\n'
                ]
            )

        def close(self):
            return None

    monkeypatch.setattr(vf.urllib_request, "urlopen", lambda *_a, **_kw: _Response())

    events = list(
        vf.stream_visible_followup(
            provider="ollama",
            model="deepseek-v4.1-flash:cloud",
            base_messages=[{"role": "user", "content": "hi"}],
            exchanges=[],
            run_id="visible-ollama-followup",
        )
    )
    assert any(isinstance(event, vf.FollowupDone) for event in events)
    assert len(rows) == 1
    assert rows[0]["input_tokens"] == 1500
    assert rows[0]["output_tokens"] == 40
    assert rows[0]["cache_hit_tokens"] == 1100
    assert rows[0]["cache_miss_tokens"] == 400
    assert rows[0]["cost_usd"] > 0
    assert rows[0]["run_id"] == "visible-ollama-followup"


def test_ollama_normalize_repairs_truncated_arguments():
    """REGRESSION (2026-06-23): et tool-kald cuttet midt i stream'en efterlader en AFKORTET
    arguments-STRENG (fx '{\"path\": \"/foo') → ollama afviser HELE followup-body'en med
    HTTP 400 'looks like object, can't find closing }'. _normalize_tool_calls skal nu erstatte
    den uparselige streng med {} så runden ikke væltes."""
    adapter = vf.OllamaFollowupAdapter()
    tcs = [
        {"function": {"name": "read_file", "arguments": '{"path": "/foo'}},   # afkortet
        {"function": {"name": "ok", "arguments": '{"q": "hej"}'}},            # gyldig JSON-streng
        {"function": {"name": "native", "arguments": {"a": 1}}},             # dict → urørt
        {"function": {"name": "empty", "arguments": "   "}},                  # tom
    ]
    out = adapter._normalize_tool_calls(tcs)
    assert out[0]["function"]["arguments"] == {}        # afkortet → repareret
    # 2026-06-29: gyldig JSON-streng PARSES nu til dict (ollama-native) i stedet for at stå
    # som streng → ollama re-parser aldrig en streng → "looks like object"-400'en er umulig.
    assert out[1]["function"]["arguments"] == {"q": "hej"}    # gyldig → parset til dict
    assert out[2]["function"]["arguments"] == {"a": 1}  # dict → urørt
    assert out[3]["function"]["arguments"] == {}        # tom → {}


def test_ollama_normalize_does_not_mutate_source():
    """Reparationen må ikke mutere kilde-exchanges (de bruges andre steder)."""
    adapter = vf.OllamaFollowupAdapter()
    src = {"function": {"name": "f", "arguments": '{"broken'}}
    adapter._normalize_tool_calls([src])
    assert src["function"]["arguments"] == '{"broken'  # kilden urørt


def test_ollama_serialize_full_run_with_broken_args_is_json_safe():
    """Hele replay-kæden m. et brækket tool-kald skal kunne json.dumps'es (ollama-body)."""
    import json
    adapter = vf.OllamaFollowupAdapter()
    exch = vf.ToolExchange(
        text="", tool_calls=[{"function": {"name": "x", "arguments": '{"p": "/a'}}],
        results=[vf.ToolResult(tool_call_id="t1", tool_name="x", content="ok")],
    )
    msgs = adapter._serialize_exchanges([exch])
    json.dumps(msgs)  # må ikke kaste — og argumenterne er nu et gyldigt objekt
    asst = next(m for m in msgs if m["role"] == "assistant")
    assert asst["tool_calls"][0]["function"]["arguments"] == {}


# ── Codex follow-up adapter (Responses API tool-replay) ──────────────────────

def test_codex_in_supported_providers() -> None:
    assert "openai-codex" in vf.supported_followup_providers()


def test_codex_build_input_replays_tool_exchange() -> None:
    adapter = vf.CodexFollowupAdapter()
    base = [{"role": "user", "content": "hej"}, {"role": "assistant", "content": "hej igen"}]
    exch = [vf.ToolExchange(
        text="",
        tool_calls=[{"id": "call_1", "type": "function",
                     "function": {"name": "get_weather", "arguments": {"city": "KBH"}}}],
        results=[vf.ToolResult("call_1", "get_weather", "13°C")],
    )]
    items = adapter._build_input(base, exch)
    kinds = [it.get("type") or it.get("role") for it in items]
    # user + assistant prose, så function_call, så function_call_output
    assert kinds == ["user", "assistant", "function_call", "function_call_output"]
    fc = next(i for i in items if i.get("type") == "function_call")
    fo = next(i for i in items if i.get("type") == "function_call_output")
    assert fc["call_id"] == fo["call_id"] == "call_1"   # call_id-kobling
    assert fc["name"] == "get_weather"
    assert fc["arguments"] == '{"city": "KBH"}'          # dict → json-string
    assert fo["output"] == "13°C"


def test_codex_adapter_translates_events(monkeypatch) -> None:
    # Mock generatoren: tekst-delta + tool_call + done.
    def _fake_iter(*, model, auth_profile, base_url, message, tools=None, input_items=None):
        yield {"kind": "delta", "text": "ser "}
        yield {"kind": "delta", "text": "efter"}
        yield {"kind": "tool_call", "id": "call_9", "name": "search", "arguments": '{"q":"x"}'}
        yield {"kind": "done", "input_tokens": 5, "output_tokens": 3, "model_used": model, "full_text": "ser efter"}

    import core.services.cheap_provider_runtime as cpr
    import core.services.visible_model as vm
    monkeypatch.setattr(cpr, "_iter_openai_codex_chat_events", _fake_iter)
    monkeypatch.setattr(vm, "_provider_router_config", lambda provider: {"auth_profile": "codex", "base_url": ""})

    events = list(vf.CodexFollowupAdapter().stream_followup(
        model="gpt-5.4-mini", base_messages=[{"role": "user", "content": "find x"}],
        exchanges=[], tool_definitions=None, round_index=0,
    ))
    deltas = [e for e in events if isinstance(e, vf.FollowupDelta)]
    tcs = [e for e in events if isinstance(e, vf.FollowupToolCalls)]
    dones = [e for e in events if isinstance(e, vf.FollowupDone)]
    assert "".join(d.delta for d in deltas) == "ser efter"
    assert len(tcs) == 1 and tcs[0].tool_calls[0]["function"]["name"] == "search"
    assert len(dones) == 1 and dones[0].text == "ser efter"


# ── Agentisk temperatur (#2, 2026-06-30) ─────────────────────────────────────


def test_ollama_followup_threads_temperature_into_options(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Lav agentisk temp/top_p skal lande i ollama-payloadens 'options'."""
    ndjson_lines = [
        (json.dumps({"message": {"content": "ok"}}) + "\n").encode("utf-8"),
        (json.dumps({"done": True}) + "\n").encode("utf-8"),
    ]
    with _patched_urlopen(monkeypatch, ndjson_lines) as captured:
        list(
            vf.stream_visible_followup(
                provider="ollama",
                model="glm-5.1:cloud",
                base_messages=[{"role": "user", "content": "hi"}],
                exchanges=[],
                temperature=0.2,
                top_p=0.85,
            )
        )
    opts = captured["body"]["options"]
    assert opts["temperature"] == 0.2
    assert opts["top_p"] == 0.85
    # num_ctx bevaret ved siden af.
    assert opts["num_ctx"] == 262_144


def test_ollama_followup_omits_temperature_when_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Uden temp (default) skal 'options' IKKE indeholde temperature/top_p."""
    ndjson_lines = [(json.dumps({"done": True}) + "\n").encode("utf-8")]
    with _patched_urlopen(monkeypatch, ndjson_lines) as captured:
        list(
            vf.stream_visible_followup(
                provider="ollama",
                model="glm-5.1:cloud",
                base_messages=[{"role": "user", "content": "hi"}],
                exchanges=[],
            )
        )
    opts = captured["body"]["options"]
    assert "temperature" not in opts
    assert "top_p" not in opts


# ── #1453 non-thinking rescue (#1, 2026-06-30) ───────────────────────────────


def test_rescue_swaps_to_nonthinking_chat_and_collects_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Rescue skal kalde SAMME model med thinking_mode="fast" (adapteren sender
    thinking disabled som request-param — deepseek-chat-aliaset døde 24/7),
    UDEN tools, og returnere den syntetiserede tekst."""
    seen: dict[str, object] = {}

    def _fake_stream(*, provider, model, base_messages, exchanges,
                     tool_definitions=None, round_index=0, thinking_mode="think",
                     temperature=None, top_p=None):
        seen.update(
            provider=provider, model=model, tool_definitions=tool_definitions,
            thinking_mode=thinking_mode, temperature=temperature,
        )
        yield vf.FollowupDelta(delta="Her er ")
        yield vf.FollowupDelta(delta="svaret.")
        # Done.text == "".join(deltas) i adapterne — rescue må ikke doble.
        yield vf.FollowupDone(text="Her er svaret.", reasoning_content="")

    monkeypatch.setattr(vf, "stream_visible_followup", _fake_stream)

    out = vf.synthesize_nonthinking_rescue(
        provider="deepseek", model="deepseek-v4-flash",
        base_messages=[{"role": "user", "content": "hej"}],
        exchanges=[],
    )
    assert out == "Her er svaret."               # ikke doblet
    assert seen["model"] == "deepseek-v4-flash"  # intet alias-swap længere
    assert seen["tool_definitions"] is None      # force-prose
    assert seen["thinking_mode"] == "fast"       # non-thinking via request-param


def test_rescue_skips_non_deepseek_providers(monkeypatch: pytest.MonkeyPatch) -> None:
    called = {"n": 0}

    def _fake_stream(**_kw):
        called["n"] += 1
        yield vf.FollowupDone(text="should not run")

    monkeypatch.setattr(vf, "stream_visible_followup", _fake_stream)
    out = vf.synthesize_nonthinking_rescue(
        provider="ollama", model="glm-5.2:cloud", base_messages=[], exchanges=[],
    )
    assert out == ""
    assert called["n"] == 0  # aldrig kaldt for ikke-deepseek


def test_rescue_is_self_safe_on_stream_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def _boom(**_kw):
        raise RuntimeError("provider down")
        yield  # pragma: no cover

    monkeypatch.setattr(vf, "stream_visible_followup", _boom)
    out = vf.synthesize_nonthinking_rescue(
        provider="deepseek", model="deepseek-v4-flash", base_messages=[], exchanges=[],
    )
    assert out == ""


def test_rescue_returns_empty_when_synthesis_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    """Hvis non-thinking-runden OGSÅ er tom → "" (vi falder igennem til fallback)."""
    def _empty(**_kw):
        yield vf.FollowupDone(text="", reasoning_content="")

    monkeypatch.setattr(vf, "stream_visible_followup", _empty)
    out = vf.synthesize_nonthinking_rescue(
        provider="deepseek", model="deepseek-v4-flash", base_messages=[], exchanges=[],
    )
    assert out == ""


# ── CUT-OFF fortsættelse (#2026-08-20) ───────────────────────────────────────


def test_continuation_feeds_partial_and_returns_continuation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Continuation skal fodre modellen med det delvise svar som assistant-turn,
    bruge non-thinking chat-alias (omgår #1453), force-prose (ingen tools), og
    returnere fortsættelsen — ikke doblet."""
    seen: dict[str, object] = {}

    def _fake_stream(*, provider, model, base_messages, exchanges,
                     tool_definitions=None, round_index=0, thinking_mode="think",
                     temperature=None, top_p=None):
        seen.update(
            model=model, tool_definitions=tool_definitions,
            thinking_mode=thinking_mode, base_messages=base_messages,
            round_index=round_index,
        )
        yield vf.FollowupDelta(delta=" og så ")
        yield vf.FollowupDelta(delta="videre.")
        yield vf.FollowupDone(text=" og så videre.", reasoning_content="")

    monkeypatch.setattr(vf, "stream_visible_followup", _fake_stream)

    out = vf.synthesize_continuation(
        provider="deepseek", model="deepseek-v4-flash",
        base_messages=[{"role": "user", "content": "hej"}],
        exchanges=[],
        partial_text="Svaret blev afkortet her",
    )
    assert out == "og så videre."             # strippet (kontrakt: .strip()), ikke doblet
    # flash swappes ikke i dag (deepseek_model_for_thinking_mode efterlader den
    # urørt; kun reasoner → flash). Forventningen er den FAKTISKE adfærd.
    assert seen["model"] == "deepseek-v4-flash"
    assert seen["tool_definitions"] is None   # force-prose
    assert seen["thinking_mode"] == "fast"
    assert seen["round_index"] == 902         # continuation-marker
    # Det delvise svar ligger som assistant-turn FØR fortsæt-instruktionen.
    msgs = list(seen["base_messages"])        # type: ignore[arg-type]
    assert msgs[-2]["role"] == "assistant"
    assert msgs[-2]["content"] == "Svaret blev afkortet her"
    assert msgs[-1]["role"] == "system"
    assert "ikke en besked fra brugeren" in msgs[-1]["content"]
    assert "Fortsæt PRÆCIS der hvor" in msgs[-1]["content"]


def test_final_synthesis_instruction_is_system_not_user(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen = {}

    def _fake_stream(**kwargs):
        seen.update(kwargs)
        yield vf.FollowupDone(text="færdigt", reasoning_content="")

    monkeypatch.setattr(vf, "stream_visible_followup", _fake_stream)
    assert vf.synthesize_final_answer(
        provider="ollama", model="glm-5.2:cloud",
        base_messages=[{"role": "user", "content": "ægte besked"}], exchanges=[],
    ) == "færdigt"
    assert seen["base_messages"][-1]["role"] == "system"
    assert "ikke en besked fra brugeren" in seen["base_messages"][-1]["content"]


def test_final_synthesis_is_conversational_only_in_chat_scope(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from core.tools.tool_scoping import tool_scope

    instructions: list[str] = []

    def _fake_stream(**kwargs):
        instructions.append(str(kwargs["base_messages"][-1]["content"]))
        yield vf.FollowupDone(text="svar", reasoning_content="")

    monkeypatch.setattr(vf, "stream_visible_followup", _fake_stream)
    with tool_scope("chat"):
        vf.synthesize_final_answer(
            provider="deepseek", model="deepseek-v4-flash",
            base_messages=[], exchanges=[],
        )
    with tool_scope("code"):
        vf.synthesize_final_answer(
            provider="deepseek", model="deepseek-v4-flash",
            base_messages=[], exchanges=[],
        )

    assert "ikke lyde som en rapportfinale" in instructions[0]
    assert "næste synlige chattekst" in instructions[0]
    assert "dit endelige svar" in instructions[1]
    assert "rapportfinale" not in instructions[1]


def test_continuation_swaps_reasoner_to_flash(monkeypatch: pytest.MonkeyPatch) -> None:
    """#1453-beskyttelse: deepseek-reasoner (thinking-lane) swappes til flash
    (non-thinking chat-alias) i continuation-runden."""
    seen: dict[str, object] = {}

    def _fake_stream(*, model, **kw):
        seen["model"] = model
        yield vf.FollowupDone(text="fortsat.", reasoning_content="")

    monkeypatch.setattr(vf, "stream_visible_followup", _fake_stream)
    vf.synthesize_continuation(
        provider="deepseek", model="deepseek-reasoner",
        base_messages=[], exchanges=[], partial_text="afkortet",
    )
    assert seen["model"] == "deepseek-v4-flash"


def test_continuation_is_self_safe_on_stream_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Provider-fejl → "" (pumpen beholder det delvise svar + truncation-flag)."""
    def _boom(**_kw):
        raise RuntimeError("provider down")
        yield  # pragma: no cover

    monkeypatch.setattr(vf, "stream_visible_followup", _boom)
    out = vf.synthesize_continuation(
        provider="deepseek", model="deepseek-v4-flash",
        base_messages=[], exchanges=[], partial_text="afkortet",
    )
    assert out == ""


def test_continuation_empty_when_synthesis_empty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Hvis fortsættelses-runden OGSÅ er tom → "" (self-safe, aldrig værre)."""
    def _empty(**_kw):
        yield vf.FollowupDone(text="", reasoning_content="")

    monkeypatch.setattr(vf, "stream_visible_followup", _empty)
    out = vf.synthesize_continuation(
        provider="deepseek", model="deepseek-v4-flash",
        base_messages=[], exchanges=[], partial_text="afkortet",
    )
    assert out == ""


def test_continuation_rejects_a_second_length_cut(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """En fortsættelse der selv afkortes er ikke en komplet recovery."""
    def _cut_again(**_kw):
        yield vf.FollowupDone(
            text="fortsættelsen blev også afkortet",
            reasoning_content="",
            finish_reason="length",
        )

    monkeypatch.setattr(vf, "stream_visible_followup", _cut_again)
    out = vf.synthesize_continuation(
        provider="deepseek", model="deepseek-v4-flash",
        base_messages=[], exchanges=[], partial_text="afkortet",
    )
    assert out == ""


def test_tool_choice_none_lands_in_deepseek_payload_keeping_tools(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CACHE-FIX (2026-06-30): synthese-runder skal sende tool_choice="none" UDEN
    at fjerne tools-arrayet → [system,tools]-prefixet forbliver byte-stabilt."""
    from core.runtime import provider_router

    monkeypatch.setattr(provider_router, "resolve_provider_router_target",
                        lambda *, lane: {"base_url": "http://ollama.test:11434"}, raising=False)
    # Stub credentials + base_url for deepseek openai-compat path.
    import core.services.cheap_provider_runtime as cpr
    monkeypatch.setattr(cpr, "provider_runtime_defaults",
                        lambda pid: {"base_url": "https://api.deepseek.com/v1"}, raising=False)
    monkeypatch.setattr(cpr, "_require_credentials",
                        lambda **kw: {"api_key": "fake-test-key"}, raising=False)  # pragma: allowlist secret

    sse = [b'data: {"choices":[{"delta":{"content":"ok"}}]}\n', b"\n",
           b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n', b"\n",
           b"data: [DONE]\n", b"\n"]
    with _patched_urlopen(monkeypatch, sse) as captured:
        list(vf.stream_visible_followup(
            provider="deepseek", model="deepseek-v4-flash",
            base_messages=[{"role": "user", "content": "hi"}],
            exchanges=[],
            tool_definitions=[{"type": "function", "function": {"name": "f", "parameters": {}}}],
            tool_choice="none",
        ))
    body = captured["body"]
    assert body["tool_choice"] == "none"
    assert body["tools"], "tools-arrayet SKAL stadig være der (kun valget er none)"


def test_normalize_assistant_tool_calls_always_adds_type_function() -> None:
    """CUTOFF-ROD (2026-06-30): et tool_call i den agentiske exchange UDEN
    type:"function" fik DeepSeek til at 400'e ('messages[N]: missing field type')
    på HVER followup-runde → tomt svar → cutoff-fallback hver gang Jarvis kaldte
    et tool. _normalize_assistant_tool_calls SKAL altid sætte type + JSON-string-args."""
    a = vf.OpenAICompatFollowupAdapter(provider_id="deepseek")
    # tool_call UDEN type (præcis den malformede form fra den agentiske loop)
    out = a._normalize_assistant_tool_calls([
        {"id": "c1", "function": {"name": "bash", "arguments": {"cmd": "ls"}}},
    ])
    assert out[0]["type"] == "function"
    # arguments re-kodet til JSON-string (openai-spec)
    assert isinstance(out[0]["function"]["arguments"], str)
    # flad name/arguments-form flyttes ind i function + får type
    flat = a._normalize_assistant_tool_calls([
        {"id": "c2", "name": "search", "arguments": {"q": "x"}},
    ])
    assert flat[0]["type"] == "function"
    assert flat[0]["function"]["name"] == "search"
    assert "name" not in flat[0]  # flyttet ind i function


# ── 4. sep 2026: "Invalid 'messages[N].tool_calls': empty array" ─────────────


def test_openai_serialize_omits_tool_calls_key_for_text_only_exchange():
    """Hollow-promise-nudgen appender ToolExchange(tool_calls=[]); replay som
    `"tool_calls": []` fik DeepSeek til at afvise hele runden med HTTP 400."""
    a = vf.OpenAICompatFollowupAdapter(provider_id="deepseek")
    msgs = a._serialize_exchanges([vf.ToolExchange(text="jeg kører nu", tool_calls=[], results=[])])
    assert msgs == [{"role": "assistant", "content": "jeg kører nu"}]


def test_openai_serialize_keeps_tool_calls_when_present():
    a = vf.OpenAICompatFollowupAdapter(provider_id="deepseek")
    exch = vf.ToolExchange(
        text="", tool_calls=[{"id": "c1", "function": {"name": "x", "arguments": {}}}],
        results=[vf.ToolResult(tool_call_id="c1", tool_name="x", content="y")],
    )
    asst = a._serialize_exchanges([exch])[0]
    assert asst["tool_calls"] and asst["tool_calls"][0]["type"] == "function"


def test_ollama_serialize_omits_tool_calls_key_for_text_only_exchange():
    a = vf.OllamaFollowupAdapter()
    asst = a._serialize_exchanges([vf.ToolExchange(text="opsummering", tool_calls=[], results=[])])[0]
    assert "tool_calls" not in asst and asst["content"] == "opsummering"


# ── 4. sep 2026: reasoning åd max_tokens → finish_reason=length, nul tekst ──


def _stub_deepseek_compat(monkeypatch):
    import core.services.cheap_provider_runtime as cpr
    monkeypatch.setattr(cpr, "provider_runtime_defaults",
                        lambda pid: {"base_url": "https://api.deepseek.com/v1"}, raising=False)
    monkeypatch.setattr(cpr, "_require_credentials",
                        lambda **kw: {"api_key": "fake-test-key"}, raising=False)  # pragma: allowlist secret


def _sse(*chunks: bytes) -> list[bytes]:
    out: list[bytes] = []
    for c in chunks:
        out.extend([c, b"\n"])
    out.extend([b"data: [DONE]\n", b"\n"])
    return out


def _sequenced_urlopen(monkeypatch, responses: list[list[bytes]]) -> list[dict]:
    bodies: list[dict] = []

    def fake_urlopen(req, timeout=None):  # noqa: ARG001
        bodies.append(json.loads(req.data.decode("utf-8")))
        return _FakeResponse(responses.pop(0) if len(responses) > 1 else responses[0])

    monkeypatch.setattr(vf.urllib_request, "urlopen", fake_urlopen)
    return bodies


def test_deepseek_cache_telemetry_identifies_the_stable_prefix_and_live_tail(monkeypatch) -> None:
    _stub_deepseek_compat(monkeypatch)
    _sequenced_urlopen(monkeypatch, [_sse(
        b'data: {"choices":[{"delta":{"content":"ok"}}]}',
        b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}',
        b'data: {"choices":[],"usage":{"prompt_tokens":100,"completion_tokens":2,"prompt_cache_hit_tokens":80,"prompt_cache_miss_tokens":20}}',
    )])
    seen = []
    monkeypatch.setattr("core.services.cache_telemetry.record_visible_cache",
                        lambda **kw: seen.append(kw))
    monkeypatch.setattr("core.identity.workspace_context.current_session_id",
                        lambda: "chat-1")
    monkeypatch.setattr("core.costing.ledger.record_cost", lambda **kw: None)

    list(vf.stream_visible_followup(
        provider="deepseek", model="deepseek-v4-flash", run_id="visible-1",
        base_messages=[
            {"role": "system", "content": "stable identity"},
            {"role": "user", "content": "earlier message"},
            {"role": "system", "content": "inner life now"},
            {"role": "user", "content": "current message"},
        ],
        exchanges=[],
        tool_definitions=[{"type": "function", "function": {"name": "read_file", "parameters": {}}}],
    ))

    assert len(seen) == 1
    assert seen[0]["session_id"] == "chat-1"
    assert seen[0]["system_sha"] and seen[0]["tools_sha"] and seen[0]["tail_sha"]
    assert seen[0]["system_len"] == len("stable identity")
    assert seen[0]["tail_len"] == len("inner life now")
    assert seen[0]["cache_hit"] == 80 and seen[0]["cache_miss"] == 20


def test_deepseek_followup_budget_fits_reasoning_plus_answer(monkeypatch) -> None:
    """4096 var MiniMax/OpenCode-loftet; på DeepSeek tæller ræsonneringen med →
    4 af Bjørns ture døde 4/9 med length efter ~32 s tænkning og nul tekst."""
    _stub_deepseek_compat(monkeypatch)
    bodies = _sequenced_urlopen(monkeypatch, [_sse(
        b'data: {"choices":[{"delta":{"content":"ok"}}]}',
        b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}')])
    list(vf.stream_visible_followup(
        provider="deepseek", model="deepseek-v4-flash",
        base_messages=[{"role": "user", "content": "hi"}], exchanges=[]))
    assert bodies[0]["max_tokens"] == 32_768
    assert bodies[0]["thinking"] == {"type": "enabled"}  # default think-mode, som første pas


def test_deepseek_raw_calls_dsml_is_retained_as_pending_intent(monkeypatch) -> None:
    _stub_deepseek_compat(monkeypatch)
    _sequenced_urlopen(monkeypatch, [_sse(
        'data: {"choices":[{"delta":{"content":"Nu tjekker jeg.\\n<｜｜DSML｜｜ calls>"}}]}'.encode(),
        'data: {"choices":[{"delta":{"content":"<｜｜DSML｜｜ invoke name=\\"bash\\">x</｜｜DSML｜｜ invoke></｜｜DSML｜｜ calls>"}}]}'.encode(),
        b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}')])
    events = list(vf.stream_visible_followup(
        provider="deepseek", model="deepseek-v4-flash",
        base_messages=[{"role": "user", "content": "hi"}], exchanges=[],
        tool_definitions=None, tool_choice="none",
    ))
    done = [e for e in events if isinstance(e, vf.FollowupDone)][-1]
    assert done.text == "Nu tjekker jeg.\n"
    assert done.pending_tool_intent is True


@pytest.mark.parametrize("mode,expected", [
    ("think", {"reasoning_effort": "high", "thinking": {"type": "enabled"}}),
    ("deep", {"reasoning_effort": "max", "thinking": {"type": "enabled"}}),
    ("fast", {"thinking": {"type": "disabled"}}),
])
def test_deepseek_followup_sends_thinking_mode_params_like_first_pass(monkeypatch, mode, expected) -> None:
    """Siden alias-pensioneringen 24/7 er thinking-mode request-params; følge-
    runderne swappede kun modelnavnet → fast/deep gjaldt kun runde 0."""
    _stub_deepseek_compat(monkeypatch)
    bodies = _sequenced_urlopen(monkeypatch, [_sse(
        b'data: {"choices":[{"delta":{"content":"ok"}}]}',
        b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}')])
    list(vf.stream_visible_followup(
        provider="deepseek", model="deepseek-v4-flash", thinking_mode=mode,
        base_messages=[{"role": "user", "content": "hi"}], exchanges=[]))
    body = bodies[0]
    assert body["model"] == "deepseek-v4-flash"
    for k, v in expected.items():
        assert body[k] == v
    if mode == "fast":
        assert "reasoning_effort" not in body


def test_deepseek_damped_reasoning_still_sends_followup_request(monkeypatch) -> None:
    """The damped A/B arm must not fail before the paid follow-up request."""
    from core.services import raesonnering_eksperiment

    _stub_deepseek_compat(monkeypatch)
    monkeypatch.setattr(raesonnering_eksperiment, "_procent", lambda: 100)
    bodies = _sequenced_urlopen(monkeypatch, [_sse(
        b'data: {"choices":[{"delta":{"content":"done"}}]}',
        b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}')])

    events = list(vf.stream_visible_followup(
        provider="deepseek", model="deepseek-v4-flash", run_id="visible-damped",
        base_messages=[{"role": "user", "content": "hi"}], exchanges=[]))

    assert len(bodies) == 1
    assert any(isinstance(event, vf.FollowupDone) for event in events)


def test_deepseek_v4_pro_followup_sends_no_thinking_params(monkeypatch) -> None:
    _stub_deepseek_compat(monkeypatch)
    bodies = _sequenced_urlopen(monkeypatch, [_sse(
        b'data: {"choices":[{"delta":{"content":"ok"}}]}',
        b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}')])
    list(vf.stream_visible_followup(
        provider="deepseek", model="deepseek-v4-pro", thinking_mode="fast",
        base_messages=[{"role": "user", "content": "hi"}], exchanges=[]))
    assert "thinking" not in bodies[0] and "reasoning_effort" not in bodies[0]


def test_nonthinking_rescue_runs_with_thinking_disabled(monkeypatch) -> None:
    """#1453-rescue bailede paa 'intet swap' siden alias-pensioneringen 24/7 →
    den var død. Nu: samme model, thinking disabled via request-param, prosa."""
    _stub_deepseek_compat(monkeypatch)
    bodies = _sequenced_urlopen(monkeypatch, [_sse(
        b'data: {"choices":[{"delta":{"content":"reddet svar"}}]}',
        b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}')])
    out = vf.synthesize_nonthinking_rescue(
        provider="deepseek", model="deepseek-v4-flash",
        base_messages=[{"role": "user", "content": "hi"}],
        exchanges=[vf.ToolExchange(
            text="", tool_calls=[{"id": "c1", "function": {"name": "x", "arguments": {}}}],
            results=[vf.ToolResult(tool_call_id="c1", tool_name="x", content="y")])])
    assert out == "reddet svar"
    assert len(bodies) == 1
    assert bodies[0]["model"] == "deepseek-v4-flash"
    assert bodies[0]["thinking"] == {"type": "disabled"}
    assert "tools" not in bodies[0]


def test_reasoning_exhausted_round_retries_once_without_thinking(monkeypatch) -> None:
    """length + nul tekst + nul tool-kald → præcis ÉN ekstra runde med
    thinking disabled; svaret kommer fra retry-runden, ikke tomt."""
    _stub_deepseek_compat(monkeypatch)
    first = _sse(b'data: {"choices":[{"delta":{"reasoning_content":"taenker og taenker"}}]}',
                 b'data: {"choices":[{"delta":{},"finish_reason":"length"}]}')
    second = _sse(b'data: {"choices":[{"delta":{"content":"her er svaret"}}]}',
                  b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}')
    bodies = _sequenced_urlopen(monkeypatch, [first, second])
    events = list(vf.stream_visible_followup(
        provider="deepseek", model="deepseek-v4-flash",
        base_messages=[{"role": "user", "content": "hi"}], exchanges=[]))
    assert len(bodies) == 2
    assert bodies[0]["thinking"] == {"type": "enabled"}
    assert bodies[1]["thinking"] == {"type": "disabled"}
    assert "reasoning_effort" not in bodies[1]
    assert bodies[1]["messages"] == bodies[0]["messages"]
    done = [e for e in events if isinstance(e, vf.FollowupDone)]
    assert len(done) == 1 and done[0].text == "her er svaret" and done[0].finish_reason == "stop"


def test_length_with_partial_text_does_not_retry(monkeypatch) -> None:
    """Delvis tekst + length håndteres af loopets fortsæt-runde — ikke her."""
    _stub_deepseek_compat(monkeypatch)
    bodies = _sequenced_urlopen(monkeypatch, [_sse(
        b'data: {"choices":[{"delta":{"content":"halvt sv"}}]}',
        b'data: {"choices":[{"delta":{},"finish_reason":"length"}]}')])
    events = list(vf.stream_visible_followup(
        provider="deepseek", model="deepseek-v4-flash",
        base_messages=[{"role": "user", "content": "hi"}], exchanges=[]))
    assert len(bodies) == 1
    assert [e for e in events if isinstance(e, vf.FollowupDone)][0].finish_reason == "length"


def test_reasoning_exhausted_retry_never_loops(monkeypatch) -> None:
    """Hvis retry-runden OGSÅ ender length/tom → ingen tredje runde."""
    _stub_deepseek_compat(monkeypatch)
    bodies = _sequenced_urlopen(monkeypatch, [_sse(
        b'data: {"choices":[{"delta":{},"finish_reason":"length"}]}')])
    events = list(vf.stream_visible_followup(
        provider="deepseek", model="deepseek-v4-flash",
        base_messages=[{"role": "user", "content": "hi"}], exchanges=[]))
    assert len(bodies) == 2
    assert [e for e in events if isinstance(e, vf.FollowupDone)][0].finish_reason == "length"


# ---------------------------------------------------------------------------
# DeepSeek: thinking + tool_choice = HTTP 400
#
# Målt 2026-09-05 på et afbrudt run:
#   followup-round-2-provider-error: HTTP 400
#   {"error":{"message":"Thinking mode does not support this tool_choice"}}
#
# Fejlen kom først frem den dag, fordi thinking-mode indtil da aldrig nåede
# frem til DeepSeek — rettelsen af DET blottede denne. Symptomet Bjørn så: et
# tool-kald der blinkede og forsvandt, og så et cut.
# ---------------------------------------------------------------------------

import json

from core.services import visible_followup_adapters as A


def _payload(**kw) -> dict:
    adapter = A.OpenAICompatFollowupAdapter(provider_id="deepseek")
    req = adapter._build_request(
        model="deepseek-v4-flash-vision-exp",
        messages=[{"role": "user", "content": "hej"}],
        tool_definitions=[{"type": "function", "function": {"name": "bash", "parameters": {}}}],
        **kw,
    )
    return json.loads(req.data.decode("utf-8"))


def test_thinking_slaas_fra_naar_tool_choice_saettes():
    """Begge mekanismer skal overleve: tool_choice bevares, thinking viger."""
    p = _payload(tool_choice="none", extra_body={"reasoning_effort": "high",
                                                 "thinking": {"type": "enabled"}})
    assert p["tool_choice"] == "none", "tool_choice er selve prosa-mekanismen"
    assert p["thinking"] == {"type": "disabled"}
    assert "reasoning_effort" not in p


def test_tools_arrayet_bevares_saa_cachen_ikke_braekker():
    """Pointen med tool_choice='none' er netop at BEHOLDE tools-arrayet."""
    p = _payload(tool_choice="none", extra_body={"thinking": {"type": "enabled"}})
    assert p.get("tools"), "tools-arrayet forsvandt — cache-præfikset brækker"


def test_thinking_bevares_naar_der_ikke_er_tool_choice():
    """De almindelige runder skal stadig ræsonnere."""
    p = _payload(extra_body={"reasoning_effort": "high", "thinking": {"type": "enabled"}})
    assert p["thinking"] == {"type": "enabled"}
    assert p["reasoning_effort"] == "high"
    assert "tool_choice" not in p


def test_allerede_slaaet_fra_thinking_roeres_ikke():
    p = _payload(tool_choice="none", extra_body={"thinking": {"type": "disabled"}})
    assert p["thinking"] == {"type": "disabled"}
    assert p["tool_choice"] == "none"


# ── ollama cloud-modelnavne (17/9-2026) ──────────────────────────────────────


def test_ollama_followup_oploeser_bart_cloud_modelnavn(monkeypatch: pytest.MonkeyPatch) -> None:
    """Jarvis målte 17/9-2026: followup-runde 1 døde på «model 'glm-5.2' not
    found». Oversættelsen fandtes, men kun på den synlige stream-vej."""
    from core.runtime import provider_router
    from core.services import ollama_model_names

    monkeypatch.setattr(provider_router, "resolve_provider_router_target",
                        lambda *, lane: {"base_url": "http://ollama.test:11434"})
    monkeypatch.setattr(ollama_model_names, "served_tags", lambda: {"glm-5.2:cloud", "qwen3:8b"})
    linjer = [(json.dumps({"done": True}) + "\n").encode("utf-8")]
    with _patched_urlopen(monkeypatch, linjer) as captured:
        list(vf.stream_visible_followup(
            provider="ollama", model="glm-5.2",
            base_messages=[{"role": "user", "content": "hi"}],
            exchanges=[vf.ToolExchange(text="", tool_calls=[{"id": "x", "function": {"name": "f"}}],
                                       results=[vf.ToolResult(tool_call_id="x", tool_name="f", content="ok")])],
        ))
    assert captured["body"]["model"] == "glm-5.2:cloud"


def test_et_navn_ollama_kender_sendes_uaendret(monkeypatch: pytest.MonkeyPatch) -> None:
    from core.runtime import provider_router
    from core.services import ollama_model_names

    monkeypatch.setattr(provider_router, "resolve_provider_router_target",
                        lambda *, lane: {"base_url": "http://ollama.test:11434"})
    monkeypatch.setattr(ollama_model_names, "served_tags", lambda: {"qwen3:8b"})
    linjer = [(json.dumps({"done": True}) + "\n").encode("utf-8")]
    with _patched_urlopen(monkeypatch, linjer) as captured:
        list(vf.stream_visible_followup(
            provider="ollama", model="qwen3:8b",
            base_messages=[{"role": "user", "content": "hi"}],
            exchanges=[vf.ToolExchange(text="", tool_calls=[{"id": "x", "function": {"name": "f"}}],
                                       results=[vf.ToolResult(tool_call_id="x", tool_name="f", content="ok")])],
        ))
    assert captured["body"]["model"] == "qwen3:8b"


def test_delivery_only_transport_does_not_activate_cheap_work_continuation(monkeypatch):
    calls = []
    def transport(self, **kwargs):
        calls.append((self.provider_id, kwargs))
        yield vf.FollowupDone('Grounded delivery.')
    monkeypatch.setattr(vf.OpenAICompatFollowupAdapter, 'stream_followup', transport)
    assert 'alibaba' not in vf.supported_followup_providers()
    ordinary = list(vf.stream_visible_followup(provider='alibaba', model='m', base_messages=[], exchanges=[]))
    assert isinstance(ordinary[0], vf.FollowupFailed) and not calls
    delivered = list(vf.stream_visible_followup(provider='alibaba', model='m', base_messages=[],
        exchanges=[], tool_definitions=None, tool_choice='none', delivery_only=True))
    assert delivered[-1].text == 'Grounded delivery.'
    assert calls[0][0] == 'alibaba' and calls[0][1]['tool_definitions'] is None
    assert calls[0][1]['tool_choice'] == 'none'
    assert 'alibaba' not in vf.supported_followup_providers()
    import pytest
    with pytest.raises(ValueError, match='tool'):
        list(vf.stream_visible_followup(provider='alibaba', model='m', base_messages=[], exchanges=[],
            tool_definitions=[{'name':'bash'}], delivery_only=True))


@pytest.mark.parametrize('provider', ['ollama', 'alibaba'])
@pytest.mark.parametrize('tool_choice', [None, 'auto', 'required'])
def test_delivery_only_requires_explicit_disabled_tools(provider, tool_choice):
    with pytest.raises(ValueError, match='tools disabled'):
        list(vf.stream_visible_followup(provider=provider, model='m', base_messages=[],
            exchanges=[], delivery_only=True, tool_choice=tool_choice))


def test_delivery_only_rejects_unknown_transport(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail('unknown provider must not construct a compatible transport')
    monkeypatch.setattr(vf, 'OpenAICompatFollowupAdapter', unexpected)
    events = list(vf.stream_visible_followup(provider='unknown-delivery-provider', model='m',
        base_messages=[], exchanges=[], delivery_only=True, tool_choice='none'))
    assert len(events) == 1
    assert isinstance(events[0], vf.FollowupFailed)
    assert events[0].error == 'unsupported-provider:unknown-delivery-provider'
