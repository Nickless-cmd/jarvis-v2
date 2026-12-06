"""Heartbeat provider fallback — cheap cloud lane when primary (Groq) fails.

Keeps heartbeat_runtime.py from growing further. Extracted per Boy Scout rule
(heartbeat_runtime.py is 7221+ lines).

Supports:
- execute_openai_compat_heartbeat_prompt: OpenAI-chat/completions compatible
  providers — sambanova, mistral, nvidia-nim, openrouter (as backup direct call)
- try_heartbeat_cheap_fallback: iterates cheap lane (skip groq + ollamafreeapi)
  when the configured heartbeat provider is rate-limited or unavailable
"""
from __future__ import annotations

import itertools
import json
import time
import logging
from urllib import error as urllib_error
from urllib import request as urllib_request

logger = logging.getLogger(__name__)

_CHEAP_FALLBACK_TIMEOUT = 45
# Samlet loft for HELE faldkaeden (maalt 3/11-2026). Foer havde hver kandidat
# sin egen 45 s-graense, men kaeden havde intet samlet budget: 34 kandidater
# (kun 18 unikke) kunne i vaerste fald bruge 25 minutter inde i en
# cadence-producer hvis haarde loft er 75 s. To fejlende kandidater var nok
# til at spraenge det - og inner_voice_daemon gjorde det 9 gange i doegnet.
_CHEAP_FALLBACK_BUDGET_S = 25.0
# Et forsoeg der ikke kan naa at svare inden for dette er ikke et forsoeg.
_MIN_ATTEMPT_S = 3.0
_SKIP_FOR_HEARTBEAT: frozenset[str] = frozenset({"groq", "ollamafreeapi"})

# Round-robin so a single provider isn't hammered by every internal job while
# the primary lane is dry (2026-06-22). Each fallback call starts from a
# different ready candidate, spreading load across the ~10 providers.
_fallback_rotation = itertools.count()

# Providers supported via OpenAI-chat/completions API. Expanded 2026-06-22 to
# include the other free/cheap openai-compatible lanes (opencode, gemini,
# cloudflare) so the fallback rotation has real breadth to spread across — not
# just mistral — while the primary (deepseek) is dry. A provider that turns out
# not to be compatible simply fails its attempt and the loop tries the next.
_OPENAI_COMPAT_PROVIDERS = frozenset(
    {
        "sambanova", "mistral", "nvidia-nim", "openrouter", "openai", "deepseek",
        "opencode", "gemini", "cloudflare",
    }
)

# Known base URLs for providers that don't require runtime config
_PROVIDER_BASE_URLS: dict[str, str] = {
    "sambanova": "https://api.sambanova.ai/v1",
    "mistral": "https://api.mistral.ai/v1",
    "nvidia-nim": "https://integrate.api.nvidia.com/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "opencode": "https://opencode.ai/zen/v1",
    "deepseek": "https://api.deepseek.com/v1",
}


