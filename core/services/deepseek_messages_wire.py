"""Wire-protokol, serialisering og response-parsing til DeepSeek Anthropic Messages (``/v1/messages``).

Udskilt fra ``deepseek_messages_adapter.py`` (én ansvarlighed pr. fil, <1200 linjer):
dette modul er rent (ingen HTTP-kald) og ejer:

- DSH-arvet konfiguration, URL-opløsning (``DEEPSEEK_BASE_URL``), ``x-api-key``-headers
  og ``thinking`` / ``output_config.effort``-mapping.
- Tool-skema-konvertering (``normalize_tools_for_messages``) og paritetskontrol mod
  ``ptc_toolbox`` (``verify_toolbox_schema_parity``).
- Native reasoning replay (``{"type": "thinking", "thinking": ..., "signature"?: ...}``)
  samt lokal validering af ``tool_use``/``tool_result``-parring før afsendelse.
- Request-komposition gennem ``provider_adapter`` (``compose_messages_request``).
- Parsing af non-stream svar (``parse_messages_response``) og replay-beskedbygger
  (``build_replay_assistant_message``).
"""
from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

from core.services import provider_adapter as _pa
from core.services.followup_output_budget import followup_max_tokens
from core.services.harness_profile import HarnessProfile
from core.services.reasoning_continuity import LEGACY_TRANSLATED_KEY, PROVENANCE_KEY

_log = logging.getLogger(__name__)

DEFAULT_PROVIDER_ID = "deepseek-official"
DEFAULT_MODEL = "deepseek-v4-flash"
DEFAULT_BASE_URL = "https://api.deepseek.com/anthropic"
DEFAULT_API_KEY_ENV = "DEEPSEEK_API_KEY"  # pragma: allowlist secret
DEFAULT_BASE_URL_ENV = "DEEPSEEK_BASE_URL"
DEFAULT_RUNTIME_KEY_NAME = "deepseek_api_key"  # pragma: allowlist secret
DEFAULT_ANTHROPIC_VERSION = "2023-06-01"
DEFAULT_USER_AGENT = "jarvis-v2/deepseek-messages"
DEFAULT_TIMEOUT_SECONDS = 60.0

_VALID_EFFORTS = frozenset({"off", "low", "high", "max"})


class MessagesValidationError(ValueError):
    """Lokal valideringsfejl i Messages-beskedlisten før afsendelse."""


@dataclass(frozen=True, slots=True)
class DeepSeekMessagesConfig:
    """Konfiguration arvet fra DSH ``llm-deepseek-api-key`` og ``real-model.patch.yml``."""

    provider: str = DEFAULT_PROVIDER_ID
    model: str = DEFAULT_MODEL
    base_url: str | None = None
    api_key_env: str = DEFAULT_API_KEY_ENV
    runtime_key_name: str = DEFAULT_RUNTIME_KEY_NAME
    anthropic_version: str = DEFAULT_ANTHROPIC_VERSION
    thinking: str = "enabled"
    reasoning_effort: str = "max"
    max_tokens: int | None = None
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS


@dataclass(frozen=True, slots=True)
class MessagesUsage:
    """Normaliseret tokenforbrug fra DeepSeek Anthropic Messages-svaret.

    Målt mod live ``/anthropic/v1/messages``: ``input_tokens`` er de u-cachede
    input-tokens (cache miss), mens ``cache_read_input_tokens`` er cache hit.
    """

    input_tokens: int = 0
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0
    output_tokens: int = 0
    thinking_tokens: int = 0
    service_tier: str = ""

    @property
    def total_input_tokens(self) -> int:
        return (
            self.input_tokens
            + self.cache_read_input_tokens
            + self.cache_creation_input_tokens
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "input_tokens": self.input_tokens,
            "cache_read_input_tokens": self.cache_read_input_tokens,
            "cache_creation_input_tokens": self.cache_creation_input_tokens,
            "total_input_tokens": self.total_input_tokens,
            "output_tokens": self.output_tokens,
            "thinking_tokens": self.thinking_tokens,
            "service_tier": self.service_tier,
        }


