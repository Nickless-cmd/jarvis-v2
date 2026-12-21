"""Udgående DeepSeek Anthropic Messages-adapter (``/v1/messages``) med native reasoning replay.

Transport-, streaming- og followup-lag oven på :mod:`core.services.deepseek_messages_wire`.
Arver DSH's DeepSeek-konfiguration direkte (``x-api-key``, ``DEEPSEEK_API_KEY``,
``DEEPSEEK_BASE_URL``, ``thinking`` + ``output_config.effort``) og bevarer Jarvis'
``provider_adapter``, budget-ledger (``core.costing.ledger.record_cost``) og
kørselsidentitet (``core.services.inference_identity.current_identity``).
"""
from __future__ import annotations

import json
import logging
from typing import Any, Iterable, Iterator, Mapping, Sequence

import httpx

from core.services.cheap_provider_runtime_adapters import CheapProviderError
from core.services.deepseek_messages_wire import (  # noqa: F401 — offentlig facade
    DEFAULT_ANTHROPIC_VERSION,
    DEFAULT_API_KEY_ENV,
    DEFAULT_BASE_URL,
    DEFAULT_BASE_URL_ENV,
    DEFAULT_MODEL,
    DEFAULT_PROVIDER_ID,
    DEFAULT_RUNTIME_KEY_NAME,
    DEFAULT_TIMEOUT_SECONDS,
    DEFAULT_USER_AGENT,
    ComposedMessagesRequest,
    DeepSeekMessagesConfig,
    MessagesResponse,
    MessagesUsage,
    MessagesValidationError,
    _compute_messages_cost_usd,
    _parse_tool_arguments,
    _parse_usage,
    _tool_use_to_jarvis_tool_call,
    build_headers,
    build_replay_assistant_message,
    build_thinking_params,
    compose_messages_request,
    map_stop_reason_to_finish_reason,
    normalize_tools_for_messages,
    parse_messages_response,
    redact_headers,
    resolve_api_key,
    resolve_messages_url,
    serialize_messages_for_api,
    verify_toolbox_schema_parity,
)
from core.services.harness_profile import HarnessProfile
from core.services.reasoning_continuity import LEGACY_TRANSLATED_KEY, PROVENANCE_KEY
from core.services.stream_failure_kind import FailureKind, classify_failure
from core.services.visible_followup_events import (
    FollowupDelta,
    FollowupDone,
    FollowupEvent,
    FollowupFailed,
    FollowupReasoningDelta,
    FollowupToolCalls,
    ToolExchange,
)

_log = logging.getLogger(__name__)


def _record_messages_cost(
    *,
    lane: str,
    provider: str,
    model: str,
    usage: MessagesUsage,
    cost_usd: float,
    run_id: str = "",
    purpose: str = "deepseek_messages",
) -> None:
    """Bogfør kald i Jarvis' budget-ledger med bevaret kørselsidentitet."""
    if not (usage.total_input_tokens or usage.output_tokens):
        return
    try:
        from core.costing.ledger import record_cost
        from core.services.inference_identity import current_identity, new_attempt_id

        ident = current_identity()
        record_cost(
            lane=lane,
            provider=provider,
            model=model,
            input_tokens=usage.total_input_tokens,
            output_tokens=usage.output_tokens,
            cache_hit_tokens=usage.cache_read_input_tokens,
            cache_miss_tokens=usage.input_tokens + usage.cache_creation_input_tokens,
            reasoning_tokens=usage.thinking_tokens,
            cost_usd=cost_usd,
            run_id=str(run_id or ""),
            attempt_id=str(ident.get("attempt_id") or "") or new_attempt_id(),
            producer=str(ident.get("producer") or "") or "visible_run",
            purpose=purpose,
        )
    except Exception as exc:
        _log.debug("deepseek_messages: omkostning ikke bogført: %s", exc)


def _raise_for_http_error(
    provider: str,
    status_code: int,
    body_text: str,
    headers: Mapping[str, str],
) -> None:
    if status_code == 401:
        raise CheapProviderError(
            provider=provider,
            code="auth-failed",
            message=f"{provider} API key rejected (HTTP 401)",
            status_code=401,
        )
    if status_code == 429:
        retry_after = int(headers.get("retry-after", "60") or "60")
        raise CheapProviderError(
            provider=provider,
            code="rate-limited",
            message=f"{provider} rate limited (HTTP 429)",
            retry_after_seconds=retry_after,
            status_code=429,
        )
    raise CheapProviderError(
        provider=provider,
        code="provider-error",
        message=f"HTTP {status_code}: {body_text[:500]}",
        status_code=status_code,
    )


