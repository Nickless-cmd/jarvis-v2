from __future__ import annotations

import logging

import json
import shutil
import subprocess
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from urllib import error as urllib_error
from urllib import parse as urllib_parse
from urllib import request as urllib_request

from core.auth.profiles import (
    get_provider_state,
)
from core.auth.copilot_oauth import get_copilot_oauth_truth
from core.auth.copilot_session import (
    get_copilot_session_token,
    invalidate_session_cache as invalidate_copilot_session_cache,
)
from core.auth.openai_oauth import get_openai_bearer_token, get_openai_oauth_truth
from core.runtime.provider_router import resolve_provider_router_target
from core.services import cheap_lane_timing
from core.services.cheap_provider_runtime import (
    CheapProviderError,
    cheap_lane_status_surface,
    execute_cheap_lane_via_pool,
    select_cheap_lane_target,
)


#: Læsetimeout for et agent-modelkald (default for billig-lanen er 30 s).
AGENT_MODEL_TIMEOUT_SECONDS = 120.0

logger = logging.getLogger(__name__)


def _target_ready(target: dict[str, object]) -> bool:
    selected_provider = str(target.get("provider") or "").strip()
    selected_model = str(target.get("model") or "").strip()
    return bool(selected_provider and selected_model and target.get("active", True))


def cheap_lane_can_execute() -> bool:
    """Run the same selection without rendering the per-provider operator report."""
    from core.services.shared_cache import quota_schema_scope
    with quota_schema_scope():
        target = cheap_lane_timing.call("select_target", select_cheap_lane_target, persist_trace=False)
    return cheap_lane_timing.call("target_ready", _target_ready, target)


def cheap_lane_execution_truth() -> dict[str, object]:
    lane = "cheap"
    target = select_cheap_lane_target(persist_trace=False)
    status_surface = cheap_lane_status_surface()
    active = _target_ready(target)
    status = str(target.get("status") or target.get("selection_reason") or "no-healthy-provider")
    return {
        "active": True,
        "lane": lane,
        "consumer": "provider-router-internal-fallback-lane",
        "status": status,
        "can_execute": active,
        "target": target,
        "provider_count": int(status_surface.get("provider_count") or 0),
        "providers": list(status_surface.get("providers") or []),
    }


def execute_cheap_lane(
    *, message: str, task_kind: str = "default",
) -> dict[str, object]:
    """Run a message through the cheap lane.

    task_kind tiers the routing:
      "background"  → public proxies first (OFA, Arko, OpenCode), round-robin.
                       Saves Groq/NVIDIA/Gemini quota for important work.
      "default"     → historical: paid first, public fallback.
      "important"   → paid only.
    """
    return execute_cheap_lane_via_pool(message=message, task_kind=task_kind)


_PROVIDERS_WITHOUT_TOOL_SUPPORT: frozenset[str] = frozenset({
    "ollamafreeapi",  # client.chat(prompt, model) — pure text, no tool calling
})


def _prompt_fra_messages(messages: list[dict] | None) -> str:
    """Fald tilbage til samtalen når kalderen kun gav `messages`.

    Puljen tager én streng. Vi kan ikke give den værktøjs-transkriptet, men vi
    kan give den OPGAVEN — den sidste brugerbesked — i stedet for ingenting.
    Et fald til en tekst-only-udbyder er et dårligere svar; en tom prompt er
    slet ikke et svar.
    """
    if not messages:
        return ""
    for m in reversed(messages):
        try:
            if str(m.get("role") or "") != "user":
                continue
            c = m.get("content")
            if isinstance(c, str) and c.strip():
                return c.strip()
            if isinstance(c, list):
                dele = [str(d.get("text") or "").strip() for d in c
                        if isinstance(d, dict) and str(d.get("text") or "").strip()]
                if dele:
                    return "\n".join(dele)
        except Exception:
            continue
    return ""


def _observeret_navn(svar: dict | None, bedt_om_provider: str) -> str:
    """Hvem svarede — med udbyder foran hvis det ikke var den vi spurgte."""
    d = svar or {}
    m = str(d.get("model") or d.get("selected_model") or "").strip()
    if not m:
        return ""
    pv = str(d.get("provider") or "").strip()
    return f"{pv}/{m}" if pv and pv != str(bedt_om_provider or "").strip() else m


