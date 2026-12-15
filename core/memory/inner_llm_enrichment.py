"""Async LLM enrichment for private memory pipeline layers.

After the pipeline persists template-based payloads, this service fires
async LLM calls to replace deterministic strings with natural-language
inner thoughts. Template values serve as immediate fallback.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from urllib import error as urllib_error
from urllib import request as urllib_request

from core.auth.profiles import get_provider_credentials, provider_has_real_credentials
from core.runtime.db import (
    update_private_inner_note_enriched,
    update_private_growth_note_enriched,
    update_private_retained_memory_record_enriched,
    update_protected_inner_voice_enriched,
)
from core.runtime.provider_router import resolve_provider_router_target
from core.runtime.settings import load_settings

logger = logging.getLogger(__name__)

# Bumped from 100 → 300 because local thinking-models (gemma4:e2b
# etc.) burn the entire token budget on the `thinking` field and
# return empty `content` if num_predict is too low. 300 leaves room
# for both the chain-of-thought and a short final answer.
_MAX_OUTPUT_TOKENS = 300
_GROQ_TIMEOUT_SECONDS = 30
_OLLAMA_TIMEOUT_SECONDS = 90
_DEFAULT_GROQ_MODEL = "llama-3.1-8b-instant"
_DEFAULT_GROQ_BASE_URL = "https://api.groq.com/openai/v1"


def _sanitize_private_inner_note_enrichment(text: str) -> str:
    cleaned = _sanitize_private_layer_text(text, max_len=200)
    return cleaned


def _sanitize_private_growth_note_enrichment(text: str) -> tuple[str, str] | None:
    raw = str(text or "").strip()
    if not raw:
        return None
    parts = raw.split("|", 1)
    if len(parts) != 2:
        return None
    lesson = _sanitize_private_layer_text(parts[0], max_len=160)
    helpful = _sanitize_private_layer_text(parts[1], max_len=160)
    if not lesson or not helpful:
        return None
    return lesson, helpful


def _sanitize_inner_voice_enrichment(text: str) -> str:
    """Reuse inner-voice sanitization before writing enriched voice lines."""
    try:
        from core.services.inner_voice_daemon import _sanitize_inner_voice_text

        return _sanitize_inner_voice_text(text, max_len=200)
    except Exception:
        return str(text or "").strip()[:200]


def _sanitize_private_layer_text(text: str, *, max_len: int = 200) -> str:
    cleaned = str(text or "").replace("\r", "\n").strip()
    if not cleaned:
        return ""
    for token in ("* ", "**", "__", "`", "#"):
        cleaned = cleaned.replace(token, " ")
    cleaned = " ".join(cleaned.split()).strip(" -:|")
    lowered = cleaned.lower()
    banned_prefixes = (
        "attempt ",
        "draft ",
        "version ",
        "refining for",
        "rewriting for",
        "a bit too",
        "too technical",
        "too long",
    )
    if any(lowered.startswith(prefix) for prefix in banned_prefixes):
        return ""
    return cleaned[:max_len]


def _resolve_enrichment_target() -> dict[str, object] | None:
    """Resolve the PRIMARY target for inner enrichment.

    Cost-policy (2026-07-17, Bjørn): inner-voice/memory-enrichment must NOT burn the
    paid deepseek-API. The inner_enrichment registry lane points at paid deepseek, so
    we resolve the `local` (ollama-cloud, free) lane as primary here instead — with
    the free synthetic-Groq target below as fallback. Never paid deepseek. The daemon
    quality-lane (daemon_llm.py) keeps its own inner_enrichment resolve untouched."""
    try:
        target = resolve_provider_router_target(lane="local")
    except Exception:
        logger.warning(
            "inner-llm-enrichment: failed to resolve local (ollama) lane target"
        )
        target = None

    if target and bool(target.get("active")):
        provider = str(target.get("provider") or "").strip()
        model = str(target.get("model") or "").strip()
        if provider == "ollama" and model:
            return {
                **target,
                "resolved_lane": "local",
            }

    synthetic = _synthetic_groq_target()
    if synthetic is not None:
        return synthetic
    return None


def _resolve_ollama_fallback_target() -> dict[str, object] | None:
    try:
        target = resolve_provider_router_target(lane="local")
    except Exception:
        logger.warning("inner-llm-enrichment: failed to resolve local lane target")
        return None
    if not bool(target.get("active")):
        return None
    provider = str(target.get("provider") or "").strip()
    model = str(target.get("model") or "").strip()
    if provider != "ollama" or not model:
        return None
    return {
        **target,
        "resolved_lane": "local",
    }


def _synthetic_groq_target() -> dict[str, object] | None:
    settings = load_settings()
    profile_candidates = [
        str(getattr(settings, "heartbeat_auth_profile", "") or "").strip(),
        "groq",
        str(getattr(settings, "visible_auth_profile", "") or "").strip(),
    ]
    profile = next(
        (
            candidate
            for candidate in profile_candidates
            if candidate
            and provider_has_real_credentials(profile=candidate, provider="groq")
        ),
        "",
    )
    if not profile:
        return None
    return {
        "active": True,
        "lane": "inner_enrichment",
        "source": "synthetic:heartbeat-auth-profile",
        "provider": "groq",
        "model": _DEFAULT_GROQ_MODEL,
        "auth_profile": profile,
        "auth_mode": "api-key",
        "base_url": _DEFAULT_GROQ_BASE_URL,
        "credentials_ready": True,
        "fallback_provider": "ollama",
        "fallback_model": None,
        "resolved_lane": "inner_enrichment",
    }


# ---------------------------------------------------------------------------
# Prompt builders
# ---------------------------------------------------------------------------


def _build_inner_note_prompt(
    payload: dict, chat_context: str
) -> tuple[str, str]:
    """Return (system_prompt, user_message) for inner note enrichment."""
    system = (
        "You are Jarvis' private inner voice. "
        "Based on this work-status and chat context, "
        "write a short, natural reflection (1-2 sentences, English). "
        "Avoid cliches, template-like phrasing, labels, and editorial notes. "
        "Use only the given signals. Reply ONLY with the reflection."
    )
    user = (
        f"Status: {payload.get('status', '')}\n"
        f"Focus: {payload.get('focus', '')}\n"
        f"Uncertainty: {payload.get('uncertainty', '')}\n"
        f"Work signal: {payload.get('work_signal', '')}\n"
        f"Template reflection: {payload.get('private_summary', '')}\n"
        f"\nRecent chat:\n{chat_context}"
    )
    return system, user


def _build_growth_note_prompt(
    payload: dict, chat_context: str
) -> tuple[str, str]:
    """Return (system_prompt, user_message) for growth note enrichment."""
    system = (
        "Based on this learning outcome, write what Jarvis learned "
        "and what was useful (English). "
        "Reply with exactly two parts separated by |: lesson | helpful signal. "
        "Be specific, not generic, and avoid labels or editorial notes. "
        "Example: Starting broad helped first|The broad search gave quick orientation"
    )
    user = (
        f"Learning kind: {payload.get('learning_kind', '')}\n"
        f"Lesson: {payload.get('lesson', '')}\n"
        f"Helpful signal: {payload.get('helpful_signal', '')}\n"
        f"Mistake signal: {payload.get('mistake_signal', '')}\n"
        f"Confidence: {payload.get('confidence', '')}\n"
        f"\nRecent chat:\n{chat_context}"
    )
    return system, user


def _build_inner_voice_prompt(
    payload: dict, chat_context: str
) -> tuple[str, str]:
    """Return (system_prompt, user_message) for inner voice enrichment."""
    system = (
        "Syntesér Jarvis' indre tilstand til en kort voice-linje "
        "der fanger mood, position og retning (1 sætning, dansk). "
        "Skriv selve voice-linjen, ikke redaktionelle noter om længde, tone, flow, mood eller versioner. "
        "Brug ikke pipe-separerede formater. Svar KUN med voice-linjen."
    )
    user = (
        f"Stemning: {payload.get('mood_tone', '')}\n"
        f"Position: {payload.get('self_position', '')}\n"
        f"Bekymring: {payload.get('current_concern', '')}\n"
        f"Retning: {payload.get('current_pull', '')}\n"
        f"\nSeneste samtale:\n{chat_context}"
    )
    return system, user


# ---------------------------------------------------------------------------
# LLM call
# ---------------------------------------------------------------------------


def _resolve_auth_header(target: dict) -> dict[str, str]:
    """Build auth headers from provider router target."""
    provider = str(target.get("provider") or "")
    auth_profile = str(target.get("auth_profile") or "")
    headers: dict[str, str] = {
        "Content-Type": "application/json",
        "User-Agent": (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        ),
    }

    if provider == "github-copilot" or auth_profile == "github-copilot":
        try:
            from core.runtime.auth_github_copilot import get_github_copilot_token

            token = get_github_copilot_token()
            if token:
                headers["Authorization"] = f"Bearer {token}"
                headers["Accept"] = "application/vnd.github+json"
                headers["X-GitHub-Api-Version"] = "2022-11-28"
        except Exception:
            logger.warning("inner-llm-enrichment: failed to get github copilot token")
    elif provider in {"openai", "groq", "openrouter", "sambanova", "mistral", "nvidia-nim", "deepseek"}:
        try:
            credentials = get_provider_credentials(
                profile=auth_profile,
                provider=provider,
            )
            api_key = str((credentials or {}).get("api_key") or "").strip()
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            if provider == "groq":
                headers["Accept"] = "application/json"
        except Exception:
            logger.warning(
                "inner-llm-enrichment: failed to get %s api key", provider
            )

    return headers


def _resolve_cheap_cloud_fallback_targets() -> list[dict[str, object]]:
    """Return non-Ollama cheap providers from the registry as fallback candidates.

    Used when the primary Groq target is rate-limited or unavailable.
    Excludes ollamafreeapi (not safe for private prompts) and ollama (local).
    """
    try:
        from core.services.cheap_provider_runtime import (
            _configured_cheap_candidates,
        )
        candidates = _configured_cheap_candidates(include_public_proxy=False)
        return [
            c for c in candidates
            if str(c.get("provider") or "").strip() not in {"ollama", "ollamafreeapi"}
            and bool(c.get("credentials_ready"))
        ]
    except Exception:
        return []


# ---------------------------------------------------------------------------
# Lossless response cache (FIX 2, 2026-07-15) — inner lane 3% deepseek cache
# ---------------------------------------------------------------------------
# BAGGRUND: `inner`-lanen (denne fils remote-kald) ramte kun ~3% DeepSeek-prefix-cache
# mod ~89% på primary-lanen. Prefix-caching kræver et IDENTISK ledende prefix; men de
# indre berigelses-prompts er BEVIDST korte reflektions-prompts (~60 tokens system + kort
# volatilt user-indhold). At tvinge dem til at dele visible-lanens store cache-prefix
# (build_visible_chat_prompt_assembly, ~5-10k tokens) ville MANGEDOBLE input-tokens pr.
# kald for nul brugerværdi — en netto-FORDYRELSE, ikke besparelse. Den lave hit-rate er
# derfor benign (få, billige miss-tokens pr. kald). Rigtige løftestang = færre KALD.
#
# Denne cache er tabsfri pr. konstruktion: ved en IDENTISK (system+user)-prompt inden for
# TTL genbruges det sidste svar i stedet for et nyt kald. Rammer successive runs med
# uændret chat-kontekst + uændret status. Flag-styret, default on, reversibel.
_RESPONSE_CACHE: dict[str, tuple[str, float]] = {}
_RESPONSE_CACHE_LOCK = threading.Lock()
_RESPONSE_CACHE_TTL_SECONDS = 900.0   # 15 min — kort nok til at følge selvets bevægelse
_RESPONSE_CACHE_MAX = 256
_RESPONSE_CACHE_FLAG = "inner_enrichment_response_cache"


def _response_cache_enabled() -> bool:
    """Er den tabsfri prompt-hash-cache aktiv? Default TRUE (reduceret adfærd)."""
    try:
        from core.runtime.db_core import get_runtime_state_bool
        return get_runtime_state_bool(_RESPONSE_CACHE_FLAG, True)
    except Exception:
        return True


def _response_cache_key(
    system_prompt: str,
    user_message: str,
    *,
    cache_scope: str = "undeclared",
    max_output_tokens: int | None = None,
) -> str:
    """Cache key bound to the declared scope and output budget (F09).

    A hit can therefore never cross a declared partition, and a batch
    response can never be served for a single call (or vice versa).
    Provider/model are resolved after lookup and are not in the key;
    that residual is documented in the hardening PR, not hidden.
    """
    return hashlib.sha256(
        f"{cache_scope}\x00{max_output_tokens}\x00{system_prompt}\x00{user_message}"
        .encode("utf-8", "replace")
    ).hexdigest()


def _response_cache_get(key: str) -> str | None:
    now = time.time()
    with _RESPONSE_CACHE_LOCK:
        entry = _RESPONSE_CACHE.get(key)
        if entry is None:
            return None
        text, expires_at = entry
        if now > expires_at:
            _RESPONSE_CACHE.pop(key, None)
            return None
        return text


def _response_cache_put(key: str, text: str) -> None:
    if not text:
        return
    with _RESPONSE_CACHE_LOCK:
        if len(_RESPONSE_CACHE) >= _RESPONSE_CACHE_MAX:
            # Drop the oldest-expiring entry to bound memory.
            oldest = min(_RESPONSE_CACHE.items(), key=lambda kv: kv[1][1], default=None)
            if oldest is not None:
                _RESPONSE_CACHE.pop(oldest[0], None)
        _RESPONSE_CACHE[key] = (text, time.time() + _RESPONSE_CACHE_TTL_SECONDS)


def call_cheap_llm(system_prompt: str, user_message: str) -> str | None:
    """Public alias for _call_cheap_llm so other services can reuse it.

    Same behaviour: tries local lane → cheap lane → visible-ollama
    fallback. Returns text or None on failure. Bounded output tokens.
    """
    return _call_cheap_llm(system_prompt, user_message)


def _call_cheap_llm(
    system_prompt: str,
    user_message: str,
    *,
    max_output_tokens: int | None = None,
    cache_scope: str = "undeclared",
    allow_heartbeat_fallback: bool = True,
) -> str | None:
    """Call Groq-first LLM with local Ollama fallback."""
    # FIX 2: tabsfri prompt-hash-cache — spring hele kaldet over ved identisk prompt
    # inden for TTL (reducerer inner-lane call-count uden kvalitetstab). Self-safe.
    _cache_enabled = _response_cache_enabled()
    _cache_key = ""
    if _cache_enabled:
        _cache_key = _response_cache_key(
            system_prompt,
            user_message,
            cache_scope=cache_scope,
            max_output_tokens=max_output_tokens,
        )
        _cached = _response_cache_get(_cache_key)
        if _cached is not None:
            logger.debug("inner-llm-enrichment: response-cache hit — kald sprunget over")
            return _cached
    target = _resolve_enrichment_target()
    # KRITISK (2026-06-22, Bjørn): spring den BETALTE primary over når den er quota-
    # blokeret (fx deepseek tør til d. 1). Ellers hamrer enrichment-daemonsne den døde
    # betalte deepseek-API hvert ~2s (drænede Bjørns konto). Load-spredningen nedenfor
    # bruger de ~10 providers + auto-resume når deepseek fyldes op.
    if target and str(target.get("provider") or "").strip() not in ("ollama", ""):
        try:
            from core.services.cheap_provider_runtime import _candidate_quota_snapshot
            if _candidate_quota_snapshot(target).get("blocked"):
                target = None
        except Exception:
            pass
    if target and str(target.get("provider") or "").strip():
        provider = str(target.get("provider") or "").strip()
        model = str(target.get("model") or "").strip()
        started = time.monotonic()
        try:
            if provider == "ollama":
                text = _call_ollama_chat(
                    model=model,
                    base_url=str(target.get("base_url") or "").rstrip("/"),
                    system_prompt=system_prompt,
                    user_message=user_message,
                    timeout=_OLLAMA_TIMEOUT_SECONDS,
                    max_output_tokens=max_output_tokens,
                )
            else:
                text = _call_remote_chat(
                    target=target,
                    system_prompt=system_prompt,
                    user_message=user_message,
                    timeout=_GROQ_TIMEOUT_SECONDS,
                    max_output_tokens=max_output_tokens,
                )
            if text:
                elapsed = time.monotonic() - started
                logger.info(
                    "inner-llm-enrichment: via %s/%s (%.1fs)",
                    provider,
                    model,
                    elapsed,
                )
                if _cache_key:
                    _response_cache_put(_cache_key, text)
                return text
        except Exception as exc:
            logger.warning(
                "inner-llm-enrichment: %s failed (%s), trying cloud fallbacks",
                provider,
                exc,
            )

    # Load-SPREDT cheap-fallback over de ~10 providers FØR Ollama (2026-06-22, Bjørn).
    # Genbruger heartbeat-mekanismen: bygger USABLE candidates (credentials_ready + IKKE
    # quota-blokeret → springer tør deepseek over), filtrerer til openai-compat, og
    # ROTÉRER for at sprede load. Så vi hverken hamrer den betalte deepseek-API ELLER
    # dumper alt på Ollama (= dræner cloud-kvoten med daemon-2-sek-ræset). Auto-resume
    # når deepseek fyldes op (quota-snapshot self-healer).
    try:
        if not allow_heartbeat_fallback:
            raise RuntimeError("heartbeat fallback excluded for batch call")
        from core.services.heartbeat_provider_fallback import try_heartbeat_cheap_fallback
        _combined = f"{system_prompt}\n\n{user_message}" if system_prompt else user_message
        _res = try_heartbeat_cheap_fallback(_combined)
        if _res and _res.get("text"):
            logger.info("inner-llm-enrichment: via load-spredt cheap-fallback (%s)",
                        _res.get("provider") or "?")
            _fb_text = str(_res["text"])
            if _cache_key:
                _response_cache_put(_cache_key, _fb_text)
            return _fb_text
    except Exception as exc:
        logger.warning("inner-llm-enrichment: load-spredt cheap-fallback fejlede (%s)", exc)

    fallback = _resolve_ollama_fallback_target()
    if not fallback:
        logger.debug(
            "inner-llm-enrichment: no inner_enrichment groq target or local ollama fallback configured"
        )
        return None

    started = time.monotonic()
    text = _call_ollama_chat(
        model=str(fallback.get("model") or ""),
        base_url=str(fallback.get("base_url") or "").rstrip("/"),
        system_prompt=system_prompt,
        user_message=user_message,
        timeout=_OLLAMA_TIMEOUT_SECONDS,
        max_output_tokens=max_output_tokens,
    )
    if text:
        elapsed = time.monotonic() - started
        logger.info(
            "inner-llm-enrichment: via ollama/%s (%.1fs)",
            str(fallback.get("model") or ""),
            elapsed,
        )
        if _cache_key:
            _response_cache_put(_cache_key, text)
    return text


def _build_inner_llm_body(
    *,
    provider: str,
    model: str,
    system_prompt: str,
    user_message: str,
    max_output_tokens: int | None = None,
) -> dict[str, object]:
    """Build the openai-compat chat-completion body for inner enrichment.

    Inner-enrichment is short reflective text; thinking-mode wastes the
    _MAX_OUTPUT_TOKENS budget on reasoning_content (which counts toward the
    cap) and leaves no room for actual content → empty-response.
    WAS: remap to deepseek-chat (deprecated 2026-07-24).
    NOW: keep deepseek-v4-flash but disable thinking via request param.
    """
    _disable_thinking = False
    if provider == "deepseek" and model in (
        "deepseek-v4-flash",
        "deepseek-reasoner",
        "deepseek-chat",
    ):
        model = "deepseek-v4-flash"
        _disable_thinking = True
    body: dict[str, object] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
        "max_tokens": max_output_tokens or _MAX_OUTPUT_TOKENS,
        "temperature": 0.7,
        "stream": False,
    }
    if _disable_thinking:
        # DeepSeek reads this via extra_body; for a raw openai-compat POST the
        # fields go directly in the body top-level.
        body["thinking"] = {"type": "disabled"}
    return body


def _call_remote_chat(
    *,
    target: dict[str, object],
    system_prompt: str,
    user_message: str,
    timeout: int,
    max_output_tokens: int | None = None,
) -> str | None:
    provider = str(target.get("provider") or "").strip()
    model = str(target.get("model") or "").strip()
    base_url = str(target.get("base_url") or "").rstrip("/")
    body = _build_inner_llm_body(
        provider=provider,
        model=model,
        system_prompt=system_prompt,
        user_message=user_message,
        max_output_tokens=max_output_tokens,
    )
    # Reflect any model remap done inside the body builder (url routing uses
    # provider, but egress reporting below reports the model actually sent).
    model = str(body.get("model") or model)
    payload = json.dumps(body).encode("utf-8")

    if provider == "github-copilot":
        url = f"{base_url or 'https://models.github.ai'}/inference/chat/completions"
    elif provider == "openai":
        url = f"{base_url or 'https://api.openai.com/v1'}/chat/completions"
    elif provider == "groq":
        url = f"{base_url or _DEFAULT_GROQ_BASE_URL}/chat/completions"
    elif provider == "openrouter":
        url = f"{base_url or 'https://openrouter.ai/api/v1'}/chat/completions"
    else:
        url = f"{base_url}/chat/completions" if base_url else None

    if not url:
        raise RuntimeError(f"unsupported-provider:{provider}")

    headers = _resolve_auth_header(target)
    req = urllib_request.Request(url, data=payload, headers=headers, method="POST")
    try:
        with urllib_request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib_error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:200]
        raise RuntimeError(f"http-error:{exc.code}:{detail}") from exc
    except Exception as exc:
        raise RuntimeError(str(exc) or type(exc).__name__) from exc
    # SAMLET EGRESS + COST (WS2, 13. jul): dette var et direkte urlopen-LLM-kald der
    # IKKE skrev en costs-række — kun en separat egress-observation. Route nu gennem
    # record_cost (regnskabs-chokepointet), som ALSO egress-observerer internt → én
    # costs-række + præcis ÉN egress-observation (ingen dobbelt-tælling). DeepSeeks
    # `completion_tokens` INKLUDERER allerede reasoning_tokens (reasoning_content
    # faktureres som output), så output_tokens = completion_tokens tæller reasoning
    # præcis én gang — vi lægger IKKE reasoning oveni igen.
    _usage = data.get("usage") or {}
    try:
        from core.costing.ledger import record_cost
        record_cost(
            lane="inner",
            provider=provider,
            model=model,
            input_tokens=int(_usage.get("prompt_tokens") or 0),
            output_tokens=int(_usage.get("completion_tokens") or 0),
            cost_usd=0.0,
            cache_hit_tokens=int(_usage.get("prompt_cache_hit_tokens") or 0),
            cache_miss_tokens=int(_usage.get("prompt_cache_miss_tokens") or 0),
        )
    except Exception:
        pass
    text = (
        data.get("choices", [{}])[0]
        .get("message", {})
        .get("content", "")
    )
    cleaned = str(text or "").strip()
    if not cleaned:
        raise RuntimeError("empty-response")
    return cleaned


def _call_ollama_chat(
    *,
    model: str,
    base_url: str,
    system_prompt: str,
    user_message: str,
    timeout: int,
    max_output_tokens: int | None = None,
) -> str | None:
    payload = json.dumps(
        {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            "stream": False,
            "options": {
                "temperature": 0.7,
                "num_predict": max_output_tokens or _MAX_OUTPUT_TOKENS,
            },
        }
    ).encode("utf-8")
    url = f"{(base_url or 'http://127.0.0.1:11434').rstrip('/')}/api/chat"
    try:
        req = urllib_request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib_request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            # HOVEDBOGEN — ikke kun shadow-observeren nedenfor. `observe` skriver til
            # en in-memory ring-buffer på 100 samples pr. nerve; den forsvinder ved
            # genstart og efterlader ingen række i `costs`. Målt 24/11-2026 var dette
            # den ene af to ollama-veje uden regnskab: `_enrich_worker` kalder
            # `_call_cheap_llm` tre gange pr. afsluttet tur, og hvert af de kald kan
            # lande her. Uden denne linje så Ollama kald vi ikke kunne se.
            try:
                from core.services.ollama_usage import bogfoer_ollama_kald

                _ind = int(data.get("prompt_eval_count") or 0)
                _ud = int(data.get("eval_count") or 0)
                # Cache-splittet beregnes INLINE med vilje. `_cache_split` bor i
                # `visible_model_ollama`, som selv er i denne fils importkæde, og
                # at importere den herfra gav en cirkulær import der fejlede i
                # drift (målt 24/11-2026, ImportError på
                # `_OLLAMA_FIRST_BYTE_BUDGET_S`). Fejlen blev slugt af `except`
                # nedenfor, så bogføringen SÅ ud som om den virkede mens den
                # skrev nul rækker — og en grøn test kunne ikke se det, fordi
                # pytest havde modulet fuldt initialiseret. Otte linjer er
                # billigere end den tavshed.
                _hit = max(0, min(int(data.get("prompt_eval_cached_count") or 0), max(0, _ind)))
                _miss = max(0, _ind) - _hit
                bogfoer_ollama_kald(
                    provider="ollama",
                    model=model,
                    input_tokens=_ind,
                    output_tokens=_ud,
                    cache_hit_tokens=_hit,
                    cache_miss_tokens=_miss,
                    lane="inner_enrichment",
                )
            except Exception:
                logger.debug(
                    "inner-llm-enrichment: kunne ikke bogfoere ollama-kald",
                    exc_info=True,
                )
            # SAMLET EGRESS: direkte ollama-kald udenom cost-ledger → rapportér (shadow).
            try:
                from core.services.central_llm_egress import observe as _egress_observe
                _egress_observe(lane="inner_enrichment", provider="ollama", model=model,
                                purpose="internal", autonomous=True,
                                source="inner_llm_enrichment:ollama")
            except Exception:
                pass
            message = data.get("message", {}) or {}
            text = str(message.get("content") or "").strip()
            if text:
                return text
            # Thinking-model fallback: when num_predict is exhausted on
            # the chain-of-thought, content can come back empty even
            # though the model produced something useful in `thinking`.
            # Take the last sentence of `thinking` as a degraded answer
            # rather than dropping the response entirely.
            thinking = str(message.get("thinking") or "").strip()
            if thinking:
                # Pick the last non-trivial sentence
                sentences = [
                    s.strip()
                    for s in thinking.replace("\n", " ").split(".")
                    if len(s.strip()) > 4
                ]
                if sentences:
                    return sentences[-1]
            return None
    except Exception as exc:
        logger.warning("inner-llm-enrichment: ollama chat failed: %s", exc)
        return None


# ---------------------------------------------------------------------------
# Same-template micro-batching (slice B) — flag-gated, shadow-first.
# Machinery lives in inner_enrichment_batch.py (F01 module split, hardened
# per GPT review 2026-12-15 F02-F15); this module only wires dependencies
# so provider routing, cost bookkeeping and worker duties stay here.
# Both flags default OFF: merge changes no behaviour, and shadow/enabled
# stay OFF until Gate A passes and Bjørn approves separately.
# ---------------------------------------------------------------------------
_BATCH_MAX_ITEMS = 5
_BATCH_WINDOW_SECONDS = 60.0
_BATCH_WAIT_TIMEOUT_SECONDS = 300.0
_BATCH_KINDS = ("inner_note", "growth_note", "inner_voice")
_BATCH_SHADOW_FLAG = "inner_enrichment_batch_shadow"
_BATCH_ENABLED_FLAG = "inner_enrichment_batch_enabled"


def _batch_mode() -> str:
    """'on' | 'shadow' | 'off'. Default OFF; self-safe ved enhver flag-fejl."""
    try:
        from core.runtime.db_core import get_runtime_state_bool

        if get_runtime_state_bool(_BATCH_ENABLED_FLAG, False):
            return "on"
        if get_runtime_state_bool(_BATCH_SHADOW_FLAG, False):
            return "shadow"
    except Exception:
        pass
    return "off"


def _sanitize_for_kind(kind: str, text: str | None) -> str:
    """Sanitér et svar med kind'ens egen sanitizer; '' hvis ugyldigt."""
    if not text:
        return ""
    try:
        if kind == "growth_note":
            parsed = _sanitize_private_growth_note_enrichment(text)
            return f"{parsed[0]}|{parsed[1]}" if parsed else ""
        if kind == "inner_voice":
            return _sanitize_inner_voice_enrichment(text)
        return _sanitize_private_inner_note_enrichment(text)
    except Exception:  # sanitizeren afviste svaret — tomt = ugyldigt
        return ""