def send_messages_request(
    *,
    messages: Iterable[Mapping[str, Any]],
    model: str = DEFAULT_MODEL,
    provider: str = DEFAULT_PROVIDER_ID,
    base_url: str | None = None,
    api_key: str | None = None,
    api_key_env: str = DEFAULT_API_KEY_ENV,
    tools: Sequence[Mapping[str, Any]] | None = None,
    tool_choice: str | Mapping[str, Any] | None = None,
    thinking_mode: str = "think",
    reasoning_effort: str | None = None,
    max_tokens: int | None = None,
    temperature: float | None = None,
    top_p: float | None = None,
    stop_sequences: Sequence[str] | None = None,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    source_profile: HarnessProfile | None = None,
    strict_capabilities: bool = False,
    record_budget: bool = True,
    lane: str = "visible",
    run_id: str = "",
) -> MessagesResponse:
    """Send én ikke-streamet DeepSeek Messages-forespørgsel og returnér det målte svar."""
    from core.services.visible_model_fence_seam import (
        assert_request_allowed,
        filter_returned_tools,
    )
    if tools:
        tools = filter_returned_tools([dict(t) for t in tools])
    else:
        assert_request_allowed()
    composed = compose_messages_request(
        messages=messages,
        model=model,
        provider=provider,
        base_url=base_url,
        api_key=api_key,
        api_key_env=api_key_env,
        tools=tools,
        tool_choice=tool_choice,
        thinking_mode=thinking_mode,
        reasoning_effort=reasoning_effort,
        max_tokens=max_tokens,
        temperature=temperature,
        top_p=top_p,
        stop_sequences=stop_sequences,
        stream=False,
        source_profile=source_profile,
        strict_capabilities=strict_capabilities,
    )
    assert_request_allowed()
    resp = httpx.post(
        composed.url,
        headers=composed.headers,
        json=composed.payload,
        timeout=httpx.Timeout(connect=15.0, read=timeout_seconds, write=15.0, pool=15.0),
    )
    if resp.status_code >= 400:
        _raise_for_http_error(provider, resp.status_code, resp.text, resp.headers)

    parsed = parse_messages_response(
        resp.json(),
        provider=provider,
        http_status=resp.status_code,
    )
    if record_budget:
        _record_messages_cost(
            lane=lane,
            provider=provider,
            model=parsed.model or model,
            usage=parsed.usage,
            cost_usd=parsed.cost_usd,
            run_id=run_id,
        )
    return parsed


