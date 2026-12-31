from __future__ import annotations

import json
import logging
import re

logger = logging.getLogger(__name__)
from datetime import UTC, datetime
from typing import Iterator

from urllib import error as urllib_error
from urllib import request as urllib_request

from core.auth.copilot_oauth import get_copilot_oauth_truth
from core.auth.copilot_session import get_copilot_session_token  # noqa: F401
from core.services.cheap_provider_runtime import (
    list_provider_models as list_live_provider_models,
    supported_cheap_providers,
)
from core.services.non_visible_lane_execution import (  # noqa: F401
    _github_copilot_request_headers,
    _load_github_copilot_token,
    _post_github_copilot_chat_completion,
    fetch_github_copilot_models,
)
from core.services.prompt_contract import build_visible_chat_prompt_assembly
from core.services.prompt_dynamic_tail_layout import move_query_memory_to_tail_end
from core.services.run_message_provenance import (
    current_message_for_model, current_run_source_notice,
)
from core.runtime.provider_router import resolve_provider_router_target
from core.runtime.settings import load_settings
from core.runtime.provider_router import load_provider_router_registry

# Boy-scout split (2026-07-07): value classes, observe helpers, SSE/util helpers,
# prompt/continuity builders, the per-provider adapters (openai/codex/copilot/
# openai-compat + ollama) and auth/probe/readiness helpers were extracted to
# sibling modules and are re-exported here so ``core.services.visible_model``
# stays the single import surface (blast 37). CRITICAL: the value classes are
# re-exported verbatim (SAME class objects) because never-reloaded consumers
# isinstance-check them — see the sibling docstrings + tests/conftest.py
# class-identity anchor. The adapter modules import the two prompt-input builders
# below from THIS module, so they are imported at the BOTTOM of this file (after
# those builders are defined) to avoid an import cycle.
from core.services.visible_model_types import (  # noqa: F401
    VisibleModelDelta,
    VisibleModelReasoningDelta,
    VisibleModelRateLimited,
    VisibleModelResult,
    VisibleModelStreamCancelled,
    VisibleModelStreamDone,
    VisibleModelToolCalls,
)
from core.services.visible_model_observe import (  # noqa: F401
    _observe_content_empty_thinking_fallback,
    _observe_malformed_stream_payload,
    _observe_visible_provider_error,
    _reasoning_fallback_text,
    _strip_thinking_delimiters,
)
from core.services.visible_model_sse import (  # noqa: F401
    OPENAI_TEXT_PRICING_PER_1M_TOKENS,
    _calculate_openai_cost_usd,
    _chat_completion_stream_is_terminal,
    _chunk_text,
    _estimate_tokens,
    _extract_chat_completion_delta,
    _extract_chat_completion_reasoning,
    _finalize_openai_tool_calls,
    _iter_sse_events,
    _merge_openai_tool_call_deltas,
    _parse_utc,
)
from core.services.visible_model_prompt import (  # noqa: F401
    _capability_continuity_instruction,
    _capability_instruction,
    _growth_support_signal_instruction,
    _private_support_signal_instruction,
    _retained_memory_support_signal_instruction,
    _self_model_support_signal_instruction,
    _temporal_support_signal_instruction,
    _visible_continuity_instruction,
    _visible_session_continuity_instruction,
    _visible_work_instruction,
    visible_capability_continuity_summary,
    visible_continuity_summary,
    visible_session_continuity_summary,
)



# ── WS5: deepseek-v4-pro cost-gate (owner + visible-lane only) ──────────────
# v4-pro er ~3× dyrere pr. token end v4-flash. Politik (spec 2026-07-13, WS5):
# pro må KUN bruges i visible lane, KUN for owner (Bjørn), og KUN når runtime-
# kill-switch-flaget ``visible_v4pro_enabled`` er tændt. Alt andet → v4-flash.
# FAIL-SAFE: default = pro IKKE brugt (nedgradér til flash), så kost aldrig kan
# lække — hverken ved manglende flag, ikke-owner-tur, eller læsefejl.
_V4PRO_ENABLE_FLAG = "visible_v4pro_enabled"
_V4PRO_FALLBACK_MODEL = "deepseek-v4-flash"


def _model_is_deepseek_pro_tier(model: str) -> bool:
    """True hvis modellen er den dyre deepseek-pro/reasoner-pro-tier.

    Matcher ``deepseek-v4-pro`` og enhver pro-variant, men IKKE ``deepseek-v4-flash``,
    ``deepseek-chat`` eller ``deepseek-reasoner`` (sidstnævnte er en flash-thinking-alias,
    ikke pro-tier — jf. WS4)."""
    normalized = str(model or "").strip().lower()
    if not normalized:
        return False
    return "pro" in normalized


