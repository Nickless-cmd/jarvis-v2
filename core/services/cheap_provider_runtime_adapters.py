from __future__ import annotations

# ── cheap_provider_runtime._adapters ─────────────────────────────────────────
# Provider dispatch + adapter layer, extracted from cheap_provider_runtime.py
# (Boy-Scout split, behavior-preserving). Holds: CheapProviderError, provider
# defaults/catalog, per-provider chat/stream adapters, HTTP helpers, tool-shape
# normalizers, text/cost extractors, token estimation, and the OFA/Arko circuit
# breakers. Selection/routing/quota logic lives in _selection.py. The public
# module `cheap_provider_runtime` re-exports every symbol here for import
# stability (blast-radius 45) and for monkeypatch seams (tests patch
# cheap_provider_runtime._execute_provider_chat / _http_json / httpx etc.).
import json
import logging
import time
from datetime import UTC, datetime
from decimal import Decimal
from urllib import error as urllib_error
from urllib import parse as urllib_parse
from urllib import request as urllib_request
import httpx

# Manglede indtil 27/9-2026: linje ~1530 kaldte allerede logger.debug uden at
# navnet fandtes -> latent NameError hvis checkin-nudgen fejlede. Definérét nu,
# så både den og opencode-oprydningen kan logge i stedet for at sluge.
logger = logging.getLogger(__name__)

from core.auth.profiles import credentials_are_real, get_provider_credentials
from core.services.cheap_provider_reasoning_budget import (
    REASONING_RETRY_BUDGET as _REASONING_RETRY_BUDGET,
    reasoning_exhausted as _reasoning_exhausted,
)
from core.runtime.provider_router import resolve_provider_router_target


def _facade():
    # Resolve the public facade module lazily. Several primitives in this module
    # (provider dispatch, HTTP, credentials, provider-defaults) are monkeypatched
    # by tests via cheap_provider_runtime.<name>. When one adapter function calls
    # another such primitive, it must go through the facade so the patch takes
    # effect — exactly as it did when everything lived in one module.
    import core.services.cheap_provider_runtime as _f
    return _f


_DEFAULT_TIMEOUT_SECONDS = 30
# 30/9-2026: her stod en LOKAL _OPENAI_COMPATIBLE_PROVIDERS med 7 providere
# (inkl. "opencode"). Den blev overskrevet få linjer nedenfor af re-eksporten
# fra kataloget — men `grep opencode` fandt den og fik det til at se ud som om
# opencode stadig var i sættet. Det snød fase4-testen til at måle ingenting.
# Sættet kommer nu fra ÉT sted: kataloget (cheap_provider_catalogue).

# Codex uses a distinct responses-based protocol via chatgpt.com/backend-api.
# NOT OpenAI-compatible — separate dispatch path.
_OPENAI_CODEX_PROVIDER = "openai-codex"

# Kataloget er flyttet til core/services/cheap_provider_catalogue.py
# (Boy-Scout 7/9-2026, filen var 2.051 linjer og kataloget de 628).
# Re-eksporteret her — kaldere og tests importerer det fra dette modul.
from core.services.cheap_provider_catalogue import (  # noqa: E402,F401
    CHEAP_PROVIDER_DEFAULTS,
    _OPENAI_COMPATIBLE_PROVIDERS,
)

# Re-eksport fra den udskilte breaker-modul (bagudkompatibilitet).
from core.services.cheap_provider_breaker_adapters import (  # noqa: E402,F401
    _ARKO_CB_OPEN_DURATION_S,
    _ARKO_CB_THRESHOLD,
    _ARKO_PROVIDER_ID,
    _OFA_CB_OPEN_DURATION_S,
    _OFA_CB_THRESHOLD,
    _OFA_PROVIDER_ID,
    _arko_circuit_open,
    _arko_circuit_record_failure,
    _arko_circuit_record_success,
    _ofa_circuit_open,
    _ofa_circuit_record_failure,
    _ofa_circuit_record_success,
)


