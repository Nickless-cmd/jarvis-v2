"""G3-verifikation: udgående provider-protokol, tool discovery, reasoning-metadata, cache.

Deterministisk verifikation uden betalte modelkald eller netværkskald (stubbede
HTTP-transporter, byggede payloads og isolerede DB-fixtures via conftest).

Fire akser:
1. Udgående provider-native protokol: fanger den faktiske JSON-payload på
   HTTP-laget for first-pass (stream + sync) og followup (OpenAI-compat,
   Ollama, Codex), og beviser at ``provider_adapter`` er på den udgående vej.
2. Tool discovery: beviser filterkæden fra ``get_tool_definitions()`` gennem
   rolle/scope/``VISIBLE_MAX_TOOLS`` til ``payload["tools"]``, om ``run_code``
   overlever til det annoncerede sæt, og om ``ptc_toolbox``-sektionen kaldes og
   overlever awareness-budgettet i ``prompt_contract.py``.
3. Reasoning-metadata: beviser gennem en rigtig ``chat_messages`` DB-tur om
   kontinuitetstilstanden er struktureret metadata eller bundet til
   placeholder-strenge, og om ``visible_model`` bærer provenance videre.
4. Cache-kontinuitet: måler deterministisk prompt-prefixets stabilitet (hash
   over to builds og forskellige brugerbeskeder) samt de konkrete ting der
   bryder præfikset.
"""
from __future__ import annotations

import hashlib
import io
import json
from contextlib import contextmanager
from typing import Any

from core.services import cache_telemetry as ct
from core.services import cheap_provider_runtime as cpr
from core.services import cheap_provider_runtime_streaming as streaming
from core.services import harness_profile as hp
from core.services import provider_adapter as pa
from core.services import reasoning_continuity as rc
from core.services import visible_followup as vf
from core.services import visible_followup_adapters as vfa
from core.services import visible_model as vm
from core.services import visible_model_adapters as vma
from core.services.harness_profile import HarnessProfile
from core.services.visible_followup_events import ToolExchange, ToolResult


# ── Fælles HTTP-transport-stubs (nul netværk) ────────────────────────────────


class _FakeHttpxResponse:
    status_code = 200
    headers: dict[str, str] = {}

    def __init__(self, lines: list[str]) -> None:
        self._lines = list(lines)

    def iter_lines(self):
        return iter(self._lines)

    def iter_bytes(self):
        return iter(line.encode("utf-8") for line in self._lines)

    def read(self) -> bytes:
        return b""


class _FakeUrllibResponse:
    def __init__(self, lines: list[bytes]) -> None:
        self._buf = io.BytesIO(b"".join(lines))

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self._buf.close()
        return False

    def __iter__(self):
        return iter(self._buf)

    def readline(self) -> bytes:
        return self._buf.readline()

    def read(self) -> bytes:
        return self._buf.read()

    def close(self) -> None:
        self._buf.close()


def _custom_profile(**overrides: Any) -> HarnessProfile:
    base = dict(
        id="deepseek:deepseek-v4-flash",
        version=hp.PROFILE_VERSION,
        provider="deepseek",
        resolved_model="deepseek-v4-flash",
        api_family="chat-completions",
        native_tools="supported",
        parallel_native="unknown",
        ptc_presentation="none",
        discovery="static",
        reasoning_continuity="native",
        max_context=128_000,
        effort_policy="unknown",
        canonical_schema_version=hp.CANONICAL_SCHEMA_VERSION,
        cache_policy_version=hp.CACHE_POLICY_VERSION,
        source="test",
        requires_reasoning_replay="required",
        reasoning_field="reasoning_content",
        prompt_cache="prefix",
        stream_resume="unsupported",
        tool_choice_none_honored="supported",
        usage_in_stream="supported",
    )
    base.update(overrides)
    return HarnessProfile(**base)


# ── 1. Udgående provider-native protokol ─────────────────────────────────────