def _turn_is_owner_scoped() -> bool:
    """Er den aktuelle tur owner-scoped (Bjørn)? Self-safe → False ved fejl."""
    try:
        from core.identity.workspace_context import current_user_id
        from core.services.security_guard import is_owner
        uid = current_user_id()
        return bool(uid) and is_owner(uid)
    except Exception:
        return False


def gate_visible_model_tier(
    provider: str, model: str, *, is_owner: bool | None = None
) -> str:
    """WS5-gate: nedgradér deepseek-v4-pro → v4-flash medmindre (a) kill-switch-
    flaget er tændt OG (b) turen er owner-scoped. Fail-safe: enhver usikkerhed
    (flag af, ikke-owner, læsefejl) → flash. Returnerer den (evt. nedgraderede)
    model. Ikke-deepseek eller ikke-pro-tier passerer uændret igennem."""
    if str(provider or "").strip().lower() != "deepseek":
        return model
    if not _model_is_deepseek_pro_tier(model):
        return model

    try:
        from core.runtime.db_core import get_runtime_state_bool
        flag_on = get_runtime_state_bool(_V4PRO_ENABLE_FLAG, False)
    except Exception:
        flag_on = False

    owner = _turn_is_owner_scoped() if is_owner is None else bool(is_owner)

    if flag_on and owner:
        return model

    logger.info(
        "WS5 v4-pro gate: nedgraderer %s → %s (flag_on=%s owner=%s)",
        model, _V4PRO_FALLBACK_MODEL, flag_on, owner,
    )
    return _V4PRO_FALLBACK_MODEL


def _configured_provider_models(provider: str) -> list[str]:
    normalized_provider = str(provider or "").strip()
    if not normalized_provider:
        return []

    registry = load_provider_router_registry()
    models: list[str] = []
    seen: set[str] = set()
    for item in registry.get("models") or []:
        if not bool(item.get("enabled", True)):
            continue
        if str(item.get("provider") or "").strip() != normalized_provider:
            continue
        model = str(item.get("model") or "").strip()
        if not model or model in seen:
            continue
        seen.add(model)
        models.append(model)
    models.sort()
    return models


def available_provider_models(*, provider: str, auth_profile: str = "") -> dict[str, object]:
    normalized_provider = str(provider or "").strip()
    normalized_profile = str(auth_profile or "").strip()
    cheap_providers = {
        str(item.get("provider") or "").strip()
        for item in supported_cheap_providers()
    }
    if not normalized_provider:
        return {
            "provider": "",
            "auth_profile": normalized_profile,
            "source": "missing-provider",
            "status": "missing-provider",
            "models": [],
        }

    if normalized_provider == "ollama":
        data = available_ollama_models_for_visible_target()
        return {
            "provider": normalized_provider,
            "auth_profile": "",
            "source": "provider-live",
            "status": str(data.get("status") or "unknown"),
            "base_url": str(data.get("base_url") or ""),
            "models": [
                {
                    "id": str(item.get("name") or "").strip(),
                    "label": str(item.get("name") or "").strip(),
                    "family": str(item.get("family") or "").strip(),
                    "parameter_size": str(item.get("parameter_size") or "").strip(),
                    "quantization_level": str(
                        item.get("quantization_level") or ""
                    ).strip(),
                }
                for item in data.get("models", [])
                if isinstance(item, dict) and str(item.get("name") or "").strip()
            ],
        }

    if normalized_provider == "github-copilot":
        profile = normalized_profile or load_settings().visible_auth_profile or "default"
        oauth_truth = get_copilot_oauth_truth(profile=profile)
        has_real_credentials = bool(oauth_truth.get("has_real_credentials", False))
        oauth_state = str(oauth_truth.get("oauth_state") or "")

        if not has_real_credentials or oauth_state != "real-stored":
            return {
                "provider": normalized_provider,
                "auth_profile": profile,
                "source": "provider-live",
                "status": "auth-not-ready",
                "models": [],
            }

        models = fetch_github_copilot_models(profile=profile)
        return {
            "provider": normalized_provider,
            "auth_profile": profile,
            "source": "provider-live",
            "status": "ready" if models else "unavailable",
            "models": [
                {
                    "id": item,
                    "label": item,
                }
                for item in models
                if str(item).strip()
            ],
        }

    if normalized_provider in cheap_providers:
        return list_live_provider_models(
            provider=normalized_provider,
            auth_profile=normalized_profile,
        )

    configured_models = _configured_provider_models(normalized_provider)
    return {
        "provider": normalized_provider,
        "auth_profile": normalized_profile,
        "source": "configured-targets",
        "status": "configured-only" if configured_models else "unconfigured",
        "models": [
            {
                "id": item,
                "label": item,
            }
            for item in configured_models
        ],
    }


