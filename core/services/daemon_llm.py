"""Shared LLM call for daemons — cheap lane first, heartbeat model fallback.

Includes prompt-hash response cache (Layer A) that skips LLM calls when
the same prompt is seen within the daemon's TTL window.
"""
from __future__ import annotations

import hashlib
import logging
import threading
import time

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Bølge 0 (Bjørn 3. jul): gør daemon_llm-choke-pointet (69 daemons) SYNLIGT i
# Centralen — mål cache-effektivitet pr. daemon. Lav hit-rate = prompten varierer
# (volatil kontekst) → kaldet går igennem = gentagelses-spild. Grundlag for
# saliens-cache (Bølge 1). Observe-only, self-safe, nul ekstra LLM-load.
# ---------------------------------------------------------------------------
_llm_stats: dict[str, dict] = {}   # daemon → {"calls": int, "hits": int}
_llm_lock = threading.Lock()


def _note_call(daemon_name: str, hit: bool) -> None:
    """Registrér ét daemon_llm-kald + om det ramte cachen → central_timeseries. Self-safe."""
    try:
        name = (str(daemon_name or "").strip() or "ukendt")
        with _llm_lock:
            st = _llm_stats.setdefault(name, {"calls": 0, "hits": 0})
            st["calls"] += 1
            if hit:
                st["hits"] += 1
            calls, hits = st["calls"], st["hits"]
        rate = round(hits / calls, 3) if calls else 0.0
        try:
            from core.services import central_timeseries as ts
            ts.record("daemon_llm", name, value=rate,
                      meta={"calls": calls, "hits": hits, "hit_rate": rate})
        except Exception:
            pass
        # SAMLET EGRESS: kun cache-MISS er et ægte udgående kald (hits/form-genbrug
        # forlader ikke maskinen). Rapportér daemon-lanen til det unified egress-billede
        # så 'styr på ALLE kald' faktisk holder (før: kun record_cost var wired). Shadow,
        # egress-frit. Daemon = altid billig-egnet (intern, ingen bruger venter).
        if not hit:
            try:
                from core.services.central_llm_egress import observe as _egress_observe
                _egress_observe(lane="daemon", provider="", model="",
                                purpose="internal", autonomous=True,
                                source=f"daemon:{name}")
            except Exception:
                pass
    except Exception:
        pass


def daemon_llm_cache_snapshot() -> dict:
    """Read-only: pr. daemon kald + cache-hits + hit-rate. Lav hit-rate + højt kald =
    saliens-cache-kandidat (genudleder uden at ændre sig). Til Mission Control/analyse."""
    try:
        with _llm_lock:
            return {n: {"calls": s["calls"], "hits": s["hits"],
                        "hit_rate": round(s["hits"] / max(s["calls"], 1), 3)}
                    for n, s in sorted(_llm_stats.items(),
                                       key=lambda kv: kv[1]["calls"], reverse=True)}
    except Exception:
        return {}

# ---------------------------------------------------------------------------
# Response cache — Layer A
# ---------------------------------------------------------------------------

_response_cache: dict[str, tuple[str, float]] = {}
# key: SHA256(prompt), value: (response_text, expires_at_timestamp)

_DAEMON_TTL: dict[str, int] = {
    # Fast (2-3 min cadence)
    "somatic": 90,
    "thought_stream": 90,
    # Medium (5-10 min cadence)
    "curiosity": 180,
    "conflict": 180,
    "reflection_cycle": 180,
    "user_model": 180,
    # Slow (30min+ cadence)
    "meta_reflection": 600,
    "irony": 600,
    "aesthetic_taste": 600,
    "development_narrative": 600,
    "existential_wonder": 600,
    "code_aesthetic": 600,
    # No cache
    "session_summary": 0,
}
_DEFAULT_TTL = 120


def _get_cache_ttl(daemon_name: str) -> int:
    """Return TTL in seconds for a daemon. 0 means no caching."""
    return _DAEMON_TTL.get(daemon_name, _DEFAULT_TTL)