def test_1a_first_pass_stream_payload_shape_and_provider_adapter_wiring(monkeypatch) -> None:
    """Fanger den faktiske httpx.stream JSON-payload for en første-pas tur med værktøjer.

    Beviser:
    - Hvilke felter og hvilken form der faktisk sendes til ``/chat/completions``.
    - At både ``provider_adapter.adapt_messages_for_profile`` og
      ``provider_adapter.request_options_for_profile`` er koblet på den udgående
      HTTP-vej (inkl. capability-styret ``stream_options``).
    - At ``reasoning_provenance`` p.t. serialiseres med ud på wire-beskeden.
    """
    captured: list[dict[str, Any]] = []
    spy_calls: list[str] = []

    orig_adapt = pa.adapt_messages_for_profile
    orig_opts = pa.request_options_for_profile

    def _spy_adapt(*args, **kwargs):
        spy_calls.append("adapt_messages_for_profile")
        return orig_adapt(*args, **kwargs)

    def _spy_opts(*args, **kwargs):
        spy_calls.append("request_options_for_profile")
        return orig_opts(*args, **kwargs)

    monkeypatch.setattr(pa, "adapt_messages_for_profile", _spy_adapt)
    monkeypatch.setattr(pa, "request_options_for_profile", _spy_opts)

    @contextmanager
    def _fake_stream(method, url, *, json=None, headers=None, timeout=None):  # noqa: A002
        captured.append({"method": method, "url": url, "payload": json, "headers": headers})
        yield _FakeHttpxResponse([
            'data: {"choices":[{"delta":{"content":"ok"},"finish_reason":"stop"}],'
            '"usage":{"prompt_tokens":10,"completion_tokens":2}}',
            "data: [DONE]",
            "",
        ])

    monkeypatch.setattr(streaming.httpx, "stream", _fake_stream)
    monkeypatch.setattr(
        cpr, "_require_credentials",
        lambda **kw: {"api_key": "stub-key-not-real"},  # pragma: allowlist secret
        raising=False,
    )
    monkeypatch.setattr(
        cpr, "provider_runtime_defaults",
        lambda pid: {"base_url": "https://api.deepseek.test/v1"},
        raising=False,
    )
    monkeypatch.setattr(
        vma, "_build_visible_chat_messages_for_github",
        lambda **kw: [
            {"role": "system", "content": "stabilt system-prefix"},
            {"role": "assistant", "content": "tidligere svar uden reasoning"},
            {"role": "user", "content": "tjek filen"},
        ],
    )
    monkeypatch.setattr(
        "core.services.unconscious_modulation.compute_unconscious_modulation",
        lambda **kw: (0.2, 0.9),
    )

    events = list(
        vma._stream_openai_compatible_model(
            provider="deepseek",
            model="deepseek-v4-flash",
            message="tjek filen",
            session_id=None,
            thinking_mode="think",
        )
    )
    assert events, "forventede streamede events fra stub"
    assert len(captured) == 1

    req = captured[0]
    payload = req["payload"]
    assert req["method"] == "POST"
    assert req["url"] == "https://api.deepseek.test/v1/chat/completions"

    # Dokumenteret faktisk wire-form for DeepSeek thinking-mode + tools.
    assert payload["model"] == "deepseek-v4-flash"
    assert payload["stream"] is True
    assert payload["stream_options"] == {"include_usage": True}
    assert payload["max_tokens"] == 32_768
    assert payload["temperature"] == 0.2
    assert payload["top_p"] == 0.9
    assert isinstance(payload["tools"], list) and len(payload["tools"]) > 0
    first_tool = payload["tools"][0]
    assert first_tool["type"] == "function"
    assert {"name", "description", "parameters"} <= set(first_tool["function"].keys())

    # Bevis at provider_adapter faktisk var på den udgående vej.
    assert "adapt_messages_for_profile" in spy_calls
    assert "request_options_for_profile" in spy_calls

    asst_wire = payload["messages"][1]
    assert asst_wire["role"] == "assistant"
    assert asst_wire["reasoning_content"] == rc.MISSING_PLACEHOLDER
    # Faktisk observation på wire: provenance-nøglen serialiseres med i JSON-payloaden.
    assert asst_wire[rc.PROVENANCE_KEY] == rc.LOST

    # Bevis at stream_options på first-pass streaming styres af HarnessProfile via
    # provider_adapter (ikke hardkodet): usage_in_stream="unsupported" fjerner nøglen.
    no_usage_profile = _custom_profile(usage_in_stream="unsupported")
    monkeypatch.setattr(hp, "resolve", lambda p, m: no_usage_profile)
    list(
        vma._stream_openai_compatible_model(
            provider="deepseek",
            model="deepseek-v4-flash",
            message="tjek filen",
            session_id=None,
            thinking_mode="think",
        )
    )
    assert len(captured) == 2
    assert "stream_options" not in captured[1]["payload"]