def iter_messages_stream_events(
    *,
    messages: Iterable[Mapping[str, Any]],
    model: str = DEFAULT_MODEL,
    provider: str = DEFAULT_PROVIDER_ID,
    base_url: str | None = None,
    api_key: str | None = None,
    api_key_env: str = DEFAULT_API_KEY_ENV,
    tools: Sequence[Mapping[str, Any]] | None = None,
    tool_choice: str | Mapping[str, Any] | None = None,
    thinking_mode: str = "think",
    reasoning_effort: str | None = None,
    max_tokens: int | None = None,
    temperature: float | None = None,
    top_p: float | None = None,
    stop_sequences: Sequence[str] | None = None,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    source_profile: HarnessProfile | None = None,
    strict_capabilities: bool = False,
    record_budget: bool = True,
    lane: str = "visible",
    run_id: str = "",
) -> Iterator[dict[str, Any]]:
    """Stream en DeepSeek ``/v1/messages`` SSE-forespørgsel til normaliserede events."""
    from core.services.visible_model_fence_seam import (
        assert_request_allowed,
        filter_returned_tools,
    )
    if tools:
        tools = filter_returned_tools([dict(t) for t in tools])
    else:
        assert_request_allowed()
    composed = compose_messages_request(
        messages=messages,
        model=model,
        provider=provider,
        base_url=base_url,
        api_key=api_key,
        api_key_env=api_key_env,
        tools=tools,
        tool_choice=tool_choice,
        thinking_mode=thinking_mode,
        reasoning_effort=reasoning_effort,
        max_tokens=max_tokens,
        temperature=temperature,
        top_p=top_p,
        stop_sequences=stop_sequences,
        stream=True,
        source_profile=source_profile,
        strict_capabilities=strict_capabilities,
    )

    blocks_by_index: dict[int, dict[str, Any]] = {}
    text_parts: list[str] = []
    reasoning_parts: list[str] = []
    stop_reason = ""
    observed_model = str(model or DEFAULT_MODEL)
    raw_usage: dict[str, Any] = {}

    assert_request_allowed()
    with httpx.stream(
        "POST",
        composed.url,
        headers=composed.headers,
        json=composed.payload,
        timeout=httpx.Timeout(connect=15.0, read=timeout_seconds, write=15.0, pool=15.0),
    ) as response:
        if response.status_code >= 400:
            body = b""
            for chunk in response.iter_bytes():
                body += chunk
                if len(body) > 2000:
                    break
            _raise_for_http_error(
                provider,
                response.status_code,
                body.decode("utf-8", errors="replace"),
                response.headers,
            )

        for line in response.iter_lines():
            line = (line or "").strip()
            if not line or not line.startswith("data: "):
                continue
            data_str = line[6:].strip()
            if not data_str or data_str == "[DONE]":
                continue
            try:
                event = json.loads(data_str)
            except json.JSONDecodeError:  # keepalive/malformet SSE-linje springes over
                _log.debug("deepseek_messages: ignorerede ugyldig SSE-JSON-linje")
                continue
            ev_type = str(event.get("type") or "")
            if ev_type == "message_start":
                msg_obj = event.get("message") or {}
                if isinstance(msg_obj, Mapping):
                    m_name = str(msg_obj.get("model") or "").strip()
                    if m_name:
                        observed_model = m_name
                    u_start = msg_obj.get("usage")
                    if isinstance(u_start, Mapping):
                        raw_usage.update(dict(u_start))
            elif ev_type == "content_block_start":
                idx = int(event.get("index") or 0)
                cb = dict(event.get("content_block") or {})
                if cb.get("type") == "tool_use":
                    cb["_input_json"] = ""
                blocks_by_index[idx] = cb
            elif ev_type == "content_block_delta":
                idx = int(event.get("index") or 0)
                delta = event.get("delta") or {}
                if not isinstance(delta, Mapping):
                    continue
                slot = blocks_by_index.setdefault(idx, {})
                dtype = str(delta.get("type") or "")
                if dtype == "thinking_delta":
                    chunk = str(delta.get("thinking") or "")
                    if chunk:
                        slot["thinking"] = str(slot.get("thinking") or "") + chunk
                        reasoning_parts.append(chunk)
                        yield {"kind": "reasoning_delta", "text": chunk}
                elif dtype == "signature_delta":
                    sig_chunk = str(delta.get("signature") or "")
                    if sig_chunk:
                        slot["signature"] = str(slot.get("signature") or "") + sig_chunk
                elif dtype == "text_delta":
                    chunk = str(delta.get("text") or "")
                    if chunk:
                        slot["text"] = str(slot.get("text") or "") + chunk
                        text_parts.append(chunk)
                        yield {"kind": "delta", "text": chunk}
                elif dtype == "input_json_delta":
                    pjson = str(delta.get("partial_json") or "")
                    if pjson:
                        slot["_input_json"] = str(slot.get("_input_json") or "") + pjson
            elif ev_type == "message_delta":
                delta = event.get("delta") or {}
                if isinstance(delta, Mapping):
                    sr = str(delta.get("stop_reason") or "").strip()
                    if sr:
                        stop_reason = sr
                u_end = event.get("usage")
                if isinstance(u_end, Mapping):
                    raw_usage.update(dict(u_end))
            elif ev_type == "error":
                err_obj = event.get("error") or {}
                err_msg = (
                    str(err_obj.get("message") or err_obj)
                    if isinstance(err_obj, Mapping)
                    else str(err_obj)
                )
                raise CheapProviderError(
                    provider=provider,
                    code="provider-error",
                    message=f"Messages stream error: {err_msg}",
                )

    content_blocks: list[dict[str, Any]] = []
    thinking_blocks: list[dict[str, Any]] = []
    thinking_sig = ""
    emitted_tool_calls: list[dict[str, Any]] = []

    for idx in sorted(blocks_by_index):
        blk = dict(blocks_by_index[idx])
        btype = str(blk.get("type") or "")
        if btype == "tool_use":
            raw_json = str(blk.pop("_input_json", "") or "")
            blk["input"] = _parse_tool_arguments(raw_json or blk.get("input"))
            tc = _tool_use_to_jarvis_tool_call(blk)
            emitted_tool_calls.append(tc)
            yield {
                "kind": "tool_call",
                "id": tc["id"],
                "name": tc["function"]["name"],
                "arguments": tc["function"]["arguments"],
            }
        elif btype == "thinking":
            tb: dict[str, Any] = {
                "type": "thinking",
                "thinking": str(blk.get("thinking") or ""),
            }
            sig = str(blk.get("signature") or "").strip()
            if sig:
                tb["signature"] = sig
                if not thinking_sig:
                    thinking_sig = sig
            thinking_blocks.append(tb)
            blk = tb
        content_blocks.append(blk)

    usage = _parse_usage(raw_usage)
    cost_usd = _compute_messages_cost_usd(provider, observed_model, usage)
    if record_budget:
        _record_messages_cost(
            lane=lane,
            provider=provider,
            model=observed_model,
            usage=usage,
            cost_usd=cost_usd,
            run_id=run_id,
        )

    yield {
        "kind": "done",
        "full_text": "".join(text_parts),
        "reasoning_content": "".join(reasoning_parts),
        "reasoning_signature": thinking_sig,
        "thinking_blocks": thinking_blocks,
        "content_blocks": content_blocks,
        "tool_calls": emitted_tool_calls,
        "stop_reason": stop_reason,
        "finish_reason": map_stop_reason_to_finish_reason(stop_reason),
        "input_tokens": usage.total_input_tokens,
        "output_tokens": usage.output_tokens,
        "cache_hit_tokens": usage.cache_read_input_tokens,
        "cache_miss_tokens": usage.input_tokens + usage.cache_creation_input_tokens,
        "reasoning_tokens": usage.thinking_tokens,
        "cost_usd": cost_usd,
        "observed_model": observed_model,
    }