def _stempl_afsendt_inbox(message: str, session_id: str | None) -> None:
    """Koerer lige foer selve modelkaldet: stempl de indbakkeposter der stod i den prompt der nu sendes."""
    try:
        from core.services import inbox_vist
        inbox_vist.stempl_afsendt(message, session_id=session_id)
    except Exception:  # en bogfoeringsfejl maa aldrig forhindre et modelkald
        logger.warning("visible_model: kunne ikke stemple afsendt indbakke", exc_info=True)


def execute_visible_model(
    *, message: str, provider: str, model: str, session_id: str | None = None,
    thinking_mode: str | None = None,
) -> VisibleModelResult:
    from core.services.visible_model_fence_seam import RoutineFenceDenied, assert_request_allowed
    assert_request_allowed(session_id=session_id)
    _stempl_afsendt_inbox(message, session_id)
    from core.services.deepseek_modelnavne import kanoniser_model
    model = kanoniser_model(provider, model)
    # WS5: enforce v4-pro cost-gate at the execution seam (fail-safe → flash).
    model = gate_visible_model_tier(provider, model)
    if provider == "openai":
        return _execute_openai_model(
            message=message, model=model, session_id=session_id
        )
    if provider == "openai-codex":
        return _execute_openai_codex_model(
            message=message, model=model, session_id=session_id
        )
    if provider == "ollama":
        return _execute_ollama_model(
            message=message, model=model, session_id=session_id
        )
    if provider == "github-copilot":
        return _execute_github_copilot_visible_model(
            message=message, model=model, session_id=session_id
        )
    if provider == "phase1-runtime":
        return _execute_phase1_model(message=message, provider=provider, model=model)

    # Fallback: openai-chat-compatible providers (groq, nvidia-nim, openrouter,
    # mistral, sambanova, opencode) — dispatch via cheap_provider_runtime's
    # _execute_openai_compatible_chat so visible lane can use them too.
    try:
        from core.services.cheap_provider_runtime import (
            _OPENAI_COMPATIBLE_PROVIDERS,
            _execute_openai_compatible_chat,
            provider_runtime_defaults,
        )
        if provider in _OPENAI_COMPATIBLE_PROVIDERS:
            _extra = None
            if provider == "deepseek" and thinking_mode:
                from core.services.cheap_provider_runtime_adapters import (
                    deepseek_request_for_thinking_mode,
                )
                model, _extra = deepseek_request_for_thinking_mode(
                    model, thinking_mode
                )
            result, _tool_calls = _run_openai_compatible_visible(
                provider=provider,
                model=model,
                message=message,
                session_id=session_id,
                extra_body=_extra,
            )
            return result
    except RoutineFenceDenied:
        raise
    except Exception as exc:
        raise ValueError(
            f"Visible model dispatch failed for {provider}/{model}: {exc}"
        ) from exc

    raise ValueError(f"Unsupported visible model provider: {provider}")


def stream_visible_model(
    *,
    message: str,
    provider: str,
    model: str,
    session_id: str | None = None,
    controller=None,
    thinking_mode: str = "think",
) -> Iterator[VisibleModelDelta | VisibleModelStreamDone]:
    """Fælles søm for alle udbydere (Continuity-v1 §5 + §9).

    Måler forsøget udefra og kvitterer for wake-up-manifestet, men KUN ved
    gyldig afslutning (``VisibleModelStreamDone``). Et første delta lukker ikke
    en leverance: en stream der brydes midtvejs, afbrydes eller fejler lader
    hændelserne stå til næste forsøg."""
    from core.services import turn_spans

    attempt, token = turn_spans.begin()
    outcome = "abandoned"
    try:
        for item in _stream_visible_model_routed(
            message=message, provider=provider, model=model, session_id=session_id,
            controller=controller, thinking_mode=thinking_mode,
        ):
            turn_spans.note_event(
                attempt, has_text=isinstance(item, VisibleModelDelta) and bool(item.delta),
            )
            if isinstance(item, VisibleModelStreamDone):
                outcome = "done"
                # Recovery discards provider prose. Proposed calls still await approval.
                from core.services.visible_runs_sections.first_pass_action import recovering
                if not recovering(provider, session_id):
                    _confirm_wakeup_for_attempt(attempt, item, session_id)
            yield item
    except VisibleModelStreamCancelled:
        outcome = "cancelled"
        raise
    except Exception:
        outcome = "error"
        raise
    finally:
        turn_spans.finish(attempt, outcome=outcome, session_id=session_id)
        turn_spans.release(token)