class CheapProviderError(RuntimeError):
    def __init__(
        self,
        *,
        provider: str,
        code: str,
        message: str,
        retry_after_seconds: int = 0,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.provider = provider
        self.code = code
        self.message = message
        self.retry_after_seconds = int(max(0, retry_after_seconds))
        self.status_code = status_code


def supported_cheap_providers() -> list[dict[str, object]]:
    return [
        {"provider": provider, **metadata}
        for provider, metadata in sorted(
            CHEAP_PROVIDER_DEFAULTS.items(),
            key=lambda item: int(item[1].get("priority") or 9999),
        )
    ]


def provider_runtime_defaults(provider: str) -> dict[str, object]:
    return dict(CHEAP_PROVIDER_DEFAULTS.get(str(provider or "").strip(), {}))


def provider_cost_class(provider: str) -> str:
    """'free' (default) eller 'paid'. Betalte providers (copilot-premium) må KUN
    vælges når en task eksplicit tillader det (task.allow_paid) — 'rigtige opgaver'."""
    return str((CHEAP_PROVIDER_DEFAULTS.get(str(provider or "").strip()) or {})
               .get("cost_class") or "free")


def is_routable_provider(provider: str) -> bool:
    """False = provideren må IKKE vælges i normal routing (kun evt. som nød-bund).
    Bruges til at holde betalte providers (deepseek) ude af den gratis cheap-pool.
    Default True — kun eksplicit routable=False udelukker."""
    cfg = CHEAP_PROVIDER_DEFAULTS.get(str(provider or "").strip())
    return bool((cfg or {}).get("routable", True))


# Delte ejer-nøgler i runtime.json er flyttet til
# core/services/cheap_provider_runtime_keys.py (Boy-Scout 7/9-2026, filen var
# 2.021 linjer). Re-eksporteret her for eksisterende kaldere og tests.
from core.services.cheap_provider_runtime_keys import (  # noqa: E402
    has_runtime_owner_key,
    runtime_owner_key,
)


def _huggingface_runtime_token() -> str:
    """Bagudkompatibel indpakning. Se `cheap_provider_runtime_keys`."""
    return runtime_owner_key("huggingface")


def provider_auth_ready(*, provider: str, auth_profile: str) -> bool:
    normalized_provider = str(provider or "").strip()
    # Tom profil → "default" (16.jul): candidate-byggeren giver auth_profile='' for providere
    # der ikke er i provider-router-registret (kun i CHEAP_PROVIDER_DEFAULTS static_models,
    # jf. Phase D). _require_credentials normaliserer ALLEREDE ''→'default' ved dispatch, så
    # readiness SKAL gøre det samme — ellers markeres en fungerende provider (nøgle under
    # 'default') som ikke-klar og vælges aldrig. Ingen default-nøgle → get_provider_credentials
    # returnerer None → stadig False. Rent additivt.
    profile = (str(auth_profile or "").strip()) or "default"
    if normalized_provider not in CHEAP_PROVIDER_DEFAULTS:
        return False
    if normalized_provider == "ollamafreeapi":
        return True
    # auth_kind=none (fx OVHcloud anon): ingen nøgle nødvendig — altid "ready".
    if str((CHEAP_PROVIDER_DEFAULTS.get(normalized_provider) or {}).get("auth_kind")) == "none":
        return True
    if normalized_provider == "arko":
        # Arko's credentials live in runtime.json, not in auth profiles.
        from core.runtime.arko_provider import is_configured as arko_is_configured
        return arko_is_configured()
    # Delt ejer-nøgle i runtime.json (HuggingFace, xkiro) — findes den → ready.
    # Ellers fald igennem til det generiske store-tjek nedenfor, så en
    # profil-nøgle stadig virker.
    if has_runtime_owner_key(normalized_provider):
        return True
    if normalized_provider == _OPENAI_CODEX_PROVIDER:
        # Codex uses OAuth tokens imported from ~/.codex/auth.json.
        # Check that the auth profile exists and has usable credentials.
        from core.auth.openai_oauth import get_openai_bearer_token
        try:
            # allow_refresh=False: readiness er en LOKAL kontrol. Uden den
            # lavede et udløbet token et HTTP-refresh her, og den vej blev
            # kaldt fra prompt-samlingen (målt 7/12-2026 via stak-trace:
            # _build_active_capabilities → cheap_lane_execution_truth →
            # select_cheap_lane_target → auth_snapshot → provider_auth_ready).
            token = get_openai_bearer_token(
                profile=profile, auto_reimport=False, allow_refresh=False
            )
            return bool(token)
        except Exception:
            return False
    if normalized_provider in {"copilot-free", "copilot-premium"}:
        from core.auth.copilot_session import resolve_copilot_profile
        from core.auth.profiles import get_provider_state

        copilot_profile = resolve_copilot_profile(profile)
        return get_provider_state(
            profile=copilot_profile, provider="github-copilot"
        ) is not None
    credentials = get_provider_credentials(profile=profile, provider=normalized_provider)
    if not credentials:
        return False
    if normalized_provider == "cloudflare":
        return bool(
            str(credentials.get("api_key") or "").strip()
            and str(credentials.get("account_id") or "").strip()
        )
    return credentials_are_real(credentials)


def list_provider_models(
    *,
    provider: str,
    auth_profile: str = "",
    base_url: str = "",
) -> dict[str, object]:
    normalized_provider = str(provider or "").strip()
    defaults = _facade().provider_runtime_defaults(normalized_provider)
    profile = str(auth_profile or "").strip()
    root = str(base_url or defaults.get("base_url") or "").strip()
    if not normalized_provider:
        return _listing_surface(
            provider="",
            auth_profile=profile,
            status="missing-provider",
            source="missing-provider",
            models=[],
        )
    if normalized_provider not in CHEAP_PROVIDER_DEFAULTS:
        return _listing_surface(
            provider=normalized_provider,
            auth_profile=profile,
            status="unsupported-provider",
            source="unsupported-provider",
            models=[],
        )
    if not provider_auth_ready(provider=normalized_provider, auth_profile=profile):
        return _listing_surface(
            provider=normalized_provider,
            auth_profile=profile,
            status="auth-not-ready",
            source="provider-live",
            models=[],
            base_url=root,
        )
    try:
        if normalized_provider in _OPENAI_COMPATIBLE_PROVIDERS:
            models = _list_openai_compatible_models(
                provider=normalized_provider,
                auth_profile=profile,
                base_url=root,
            )
        elif normalized_provider == "ollamafreeapi":
            models = _list_ollamafreeapi_models()
        elif normalized_provider == "gemini":
            models = _list_gemini_models(auth_profile=profile, base_url=root)
        elif normalized_provider == "cloudflare":
            models = _list_cloudflare_models(auth_profile=profile, base_url=root)
        elif normalized_provider == _OPENAI_CODEX_PROVIDER:
            from core.services.cheap_provider_runtime_streaming import (
                _list_openai_codex_models,
            )
            models = _list_openai_codex_models()
        else:
            models = []
    except CheapProviderError as exc:
        return _listing_surface(
            provider=normalized_provider,
            auth_profile=profile,
            status=exc.code,
            source="provider-live",
            models=[],
            base_url=root,
        )
    return _listing_surface(
        provider=normalized_provider,
        auth_profile=profile,
        status="ready" if models else "unavailable",
        source="provider-live",
        models=models,
        base_url=root,
    )


def _flatten_messages_to_text(messages: list[dict] | None) -> str:
    """Collapse a chat-message list to a single prompt string.

    Used when a tool-carrying caller (which builds a ``messages`` transcript)
    lands on a text-only provider adapter. Self-safe: returns "" on junk.
    """
    if not messages:
        return ""
    parts: list[str] = []
    for m in messages:
        if not isinstance(m, dict):
            continue
        role = str(m.get("role") or "")
        content = m.get("content")
        if content is None:
            continue
        text = str(content).strip()
        if not text:
            continue
        parts.append(f"[{role}] {text}" if role else text)
    return "\n\n".join(parts)


def _resolve_egress_proxy(*, provider: str, auth_profile: str) -> str | None:
    """Task 8b: resolve the egress proxy URL for a (provider, auth_profile) slot.

    Gated behind the ``cheap_pool_multiprofile_enabled`` flag: flag OFF -> always
    None (no proxy, unchanged home-IP behavior). Flag ON -> map the slot's egress
    to its proxy; the leak guard inside ``_resolve_proxy`` raises if a non-home
    egress has no configured endpoint (never silently uses the home IP).

    Symbols are resolved through the selection module at call time so tests that
    monkeypatch ``_flag_multiprofile`` / ``_resolve_proxy`` there take effect.
    """
    from core.services import cheap_provider_runtime_selection as _sel
    if not _sel._flag_multiprofile():
        return None
    from core.services.egress_routing import resolve_egress
    egress = resolve_egress(provider, auth_profile)
    return _sel._resolve_proxy(egress)


def _execute_provider_chat(**kwargs) -> dict[str, object]:
    """Alle udbyder-chatkald passerer her; kropslaget (somatic) måler dem.

    Se ``somatic_daemon.track_request``: uden målingen stod kropslaget konstant
    "steady", fordi ingen producent fodrede latens/aktive-kald-tællerne.
    """
    from core.services.somatic_daemon import track_request
    with track_request():
        return _execute_provider_chat_dispatch(**kwargs)


def _execute_provider_chat_dispatch(
    *,
    provider: str,
    model: str,
    auth_profile: str,
    base_url: str,
    message: str | None = None,
    messages: list[dict] | None = None,
    tools: list[dict] | None = None,
    timeout: float | None = None,
) -> dict[str, object]:
    """Dispatch a single chat turn to the right provider adapter.

    Axis 3 (agent-freedom): ``tools`` + ``messages`` are optional. Only the
    OpenAI-compatible adapters honour tool calling; every other provider
    silently ignores ``tools`` and falls back to plain text (so passing a
    tools array is always safe — a non-tool provider degrades to text-only,
    exactly as before). ``messages`` lets a caller carry a running
    tool-call transcript; when omitted the legacy single-``message`` path
    is preserved untouched for backward compatibility.
    """
    # Dispatch targets are resolved through the public facade so tests that
    # monkeypatch cheap_provider_runtime._execute_*_chat still take effect
    # (they patch the facade attribute; the original single-module code saw
    # the patch naturally). The Codex adapter additionally lives in the
    # streaming submodule and is only reachable via the facade re-export.
    _f = _facade()
    if provider in _OPENAI_COMPATIBLE_PROVIDERS:
        return _with_quota_observation(provider, auth_profile, _f._execute_openai_compatible_chat(
            provider=provider,
            model=model,
            auth_profile=auth_profile,
            base_url=base_url,
            message=message,
            messages=messages,
            tools=tools,
            **({"timeout": timeout} if timeout else {}),
        ))
    # Text-only adapters below don't accept messages/tools. Coerce a running
    # transcript down to a single string so a tool-carrying caller still
    # degrades gracefully (text-only) instead of crashing on message=None.
    if message is None:
        message = _flatten_messages_to_text(messages)
    if provider == "gemini":
        return _with_quota_observation(provider, auth_profile, _f._execute_gemini_chat(
            model=model,
            auth_profile=auth_profile,
            base_url=base_url,
            message=message,
        ))
    if provider == "cloudflare":
        return _with_quota_observation(provider, auth_profile, _f._execute_cloudflare_chat(
            model=model,
            auth_profile=auth_profile,
            base_url=base_url,
            message=message,
        ))
    if provider == "ollamafreeapi":
        return _with_quota_observation(provider, auth_profile, _f._execute_ollamafreeapi_chat(
            model=model,
            message=message,
        ))
    if provider in ("ollama", "ollama-a2"):
        # ollama-a2 = account2's separate ollama-cloud-konto på 10.0.0.45; samme
        # native /api/chat-sti, men base_url + provider-label kommer fra slot'et.
        # `messages`/`tools` sendes med: Ollamas /api/chat kan værktøjer, og
        # grenen her fladede tidligere transkriptet til én streng FØR kaldet,
        # så et rutine-run mistede sit skema og sit værktøjsresultat.
        return _with_quota_observation(provider, auth_profile, _f._execute_local_ollama_chat(
            model=model,
            base_url=base_url,
            message=message,
            provider=provider,
            messages=messages,
            tools=tools,
        ))
    if provider == "arko":
        return _with_quota_observation(
            provider, auth_profile, _f._execute_arko_chat(message=message)
        )
    if provider == "opencode":
        # Går gennem klientens lokale server, ikke zen direkte — se
        # _execute_opencode_chat. Tekst-only: serverens REST-API tager ikke
        # lanens tools-array, så et tool-kaldende kald degraderer til tekst
        # ligesom de øvrige ikke-OpenAI-adaptere (beskeden er allerede foldet
        # til én streng ovenfor).
        return _with_quota_observation(provider, auth_profile, _f._execute_opencode_chat(
            model=model,
            base_url=base_url,
            message=message,
        ))
    if provider == _OPENAI_CODEX_PROVIDER:
        return _with_quota_observation(provider, auth_profile, _f._execute_openai_codex_chat(
            model=model,
            auth_profile=auth_profile,
            base_url=base_url,
            message=message,
        ))
    raise CheapProviderError(
        provider=provider,
        code="unsupported-provider",
        message=f"cheap provider not supported: {provider}",
    )


def _with_quota_observation(
    provider: str,
    auth_profile: str,
    result: dict[str, object],
) -> dict[str, object]:
    """Persist only explicitly normalized quota data returned by an adapter.

    INGEN ADAPTER SAETTER NOEGLEN (maalt 25/9-2026).

    Denne wrapper pakkes om syv adaptere og koerer altsaa ved hvert cheap-kald.
    Den laeser `result["quota_observation"]` — og en AST-gennemgang af hele
    repoet finder ét eneste sted hvor noeglen SKRIVES:
    `tests/test_cheap_provider_runtime_adapters.py:16`, som fabrikerer sit eget
    input. Testen er groen fordi den maaler sit eget opspil; i drift returnerer
    wrapperen uaendret hver gang, og `cheap_lane_quota_observations` har nul
    raekker.

    At lukke hullet kraever at hver adapter udtraekker kvote-data fra sin
    udbyders svar (rate-limit-headere o.l.) og normaliserer dem hertil — rigtigt
    arbejde pr. udbyder, ikke en tilkobling. Registreret som `orphaned` i
    `liveness_registry` indtil da, saa bordet ikke taelles som «venter paa data».
    """
    observation = result.get("quota_observation")
    if not isinstance(observation, dict):
        return result
    try:
        from core.services.cheap_lane_quotas import observe_provider_quota

        observe_provider_quota(
            provider=provider,
            auth_profile=auth_profile or "default",
            observation=observation,
        )
    except (TypeError, ValueError):
        # A malformed optional observation must not turn a valid model response
        # into a provider failure. It remains visible in the raw result for diagnosis.
        pass
    return result


def _execute_openai_compatible_chat(
    *,
    provider: str,
    model: str,
    auth_profile: str,
    base_url: str,
    message: str | None = None,
    messages: list[dict] | None = None,
    tools: list[dict] | None = None,
    temperature: float | None = None,
    top_p: float | None = None,
    extra_body: dict | None = None,
    timeout: float | None = None,
) -> dict[str, object]:
    # Resolve monkeypatchable primitives through the facade (see _facade()).
    _f = _facade()
    credentials = _f._require_credentials(profile=auth_profile, provider=provider)
    root = str(base_url or _f.provider_runtime_defaults(provider).get("base_url") or "").rstrip("/")
    # Uløste base_url-skabeloner udfyldes fra credential'en (19. aug 2026). Cloudflares
    # default bærer "{account_id}", og meningen var at provider_router.json på containeren
    # skulle overskrive den. Routeren HAVDE den rigtige URL, men slot-byggeren læste den
    # statiske default — så kaldet gik til .../accounts/%7Baccount_id%7D/... og serveren
    # svarede "Could not route to". Vi står med credential'en her og har account_id lige
    # ved hånden; at udfylde den her kan ikke drifte fra hvad der står i routeren.
    if "{account_id}" in root:
        _acct = str(credentials.get("account_id") or "").strip()
        if _acct:
            root = root.replace("{account_id}", _acct)
    _api_key = str(credentials.get('api_key') or '').strip()
    headers: dict[str, str] = {}
    if _api_key:  # auth_kind=none (OVHcloud anon) → ingen Authorization-header
        headers["Authorization"] = f"Bearer {_api_key}"
    # Provider-specifikke ekstra-headers (fx Copilot kræver Editor-Version +
    # Copilot-Integration-Id for at api.githubcopilot.com accepterer kaldet).
    _extra_h = (CHEAP_PROVIDER_DEFAULTS.get(provider) or {}).get("extra_headers")
    if isinstance(_extra_h, dict):
        headers.update({str(k): str(v) for k, v in _extra_h.items()})
    if messages is None:
        if message is None:
            raise ValueError("Either 'messages' or 'message' must be provided")
        messages = [{"role": "user", "content": message}]
    payload: dict[str, object] = {
        "model": model,
        "messages": messages,
        "stream": False,
        # Without an explicit max_tokens, OpenCode/MiniMax defaults to ~512
        # which truncates Jarvis mid-sentence (observed cutoff at "**Capability"
        # after exactly 549 output tokens). 4096 is generous enough for any
        # single visible reply without burning the free quota.
        "max_tokens": 4096,
    }
    # Send-grænse-normalisering: deepseek-chat/reasoner-aliaserne udfases 2026-07-24.
    # Enhver upstream-sti der stadig vælger dem (fx classification-default =
    # static_models[0]) omskrives transparent til v4-flash + tilsvarende thinking-param,
    # så adfærden bevares (chat=non-thinking, reasoner=thinking) uden det døende alias.
    # Ligger FØR extra_body-merge, så en eksplicit caller-thinking vinder over dette.
    if provider == "deepseek" and model in ("deepseek-chat", "deepseek-reasoner"):
        payload["thinking"] = (
            {"type": "disabled"} if model == "deepseek-chat" else {"type": "enabled"}
        )
        model = "deepseek-v4-flash"          # reassign så cost-logging labeler ærligt
        payload["model"] = model
    # Lag 10 Phase 1 (2026-05-12): caller may pass modulated values.
    # When None, omit from payload so server-side defaults apply (cheap-lane
    # callers don't pass them; only visible-lane wrappers do).
    if temperature is not None:
        payload["temperature"] = float(temperature)
    if top_p is not None:
        payload["top_p"] = float(top_p)
    if tools:
        payload["tools"] = _normalize_tools_for_openai_chat(tools)
    if extra_body:
        payload.update(extra_body)
    # GPT-5/o-series (reasoning) afviser 'max_tokens' → brug 'max_completion_tokens'.
    _mname = str(model).split("/")[-1]
    if any(_mname.startswith(p) for p in ("gpt-5", "o1", "o3", "o4")) and "max_tokens" in payload:
        payload["max_completion_tokens"] = payload.pop("max_tokens")
    # Task 8b: account2 egress-proxy. Gated behind the multiprofile flag — when
    # OFF, proxy stays None (unchanged, home-IP behavior). When ON, a non-default
    # profile is routed through its egress proxy; _resolve_proxy hard-raises on a
    # missing endpoint rather than leaking account2 over the home IP.
    # v6bind (2026-07-23): when the flag is on and this slot is eligible (account2
    # profile + provider on the allowlist, e.g. groq), bind the connection to a
    # native-IPv6 source address in our HE /64 INSTEAD of the he6 proxy hop. When
    # None (default), the existing multiprofile proxy path is byte-identical.
    from core.services.egress_routing import (
        resolve_v6bind_source as _rv6,
        resolve_nat64 as _rn64,
        nat64_synthesize as _n64syn,
    )
    _v6src = _rv6(provider, auth_profile)
    # NAT64 (2026-07-23): account2 IPv4-only providers can egress over native IPv6
    # to a DNS64-synthesised address (nat64.net translates to the provider's IPv4)
    # instead of the VPN proxy. Only when the flag is on + provider allowlisted; and
    # ONLY the synthetic v6 is ever used (never the real A record) so account2 can't
    # leak over the home IP. If synthesis fails → _nat64_url stays None → the VPN
    # proxy path below still runs (leak-safe fallback).
    _nat64_url: str | None = None
    _nat64_host: str | None = None
    if not _v6src and _rn64(provider, auth_profile):
        from urllib.parse import urlsplit, urlunsplit
        _p = urlsplit(f"{root}/chat/completions")
        _synth = _n64syn(_p.hostname or "")
        if _synth:
            _nl = f"[{_synth}]" + (f":{_p.port}" if _p.port else "")
            _nat64_url = urlunsplit((_p.scheme, _nl, _p.path, _p.query, _p.fragment))
            _nat64_host = _p.hostname
    proxy = None if (_v6src or _nat64_url) else _resolve_egress_proxy(provider=provider, auth_profile=auth_profile)
    _proxy_kw = {"proxy": proxy} if proxy else {}
    from core.services.visible_model_fence_seam import assert_request_allowed
    assert_request_allowed()
    if _nat64_url:
        data, _headers = _f._http_json_httpx(
            _nat64_url,
            timeout=timeout,
            payload=payload,
            headers=headers,
            provider=provider,
            nat64_sni=_nat64_host,
        )
    elif _v6src:
        # v6bind (any allowlisted account2 provider): route through httpx — it's the
        # only path that supports local_address source-binding — regardless of the
        # provider's usual urllib/httpx default. Same URL + payload; only egress changes.
        data, _headers = _f._http_json_httpx(
            f"{root}/chat/completions",
            timeout=timeout,
            payload=payload,
            headers=headers,
            provider=provider,
            source_address=_v6src,
        )
    elif provider == "groq":
        data, _headers = _f._http_json_httpx(
            f"{root}/chat/completions",
            timeout=timeout,
            payload=payload,
            headers=headers,
            provider=provider,
            **_proxy_kw,
        )
    else:
        data, _headers = _f._http_json(
            f"{root}/chat/completions",
            payload=payload,
            headers=headers,
            provider=provider,
            **_proxy_kw,
            **({"timeout": timeout} if timeout else {}),
        )
    _first_choice = (data.get("choices") or [{}])[0] or {}
    first_msg = _first_choice.get("message") or {}
    tool_calls = list(first_msg.get("tool_calls") or [])
    # Fase 4 Task S: deepseek (and other reasoning-capable openai-compat
    # providers) expose the model's reasoning trace on
    # choices[0].message.reasoning_content — plumb it through additively so
    # /v1/agent/step can forward+pair it across tool rounds. Absent on
    # providers that don't support it -> "" (unchanged behavior).
    reasoning_content = str(first_msg.get("reasoning_content") or "")
    # Tool-only responses (no assistant text) are valid when tools are in
    # play — don't raise empty-response in that case.
    if tool_calls:
        try:
            text = _extract_openai_compatible_text(provider=provider, data=data)
        except CheapProviderError:
            text = ""
    else:
        try:
            text = _extract_openai_compatible_text(provider=provider, data=data)
        except CheapProviderError as exc:
            # Budgettet slap op midt i tænkningen (poolside/laguna brugte 17/9-2026
            # ~290 tokens på at tænke før «pong»). Ét nyt forsøg med det største
            # budget — ellers dømmes en rask model død på et for lille budget.
            budget = int(payload.get("max_tokens") or payload.get("max_completion_tokens") or 0)
            if exc.code != "reasoning-exhausted" or budget >= _REASONING_RETRY_BUDGET:
                raise
            return _execute_openai_compatible_chat(
                provider=provider, model=model, auth_profile=auth_profile, base_url=base_url,
                messages=messages, tools=tools, temperature=temperature, top_p=top_p,
                extra_body={**(extra_body or {}), "max_tokens": _REASONING_RETRY_BUDGET},
                timeout=timeout,
            )
    usage = data.get("usage") or {}
    prompt_estimate = sum(len(str(m.get("content", ""))) for m in messages) // 4
    # Deepseek (and a few other openai-compat providers) report cache hit/miss
    # split inside usage. Plumb through so cost calc and observability can
    # distinguish — Deepseek charges ~50x less for cache hits ($0.0028/M vs
    # $0.14/M on v4-flash). If absent, downstream pricing falls back to
    # treating all input as cache miss.
    cache_hit = int(usage.get("prompt_cache_hit_tokens") or 0)
    cache_miss = int(usage.get("prompt_cache_miss_tokens") or 0)
    enriched_usage = dict(usage)
    if provider == "deepseek":
        enriched_usage.setdefault("prompt_cache_hit_tokens", cache_hit)
        enriched_usage.setdefault("prompt_cache_miss_tokens", cache_miss)
        enriched_usage.setdefault("model", model)
    return {
        "text": text,
        "tool_calls": tool_calls,
        "reasoning_content": reasoning_content,
        "input_tokens": int(
            usage.get("prompt_tokens")
            or usage.get("input_tokens")
            or prompt_estimate
        ),
        "output_tokens": int(
            usage.get("completion_tokens")
            or usage.get("output_tokens")
            or _estimate_tokens(text)
        ),
        "cache_hit_tokens": cache_hit,
        "cache_miss_tokens": cache_miss,
        "cost_usd": float(_estimate_cheap_cost(provider=provider, usage=enriched_usage)),
        "finish_reason": str(_first_choice.get("finish_reason") or ""),
    }


_OPENCODE_POLL_SECONDS = 1.0
_OPENCODE_DEFAULT_TIMEOUT_SECONDS = 150.0
# Serveren svarer på providerID "opencode" for zen-modeller.
_OPENCODE_SERVER_PROVIDER_ID = "opencode"


def _execute_opencode_chat(
    *,
    model: str,
    base_url: str,
    message: str,
    timeout: float | None = None,
) -> dict[str, object]:
    """Kald OpenCode Zen gennem klientens lokale server.

    HVORFOR ET MELLEMLED (målt 27/9-2026): et direkte POST til
    https://opencode.ai/zen/v1/chat/completions giver 403 FreeTierError —
    «free tier can only be used from within OpenCode». Gaten er hærdet siden
    17/9: dengang virkede header-emulering (x-opencode-session mod en kendt
    session), nu giver selv et FRISK session-id fra klient 1.18.32 403.
    Klienten selv kommer igennem. Derfor står den som mellemled på
    127.0.0.1:4199 og vi taler dens REST-API i stedet for OpenAI-formatet.

    Protokollen er IKKE OpenAI-format og er ASYNKRON:
      POST   /api/session              {model:{id,providerID}} -> {data:{id:ses_…}}
      POST   /api/session/{id}/prompt  {prompt:{text}}        -> kvittering (i kø)
      GET    /api/session/{id}/message                        -> beskeder (poll)
      DELETE /session/{id}                                    -> ryd op

    Prompten kvitteres straks og svaret kommer senere — derfor pollingen.
    Sessionen er stateful og skal ryddes op, også når kaldet fejler.
    """
    _f = _facade()
    root = str(base_url or "").rstrip("/") or "http://127.0.0.1:4199"
    deadline = time.monotonic() + float(timeout or _OPENCODE_DEFAULT_TIMEOUT_SECONDS)

    created, _headers = _f._http_json(
        f"{root}/api/session",
        provider="opencode",
        payload={
            "model": {
                "id": str(model),
                "providerID": _OPENCODE_SERVER_PROVIDER_ID,
            }
        },
    )
    session = created.get("data") if isinstance(created.get("data"), dict) else created
    session_id = str((session or {}).get("id") or "").strip()
    if not session_id.startswith("ses"):
        raise CheapProviderError(
            provider="opencode",
            code="session-create-failed",
            message=f"kunne ikke oprette session: {str(created)[:300]}",
        )

    try:
        _f._http_json(
            f"{root}/api/session/{session_id}/prompt",
            provider="opencode",
            payload={"prompt": {"text": message}},
        )
        while time.monotonic() < deadline:
            data, _h = _f._http_json(
                f"{root}/api/session/{session_id}/message",
                provider="opencode",
                method="GET",
            )
            entries = data.get("data") if isinstance(data.get("data"), list) else data
            for entry in entries if isinstance(entries, list) else []:
                if not isinstance(entry, dict) or entry.get("type") != "assistant":
                    continue
                parts = [
                    str(part.get("text") or "")
                    for part in (entry.get("content") or [])
                    if isinstance(part, dict) and part.get("type") == "text"
                ]
                text = "\n".join(p for p in parts if p).strip()
                if text:
                    return _opencode_chat_result(entry=entry, text=text)
            time.sleep(_OPENCODE_POLL_SECONDS)
        raise CheapProviderError(
            provider="opencode",
            code="timeout",
            message=(
                "intet assistent-svar inden for "
                f"{_OPENCODE_DEFAULT_TIMEOUT_SECONDS:.0f}s"
            ),
        )
    finally:
        # En fejl i oprydningen må ikke overskygge det egentlige udfald.
        try:
            _f._http_json(
                f"{root}/session/{session_id}",
                provider="opencode",
                method="DELETE",
            )
        except Exception as exc:  # oprydning maa ikke overskygge det egentlige udfald
            logger.debug("opencode: session-oprydning fejlede for %s: %s", session_id, exc)


def _opencode_chat_result(*, entry: dict[str, object], text: str) -> dict[str, object]:
    """Normalisér en opencode-assistentbesked til lanens fælles returformat.

    Modellerne er gratis, men cost_usd MÅLES frem for at hardkodes til nul:
    serveren rapporterer selv `cost` pr. besked, og den er 0 for zen's
    gratis-flade (verificeret 27/9-2026). Rapporterer den en dag ikke-nul,
    skal det ses frem for at skjules bag en konstant.
    """
    tokens = entry.get("tokens") or {}
    return {
        "text": text,
        "tool_calls": [],
        "reasoning_content": "",
        "input_tokens": int(tokens.get("input") or 0),
        "output_tokens": int(tokens.get("output") or _estimate_tokens(text)),
        "cache_hit_tokens": 0,
        "cache_miss_tokens": 0,
        "cost_usd": float(entry.get("cost") or 0),
        "finish_reason": str(entry.get("finish") or ""),
    }


def deepseek_request_for_thinking_mode(model: str, thinking_mode: str) -> tuple[str, dict]:
    """Map composer thinking_mode -> (model, extra_body) WITHOUT the deprecated aliases
    (deepseek-chat/reasoner die 2026-07-24). DeepSeek V4 toggles thinking via request params:
      - fast -> non-thinking:  extra_body={"thinking":{"type":"disabled"}}
      - think -> high:         reasoning_effort="high" + thinking enabled
      - deep -> max:           reasoning_effort="max"  + thinking enabled
      - deepseek-v4-pro:       always thinking, cannot disable -> (model, {})
    """
    mode = (thinking_mode or "think").strip().lower()
    m = (model or "").strip()
    if m in ("deepseek-chat", "deepseek-reasoner"):
        m = "deepseek-v4-flash"
    if m == "deepseek-v4-pro":
        return m, {}
    if mode == "fast":
        return m, {"thinking": {"type": "disabled"}}
    if mode == "deep":
        return m, {"reasoning_effort": "max", "thinking": {"type": "enabled"}}
    return m, {"reasoning_effort": "high", "thinking": {"type": "enabled"}}


def deepseek_model_for_thinking_mode(model: str, thinking_mode: str) -> str:
    """Backward-compat: return only the model (never the deprecated alias)."""
    return deepseek_request_for_thinking_mode(model, thinking_mode)[0]


_DSML_OPEN = "<｜｜DSML｜｜tool_calls>"
_DSML_CLOSE = "</｜｜DSML｜｜tool_calls>"
_DSML_CALLS_OPEN = "<｜｜DSML｜｜ calls>"
_DSML_CALLS_CLOSE = "</｜｜DSML｜｜ calls>"
# 30/10-2026 (Bjørn: «nu leaker du osse»): modellen kan starte sin DSL midt i
# blokken — uden `calls`-omslaget — så den første token er `invoke` eller
# `parameter`. Målt i 104 persisterede lækager: 59 startede med `calls`,
# 2 med `invoke`, 43 med andre former. Uden disse to åbnere så stripperen
# ingenting og lod hele blokken passere til den gemte besked.
_DSML_INVOKE_OPEN = "<｜｜DSML｜｜ invoke"
_DSML_PARAM_OPEN = "<｜｜DSML｜｜ parameter"
# Closer-formerne. En lækage kan STARTE midt i blokken — den første token er så
# `</｜｜DSML｜｜ parameter>` eller `</｜｜DSML｜｜ invoke>`, altså en LUKKER uden
# nogen åbner foran. Målt 30/10-2026 på besked 236732: stripperen så ingenting
# og lod hele halen passere. Behandles de som åbnere, dræbes halen fra første
# token — der er intet legitimt indhold i en bar DSML-closer.
_DSML_INVOKE_CLOSE = "</｜｜DSML｜｜ invoke"
_DSML_PARAM_CLOSE = "</｜｜DSML｜｜ parameter"
# 30/10-2026 (målt, ikke gættet): closer-formerne lå først i `_DSML_OPENERS` for
# at dræbe en hale der STARTER midt i blokken. Det var forkert. En LEGITIM lukker
# — `</｜｜DSML｜｜ calls>` der afslutter en blok — blev dermed også læst som en
# åbner: stod blokken midt i teksten, blev dens egen lukker spist, blokken kunne
# aldrig slutte, og ALT hvad der stod efter den forsvandt. Målt i
# tests/test_visible_first_pass_dsml.py: «Anden del af svaret.» blev ædt.
# Nu er de hvad de er — MARKUP-RESTER: et token uden nogen åbner foran. Resten
# dræbes som token; teksten efter den er ægte indhold og skal blive stående.
_DSML_OPENERS = (
    _DSML_OPEN,
    _DSML_CALLS_OPEN,
    _DSML_INVOKE_OPEN,
    _DSML_PARAM_OPEN,
)
_DSML_CLOSERS = (_DSML_CLOSE, _DSML_CALLS_CLOSE)
_DSML_RESIDUE = (
    _DSML_INVOKE_CLOSE,
    _DSML_PARAM_CLOSE,
    _DSML_CALLS_CLOSE,
    _DSML_CLOSE,
)


def contains_dsml_tool_intent(text: str | None) -> bool:
    """True for every DeepSeek DSML tool-call dialect observed in production."""
    if not text:
        return False
    raw = str(text)
    return any(opener in raw for opener in _DSML_OPENERS) or "<｜｜DSML｜｜ invoke" in raw


def _strip_dsml_leak(buffer: str, in_block: bool) -> tuple[str, str, bool]:
    """Strip Deepseek thinking-mode tool_call DSL from streaming content.

    Deepseek v4-pro can spill its internal tool_call DSL — wrapped in
    ``<｜｜DSML｜｜tool_calls>...</｜｜DSML｜｜tool_calls>`` (U+FF5C fullwidth
    bars) — into delta.content alongside the proper structured tool_calls
    array. Without this filter the user sees raw special-token markup,
    AND any tool arguments embedded there (which has previously included
    secrets the model planned to use). Strip the entire block; structured
    tool_calls.tool_calls path is unaffected.

    Returns ``(safe_chunk, remaining_buffer, in_block)``.

    The remaining_buffer holds either:
    - in_block=False: the tail that *might* be the start of a DSML opener
      we haven't fully matched yet (so we don't emit it prematurely).
    - in_block=True: bytes we're still skipping until the closer arrives.
    """
    safe: list[str] = []
    while buffer:
        if in_block:
            matches = [(buffer.find(closer), closer) for closer in _DSML_CLOSERS]
            matches = [(idx, closer) for idx, closer in matches if idx >= 0]
            if not matches:
                # We're still inside the block; no close yet. Keep buffer
                # but cap it so a never-closing block doesn't grow unbounded.
                if len(buffer) > 8192:
                    buffer = buffer[-1024:]
                return "".join(safe), buffer, in_block
            close_idx, closer = min(matches, key=lambda item: item[0])
            buffer = buffer[close_idx + len(closer):]
            in_block = False
            continue
        # Not in block — find the NEAREST of opener and markup-rest.
        matches: list[tuple[int, str, bool]] = []
        for opener in _DSML_OPENERS:
            _i = buffer.find(opener)
            if _i >= 0:
                matches.append((_i, opener, True))
        for rest in _DSML_RESIDUE:
            _i = buffer.find(rest)
            if _i >= 0:
                matches.append((_i, rest, False))
        if not matches:
            # No full token. But the buffer's tail could still be a partial
            # token mid-stream (e.g. ends with "<｜｜D"). Hold back any tail
            # that *could* be a prefix of one, so we don't emit "<｜" before
            # deciding whether it opens a block or is residue.
            tail_keep = 0
            for tok in (*_DSML_OPENERS, *_DSML_RESIDUE):
                for k in range(1, min(len(tok), len(buffer)) + 1):
                    if tok.startswith(buffer[-k:]):
                        tail_keep = max(tail_keep, k)
            if tail_keep:
                safe.append(buffer[:-tail_keep])
                return "".join(safe), buffer[-tail_keep:], in_block
            safe.append(buffer)
            return "".join(safe), "", in_block
        hit_idx, tok, is_open = min(matches, key=lambda item: (item[0], not item[2]))
        if hit_idx > 0:
            safe.append(buffer[:hit_idx])
        buffer = buffer[hit_idx + len(tok):]
        if is_open:
            in_block = True
            continue
        # Markup-REST: dræb selve tag'et — teksten EFTER det er ægte indhold.
        # `</｜｜DSML｜｜ parameter>` har sin `>` lige efter tokenet; bærer den
        # attributter, stopper vi ved første `>` uden linjeskift i nærheden, så
        # vi aldrig sluger prosa.
        if buffer.startswith(">"):
            buffer = buffer[1:]
        else:
            _gt = buffer.find(">", 0, 120)
            if _gt >= 0 and "\n" not in buffer[:_gt]:
                buffer = buffer[_gt + 1:]
        continue
    return "".join(safe), "", in_block


def _execute_gemini_chat(
    *,
    model: str,
    auth_profile: str,
    base_url: str,
    message: str,
) -> dict[str, object]:
    credentials = _facade()._require_credentials(profile=auth_profile, provider="gemini")
    api_key = str(credentials.get("api_key") or "").strip()
    root = str(base_url or _facade().provider_runtime_defaults("gemini").get("base_url") or "").rstrip("/")
    safe_model = urllib_parse.quote(model, safe="")
    url = f"{root}/models/{safe_model}:generateContent?key={urllib_parse.quote(api_key, safe='')}"
    data, _headers = _facade()._http_json(
        url,
        payload={"contents": [{"parts": [{"text": message}]}]},
        headers={},
        provider="gemini",
    )
    text = _extract_gemini_text(data)
    usage = data.get("usageMetadata") or {}
    return {
        "text": text,
        "output_tokens": int(usage.get("candidatesTokenCount") or _estimate_tokens(text)),
        "cost_usd": 0.0,
    }


def _execute_cloudflare_chat(
    *,
    model: str,
    auth_profile: str,
    base_url: str,
    message: str,
) -> dict[str, object]:
    credentials = _facade()._require_credentials(profile=auth_profile, provider="cloudflare")
    api_key = str(credentials.get("api_key") or "").strip()
    account_id = str(credentials.get("account_id") or "").strip()
    root = str(base_url or _facade().provider_runtime_defaults("cloudflare").get("base_url") or "").rstrip("/")
    encoded_model = urllib_parse.quote(model, safe="@/-")
    url = f"{root}/accounts/{account_id}/ai/run/{encoded_model}"
    data, _headers = _facade()._http_json(
        url,
        payload={"messages": [{"role": "user", "content": message}]},
        headers={"Authorization": f"Bearer {api_key}"},
        provider="cloudflare",
    )
    text = _extract_cloudflare_text(data)
    return {
        "text": text,
        "output_tokens": _estimate_tokens(text),
        "cost_usd": 0.0,
    }


def _list_openai_compatible_models(
    *,
    provider: str,
    auth_profile: str,
    base_url: str,
) -> list[dict[str, object]]:
    credentials = _facade()._require_credentials(profile=auth_profile, provider=provider)
    root = str(base_url or _facade().provider_runtime_defaults(provider).get("base_url") or "").rstrip("/")
    data, _headers = _facade()._http_json(
        f"{root}/models",
        headers={"Authorization": f"Bearer {str(credentials.get('api_key') or '').strip()}"},
        provider=provider,
        method="GET",
    )
    models = data.get("data") or []
    return [
        {
            "id": str(item.get("id") or "").strip(),
            "label": str(item.get("id") or item.get("name") or "").strip(),
        }
        for item in models
        if isinstance(item, dict) and str(item.get("id") or "").strip()
    ]


def _list_gemini_models(*, auth_profile: str, base_url: str) -> list[dict[str, object]]:
    credentials = _facade()._require_credentials(profile=auth_profile, provider="gemini")
    api_key = str(credentials.get("api_key") or "").strip()
    root = str(base_url or _facade().provider_runtime_defaults("gemini").get("base_url") or "").rstrip("/")
    url = f"{root}/models?key={urllib_parse.quote(api_key, safe='')}"
    data, _headers = _facade()._http_json(url, headers={}, provider="gemini", method="GET")
    models = data.get("models") or []
    return [
        {
            "id": str(item.get("name") or "").replace("models/", "").strip(),
            "label": str(item.get("displayName") or item.get("name") or "").strip(),
        }
        for item in models
        if isinstance(item, dict) and str(item.get("name") or "").strip()
    ]


def _list_cloudflare_models(*, auth_profile: str, base_url: str) -> list[dict[str, object]]:
    credentials = _facade()._require_credentials(profile=auth_profile, provider="cloudflare")
    api_key = str(credentials.get("api_key") or "").strip()
    account_id = str(credentials.get("account_id") or "").strip()
    root = str(base_url or _facade().provider_runtime_defaults("cloudflare").get("base_url") or "").rstrip("/")
    url = f"{root}/accounts/{account_id}/ai/models/search"
    data, _headers = _facade()._http_json(
        url,
        headers={"Authorization": f"Bearer {api_key}"},
        provider="cloudflare",
        method="GET",
    )
    results = data.get("result") or data.get("models") or []
    return [
        {
            "id": str(item.get("id") or item.get("name") or item.get("model") or "").strip(),
            "label": str(item.get("name") or item.get("id") or item.get("model") or "").strip(),
        }
        for item in results
        if isinstance(item, dict)
        and str(item.get("id") or item.get("name") or item.get("model") or "").strip()
    ]


def _list_ollamafreeapi_models() -> list[dict[str, object]]:
    from core.runtime.ollamafreeapi_provider import list_ollamafreeapi_models

    return [{"id": model, "label": model} for model in list_ollamafreeapi_models()]


# Circuit-breaker-adapterne for ofa og arko er udskilt til
# cheap_provider_breaker_adapters (Boy Scout, 2026-09-01 — filen var 2.046
# linjer). Symbolerne re-eksporteres nedenfor, saa imports ikke braekker.

def _execute_ollamafreeapi_chat(
    *,
    model: str,
    message: str,
) -> dict[str, object]:
    from core.runtime.ollamafreeapi_provider import call_ollamafreeapi

    if _ofa_circuit_open():
        raise CheapProviderError(
            provider="ollamafreeapi",
            code="circuit-open",
            message=(
                f"ollamafreeapi circuit breaker open (after "
                f"{_OFA_CB_THRESHOLD}+ consecutive failures, retrying in "
                f"{int(_OFA_CB_OPEN_DURATION_S/60)}m)"
            ),
        )

    try:
        data = call_ollamafreeapi(model=model, prompt=message, timeout=_DEFAULT_TIMEOUT_SECONDS)
    except Exception as exc:
        _ofa_circuit_record_failure()
        raise CheapProviderError(
            provider="ollamafreeapi",
            code="provider-error",
            message=str(exc),
        ) from exc
    _ofa_circuit_record_success()
    text = str((data.get("message") or {}).get("content") or "").strip()
    return {
        "text": text,
        "output_tokens": _estimate_tokens(text),
        "cost_usd": 0.0,
    }


# Circuit-breaker-adapterne for ofa og arko er udskilt til
# cheap_provider_breaker_adapters (Boy Scout, 2026-09-01 — filen var 2.046
# linjer). Symbolerne re-eksporteres nedenfor, saa imports ikke braekker.

def _execute_arko_chat(*, message: str) -> dict[str, object]:
    from core.runtime.arko_provider import call_arko

    if _arko_circuit_open():
        raise CheapProviderError(
            provider="arko",
            code="circuit-open",
            message=(
                f"arko circuit breaker open (after {_ARKO_CB_THRESHOLD}+ "
                f"consecutive failures, retrying in "
                f"{int(_ARKO_CB_OPEN_DURATION_S/60)}m)"
            ),
        )

    try:
        data = call_arko(prompt=message, timeout=_DEFAULT_TIMEOUT_SECONDS)
    except Exception as exc:
        _arko_circuit_record_failure()
        raise CheapProviderError(
            provider="arko",
            code="provider-error",
            message=str(exc),
        ) from exc
    _arko_circuit_record_success()
    text = str((data.get("message") or {}).get("content") or "").strip()
    return {
        "text": text,
        "output_tokens": _estimate_tokens(text),
        "cost_usd": 0.0,
    }


def _normalize_tools_for_openai_chat(tools: list[dict] | None) -> list[dict] | None:
    """Normalize tool defs to OpenAI Chat Completions format.

    Some tools in our registry are registered in Anthropic shape:
        {"name": "...", "description": "...", "input_schema": {...}}
    OpenAI Chat Completions (and Deepseek/Groq/etc.) require:
        {"type":"function", "function":{"name":"...","description":"...","parameters":{...}}}

    Without this conversion, deepseek rejects the request with HTTP 400
    "missing field type" on the offending tool. Run on every tool list
    before dispatching to /chat/completions.
    """
    if not tools:
        return None
    out: list[dict] = []
    seen_names: set[str] = set()

    def _add(tool: dict, name: str) -> None:
        # Deepseek (og strict OpenAI-compat) afviser med
        # "Tool names must be unique" hvis samme function-navn
        # registreres flere gange. Vores tool-registry har 3 dubletter
        # (process_list, goal_create, goal_list). Drop første-vinder —
        # bedre at miste en duplikat end at tabe hele turn'en.
        if not name or name in seen_names:
            return
        seen_names.add(name)
        out.append(tool)

    for t in tools:
        if not isinstance(t, dict):
            continue
        # Already Chat-Completions-shaped
        if t.get("type") == "function" and isinstance(t.get("function"), dict):
            _add(t, str((t.get("function") or {}).get("name") or ""))
            continue
        # Anthropic shape → convert
        if "input_schema" in t and "name" in t:
            _add(
                {
                    "type": "function",
                    "function": {
                        "name": str(t.get("name") or ""),
                        "description": str(t.get("description") or ""),
                        "parameters": t.get("input_schema") or {"type": "object", "properties": {}},
                    },
                },
                str(t.get("name") or ""),
            )
            continue
        # Bare-name shape (rare) — wrap minimally
        if "name" in t:
            _add(
                {
                    "type": "function",
                    "function": {
                        "name": str(t.get("name") or ""),
                        "description": str(t.get("description") or ""),
                        "parameters": t.get("parameters") or t.get("input_schema") or {"type": "object", "properties": {}},
                    },
                },
                str(t.get("name") or ""),
            )
    return out or None


_OLLAMA_LOCAL_TIMEOUT_SECONDS = 120


def _execute_local_ollama_chat(
    *, model: str, base_url: str, message: str | None = None,
    provider: str = "ollama",
    messages: list[dict] | None = None,
    tools: list[dict] | None = None,
) -> dict[str, object]:
    """Call an Ollama instance with a specific model.

    Added 2026-05-14 to support per-model selection from the public-safe
    cheap-lane pool (vs. _execute_public_safe_local_ollama which picks
    via resolve_provider_router_target and only respects lane=local).

    ``provider`` labels the result/errors — default ``ollama`` (localhost,
    owner account); ``ollama-a2`` is account2's separate cloud account on
    10.0.0.45 (same /api/chat wire, base_url comes from the slot).

    Uses a 120s timeout (vs the 30s default) because cloud-passthrough
    models on Ollama can be slow on first call / cold start, and
    counterfactual prompts are longer than the typical heartbeat probe.
    """
    url = str(base_url or "http://127.0.0.1:11434").rstrip("/")
    # Værktøjer: Ollama's native /api/chat tager et `tools`-array og svarer med
    # `message.tool_calls` — MÅLT 25/10-2026 direkte mod 127.0.0.1:11434, hvor
    # deepseek-v4.1-flash:cloud svarede med tre rigtige madopskrift-kald.
    # Grenen her sendte tidligere hverken `messages` eller `tools`, så et
    # rutine-run faldt tilbage til ren tekst og svarede «jeg har ikke adgang
    # til et madopskrift-værktøj». Transkriptet foretrækkes når det findes —
    # en værktøjs-løkke kan ikke udtrykkes i én streng.
    samtale = [dict(m) for m in (messages or ())] or [
        {"role": "user", "content": str(message or "")}
    ]
    payload: dict[str, object] = {
        "model": str(model or "").strip(),
        "messages": samtale,
        "stream": False,
    }
    if tools:
        payload["tools"] = [dict(t) for t in tools]
    from core.services.visible_model_fence_seam import RoutineFenceDenied, assert_request_allowed
    assert_request_allowed()
    try:
        # Use urllib directly with extended timeout — _http_json is locked
        # to _DEFAULT_TIMEOUT_SECONDS and shared by many providers.
        body = json.dumps(payload).encode("utf-8")
        req = urllib_request.Request(
            f"{url}/api/chat",
            data=body,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json",
                "User-Agent": "jarvis-v2/cheap-lane",
            },
            method="POST",
        )
        with urllib_request.urlopen(req, timeout=_OLLAMA_LOCAL_TIMEOUT_SECONDS) as response:
            data = json.loads(response.read().decode("utf-8"))
    except RoutineFenceDenied:
        raise
    except Exception as exc:
        raise CheapProviderError(
            provider=provider, code="request-failed", message=str(exc)
        )
    # Ollama melder subscription/kvote-fejl som {"error": ...} med HTTP 200. Uden
    # dette ville en tom `message.content` fejlagtigt blive status=completed (tavs
    # tom-completion → kan hænge). Klassificér til en ægte failure så balanceren
    # kan cooldown'e/429-håndtere slot'et (særligt vigtigt for free-tier-kvote).
    err = str(data.get("error") or "").strip()
    if err:
        low = err.lower()
        if any(k in low for k in ("subscription", "upgrade", "not found", "no such model")):
            code = "model-not-found"
        elif any(k in low for k in ("rate", "quota", "limit", "429", "too many")):
            code = "rate-limited"
        else:
            code = "provider-error"
        raise CheapProviderError(provider=provider, code=code, message=err)
    text = str((data.get("message") or {}).get("content") or "").strip()
    from core.services.ollama_usage import bogfoer_ollama_kald_status

    input_tokens = int(data.get("prompt_eval_count") or 0)
    output_tokens = int(data.get("eval_count") or 0)
    # Inline (ikke import fra visible_model_ollama: cirkulær, fejler i frisk proces — se adf3296bf).
    _tot = max(0, int(input_tokens or 0))
    cache_hit = max(0, min(int(data.get("prompt_eval_cached_count") or 0), _tot))
    cache_miss = _tot - cache_hit
    cost_usd, _bogfoert = bogfoer_ollama_kald_status(
        provider=provider,
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cache_hit_tokens=cache_hit,
        cache_miss_tokens=cache_miss,
        lane="cheap",
    )
    # Ollamas tool_calls har `function.arguments` som et OBJEKT (ikke en
    # JSON-streng som OpenAI). _normalisér_tool_calls accepterer begge.
    tool_calls = (data.get("message") or {}).get("tool_calls") or []
    return {
        "lane": "cheap",
        "provider": provider,
        "model": model,
        "status": "completed",
        "execution_mode": "public-safe-local-ollama",
        "source": "cheap-provider-runtime",
        "text": text,
        "tool_calls": list(tool_calls) if isinstance(tool_calls, list) else [],
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost_usd": cost_usd,
        "cost_recorded": _bogfoert,
    }