def execute_with_role_or_fallback(
    *, message: str = "", provider: str = "", model: str = "",
    requires_tools: bool = False,
    messages: list[dict] | None = None,
    tools: list[dict] | None = None,
    lane: str = "cheap",
    owner_user_id: str | None = None,
) -> dict[str, object]:
    """Run the message on the role's preferred provider/model first, fall
    through to the cheap-lane chain on failure.

    Used by agent_runtime so per-role council config in council_models.json
    actually drives the LLM call instead of always defaulting to whatever
    select_cheap_lane_target picks. The cheap-lane chain itself already
    has an ollamafreeapi last-resort fallback (Phase B), so a primary
    failure can still land on the free pool when paid options are
    exhausted.

    requires_tools: When True, skip providers that lack tool-call support
    (e.g. ollamafreeapi). Set this for tool-using agent roles (researcher,
    critic, planner, executor, devils_advocate) to avoid hallucinated
    tool-output prose.

    Axis 3 (agent-freedom): ``tools`` + ``messages`` are optional. When a
    ``tools`` array is supplied it is forwarded to the primary provider so
    an agent's chosen tools actually reach the model, and the raw result
    (including any ``tool_calls``) is returned so the caller can run a
    tool-execution loop. ``messages`` carries a running tool-call
    transcript (takes precedence over ``message`` for the primary call).
    Both default to None → the legacy single-``message`` text-only
    behaviour is fully preserved. The cheap-lane *fallback* is
    intentionally text-only (no tools) — a failover degrades gracefully
    rather than replaying tool state on a fresh provider.

    ``owner_user_id`` (agent-contract-v1 D): sat for en agent med autentificeret ejer. Rettigheden
    kontrolleres her, VED providerkaldet, og der er INGEN tavs failover: svigter modellen, rejses
    ``ModelCallFailed``, saa kalderen vaelger naeste kandidat i den gemte rute (synligt, ikke skjult).
    ``None`` = den gamle adfaerd uaendret.
    """
    primary_provider = (provider or "").strip()
    primary_model = (model or "").strip()
    strict_owner = owner_user_id
    if strict_owner is not None:
        from core.services.agent_model_policy import guard_call
        from core.services.agent_model_router import ModelCallFailed
        guard_call(owner_user_id=strict_owner, provider=primary_provider, model=primary_model)
        if not primary_provider or not primary_model:
            raise ModelCallFailed("agenten har ingen model", provider=primary_provider,
                                  model=primary_model)
    # Effective prompt for token-estimation / text-only fallback paths.
    #
    # ── DEN TOMME PROMPT (Bjørn 7/9-2026) ───────────────────────────────────
    # Var `message or ""`. Agentens værktøjs-løkke kalder med `messages=[...]`
    # og sender ALDRIG `message` — så hver eneste fallback herunder gav puljen
    # en TOM streng. Modellen fik intet at svare på og svarede derefter:
    # «Hello! How can I assist you today?». Det blev gemt som agentens fund, og
    # explore afleverede det som research.
    #
    # Kæden bagved: cerebras (agentens primære) kører på 0,0 % success med
    # `credits-exhausted` — 814 kald på syv døgn, alle mislykkede. Primæren
    # kaster, failover fyrer, og dét er hvor prompten blev tabt. Fejlen var
    # altså ikke i agenten, ikke i værktøjerne og ikke i prompt-samlingen.
    _prompt_for_estimate = message or _prompt_fra_messages(messages)
    if not primary_provider or not primary_model:
        return execute_cheap_lane_via_pool(message=_prompt_for_estimate, lane=lane)

    # Tool-support guard: skip primary if it can't actually use tools and
    # the caller needs them. Falls through to cheap_lane chain which has
    # tool-supporting providers (nvidia-nim, openrouter, etc).
    if requires_tools and primary_provider in _PROVIDERS_WITHOUT_TOOL_SUPPORT:
        if strict_owner is not None:
            raise ModelCallFailed("udbyderen kan ikke kalde vaerktoejer", provider=primary_provider,
                                  model=primary_model)
        try:
            from core.eventbus.bus import event_bus
            event_bus.publish(
                "runtime.role_primary_skipped_no_tool_support",
                {"provider": primary_provider, "model": primary_model,
                 "reason": "agent requires tool calls; provider only supports text"},
            )
        except Exception:
            pass
        return execute_cheap_lane_via_pool(
            message=_prompt_for_estimate,
            skip_providers=frozenset(_PROVIDERS_WITHOUT_TOOL_SUPPORT),
            lane=lane,
        )

    # Circuit breaker: skip primary if it's been failing repeatedly.
    # Prevents wasting 5+ seconds per call on a known-dead endpoint.
    _breaker_open = False
    try:
        from core.services.provider_circuit_breaker import should_skip as _cb_should_skip
        _breaker_open = bool(_cb_should_skip(primary_provider, primary_model))
    except Exception:
        # breaker-tilstanden kunne ikke laeses: kald providerne som hidtil (fail-open er den gamle adfaerd)
        logger.debug("circuit breaker kunne ikke laeses for %s/%s", primary_provider, primary_model,
                     exc_info=True)
    if _breaker_open and strict_owner is not None:
        # uden for try: en agent med ejer faar en synlig fejl, ikke et tavst skift til anden model
        raise ModelCallFailed("circuit breaker er aaben", provider=primary_provider,
                              model=primary_model)
    try:
        if _breaker_open:
            try:
                from core.eventbus.bus import event_bus
                event_bus.publish(
                    "runtime.role_primary_skipped_breaker_open",
                    {"provider": primary_provider, "model": primary_model},
                )
            except Exception:
                pass
            skip = frozenset(_PROVIDERS_WITHOUT_TOOL_SUPPORT) if requires_tools else frozenset()
            return execute_cheap_lane_via_pool(message=_prompt_for_estimate, skip_providers=skip, lane=lane)
    except Exception:
        pass

    # Lazy imports — keep this module light for places that just want
    # the legacy execute_cheap_lane.
    from core.services.cheap_provider_runtime import (
        _execute_provider_chat,
        provider_runtime_defaults,
        record_cheap_provider_invocation,
    )
    from core.runtime.provider_router import load_provider_router_registry
    from datetime import UTC, datetime

    # Resolve auth profile + base_url from registry, fall through silently
    # if anything is unfound — the cheap_lane fallback will handle it.
    registry = load_provider_router_registry() or {}
    provider_entries = {
        str(item.get("provider") or "").strip(): item
        for item in registry.get("providers") or []
    }
    entry = provider_entries.get(primary_provider) or {}
    auth_profile = str(entry.get("auth_profile") or "").strip()
    defaults = provider_runtime_defaults(primary_provider)
    base_url = str(entry.get("base_url") or defaults.get("base_url") or "").strip()

    started_at = datetime.now(UTC)
    try:
        result = _execute_provider_chat(
            provider=primary_provider,
            model=primary_model,
            auth_profile=auth_profile,
            base_url=base_url,
            message=(None if messages is not None else message),
            messages=messages,
            tools=tools,
            # En agent-tur bærer et helt transkript; 30 s er for kort (MODEL_FAILOVER 14/12-2026)
            **({"timeout": AGENT_MODEL_TIMEOUT_SECONDS} if strict_owner is not None else {}),
        )
    except Exception as exc:
        # Best-effort telemetry; never block on logging.
        try:
            record_cheap_provider_invocation(
                provider=primary_provider,
                model=primary_model,
                status="failed",
                latency_ms=int((datetime.now(UTC) - started_at).total_seconds() * 1000),
                input_tokens=_estimate_tokens(_prompt_for_estimate),
                output_tokens=0,
                cost_usd=0.0,
            )
        except Exception:
            pass
        try:
            from core.services.provider_circuit_breaker import record_failure as _cb_failure
            cb_state = _cb_failure(primary_provider, primary_model)
        except Exception:
            cb_state = {}
        try:
            from core.eventbus.bus import event_bus
            event_bus.publish(
                "runtime.role_primary_failed_over",
                {
                    "from_provider": primary_provider,
                    "from_model": primary_model,
                    "reason": type(exc).__name__,
                    "error": str(exc)[:200],
                    "circuit_opened": bool(cb_state.get("opened")),
                    "failure_count": int(cb_state.get("failure_count") or 0),
                },
            )
        except Exception:
            pass
        if strict_owner is not None:
            raise ModelCallFailed(f"{type(exc).__name__}: {str(exc)[:160]}",
                                  provider=primary_provider, model=primary_model) from exc
        skip = frozenset(_PROVIDERS_WITHOUT_TOOL_SUPPORT) if requires_tools else frozenset()
        _fb = execute_cheap_lane_via_pool(message=_prompt_for_estimate,
                                          skip_providers=skip, lane=lane)
        # HVEM SVAREDE SO I STEDET? (10/9-2026)
        #
        # Denne soem er praecis den `provider_model_epochs` blev bygget til, og
        # den var ikke koblet paa den. Da explore bad om `copilot-premium/
        # grok-4.6` og fik `copilot-free/gpt-4.1`, blev byttet aldrig
        # registreret som et mismatch — `agent_runs` sagde det ene, cost-
        # ledgeren det andet, og INGEN tabel sagde at de var uenige.
        #
        # Faldbacken er tekst-only med vilje, saa byttet fjerner ogsaa
        # vaerktoejerne: en agent der skulle laese en fil faar en model der
        # kun kan gaette. Det er ikke en detalje i regnskabet, det er
        # forskellen paa et svar og et gaet.
        try:
            from core.services.provider_model_epochs import record_model_observation
            record_model_observation(
                provider=primary_provider,
                requested_model=primary_model,
                # Faldbacken skifter ofte OGSAA udbyder (copilot-premium ->
                # copilot-free). Epoke-tabellen har kun ét provider-felt, saa
                # det observerede navn baerer udbyderen med naar den er en
                # anden — ellers ville raekken sige «grok-4.6 -> gpt-4.1» uden
                # at roebe at huset ogsaa skiftede leverandoer.
                observed_model=_observeret_navn(_fb, primary_provider),
            )
        except Exception:
            logger.debug("kunne ikke bogfoere faldback-epoken", exc_info=True)
        if isinstance(_fb, dict):
            _fb["model_substitution"] = {
                "requested": f"{primary_provider}/{primary_model}",
                "actual": _observeret_navn(_fb, primary_provider),
                "actual_provider": str(_fb.get("provider") or ""),
                "reason": f"{type(exc).__name__}: {str(exc)[:160]}",
            }
        return _fb

    # Primary succeeded — clear any prior failure tracking.
    try:
        from core.services.provider_circuit_breaker import record_success as _cb_success
        _cb_success(primary_provider, primary_model)
    except Exception:
        pass
    # Ogsaa den GODE vej bogfoeres. Uden den ville epoke-tabellen kun rumme
    # afvigelser, og «vi har aldrig set den svare» ville ikke kunne skelnes
    # fra «den svarer altid som sig selv». Et instrument der kun registrerer
    # fejl, kan ikke sige at noget er raskt.
    try:
        from core.services.provider_model_epochs import record_model_observation
        record_model_observation(
            provider=primary_provider,
            requested_model=primary_model,
            observed_model=str(result.get("model") or primary_model),
        )
    except Exception:
        logger.debug("kunne ikke bogfoere primaer-epoken", exc_info=True)

    output_tokens = int(result.get("output_tokens") or _estimate_tokens(result.get("text") or ""))
    input_tokens = int(result.get("input_tokens") or _estimate_tokens(_prompt_for_estimate))
    # A4b: generic adapters (bl.a. DeepSeek) har intet downstream record_cost,
    # så bogfør dem her med kalderens lane. Native Ollama ejer allerede sin
    # bogføring og markerer resultatet; den må ikke få endnu en række her.
    # try/except — regnskab må aldrig bryde provider-kaldet.
    cost_recorded = bool(result.get("cost_recorded"))
    if not cost_recorded:
        try:
            from core.costing.ledger import record_cost
            from core.services.inference_identity import (
                current_identity, new_attempt_id,
            )
            # NØGLEN BÆRES EKSPLICIT (7/12-2026): denne sti kaldes fra en
            # executor-tråd, og uden et eksplicit felt blev rækken «kørselsløs» —
            # målt i drift: to `primary`-rækker med tom run_id og tom attempt_id,
            # selv om kaldet skete inde i en synlig tur. Hvert fysisk kald er sit
            # eget forsøg, så en frisk nøgle er den ærlige standard her.
            _ident = current_identity()
            record_cost(
                lane=lane,
                provider=primary_provider,
                model=primary_model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost_usd=float(result.get("cost_usd") or 0.0),
                cache_hit_tokens=int(
                    result.get("cache_hit_tokens")
                    or result.get("prompt_cache_hit_tokens") or 0
                ),
                cache_miss_tokens=int(
                    result.get("cache_miss_tokens")
                    or result.get("prompt_cache_miss_tokens") or 0
                ),
                reasoning_tokens=int(result.get("reasoning_tokens") or 0),
                attempt_id=str(_ident.get("attempt_id") or "") or new_attempt_id(),
                producer=str(_ident.get("producer") or "") or "agentic_execution",
                purpose=str(_ident.get("purpose") or "") or str(lane or ""),
            )
            cost_recorded = True
        except Exception:
            pass
    return {
        "lane": "cheap",
        "provider": primary_provider,
        "model": primary_model,
        "status": "completed",
        "execution_mode": "role-primary-direct",
        "source": "role-config",
        "text": str(result.get("text") or ""),
        # Axis 3: surface tool_calls so a tool-execution loop can act on them.
        # Empty list when no tools were requested → callers stay unaffected.
        "tool_calls": list(result.get("tool_calls") or []),
        "input_tokens": int(result.get("input_tokens") or _estimate_tokens(_prompt_for_estimate)),
        "output_tokens": output_tokens,
        "cost_usd": float(result.get("cost_usd") or 0.0),
        "cost_recorded": cost_recorded,
    }