def _check_cache(cache_key: str) -> str | None:
    """Return cached response if present and not expired, else None."""
    entry = _response_cache.get(cache_key)
    if entry is None:
        return None
    text, expires_at = entry
    if time.time() > expires_at:
        del _response_cache[cache_key]
        return None
    return text


def _store_cache(cache_key: str, text: str, daemon_name: str) -> None:
    """Store response in cache with daemon-specific TTL."""
    ttl = _get_cache_ttl(daemon_name)
    if ttl <= 0:
        return
    _response_cache[cache_key] = (text, time.time() + ttl)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def daemon_llm_call(
    prompt: str,
    *,
    max_len: int = 200,
    fallback: str = "",
    daemon_name: str = "",
) -> str:
    """Call LLM for daemon output. Tries cache first, then cheap lane (Groq),
    then heartbeat model. Returns stripped text or fallback on failure. Never raises.
    Logs raw output to daemon_output_log when daemon_name is provided.
    """
    return _daemon_llm_call_impl(
        prompt,
        max_len=max_len,
        fallback=fallback,
        daemon_name=daemon_name,
        public_safe=False,
    )


# Kvalitets-lanen faar sin egen tidsramme.
#
# MAALT 2026-09-01: inner_enrichment-lanen har ÉT maal (betalt deepseek-v4-flash)
# og ingen fallback i registret. Fire maalinger med en droem-stor prompt gav
# 10,1 / 14,1 / 16,9 / 17,1 sekunder — mod standardens 30. Der er altsaa kun ~13
# sekunders luft, og drømme-synteseprompten er stoerre end testprompten. Da
# gaten endelig aabnede 31-08 timede netop dette kald ud ("The read operation
# timed out"), lanen faldt tilbage til cheap-lane, og droemmen blev tom.
#
# De 30 sekunder er en UI-orienteret standard anvendt paa et batch-job. Ingen
# venter paa en daemon; det er billigere at vente end at degradere i stilhed.
_QUALITY_LANE_TIMEOUT_SECONDS = 120.0

#: Groft forhold mellem tokens og tegn for dansk/engelsk prosa.
_TEGN_PR_TOKEN = 4


def tegn_for_tokens(tokens: int) -> int:
    """Oversaet et token-budget til den TEGN-graense `max_len` klipper paa.

    `max_len` er tegn — kaldene her goer `text[:max_len]`. To kaldesteder
    sendte deres TOKEN-budget direkte ind, og maalt 25/9-2026 paa CT105:

      * `dream_bias_engine` (400): svaret blev praecis 400 tegn med tre aabne
        klammer og én lukket. Droemmen blev hugget over midt i sin egen JSON,
        hver eneste cyklus, siden 10/5-2026.
      * `user_temperature_engine` (300): virkede — med 33 tegns margen. Én
        saetning mere i `rationale`, og den ville falde samme vej.

    Naar to kaldere begaar samme forveksling, er navnet ikke tydeligt nok.
    Denne funktion er stedet hvor enheden skifter, saa ingen skal huske det.
    """
    return max(1, int(tokens)) * _TEGN_PR_TOKEN