def test_1b_first_pass_sync_visible_goes_through_provider_adapter(monkeypatch) -> None:
    """Ikke-streamet første-pas (_run_openai_compatible_visible) går nu gennem provider_adapter."""
    seen: dict[str, Any] = {}
    spy_calls: list[str] = []
    orig_adapt = pa.adapt_messages_for_profile

    def _spy_adapt(*args, **kwargs):
        spy_calls.append("adapt_messages_for_profile")
        return orig_adapt(*args, **kwargs)

    monkeypatch.setattr(pa, "adapt_messages_for_profile", _spy_adapt)
    monkeypatch.setattr(
        cpr, "provider_runtime_defaults",
        lambda pid: {"base_url": "https://api.deepseek.test/v1"},
        raising=False,
    )
    monkeypatch.setattr(
        vma, "_build_visible_chat_messages_for_github",
        lambda **kw: [
            {"role": "system", "content": "sys"},
            {"role": "assistant", "content": "mangler reasoning"},
            {"role": "user", "content": "kør videre"},
        ],
    )
    monkeypatch.setattr(
        "core.services.unconscious_modulation.compute_unconscious_modulation",
        lambda **kw: (None, None),
    )

    def _fake_exec(**kwargs):
        seen.update(kwargs)
        return {
            "text": "færdig",
            "input_tokens": 12,
            "output_tokens": 4,
            "cost_usd": 0.0,
            "tool_calls": [],
        }

    monkeypatch.setattr(cpr, "_execute_openai_compatible_chat", _fake_exec, raising=False)

    result, _tool_calls = vma._run_openai_compatible_visible(
        provider="deepseek",
        model="deepseek-v4-flash",
        message="kør videre",
        session_id=None,
    )
    assert result.text == "færdig"
    assert "adapt_messages_for_profile" in spy_calls
    asst_msg = seen["messages"][1]
    assert asst_msg["reasoning_content"] == rc.MISSING_PLACEHOLDER
    assert asst_msg[rc.PROVENANCE_KEY] == rc.LOST


def test_1c_followup_openai_compat_payload_capture_with_tools(monkeypatch) -> None:
    """Fanger faktisk urllib POST-payload i OpenAICompatFollowupAdapter via stream_visible_followup."""
    captured: list[dict[str, Any]] = []
    spy_calls: list[str] = []

    orig_adapt = pa.adapt_messages_for_profile
    orig_opts = pa.request_options_for_profile

    def _spy_adapt(*args, **kwargs):
        spy_calls.append("adapt_messages_for_profile")
        return orig_adapt(*args, **kwargs)

    def _spy_opts(*args, **kwargs):
        spy_calls.append("request_options_for_profile")
        return orig_opts(*args, **kwargs)

    monkeypatch.setattr(pa, "adapt_messages_for_profile", _spy_adapt)
    monkeypatch.setattr(pa, "request_options_for_profile", _spy_opts)
    monkeypatch.setattr(
        cpr, "_require_credentials",
        lambda **kw: {"api_key": "stub-key-not-real"},  # pragma: allowlist secret
        raising=False,
    )
    monkeypatch.setattr(
        cpr, "provider_runtime_defaults",
        lambda pid: {"base_url": "https://api.deepseek.test/v1"},
        raising=False,
    )

    def _fake_urlopen(req, timeout=None):
        captured.append({
            "url": req.full_url,
            "method": req.get_method(),
            "payload": json.loads(req.data.decode("utf-8")),
        })
        return _FakeUrllibResponse([
            b'data: {"choices":[{"delta":{"content":"svaret"},"finish_reason":"stop"}],'
            b'"usage":{"prompt_tokens":20,"completion_tokens":5}}\n\n',
            b"data: [DONE]\n\n",
        ])

    monkeypatch.setattr(vfa.urllib_request, "urlopen", _fake_urlopen)

    tools = [{
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Læs fil",
            "parameters": {"type": "object", "properties": {"path": {"type": "string"}}},
        },
    }]
    exchanges = [
        ToolExchange(
            text="læser filen",
            tool_calls=[{
                "id": "call_1",
                "type": "function",
                "function": {"name": "read_file", "arguments": '{"path": "README.md"}'},
            }],
            results=[ToolResult(tool_call_id="call_1", tool_name="read_file", content="indhold")],
            reasoning_content="jeg slår filen op først",
        )
    ]

    events = list(
        vf.stream_visible_followup(
            provider="deepseek",
            model="deepseek-v4-flash",
            base_messages=[
                {"role": "system", "content": "sys"},
                {"role": "user", "content": "vis README"},
            ],
            exchanges=exchanges,
            tool_definitions=tools,
            tool_choice="none",
            thinking_mode="think",
        )
    )
    assert events
    assert len(captured) == 1
    assert captured[0]["url"] == "https://api.deepseek.test/v1/chat/completions"

    payload = captured[0]["payload"]
    assert payload["model"] == "deepseek-v4-flash"
    assert payload["stream"] is True
    assert payload["stream_options"] == {"include_usage": True}
    # DeepSeek ærer tool_choice="none" -> tools bevares (cache-stabilt) og tool_choice sendes.
    assert payload["tool_choice"] == "none"
    assert [t["function"]["name"] for t in payload["tools"]] == ["read_file"]
    # Thinking slås fra på tool_choice-runden (DeepSeek HTTP 400-værn).
    assert payload.get("thinking") == {"type": "disabled"}

    # Beskedform: system, user, assistant(tool_calls + reasoning_content), tool(tool_call_id).
    roles = [m["role"] for m in payload["messages"]]
    assert roles == ["system", "user", "assistant", "tool"]
    assert payload["messages"][2]["reasoning_content"] == "jeg slår filen op først"
    assert payload["messages"][2]["tool_calls"][0]["id"] == "call_1"
    assert payload["messages"][3]["tool_call_id"] == "call_1"
    assert payload["messages"][3]["name"] == "read_file"

    assert "adapt_messages_for_profile" in spy_calls
    assert "request_options_for_profile" in spy_calls