def local_lane_execution_truth() -> dict[str, object]:
    lane = "local"
    target = resolve_provider_router_target(lane=lane)
    readiness = _local_lane_readiness(target)
    return {
        "active": True,
        "lane": lane,
        "consumer": "provider-router-local-lane",
        "status": readiness["status"],
        "can_execute": readiness["can_execute"],
        "auth_mode": readiness["auth_mode"],
        "auth_profile": readiness["auth_profile"],
        "provider_ready": readiness["provider_ready"],
        "local_auth_path": readiness["local_auth_path"],
        "live_verified": readiness["live_verified"],
        "provider_status": readiness["provider_status"],
        "checked_at": readiness["checked_at"],
        "target": target,
    }


def coding_lane_execution_truth() -> dict[str, object]:
    lane = "coding"
    target = resolve_provider_router_target(lane=lane)
    readiness = _coding_lane_readiness(target)
    return {
        "active": True,
        "lane": lane,
        "consumer": "provider-router-coding-lane",
        "status": readiness["status"],
        "can_execute": readiness["can_execute"],
        "auth_mode": readiness["auth_mode"],
        "auth_profile": readiness["auth_profile"],
        "auth_state": readiness["auth_state"],
        "auth_material_kind": readiness["auth_material_kind"],
        "oauth_state": readiness["oauth_state"],
        "credentials_ready": readiness["credentials_ready"],
        "auth_status": readiness["auth_status"],
        "provider_ready": readiness["provider_ready"],
        "coding_auth_path": readiness["coding_auth_path"],
        "launch_result_state": readiness["launch_result_state"],
        "launch_freshness": readiness["launch_freshness"],
        "callback_validation_state": readiness["callback_validation_state"],
        "exchange_readiness": readiness["exchange_readiness"],
        "callback_intent_consistency": readiness["callback_intent_consistency"],
        "live_verified": readiness["live_verified"],
        "provider_status": readiness["provider_status"],
        "checked_at": readiness["checked_at"],
        "target": target,
    }