def quality_daemon_llm_call(
    prompt: str,
    *,
    max_len: int = 200,
    fallback: str = "",
    daemon_name: str = "",
) -> str:
    """Call path for QUALITY-CRITICAL daemons (self-review, decision-review,
    inner reflection). Routes through the inner_enrichment lane — currently
    deepseek-v4-flash — instead of the shared cheap-lane balancer.

    Use for daemons whose output drives Jarvis' adherence and self-monitoring.
    Self-review is his conscience; the model should be smart enough to hold
    him accountable. The cost difference vs cheap-lane is negligible on a
    daemon's traffic profile (~$1-2/month at most).

    Falls back to the standard cheap-lane balancer if the quality lane is
    unavailable, so this never breaks daemon execution.
    """
    # Layer A: response cache (same as standard daemon_llm_call)
    cache_key = ""
    if daemon_name and _get_cache_ttl(daemon_name) > 0:
        cache_key = hashlib.sha256(prompt.encode()).hexdigest()
        cached = _check_cache(cache_key)
        if cached is not None:
            try:
                from core.runtime.db import daemon_output_log_insert
                daemon_output_log_insert(
                    daemon_name=daemon_name,
                    raw_llm_output=cached[:2000],
                    parsed_result=cached[:500],
                    success=True,
                    provider="cache",
                )
            except Exception:
                pass
            return cached

    # Try inner_enrichment lane (deepseek-v4-flash by default)
    try:
        from core.runtime.provider_router import resolve_provider_router_target
        from core.services.cheap_provider_runtime import (
            _execute_openai_compatible_chat,
            _OPENAI_COMPATIBLE_PROVIDERS,
        )
        target = resolve_provider_router_target(lane="inner_enrichment")
        provider = str(target.get("provider") or "").strip()
        model = str(target.get("model") or "").strip()
        auth_profile = str(target.get("auth_profile") or "").strip()
        base_url = str(target.get("base_url") or "").strip()
        if (
            target.get("active")
            and target.get("credentials_ready")
            and provider in _OPENAI_COMPATIBLE_PROVIDERS
            and model
        ):
            result = _execute_openai_compatible_chat(
                provider=provider, model=model,
                auth_profile=auth_profile or "default",
                base_url=base_url,
                message=prompt,
                timeout=_QUALITY_LANE_TIMEOUT_SECONDS,
            )
            text = str(result.get("text") or "").strip()
            if text:
                if cache_key and _get_cache_ttl(daemon_name) > 0:
                    _store_cache(cache_key, text, daemon_name)
                # WS2 (13. jul): quality-lanen (inner_enrichment = deepseek-v4-flash)
                # forlader maskinen men skrev FØR kun et separat egress-observe og INGEN
                # costs-række → regnskabs-hul. Route gennem record_cost: det skriver
                # costs-rækken OG egress-observer internt (samme lane). Det tidligere
                # separate _egress_observe er derfor fjernet (ellers dobbelt-tælling).
                # _execute_openai_compatible_chat returnerer allerede opsummerede
                # output_tokens (= usage.completion_tokens, som for DeepSeek INKLUDERER
                # reasoning-tokens) — vi lægger derfor ikke reasoning oveni igen.
                if not bool(result.get("cost_recorded")):
                    try:
                        from core.costing.ledger import record_cost
                        # Attribution: samme hul som daemon-lanen havde (målt
                        # 7/12-2026: 5.625 af 5.699 kald havde tomt run_id,
                        # $1,38 af lanens $1,40). Tom streng når kaldet sker i
                        # en tråd uden kørselskontekst — det er ærlig tomhed,
                        # ikke et opdigtet id.
                        from core.services.run_autonomy_context import current_run_id
                        record_cost(
                            lane="inner_enrichment", provider=provider, model=model,
                            input_tokens=int(result.get("input_tokens") or 0),
                            output_tokens=int(result.get("output_tokens") or 0),
                            cost_usd=float(result.get("cost_usd") or 0.0),
                            cache_hit_tokens=int(result.get("cache_hit_tokens") or 0),
                            cache_miss_tokens=int(result.get("cache_miss_tokens") or 0),
                            reasoning_tokens=int(result.get("reasoning_tokens") or 0),
                            run_id=str(current_run_id() or ""),
                        )
                    except Exception:
                        pass
                try:
                    from core.runtime.db import daemon_output_log_insert
                    daemon_output_log_insert(
                        daemon_name=daemon_name,
                        raw_llm_output=text[:2000],
                        parsed_result=text[:500],
                        success=True,
                        provider=f"{provider}/{model}",
                    )
                except Exception:
                    pass
                return text[:max_len] if max_len else text
    except Exception as exc:
        # Synlig nedgradering: docstringen lover en model der er skarp nok til
        # at holde Jarvis ansvarlig. Falder vi til cheap-lane, forsvinder den
        # garanti — og foer 01-09 skete det lydloest. Nu navngives daemonen.
        logger.warning(
            "quality_daemon_llm_call: inner_enrichment-lanen fejlede for %s (%s) "
            "— NEDGRADERER til cheap-lane",
            daemon_name or "(ukendt daemon)", exc,
        )

    # Fallback to standard cheap-lane (never break the daemon)
    return daemon_llm_call(
        prompt, max_len=max_len, fallback=fallback, daemon_name=daemon_name,
    )