def _execute_public_safe_local_ollama(*, message: str) -> dict[str, object]:
    target = resolve_provider_router_target(lane="local")
    if not bool(target.get("active")) or str(target.get("provider") or "").strip() != "ollama":
        raise RuntimeError("public-safe local fallback unavailable")
    base_url = str(target.get("base_url") or "http://127.0.0.1:11434").rstrip("/")
    payload = {
        "model": str(target.get("model") or "").strip(),
        "messages": [{"role": "user", "content": message}],
        "stream": False,
    }
    data, _headers = _facade()._http_json(
        f"{base_url}/api/chat",
        payload=payload,
        headers={},
        provider="ollama",
    )
    text = str((data.get("message") or {}).get("content") or "").strip()
    from core.services.ollama_usage import bogfoer_ollama_kald_status

    input_tokens = int(data.get("prompt_eval_count") or 0)
    output_tokens = int(data.get("eval_count") or 0)
    # Inline (ikke import fra visible_model_ollama: cirkulær, fejler i frisk proces — se adf3296bf).
    _tot = max(0, int(input_tokens or 0))
    cache_hit = max(0, min(int(data.get("prompt_eval_cached_count") or 0), _tot))
    cache_miss = _tot - cache_hit
    cost_usd, _bogfoert = bogfoer_ollama_kald_status(
        provider="ollama",
        model=str(target.get("model") or "").strip(),
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cache_hit_tokens=cache_hit,
        cache_miss_tokens=cache_miss,
        lane="local",
    )
    return {
        "lane": "local",
        "provider": "ollama",
        "model": str(target.get("model") or "").strip(),
        "status": "completed",
        "execution_mode": "public-safe-local-fallback",
        "source": "cheap-provider-runtime",
        "text": text,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost_usd": cost_usd,
        "cost_recorded": _bogfoert,
    }