def test_1d_followup_ollama_and_codex_go_through_provider_adapter(monkeypatch) -> None:
    """Beviser at OllamaFollowupAdapter og CodexFollowupAdapter begge går gennem provider_adapter."""
    spy_providers: list[str] = []
    orig_adapt = pa.adapt_messages_for_profile

    def _spy_adapt(messages, *, target_profile, **kwargs):
        spy_providers.append(target_profile.provider)
        return orig_adapt(messages, target_profile=target_profile, **kwargs)

    monkeypatch.setattr(pa, "adapt_messages_for_profile", _spy_adapt)

    # (1) Ollama followup: fanger faktisk POST til /api/chat
    ollama_captured: list[dict[str, Any]] = []
    monkeypatch.setattr(
        "core.runtime.provider_router.load_provider_router_registry",
        lambda: {"providers": [{"provider": "ollama", "base_url": "http://ollama.test:11434"}]},
    )
    monkeypatch.setattr(
        "core.services.ollama_model_names.resolve_model_name",
        lambda m: m,
    )

    def _fake_ollama_urlopen(req, timeout=None):
        ollama_captured.append({
            "url": req.full_url,
            "payload": json.loads(req.data.decode("utf-8")),
        })
        return _FakeUrllibResponse([
            b'{"message":{"role":"assistant","content":"ollama-ok"},"done":true}\n'
        ])

    monkeypatch.setattr(vfa.urllib_request, "urlopen", _fake_ollama_urlopen)

    tools = [{
        "type": "function",
        "function": {"name": "read_file", "description": "læs", "parameters": {"type": "object", "properties": {}}},
    }]
    exchanges = [
        ToolExchange(
            text="tjekker",
            tool_calls=[{"id": "c1", "type": "function", "function": {"name": "read_file", "arguments": '{"path":"a"}'}}],
            results=[ToolResult(tool_call_id="c1", tool_name="read_file", content="ok")],
            reasoning_content="ollama-tanke",
        )
    ]

    list(
        vf.stream_visible_followup(
            provider="ollama",
            model="deepseek-v4.1-flash:cloud",
            base_messages=[{"role": "user", "content": "hej"}],
            exchanges=exchanges,
            tool_definitions=tools,
            tool_choice="none",
        )
    )
    assert len(ollama_captured) == 1
    assert ollama_captured[0]["url"] == "http://ollama.test:11434/api/chat"
    ol_payload = ollama_captured[0]["payload"]
    # Ollama understøtter ikke tool_choice="none" -> provider_adapter stripper tools fysisk.
    assert "tools" not in ol_payload
    assert ol_payload["messages"][1]["thinking"] == "ollama-tanke"
    assert "ollama" in spy_providers

    # (2) Codex followup: fanger faktisk httpx.stream POST til /codex/responses
    codex_captured: list[dict[str, Any]] = []
    monkeypatch.setattr(
        "core.services.visible_model._provider_router_config",
        lambda **kw: {"auth_profile": "codex", "base_url": "https://codex.test/backend-api"},
    )
    monkeypatch.setattr(
        "core.auth.openai_oauth.get_openai_bearer_token",
        lambda **kw: "stub-oauth-token",  # pragma: allowlist secret
    )

    @contextmanager
    def _fake_codex_stream(method, url, *, json=None, headers=None, timeout=None):  # noqa: A002
        codex_captured.append({"url": url, "payload": json})
        yield _FakeHttpxResponse([
            'data: {"type":"response.output_text.delta","delta":"codex-ok"}',
            'data: {"type":"response.completed","response":{"usage":{"input_tokens":5,"output_tokens":2}}}',
            "data: [DONE]",
            "",
        ])

    monkeypatch.setattr(streaming.httpx, "stream", _fake_codex_stream)

    list(
        vf.stream_visible_followup(
            provider="openai-codex",
            model="gpt-5.4-mini",
            base_messages=[{"role": "user", "content": "hej"}],
            exchanges=exchanges,
            tool_definitions=tools,
        )
    )
    assert len(codex_captured) == 1
    assert codex_captured[0]["url"] == "https://codex.test/backend-api/codex/responses"
    cx_payload = codex_captured[0]["payload"]
    # Responses API native shape: input med function_call + function_call_output, ikke messages.
    assert "input" in cx_payload and "messages" not in cx_payload
    item_types = [it.get("type") for it in cx_payload["input"] if "type" in it]
    assert "function_call" in item_types
    assert "function_call_output" in item_types
    assert "openai-codex" in spy_providers


