"""G3 provider-adapter tests: capability-styret kontinuitet og failover (MN-003 / MN-004).

Dækker de tre påkrævede akser samt fail-closed uden tavse gæt:
(a) Failover til en provider med svagere capabilities bevarer det den kræver.
(b) En provider der kræver ``reasoning_content`` får det korrekt (både ved
    samme provider og ved kryds-provider failover).
(c) Capability-opslag slår igennem fra ``HarnessProfile``, ikke en hardkodet
    provider- eller model-streng.
(d) Ingen tavse fallbacks: uafklarede capabilities (``unknown``) fejler
    synligt eller rapporteres eksplicit.
"""
from __future__ import annotations

import json
import pytest

from core.services import harness_profile as hp
from core.services import provider_adapter as pa
from core.services import reasoning_continuity as rc
from core.services import visible_followup as vf
from core.services import visible_followup_adapters as vfa
from core.services.harness_profile import HarnessProfile
from core.services.visible_followup_events import ToolExchange, ToolResult


def _custom_profile(**overrides) -> HarnessProfile:
    base = dict(
        id="acme:acme-1",
        version=hp.PROFILE_VERSION,
        provider="acme",
        resolved_model="acme-1",
        api_family="chat-completions",
        native_tools="supported",
        parallel_native="unknown",
        ptc_presentation="none",
        discovery="static",
        reasoning_continuity="unknown",
        max_context=128000,
        effort_policy="unknown",
        canonical_schema_version=hp.CANONICAL_SCHEMA_VERSION,
        cache_policy_version=hp.CACHE_POLICY_VERSION,
        source="test",
        requires_reasoning_replay="not_required",
        reasoning_field="none",
        prompt_cache="unknown",
        stream_resume="unsupported",
        tool_choice_none_honored="unknown",
        usage_in_stream="unknown",
    )
    base.update(overrides)
    return HarnessProfile(**base)


# ── (a) Failover til en provider med svagere capabilities ────────────────────


def test_failover_til_svagere_provider_bevarer_tool_felter_og_stripper_fremmed_reasoning():
    """DeepSeek thinking -> Groq (svagere: ingen reasoning-krav, ingen prefix-cache).

    Groq skal bevare alle kerne- og tool-felter (role, content, tool_calls,
    tool_call_id, name), mens DeepSeeks fremmede reasoning_content og opaque
    signature fjernes og cache-tabet rapporteres eksplicit.
    """
    src = hp.resolve("deepseek", "deepseek-v4-pro")
    dst = hp.resolve("groq", "llama-3.3-70b-versatile")

    messages = [
        {"role": "user", "content": "tjek filen"},
        {
            "role": "assistant",
            "content": "jeg slår det op",
            "reasoning_content": "intern deepseek tanke",
            "signature": "opaque-sig-123",
            "tool_calls": [
                {
                    "id": "call_1",
                    "type": "function",
                    "function": {"name": "read_file", "arguments": '{"path":"a.py"}'},
                }
            ],
        },
        {
            "role": "tool",
            "tool_call_id": "call_1",
            "name": "read_file",
            "content": "print('ok')",
        },
    ]

    adapted = pa.adapt_messages_for_profile(
        messages, target_profile=dst, source_profile=src, has_tools=True, strict=True,
    )

    assert adapted.decision is not None
    assert adapted.decision.allowed is True
    assert adapted.decision.continuity_mode == "degraded"
    assert adapted.decision.cache_invalidated is True
    assert adapted.decision.resume_strategy == "boundary_resample"
    assert "tool_calls" in adapted.decision.preserved_fields
    assert "tool_call_id" in adapted.decision.preserved_fields
    assert "reasoning_content" in adapted.decision.dropped_fields
    assert "prompt_cache_prefix" in adapted.decision.dropped_fields

    # Kernefelter og tool-parring er 100 % bevaret.
    asst = adapted.messages[1]
    assert asst["role"] == "assistant"
    assert asst["content"] == "jeg slår det op"
    assert asst["tool_calls"][0]["id"] == "call_1"
    # Fremmed reasoning og opaque signature må ikke sendes til svagere provider.
    assert "reasoning_content" not in asst
    assert "signature" not in asst
    assert asst[rc.PROVENANCE_KEY] == rc.TRANSLATED

    tool_msg = adapted.messages[2]
    assert tool_msg["role"] == "tool"
    assert tool_msg["tool_call_id"] == "call_1"
    assert tool_msg["name"] == "read_file"
    assert tool_msg["content"] == "print('ok')"