def _require_credentials(*, profile: str, provider: str) -> dict[str, object]:
    # Tom/whitespace profil → "default" (aldrig kald _profile_dir("") som rejser
    # "Profile name must be a simple non-empty identifier"). Cheap-lane-selection kan
    # give tom auth_profile for keyless providers (kilo/pollinations) — normalisering
    # her gør at en evt. gemt token (kilo's JWT under "default") stadig hentes.
    profile = (str(profile or "").strip()) or "default"
    if provider in {"copilot-free", "copilot-premium"}:
        from core.auth.copilot_session import (
            get_copilot_session_token,
            resolve_copilot_profile,
        )

        copilot_profile = resolve_copilot_profile(profile)
        try:
            return {"api_key": get_copilot_session_token(profile=copilot_profile)}
        except Exception as exc:
            raise CheapProviderError(
                provider=provider,
                code="auth-not-ready",
                message=f"{provider} Copilot session unavailable: {exc}",
            ) from exc
    # auth_kind=none (Pollinations/OVHcloud/kilo anon) kræver INGEN credential-entry —
    # returnér tom dict så adapteren udelader Authorization-headeren (linje ~650).
    # try/except: enhver profil-fejl → {} (kør anonymt), aldrig crash i cheap-lane.
    if str((CHEAP_PROVIDER_DEFAULTS.get(provider) or {}).get("auth_kind")) == "none":
        try:
            return dict(get_provider_credentials(profile=profile, provider=provider) or {})
        except Exception:
            return {}
    credentials = get_provider_credentials(profile=profile, provider=provider)
    if not credentials:
        # Delt ejer-nøgle i runtime.json — SAMME kilde som readiness ovenfor.
        # Uden dette ville dispatch rejse auth-not-ready selvom nøglen findes,
        # og pool-slot'et var dødt: klar i det ene tjek, tom i det andet.
        tok = runtime_owner_key(provider)
        if tok:
            return {"api_key": tok}
    if not credentials:
        raise CheapProviderError(
            provider=provider,
            code="auth-not-ready",
            message=f"{provider} credentials missing for profile {profile}",
        )
    api_key = str(credentials.get("api_key") or "").strip()
    if provider == "cloudflare":
        if not api_key or not str(credentials.get("account_id") or "").strip():
            raise CheapProviderError(
                provider=provider,
                code="auth-not-ready",
                message="cloudflare requires api_key and account_id",
            )
    elif not api_key:
        # auth_kind=none (OVHcloud anon) kræver ingen nøgle.
        if str((CHEAP_PROVIDER_DEFAULTS.get(provider) or {}).get("auth_kind")) == "none":
            return credentials
        raise CheapProviderError(
            provider=provider,
            code="auth-not-ready",
            message=f"{provider} api_key missing for profile {profile}",
        )
    return credentials