def daemon_public_safe_llm_call(
    prompt: str,
    *,
    max_len: int = 200,
    fallback: str = "",
    daemon_name: str = "",
) -> str:
    """Call path reserved for PUBLIC-SAFE prompts.

    Prefers the OllamaFreeAPI-backed public-safe provider pool and falls back to
    local Ollama. This must only be used for stateless prompts without private
    user or self-context.
    """
    return _daemon_llm_call_impl(
        prompt,
        max_len=max_len,
        fallback=fallback,
        daemon_name=daemon_name,
        public_safe=True,
    )


def _gratis_balancer_foerst() -> bool:
    """Live kill switch for public-safe-daemons. Fejler ALDRIG.

    True  = brug den almindelige cheap-lane-balancer (ny adfærd).
    False = brug Ollama-ruten som før (kill switch aktiv).

    Tvivl falder mod GRATIS: falder vi mod betalt, er kill switchen
    meningsløs — så ville en fejl i flag-læsningen koste penge i stedet
    for at spare dem. Se ``core/services/daemon_lane_switch.py``.
    """
    try:
        from core.services.daemon_lane_switch import public_safe_free_first
        return bool(public_safe_free_first())
    except Exception:  # switch-modulet utilgængeligt => fald mod GRATIS; falder vi mod betalt, er switchen meningsløs
        return True