def test_failover_til_ollama_oversaetter_reasoning_felt_og_bevarer_provenance():
    """DeepSeek thinking -> Ollama (optional thinking, ingen prefix-cache).

    Oversætter til Ollamas ``thinking``-felt med eksplicit ``translated``-
    provenance (aldrig ``preserved``), fjerner DeepSeeks ``reasoning_content``
    og ``signature``, og bevarer tool_calls + resultater.
    """
    src = hp.resolve("deepseek", "deepseek-v4-flash")
    dst = hp.resolve("ollama", "deepseek-v4.1-flash:cloud")

    assert dst.native_tools == "supported"
    assert dst.requires_reasoning_replay == "optional"
    assert dst.reasoning_field == "thinking"

    messages = [
        {
            "role": "assistant",
            "content": "henter data",
            "reasoning_content": "jeg tænker først",
            "signature": "foreign-sig",
            "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "ls", "arguments": "{}"}}],
        },
        {"role": "tool", "tool_call_id": "c1", "name": "ls", "content": "README.md"},
    ]

    adapted = pa.adapt_messages_for_profile(
        messages, target_profile=dst, source_profile=src, has_tools=True, strict=True,
    )
    assert adapted.decision is not None
    assert adapted.decision.allowed is True
    assert adapted.decision.continuity_mode == "degraded"
    assert adapted.decision.cache_invalidated is True

    asst = adapted.messages[0]
    assert "reasoning_content" not in asst
    assert "signature" not in asst
    assert asst["thinking"] == "jeg tænker først"
    assert asst[rc.PROVENANCE_KEY] == rc.TRANSLATED
    assert asst["tool_calls"][0]["id"] == "c1"


def test_ollama_compact_exchanges_bevarer_failover_provenance():
    """Regression: OllamaFollowupAdapter._compact_exchanges tabte reasoning_translated."""
    adapter = vfa.OllamaFollowupAdapter()
    ex = ToolExchange(
        text="kører",
        tool_calls=[{"id": "c1", "type": "function", "function": {"name": "bash", "arguments": '{"cmd":"ls"}'}}],
        results=[ToolResult(tool_call_id="c1", tool_name="bash", content="ok")],
        reasoning_content="fremmed tanke",
        reasoning_translated=True,
    )
    serialized = adapter._serialize_exchanges([ex])
    assert serialized[0]["role"] == "assistant"
    assert serialized[0]["reasoning_provenance"] == "translated"
    assert serialized[0]["reasoning_translated"] is True
    assert serialized[0]["thinking"] == "fremmed tanke"


def test_failover_exchanges_genkoerer_aldrig_tools_og_rydder_fremmed_reasoning_for_svagere_maal():
    """adapt_exchanges_for_failover bevarer resultater urørte og tilpasser reasoning."""
    src = hp.resolve("deepseek", "deepseek-v4-pro")
    dst = hp.resolve("groq", "llama-3.3-70b-versatile")
    ex = ToolExchange(
        text="kørte kommando",
        tool_calls=[{"id": "c9", "type": "function", "function": {"name": "bash", "arguments": "{}"}}],
        results=[ToolResult(tool_call_id="c9", tool_name="bash", content="done", status="ok")],
        reasoning_content="deepseek-privat-tanke",
    )
    res = pa.adapt_exchanges_for_failover([ex], source_profile=src, target_profile=dst, strict=True)
    assert res.decision.allowed is True
    assert len(res.exchanges) == 1
    out_ex = res.exchanges[0]
    assert out_ex.results == ex.results
    assert out_ex.tool_calls == ex.tool_calls
    assert out_ex.reasoning_translated is True
    assert out_ex.reasoning_content == ""


def test_failover_til_responses_api_rapporterer_tool_oversaettelse():
    """Chat-completions -> Responses API (openai-codex) angiver eksplicit format-oversættelse."""
    src = hp.resolve("deepseek", "deepseek-v4-flash")
    dst = hp.resolve("openai-codex", "gpt-5.4-mini")

    assert dst.api_family == "responses"
    assert dst.native_tools == "supported"

    decision = pa.evaluate_failover(src, dst, has_tools=True, has_exchanges=True)
    assert decision.allowed is True
    assert "tool_calls->function_call" in decision.translated_fields
    assert "tool_messages->function_call_output" in decision.translated_fields
    assert "call_id" in decision.preserved_fields