def _confirm_wakeup_for_attempt(attempt, done: VisibleModelStreamDone, session_id: str | None) -> None:
    """Kvittér for det manifest forsøgets assembly bar — men kun hvis adapteren SÅ
    providerens egen terminale markør (``completion_confirmed``). En stream der
    blot sluttede, en afkortet tekst, et lokalt reservesvar og en fortsættelse
    der fejlede tæller ikke: en gentaget digest koster intet, en tabt hændelse
    koster det hele. ``finish_reason`` er UI-udfaldet og bruges ikke her."""
    manifest = attempt.manifest
    if manifest is None:
        return
    # Manifestet hører til en bestemt session. Et manifest for s2 i et forsøg på s1 må
    # aldrig flytte s2 (Codex' modprøve): sammenlign med samme normalisering som
    # session_wakeup bruger.
    if manifest.session_id != str(session_id or "_default"):
        logger.warning(
            "wake-up manifest for session %s afvist i forsøg på session %s",
            manifest.session_id, session_id or "_default",
        )
        return
    if not getattr(done.result, "completion_confirmed", False):
        return
    try:
        from core.services.inference_identity import current_identity
        from core.services.run_autonomy_context import current_round_key, current_run_id
        from core.services.session_wakeup import confirm_delivery

        confirm_delivery(
            manifest,
            attempt_id=current_identity().get("attempt_id", ""),
            run_id=current_run_id() or "",
            round_key=current_round_key() or "",
        )
    except Exception:  # kvittering er bogføring; den må ikke vælte et gyldigt svar
        logger.warning("wake-up delivery confirm failed", exc_info=True)


def _stream_visible_model_routed(
    *,
    message: str,
    provider: str,
    model: str,
    session_id: str | None = None,
    controller=None,
    thinking_mode: str = "think",
) -> Iterator[VisibleModelDelta | VisibleModelStreamDone]:
    from core.services.routine_visible_fence import assert_model_round_allowed
    assert_model_round_allowed(session_id=session_id)
    _stempl_afsendt_inbox(message, session_id)
    from core.services.deepseek_modelnavne import kanoniser_model
    model = kanoniser_model(provider, model)
    # WS5: enforce v4-pro cost-gate at the streaming seam (fail-safe → flash).
    model = gate_visible_model_tier(provider, model)
    if provider == "openai":
        yield from _stream_openai_model(
            message=message,
            model=model,
            session_id=session_id,
            controller=controller,
        )
        return
    if provider == "openai-codex":
        yield from _stream_openai_codex_model(
            message=message,
            model=model,
            session_id=session_id,
            controller=controller,
        )
        return
    if provider == "ollama":
        yield from _stream_ollama_model(
            message=message,
            model=model,
            session_id=session_id,
            controller=controller,
            thinking_mode=thinking_mode,
        )
        return
    if provider == "github-copilot":
        yield from _stream_github_copilot_model(
            message=message,
            model=model,
            session_id=session_id,
            controller=controller,
        )
        return

    # openai-compat providers (deepseek, opencode, groq, openrouter, nvidia-nim,
    # mistral, sambanova) — native SSE streaming via /chat/completions.
    # Yields tokens as they arrive and surfaces tool_calls before the done
    # event so working_step reaches the user instantly.
    from core.services.cheap_provider_runtime import _OPENAI_COMPATIBLE_PROVIDERS
    if provider in _OPENAI_COMPATIBLE_PROVIDERS:
        yield from _stream_openai_compatible_model(
            provider=provider,
            model=model,
            message=message,
            session_id=session_id,
            controller=controller,
            thinking_mode=thinking_mode,
        )
        return

    result = execute_visible_model(
        message=message,
        provider=provider,
        model=model,
        session_id=session_id,
    )
    for chunk in _chunk_text(result.text):
        yield VisibleModelDelta(delta=chunk)
    yield VisibleModelStreamDone(result=result)


def available_ollama_models_for_visible_target() -> dict[str, object]:
    visible_target = resolve_provider_router_target(lane="visible")
    local_target = resolve_provider_router_target(lane="local")
    target = (
        visible_target
        if str(visible_target.get("provider") or "").strip() == "ollama"
        else local_target
    )
    base_url = str(target.get("base_url") or "").strip() or "http://127.0.0.1:11434"
    checked_at = datetime.now(UTC).isoformat()
    req = urllib_request.Request(f"{base_url.rstrip('/')}/api/tags", method="GET")
    try:
        with urllib_request.urlopen(req, timeout=5) as response:
            data = json.loads(response.read().decode("utf-8"))
        models = [
            {
                "name": str(item.get("name") or "").strip(),
                "family": str(item.get("details", {}).get("family") or "").strip(),
                "parameter_size": str(
                    item.get("details", {}).get("parameter_size") or ""
                ).strip(),
                "quantization_level": str(
                    item.get("details", {}).get("quantization_level") or ""
                ).strip(),
            }
            for item in data.get("models", [])
            if isinstance(item, dict) and str(item.get("name") or "").strip()
        ]
        return {
            "active": True,
            "provider": "ollama",
            "base_url": base_url,
            "status": "ready",
            "checked_at": checked_at,
            "models": models,
        }
    except urllib_error.HTTPError as exc:
        return {
            "active": True,
            "provider": "ollama",
            "base_url": base_url,
            "status": f"http-{exc.code}",
            "checked_at": checked_at,
            "models": [],
        }
    except urllib_error.URLError:
        return {
            "active": True,
            "provider": "ollama",
            "base_url": base_url,
            "status": "unreachable",
            "checked_at": checked_at,
            "models": [],
        }