def _estimer_tokens(text: str) -> int:
    """Grov token-estimat når provideren ikke returnerer et tal.

    Uden dette ville balancer-kald skrive ``input_tokens=0``, og så kunne
    ``record_cost`` ikke prissætte rækken — regnskabet ville se tomt ud
    selvom det blev skrevet. Bedre et estimat end et nul.
    """
    try:
        from core.services.cheap_provider_runtime_adapters import _estimate_tokens

        return int(_estimate_tokens(text) or 0)
    except Exception:  # adapteren utilgængelig => groft tegnestimat; bedre end nul, som ikke kan prissættes
        return max(1, len(str(text or "")) // 4)


def _daemon_llm_call_impl(
    prompt: str,
    *,
    max_len: int,
    fallback: str,
    daemon_name: str,
    public_safe: bool,
) -> str:
    # --- Layer A: check response cache ---
    cache_key = ""
    if daemon_name and _get_cache_ttl(daemon_name) > 0:
        cache_key = hashlib.sha256(prompt.encode()).hexdigest()
        cached = _check_cache(cache_key)
        if cached is not None:
            # Log cache hit for observability
            if daemon_name:
                try:
                    from core.runtime.db import daemon_output_log_insert

                    daemon_output_log_insert(
                        daemon_name=daemon_name,
                        raw_llm_output=cached[:2000],
                        parsed_result=cached[:500],
                        success=True,
                        provider="cache",
                    )
                except Exception:
                    pass
            _note_call(daemon_name, hit=True)
            return cached

    # Central FORM-ÆNDRINGS-DOMMER (§6.1c, Bjørn 3. jul): kald kun modellen når prompten ændrer
    # FORM. Eksakt-cachen missede pga. volatil kontekst (tid/tal); form-nøglen ignorerer det.
    # shadow måler gentagelses-raten, on genbruger. Self-safe → tvivl = kald som før. Respekterer
    # ttl=0 (daemons der bevidst fravalgte cache, fx session_summary).
    if _get_cache_ttl(daemon_name) > 0:
        try:
            from core.services import central_form_judge as _cfj
            _fj = _cfj.judge(daemon_name or "daemon", prompt)
            if _fj.get("reuse") and _fj.get("held") is not None:
                _note_call(daemon_name, hit=True)   # uændret form = genbrug (som cache-hit)
                return str(_fj["held"])[:max_len]
        except Exception:
            pass

    # Cache-miss (eller ingen cache) → vi kalder LLM'en nu.
    _note_call(daemon_name, hit=False)
    text = ""
    provider = ""
    model = ""
    result: dict = {}

    # 1. Try primary execution path
    try:
        if public_safe:
            # ── KILL SWITCH (30/10-2026) ──────────────────────────────────
            # public-safe-puljen indeholder KUN ollama ``:cloud`` — betalte
            # cloud-modeller bag en localhost-gateway. Målt 30/10: 23,5 % af
            # alle daemon-kald ramte betalt, og experiential_memory alene
            # stod for 2.063 af dem på 7 dage (~295/dag) til at score minder.
            #
            # Er gratis-flaget slået til (default), sendes daemons på den
            # almindelige cheap-lane-balancer — samme vej som thought_stream
            # bruger, hvor kun 4 % af kaldene rammer betalt.
            #
            # Kill switch: flip ``daemon_public_safe_free_first`` til false i
            # runtime.json (eller JARVIS_PUBLIC_SAFE_FREE_FIRST=0). Så går
            # hvert nyt kald tilbage hertil — uden genstart.
            if _gratis_balancer_foerst():
                from core.services.cheap_lane_balancer import call_balanced

                result = call_balanced(prompt=prompt, daemon_name=daemon_name)
            else:
                from core.services.cheap_provider_runtime import (
                    execute_public_safe_cheap_lane,
                )

                result = execute_public_safe_cheap_lane(message=prompt)
        else:
            # Cheap-lane balancer: spread daemon traffic across all
            # eligible (provider, model) slots via weighted random.
            # Falls back to task_kind="background" if disabled.
            from core.runtime.settings import load_settings as _ls

            if getattr(_ls(), "daemon_balancer_enabled", True):
                from core.services.cheap_lane_balancer import call_balanced

                result = call_balanced(prompt=prompt, daemon_name=daemon_name)
            else:
                from core.services.non_visible_lane_execution import (
                    execute_cheap_lane,
                )

                # Daemons are inner-layer noise — relevance scoring, mood
                # introspection, dream distillation, etc. They run on every
                # heartbeat tick. Send them through the public-proxy tier
                # so they don't drain Groq/NVIDIA/Gemini quotas that the
                # visible lane and council deliberation actually need.
                result = execute_cheap_lane(
                    message=prompt, task_kind="background",
                )
        text = str(result.get("text") or "").strip()
        provider = str(
            result.get("provider") or ("public-safe" if public_safe else "cheap")
        )
        model = str(result.get("model") or "").strip()
    except Exception:  # primaer lane fejlede => text forbliver tom, og heartbeat-fallbacken tager over nedenfor
        pass

    # 2. Fallback to heartbeat model (Ollama / configured provider)
    if not text:
        try:
            from core.services.heartbeat_runtime import (
                _execute_heartbeat_model,
                _select_heartbeat_target,
                load_heartbeat_policy,
            )

            policy = load_heartbeat_policy()
            target = _select_heartbeat_target()
            result = _execute_heartbeat_model(
                prompt=prompt,
                target=target,
                policy=policy,
                open_loops=[],
                liveness=None,
            )
            text = str(result.get("text") or "").strip()
            provider = str(target.get("provider") or "heartbeat")
            model = str(target.get("model") or "").strip()
        except Exception:
            pass

    # ── REGNSKAB (30/10-2026) ────────────────────────────────────────────
    # Målt: nul lane='daemon'-rækker i costs. 13.495 daemon-kald på 7 dage
    # var usynlige i hovedbogen — Ollama fakturerede dem, men vi kunne
    # hverken se hvad de kostede eller hvem der kaldte. record_cost beregner
    # selv prisen fra pris-tabellen når cost_usd mangler, så vi behøver ikke
    # kende taksten her. Provider-stier der allerede ejer bogføringen markerer
    # resultatet og må ikke få en ekstra daemon-række.
    if text and not bool(result.get("cost_recorded")):
        try:
            from core.costing.ledger import record_cost
            from core.services.inference_identity import attempt as _ident_attempt
            from core.services.run_autonomy_context import current_run_id

            # MÅLT 7/12-2026: 632 daemon-rækker over en uge havde ALLE tomt
            # run_id, selv om `record_cost` har taget feltet siden 20/8. Det
            # gjorde lanen umulig at henføre til en kørsel — og var grunden
            # til at rækkerne blev læst som dubletter. `current_run_id()`
            # kaster aldrig og giver "" uden for en kørsel.
            #
            # MÅLT 7/12-2026 (fase 3): 3 af 3 daemon-rækker efter genstarten
            # havde også tom attempt_id og producer — denne vej skrev kun
            # run_id og gik dermed uden om identitets-kontrakten. Et
            # daemon-kald får sin EGEN identitet: det er ikke en kørsel og
            # skal ikke have et kunstigt run-id, men det skal kunne spores
            # til den daemon der kaldte. `daemon_name` er navnet der allerede
            # bruges i cache-nøgler og output-log, ikke en etiket jeg påsætter.
            with _ident_attempt(
                str(daemon_name or "").strip() or "daemon",
                "daemon_call",
            ):
                record_cost(
                    lane="daemon",
                    provider=provider or "unknown",
                    model=model,
                    input_tokens=int(result.get("input_tokens") or 0)
                    or _estimer_tokens(prompt),
                    output_tokens=int(result.get("output_tokens") or 0)
                    or _estimer_tokens(text),
                    cost_usd=float(result.get("cost_usd") or 0.0),
                    cache_hit_tokens=int(result.get("cache_hit_tokens") or 0),
                    cache_miss_tokens=int(result.get("cache_miss_tokens") or 0),
                    run_id=str(current_run_id() or ""),
                )
        except Exception:  # regnskab må aldrig vælte et daemon-kald; en manglende række er billigere end et tabt svar
            pass

    # Fail-open synlighed (audit 2026-07-04): når BEGGE LLM-lanes (cheap + heartbeat)
    # kom tomme tilbage returnerer daemonen stille sit fallback. Ved en provider-outage
    # sker det for ALLE internal daemons SAMTIDIG — men uden observe ser Centralen intet
    # korreleret fald. Observe et tørt-signal så drift-monitoren fanger klyngen. Self-safe:
    # observe kaster aldrig og påvirker IKKE fallback-adfærden (final beregnes uændret).
    if not text:
        try:
            from core.services.central_core import central
            central().observe({
                "cluster": "stream",
                "nerve": "daemon_llm_dry",
                "kind": "error",
                "daemon": daemon_name or "daemon",
                "public_safe": bool(public_safe),
            })
        except Exception:
            pass

    # 3. Clean up quotes
    raw_text = text
    if text.startswith('"') and text.endswith('"'):
        text = text[1:-1].strip()

    final = text[:max_len] if text else fallback

    # --- Layer A: store in cache (only successful responses) ---
    if cache_key and text:
        _store_cache(cache_key, final, daemon_name)
    # Central form-dommer: gem resultatet under dets FORM-nøgle, så en uændret form kan genbruges
    # (også i shadow → shadow måler korrekt). Kun daemons der bruger cache (ttl>0).
    if text and _get_cache_ttl(daemon_name) > 0:
        try:
            from core.services import central_form_judge as _cfj
            _cfj.note_result(daemon_name or "daemon", prompt, final)
        except Exception:
            pass

    # 4. Log output for debugging
    if daemon_name:
        try:
            from core.runtime.db import daemon_output_log_insert

            daemon_output_log_insert(
                daemon_name=daemon_name,
                raw_llm_output=raw_text[:2000],
                parsed_result=final[:500],
                success=bool(text),
                provider=provider,
            )
        except Exception:
            pass

    return final