def execute_coding_lane(*, message: str) -> dict[str, object]:
    return _execute_lane(message=message, truth=coding_lane_execution_truth())


def _lane_status(target: dict[str, object]) -> str:
    if not bool(target.get("active")):
        return "missing-target"

    provider = str(target.get("provider") or "").strip()
    if provider == "phase1-runtime":
        return "ready"
    if provider == "codex-cli":
        return "ready"
    if provider in {"openai", "openrouter"}:
        return "ready" if bool(target.get("credentials_ready")) else "auth-not-ready"
    return "unsupported-provider"


def _coding_lane_readiness(target: dict[str, object]) -> dict[str, object]:
    provider = str(target.get("provider") or "").strip()
    auth_mode = str(target.get("auth_mode") or "").strip() or "none"
    auth_profile = str(target.get("auth_profile") or "").strip()
    credentials_ready = bool(target.get("credentials_ready"))
    coding_auth_path = _coding_auth_path(provider=provider, auth_mode=auth_mode)
    probe = _coding_lane_probe(
        provider=provider,
        model=str(target.get("model") or "").strip(),
        auth_profile=auth_profile,
        credentials_ready=credentials_ready,
        base_url=str(target.get("base_url") or "").strip(),
    )

    if not bool(target.get("active")):
        return {
            "status": "missing-target",
            "can_execute": False,
            "auth_mode": auth_mode,
            "auth_profile": auth_profile,
            "auth_state": "missing-target",
            "auth_material_kind": "missing",
            "oauth_state": "missing",
            "credentials_ready": credentials_ready,
            "auth_status": "missing-target",
            "provider_ready": False,
            "coding_auth_path": coding_auth_path,
            "launch_result_state": "not-started",
            "launch_freshness": "not-applicable",
            "callback_validation_state": "not-applicable",
            "exchange_readiness": "not-applicable",
            "callback_intent_consistency": "not-applicable",
            "live_verified": False,
            "provider_status": "missing-target",
            "checked_at": None,
        }

    if provider == "phase1-runtime":
        return {
            "status": "ready",
            "can_execute": True,
            "auth_mode": auth_mode,
            "auth_profile": auth_profile,
            "auth_state": "not-required",
            "auth_material_kind": "not-required",
            "oauth_state": "not-applicable",
            "credentials_ready": True,
            "auth_status": "not-required",
            "provider_ready": True,
            "coding_auth_path": coding_auth_path,
            "launch_result_state": "not-applicable",
            "launch_freshness": "not-applicable",
            "callback_validation_state": "not-applicable",
            "exchange_readiness": "not-applicable",
            "callback_intent_consistency": "not-applicable",
            "live_verified": False,
            "provider_status": "local-fallback",
            "checked_at": None,
        }

    if provider == "codex-cli":
        return {
            "status": str(probe["provider_status"]),
            "can_execute": bool(probe["provider_ready"]),
            "auth_mode": auth_mode,
            "auth_profile": auth_profile,
            "auth_state": "not-required",
            "auth_material_kind": "not-required",
            "oauth_state": "not-applicable",
            "credentials_ready": True,
            "auth_status": "not-required",
            "provider_ready": bool(probe["provider_ready"]),
            "coding_auth_path": coding_auth_path,
            "launch_result_state": "not-applicable",
            "launch_freshness": "not-applicable",
            "callback_validation_state": "not-applicable",
            "exchange_readiness": "not-applicable",
            "callback_intent_consistency": "not-applicable",
            "live_verified": bool(probe["live_verified"]),
            "provider_status": str(probe["provider_status"]),
            "checked_at": probe["checked_at"],
        }

    if provider == "github-copilot":
        oauth_truth = get_copilot_oauth_truth(profile=auth_profile)
        oauth_state = str(oauth_truth["oauth_state"])
        auth_state = _github_copilot_auth_state(oauth_state=oauth_state)
        auth_material_kind = str(oauth_truth["auth_material_kind"])
        launch_result_state = str(oauth_truth["launch_result_state"])
        launch_freshness = str(oauth_truth["launch_freshness"])
        callback_validation_state = str(oauth_truth["callback_validation_state"])
        exchange_readiness = str(oauth_truth["exchange_readiness"])
        callback_intent_consistency = str(oauth_truth["callback_intent_consistency"])
        copilot_status = _github_copilot_status(auth_state=auth_state)
        return {
            "status": copilot_status,
            "can_execute": copilot_status == "ready" and credentials_ready,
            "auth_mode": auth_mode,
            "auth_profile": auth_profile,
            "auth_state": auth_state,
            "auth_material_kind": auth_material_kind,
            "oauth_state": oauth_state,
            "credentials_ready": credentials_ready,
            "auth_status": _github_copilot_auth_status(
                auth_state=auth_state,
                exchange_readiness=exchange_readiness,
            ),
            "provider_ready": False,
            "coding_auth_path": coding_auth_path,
            "launch_result_state": launch_result_state,
            "launch_freshness": launch_freshness,
            "callback_validation_state": callback_validation_state,
            "exchange_readiness": exchange_readiness,
            "callback_intent_consistency": callback_intent_consistency,
            "live_verified": False,
            "provider_status": _github_copilot_provider_status(auth_state=auth_state),
            "checked_at": None,
        }

    if provider == "openai-codex":
        oauth_truth = get_openai_oauth_truth(profile=auth_profile)
        oauth_state = str(oauth_truth["oauth_state"])
        auth_state = _github_copilot_auth_state(oauth_state=oauth_state)
        auth_material_kind = str(oauth_truth["auth_material_kind"])
        launch_result_state = str(oauth_truth["launch_result_state"])
        launch_freshness = str(oauth_truth["launch_freshness"])
        callback_validation_state = str(oauth_truth["callback_validation_state"])
        exchange_readiness = str(oauth_truth["exchange_readiness"])
        callback_intent_consistency = str(oauth_truth["callback_intent_consistency"])
        provider_ready = bool(probe["provider_ready"])
        provider_status = str(probe["provider_status"])
        return {
            "status": provider_status
            if provider_ready
            else _github_copilot_status(auth_state=auth_state),
            "can_execute": provider_ready,
            "auth_mode": auth_mode,
            "auth_profile": auth_profile,
            "auth_state": auth_state,
            "auth_material_kind": auth_material_kind,
            "oauth_state": oauth_state,
            "credentials_ready": credentials_ready,
            "auth_status": _github_copilot_auth_status(
                auth_state=auth_state,
                exchange_readiness=exchange_readiness,
            ),
            "provider_ready": provider_ready,
            "coding_auth_path": coding_auth_path,
            "launch_result_state": launch_result_state,
            "launch_freshness": launch_freshness,
            "callback_validation_state": callback_validation_state,
            "exchange_readiness": exchange_readiness,
            "callback_intent_consistency": callback_intent_consistency,
            "live_verified": bool(probe["live_verified"]),
            "provider_status": provider_status,
            "checked_at": probe["checked_at"],
        }

    if provider in {"openai", "openrouter"}:
        auth_status = "ready" if credentials_ready else "auth-not-ready"
        provider_ready = bool(probe["provider_ready"])
        return {
            "status": str(probe["provider_status"])
            if credentials_ready
            else "auth-not-ready",
            "can_execute": provider_ready,
            "auth_mode": auth_mode,
            "auth_profile": auth_profile,
            "auth_state": auth_status,
            "auth_material_kind": "real" if credentials_ready else "missing",
            "oauth_state": "not-applicable",
            "credentials_ready": credentials_ready,
            "auth_status": auth_status,
            "provider_ready": provider_ready,
            "coding_auth_path": coding_auth_path,
            "launch_result_state": "not-applicable",
            "launch_freshness": "not-applicable",
            "callback_validation_state": "not-applicable",
            "exchange_readiness": "not-applicable",
            "callback_intent_consistency": "not-applicable",
            "live_verified": bool(probe["live_verified"]),
            "provider_status": str(probe["provider_status"]),
            "checked_at": probe["checked_at"],
        }

    return {
        "status": "unsupported-provider",
        "can_execute": False,
        "auth_mode": auth_mode,
        "auth_profile": auth_profile,
        "auth_state": "unsupported-provider",
        "auth_material_kind": "missing",
        "oauth_state": "not-applicable",
        "credentials_ready": credentials_ready,
        "auth_status": "unsupported-provider",
        "provider_ready": False,
        "coding_auth_path": coding_auth_path,
        "launch_result_state": "not-applicable",
        "launch_freshness": "not-applicable",
        "callback_validation_state": "not-applicable",
        "exchange_readiness": "not-applicable",
        "callback_intent_consistency": "not-applicable",
        "live_verified": False,
        "provider_status": "unsupported-provider",
        "checked_at": None,
    }