def _build_visible_input(
    message: str,
    *,
    session_id: str | None,
    provider: str = "",
    model: str = "",
    caller_phase: str = "initial",
) -> list[dict]:
    # Resolve actual provider/model from router if not supplied
    actual_provider = provider
    actual_model = model
    if not actual_provider or not actual_model:
        target = resolve_provider_router_target(lane="visible")
        actual_provider = actual_provider or str(target.get("provider", ""))
        actual_model = actual_model or str(target.get("model", ""))
    assembly = _build_visible_prompt_assembly(
        provider=actual_provider,
        model=actual_model,
        user_message=message,
        session_id=session_id,
        caller_phase=caller_phase,
    )
    instruction, dynamic_tail = _split_dynamic_tail(assembly.text)
    from core.services.visible_chat_pragmatics import build_chat_mode_dynamic_tail
    # Brugerprofil, aktuelle tonesignaler og render-affordances er bevidst
    # cache-sene. DeepSeek skal se samme byte-identiske systempræfiks på tværs
    # af brugere og ture; kun systemhalen lige før den aktuelle user må ændre sig.
    dynamic_tail = build_chat_mode_dynamic_tail(
        dynamic_tail, message=message, session_id=session_id,
    )
    dynamic_tail = move_query_memory_to_tail_end(dynamic_tail)
    model_message = current_message_for_model(message)
    source_notice = current_run_source_notice()
    if source_notice:
        instruction = f"{instruction}\n\n{source_notice}" if instruction else source_notice
    if not instruction:
        return [
            {
                "role": "user",
                "content": [{"type": "input_text", "text": model_message}],
            }
        ]

    items: list[dict] = [
        {
            "role": "system",
            "content": [{"type": "input_text", "text": instruction}],
        },
    ]

    # Inject structured transcript as proper multi-turn messages
    # so the model sees actual conversation history, not flat text.
    _last_tm = assembly.transcript_messages[-1] if assembly.transcript_messages else None
    if assembly.transcript_messages:
        for tmsg in assembly.transcript_messages:
            role = tmsg.get("role", "user")
            content = tmsg.get("content", "")
            if content:
                if tmsg is _last_tm and _is_current_user_turn(tmsg, message):
                    content = model_message
                # Historik-ekspansion (paste-store): en HISTORISK besked kan bære en
                # [paste:<id>]-reference (composer-eksternalisering) — ekspandér den til
                # fuld tekst så modellen ser hvad brugeren pastede (default ON, degradér
                # ved ukendt id, aldrig kast). Kun bruger-beskeder bærer paste-refs.
                if role == "user" and "[paste:" in content:
                    try:
                        from core.services.paste_store import project_paste_for_model
                        content = project_paste_for_model(content)
                    except Exception:
                        pass
                item = {
                    "role": role,
                    "content": [{"type": "input_text", "text": content}],
                }
                if caller_phase == "post_tool" and role == "assistant":
                    from core.services.post_tool_history import bind_history
                    item = bind_history(item, tmsg, provider=actual_provider, model=actual_model)
                items.append(item)

    # The user message is persisted to DB before the run starts, so it is
    # already the last entry in transcript_messages. Only append explicitly
    # when the transcript is empty or ends with an assistant turn.
    if not _is_current_user_turn(_last_tm, message):
        items.append({
            "role": "user",
            "content": [{"type": "input_text", "text": model_message}],
        })

    _insert_typed_system_tail_before_current_user(items, dynamic_tail)
    from core.services import turn_spans
    turn_spans.note_request(items)

    # Cache-sonde (slukket; touch /tmp/jarvis-msgdump). Sammenligner denne turs
    # beskeds-array med forrige turs og printer hvor langt det byte-identiske
    # prefix rækker. Nødvendig fordi de mistænkte sektioner muterer på minut-
    # skala — to assemblies bygget i træk ser ens ud, to rigtige ture gør ikke.
    try:
        from core.services.prompt_cache_probe import probe
        probe(items, session_id=session_id or "", source="ollama-input")
    except Exception:
        pass

    return items