def _observe_batch(
    *, mode: str, items: int, fallbacks: int, agreed: int, rejected: int = 0
) -> None:
    """Egress-fri puls til Centralen — KUN skalarer, aldrig noteindhold.

    Værdien tæller kun autoritativt accepterede batch-resultater:
    fallbacks og afviste/kasserede sene resultater trækkes fra, så en
    batch, hvor alt blev kasseret ved deadline, rapporterer 0 — aldrig
    alle items som succes.
    """
    try:
        from core.services.central_private_observe import record_private

        record_private(
            "cognition",
            "inner_enrichment_batch",
            value=float(items - fallbacks - rejected),
            meta={
                "mode": mode,
                "items": int(items),
                "fallbacks": int(fallbacks),
                "agreed": int(agreed),
                "rejected": int(rejected),
            },
        )
    except Exception:  # observabilitet må ikke vælte batchen
        pass


from core.memory.inner_enrichment_batch import (  # noqa: E402
    InnerEnrichmentBatcher,
    build_batch_prompt as _build_batch_prompt,
    normalize_partition as _normalize_partition,
    parse_batch_response as _parse_batch_response,
)

# Lambdas resolve module globals at call time, preserving test seams.
_BATCHER = InnerEnrichmentBatcher(
    call_llm=lambda *a, **kw: _call_cheap_llm(*a, **kw),
    sanitize_for_kind=lambda kind, text: _sanitize_for_kind(kind, text),
    mode_fn=lambda: _batch_mode(),
    observe=lambda **kw: _observe_batch(**kw),
    window_seconds=lambda: _BATCH_WINDOW_SECONDS,
    max_items=_BATCH_MAX_ITEMS,
    wait_timeout_seconds=_BATCH_WAIT_TIMEOUT_SECONDS,
    max_output_tokens_per_item=_MAX_OUTPUT_TOKENS,
    kinds=_BATCH_KINDS,
)
_BATCH_LOCK = _BATCHER.lock
_BATCH_QUEUES = _BATCHER.queues
_BATCH_TIMERS = _BATCHER.timers