# ── 2. Tool discovery ────────────────────────────────────────────────────────


def test_2a_tool_discovery_filter_chain_reaches_payload_bounded_by_visible_max_tools(
    monkeypatch,
) -> None:
    """Beviser præcis hvilke filtre der ligger mellem get_tool_definitions() og payload["tools"]."""
    from core.tools.copilot_tool_pruning import VISIBLE_MAX_TOOLS, select_tools_for_visible
    from core.tools.simple_tools import get_tool_definitions

    def _names(defs: list[dict[str, Any]]) -> set[str]:
        return {str((d.get("function") or d).get("name") or "") for d in defs}

    # Trin 1: Rolle- og scope-filteret inde i get_tool_definitions() (tool_scoping.py).
    owner_all = get_tool_definitions(role="owner", scope="")
    owner_chat = get_tool_definitions(role="owner", scope="chat")
    owner_code = get_tool_definitions(role="owner", scope="code")
    member_all = get_tool_definitions(role="member", scope="")

    assert len(owner_all) > 400
    assert len(owner_chat) < len(owner_all)
    assert len(owner_code) < len(owner_all)
    assert len(member_all) < len(owner_all)
    assert "bash" in _names(owner_all)
    assert "bash" not in _names(owner_chat)
    assert "bash" not in _names(member_all)

    # Trin 2: Pruneren (copilot_tool_pruning.py) kapper på VISIBLE_MAX_TOOLS = 58
    # og injicerer call_loaded_tool.
    assert VISIBLE_MAX_TOOLS == 58
    pruned = select_tools_for_visible(owner_all, user_message="hej", session_id=None)
    assert len(pruned) == VISIBLE_MAX_TOOLS
    assert "call_loaded_tool" in _names(pruned)
    assert "load_more_tools" in _names(pruned)

    # Trin 3: Bevis at det filtrerede og normaliserede sæt når den faktiske HTTP-payload.
    captured: list[dict[str, Any]] = []

    @contextmanager
    def _fake_stream(method, url, *, json=None, headers=None, timeout=None):  # noqa: A002
        captured.append(json)
        yield _FakeHttpxResponse([
            'data: {"choices":[{"delta":{"content":"ok"},"finish_reason":"stop"}]}',
            "data: [DONE]",
            "",
        ])

    monkeypatch.setattr(streaming.httpx, "stream", _fake_stream)
    monkeypatch.setattr(
        cpr, "_require_credentials",
        lambda **kw: {"api_key": "stub-key-not-real"},  # pragma: allowlist secret
        raising=False,
    )
    monkeypatch.setattr(
        cpr, "provider_runtime_defaults",
        lambda pid: {"base_url": "https://api.deepseek.test/v1"},
        raising=False,
    )
    monkeypatch.setattr(
        vma, "_build_visible_chat_messages_for_github",
        lambda **kw: [{"role": "user", "content": "hej"}],
    )
    monkeypatch.setattr(
        "core.services.unconscious_modulation.compute_unconscious_modulation",
        lambda **kw: (None, None),
    )

    list(
        vma._stream_openai_compatible_model(
            provider="deepseek",
            model="deepseek-v4-flash",
            message="hej",
            session_id=None,
        )
    )
    assert len(captured) == 1
    wire_tools = captured[0]["tools"]
    wire_names = [t["function"]["name"] for t in wire_tools]
    assert len(wire_tools) == VISIBLE_MAX_TOOLS
    assert len(wire_names) == len(set(wire_names)), "alle annoncerede tool-navne skal være unikke"
    # Alle ikke-injicerede værktøjer på wire stammer fra get_tool_definitions().
    assert (set(wire_names) - {"call_loaded_tool"}) <= _names(owner_all)