def _giv_modellen_oejne(messages: list[dict], *, session_id: str | None,
                        model: str) -> None:
    """Sæt billed-blokke på den sidste user-besked. Self-safe: fejl → uændret."""
    try:
        if not messages or not session_id:
            return
        from core.services.vision_backend import model_can_see
        if not model_can_see(model):
            return
        sidste = None
        for m in reversed(messages):
            if m.get("role") == "user":
                sidste = m
                break
        if sidste is None or not isinstance(sidste.get("content"), str):
            return
        from core.services.attachment_blocks import AttachmentImageUnavailable, image_content_blocks
        from core.services.chat_sessions import latest_user_content_json
        try:
            blokke = image_content_blocks(latest_user_content_json(session_id), session_id=session_id)
        except AttachmentImageUnavailable:
            logger.warning("visible: attachment image unavailable for current session")
            sidste["content"] += "\n\n[Et vedhæftet billede kunne ikke åbnes. Bed brugeren vedhæfte det igen.]"
            return
        if not blokke:
            return
        sidste["content"] = [{"type": "text", "text": sidste["content"]}, *blokke]
        logger.info("visible: %d billede(r) lagt direkte i konteksten (%s ser selv)",
                    len(blokke), model)
    except Exception:
        logger.warning("kunne ikke give modellen øjne", exc_info=True)


def _build_visible_chat_messages_for_github(
    message: str,
    *,
    session_id: str | None,
    provider: str = "github-copilot",
    model: str = "",
) -> list[dict[str, str]]:
    """Build OpenAI chat-completions messages for the visible lane.

    Despite the historical name, this helper now serves all OpenAI-compat
    visible providers — github-copilot, opencode, groq, openrouter, mistral,
    nvidia-nim, sambanova. Pass the actual ``provider`` so the prompt
    assembly can reflect it in model-awareness lines and provider-specific
    tweaks (e.g. compact mode for ollama, which is dispatched separately).
    """
    assembly = _build_visible_prompt_assembly(
        provider=provider,
        model=model,
        user_message=message,
        session_id=session_id,
    )
    instruction, dynamic_tail = _split_dynamic_tail(assembly.text)
    from core.services.visible_chat_pragmatics import build_chat_mode_dynamic_tail
    dynamic_tail = build_chat_mode_dynamic_tail(
        dynamic_tail, message=message, session_id=session_id,
    )
    dynamic_tail = move_query_memory_to_tail_end(dynamic_tail)
    model_message = current_message_for_model(message)
    source_notice = current_run_source_notice()
    if source_notice:
        instruction = f"{instruction}\n\n{source_notice}" if instruction else source_notice
    if not instruction:
        return [
            {"role": "user", "content": model_message},
        ]
    messages: list[dict[str, str]] = [
        {"role": "system", "content": instruction},
    ]
    # Inject structured transcript as proper multi-turn messages
    _last_tm = assembly.transcript_messages[-1] if assembly.transcript_messages else None
    if assembly.transcript_messages:
        for tmsg in assembly.transcript_messages:
            role = tmsg.get("role", "user")
            content = tmsg.get("content", "")
            if content:
                if tmsg is _last_tm and _is_current_user_turn(tmsg, message):
                    content = model_message
                msg_dict: dict[str, str] = {"role": role, "content": content}
                # Thinking-mode replay (Deepseek v4-flash/v4-pro): prior
                # assistant turns must carry reasoning_content if produced.
                # _build_structured_transcript_messages threader feltet ind
                # på dict'en når det findes i chat_messages-tabellen.
                if role == "assistant":
                    r_content = str(tmsg.get("reasoning_content") or "").strip()
                    if r_content:
                        msg_dict["reasoning_content"] = r_content
                messages.append(msg_dict)
    # Hallucination guard: injectér memory for faktuelle spørgsmål
    if not _member_context_user_id():
        try:
            from core.services.hallucination_guard import inject_memory_into_prompt
            messages = inject_memory_into_prompt(message, messages)
        except Exception:
            logger.warning("hallucination_guard inject failed", exc_info=True)

    # The current user message is persisted before prompt assembly and is therefore
    # already the transcript's final user turn. Appending it unconditionally created
    # the exact duplicate observed in production.
    if not _is_current_user_turn(_last_tm, message):
        messages.append({"role": "user", "content": model_message})

    _insert_system_tail_before_current_user(messages, dynamic_tail)
    from core.services import turn_spans
    turn_spans.note_request(messages)

    # ── Hans egne øjne (6/9-2026) ────────────────────────────────────────
    # Billeder på DENNE tur lægges ind som rigtige indholdsblokke, når den
    # model der svarer selv kan se. Uden det kunne han kun se et skærmbillede
    # ved selv at kalde `read_attachment` — altså ved at vide at der var noget
    # at kigge på og bede om det. Nu ligger det i konteksten som for et
    # menneske der får en skærm vist.
    #
    # KUN den sidste besked røres, så det stabile præfiks er uberørt og
    # cachen intakt. Kan modellen ikke se, sker der ingenting og
    # vision-vejen står som før.
    _giv_modellen_oejne(messages, session_id=session_id, model=model)

    # Cache-sonde (slukket; touch /tmp/jarvis-msgdump). DETTE er deepseek-stien
    # — sonden skal sidde efter hale-splittet, så den måler præcis det array der
    # sendes. Se prompt_cache_probe for hvorfor to kald i træk ikke kan afsløre
    # bruddet: de mistænkte sektioner muterer på minut-skala, ikke sekund-skala.
    try:
        from core.services.prompt_cache_probe import probe
        probe(messages, session_id=session_id or "", source="openai-compat")
    except Exception:
        pass

    return messages