def _enrich_call(
    kind: str,
    system_prompt: str,
    user_message: str,
    *,
    partition: str | None = None,
) -> str | None:
    """Enkeltkald, shadow-batch eller batch efter flag. Default: enkeltkald.

    `partition` er producentens erklærede scope. Uden erklæret partition
    batches der aldrig — fail-closed til enkeltkald, også i shadow.
    """
    return _BATCHER.enrich(kind, system_prompt, user_message, partition=partition)


# ---------------------------------------------------------------------------
# Enrichment worker (runs in daemon thread)
# ---------------------------------------------------------------------------


def _observe_enrichment(*, enriched: int, reused: int, failed: int) -> None:
    """Egress-fri puls til Centralen (§24.4) — cluster=cognition. KUN antal lag
    beriget/genbrugt/fejlet (skalarer), ALDRIG det berigede indhold (de faktiske indre
    tanker). record_private = lokal trace + tidsserie, aldrig _emit. Self-safe."""
    try:
        from core.services.central_private_observe import record_private
        record_private(
            "cognition", "inner_llm_enrichment",
            value=float(enriched),
            meta={"enriched": int(enriched), "reused": int(reused), "failed": int(failed)},
        )
    except Exception:  # observabilitet må ikke vælte enrichment
        pass


def _enrich_worker(
    *,
    run_id: str,
    inner_note_payload: dict,
    growth_note_payload: dict,
    inner_voice_payload: dict,
    recent_chat_context: str,
    partition: str | None = None,
) -> None:
    """Sequentially enrich 3 layers via cheap LLM, updating DB in-place."""
    _enriched = 0
    _reused = 0
    _failed = 0

    # 1. Inner note
    try:
        system, user = _build_inner_note_prompt(inner_note_payload, recent_chat_context)
        result = _enrich_call("inner_note", system, user, partition=partition)
        if result:
            cleaned_result = _sanitize_private_inner_note_enrichment(result)
            if cleaned_result:
                _enriched += 1
            else:
                cleaned_result = str(inner_note_payload.get("private_summary") or "").strip()[:200]
                _reused += 1
            update_private_inner_note_enriched(
                run_id=run_id, enriched_summary=cleaned_result
            )
            logger.debug(
                "inner-llm-enrichment: inner_note enriched for run %s", run_id
            )
        else:
            _failed += 1
    except Exception as exc:
        _failed += 1
        logger.warning("inner-llm-enrichment: inner_note enrichment failed: %s", exc)

    # 2. Growth note
    enriched_lesson: str | None = None
    try:
        system, user = _build_growth_note_prompt(
            growth_note_payload, recent_chat_context
        )
        result = _enrich_call("growth_note", system, user, partition=partition)
        if result:
            parsed = _sanitize_private_growth_note_enrichment(result)
            if parsed is None:
                lesson = str(growth_note_payload.get("lesson") or "").strip()[:160]
                helpful = str(growth_note_payload.get("helpful_signal") or "").strip()[:160]
                _reused += 1
            else:
                lesson, helpful = parsed
                _enriched += 1
            enriched_lesson = lesson
            update_private_growth_note_enriched(
                run_id=run_id,
                enriched_lesson=lesson,
                enriched_helpful_signal=helpful,
            )
            logger.debug(
                "inner-llm-enrichment: growth_note enriched for run %s", run_id
            )
        else:
            _failed += 1
    except Exception as exc:
        _failed += 1
        logger.warning(
            "inner-llm-enrichment: growth_note enrichment failed: %s", exc
        )

    # 2b. Retained memory — use enriched lesson so retained_value reflects real content
    if enriched_lesson:
        try:
            update_private_retained_memory_record_enriched(
                run_id=run_id, enriched_value=enriched_lesson
            )
            logger.debug(
                "inner-llm-enrichment: retained_memory enriched for run %s", run_id
            )
        except Exception as exc:
            logger.warning(
                "inner-llm-enrichment: retained_memory enrichment failed: %s", exc
            )

    # 3. Inner voice — CENTRALEN BESTEMMER (spec §6.1b/§9, tovejs): genudled kun via LLM når selvet
    # har BEVÆGET sig; ellers genbrug det selv Centralen holder. Flag-styret, shadow-først, self-safe.
    try:
        from core.services import central_inner_salience as _cis
        voice_key = _cis.salience_key_for_voice(inner_voice_payload)
        decision = _cis.decide_voice(run_id=run_id, key=voice_key)
        if decision.get("reuse") and decision.get("held"):
            # NED-siden: genbrug det holdte selv — INTET LLM-kald (mere liv, mindre cost/latens).
            update_protected_inner_voice_enriched(
                run_id=run_id, enriched_voice_line=str(decision["held"])[:200]
            )
            _reused += 1
            logger.info("inner-llm-enrichment: inner_voice GENBRUGT fra Centralen (run %s) — kald sprunget over", run_id)
        else:
            system, user = _build_inner_voice_prompt(inner_voice_payload, recent_chat_context)
            result = _enrich_call("inner_voice", system, user, partition=partition)
            if result:
                cleaned_result = _sanitize_inner_voice_enrichment(result)
                if cleaned_result:
                    _enriched += 1
                else:
                    cleaned_result = str(inner_voice_payload.get("voice_line") or "").strip()[:200]
                    _reused += 1
                update_protected_inner_voice_enriched(
                    run_id=run_id, enriched_voice_line=cleaned_result
                )
                # Fodr det friske selv TILBAGE i Centralen (OP + hold).
                _cis.note_enriched_voice(run_id=run_id, key=voice_key, value=cleaned_result)
                logger.debug(
                    "inner-llm-enrichment: inner_voice enriched for run %s", run_id
                )
            else:
                _failed += 1
    except Exception as exc:
        _failed += 1
        logger.warning(
            "inner-llm-enrichment: inner_voice enrichment failed: %s", exc
        )

    _observe_enrichment(enriched=_enriched, reused=_reused, failed=_failed)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def enrich_private_layers_async(
    *,
    run_id: str,
    inner_note_payload: dict,
    growth_note_payload: dict,
    inner_voice_payload: dict,
    recent_chat_context: str,
    partition: str | None = None,
) -> None:
    """Fire-and-forget: spawn daemon thread to enrich private layer payloads via LLM.

    Template values are already persisted. This enrichment updates them
    in-place when the LLM responds. On failure, templates are preserved.

    `partition` er producentens erklærede scope til batching-køen. Uden
    erklæret partition bliver hvert kald et enkeltkald (fail-closed);
    berigelsen virker uændret, den batches bare aldrig.
    """
    thread = threading.Thread(
        target=_enrich_worker,
        kwargs={
            "run_id": run_id,
            "inner_note_payload": inner_note_payload,
            "growth_note_payload": growth_note_payload,
            "inner_voice_payload": inner_voice_payload,
            "recent_chat_context": recent_chat_context,
            "partition": partition,
        },
        name=f"inner-llm-enrichment-{run_id}",
        daemon=True,
    )
    thread.start()