def test_failover_blokeret_naar_maal_mangler_native_tools_paa_aktiv_tool_tur():
    """En provider uden native_tools må ikke overtage en aktiv tool-tur."""
    src = hp.resolve("deepseek", "deepseek-v4-flash")
    no_tools_dst = _custom_profile(
        id="plain:text-only",
        provider="plain",
        resolved_model="text-only",
        native_tools="unsupported",
    )
    decision = pa.evaluate_failover(src, no_tools_dst, has_tools=True, has_exchanges=True)
    assert decision.allowed is False
    assert decision.continuity_mode == "blocked"
    with pytest.raises(pa.CapabilityDecisionError) as exc_info:
        pa.evaluate_failover(src, no_tools_dst, has_tools=True, has_exchanges=True, strict=True)
    assert "native_tools" in exc_info.value.missing_capabilities


# ── (b) En provider der kræver reasoning_content får det korrekt ─────────────


def test_provider_der_kraever_reasoning_content_bevarer_eget_og_markerer_tabt():
    """Samme thinking-provider bevarer ægte reasoning og udfylder manglende med lost."""
    profile = hp.resolve("deepseek", "deepseek-v4-pro")
    assert profile.requires_reasoning_replay == "required"
    assert profile.reasoning_field == "reasoning_content"

    msgs = [
        {"role": "assistant", "content": "tur 1", "reasoning_content": "egen tanke"},
        {"role": "user", "content": "videre"},
        {"role": "assistant", "content": "tur 2"},
    ]
    adapted = pa.adapt_messages_for_profile(msgs, target_profile=profile, strict=True)
    assert adapted.messages[0]["reasoning_content"] == "egen tanke"
    assert adapted.messages[0][rc.PROVENANCE_KEY] == rc.PRESERVED
    assert adapted.messages[2]["reasoning_content"] == rc.MISSING_PLACEHOLDER
    assert adapted.messages[2][rc.PROVENANCE_KEY] == rc.LOST
    assert adapted.report.lost == 1
    assert adapted.report.lost_turns == [2]


def test_failover_til_provider_der_kraever_reasoning_content_faar_translated_placeholder():
    """Groq/Ollama -> DeepSeek thinking: målet får gyldigt reasoning_content uden falsk preserved."""
    src = hp.resolve("ollama", "deepseek-v4.1-flash:cloud")
    dst = hp.resolve("deepseek", "deepseek-v4-pro")

    msgs = [
        {"role": "user", "content": "kør testen"},
        {
            "role": "assistant",
            "content": "starter",
            "thinking": "ollamas egen tanke",
            "signature": "ollama-sig",
        },
    ]
    adapted = pa.adapt_messages_for_profile(
        msgs, target_profile=dst, source_profile=src, has_tools=True, strict=True,
    )
    assert adapted.decision is not None
    assert adapted.decision.allowed is True
    assert "reasoning_content" in adapted.decision.preserved_fields

    asst = adapted.messages[1]
    assert asst["reasoning_content"] == rc.TRANSLATED_PLACEHOLDER
    assert asst[rc.PROVENANCE_KEY] == rc.TRANSLATED
    assert "thinking" not in asst
    assert "signature" not in asst
    assert adapted.report.state == rc.TRANSLATED
    assert adapted.report.complete is False


def test_openai_compat_serialize_exchanges_bevarer_translated_provenance():
    """OpenAICompatFollowupAdapter._serialize_exchanges må ikke tabe reasoning_translated."""
    adapter = vfa.OpenAICompatFollowupAdapter(provider_id="deepseek")
    ex = ToolExchange(
        text="kørte",
        tool_calls=[{"id": "c1", "type": "function", "function": {"name": "ls", "arguments": "{}"}}],
        results=[ToolResult(tool_call_id="c1", tool_name="ls", content="ok")],
        reasoning_content=rc.TRANSLATED_PLACEHOLDER,
        reasoning_translated=True,
    )
    serialized = adapter._serialize_exchanges([ex])
    assert serialized[0]["reasoning_provenance"] == "translated"
    assert serialized[0]["reasoning_translated"] is True
    assert serialized[0]["reasoning_content"] == rc.TRANSLATED_PLACEHOLDER


# ── (c) Capability-opslag slår igennem fra profilen, ikke hardkodet streng ───