def _split_dynamic_tail(instruction: str) -> tuple[str, str]:
    """Separate volatile runtime instructions without changing their role."""
    from core.services.prompt_contract import DYNAMIC_TAIL_SENTINEL

    text = str(instruction or "")
    index = text.find(DYNAMIC_TAIL_SENTINEL)
    if index < 0:
        return text, ""
    return (
        text[:index].rstrip(),
        text[index + len(DYNAMIC_TAIL_SENTINEL):].strip(),
    )


def _is_current_user_turn(message: dict | None, current_text: str) -> bool:
    """Match the persisted current turn, not merely any user-role runtime item."""
    if not message or message.get("role") != "user":
        return False
    persisted = " ".join(str(message.get("content") or "").split())
    # Historical transcript rows now carry an immutable absolute timestamp.
    # The current user turn is persisted before assembly, so match it after
    # removing exactly one renderer-owned prefix; otherwise both visible
    # builders append the same current turn a second time.
    persisted = re.sub(
        r"^\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}\] ", "", persisted, count=1,
    )
    current = " ".join(str(current_text or "").split())
    if not current:
        return persisted == current
    # Multi-user transcript rendering may prefix the display name ("Bjørn: ...").
    return persisted == current or persisted.endswith(f": {current}")


def _insert_system_tail_before_current_user(
    messages: list[dict[str, str]], tail: str
) -> None:
    """Keep volatile prompt sections cache-late while preserving system attribution."""
    if not tail:
        return
    for index in range(len(messages) - 1, -1, -1):
        if messages[index].get("role") == "user":
            messages.insert(index, {"role": "system", "content": tail})
            return
    messages.append({"role": "system", "content": tail})


def _insert_typed_system_tail_before_current_user(items: list[dict], tail: str) -> None:
    if not tail:
        return
    item = {
        "role": "system",
        "content": [{"type": "input_text", "text": tail}],
    }
    for index in range(len(items) - 1, -1, -1):
        if items[index].get("role") == "user":
            items.insert(index, item)
            return
    items.append(item)


def _visible_system_instruction_for_provider(
    *, provider: str, model: str, user_message: str, session_id: str | None
) -> str | None:
    assembly = _build_visible_prompt_assembly(
        provider=provider, model=model, user_message=user_message,
        session_id=session_id,
    )
    return assembly.text or None


def _member_context_user_id() -> str:
    """Known non-owner (or unknown nonempty id): never use the owner prompt."""
    from core.identity.workspace_context import current_user_id
    uid = str(current_user_id() or "").strip()
    if not uid:
        return ""
    from core.identity.users import find_user_by_discord_id
    user = find_user_by_discord_id(uid)
    if user is None:
        # Kanonisk id (users.user_id) — rutine- og indbakkelaget binder med det.
        # Rollen afgoer grenen: en kanonisk PARTNER er et medlem, ikke en ukendt.
        rolle = _canonical_user_role(uid)
        if rolle == "owner":
            return ""
        return uid
    return uid if user.role != "owner" else ""


def _canonical_user_role(uid: str) -> str:
    """Rollen for et kanonisk ``users.user_id`` — "" naar den ikke kan bevises.

    MAALT 28/12-2026: morgenbrief-rutinen (ejet af en partner) bar partnerens
    kanoniske id. ``_member_context_user_id`` slog kun op paa Discord-id og
    behandlede derfor partneren som et ukendt medlem; ``build_member_prompt``
    slog op paa Discord-id, fandt ingen, og rejste
    ``PermissionError: Member prompt requires a known non-owner`` — run'et
    endte i TERMINAL_FALLBACK/EMPTY_RESPONSE uden svar.
    """
    try:
        from core.runtime import db

        row = db.get_user_row(uid)
    except Exception:  # kan rollen ikke bevises, er den ukendt (fail-closed)
        logger.warning("kanonisk rolle-opslag fejlede for %s", uid[:8], exc_info=True)
        return ""
    if not row or row.get("deleted_at"):
        return ""
    return str(row.get("role") or "")