def _local_lane_readiness(target: dict[str, object]) -> dict[str, object]:
    provider = str(target.get("provider") or "").strip()
    auth_mode = str(target.get("auth_mode") or "").strip() or "none"
    auth_profile = str(target.get("auth_profile") or "").strip()

    if not bool(target.get("active")):
        return {
            "status": "missing-target",
            "can_execute": False,
            "auth_mode": auth_mode,
            "auth_profile": auth_profile,
            "provider_ready": False,
            "local_auth_path": _local_auth_path(provider=provider, auth_mode=auth_mode),
            "live_verified": False,
            "provider_status": "missing-target",
            "checked_at": None,
        }

    if provider == "ollama":
        probe = _probe_ollama_local_target(
            model=str(target.get("model") or "").strip(),
            base_url=str(target.get("base_url") or "").strip(),
        )
        return {
            "status": str(probe["provider_status"]),
            "can_execute": bool(probe["provider_ready"]),
            "auth_mode": auth_mode,
            "auth_profile": auth_profile,
            "provider_ready": bool(probe["provider_ready"]),
            "local_auth_path": _local_auth_path(provider=provider, auth_mode=auth_mode),
            "live_verified": bool(probe["live_verified"]),
            "provider_status": str(probe["provider_status"]),
            "checked_at": probe["checked_at"],
        }

    if provider == "phase1-runtime":
        return {
            "status": "ready",
            "can_execute": True,
            "auth_mode": auth_mode,
            "auth_profile": auth_profile,
            "provider_ready": True,
            "local_auth_path": _local_auth_path(provider=provider, auth_mode=auth_mode),
            "live_verified": False,
            "provider_status": "local-fallback",
            "checked_at": None,
        }

    return {
        "status": "unsupported-provider",
        "can_execute": False,
        "auth_mode": auth_mode,
        "auth_profile": auth_profile,
        "provider_ready": False,
        "local_auth_path": _local_auth_path(provider=provider, auth_mode=auth_mode),
        "live_verified": False,
        "provider_status": "unsupported-provider",
        "checked_at": None,
    }


def _coding_auth_path(*, provider: str, auth_mode: str) -> str:
    if provider == "codex-cli":
        return "codex-cli-local-session"
    if provider == "openai" and auth_mode == "api-key":
        return "openai-api-key"
    if provider == "openai-codex" and auth_mode == "oauth":
        return "openai-codex-oauth"
    if provider == "github-copilot" and auth_mode == "oauth":
        return "github-copilot-oauth"
    if provider == "openrouter" and auth_mode == "api-key":
        return "openrouter-api-key"
    if provider == "phase1-runtime":
        return "phase1-runtime"
    return "unsupported"


def _local_auth_path(*, provider: str, auth_mode: str) -> str:
    if provider == "ollama" and auth_mode in {"none", ""}:
        return "ollama-local"
    if provider == "phase1-runtime":
        return "phase1-runtime"
    return "unsupported"