def _http_json(
    url: str,
    *,
    provider: str,
    method: str = "POST",
    payload: dict[str, object] | None = None,
    headers: dict[str, str] | None = None,
    proxy: str | None = None,
    timeout: float | None = None,
) -> tuple[dict[str, object], dict[str, str]]:
    request_headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "jarvis-v2/cheap-lane",
        **(headers or {}),
    }
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib_request.Request(
        url,
        data=body,
        headers=request_headers,
        method=method,
    )
    # Task 8b: account2 egress-proxy. When set, route this single request through
    # the proxy (http+https) via a dedicated opener; None -> direct (home IP).
    _opener = (
        urllib_request.build_opener(
            urllib_request.ProxyHandler({"http": proxy, "https": proxy})
        ).open
        if proxy
        else urllib_request.urlopen
    )
    from core.services.visible_model_fence_seam import RoutineFenceDenied, assert_request_allowed
    assert_request_allowed()
    try:
        with _opener(req, timeout=float(timeout or _DEFAULT_TIMEOUT_SECONDS)) as response:
            raw_headers = {key.lower(): value for key, value in response.headers.items()}
            data = json.loads(response.read().decode("utf-8"))
        return data, raw_headers
    except urllib_error.HTTPError as exc:
        body_text = exc.read().decode("utf-8", errors="replace")
        retry_after = int(exc.headers.get("Retry-After", "0") or 0)
        code = _classify_http_error(provider=provider, status_code=exc.code, body=body_text)
        if code == "checkin-required":
            _notify_checkin_required(provider)
        raise CheapProviderError(
            provider=provider,
            code=code,
            message=body_text[:500] or f"HTTP {exc.code}",
            retry_after_seconds=retry_after,
            status_code=exc.code,
        )
    except RoutineFenceDenied:
        raise
    except urllib_error.URLError as exc:
        raise CheapProviderError(
            provider=provider,
            code="unreachable",
            message=str(exc.reason),
        )
    except Exception as exc:
        raise CheapProviderError(
            provider=provider,
            code="request-failed",
            message=str(exc),
        )