def test_capability_opslag_slaar_igennem_fra_profil_for_vilkaarlig_provider(monkeypatch):
    """En ny provider med requires_reasoning_replay='required' i profilen får
    reasoning-feltet udfyldt — uden at navnet findes i deepseek_modelnavne."""
    vendor_profile = _custom_profile(
        id="vendor-x:think-1",
        provider="vendor-x",
        resolved_model="think-1",
        reasoning_continuity="native",
        requires_reasoning_replay="required",
        reasoning_field="vendor_thought",
        prompt_cache="prefix",
        usage_in_stream="supported",
        tool_choice_none_honored="supported",
        stream_resume="supported",
    )
    monkeypatch.setattr(hp, "resolve", lambda provider, model: vendor_profile)

    # 1. ensure_continuity skriver i profilens eget reasoning_field ("vendor_thought").
    out, report = rc.ensure_continuity(
        [{"role": "assistant", "content": "hej"}],
        model="think-1",
        provider="vendor-x",
    )
    assert out[0]["vendor_thought"] == rc.MISSING_PLACEHOLDER
    assert "reasoning_content" not in out[0]
    assert report.lost == 1
    assert report.profile_id == "vendor-x:think-1"

    # 2. request_options_for_profile læser alle flags fra profilen (inkl. stream_resume).
    plan = pa.request_options_for_profile(
        vendor_profile, tool_choice="none", has_tools=True, strict=True,
    )
    assert plan.requires_reasoning_replay is True
    assert plan.reasoning_field == "vendor_thought"
    assert plan.include_usage_in_stream is True
    assert plan.supports_prompt_cache is True
    assert plan.strip_tools_on_finalize is False
    assert plan.resume_strategy == "stream_resume"


def test_build_request_stream_options_styres_af_profil_ikke_deepseek_streng(monkeypatch):
    """OpenAICompatFollowupAdapter._build_request slår stream_options op i HarnessProfile."""
    from core.services import cheap_provider_runtime as cpr

    monkeypatch.setattr(
        cpr, "_require_credentials", lambda **kwargs: {"api_key": "stub-not-a-secret"},  # pragma: allowlist secret
    )

    # (1) Non-deepseek provider hvor profilen siger usage_in_stream="supported" -> FÅR stream_options.
    acme_with_usage = _custom_profile(
        id="groq:custom-m",
        provider="groq",
        resolved_model="custom-m",
        usage_in_stream="supported",
    )
    monkeypatch.setattr(hp, "resolve", lambda p, m: acme_with_usage)
    adapter = vfa.OpenAICompatFollowupAdapter(provider_id="groq")
    req = adapter._build_request(
        model="custom-m",
        messages=[{"role": "user", "content": "hej"}],
        tool_definitions=None,
    )
    payload = json.loads(req.data.decode("utf-8"))
    assert payload.get("stream_options") == {"include_usage": True}

    # (2) DeepSeek hvor profilen siger usage_in_stream="unsupported" -> FÅR IKKE stream_options.
    ds_no_usage = _custom_profile(
        id="deepseek:deepseek-v4-flash",
        provider="deepseek",
        resolved_model="deepseek-v4-flash",
        usage_in_stream="unsupported",
    )
    monkeypatch.setattr(hp, "resolve", lambda p, m: ds_no_usage)
    ds_adapter = vfa.OpenAICompatFollowupAdapter(provider_id="deepseek")
    req2 = ds_adapter._build_request(
        model="deepseek-v4-flash",
        messages=[{"role": "user", "content": "hej"}],
        tool_definitions=None,
    )
    payload2 = json.loads(req2.data.decode("utf-8"))
    assert "stream_options" not in payload2


def test_finalize_strip_tools_styres_af_profil_ikke_hardkodet_hvidliste(monkeypatch):
    """stream_visible_followup beholder/fjerner tools på tool_choice='none' ud fra profilen."""
    captured: list[dict] = []

    class _StubAdapter:
        provider_id = "groq"

        def stream_followup(self, **kwargs):
            captured.append(kwargs)
            return iter(())

    monkeypatch.setitem(vf._ADAPTERS, "groq", _StubAdapter())
    tools = [{"type": "function", "function": {"name": "ls", "parameters": {}}}]

    # Profil siger tool_choice_none_honored="supported" for groq -> tools BEHOLDES.
    monkeypatch.setattr(
        hp, "resolve",
        lambda p, m: _custom_profile(provider=p, resolved_model=m, tool_choice_none_honored="supported"),
    )
    list(vf.stream_visible_followup(
        provider="groq", model="m1", base_messages=[], exchanges=[],
        tool_definitions=tools, tool_choice="none",
    ))
    assert captured[-1]["tool_definitions"] == tools

    # Profil siger tool_choice_none_honored="unsupported" -> tools FJERNES fysisk.
    monkeypatch.setattr(
        hp, "resolve",
        lambda p, m: _custom_profile(provider=p, resolved_model=m, tool_choice_none_honored="unsupported"),
    )
    list(vf.stream_visible_followup(
        provider="groq", model="m1", base_messages=[], exchanges=[],
        tool_definitions=tools, tool_choice="none",
    ))
    assert captured[-1]["tool_definitions"] is None