def _github_copilot_auth_state(*, oauth_state: str) -> str:
    if oauth_state == "prepared":
        return "oauth-prepared"
    if oauth_state == "handshake-started":
        return "oauth-handshake-started"
    if oauth_state == "handshake-stubbed":
        return "oauth-handshake-stubbed"
    if oauth_state == "launch-stubbed":
        return "oauth-launch-stubbed"
    if oauth_state == "launch-intent-created":
        return "oauth-launch-intent-created"
    if oauth_state == "browser-launch-attempted":
        return "oauth-browser-launch-attempted"
    if oauth_state == "callback-received":
        return "oauth-callback-received"
    if oauth_state == "placeholder-stored":
        return "oauth-placeholder-stored"
    if oauth_state == "real-stored":
        return "oauth-stored"
    if oauth_state == "revoked":
        return "oauth-revoked"
    return "oauth-required"


def _github_copilot_status(*, auth_state: str) -> str:
    if auth_state == "oauth-stored":
        return "ready"
    if auth_state == "oauth-callback-received":
        return "oauth-callback-received"
    if auth_state == "oauth-browser-launch-attempted":
        return "oauth-browser-launch-attempted"
    if auth_state == "oauth-launch-intent-created":
        return "oauth-launch-intent-created"
    if auth_state == "oauth-launch-stubbed":
        return "oauth-launch-stubbed"
    if auth_state == "oauth-handshake-stubbed":
        return "oauth-handshake-stubbed"
    if auth_state == "oauth-handshake-started":
        return "oauth-handshake-started"
    if auth_state == "oauth-placeholder-stored":
        return "placeholder-only"
    if auth_state == "oauth-prepared":
        return "oauth-prepared"
    if auth_state == "oauth-revoked":
        return "oauth-revoked"
    return "oauth-required"


def _github_copilot_auth_status(*, auth_state: str, exchange_readiness: str) -> str:
    if auth_state == "oauth-stored":
        return (
            exchange_readiness
            if exchange_readiness != "not-applicable"
            else "exchange-complete"
        )
    if auth_state == "oauth-callback-received":
        return (
            exchange_readiness
            if exchange_readiness != "not-applicable"
            else "exchange-ready"
        )
    if auth_state == "oauth-browser-launch-attempted":
        return "oauth-browser-launch-attempted"
    if auth_state == "oauth-launch-intent-created":
        return "oauth-launch-intent-created"
    if auth_state == "oauth-launch-stubbed":
        return "oauth-launch-stubbed"
    if auth_state == "oauth-handshake-stubbed":
        return "oauth-handshake-stubbed"
    if auth_state == "oauth-handshake-started":
        return "oauth-handshake-started"
    if auth_state == "oauth-placeholder-stored":
        return "placeholder-only"
    if auth_state == "oauth-prepared":
        return "oauth-prepared"
    if auth_state == "oauth-revoked":
        return "oauth-revoked"
    return "oauth-required"


def _github_copilot_provider_status(*, auth_state: str) -> str:
    if auth_state == "oauth-stored":
        return "ready"
    if auth_state == "oauth-callback-received":
        return "oauth-callback-received"
    if auth_state == "oauth-browser-launch-attempted":
        return "oauth-browser-launch-attempted"
    if auth_state == "oauth-launch-intent-created":
        return "oauth-launch-intent-created"
    if auth_state == "oauth-launch-stubbed":
        return "oauth-launch-stubbed"
    if auth_state == "oauth-handshake-stubbed":
        return "oauth-handshake-stubbed"
    if auth_state == "oauth-handshake-started":
        return "oauth-handshake-started"
    if auth_state == "oauth-placeholder-stored":
        return "placeholder-only"
    if auth_state == "oauth-prepared":
        return "oauth-prepared"
    if auth_state == "oauth-revoked":
        return "oauth-revoked"
    return "oauth-required"


def _coding_lane_probe(
    *,
    provider: str,
    model: str,
    auth_profile: str,
    credentials_ready: bool,
    base_url: str,
) -> dict[str, object]:
    if provider == "codex-cli":
        return _probe_codex_cli_target(model=model)

    if provider in {"openai", "openai-codex"}:
        if not credentials_ready:
            return {
                "provider_ready": False,
                "live_verified": False,
                "provider_status": "auth-not-ready",
                "checked_at": None,
            }
        return _probe_openai_coding_target(
            provider=provider,
            model=model,
            auth_profile=auth_profile,
            base_url=base_url,
        )

    if provider == "openrouter":
        return {
            "provider_ready": credentials_ready,
            "live_verified": False,
            "provider_status": "not-probed" if credentials_ready else "auth-not-ready",
            "checked_at": None,
        }

    return {
        "provider_ready": False,
        "live_verified": False,
        "provider_status": "unsupported-provider",
        "checked_at": None,
    }


