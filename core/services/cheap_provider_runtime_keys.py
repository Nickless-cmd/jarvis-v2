"""Udbydere hvis ejer-nøgle bor i `runtime.json` — ikke i auth-profil-arkivet.

De fleste cheap-lane-udbydere henter deres nøgle gennem `get_provider_credentials`
(en fil pr. profil). Nogle få har i stedet ÉN delt ejer-nøgle i `runtime.json`,
fordi de ikke er per-bruger: HuggingFace-tokenet deles med `hf_connector`, og
xkiro-nøglen lagde Bjørn samme sted.

Det her er ikke en detalje man kan nøjes med at rette ét sted. Nøglen skal
bruges TO steder — i `provider_auth_ready()` (ellers markeres udbyderen som
ikke-klar og kommer aldrig i puljen) og i credential-opslaget ved dispatch
(ellers rejses `auth-not-ready` selvom nøglen findes). Da HuggingFace blev
tilføjet, blev begge steder skrevet i hånden; ved den anden udbyder ville det
være to kopier mere. Derfor ét sted med et navn.

Boy-Scout-udskillelse 7/9-2026: `cheap_provider_runtime_adapters` var 2.021
linjer. `_huggingface_runtime_token` re-eksporteres derfra, så eksisterende
kaldere og tests virker uændret.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

# BEMÆRK: kataloget har en `auth_kind: "runtime-key"` på arko. Den er en
# ETIKET — grep finder den ét sted, og ingen kode læser den; arkos nøgle
# håndteres af et hårdkodet særtilfælde i `provider_auth_ready`. Den er altså
# ikke den mekanisme man tror når man ser den. Dette kort ER mekanismen.
# Arko er bevidst ikke flyttet herind: den har sin egen `is_configured()` med
# mere end en nøgle at tjekke, og at rive den om ville være en anden opgave.
#
# provider → (nøgle i runtime.json, env-override)
RUNTIME_KEY_PROVIDERS: dict[str, tuple[str, str]] = {
    "huggingface": ("huggingface_token", "HUGGINGFACE_TOKEN"),
    "xkiro": ("xkiro_api_key", "XKIRO_API_KEY"),
    "llm7": ("llm7_api_key", "LLM7_API_KEY"),
    "dahl": ("dahl_api_key", "DAHL_API_KEY"),
    "tokenharbor": ("tokenharbor_api_key", "JARVIS_TOKENHARBOR_API_KEY"),
    "inception": ("inception_api_key", "INCEPTION_API_KEY"),
    "poolside": ("poolside_api_key", "POOLSIDE_API_KEY"),
    "chatanywhere": ("chatanywhere_api_key", "CHATANYWHERE_API_KEY"),
    "internlm": ("internlm_api_key", "INTERNLM_API_KEY"),
    "agnes": ("agnes_api_key", "AGNES_API_KEY"),
    "orcarouter": ("orcarouter_api_key", "ORCAROUTER_API_KEY"),
    "meganova": ("meganova_api_key", "MEGANOVA_API_KEY"),
    # 26/9-2026 — Bjørns egne konti. Nøglerne bor KUN i runtime.json på CT105.
    "nscale": ("nscale_api_key", "NSCALE_API_KEY"),
    "airforce": ("airforce_api_key", "AIRFORCE_API_KEY"),
    "chinaapi": ("chinaapi_api_key", "CHINAAPI_API_KEY"),
    # Samme konto, samme nøgle — kun routing-niveauet er forskelligt.
    "chinaapi-premium": ("chinaapi_api_key", "CHINAAPI_API_KEY"),
    "tuzi": ("tuzi_api_key", "TUZI_API_KEY"),
    "fujcloud": ("fujcloud_api_key", "FUJCLOUD_API_KEY"),
    "freeai": ("freeai_api_key", "FREEAI_API_KEY"),
    "gonkarouter": ("gonkarouter_api_key", "GONKAROUTER_API_KEY"),
    # 22/12-2026 — tre gratis-udbydere fundet via FreeLLMAPI + OmniRoute.
    "kenari": ("kenari_api_key", "KENARI_API_KEY"),
    "plugsky": ("plugsky_api_key", "PLUGSKY_API_KEY"),
    "meldport": ("meldport_api_key", "MELDPORT_API_KEY"),
    "routeway": ("routeway_api_key", "ROUTEWAY_API_KEY"),
    "septor": ("septor_api_key", "SEPTOR_API_KEY"),
    "sealion": ("sealion_api_key", "SEALION_API_KEY"),
}


def runtime_owner_key(provider: str) -> str:
    """Den delte ejer-nøgle for `provider`, eller "" hvis den ikke findes.

    Tom streng frem for en undtagelse: en manglende nøgle betyder «udbyderen er
    ikke klar», ikke «systemet er i stykker». Cheap-lane skal kunne køre videre
    på de andre udbydere.
    """
    par = RUNTIME_KEY_PROVIDERS.get(str(provider or "").strip())
    if not par:
        return ""
    navn, env = par
    try:
        from core.runtime.secrets import read_runtime_key
        return str(read_runtime_key(navn, env_override=env) or "").strip()
    except Exception:
        logger.debug("runtime_owner_key(%s): kunne ikke læse %s", provider, navn, exc_info=True)
        return ""


def has_runtime_owner_key(provider: str) -> bool:
    """Bruges af readiness. Adskilt fra `runtime_owner_key` så kaldere ikke
    kommer til at logge eller sammenligne på selve nøglen."""
    return bool(runtime_owner_key(provider))