@dataclass(frozen=True, slots=True)
class MessagesResponse:
    """Struktureret svar fra et DeepSeek ``/v1/messages``-kald."""

    id: str
    type: str
    role: str
    model: str
    content_blocks: tuple[dict[str, Any], ...]
    thinking_blocks: tuple[dict[str, Any], ...]
    thinking_text: str
    thinking_signature: str
    text: str
    tool_use_blocks: tuple[dict[str, Any], ...]
    tool_calls: tuple[dict[str, Any], ...]
    stop_reason: str
    stop_sequence: str | None
    usage: MessagesUsage
    cost_usd: float = 0.0
    http_status: int = 200

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type,
            "role": self.role,
            "model": self.model,
            "content_blocks": [dict(b) for b in self.content_blocks],
            "thinking_blocks": [dict(b) for b in self.thinking_blocks],
            "thinking_text": self.thinking_text,
            "thinking_signature": self.thinking_signature,
            "text": self.text,
            "tool_use_blocks": [dict(b) for b in self.tool_use_blocks],
            "tool_calls": [dict(tc) for tc in self.tool_calls],
            "stop_reason": self.stop_reason,
            "stop_sequence": self.stop_sequence,
            "usage": self.usage.as_dict(),
            "cost_usd": self.cost_usd,
            "http_status": self.http_status,
        }


@dataclass(frozen=True, slots=True)
class ComposedMessagesRequest:
    """Komplet, klar-til-afsendelse DeepSeek Messages-forespørgsel."""

    url: str
    headers: dict[str, str]
    payload: dict[str, Any]
    profile: HarnessProfile
    plan: _pa.ProviderRequestPlan
    adapted: _pa.AdaptedMessages
    warnings: tuple[str, ...] = field(default_factory=tuple)

    def redacted_headers(self) -> dict[str, str]:
        return redact_headers(self.headers)


def redact_headers(headers: Mapping[str, str]) -> dict[str, str]:
    """Returnér kopi af headers hvor auth-værdier altid er redakteret."""
    return {
        k: ("[REDACTED]" if k.lower() in ("x-api-key", "authorization") else v)
        for k, v in headers.items()
    }


def resolve_messages_url(base_url: str | None = None) -> str:
    """Udled fuld ``/v1/messages``-URL fra argument, ``DEEPSEEK_BASE_URL`` eller default."""
    raw = str(
        base_url
        or os.environ.get(DEFAULT_BASE_URL_ENV)
        or DEFAULT_BASE_URL
    ).strip().rstrip("/")
    if not raw:
        raw = DEFAULT_BASE_URL
    if raw.endswith("/v1/messages"):
        return raw
    if raw.endswith("/v1"):
        return f"{raw}/messages"
    return f"{raw}/v1/messages"


def resolve_api_key(
    api_key: str | None = None,
    *,
    api_key_env: str = DEFAULT_API_KEY_ENV,
    runtime_key_name: str = DEFAULT_RUNTIME_KEY_NAME,
) -> str:
    """Hent DeepSeek API-nøgle fra eksplicit arg, miljøvariabel eller runtime.json.

    Lækker aldrig nøgleværdien i fejlbeskeder eller logs.
    """
    explicit = str(api_key or "").strip()
    if explicit:
        return explicit
    env_name = str(api_key_env or DEFAULT_API_KEY_ENV).strip() or DEFAULT_API_KEY_ENV
    env_val = str(os.environ.get(env_name) or "").strip()
    if env_val:
        return env_val
    from core.runtime.secrets import read_runtime_key

    resolved = str(
        read_runtime_key(runtime_key_name, env_override=env_name) or ""
    ).strip()
    if not resolved:
        raise RuntimeError(
            f"DeepSeek API-nøgle mangler ({env_name} / {runtime_key_name})"
        )
    return resolved