def _probe_codex_cli_target(*, model: str) -> dict[str, object]:
    checked_at = datetime.now(UTC).isoformat()
    auth_path = Path.home() / ".codex" / "auth.json"
    if not auth_path.exists():
        return {
            "provider_ready": False,
            "live_verified": False,
            "provider_status": "missing-codex-auth",
            "checked_at": checked_at,
        }
    codex_exec = _resolve_codex_cli_executable()
    if codex_exec is None:
        return {
            "provider_ready": False,
            "live_verified": False,
            "provider_status": "codex-cli-unavailable",
            "checked_at": checked_at,
        }
    result = subprocess.run(
        [codex_exec, "--version"],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    if result.returncode != 0:
        return {
            "provider_ready": False,
            "live_verified": False,
            "provider_status": "codex-cli-unavailable",
            "checked_at": checked_at,
        }
    return {
        "provider_ready": True,
        "live_verified": False,
        "provider_status": "ready",
        "checked_at": checked_at,
    }


def _probe_ollama_local_target(*, model: str, base_url: str) -> dict[str, object]:
    checked_at = datetime.now(UTC).isoformat()
    root = (base_url or "http://127.0.0.1:11434").rstrip("/")
    req = urllib_request.Request(f"{root}/api/tags", method="GET")
    try:
        with urllib_request.urlopen(req, timeout=5) as response:
            data = json.loads(response.read().decode("utf-8"))
        names = {
            str(item.get("name") or "").strip()
            for item in data.get("models", [])
            if isinstance(item, dict)
        }
        if model and model not in names:
            return {
                "provider_ready": False,
                "live_verified": False,
                "provider_status": "model-not-found",
                "checked_at": checked_at,
            }
        return {
            "provider_ready": True,
            "live_verified": True,
            "provider_status": "ready",
            "checked_at": checked_at,
        }
    except urllib_error.HTTPError as exc:
        return {
            "provider_ready": False,
            "live_verified": False,
            "provider_status": f"http-{exc.code}",
            "checked_at": checked_at,
        }
    except Exception:
        return {
            "provider_ready": False,
            "live_verified": False,
            "provider_status": "unreachable",
            "checked_at": checked_at,
        }


def _probe_openai_coding_target(
    *, provider: str, model: str, auth_profile: str, base_url: str
) -> dict[str, object]:
    checked_at = datetime.now(UTC).isoformat()
    api_key = _load_provider_api_key(provider=provider, profile=auth_profile)
    root = (base_url or "https://api.openai.com/v1").rstrip("/")
    model_ref = urllib_parse.quote(model, safe="")
    req = urllib_request.Request(
        f"{root}/models/{model_ref}",
        headers={"Authorization": f"Bearer {api_key}"},
        method="GET",
    )
    try:
        with urllib_request.urlopen(req, timeout=15) as response:
            response.read()
        return {
            "provider_ready": True,
            "live_verified": True,
            "provider_status": "ready",
            "checked_at": checked_at,
        }
    except urllib_error.HTTPError as exc:
        if exc.code == 404:
            status = "model-not-found"
        elif exc.code in {401, 403}:
            status = "auth-rejected"
        else:
            status = f"http-{exc.code}"
        return {
            "provider_ready": False,
            "live_verified": False,
            "provider_status": status,
            "checked_at": checked_at,
        }
    except Exception:
        return {
            "provider_ready": False,
            "live_verified": False,
            "provider_status": "unreachable",
            "checked_at": checked_at,
        }


def _execute_lane(*, message: str, truth: dict[str, object]) -> dict[str, object]:
    if not truth["can_execute"]:
        raise RuntimeError(
            f"{str(truth.get('lane') or 'lane')} lane not executable: {truth['status']}"
        )

    lane = str(truth.get("lane") or "unknown")
    target = dict(truth.get("target") or {})
    provider = str(target.get("provider") or "").strip()
    model = str(target.get("model") or "").strip()
    text = ""
    input_tokens = _estimate_tokens(message)
    output_tokens = 0
    cost_usd = 0.0

    if provider == "phase1-runtime":
        text = (
            f"Jarvis {lane} lane executed through provider-router truth. "
            f"{lane.capitalize()} lane received: {message}"
        )
        output_tokens = _estimate_tokens(text)
    elif provider == "codex-cli":
        # 2026-12-14: codex-cli deler de andre CLI-ruters 5-timers-kvote, men
        # var den eneste dispatch-flade uden preflight (fundet i
        # kvotedækningstjek 12/12-2026). Samme kontrakt som claude_dispatch:
        # fail-open ved målefejl ligger i quota_preflight selv; her blokeres
        # kun ved allow=False, og afvisningen bærer failure_kind=
        # "quota_exhausted", så den kan skælnes fra en kodefejl.
        from core.services.dispatch_quota import quota_preflight

        preflight = quota_preflight("codex")
        if not preflight["allow"]:
            return {
                "lane": lane,
                "provider": provider,
                "model": model,
                "status": "error",
                "execution_mode": f"provider-router-{lane}-lane",
                "source": str(target.get("source") or ""),
                "text": "",
                "input_tokens": 0,
                "output_tokens": 0,
                "cost_usd": 0.0,
                "error": f"quota_exhausted: {preflight.get('reason') or 'quota exhausted'}",
                "failure_kind": "quota_exhausted",
                "resets_at": preflight.get("resets_at"),
            }
        data = _execute_codex_cli(
            message=message,
            model=model,
        )
        text = str(data["text"])
        input_tokens = int(data["input_tokens"])
        output_tokens = int(data["output_tokens"])
    elif provider in {"openai", "openai-codex"}:
        profile = str(target.get("auth_profile") or "").strip()
        api_key = _load_provider_api_key(provider=provider, profile=profile)
        data = _post_openai_responses(
            base_url=str(target.get("base_url") or "").strip(),
            payload={"model": model, "input": message},
            api_key=api_key,
        )
        text = _extract_output_text(data)
        usage = data.get("usage", {})
        input_tokens = int(usage.get("input_tokens", input_tokens))
        output_tokens = int(usage.get("output_tokens", _estimate_tokens(text)))
    elif provider == "github-copilot":
        profile = str(target.get("auth_profile") or "").strip()
        data = _post_github_copilot_chat_completion(
            payload={
                "model": model,
                "messages": [{"role": "user", "content": message}],
                "stream": False,
            },
            profile=profile,
        )
        text = _extract_github_copilot_text(data)
        usage = data.get("usage", {})
        input_tokens = int(
            usage.get("prompt_tokens") or usage.get("input_tokens") or input_tokens
        )
        output_tokens = int(
            usage.get("completion_tokens")
            or usage.get("output_tokens")
            or _estimate_tokens(text)
        )
    elif provider == "openrouter":
        profile = str(target.get("auth_profile") or "").strip()
        api_key = _load_provider_api_key(provider=provider, profile=profile)
        data = _post_openrouter_chat_completion(
            base_url=str(target.get("base_url") or "").strip(),
            payload={
                "model": model,
                "messages": [{"role": "user", "content": message}],
                "stream": False,
            },
            api_key=api_key,
        )
        text = _extract_openrouter_text(data)
        usage = data.get("usage", {})
        input_tokens = int(
            usage.get("prompt_tokens") or usage.get("input_tokens") or input_tokens
        )
        output_tokens = int(
            usage.get("completion_tokens")
            or usage.get("output_tokens")
            or _estimate_tokens(text)
        )
    else:
        raise RuntimeError(f"{lane} lane provider not supported: {provider}")

    return {
        "lane": lane,
        "provider": provider,
        "model": model,
        "status": "completed",
        "execution_mode": f"provider-router-{lane}-lane",
        "source": str(target.get("source") or ""),
        "text": text,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost_usd": cost_usd,
    }


def _execute_codex_cli(*, message: str, model: str) -> dict[str, object]:
    codex_exec = _resolve_codex_cli_executable()
    if codex_exec is None:
        raise RuntimeError("codex-cli executable not found")
    with tempfile.NamedTemporaryFile(prefix="jarvis-codex-", suffix=".txt", delete=False) as tmp:
        output_path = Path(tmp.name)
    cmd = [
        codex_exec,
        "exec",
        "-C",
        str(Path.cwd()),
        "-o",
        str(output_path),
        message,
    ]
    if str(model or "").strip():
        cmd[2:2] = ["-m", str(model).strip()]
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=600,
            check=False,
        )
        if result.returncode != 0:
            stderr = (result.stderr or result.stdout or "").strip()
            raise RuntimeError(f"codex-cli execution failed: {stderr}")
        text = output_path.read_text(encoding="utf-8").strip()
        if not text:
            raise RuntimeError("codex-cli execution returned empty output")
        return {
            "text": text,
            "input_tokens": _estimate_tokens(message),
            "output_tokens": _estimate_tokens(text),
        }
    finally:
        try:
            output_path.unlink(missing_ok=True)
        except Exception:
            pass


