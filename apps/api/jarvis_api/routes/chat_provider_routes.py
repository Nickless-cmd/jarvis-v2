"""Chat provider selection and model discovery routes."""

from fastapi import APIRouter, HTTPException
from . import chat as _chat

early_router = APIRouter()
late_router = APIRouter()


def _resolve_visible_target(uid: str | None, provider_choice: str, model: str) -> tuple[str, str]:
    """Rolle-bevidst (provider, model)-override for en visible-run.

    - member → ALTID ollama + deepseek-v4.1-flash:cloud (eller -pro:cloud hvis
      model'en indeholder "pro"). provider_choice ignoreres (kan ikke eskalere).
    - owner  → honorér provider_choice ("deepseek"|"ollama") + valgfri model.
      Tom/ukendt provider_choice → ("","") = fald tilbage til global config.

    Returnerer ("","") når der ikke skal overrides (global config bruges).
    Ingen uid = lokal/owner-konvention (matcher cowork _role_owner).
    """
    role = "owner"
    if uid:
        try:
            from core.identity.users import find_user_by_discord_id
            u = find_user_by_discord_id(str(uid))
            role = (getattr(u, "role", "") or "member") if u else "member"
        except Exception:
            role = "member"
    if role != "owner":
        is_pro = "pro" in (model or "").lower()
        return ("ollama", "deepseek-v4-pro:cloud" if is_pro else "deepseek-v4.1-flash:cloud")
    # Owner: honorér ENHVER visible-klar provider (2026-06-13 — udvidet fra
    # kun deepseek/ollama). Den valgte (provider, model) sendes igennem som
    # override; tom provider → global config. Backenden kan eksekvere alle
    # providers i _VISIBLE_CAPABLE_PROVIDERS (openai-compat + ollama/copilot/codex).
    prov = (provider_choice or "").strip().lower()
    if not prov:
        return ("", "")
    m = (model or "").strip()
    if not m:
        if prov == "ollama":
            m = "deepseek-v4.1-flash:cloud"
        elif prov == "deepseek":
            from core.runtime.settings import load_settings
            m = load_settings().visible_model_name
    # MIDLERTIDIG bro (2026-06-21): desk-composer-regression viser kun gpt-4/gpt-4.1
    # for github-copilot — begge cappet til ~12k kontekst, kan IKKE rumme Jarvis'
    # ~130k prompt → HTTP 400. Substituér disse små Copilot-modeller til den globale
    # store model (fx gpt-5-mini) indtil composer-vælgeren viser hele kataloget igen.
    if prov in ("github-copilot", "copilot") and m.lower().startswith("gpt-4"):
        from core.runtime.settings import load_settings as _ls_bridge
        _big = (_ls_bridge().visible_model_name or "").strip()
        if _big and not _big.lower().startswith("gpt-4"):
            m = _big
    return (prov, m)


#: De baner en model skal ligge i for at høre hjemme i CHAT-vælgeren.
#:
#: Målt på CT105 28/9-2026: registret har 238 poster fordelt på fem baner —
#: `cheap` 209, `visible` 12, `local` 10, `coding` 6, `inner_enrichment` 1.
#: Vælgeren viste 99 modeller fra 21 udbydere, fordi den kun spurgte «er
#: providerens credentials klar?» og ikke «hvilken bane hører modellen til».
#: Cheap-lane er til swarm og council — aihubmix, kilo, reka, requesty,
#: xkiro, internlm … De kan køre, men de er ikke dem man taler med.
#:
#: Bjørn 28/9-2026: «den skal kun vise dem der faktisk er tilgængelige i
#: visible lane».
#:
#: `local` er med fordi det ER den synlige banes lokale halvdel: ollama,
#: inklusive `:cloud`-modellerne, og det er dem desks composer er låst til.
#: `coding` og `inner_enrichment` er andre arbejdsgange og hører ikke til.
SYNLIGE_BANER = frozenset({"visible", "local"})


def _visible_capable_providers() -> set[str]:
    """Providers som stream_visible_model faktisk kan eksekvere til chat."""
    try:
        from core.services.cheap_provider_runtime import _OPENAI_COMPATIBLE_PROVIDERS
        base = set(_OPENAI_COMPATIBLE_PROVIDERS)
    except Exception:
        base = {"groq", "nvidia-nim", "openrouter", "mistral", "sambanova", "opencode", "deepseek"}
    return base | {"ollama", "github-copilot", "openai-codex"}