def test_2b_run_code_registered_but_filtered_out_before_model_announcement() -> None:
    """Beviser det skarpe fund: run_code er registreret, men når IKKE det annoncerede tool-sæt."""
    from core.services.session_tool_pin import _med_garanterede
    from core.services.turens_vaerktoejer import vaerktoejer_for_turen
    from core.tools.copilot_tool_pruning import VISIBLE_MAX_TOOLS, select_tools_for_visible
    from core.tools.simple_tools import get_tool_definitions

    def _names(defs: list[dict[str, Any]]) -> set[str]:
        return {str((d.get("function") or d).get("name") or "") for d in defs}

    # 1. Registreret i TOOL_DEFINITIONS -> synlig i ubegrænset owner/unbound katalog.
    owner_all = get_tool_definitions(role="owner", scope="")
    assert "run_code" in _names(owner_all)

    # 2. Filtreres VÆK af tool_scoping i både chat-scope, code-scope og for member.
    assert "run_code" not in _names(get_tool_definitions(role="owner", scope="chat"))
    assert "run_code" not in _names(get_tool_definitions(role="owner", scope="code"))
    assert "run_code" not in _names(get_tool_definitions(role="member", scope=""))

    # 3. Selv i ubegrænset owner/unbound kappes run_code VÆK af VISIBLE_MAX_TOOLS=58
    # (gulvet fylder alle 58/58 pladser) og står heller ikke i session_tool_pin-garantierne.
    pruned = select_tools_for_visible(
        owner_all, user_message="kør run_code python script", session_id=None,
    )
    assert len(pruned) == VISIBLE_MAX_TOOLS
    assert "run_code" not in _names(pruned)
    assert "run_code" not in set(_med_garanterede([]))

    # 4. Gennem vaerktoejer_for_turen med aktiv session når run_code ikke frem —
    # når turen får det SCOPEDE katalog, som er det produktionen sender.
    #
    # (10/12-2026) MÅLT: det ubundne katalog (scope="") indeholder run_code, og
    # turen lader den passere derfra (118 værktøjer). Denne test fodrede før
    # netop det katalog ind og påstod en produktionssandhed om det — den var rød
    # fra det commit hvor den blev skrevet, fordi inputtet ikke var det en synlig
    # tur ser. Med scope="code" (61) og scope="chat" (45) er run_code fraværende
    # i både katalog og tur. Påstanden her binder sig derfor til producentens
    # faktiske input i stedet for til et katalog produktionen ikke bruger.
    for scope in ("chat", "code"):
        turn_tools = vaerktoejer_for_turen(
            get_tool_definitions(role="owner", scope=scope),
            user_message="kør run_code python script",
            session_id="g3-verify-session",
        )
        assert "run_code" not in _names(turn_tools), f"run_code slap igennem scope={scope}"


def test_2c_ptc_toolbox_is_called_in_prompt_assembly(monkeypatch) -> None:
    """Beviser at ptc_toolbox_section FAKTISK kaldes i prompt_contract.py — og hvordan
    awareness-budgettet (20.000 tegn, prioritet 22) afgør om den overlever til prompten.
    """
    from core.services import prompt_contract as pc
    from core.services.prompt_sections import ptc_toolbox as pt

    calls: list[tuple[str, str | None, int]] = []
    orig_section = pt.ptc_toolbox_section

    def _spy_ptc_toolbox(user_message: str = "", session_id: str | None = None) -> str:
        out = orig_section(user_message, session_id)
        calls.append((user_message, session_id, len(out)))
        return out

    monkeypatch.setattr(pt, "ptc_toolbox_section", _spy_ptc_toolbox)

    assembly = pc.build_visible_chat_prompt_assembly(
        provider="deepseek",
        model="deepseek-v4-flash",
        user_message="hej",
        session_id=None,
    )

    # 1. Sektionen ER kaldt i prompt-assembly (prompt_contract.py:931-934, 1928-1931).
    assert len(calls) >= 1, "ptc_toolbox_section blev aldrig kaldt i prompt-assembly"
    assert calls[0][2] > 0, "ptc_toolbox_section returnerede tom tekst i ubegrænset scope"

    # 2. Afgør eksplicit om den landede i prompten eller blev budget-droppet under
    # _AWARENESS_BUDGET = 20000 (prioritet 22).
    was_budget_dropped = any(
        "awareness budget dropped:" in str(d) and "ptc toolbox" in str(d)
        for d in assembly.derived_inputs
    )
    in_prompt = "PTC-toolbox" in assembly.text
    if was_budget_dropped:
        assert not in_prompt
    else:
        assert in_prompt
        # Hvis den overlevede budgettet, skal den ligge EFTER DYNAMIC_TAIL_SENTINEL.
        prefix, tail = vm._split_dynamic_tail(assembly.text)
        assert "PTC-toolbox" not in prefix
        assert "PTC-toolbox" in tail


# ── 3. Reasoning-metadata ────────────────────────────────────────────────────