def _resolve_codex_cli_executable() -> str | None:
    direct = shutil.which("codex")
    if direct:
        return direct

    fallback_candidates = [
        Path.home() / ".npm-global" / "bin" / "codex",
        Path("/home/bs/.npm-global/bin/codex"),
    ]
    for candidate in fallback_candidates:
        if candidate.exists() and candidate.is_file():
            return str(candidate)
    return None


def _load_provider_api_key(*, provider: str, profile: str) -> str:
    if provider == "openai-codex":
        try:
            return get_openai_bearer_token(profile=profile)
        except Exception as exc:
            raise RuntimeError(f"{provider} internal fallback lane not ready: {exc}")
    state = get_provider_state(profile=profile, provider=provider)
    if state is None:
        raise RuntimeError(f"{provider} internal fallback lane not ready: missing-profile")
    credentials_path = Path(str(state.get("credentials_path", "")))
    if not credentials_path.exists():
        raise RuntimeError(f"{provider} internal fallback lane not ready: missing-credentials")
    credentials = json.loads(credentials_path.read_text(encoding="utf-8"))
    api_key = str(credentials.get("api_key") or credentials.get("access_token") or "")
    if not api_key:
        raise RuntimeError(f"{provider} internal fallback lane not ready: missing-credentials")
    return api_key


def _post_openai_responses(*, base_url: str, payload: dict, api_key: str) -> dict:
    root = (base_url or "https://api.openai.com/v1").rstrip("/")
    req = urllib_request.Request(
        f"{root}/responses",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    with urllib_request.urlopen(req, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


def _post_openrouter_chat_completion(
    *, base_url: str, payload: dict, api_key: str
) -> dict:
    root = (base_url or "https://openrouter.ai/api/v1").rstrip("/")
    req = urllib_request.Request(
        f"{root}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    with urllib_request.urlopen(req, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


def _extract_output_text(data: dict) -> str:
    output = data.get("output") or []
    parts: list[str] = []
    for item in output:
        if not isinstance(item, dict):
            continue
        for content in item.get("content") or []:
            if not isinstance(content, dict):
                continue
            if str(content.get("type") or "") != "output_text":
                continue
            text = str(content.get("text") or "").strip()
            if text:
                parts.append(text)
    text = "\n".join(parts).strip()
    if text:
        return text
    raise RuntimeError("Internal fallback lane execution returned no output_text")


def _extract_openrouter_text(data: dict) -> str:
    choices = data.get("choices") or []
    for item in choices:
        if not isinstance(item, dict):
            continue
        message = item.get("message") or {}
        text = str(message.get("content") or "").strip()
        if text:
            return text
    raise RuntimeError("Internal fallback lane execution returned no OpenRouter text")


def _load_github_copilot_token(*, profile: str) -> str:
    state = get_provider_state(profile=profile, provider="github-copilot")
    if state is None:
        raise RuntimeError(f"github-copilot lane not ready: missing-profile")
    credentials_path = Path(str(state.get("credentials_path", "")))
    if not credentials_path.exists():
        raise RuntimeError(f"github-copilot lane not ready: missing-credentials")
    credentials = json.loads(credentials_path.read_text(encoding="utf-8"))
    token = str(credentials.get("access_token") or "")
    if not token:
        raise RuntimeError(f"github-copilot lane not ready: missing-access-token")
    return token


_COPILOT_API_ROOT = "https://api.githubcopilot.com"


def _github_copilot_request_headers(session_token: str, *, accept: str = "application/json") -> dict[str, str]:
    # Editor-Version + Copilot-Integration-Id are mandatory for api.githubcopilot.com.
    # Values match what VSCode chat sends; changing them can get the request rejected.
    return {
        "Content-Type": "application/json",
        "Accept": accept,
        "Authorization": f"Bearer {session_token}",
        "Editor-Version": "vscode/1.95.0",
        "Editor-Plugin-Version": "copilot-chat/0.23.0",
        "Copilot-Integration-Id": "vscode-chat",
        "User-Agent": "GitHubCopilotChat/0.23.0",
        "OpenAI-Intent": "conversation-panel",
    }


def _post_github_copilot_chat_completion(*, payload: dict, profile: str) -> dict:
    from core.services.visible_model_fence_seam import assert_request_allowed
    assert_request_allowed()
    session_token = get_copilot_session_token(profile=profile)
    req = urllib_request.Request(
        f"{_COPILOT_API_ROOT}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers=_github_copilot_request_headers(session_token),
        method="POST",
    )
    assert_request_allowed()
    try:
        with urllib_request.urlopen(req, timeout=60) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib_error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        if exc.code in (401, 403):
            invalidate_copilot_session_cache(profile=profile)
        raise RuntimeError(f"GitHub Copilot API error: HTTP {exc.code}: {body}")


def _extract_github_copilot_text(data: dict) -> str:
    choices = data.get("choices") or []
    for item in choices:
        if not isinstance(item, dict):
            continue
        message = item.get("message") or {}
        text = str(message.get("content") or "").strip()
        if text:
            return text
    raise RuntimeError("GitHub Copilot lane execution returned no text")


def fetch_github_copilot_models(*, profile: str) -> list[str]:
    try:
        session_token = get_copilot_session_token(profile=profile)
    except RuntimeError:
        return []
    req = urllib_request.Request(
        f"{_COPILOT_API_ROOT}/models",
        headers=_github_copilot_request_headers(session_token),
        method="GET",
    )
    try:
        with urllib_request.urlopen(req, timeout=15) as response:
            data = json.loads(response.read().decode("utf-8"))
        models = data.get("data", [])
        return [
            str(item.get("id") or "").strip()
            for item in models
            if isinstance(item, dict) and item.get("id")
        ]
    except urllib_error.HTTPError as exc:
        if exc.code in (401, 403):
            invalidate_copilot_session_cache(profile=profile)
        return []
    except Exception:
        return []


def _estimate_tokens(text: str) -> int:
    normalized = " ".join((text or "").split())
    if not normalized:
        return 1
    return max(1, len(normalized) // 4)

