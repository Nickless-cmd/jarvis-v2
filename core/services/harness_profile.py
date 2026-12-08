"""HarnessProfile — versionsstyret capability-lag pr. provider+model (MN-003).

Spec: ``docs/analysis/2026-12-07-model-native-execution-spec.md`` (MN-003,
MN-004). Profilen BESKRIVER hvad en route kan. Den ændrer ikke adfærd: intet
kald går gennem dette modul for at beslutte noget endnu.

Hvorfor laget findes: capability er i dag spredt og implicit — ``protocol:
"openai-chat"`` i ét katalog, thinking-mode i et andet modul, kontekstvinduet
gættet ud fra modelnavnet et tredje sted. Det gør det umuligt at sige hvilken
protokol en given route faktisk taler, og umuligt at feature-flagge pr.
provider uden at røre hvert kaldested.

To regler styrer indholdet:

1. **Ukendt er ``unknown``, ikke et gæt.** Spec'en kræver at capability afgøres
   fra verificeret route-metadata, ikke fra brand eller modelnavn alene. Et
   felt vi ikke kan bevise, sættes til ``unknown`` — et gæt der ser rigtigt ud
   er værre end en ærlig tomhed, fordi det bliver brugt som om det var målt.
2. **Ingen adfærdsændring.** Modulet læser kun; det skriver intet, slår intet
   op på netværket og kalder ingen model. Det er derfor sikkert at tage i brug
   før nogen kalder det.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Final

#: Versionen hæves når et FELT skifter betydning — ikke når en værdi ændrer sig.
#: Uden det kan en log-post ikke læses tilbage: «profil 1» må betyde det samme
#: i dag som for et halvt år siden.
PROFILE_VERSION: Final[int] = 1

#: Kanonisk schema-version for det værdilag profilen beskriver.
CANONICAL_SCHEMA_VERSION: Final[str] = "canonical-v1"

#: Hvor DeepSeek cacher per præfiks (se `cheap_provider_catalogue`). Versionen
#: beskriver ANTAGELSEN, så en ændret cache-politik kan ses i eftertid.
CACHE_POLICY_VERSION: Final[str] = "prefix-v1"

_API_FAMILIES: Final[dict[str, str]] = {
    "openai-chat": "chat-completions",
    "openai-chat-completions": "chat-completions",
    "chat-completions": "chat-completions",
    "openai-responses": "responses",
    "openai-codex-responses": "responses",
    "responses": "responses",
    "anthropic-messages": "messages",
    "messages": "messages",
    "ollama": "other",
    "ollama-chat": "other",
}

#: Kendte visible/runtime-adapter-protokoller for providere der ikke lever i
#: ``CHEAP_PROVIDER_DEFAULTS`` (fx lokal/cloud ``ollama``, ``github-copilot``
#: og DeepSeeks officielle Anthropic Messages-rute ``deepseek-official``).
_RUNTIME_ADAPTER_PROTOCOLS: Final[dict[str, str]] = {
    "ollama": "ollama",
    "github-copilot": "openai-chat",
    "deepseek-official": "anthropic-messages",
}

#: Protokoller der dokumenteret understoetter strukturerede native tool-kald
#: (inkl. Ollama /api/chat — se OllamaFollowupAdapter).
_NATIVE_TOOL_PROTOCOLS: Final[frozenset[str]] = frozenset({
    "openai-chat",
    "openai-chat-completions",
    "chat-completions",
    "openai-responses",
    "openai-codex-responses",
    "responses",
    "anthropic-messages",
    "messages",
    "ollama",
    "ollama-chat",
})

#: Kendte non-thinking model-aliaser paa en thinking-provider (fx DeepSeeks
#: dokumenterede compat-alias uden reasoning_content-krav).
_EXPLICIT_NON_THINKING_MODELS: Final[dict[str, frozenset[str]]] = {
    "deepseek": frozenset({"deepseek-chat"}),
}

#: Providere hvor HTTP-streaming er verificeret til IKKE at understoette
#: mid-stream resume (afbrudt stream kraever boundary-resample).
_NON_RESUMABLE_PROTOCOLS: Final[frozenset[str]] = frozenset({
    "openai-chat",
    "openai-chat-completions",
    "chat-completions",
    "openai-responses",
    "openai-codex-responses",
    "responses",
    "anthropic-messages",
    "messages",
    "ollama",
    "ollama-chat",
})


@dataclass(frozen=True)
class HarnessProfile:
    """En routes capability. ``unknown`` er en gyldig og hyppig værdi."""

    id: str
    version: int
    provider: str
    resolved_model: str
    api_family: str
    native_tools: str
    parallel_native: str
    ptc_presentation: str
    discovery: str
    reasoning_continuity: str
    max_context: int
    effort_policy: str
    canonical_schema_version: str
    cache_policy_version: str
    source: str
    # G3/MN-004 capability-felter til provider-adapter, kontinuitet og failover.
    # Default er ``unknown`` saa intet kaldested nogensinde faar et gaet.
    requires_reasoning_replay: str = "unknown"
    reasoning_field: str = "unknown"
    prompt_cache: str = "unknown"
    stream_resume: str = "unknown"
    tool_choice_none_honored: str = "unknown"
    usage_in_stream: str = "unknown"

    def as_dict(self) -> dict[str, Any]:
        """Logbar form — det der skrives ved request-dump og route-trace."""
        return asdict(self)

    def unresolved_for(self, *fields: str) -> tuple[str, ...]:
        """Returnér de udpegede capability-felter som profilen ikke kan afgoere."""
        missing: list[str] = []
        for name in fields:
            val = getattr(self, name, "unknown")
            if val in ("unknown", "", None):
                missing.append(name)
        return tuple(missing)


def _protocol_for(provider: str) -> tuple[str, str]:
    """(protocol, kilde) for provideren — katalogets eller runtime-adapterens angivelse."""
    provider_norm = str(provider or "").strip().lower()
    if not provider_norm:
        return "", ""
    try:
        from core.services.cheap_provider_catalogue import CHEAP_PROVIDER_DEFAULTS

        entry = CHEAP_PROVIDER_DEFAULTS.get(provider_norm)
        if isinstance(entry, dict):
            protocol = str(entry.get("protocol") or "").strip()
            if protocol:
                return protocol, "cheap_provider_catalogue"
    except Exception:  # noqa: BLE001 — kataloget kan ikke laeses; saa er svaret ukendt
        pass
    runtime_proto = _RUNTIME_ADAPTER_PROTOCOLS.get(provider_norm)
    if runtime_proto:
        return runtime_proto, "runtime_adapter"
    return "", ""


def _router_base_url(provider: str) -> str:
    """Base-URL fra provider-routerens registry — hvis provideren staar der."""
    try:
        from core.runtime.provider_router import load_provider_router_registry

        for entry in load_provider_router_registry().get("providers") or []:
            if not isinstance(entry, dict):
                continue
            if str(entry.get("provider") or "").strip().lower() == str(provider or "").strip().lower():
                return str(entry.get("base_url") or "").strip()
    except Exception:  # noqa: BLE001 — registret kan ikke laeses; ingen URL er et gyldigt svar
        pass
    return ""


def _reasoning_continuity(provider: str, model: str) -> str:
    """Bevarer route provider-native reasoning gennem tool-udvekslinger?

    ``native`` kraever at modellen FAKTISK kræver ``reasoning_content`` tilbage
    på tidligere assistant-ture — det er den betingelse ``er_thinking_model``
    maaler. Alt andet er ``unknown``: vi har ikke probet det.
    """
    try:
        from core.services.deepseek_modelnavne import er_thinking_model

        if er_thinking_model(model, provider=provider):
            return "native"
    except Exception:  # noqa: BLE001 — kan modulnavnene ikke laeses, er svaret ukendt
        pass
    return "unknown"


def _reasoning_replay_and_field(
    provider: str,
    model: str,
    protocol: str,
    api_family: str,
    reasoning_continuity: str,
) -> tuple[str, str]:
    """Afgoer (requires_reasoning_replay, reasoning_field) fra verificeret metadata.

    Regel: Ukendt er ``unknown``, aldrig et gaet. En ukendt model paa en
    thinking-provider (fx ``deepseek`` med ukendt modelnavn) forbliver
    ``unknown``; en kendt non-thinking protokol uden reasoning-replay-krav
    (fx ``ollama``, ``openai-codex``, eller standard ``chat-completions``
    providere uden thinking-krav) afgoeres deterministisk fra protokollen.
    """
    if reasoning_continuity == "native":
        if api_family == "chat-completions":
            return "required", "reasoning_content"
        if api_family == "messages":
            return "required", "thinking"
        return "required", "unknown"

    if protocol in ("ollama", "ollama-chat"):
        return "optional", "thinking"

    if api_family == "responses":
        return "not_required", "none"

    if api_family == "chat-completions":
        if provider == "deepseek":
            if model in _EXPLICIT_NON_THINKING_MODELS.get("deepseek", frozenset()):
                return "not_required", "none"
            # Ukendt model paa en thinking-provider: vi maa IKKE gaette om den
            # kraever reasoning_content eller ej.
            return "unknown", "unknown"
        return "not_required", "none"

    return "unknown", "unknown"


def _prompt_cache_and_usage(provider: str, protocol: str, api_family: str) -> tuple[str, str]:
    """Afgoer (prompt_cache, usage_in_stream) ud fra maalte egenskaber."""
    if provider in ("deepseek", "deepseek-official") and api_family in ("chat-completions", "messages"):
        return "prefix", "supported"
    if protocol in ("ollama", "ollama-chat") or api_family == "responses":
        return "unsupported", "unsupported"
    return "unknown", "unknown"


def _tool_choice_none_honored(provider: str, protocol: str) -> str:
    """Afgoer om ``tool_choice='none'`` er maalt til at blive adlydt."""
    if protocol in ("ollama", "ollama-chat"):
        return "unsupported"
    try:
        from core.services.finalize_tool_policy import behold_vaerktoejer_paa_finalize

        if behold_vaerktoejer_paa_finalize(provider):
            return "supported"
    except Exception:  # noqa: BLE001 — kan politikken ikke laeses, er svaret ukendt
        pass
    return "unknown"


def _max_context(provider: str, model: str) -> int:
    try:
        from core.services.model_context import model_context_window

        return int(model_context_window(provider, model) or 0)
    except Exception:  # noqa: BLE001 — uden maalt vindue er 0 det aerlige svar
        return 0


def resolve(provider: str, model: str) -> HarnessProfile:
    """Slå profilen op for en route. Ren laesning — ingen bivirkning.

    ``api_family`` er det baerende felt: det afgoer hvilken protokol en request
    skal bygges i, og det er praecis det der i dag ikke kan aflaeses ét sted.
    """
    provider_norm = str(provider or "").strip().lower()
    model_norm = str(model or "").strip()
    protocol, source = _protocol_for(provider_norm)
    api_family = _API_FAMILIES.get(protocol, "unknown")
    # Tool-discovery er statisk i dag: hele registret sendes hver gang. Det er
    # ikke en paastand om at det er optimalt — kun om hvad der sker nu.
    known_tool_protocol = protocol in _NATIVE_TOOL_PROTOCOLS
    rc_state = _reasoning_continuity(provider_norm, model_norm)
    req_replay, rc_field = _reasoning_replay_and_field(
        provider_norm, model_norm, protocol, api_family, rc_state,
    )
    prompt_cache, usage_in_stream = _prompt_cache_and_usage(
        provider_norm, protocol, api_family,
    )
    stream_resume = "unsupported" if protocol in _NON_RESUMABLE_PROTOCOLS else "unknown"
    tool_choice_none = _tool_choice_none_honored(provider_norm, protocol)
    return HarnessProfile(
        id=f"{provider_norm}:{model_norm}" if provider_norm else f"?:{model_norm}",
        version=PROFILE_VERSION,
        provider=provider_norm,
        resolved_model=model_norm,
        api_family=api_family,
        native_tools="supported" if known_tool_protocol else "unknown",
        # Ingen probe har maalt parallelle native kald. Et «supported» her ville
        # vaere en antagelse der senere blev citeret som en maaling.
        parallel_native="unknown",
        # PTC-runtimen er ikke bygget (G4). At sige andet ville love G4 i en
        # profil der beskriver G3's nu.
        ptc_presentation="none",
        discovery="static" if known_tool_protocol else "unknown",
        reasoning_continuity=rc_state,
        max_context=_max_context(provider_norm, model_norm),
        effort_policy="unknown",
        canonical_schema_version=CANONICAL_SCHEMA_VERSION,
        cache_policy_version=CACHE_POLICY_VERSION,
        source=source or "ukendt",
        requires_reasoning_replay=req_replay,
        reasoning_field=rc_field,
        prompt_cache=prompt_cache,
        stream_resume=stream_resume,
        tool_choice_none_honored=tool_choice_none,
        usage_in_stream=usage_in_stream,
    )


def build_harness_profile_surface() -> dict[str, Any]:
    """Mission Control-surface: hvilke routes kender vi, og hvad ved vi ikke?"""
    routes: list[dict[str, Any]] = []
    try:
        from core.services.cheap_provider_catalogue import CHEAP_PROVIDER_DEFAULTS

        for name, entry in CHEAP_PROVIDER_DEFAULTS.items():
            if not isinstance(entry, dict):
                continue
            for model in entry.get("static_models") or []:
                routes.append(resolve(str(name), str(model)).as_dict())
    except Exception as exc:  # noqa: BLE001 — surface skal melde aarsagen, ikke kaste
        return {
            "mode": "harness-profile", "active": False,
            "reason": f"{type(exc).__name__}: {exc}"[:300],
            "signals": {}, "summary": "profil-laget kan ikke laeses",
        }
    unknown_family = sum(1 for r in routes if r["api_family"] == "unknown")
    return {
        "mode": "harness-profile", "active": True,
        "signals": {
            "profile_version": PROFILE_VERSION,
            "routes": len(routes),
            "api_family_unknown": unknown_family,
            "parallel_native_measured": sum(1 for r in routes if r["parallel_native"] != "unknown"),
            "ptc_enabled": sum(1 for r in routes if r["ptc_presentation"] != "none"),
            "base_url_resolved": sum(1 for r in routes if _router_base_url(r["provider"])),
        },
        "summary": (
            f"{len(routes)} routes; {unknown_family} med ukendt api-family; "
            "parallel_native og ptc er ikke maalt — det er G4"
        ),
    }