def execute_openai_compat_heartbeat_prompt(
    *, prompt: str, target: dict[str, str | bool],
    max_tokens: int = 1536, temperature: float = 0.7,
    timeout: float | None = None, lane: str = "compat_oneshot",
) -> dict[str, object]:
    """Call an OpenAI-chat/completions-compatible provider for heartbeat.

    Used for sambanova, mistral, nvidia-nim as configured heartbeat providers.
    Also reused by compact_llm for primary-lane summaries (deepseek), which
    needs a larger max_tokens and lower temperature — hence the kwargs
    (defaults preserve the original heartbeat behaviour exactly).
    Raises RuntimeError on failure (caller handles fallback).
    """
    from core.services.heartbeat_runtime import _load_provider_api_key

    provider = str(target.get("provider") or "").strip()
    model = str(target.get("model") or "").strip()
    auth_profile = str(target.get("auth_profile") or "").strip()
    base_url = (
        str(target.get("base_url") or "").strip()
        or _PROVIDER_BASE_URLS.get(provider, "")
    )
    if not base_url:
        raise RuntimeError(f"No base_url for provider: {provider}")

    api_key = _load_provider_api_key(provider=provider, profile=auth_profile)
    payload = json.dumps(
        {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "temperature": float(temperature),
            "max_tokens": int(max_tokens),  # default 1536; var 512 → trunkerede beslutnings-JSON (29. jun)
        }
    ).encode("utf-8")
    req = urllib_request.Request(
        f"{base_url.rstrip('/')}/chat/completions",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            ),
        },
        method="POST",
    )
    try:
        with urllib_request.urlopen(
            req, timeout=timeout if timeout is not None else _CHEAP_FALLBACK_TIMEOUT
        ) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib_error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:200]
        raise RuntimeError(f"http-error:{exc.code}:{detail}") from exc
    except Exception as exc:
        raise RuntimeError(str(exc) or type(exc).__name__) from exc

    message = ((data.get("choices") or [{}])[0]).get("message") or {}
    # 4/11-2026: `reasoning_content` er modellens TANKE, ikke dens svar. Da
    # outreach_composer brugte denne kalder, blev tankestroemmen gemt som
    # brugervendt besked — maalt: 3 af 3 outreach-tekster var prompt-traces
    # ("We need to produce a short message to Bjoern..."). En tanke maa aldrig
    # kunne forveksles med et svar: tomt content betyder tomt svar.
    text = str(message.get("content") or "").strip()
    if not text:
        raise RuntimeError(f"{provider} heartbeat execution returned no response")

    from core.services.heartbeat_runtime import _estimate_tokens
    usage = data.get("usage") or {}
    input_tokens = int(usage.get("prompt_tokens") or _estimate_tokens(prompt))
    output_tokens = int(usage.get("completion_tokens") or _estimate_tokens(text))
    # DeepSeek sender splittet med; udbydere der ikke goer, faar NUL — aldrig
    # et gaet. `record_cost` behandler saa al input som miss, hvilket er
    # konservativt og aerligt. Et opfundet split ville se ud som en maaling.
    cache_hit = int(usage.get("prompt_cache_hit_tokens") or 0)
    cache_miss = int(usage.get("prompt_cache_miss_tokens") or 0)

    # ── HOVEDBOGEN (14/9-2026) ──────────────────────────────────────────────
    # Det her er et AEGTE betalt kald, og returen sagde tidligere
    # `"cost_usd": 0.0` som et hardkodet tal. Ingen af de tre kaldere bogfoerte
    # — compact_llm (komprimering, identitets-skitse, truth-gate),
    # try_heartbeat_cheap_fallback og heartbeat_runtime. Pengene blev brugt og
    # stod ingen steder, og det var en del af svaret paa «hvem bruger DeepSeek».
    #
    # Bogfoeringen staar HER og ikke hos kalderne, saa ingen fremtidig kalder
    # kan glemme den. Den maa aldrig kunne vaelte kaldet: arbejdet er vigtigere
    # end sporet til det.
    #
    # Run-id'et er ikke pynt: `truth_gate_v2` kaldes fra `visible_runs`, altsaa
    # INDE i en af Bjoerns egne ture. Uden det ville betalt-lane-vagten melde
    # hans eget arbejde som et brud — og en vagt der raaber op om hans egne
    # ture bliver slaaet fra. Ejerskab skal maales, ikke gaettes; ukendt bliver
    # TOMT, aldrig et gaet.
    try:
        from core.costing.ledger import record_cost
        try:
            from core.services.session_context_resolve import aktivt_run_id
            run_id = aktivt_run_id("")
        except Exception:
            run_id = ""
        record_cost(
            lane=lane, provider=provider, model=model,
            input_tokens=input_tokens, output_tokens=output_tokens,
            cache_hit_tokens=cache_hit, cache_miss_tokens=cache_miss,
            run_id=run_id,
        )
    except Exception:
        logger.debug("compat_oneshot: kunne ikke bogfoere %s/%s", provider, model,
                     exc_info=True)

    return {
        "text": text,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cache_hit_tokens": cache_hit,
        "cache_miss_tokens": cache_miss,
        "execution_status": "success",
    }