def build_headers(
    api_key: str,
    *,
    anthropic_version: str = DEFAULT_ANTHROPIC_VERSION,
    stream: bool = False,
    extra_headers: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Byg HTTP-headers til DeepSeek Messages API med ``x-api-key`` (aldrig Bearer)."""
    headers: dict[str, str] = {
        "x-api-key": api_key,
        "anthropic-version": str(anthropic_version or DEFAULT_ANTHROPIC_VERSION),
        "content-type": "application/json",
        "accept": "text/event-stream" if stream else "application/json",
        "user-agent": DEFAULT_USER_AGENT,
    }
    if extra_headers:
        for k, v in extra_headers.items():
            if k.lower() == "authorization":
                continue
            headers[k] = str(v)
    return headers


def build_thinking_params(
    model: str,
    *,
    thinking_mode: str = "think",
    reasoning_effort: str | None = None,
) -> dict[str, Any]:
    """Oversæt Jarvis ``thinking_mode`` eller DSH ``reasoning_effort`` til Messages-felter."""
    m = str(model or DEFAULT_MODEL).strip()
    is_pro = m == "deepseek-v4-pro"

    if reasoning_effort is not None:
        eff = str(reasoning_effort).strip().lower()
        if eff not in _VALID_EFFORTS:
            raise ValueError(
                f"Ugyldig reasoning_effort={reasoning_effort!r}; forventet en af {sorted(_VALID_EFFORTS)}"
            )
        if eff == "off":
            return {"thinking": {"type": "enabled" if is_pro else "disabled"}}
        return {"thinking": {"type": "enabled"}, "output_config": {"effort": eff}}

    mode = str(thinking_mode or "think").strip().lower()
    if mode == "fast":
        return {"thinking": {"type": "enabled" if is_pro else "disabled"}}
    if mode == "deep":
        return {"thinking": {"type": "enabled"}, "output_config": {"effort": "max"}}
    return {"thinking": {"type": "enabled"}, "output_config": {"effort": "high"}}


def normalize_tools_for_messages(
    tool_definitions: Sequence[Mapping[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Konvertér værktøjsskemaer til Anthropic Messages-form (``name, description, input_schema``)."""
    if not tool_definitions:
        return []
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in tool_definitions:
        if not isinstance(raw, Mapping):
            continue
        fn = raw.get("function")
        if isinstance(fn, Mapping):
            name = str(fn.get("name") or "").strip()
            description = str(fn.get("description") or "").strip()
            raw_schema = fn.get("parameters")
            defer_loading = raw.get("defer_loading", fn.get("defer_loading"))
        else:
            name = str(raw.get("name") or "").strip()
            description = str(raw.get("description") or "").strip()
            raw_schema = raw.get("input_schema") if "input_schema" in raw else raw.get("parameters")
            defer_loading = raw.get("defer_loading")
        if not name or name in seen:
            continue
        seen.add(name)
        schema = dict(raw_schema) if isinstance(raw_schema, Mapping) else {}
        if "type" not in schema:
            schema["type"] = "object"
        if schema.get("type") == "object" and "properties" not in schema:
            schema["properties"] = {}
        entry: dict[str, Any] = {
            "name": name,
            "description": description,
            "input_schema": schema,
        }
        if defer_loading is not None:
            entry["defer_loading"] = bool(defer_loading)
        out.append(entry)
    return out


def verify_toolbox_schema_parity(
    messages_tools: Sequence[Mapping[str, Any]],
    toolbox_definitions: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Verificér at Messages-værktøjsskemaer matcher ``ptc_toolbox``-sektionens erklæringer."""
    if toolbox_definitions is None:
        from core.services.prompt_sections.ptc_toolbox import _toolbox

        _, toolbox_definitions = _toolbox()

    tb_by_name: dict[str, Mapping[str, Any]] = {}
    for d in toolbox_definitions:
        fn = d.get("function") if isinstance(d, Mapping) else None
        if isinstance(fn, Mapping):
            name = str(fn.get("name") or "").strip()
            if name:
                tb_by_name[name] = fn

    msg_by_name: dict[str, Mapping[str, Any]] = {}
    for t in messages_tools:
        if isinstance(t, Mapping):
            name = str(t.get("name") or "").strip()
            if name:
                msg_by_name[name] = t

    matched = sorted(set(tb_by_name) & set(msg_by_name))
    missing_in_messages = sorted(set(tb_by_name) - set(msg_by_name))
    extra_in_messages = sorted(set(msg_by_name) - set(tb_by_name))
    signature_mismatches: list[dict[str, Any]] = []

    for name in matched:
        tb_params = tb_by_name[name].get("parameters") or {}
        msg_schema = msg_by_name[name].get("input_schema") or {}
        tb_req = sorted(str(x) for x in (tb_params.get("required") or ()))
        msg_req = sorted(str(x) for x in (msg_schema.get("required") or ()))
        tb_props = sorted(
            str(k) for k in (tb_params.get("properties") or {}).keys()
            if not str(k).startswith("_")
        )
        msg_props = sorted(
            str(k) for k in (msg_schema.get("properties") or {}).keys()
            if not str(k).startswith("_")
        )
        if tb_req != msg_req or tb_props != msg_props:
            signature_mismatches.append({
                "name": name,
                "toolbox_required": tb_req,
                "messages_required": msg_req,
                "toolbox_properties": tb_props,
                "messages_properties": msg_props,
            })

    return {
        "ok": not missing_in_messages and not signature_mismatches,
        "toolbox_count": len(tb_by_name),
        "messages_count": len(msg_by_name),
        "matched_names": matched,
        "missing_in_messages": missing_in_messages,
        "extra_in_messages": extra_in_messages,
        "signature_mismatches": signature_mismatches,
    }


def _parse_tool_arguments(raw_args: Any) -> dict[str, Any]:
    if isinstance(raw_args, Mapping):
        return dict(raw_args)
    if isinstance(raw_args, str):
        text = raw_args.strip()
        if not text:
            return {}
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:  # model kan levere delvist/ikke-JSON input; bevar raa tekst
            return {"raw": text}
        if isinstance(parsed, Mapping):
            return dict(parsed)
        return {"value": parsed}
    return {}


def _serialize_tool_choice(
    tool_choice: str | Mapping[str, Any] | None,
) -> dict[str, Any] | None:
    if tool_choice is None:
        return None
    if isinstance(tool_choice, Mapping):
        if "type" in tool_choice and tool_choice["type"] in ("auto", "none", "any", "tool"):
            return dict(tool_choice)
        if tool_choice.get("type") == "function" and isinstance(tool_choice.get("function"), Mapping):
            fn_name = str(tool_choice["function"].get("name") or "").strip()
            if fn_name:
                return {"type": "tool", "name": fn_name}
        return dict(tool_choice)
    tc = str(tool_choice).strip().lower()
    if tc == "auto":
        return {"type": "auto"}
    if tc == "none":
        return {"type": "none"}
    if tc in ("required", "any"):
        return {"type": "any"}
    return None


def _normalize_assistant_content_blocks(msg: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Byg native Messages content-blokke for en assistant-tur med bevaret ``thinking``."""
    blocks: list[dict[str, Any]] = []
    has_thinking_block = False
    existing_tool_ids: set[str] = set()

    raw_content = msg.get("content")
    if isinstance(raw_content, list):
        for blk in raw_content:
            if not isinstance(blk, Mapping):
                if blk:
                    blocks.append({"type": "text", "text": str(blk)})
                continue
            btype = str(blk.get("type") or "").strip()
            if btype == "thinking":
                has_thinking_block = True
                t_block: dict[str, Any] = {
                    "type": "thinking",
                    "thinking": str(blk.get("thinking") or ""),
                }
                sig = str(blk.get("signature") or "").strip()
                if sig:
                    t_block["signature"] = sig
                blocks.append(t_block)
            elif btype == "text":
                text_val = str(blk.get("text") or "")
                if text_val:
                    blocks.append({"type": "text", "text": text_val})
            elif btype == "tool_use":
                tid = str(blk.get("id") or "").strip()
                if tid:
                    existing_tool_ids.add(tid)
                blocks.append({
                    "type": "tool_use",
                    "id": tid,
                    "name": str(blk.get("name") or "").strip(),
                    "input": _parse_tool_arguments(blk.get("input")),
                })
            else:
                blocks.append(dict(blk))
    elif isinstance(raw_content, str) and raw_content:
        blocks.append({"type": "text", "text": raw_content})

    if not has_thinking_block:
        flat_thinking = str(msg.get("thinking") or msg.get("reasoning_content") or "")
        sig = str(msg.get("reasoning_signature") or msg.get("signature") or "").strip()
        if flat_thinking or sig:
            t_block = {"type": "thinking", "thinking": flat_thinking}
            if sig:
                t_block["signature"] = sig
            blocks.insert(0, t_block)

    raw_tool_calls = msg.get("tool_calls") or []
    if isinstance(raw_tool_calls, list):
        for tc in raw_tool_calls:
            if not isinstance(tc, Mapping):
                continue
            tid = str(tc.get("id") or "").strip()
            if tid and tid in existing_tool_ids:
                continue
            fn = tc.get("function") if isinstance(tc.get("function"), Mapping) else {}
            name = str(fn.get("name") or tc.get("name") or "").strip()
            if not name:
                continue
            args = fn.get("arguments") if "arguments" in fn else tc.get("input")
            if tid:
                existing_tool_ids.add(tid)
            blocks.append({
                "type": "tool_use",
                "id": tid,
                "name": name,
                "input": _parse_tool_arguments(args),
            })

    return blocks


def _append_or_merge_user_blocks(
    out: list[dict[str, Any]],
    new_blocks: list[dict[str, Any]],
) -> None:
    """Appendér user-blokke, og flet sammen med foregående user-besked (Messages-krav)."""
    if out and out[-1].get("role") == "user":
        prev = out[-1]["content"]
        if isinstance(prev, str):
            merged: list[dict[str, Any]] = []
            if prev:
                merged.append({"type": "text", "text": prev})
            merged.extend(new_blocks)
            out[-1]["content"] = merged
        elif isinstance(prev, list):
            prev.extend(new_blocks)
        return
    if len(new_blocks) == 1 and new_blocks[0].get("type") == "text":
        out.append({"role": "user", "content": new_blocks[0]["text"]})
    else:
        out.append({"role": "user", "content": list(new_blocks)})


def _validate_tool_pairing(wire_messages: Sequence[Mapping[str, Any]]) -> None:
    """Fejl lokalt på dublerede/manglende ``tool_use.id`` eller uparrede ``tool_result``."""
    seen_tool_use_ids: set[str] = set()
    pending_tool_use_ids: set[str] = set()

    for idx, msg in enumerate(wire_messages):
        role = msg.get("role")
        content = msg.get("content")
        blocks = content if isinstance(content, list) else []

        if role == "assistant":
            if pending_tool_use_ids:
                raise MessagesValidationError(
                    f"Uparrede tool_use-kald før assistant-besked #{idx}: "
                    f"{sorted(pending_tool_use_ids)}"
                )
            for blk in blocks:
                if not isinstance(blk, Mapping) or blk.get("type") != "tool_use":
                    continue
                tid = str(blk.get("id") or "").strip()
                if not tid:
                    raise MessagesValidationError(
                        f"tool_use uden id i assistant-besked #{idx}"
                    )
                if tid in seen_tool_use_ids:
                    raise MessagesValidationError(
                        f"Dubleret tool_use.id={tid!r} i assistant-besked #{idx}"
                    )
                seen_tool_use_ids.add(tid)
                pending_tool_use_ids.add(tid)
        elif role == "user":
            result_ids: set[str] = set()
            for blk in blocks:
                if not isinstance(blk, Mapping) or blk.get("type") != "tool_result":
                    continue
                tid = str(blk.get("tool_use_id") or "").strip()
                if not tid:
                    raise MessagesValidationError(
                        f"tool_result uden tool_use_id i user-besked #{idx}"
                    )
                if tid not in pending_tool_use_ids:
                    raise MessagesValidationError(
                        f"tool_result med tool_use_id={tid!r} matcher intet aktivt tool_use-kald"
                    )
                if tid in result_ids:
                    raise MessagesValidationError(
                        f"Dubleret tool_result for tool_use_id={tid!r} i user-besked #{idx}"
                    )
                result_ids.add(tid)
            if pending_tool_use_ids:
                missing = pending_tool_use_ids - result_ids
                if missing:
                    raise MessagesValidationError(
                        f"Manglende tool_result for tool_use-kald i user-besked #{idx}: "
                        f"{sorted(missing)}"
                    )
                pending_tool_use_ids.clear()


def serialize_messages_for_api(
    messages: Iterable[Mapping[str, Any]],
    *,
    validate_tool_pairing: bool = True,
) -> tuple[str, list[dict[str, Any]]]:
    """Serialisér beskeder til DeepSeek Anthropic Messages wire-form ``(system, messages)``."""
    system_parts: list[str] = []
    wire_messages: list[dict[str, Any]] = []

    for msg in messages:
        if not isinstance(msg, Mapping):
            continue
        role = str(msg.get("role") or "").strip().lower()
        if role in ("system", "developer"):
            content = msg.get("content")
            if isinstance(content, list):
                text = "\n".join(
                    str(b.get("text") or "")
                    for b in content
                    if isinstance(b, Mapping) and b.get("text")
                )
            else:
                text = str(content or "")
            if text.strip():
                system_parts.append(text)
            continue

        if role == "tool":
            tool_use_id = str(
                msg.get("tool_call_id") or msg.get("tool_use_id") or ""
            ).strip()
            result_block: dict[str, Any] = {
                "type": "tool_result",
                "tool_use_id": tool_use_id,
                "content": str(msg.get("content") or ""),
            }
            if msg.get("is_error"):
                result_block["is_error"] = True
            _append_or_merge_user_blocks(wire_messages, [result_block])
            continue

        if role == "user":
            content = msg.get("content")
            if isinstance(content, list):
                blocks = [
                    dict(b) if isinstance(b, Mapping) else {"type": "text", "text": str(b)}
                    for b in content
                ]
                if blocks:
                    _append_or_merge_user_blocks(wire_messages, blocks)
            else:
                _append_or_merge_user_blocks(
                    wire_messages, [{"type": "text", "text": str(content or "")}]
                )
            continue

        if role == "assistant":
            blocks = _normalize_assistant_content_blocks(msg)
            if not blocks:
                blocks = [{"type": "text", "text": ""}]
            wire_messages.append({"role": "assistant", "content": blocks})
            continue

    if validate_tool_pairing:
        _validate_tool_pairing(wire_messages)

    return "\n\n".join(system_parts), wire_messages


def compose_messages_request(
    *,
    messages: Iterable[Mapping[str, Any]],
    model: str = DEFAULT_MODEL,
    provider: str = DEFAULT_PROVIDER_ID,
    base_url: str | None = None,
    api_key: str | None = None,
    api_key_env: str = DEFAULT_API_KEY_ENV,
    anthropic_version: str = DEFAULT_ANTHROPIC_VERSION,
    tools: Sequence[Mapping[str, Any]] | None = None,
    tool_choice: str | Mapping[str, Any] | None = None,
    thinking_mode: str = "think",
    reasoning_effort: str | None = None,
    max_tokens: int | None = None,
    temperature: float | None = None,
    top_p: float | None = None,
    stop_sequences: Sequence[str] | None = None,
    stream: bool = False,
    source_profile: HarnessProfile | None = None,
    strict_capabilities: bool = False,
    validate_tool_pairing: bool = True,
    extra_headers: Mapping[str, str] | None = None,
    resolve_secret: bool = True,
) -> ComposedMessagesRequest:
    """Komponér en komplet DeepSeek Messages-forespørgsel gennem ``provider_adapter``."""
    profile = _pa.resolve_profile(provider, model)
    has_tools = bool(tools)
    tc_str = str(tool_choice).strip().lower() if isinstance(tool_choice, str) else None
    plan = _pa.request_options_for_profile(
        profile,
        tool_choice=tc_str,
        has_tools=has_tools,
        strict=strict_capabilities,
    )
    adapted = _pa.adapt_messages_for_profile(
        messages,
        target_profile=profile,
        source_profile=source_profile,
        has_tools=has_tools,
        strict=strict_capabilities,
    )

    system_prompt, wire_messages = serialize_messages_for_api(
        adapted.messages,
        validate_tool_pairing=validate_tool_pairing,
    )

    effective_max_tokens = int(
        max_tokens if max_tokens is not None else followup_max_tokens("deepseek", model)
    )
    thinking_params = build_thinking_params(
        model,
        thinking_mode=thinking_mode,
        reasoning_effort=reasoning_effort,
    )

    payload: dict[str, Any] = {
        "model": str(model or DEFAULT_MODEL).strip(),
        "max_tokens": effective_max_tokens,
        "stream": bool(stream),
        "messages": wire_messages,
    }
    if system_prompt:
        payload["system"] = system_prompt
    payload.update(thinking_params)

    if temperature is not None:
        payload["temperature"] = float(temperature)
    if top_p is not None:
        payload["top_p"] = float(top_p)
    if stop_sequences:
        payload["stop_sequences"] = [str(s) for s in stop_sequences]

    effective_tools = None if plan.strip_tools_on_finalize else tools
    msg_tools = normalize_tools_for_messages(effective_tools)
    if msg_tools:
        payload["tools"] = msg_tools
        serialized_tc = _serialize_tool_choice(tool_choice)
        if serialized_tc is not None:
            payload["tool_choice"] = serialized_tc
            if serialized_tc.get("type") == "none" and (
                isinstance(payload.get("thinking"), dict)
                and payload["thinking"].get("type") == "enabled"
            ):
                payload["thinking"] = {"type": "disabled"}
                payload.pop("output_config", None)

    key = (
        resolve_api_key(api_key, api_key_env=api_key_env)
        if resolve_secret
        else str(api_key or "")
    )
    headers = build_headers(
        key,
        anthropic_version=anthropic_version,
        stream=stream,
        extra_headers=extra_headers,
    )
    url = resolve_messages_url(base_url)

    warnings = list(adapted.warnings)
    if plan.unresolved_capabilities:
        warnings.append(
            f"uafklarede capabilities for {profile.id}: "
            + ", ".join(plan.unresolved_capabilities)
        )
    return ComposedMessagesRequest(
        url=url,
        headers=headers,
        payload=payload,
        profile=profile,
        plan=plan,
        adapted=adapted,
        warnings=tuple(dict.fromkeys(warnings)),
    )


def _parse_usage(raw_usage: Mapping[str, Any] | None) -> MessagesUsage:
    u = raw_usage or {}
    details = u.get("output_tokens_details")
    thinking_tokens = 0
    if isinstance(details, Mapping):
        thinking_tokens = int(details.get("thinking_tokens") or 0)
    return MessagesUsage(
        input_tokens=int(u.get("input_tokens") or 0),
        cache_read_input_tokens=int(u.get("cache_read_input_tokens") or 0),
        cache_creation_input_tokens=int(u.get("cache_creation_input_tokens") or 0),
        output_tokens=int(u.get("output_tokens") or 0),
        thinking_tokens=thinking_tokens,
        service_tier=str(u.get("service_tier") or ""),
    )


def _tool_use_to_jarvis_tool_call(block: Mapping[str, Any]) -> dict[str, Any]:
    raw_input = block.get("input")
    if isinstance(raw_input, str):
        args_str = raw_input
    else:
        args_str = json.dumps(
            raw_input if raw_input is not None else {},
            ensure_ascii=False,
        )
    return {
        "id": str(block.get("id") or ""),
        "type": "function",
        "function": {
            "name": str(block.get("name") or ""),
            "arguments": args_str,
        },
    }


def _compute_messages_cost_usd(
    provider: str,
    model: str,
    usage: MessagesUsage,
) -> float:
    from core.services.llm_pricing import compute_cost_usd

    try:
        return float(
            compute_cost_usd(
                provider,
                model,
                cache_hit_tokens=usage.cache_read_input_tokens,
                cache_miss_tokens=usage.input_tokens + usage.cache_creation_input_tokens,
                output_tokens=usage.output_tokens,
                input_tokens=usage.total_input_tokens,
            )
        )
    except Exception as exc:
        _log.warning("deepseek_messages: prisberegning fejlede: %s", exc)
        return 0.0


def parse_messages_response(
    data: Mapping[str, Any],
    *,
    provider: str = DEFAULT_PROVIDER_ID,
    http_status: int = 200,
) -> MessagesResponse:
    """Parse et komplet JSON-svar fra ``/v1/messages`` til :class:`MessagesResponse`."""
    raw_blocks = data.get("content") or []
    content_blocks: list[dict[str, Any]] = []
    thinking_blocks: list[dict[str, Any]] = []
    thinking_parts: list[str] = []
    thinking_sig = ""
    text_parts: list[str] = []
    tool_use_blocks: list[dict[str, Any]] = []
    tool_calls: list[dict[str, Any]] = []

    if isinstance(raw_blocks, list):
        for raw_blk in raw_blocks:
            if not isinstance(raw_blk, Mapping):
                continue
            blk = dict(raw_blk)
            content_blocks.append(blk)
            btype = str(blk.get("type") or "")
            if btype == "thinking":
                t_text = str(blk.get("thinking") or "")
                t_sig = str(blk.get("signature") or "").strip()
                tb: dict[str, Any] = {"type": "thinking", "thinking": t_text}
                if t_sig:
                    tb["signature"] = t_sig
                    if not thinking_sig:
                        thinking_sig = t_sig
                thinking_blocks.append(tb)
                if t_text:
                    thinking_parts.append(t_text)
            elif btype == "text":
                t_val = str(blk.get("text") or "")
                if t_val:
                    text_parts.append(t_val)
            elif btype == "tool_use":
                tool_use_blocks.append(blk)
                tool_calls.append(_tool_use_to_jarvis_tool_call(blk))

    model_name = str(data.get("model") or DEFAULT_MODEL)
    usage = _parse_usage(data.get("usage") if isinstance(data.get("usage"), Mapping) else None)
    cost_usd = _compute_messages_cost_usd(provider, model_name, usage)

    return MessagesResponse(
        id=str(data.get("id") or ""),
        type=str(data.get("type") or "message"),
        role=str(data.get("role") or "assistant"),
        model=model_name,
        content_blocks=tuple(content_blocks),
        thinking_blocks=tuple(thinking_blocks),
        thinking_text="".join(thinking_parts),
        thinking_signature=thinking_sig,
        text="".join(text_parts),
        tool_use_blocks=tuple(tool_use_blocks),
        tool_calls=tuple(tool_calls),
        stop_reason=str(data.get("stop_reason") or ""),
        stop_sequence=data.get("stop_sequence"),
        usage=usage,
        cost_usd=cost_usd,
        http_status=http_status,
    )


def build_replay_assistant_message(response: MessagesResponse) -> dict[str, Any]:
    """Byg assistant-besked klar til næste tur med native ``thinking``- og ``tool_use``-blokke."""
    blocks: list[dict[str, Any]] = []
    for blk in response.content_blocks:
        btype = str(blk.get("type") or "")
        if btype == "thinking":
            entry: dict[str, Any] = {
                "type": "thinking",
                "thinking": str(blk.get("thinking") or ""),
            }
            sig = str(blk.get("signature") or "").strip()
            if sig:
                entry["signature"] = sig
            blocks.append(entry)
        elif btype == "text":
            blocks.append({"type": "text", "text": str(blk.get("text") or "")})
        elif btype == "tool_use":
            blocks.append({
                "type": "tool_use",
                "id": str(blk.get("id") or ""),
                "name": str(blk.get("name") or ""),
                "input": _parse_tool_arguments(blk.get("input")),
            })
        else:
            blocks.append(dict(blk))
    return {"role": "assistant", "content": blocks}


def map_stop_reason_to_finish_reason(stop_reason: str) -> str:
    """Oversæt Anthropic ``stop_reason`` til Jarvis' ``finish_reason``-konvention."""
    sr = str(stop_reason or "").strip().lower()
    if sr in ("end_turn", "stop_sequence"):
        return "stop"
    if sr == "max_tokens":
        return "length"
    if sr == "tool_use":
        return "tool_calls"
    return sr