def _http_json_httpx(
    url: str,
    *,
    provider: str,
    payload: dict[str, object] | None = None,
    headers: dict[str, str] | None = None,
    proxy: str | None = None,
    source_address: str | None = None,
    nat64_sni: str | None = None,
    timeout: float | None = None,
) -> tuple[dict[str, object], dict[str, str]]:
    request_headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "jarvis-v2/cheap-lane",
        **(headers or {}),
    }
    # NAT64 (2026-07-23): ``url`` already points at a DNS64-synthesised IPv6 literal
    # so the connection egresses natively over IPv6 to nat64.net (which translates to
    # the provider's IPv4). ``nat64_sni`` is the provider's real hostname — set it as
    # the Host header AND the TLS SNI/verification name so the cert still validates
    # against the hostname while we connect to the synthetic address. Leak-safe: we
    # only ever reach the synthetic v6, never the host's real A record over home IPv4.
    if nat64_sni:
        request_headers["Host"] = nat64_sni
    # Task 8b: account2 egress-proxy (httpx 0.28 kwarg is `proxy=`, not `proxies=`).
    # None -> direct (home IP).
    _client_kwargs: dict[str, object] = {
        "timeout": float(timeout or _DEFAULT_TIMEOUT_SECONDS),
        "follow_redirects": True,
    }
    # v6bind (2026-07-23): bind the outbound connection to a specific local source
    # address (account2 native-IPv6 egress in our HE /64) — the httpx equivalent of
    # `curl --interface <v6addr>`. Mutually exclusive with a proxy; when set it
    # replaces the he6 proxy hop so the connection egresses natively from CT105.
    if source_address:
        _client_kwargs["transport"] = httpx.HTTPTransport(local_address=source_address)
    elif proxy:
        _client_kwargs["proxy"] = proxy
    from core.services.visible_model_fence_seam import RoutineFenceDenied, assert_request_allowed
    assert_request_allowed()
    try:
        with httpx.Client(**_client_kwargs) as client:
            if nat64_sni:
                # Connect to the synthetic-IP url, but drive TLS SNI + cert
                # verification off the real hostname via the httpcore extension.
                req = client.build_request(
                    "POST", url, json=payload, headers=request_headers
                )
                req.extensions["sni_hostname"] = nat64_sni
                response = client.send(req)
            else:
                response = client.post(
                    url,
                    json=payload,
                    headers=request_headers,
                )
            raw_headers = {key.lower(): value for key, value in response.headers.items()}
            response.raise_for_status()
            data = response.json()
        return data, raw_headers
    except httpx.HTTPStatusError as exc:
        body_text = exc.response.text
        retry_after = int(exc.response.headers.get("Retry-After", "0") or 0)
        code = _classify_http_error(
            provider=provider,
            status_code=exc.response.status_code,
            body=body_text,
        )
        if code == "checkin-required":
            _notify_checkin_required(provider)
        raise CheapProviderError(
            provider=provider,
            code=code,
            message=body_text[:500] or f"HTTP {exc.response.status_code}",
            retry_after_seconds=retry_after,
            status_code=exc.response.status_code,
        )
    except RoutineFenceDenied:
        raise
    except httpx.RequestError as exc:
        raise CheapProviderError(
            provider=provider,
            code="unreachable",
            message=str(exc),
        )
    except Exception as exc:
        raise CheapProviderError(
            provider=provider,
            code="request-failed",
            message=str(exc),
        )