# ── (d) Ingen tavse fallbacks ved ukendte capabilities ───────────────────────


def test_ukendt_profil_fejler_synligt_i_failover_og_adapt():
    """Kan profilen ikke afgøre capabilities, må adapteren ikke gætte."""
    src = hp.resolve("deepseek", "deepseek-v4-flash")
    unknown_dst = hp.resolve("findes-ikke", "ukendt-model")

    decision = pa.evaluate_failover(src, unknown_dst, has_tools=True, has_exchanges=True, strict=False)
    assert decision.allowed is False
    assert decision.continuity_mode == "blocked"
    assert "api_family" in decision.unresolved_capabilities
    assert "requires_reasoning_replay" in decision.unresolved_capabilities
    assert "native_tools" in decision.unresolved_capabilities
    assert "stream_resume" in decision.unresolved_capabilities

    with pytest.raises(pa.CapabilityDecisionError) as exc_info:
        pa.evaluate_failover(src, unknown_dst, has_tools=True, has_exchanges=True, strict=True)
    assert "api_family" in exc_info.value.missing_capabilities

    with pytest.raises(pa.CapabilityDecisionError):
        pa.adapt_messages_for_profile(
            [{"role": "assistant", "content": "hej"}],
            target_profile=unknown_dst,
            strict=True,
        )


def test_ukendt_model_paa_thinking_provider_gaettes_ikke_ved_strict():
    """En ukendt model på deepseek har requires_reasoning_replay='unknown' — aldrig et gæt."""
    p = hp.resolve("deepseek", "en-ukendt-ny-model")
    assert p.requires_reasoning_replay == "unknown"

    with pytest.raises(pa.CapabilityDecisionError) as exc_info:
        rc.ensure_continuity(
            [{"role": "assistant", "content": "hej"}],
            model="en-ukendt-ny-model",
            provider="deepseek",
            strict_unknown=True,
        )
    assert "requires_reasoning_replay" in exc_info.value.missing_capabilities

    # Ikke-strict rapporterer stadig uafklaringen eksplicit i ContinuityReport.
    _, report = rc.ensure_continuity(
        [{"role": "assistant", "content": "hej"}],
        model="en-ukendt-ny-model",
        provider="deepseek",
        strict_unknown=False,
    )
    assert report.capability_unknown is True
    assert report.as_dict()["capability_unknown"] is True


def test_pick_og_select_failover_afviser_uafklaret_maal_synligt(monkeypatch):
    """plan_failover_target og select_failover_plan afviser ukendte kandidater synligt."""
    src = hp.resolve("deepseek", "deepseek-v4-flash")
    unknown_cand = hp.resolve("findes-ikke", "x")
    good_cand = hp.resolve("groq", "llama-3.3-70b-versatile")

    chosen, evaluated = pa.select_failover_plan(
        src, [unknown_cand, good_cand], has_tools=True, has_exchanges=True,
    )
    assert len(evaluated) == 2
    assert evaluated[0].allowed is False
    assert "api_family" in evaluated[0].unresolved_capabilities
    assert chosen is not None
    assert chosen.target_profile.provider == "groq"

    # Hvis selve fallback-målet i visible_followup pludselig resolver til ukendt profil,
    # må pick_failover_target IKKE gætte — den skal returnere None.
    monkeypatch.setattr(
        hp, "resolve",
        lambda p, m: unknown_cand if p == vf._FAILOVER_FALLBACK_PROVIDER else src,
    )
    plan = vf.plan_failover_target("deepseek", "deepseek-v4-flash")
    assert plan.allowed is False
    assert plan.unresolved_capabilities
    assert vf.pick_failover_target("deepseek", "deepseek-v4-flash") is None