def try_heartbeat_cheap_fallback(
    prompt: str, *, budget_s: float | None = None
) -> dict[str, object] | None:
    """Try cheap lane providers (skip groq + ollamafreeapi) as heartbeat fallback.

    Returns result dict on success, None if all candidates fail (or the
    budget runs out). Called when the configured heartbeat provider is
    rate-limited or dry.

    ``budget_s`` is the TOTAL wall-clock ceiling for the whole chain, not
    per candidate. Without it the chain is bounded only per call, so a
    caller with its own hard deadline (the cadence conductor: 75 s) could
    be blown by two slow candidates.
    """
    budget = _CHEAP_FALLBACK_BUDGET_S if budget_s is None else max(0.0, float(budget_s))
    deadline = time.monotonic() + budget
    try:
        from core.services.cheap_provider_runtime import (
            _configured_cheap_candidates,
            _candidate_quota_snapshot,
            _candidate_adaptive_snapshot,
        )
        candidates = _configured_cheap_candidates(
            include_public_proxy=False, skip_providers=_SKIP_FOR_HEARTBEAT
        )
    except Exception as exc:
        logger.warning("heartbeat_fallback: could not load cheap candidates: %s", exc)
        return None

    # Build the list of USABLE candidates first (ready, not quota-blocked,
    # openai-compat), then rotate among those. Rotating the full list didn't
    # spread: the blocked deepseek/nvidia prefix meant every call still fell on
    # the first usable one. Rotating the filtered list spreads load for real.
    usable: list[dict] = []
    for candidate in candidates:
        if not bool(candidate.get("credentials_ready")):
            continue
        try:
            if _candidate_quota_snapshot(candidate).get("blocked"):
                continue
        except Exception:
            pass
        provider = str(candidate.get("provider") or "").strip()
        model = str(candidate.get("model") or "").strip()
        if provider not in _OPENAI_COMPAT_PROVIDERS or not model:
            continue
        usable.append(candidate)

    # Samme (provider, model) stod flere gange paa listen - den samme doede
    # model blev forsoegt to gange mens budgettet loeb. Dedupe foer rotation,
    # saa rotationen fordeler LAST i stedet for at gentage en fejl.
    _set: set[tuple[str, str]] = set()
    deduped: list[dict] = []
    for candidate in usable:
        _key = (
            str(candidate.get("provider") or "").strip(),
            str(candidate.get("model") or "").strip(),
        )
        if _key in _set:
            continue
        _set.add(_key)
        deduped.append(candidate)
    usable = deduped

    if usable:
        _off = next(_fallback_rotation) % len(usable)
        usable = usable[_off:] + usable[:_off]

    tried = 0
    for candidate in usable:
        remaining = deadline - time.monotonic()
        if remaining < _MIN_ATTEMPT_S:
            logger.warning(
                "heartbeat_fallback: budget paa %.0fs brugt efter %d forsoeg - "
                "gaar tilbage uden svar",
                budget, tried,
            )
            break
        provider = str(candidate.get("provider") or "").strip()
        model = str(candidate.get("model") or "").strip()

        target: dict[str, str | bool] = {
            "provider": provider,
            "model": model,
            "auth_profile": str(candidate.get("auth_profile") or "").strip(),
            "base_url": str(candidate.get("base_url") or "").strip(),
        }
        tried += 1
        try:
            result = execute_openai_compat_heartbeat_prompt(
                prompt=prompt, target=target,
                timeout=min(remaining, _CHEAP_FALLBACK_TIMEOUT),
            )
            logger.info(
                "heartbeat_fallback: succeeded via %s/%s", provider, model
            )
            return result
        except Exception as exc:
            logger.warning(
                "heartbeat_fallback: %s/%s failed (%s), trying next",
                provider, model, exc,
            )
            # B10: provider-fejl synlig i Centralen (var stille logger.warning).
            try:
                from core.services.central_core import central
                central().observe({"cluster": "stream", "nerve": "provider_call",
                                   "provider": provider, "model": model,
                                   "outcome": "failed", "error": type(exc).__name__})
            except Exception:
                pass

    # Alle usable providers fejlede → udtømning er et oppetids-signal (var helt stille).
    try:
        from core.services.central_core import central
        central().observe({"cluster": "stream", "nerve": "provider_fallback",
                           "outcome": "exhausted", "tried": tried,
                           "candidates": len(usable)})
    except Exception:
        pass
    return None