def _is_canonical_owner_id(uid: str) -> bool:
    """Er ``uid`` ejerens KANONISKE bruger-id (``users.user_id``) og ikke et Discord-id?

    MAALT 21/12-2026: rutine- og indbakkelaget binder ejeren med det kanoniske id
    (``cec46ec0…``), mens ``users.json`` kun kender Discord-id'et. Slaaet op kun paa
    Discord-id blev ejeren et ukendt «medlem», og en planlagt reminder fik
    ``PermissionError: Member prompt requires a known non-owner`` (6 autonome runs paa
    et doegn). Kan ejerskab ikke bevises — DB nede, id ukendt, konto slettet — er svaret
    nej, og id'et er fortsat et medlem (fail-closed)."""
    try:
        from core.runtime import db

        row = db.get_user_row(uid)
    except Exception:  # kan ejerskab ikke bevises, er det ikke ejeren
        logger.warning("kanonisk ejer-opslag fejlede for %s", uid[:8], exc_info=True)
        return False
    return bool(row) and not row.get("deleted_at") and str(row.get("role") or "") == "owner"


def _build_visible_prompt_assembly(
    *, provider: str, model: str, user_message: str, session_id: str | None,
    caller_phase: str = "initial",
):
    """Return the full PromptAssembly (including structured transcript)."""
    from core.services import turn_spans

    from core.services.visible_runs_sections.first_pass_action import recovering
    if caller_phase == "initial" and recovering(provider, session_id):
        caller_phase = "first_pass_recovery"
    member_uid = _member_context_user_id()
    with turn_spans.build_span():
        if member_uid:
            from core.services.visible_member_prompt import build_member_prompt
            assembly = build_member_prompt(user_id=member_uid, session_id=session_id or "",
                                           user_message=user_message)
        else:
            assembly = build_visible_chat_prompt_assembly(
                provider=provider,
                model=model,
                user_message=user_message,
                session_id=session_id,
                runtime_self_report_context={
                    "visible_execution_readiness": visible_execution_readiness(),
                },
                caller_phase=caller_phase,
            )
    attempt = turn_spans.current()
    if attempt is not None:
        # Forsøget bærer netop den assemblys manifest — også ved et turn-cache-hit,
        # hvor teksten er genbrugt og dens manifest følger med.
        attempt.manifest = getattr(assembly, "continuity_manifest", None)
    return assembly


# ── Bottom re-exports (boy-scout split, 2026-07-07) ─────────────────────────
# The adapter modules import ``_build_visible_input`` /
# ``_build_visible_chat_messages_for_github`` from THIS module. Import them here,
# at the bottom, so those builders are already defined when the adapter modules
# execute their top-level `from core.services.visible_model import ...`. Symbols
# are re-exported so ``core.services.visible_model`` stays the single import
# surface (blast 37) — external callers keep importing them from here.
from core.services.visible_model_ollama import (  # noqa: E402,F401
    _OLLAMA_FIRST_BYTE_BUDGET_S,
    _OLLAMA_INTER_BYTE_BUDGET_S,
    _VISIBLE_OLLAMA_NUM_CTX,
    _VISIBLE_OLLAMA_NUM_PREDICT,
    _apply_thinking_mode,
    _apply_visible_ollama_options,
    _build_ollama_prompt,
    _execute_ollama_model,
    _probe_ollama_visible_target,
    _stream_ollama_model,
)
from core.services.visible_model_adapters import (  # noqa: E402,F401
    GITHUB_VISIBLE_COOLDOWN_TTL_MINUTES,
    READINESS_PROBE_TTL_SECONDS,
    _GITHUB_VISIBLE_COOLDOWN_UNTIL,
    _READINESS_PROBE_CACHE,
    _build_openai_codex_visible_prompt,
    _ensure_github_copilot_model_available,
    _execute_github_copilot_visible_model,
    _execute_openai_codex_model,
    _execute_openai_model,
    _execute_phase1_model,
    _extract_output_text,
    _get_github_visible_cooldown_status,
    _github_model_matches_requested,
    _is_github_visible_cooled_down,
    _load_openai_api_key,
    _load_openai_api_key_for_profile,
    _normalize_github_models_model_id,
    _openai_profile_status,
    _post_openai_responses,
    _probe_github_copilot_model,
    _probe_openai_model,
    _provider_profile_status,
    _provider_router_config,
    _resolve_copilot_profile,
    _resolve_openai_profile,
    _run_openai_compatible_visible,
    _set_github_visible_cooldown,
    _stream_github_copilot_model,
    _stream_openai_codex_model,
    _stream_openai_compatible_model,
    _stream_openai_model,
    visible_execution_readiness,
)
