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
    "responses": "responses",
    "anthropic-messages": "messages",
    "messages": "messages",
    "ollama": "other",
    "ollama-chat": "other",
}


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

    def as_dict(self) -> dict[str, Any]:
        """Logbar form — det der skrives ved request-dump og route-trace."""
        return asdict(self)


def _protocol_for(provider: str) -> tuple[str, str]:
    """(protocol, kilde) for provideren — katalogets egen angivelse."""
    try:
        from core.services.cheap_provider_catalogue import CHEAP_PROVIDER_DEFAULTS

        entry = CHEAP_PROVIDER_DEFAULTS.get(str(provider or "").strip().lower())
        if isinstance(entry, dict):
            protocol = str(entry.get("protocol") or "").strip()
            if protocol:
                return protocol, "cheap_provider_catalogue"
    except Exception:  # noqa: BLE001 — kataloget kan ikke laeses; saa er svaret ukendt
        pass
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
    known_family = api_family in ("chat-completions", "responses", "messages")
    return HarnessProfile(
        id=f"{provider_norm}:{model_norm}" if provider_norm else f"?:{model_norm}",
        version=PROFILE_VERSION,
        provider=provider_norm,
        resolved_model=model_norm,
        api_family=api_family,
        native_tools="supported" if known_family else "unknown",
        # Ingen probe har maalt parallelle native kald. Et «supported» her ville
        # vaere en antagelse der senere blev citeret som en maaling.
        parallel_native="unknown",
        # PTC-runtimen er ikke bygget (G4). At sige andet ville love G4 i en
        # profil der beskriver G3's nu.
        ptc_presentation="none",
        discovery="static" if known_family else "unknown",
        reasoning_continuity=_reasoning_continuity(provider_norm, model_norm),
        max_context=_max_context(provider_norm, model_norm),
        effort_policy="unknown",
        canonical_schema_version=CANONICAL_SCHEMA_VERSION,
        cache_policy_version=CACHE_POLICY_VERSION,
        source=source or "ukendt",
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