def _classify_http_error(*, provider: str, status_code: int, body: str) -> str:
    lowered = str(body or "").lower()
    # FreeTheAi-checkin-gate (16.jul): nøglen låses HELT hver UTC-dag indtil Bjørn kører
    # Discord-/checkin. Body-baseret (uafhængig af status-kode) så vi altid fanger den →
    # distinkt kode så dispatch-stien kan nudge Jarvis (han beder Bjørn om /checkin).
    if "daily_checkin_required" in lowered or "check-in required" in lowered or "checkin required" in lowered:
        return "checkin-required"
    if status_code == 402:
        return "credits-exhausted"
    if status_code == 404:
        if "no endpoints found" in lowered or "endpoint" in lowered:
            return "model-unavailable"
        return "model-not-found"
    if status_code == 401:
        return "auth-rejected"
    if status_code == 403:
        if "error code: 1010" in lowered or "access denied" in lowered or "forbidden" in lowered:
            return "provider-blocked"
        return "auth-rejected"
    if status_code == 429:
        if "quota" in lowered or "daily" in lowered or "insufficient credits" in lowered:
            return "quota-exhausted"
        return "rate-limited"
    if status_code >= 500:
        return "provider-error"
    return f"http-{status_code}"


def _default_failure_cooldown_seconds(code: str) -> int:
    normalized = str(code or "").strip()
    if normalized == "rate-limited":
        return 300
    if normalized in {"quota-exhausted", "credits-exhausted"}:
        return 3600
    if normalized in {"provider-blocked", "provider-error"}:
        return 1800
    if normalized in {"model-not-found", "model-unavailable"}:
        return 900
    if normalized == "checkin-required":
        # Låst til næste Discord-/checkin (per UTC-dag). 30 min → self-heal genopliver
        # den auto ~30 min efter Bjørn har checket ind, uden at hamre imens.
        return 1800
    return 300