def test_3a_chat_messages_db_roundtrip_depends_on_placeholder_not_metadata() -> None:
    """Beviser gennem en rigtig SQLite DB-tur i chat_messages hvordan reasoning persisteres.

    Beviser konkret:
    1. ``chat_messages`` har kolonnen ``reasoning_content`` (TEXT), men INGEN
       ``reasoning_provenance``- eller metadata-kolonne.
    2. Efter en DB-tur (append_chat_message -> chat_session_messages_since_last_compact)
       returneres kun ``reasoning_content``; ``provenance_of(row)`` er ``None``.
    3. Kontinuitetstilstanden efter en DB-tur afhænger derfor 100 % af de
       hardkodede placeholder-strenge: en ``translated``-tur med ægte fremmed
       tekst (uden placeholder) fejlklassificeres som ``preserved``.
    4. Selv hvis ``transcript_messages`` bærer ``reasoning_provenance``, taber
       ``visible_model._build_visible_chat_messages_for_github`` nøglen.
    """
    from core.runtime.db import connect
    from core.services.chat_sessions import (
        append_chat_message,
        chat_session_messages_since_last_compact,
        create_chat_session,
        recent_chat_session_messages,
    )

    # 1. Verificér faktisk SQLite-skema for chat_messages.
    with connect() as conn:
        columns = {
            str(r[1]) for r in conn.execute("PRAGMA table_info(chat_messages)").fetchall()
        }
    assert "reasoning_content" in columns
    assert "reasoning_provenance" not in columns

    # 2. Skriv fire assistant-ture gennem den rigtige DB-skrivevej.
    session = create_chat_session(title="G3 reasoning persistence verify")
    sid = str(session["id"])

    append_chat_message(
        session_id=sid, role="assistant", content="tur-egen",
        reasoning_content="min egen ægte tænkning",
    )
    append_chat_message(
        session_id=sid, role="assistant", content="tur-tabt-placeholder",
        reasoning_content=rc.MISSING_PLACEHOLDER,
    )
    append_chat_message(
        session_id=sid, role="assistant", content="tur-oversat-placeholder",
        reasoning_content=rc.TRANSLATED_PLACEHOLDER,
    )
    append_chat_message(
        session_id=sid, role="assistant", content="tur-oversat-fremmed-tekst",
        reasoning_content="tænkning fra en anden provider uden placeholder-streng",
    )

    loaded_compact = chat_session_messages_since_last_compact(sid)
    loaded_recent = recent_chat_session_messages(sid, limit=10)
    assert len(loaded_compact) == 4
    assert len(loaded_recent) == 4

    by_content = {row["content"]: row for row in loaded_compact}

    # 3. Ingen række bærer struktureret provenance-metadata efter DB-turen.
    for row in loaded_compact:
        assert rc.PROVENANCE_KEY not in row
        assert rc.provenance_of(row) is None

    # Placeholder-strengene genkendes KUN via teksten i reasoning_content.
    assert rc.classify(by_content["tur-egen"]) == rc.PRESERVED
    assert rc.classify(by_content["tur-tabt-placeholder"]) == rc.LOST
    assert rc.classify(by_content["tur-oversat-placeholder"]) == rc.TRANSLATED

    # Bevis for manglende metadata: uden placeholder-strengen kan kontinuitet
    # IKKE aflæses som translated efter en DB-tur — den bliver falsk "preserved".
    assert rc.classify(by_content["tur-oversat-fremmed-tekst"]) == rc.PRESERVED


def test_3b_visible_model_drops_reasoning_provenance_from_transcript(monkeypatch) -> None:
    """Beviser at _build_visible_chat_messages_for_github (visible_model.py:634-643)
    smider reasoning_provenance og reasoning_translated væk fra transcript_messages."""
    from types import SimpleNamespace

    fake_assembly = SimpleNamespace(
        text="STABIL-PREFIX\n\n⟦◆DYNAMIC-TAIL-DO-NOT-CACHE◆⟧\nDYNAMISK-HALE",
        transcript_messages=[
            {"role": "user", "content": "hej"},
            {
                "role": "assistant",
                "content": "svar fra anden provider",
                "reasoning_content": "fremmed tanke",
                rc.PROVENANCE_KEY: rc.TRANSLATED,
                rc.LEGACY_TRANSLATED_KEY: True,
            },
        ],
    )
    monkeypatch.setattr(vm, "_build_visible_prompt_assembly", lambda **kw: fake_assembly)
    monkeypatch.setattr("core.services.hallucination_guard.inject_memory_into_prompt", lambda m, msgs: msgs)
    monkeypatch.setattr(vm, "_giv_modellen_oejne", lambda *a, **kw: None)

    msgs = vm._build_visible_chat_messages_for_github(
        "næste spørgsmål", session_id="s-1", provider="deepseek", model="deepseek-v4-flash",
    )
    asst = next(m for m in msgs if m.get("role") == "assistant")
    assert asst["reasoning_content"] == "fremmed tanke"
    # Dokumenteret tab i visible_model.py:634-643: provenance bæres ikke over.
    assert rc.PROVENANCE_KEY not in asst
    assert rc.LEGACY_TRANSLATED_KEY not in asst


# ── 4. Cache-kontinuitet ─────────────────────────────────────────────────────