class DeepSeekMessagesFollowupAdapter:
    """``FollowupAdapter`` til DeepSeeks officielle Anthropic Messages-rute (``deepseek-official``)."""

    provider_id: str = DEFAULT_PROVIDER_ID

    def __init__(
        self,
        *,
        provider_id: str = DEFAULT_PROVIDER_ID,
        base_url: str | None = None,
        api_key_env: str = DEFAULT_API_KEY_ENV,
    ) -> None:
        self.provider_id = provider_id
        self.base_url = base_url
        self.api_key_env = api_key_env

    def _serialize_exchanges(self, exchanges: Sequence[ToolExchange]) -> list[dict[str, Any]]:
        """Omsæt ``ToolExchange``-liste til beskeder der bevarer native ``thinking``-blokke."""
        messages: list[dict[str, Any]] = []
        for exch in exchanges:
            if exch.user_message:
                messages.append({"role": "user", "content": exch.user_message})
                if not exch.text and not exch.tool_calls and not exch.results:
                    continue
            blocks: list[dict[str, Any]] = []
            if exch.reasoning_content or exch.reasoning_signature:
                t_block: dict[str, Any] = {
                    "type": "thinking",
                    "thinking": str(exch.reasoning_content or ""),
                }
                if exch.reasoning_signature:
                    t_block["signature"] = str(exch.reasoning_signature)
                blocks.append(t_block)
            if exch.text:
                blocks.append({"type": "text", "text": str(exch.text)})
            for tc in exch.tool_calls or ():
                if not isinstance(tc, Mapping):
                    continue
                fn = tc.get("function") if isinstance(tc.get("function"), Mapping) else {}
                name = str(fn.get("name") or tc.get("name") or "").strip()
                if not name:
                    continue
                blocks.append({
                    "type": "tool_use",
                    "id": str(tc.get("id") or "").strip(),
                    "name": name,
                    "input": _parse_tool_arguments(
                        fn.get("arguments") if "arguments" in fn else tc.get("input")
                    ),
                })
            asst_msg: dict[str, Any] = {
                "role": "assistant",
                "content": blocks or [{"type": "text", "text": ""}],
            }
            if exch.reasoning_translated:
                asst_msg[PROVENANCE_KEY] = "translated"
                asst_msg[LEGACY_TRANSLATED_KEY] = True
            messages.append(asst_msg)

            result_blocks = [
                {
                    "type": "tool_result",
                    "tool_use_id": str(tr.tool_call_id or "").strip(),
                    "content": str(tr.content or ""),
                }
                for tr in (exch.results or ())
            ]
            if result_blocks:
                messages.append({"role": "user", "content": result_blocks})
        return messages

    def stream_followup(
        self,
        *,
        model: str,
        base_messages: list[dict],
        exchanges: list[ToolExchange],
        tool_definitions: list[dict] | None = None,
        round_index: int = 0,
        thinking_mode: str = "think",
        temperature: float | None = None,
        top_p: float | None = None,
        tool_choice: str | None = None,
        run_id: str = "",
        session_id: str = "",
        autonomous: bool = False,
        trailing_messages: list[dict] | None = None,
    ) -> Iterator[FollowupEvent]:
        _fence_sid = str(session_id or "").strip() or None
        del autonomous
        from core.services.visible_model_fence_seam import (
            RoutineFenceDenied,
            assert_request_allowed,
            filter_returned_tools,
        )
        if tool_definitions:
            tool_definitions = filter_returned_tools(
                list(tool_definitions), session_id=_fence_sid,
            )
        else:
            assert_request_allowed(session_id=_fence_sid)
        merged_messages = (
            list(base_messages)
            + self._serialize_exchanges(exchanges)
            + list(trailing_messages or [])
        )
        collected_tool_calls: list[dict[str, Any]] = []
        try:
            for ev in iter_messages_stream_events(
                messages=merged_messages,
                model=model,
                provider=self.provider_id,
                base_url=self.base_url,
                api_key_env=self.api_key_env,
                tools=tool_definitions,
                tool_choice=tool_choice,
                thinking_mode=thinking_mode,
                temperature=temperature,
                top_p=top_p,
                record_budget=True,
                lane="agentic_round",
                run_id=run_id,
            ):
                kind = ev.get("kind")
                if kind == "reasoning_delta":
                    yield FollowupReasoningDelta(delta=str(ev.get("text") or ""))
                elif kind == "delta":
                    yield FollowupDelta(delta=str(ev.get("text") or ""))
                elif kind == "tool_call":
                    collected_tool_calls.append({
                        "id": str(ev.get("id") or ""),
                        "type": "function",
                        "function": {
                            "name": str(ev.get("name") or ""),
                            "arguments": str(ev.get("arguments") or "{}"),
                        },
                    })
                elif kind == "done":
                    if collected_tool_calls:
                        yield FollowupToolCalls(tool_calls=collected_tool_calls)
                    yield FollowupDone(
                        text=str(ev.get("full_text") or ""),
                        reasoning_content=str(ev.get("reasoning_content") or ""),
                        reasoning_signature=str(ev.get("reasoning_signature") or ""),
                        finish_reason=str(ev.get("finish_reason") or ""),
                    )
        except RoutineFenceDenied:
            raise
        except MessagesValidationError as exc:
            yield FollowupFailed(
                round_index=round_index,
                error=str(exc),
                summary=f"followup-round-{round_index + 1}-validation-error: {exc}",
                failure_kind=FailureKind.INVALID_REQUEST,
                http_status=None,
            )
        except CheapProviderError as exc:
            kind = classify_failure(http_status=exc.status_code, exc=exc)
            yield FollowupFailed(
                round_index=round_index,
                error=str(exc.message or exc),
                summary=f"followup-round-{round_index + 1}-{exc.code}: {exc.message}",
                failure_kind=kind,
                http_status=exc.status_code,
            )
        except Exception as exc:
            kind = classify_failure(exc=exc)
            yield FollowupFailed(
                round_index=round_index,
                error=str(exc) or type(exc).__name__,
                summary=f"followup-round-{round_index + 1}-error: {exc}",
                failure_kind=kind,
                http_status=None,
            )