def provider_min_failure_cooldown_seconds(provider: str) -> int:
    """Mindste pause efter en fejl for `provider` (katalog-nøgle
    `min_failure_cooldown_s`), eller 0.

    Til udbydere der fejler i lange stræk: zai timede ud i 92 % af kaldene i
    juli og igen 17/9-2026 (0 af 13 på to timer). 5 min pause pr. timeout
    betød et nyt forgæves kald hvert kvarter, og hvert koster fuld
    timeout-ventetid for kalderen."""
    try:
        return max(0, int((CHEAP_PROVIDER_DEFAULTS.get(str(provider or "").strip()) or {})
                          .get("min_failure_cooldown_s") or 0))
    except (TypeError, ValueError):
        return 0


def _notify_checkin_required(provider: str) -> None:
    """Læg en nudge i Jarvis' awareness når en checkin-gated provider (FreeTheAi) er låst,
    så HAN kan huske at bede Bjørn køre /checkin. Dedup pr. UTC-dag (én nudge/dag, uanset
    hvor mange kald/self-heal-probes der rammer låsen). Self-safe — aldrig crash i dispatch."""
    try:
        from datetime import UTC, datetime
        from core.services import nudge_broend
        today = datetime.now(UTC).date().isoformat()
        src = f"{provider}_checkin"
        for n in nudge_broend.list_pending(limit=50):
            if n.get("source") == src and str(n.get("created_at") or "").startswith(today):
                return  # allerede nudget i dag
        nudge_broend.push(
            source=src, kind="provider_checkin", importance="normal",
            # Emne-noeglen (5/11-2026): uden den gaetter _emne_for() ud fra de
            # foerste fire ord, og to formuleringer af samme sag taeller som to
            # emner — saa slipper samme checkin gennem kadence-loftet igen.
            emne=f"provider-checkin:{provider}",
            message=(f"{provider} er låst i dag — den kræver Bjørns daglige Discord-/checkin. "
                     f"Hvis du får brug for dens modeller (gpt-5.5-mini/grok-4.1-fast/"
                     f"deepseek-v4-pro), så bed Bjørn køre /checkin på deres server."),
        )
    except Exception:
        logger.debug("checkin-nudge fejlede", exc_info=True)


def _afvis_udbyder_fejl(provider: str, text: str) -> str:
    """En kvote-besked leveret som modellens INDHOLD er ikke et svar.

    Målt 7/9-2026: aihubmix svarer HTTP 200 med
    «Sorry, to prevent abuse of free resources, accounts that have not been
    recharged can only try 10 times …» i `choices[0].message.content`. Banen så
    en succes, fejlede aldrig over, og teksten blev afleveret som agentens fund
    — Jarvis' explore returnerede den slags som research.

    Ved at kaste her får den samme behandling som ethvert andet udbyder-svigt:
    failover til næste udbyder plus afkøling (1 time for quota-exhausted).

    Vagten er konservativ af sig selv — dansk tekst frikendes, alt over 320
    tegn frikendes, og de afgørende mønstre er forankret i tekstens start — så
    et ægte svar der NÆVNER en kvotefejl bliver ikke kasseret.
    """
    try:
        from core.services.provider_error_guard import describe, looks_like_provider_error
        if not looks_like_provider_error(text):
            return text
        besked = describe(text)
    except Exception:
        return text
    raise CheapProviderError(
        provider=provider,
        code="quota-exhausted",
        message=f"provider svarede med en fejlbesked som indhold: {besked}",
    )


def _extract_openai_compatible_text(*, provider: str, data: dict[str, object]) -> str:
    choices = data.get("choices") or []
    for item in choices:
        if not isinstance(item, dict):
            continue
        message = item.get("message") or {}
        content = message.get("content")
        if isinstance(content, str) and content.strip():
            return _afvis_udbyder_fejl(provider, content.strip())
        if isinstance(content, list):
            parts = [
                str(part.get("text") or "").strip()
                for part in content
                if isinstance(part, dict) and str(part.get("text") or "").strip()
            ]
            if parts:
                return "\n".join(parts).strip()
    if _reasoning_exhausted(data):
        raise CheapProviderError(
            provider=provider,
            code="reasoning-exhausted",
            message="budget brugt op i tænkningen (finish_reason=length, intet svar)",
        )
    raise CheapProviderError(
        provider=provider,
        code="empty-response",
        message="provider returned no assistant text",
    )


def _extract_gemini_text(data: dict[str, object]) -> str:
    candidates = data.get("candidates") or []
    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        content = candidate.get("content") or {}
        parts = content.get("parts") or []
        texts = [
            str(part.get("text") or "").strip()
            for part in parts
            if isinstance(part, dict) and str(part.get("text") or "").strip()
        ]
        if texts:
            return "\n".join(texts).strip()
    raise CheapProviderError(
        provider="gemini",
        code="empty-response",
        message="gemini returned no candidate text",
    )


def _extract_cloudflare_text(data: dict[str, object]) -> str:
    result = data.get("result") or {}
    if isinstance(result, dict):
        response = str(result.get("response") or "").strip()
        if response:
            return response
        messages = result.get("messages") or []
        for item in messages:
            if not isinstance(item, dict):
                continue
            content = str(item.get("content") or "").strip()
            if content:
                return content
    raise CheapProviderError(
        provider="cloudflare",
        code="empty-response",
        message="cloudflare returned no text response",
    )


def _listing_surface(
    *,
    provider: str,
    auth_profile: str,
    status: str,
    source: str,
    models: list[dict[str, object]],
    base_url: str = "",
) -> dict[str, object]:
    return {
        "provider": provider,
        "auth_profile": auth_profile,
        "source": source,
        "status": status,
        "base_url": base_url,
        "models": models,
    }


# DeepSeek pricing (per 1M tokens, USD). Source: https://api-docs.deepseek.com/
# Pulled 2026-05-07. v4-pro has a 75% promo until 2026-05-31 15:59 UTC — after
# that the full price kicks in. v4-flash flat priced; cache-hit ~50x cheaper
# than cache-miss. Update if Deepseek changes pricing.
_DEEPSEEK_PROMO_END_ISO = "2026-05-31T15:59:00+00:00"

_DEEPSEEK_PRICES_PER_M: dict[str, dict[str, Decimal]] = {
    "deepseek-v4-flash": {
        "cache_hit": Decimal("0.0028"),
        "cache_miss": Decimal("0.14"),
        "output": Decimal("0.28"),
    },
    "deepseek-v4-pro_promo": {
        "cache_hit": Decimal("0.003625"),
        "cache_miss": Decimal("0.435"),
        "output": Decimal("0.87"),
    },
    "deepseek-v4-pro_full": {
        "cache_hit": Decimal("0.0145"),
        "cache_miss": Decimal("1.74"),
        "output": Decimal("3.48"),
    },
}


def _deepseek_price_table(model: str) -> dict[str, Decimal] | None:
    # BEGGE navne: `deepseek-flash` er det kanoniske i dag, og
    # `deepseek-v4-flash` er legacy-navnet der serveres af den. Stod kun
    # det gamle her, gav et konfigurations-skift `None` -> pris 0.
    from core.services.deepseek_modelnavne import er_flash
    if er_flash(model):
        return _DEEPSEEK_PRICES_PER_M["deepseek-v4-flash"]
    if model == "deepseek-v4-pro":
        from datetime import datetime, timezone
        promo_end = datetime.fromisoformat(_DEEPSEEK_PROMO_END_ISO)
        in_promo = datetime.now(timezone.utc) < promo_end
        key = "deepseek-v4-pro_promo" if in_promo else "deepseek-v4-pro_full"
        return _DEEPSEEK_PRICES_PER_M[key]
    return None


def _estimate_deepseek_cost(usage: dict[str, object]) -> Decimal:
    model = str(usage.get("model") or "").strip()
    table = _deepseek_price_table(model)
    if table is None:
        return Decimal("0")
    prompt_total = Decimal(str(usage.get("prompt_tokens") or 0))
    cache_hit = Decimal(str(usage.get("prompt_cache_hit_tokens") or 0))
    cache_miss = Decimal(str(usage.get("prompt_cache_miss_tokens") or 0))
    # If the API didn't split it, treat all prompt tokens as cache miss
    # (conservative — tracks higher cost rather than under-reporting).
    if cache_hit == 0 and cache_miss == 0:
        cache_miss = prompt_total
    output = Decimal(str(usage.get("completion_tokens") or usage.get("output_tokens") or 0))
    million = Decimal("1000000")
    cost = (
        cache_hit * table["cache_hit"]
        + cache_miss * table["cache_miss"]
        + output * table["output"]
    ) / million
    return cost


def _estimate_cheap_cost(*, provider: str, usage: dict[str, object]) -> Decimal:
    if provider == "deepseek":
        return _estimate_deepseek_cost(usage)
    # Free-tier cheap providers are tracked primarily by quota rather than spend.
    if provider != "openrouter":
        return Decimal("0")
    prompt_tokens = Decimal(str(usage.get("prompt_tokens") or usage.get("input_tokens") or 0))
    completion_tokens = Decimal(str(usage.get("completion_tokens") or usage.get("output_tokens") or 0))
    return (prompt_tokens + completion_tokens) * Decimal("0")


def _estimate_tokens(text: str) -> int:
    normalized = " ".join((text or "").split())
    if not normalized:
        return 1
    return max(1, len(normalized) // 4)