def test_4a_prompt_prefix_hash_is_stable_across_two_builds_and_different_messages() -> None:
    """Måler deterministisk ved to prompt-builds (og ny brugerbesked) at præfikset
    [system_prefix, tools] har identisk hash — så prefix-cache-hit er muligt.
    """
    from core.services.turens_vaerktoejer import vaerktoejer_for_turen
    from core.tools.simple_tools import get_tool_definitions

    def _build(msg: str) -> tuple[str, str, int, list[dict[str, Any]]]:
        msgs = vm._build_visible_chat_messages_for_github(
            msg, session_id=None, provider="deepseek", model="deepseek-v4-flash",
        )
        tools = vaerktoejer_for_turen(
            get_tool_definitions(), user_message=msg, session_id=None,
        )
        sys_prefix = msgs[0]["content"]
        sha, length = ct.prefix_signature(sys_prefix, tools)
        full_sys_sha = hashlib.sha256(sys_prefix.encode("utf-8")).hexdigest()
        return full_sys_sha, sha, length, msgs

    sys_sha_1, pref_sha_1, pref_len_1, msgs_1 = _build("Hvad er klokken i Tokyo?")
    sys_sha_2, pref_sha_2, pref_len_2, msgs_2 = _build("Hvad er klokken i Tokyo?")
    sys_sha_3, pref_sha_3, pref_len_3, msgs_3 = _build("Forklar Python dataclasses kort")

    # Identisk input -> byte-identisk system-prefix og prefix_signature.
    assert sys_sha_1 == sys_sha_2
    assert (pref_sha_1, pref_len_1) == (pref_sha_2, pref_len_2)
    assert pref_len_1 > 10_000

    # Forskellig brugerbesked -> STADIG identisk [system_prefix, tools] hash, fordi
    # per-tur-dynamik sidder i anden system-besked efter DYNAMIC_TAIL_SENTINEL.
    assert sys_sha_1 == sys_sha_3
    assert (pref_sha_1, pref_len_1) == (pref_sha_3, pref_len_3)

    # Strukturen er [system(stabil), system(dynamisk hale), user(aktuel tur)].
    assert [m["role"] for m in msgs_1] == ["system", "system", "user"]
    assert [m["role"] for m in msgs_3] == ["system", "system", "user"]
    # Tidsstempel/dynamik ligger i halen, aldrig i det cachede prefix.
    assert "⏰" not in msgs_1[0]["content"]


def test_4b_what_breaks_prompt_prefix_hash_deterministically() -> None:
    """Beviser deterministisk hvad der bryder [system, tools]-præfiksets hash mellem runder."""
    from core.services.turens_vaerktoejer import vaerktoejer_for_turen
    from core.tools.simple_tools import get_tool_definitions

    msgs_flash = vm._build_visible_chat_messages_for_github(
        "hej", session_id=None, provider="deepseek", model="deepseek-v4-flash",
    )
    msgs_pro = vm._build_visible_chat_messages_for_github(
        "hej", session_id=None, provider="deepseek", model="deepseek-v4-pro",
    )
    tools = vaerktoejer_for_turen(get_tool_definitions(), user_message="hej", session_id=None)

    base_sha, _ = ct.prefix_signature(msgs_flash[0]["content"], tools)

    # Brud 1: Model- eller provider-skifte (linjen "You are running as model: ..." i system[0]).
    pro_sha, _ = ct.prefix_signature(msgs_pro[0]["content"], tools)
    assert pro_sha != base_sha

    # Brud 2: Fjernelse af tools (fx finalize-strip på providere uden tool_choice="none"-støtte).
    no_tools_sha, _ = ct.prefix_signature(msgs_flash[0]["content"], [])
    assert no_tools_sha != base_sha

    # Brud 3: Ændring i værktøjs-rækkefølge (selv samme sæt af værktøjer!).
    reordered_sha, _ = ct.prefix_signature(msgs_flash[0]["content"], list(reversed(tools)))
    assert reordered_sha != base_sha

    # Bevarelse på tværs af agentiske følgerunder: append-only exchanges holder
    # hele det forudgående besked-præfiks og [system, tools] byte-identisk.
    adapter = vfa.OpenAICompatFollowupAdapter(provider_id="deepseek")
    base_messages = [
        {"role": "system", "content": msgs_flash[0]["content"]},
        {"role": "user", "content": "tjek filen"},
    ]
    ex1 = ToolExchange(
        text="",
        tool_calls=[{"id": "c1", "type": "function", "function": {"name": "read_file", "arguments": '{"path":"a.py"}'}}],
        results=[ToolResult(tool_call_id="c1", tool_name="read_file", content="x = 1")],
        reasoning_content="tanke 1",
    )
    ex2 = ToolExchange(
        text="",
        tool_calls=[{"id": "c2", "type": "function", "function": {"name": "read_file", "arguments": '{"path":"b.py"}'}}],
        results=[ToolResult(tool_call_id="c2", tool_name="read_file", content="y = 2")],
        reasoning_content="tanke 2",
    )
    round1_msgs = base_messages + adapter._serialize_exchanges([ex1])
    round2_msgs = base_messages + adapter._serialize_exchanges([ex1, ex2])

    sig1, _, _ = ct.message_signatures(round1_msgs)
    sig2, _, _ = ct.message_signatures(round2_msgs)
    assert sig2[: len(sig1)] == sig1, "tidligere runder må være strengt append-only for cache-hit"