def _list_visible_providers_sync() -> list[dict]:
    """{id, models[]} for hver visible-klar provider med enabled modeller i
    provider_router. Ollama suppleres med den live /api/tags-liste."""
    capable = _chat._visible_capable_providers()
    by_provider: dict[str, list[str]] = {}
    try:
        from core.runtime.provider_router import load_provider_router_registry
        reg = load_provider_router_registry() or {}
        for m in reg.get("models", []) or []:
            if not isinstance(m, dict):
                continue
            prov = str(m.get("provider") or "").strip()
            mdl = str(m.get("model") or "").strip()
            if (prov in capable and mdl and m.get("enabled")
                    and str(m.get("lane") or "") in _chat.SYNLIGE_BANER):
                by_provider.setdefault(prov, [])
                if mdl not in by_provider[prov]:
                    by_provider[prov].append(mdl)
    except Exception:
        pass
    # Ollama: merge live container-liste (modeller pulles løbende).
    try:
        live = _chat._list_ollama_models_sync()
        ol = by_provider.setdefault("ollama", [])
        for mdl in live:
            if mdl and mdl not in ol:
                ol.append(mdl)
    except Exception:
        pass
    # Readiness-filter: vis KUN providers der reelt er auth-klare for den
    # synlige lane (undgå tavse run-fejl). De cheap-only providers (groq,
    # mistral...) er IKKE klar under visible-profilen → udelades fra chat-
    # vælgeren (de er til swarm/council). copilot tjekkes mod den profil der
    # faktisk har dens creds (kan ligge under "copilot", ikke "default").
    try:
        from core.runtime.provider_router import _credentials_ready
        from core.runtime.settings import load_settings
        prof = (load_settings().visible_auth_profile or "default")
        ready: set[str] = {"ollama"}
        for p in list(by_provider):
            try:
                if _credentials_ready(provider=p, auth_profile=prof):
                    ready.add(p)
            except Exception:
                pass
        if "github-copilot" in by_provider:
            try:
                from core.auth.profiles import get_provider_state
                from core.services.visible_model import _resolve_copilot_profile
                rp = _resolve_copilot_profile(prof)
                if get_provider_state(profile=rp, provider="github-copilot") is not None:
                    ready.add("github-copilot")
            except Exception:
                pass
        by_provider = {p: ms for p, ms in by_provider.items() if p in ready}
    except Exception:
        pass
    # github-copilot: kun gpt-4o-familien virker via /chat/completions-stien
    # (verificeret 2026-06-13). claude-* kræver plan-enablement; gpt-5.x kræver
    # /responses-endpointet — begge fejler tavst. Filtrér til det der virker, så
    # vælgeren ikke tilbyder døde modeller. (GPT-5.x: brug openai-codex i stedet.)
    if "github-copilot" in by_provider:
        working = [m for m in by_provider["github-copilot"] if "gpt-4o" in m.lower()]
        if working:
            by_provider["github-copilot"] = working
        else:
            by_provider.pop("github-copilot", None)
    return [{"id": p, "models": sorted(ms)} for p, ms in sorted(by_provider.items()) if ms]


def _list_ollama_models_sync() -> list[str]:
    import json as _json
    import urllib.request as _ur
    with _ur.urlopen("http://127.0.0.1:11434/api/tags", timeout=5) as r:
        data = _json.loads(r.read().decode("utf-8"))
    return [m.get("name") for m in data.get("models", []) if m.get("name")]


@early_router.get("/ollama-models")
async def chat_ollama_models() -> dict:
    """Tilgængelige ollama-modeller på containeren (OWNER-only).

    Bruges af composer'ens dynamiske model-vælger så owner kan teste nye
    modeller efterhånden som de pulles. Members ser den aldrig (UI-gated +
    server-gated). Blokerende urlopen → asyncio.to_thread (--workers 1).
    """
    import asyncio
    from core.identity.workspace_context import current_user_id
    uid = current_user_id() or None
    if uid:
        from core.identity.users import find_user_by_discord_id
        u = find_user_by_discord_id(str(uid))
        if not u or getattr(u, "role", "") != "owner":
            raise HTTPException(status_code=403, detail="owner only")
    try:
        models = await asyncio.to_thread(_chat._list_ollama_models_sync)
        return {"models": models}
    except Exception as exc:
        return {"models": [], "error": str(exc)[:200]}


@late_router.get("/visible-providers")
async def chat_visible_providers() -> dict:
    """Alle visible-klare providers + deres modeller (OWNER-only).

    Lader composeren eksponere hele paletten (groq, mistral, gemini-via-compat,
    nvidia-nim, openrouter, sambanova, opencode, deepseek, ollama, github-
    copilot...) i stedet for kun deepseek/ollama. Blokerende I/O → to_thread.
    """
    import asyncio
    from core.identity.workspace_context import current_user_id
    uid = current_user_id() or None
    if uid:
        from core.identity.users import find_user_by_discord_id
        u = find_user_by_discord_id(str(uid))
        if not u or getattr(u, "role", "") != "owner":
            raise HTTPException(status_code=403, detail="owner only")
    try:
        providers = await asyncio.to_thread(_chat._list_visible_providers_sync)
        return {"providers": providers}
    except Exception as exc:
        return {"providers": [], "error": str(exc)[:200]}


