"""Self-profile-route for cowork command center (spec §4.1 Account).

Enhver autentificeret bruger kan hente SIN EGEN profil-projektion — modsat
routes/users.py som er owner-only (/api/users/{id}). Privatlivs-reglen: en
bruger ser kun sig selv; ingen cross-bruger-opslag her.
"""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any, Callable

from fastapi import APIRouter, Body, HTTPException, Request

from core.identity import user_db
from core.identity.workspace_context import current_context_snapshot
from core.services import quota_store

router = APIRouter(prefix="/account", tags=["account"])


def build_account_profile(
    user_id: str,
    *,
    get_user: Callable[[str], dict[str, Any] | None],
    get_tier: Callable[[str], str],
    is_google_linked: Callable[[str], bool] | None = None,
    get_identity_role: Callable[[str], str | None] | None = None,
    get_identity_name: Callable[[str], str | None] | None = None,
) -> dict[str, Any]:
    """Ren projektion — testbar uden HTTP. Owner (uid='') har ingen række.

    get_identity_name: visningsnavn fra users.json. Profilen havde intet navn,
    kun en email der ofte er tom — så indstillings-hovedet kunne ikke svare på
    «hvis konto er det her?». Navnet står i users.json og koster ét opslag.

    get_identity_role: fallback-rolle fra users.json (samme kilde som whoami).
    Nødvendig fordi users.json-only brugere (fx owner Bjørn) IKKE står i
    SQLite-user-tabellen → get_user gav {} → rollen defaultede fejlagtigt til
    'member'. Vi konsulterer derfor identitets-laget når SQLite-rækken mangler.
    """
    linked = bool(is_google_linked(user_id)) if is_google_linked else False
    name = (get_identity_name(user_id) if get_identity_name else None) or ""
    if not user_id:
        return {
            "user_id": "",
            "name": name,
            "email": "",
            "email_verified": True,
            "language": "da",
            "role": "owner",
            "tier": get_tier("") or "owner",
            "google_linked": linked,
        }
    row = get_user(user_id) or {}
    role = row.get("role") or (get_identity_role(user_id) if get_identity_role else None) or "member"
    return {
        "user_id": user_id,
        "name": name or (row.get("name") or ""),
        "email": row.get("email", "") or "",
        "email_verified": bool(row.get("email_verified")),
        "language": row.get("language") or "da",
        "role": role,
        "tier": get_tier(user_id) or (row.get("tier") or "free"),
        "google_linked": linked,
    }


def _identity_name(user_id: str) -> str | None:
    """Visningsnavn fra users.json — None hvis ukendt."""
    try:
        from core.identity.users import find_user_by_discord_id
        u = find_user_by_discord_id(str(user_id))
        return getattr(u, "name", None) if u else None
    except Exception:
        return None


def _identity_role(user_id: str) -> str | None:
    """Rolle fra users.json (samme opslag som whoami) — None hvis ukendt."""
    try:
        from core.identity.users import find_user_by_discord_id
        u = find_user_by_discord_id(str(user_id))
        return getattr(u, "role", None) if u else None
    except Exception:
        return None


@router.get("/me")
async def account_me() -> dict[str, Any]:
    """Self-scope profil-projektion for den aktuelle bruger (owner → uid='').

    Slår context-user'en op via build_account_profile med user_db/quota_store/
    identitets-rolle som kilder. Returnerer profil-dict."""
    snap = current_context_snapshot()
    user_id = snap.get("user_id") or ""
    profile = await asyncio.to_thread(
        build_account_profile,
        user_id,
        get_user=user_db.get_user,
        get_tier=quota_store.get_tier,
        is_google_linked=user_db.has_google_link,
        get_identity_role=_identity_role,
        get_identity_name=_identity_name,
    )
    if workspace := snap.get("workspace"):
        from core.context.output_language import language_for_workspace
        profile["language"] = await asyncio.to_thread(language_for_workspace, workspace)
    return profile


_QUOTA_KINDS = ("chat", "code", "cowork", "agent")


def build_quota_overview(
    user_id: str,
    *,
    check_quota: Callable[[str, str], dict[str, Any]],
) -> dict[str, Any]:
    """Self-scope kvote-overblik: tier + forbrug pr. type. Ren — testbar uden HTTP."""
    items: list[dict[str, Any]] = []
    tier = ""
    for kind in _QUOTA_KINDS:
        q = check_quota(user_id, kind) or {}
        tier = tier or str(q.get("tier") or "")
        items.append({
            "kind": kind,
            "used": int(q.get("used") or 0),
            "limit": q.get("limit"),  # None = ubegrænset
            "remaining": q.get("remaining"),
            "warn": bool(q.get("warn")),
        })
    return {"tier": tier or "free", "items": items}


_VALID_LANGUAGES = ("da", "en", "auto")


@router.patch("/language")
async def account_set_language(payload: dict = Body(default={})) -> dict[str, Any]:
    """Self-scope sprogvalg, også for legacy-konti uden en users-række."""
    lang = str((payload or {}).get("language") or "").strip().lower()
    if lang not in _VALID_LANGUAGES:
        return {"status": "error", "error": f"sprog skal være en af {_VALID_LANGUAGES}"}
    snap = current_context_snapshot()
    user_id = snap.get("user_id") or ""
    saved = await asyncio.to_thread(user_db.set_language, user_id, lang) if user_id else False
    if not saved:
        from core.context.output_language import set_workspace_language
        workspace = snap.get("workspace") or ""
        if not workspace:
            raise HTTPException(status_code=409, detail="Account workspace unavailable")
        await asyncio.to_thread(set_workspace_language, workspace, lang)
    return {"status": "ok", "language": lang}


def _summarize_dir(path) -> tuple[int, int]:
    """(antal filer, samlede bytes) under path. Manglende mappe → (0, 0)."""
    from pathlib import Path
    p = Path(path)
    if not p.exists():
        return (0, 0)
    files = 0
    total = 0
    for f in p.rglob("*"):
        try:
            if f.is_file():
                files += 1
                total += f.stat().st_size
        except OSError:
            continue
    return (files, total)


def build_workspace_overview(
    user_id: str,
    *,
    ws_dir: Callable[[str], Any],
    should_encrypt: Callable[[str], bool],
    is_trusted: Callable[..., bool],
) -> dict[str, Any]:
    """Self-scope workspace-overblik: fil-antal, disk-forbrug, kryptering, trust."""
    d = ws_dir(user_id)
    files, total = _summarize_dir(d)
    return {
        "path_name": getattr(d, "name", str(d)),
        "files": files,
        "disk_bytes": total,
        "encrypted": bool(should_encrypt(user_id)),
        "trusted": bool(is_trusted(user_id, "code", str(d))),
    }


@router.get("/workspace")
async def account_workspace() -> dict[str, Any]:
    """Self-scope workspace-overblik for den aktuelle bruger: fil-antal, disk-
    forbrug, kryptering og trust via build_workspace_overview."""
    snap = current_context_snapshot()
    user_id = snap.get("user_id") or ""
    from core.runtime.workspace_paths import workspace_dir
    from core.services.workspace_crypto import should_encrypt
    from core.services.workspace_trust import is_trusted
    return await asyncio.to_thread(
        build_workspace_overview,
        user_id,
        ws_dir=workspace_dir,
        should_encrypt=should_encrypt,
        is_trusted=is_trusted,
    )


def build_memory_overview(
    user_id: str,
    *,
    ws_dir: Callable[[str], Any],
    read_text: Callable[[Any], str | None],
    recent_sensory: Callable[[], list[dict[str, Any]]],
    brain_count: Callable[[], int],
) -> dict[str, Any]:
    """Self-scope memory-overblik: MEMORY.md + USER.md (afkortet) + seneste
    sansninger + brain-antal. Privatliv: alt scopet til den aktuelle bruger."""
    d = ws_dir(user_id)
    memory_md = read_text(d / "MEMORY.md") or ""
    user_md = read_text(d / "USER.md") or ""
    # Tidsstempel (24/10-2026): fladen kunne vise INDHOLDET men ikke sige hvor
    # gammelt det var — så en note fra juli så lige så aktuel ud som en fra i går.
    # Vi rapporterer filens mtime, som er det tidspunkt indholdet sidst blev rørt.
    def _mtime(p: Any) -> str | None:
        try:
            import datetime as _dt
            return _dt.datetime.fromtimestamp(
                p.stat().st_mtime, _dt.UTC
            ).isoformat().replace("+00:00", "Z")
        except Exception:  # filen kan mangle — så er der intet tidsstempel
            return None

    try:
        from core.runtime.db_memory_suppressions import list_active
        undertrykt = list_active(user_id=user_id)
    except Exception:  # tabellen kan mangle foer foerste brug
        undertrykt = []
    return {
        "memory_md": memory_md[:8000],
        "user_md": user_md[:8000],
        "recent_sensory": recent_sensory(),
        "brain_count": brain_count(),
        "memory_updated_at": _mtime(d / "MEMORY.md"),
        "user_updated_at": _mtime(d / "USER.md"),
        "suppressions": undertrykt,
    }


@router.get("/memory")
async def account_memory() -> dict[str, Any]:
    """Self-scope memory-overblik for den aktuelle bruger: MEMORY.md + USER.md
    (afkortet), seneste sansninger og brain-antal via build_memory_overview."""
    snap = current_context_snapshot()
    user_id = snap.get("user_id") or ""

    def _assemble() -> dict[str, Any]:
        from core.runtime.db_private_brain import list_private_brain_records
        from core.runtime.db_sensory import list_sensory_memories
        from core.runtime.workspace_paths import workspace_dir
        from core.services.workspace_crypto import read_text_for_path
        return build_memory_overview(
            user_id,
            ws_dir=workspace_dir,
            read_text=lambda p: read_text_for_path(str(p)),
            recent_sensory=lambda: list_sensory_memories(limit=5),
            brain_count=lambda: len(list_private_brain_records(limit=500)),
        )

    return await asyncio.to_thread(_assemble)


@router.post("/memory/suppress")
async def account_memory_suppress(body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """«Don't mention this again» — undertryk et emne for den aktuelle bruger.

    Det er en FILTER, ikke en sletning: intet gaar tabt, og den kan ophaeves.
    """
    snap = current_context_snapshot()
    user_id = snap.get("user_id") or ""
    emne = str(body.get("emne") or "").strip()
    if not emne:
        raise HTTPException(status_code=400, detail="emne er paakraevet")
    from core.runtime.db_memory_suppressions import suppress

    return await asyncio.to_thread(
        suppress, user_id=user_id, emne=emne, grund=str(body.get("grund") or "")
    )


@router.delete("/memory/suppress/{suppression_id}")
async def account_memory_unsuppress(suppression_id: str) -> dict[str, Any]:
    """Ophaeve en undertrykkelse. Raekken bevares med `lifted_at` sat."""
    snap = current_context_snapshot()
    user_id = snap.get("user_id") or ""
    from core.runtime.db_memory_suppressions import lift

    r = await asyncio.to_thread(lift, user_id=user_id, suppression_id=suppression_id)
    if r.get("status") == "error":
        raise HTTPException(status_code=404, detail=r.get("error") or "ikke fundet")
    return r


@router.get("/memory/search")
async def account_memory_search(q: str = "") -> dict[str, Any]:
    """Søg i sanse-hukommelsen efter query-strengen `q` (max 20 hits). Tom query
    → tom resultatliste. Returnerer {"results": [...]}."""
    query = (q or "").strip()
    if not query:
        return {"results": []}
    from core.runtime.db_sensory import search_sensory_memories
    results = await asyncio.to_thread(search_sensory_memories, query=query, limit=20)
    return {"results": results}


def _current_role(user_id: str) -> str:
    if not user_id:
        return "owner"
    try:
        from core.identity.users import find_user_by_discord_id
        u = find_user_by_discord_id(user_id)
        return getattr(u, "role", "member") or "member"
    except Exception:
        return "member"


def build_permissions_overview(
    role: str,
    *,
    allowed_tools: Callable[..., Any],
) -> dict[str, Any]:
    """Tool-adgangs-matrix pr. mode for en rolle. Owner → 'all' (sentinel er ikke
    iterérbar); member → sorteret liste."""
    modes: list[dict[str, Any]] = []
    for mode in ("chat", "code", "cowork"):
        perm = allowed_tools(role=role, mode=mode)
        try:
            tools = sorted(perm)
            is_all = False
        except TypeError:
            tools = []
            is_all = True
        modes.append({"mode": mode, "all": is_all, "tools": tools})
    return {"role": role, "modes": modes}


@router.get("/permissions")
async def account_permissions() -> dict[str, Any]:
    """Tool-adgangs-matrix pr. mode for den aktuelle brugers rolle, plus
    computer_use_enabled-flaget. Bygget via build_permissions_overview."""
    snap = current_context_snapshot()
    user_id = snap.get("user_id") or ""
    role = _current_role(user_id)
    from core.services.computer_use_policy import computer_use_enabled
    from core.services.permission_engine import allowed_tools
    ov = await asyncio.to_thread(build_permissions_overview, role, allowed_tools=allowed_tools)
    ov["computer_use_enabled"] = bool(computer_use_enabled(user_id))
    return ov


@router.patch("/computer-use")
async def account_set_computer_use(payload: dict = Body(default={})) -> dict[str, Any]:
    """Slå computer-use til/fra for den aktuelle bruger. Body: {enabled: bool}.
    Delegerer til set_computer_use og returnerer dens resultat."""
    enabled = bool((payload or {}).get("enabled"))
    snap = current_context_snapshot()
    user_id = snap.get("user_id") or ""
    from core.services.computer_use_policy import set_computer_use
    return await asyncio.to_thread(set_computer_use, user_id, enabled)


def build_jarvis_overview(*, lane_targets: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    """Model pr. lane (§4.2). Read-only projektion af provider-router-targets."""
    targets = lane_targets() or {}
    lanes = []
    for lane, t in targets.items():
        lanes.append({
            "lane": lane,
            "provider": t.get("provider"),
            "model": t.get("model"),
            "active": bool(t.get("active")),
            "credentials_ready": bool(t.get("credentials_ready")),
        })
    return {"lanes": lanes}


@router.get("/jarvis")
async def account_jarvis() -> dict[str, Any]:
    """Owner-only: model pr. lane + visible-lane-valgmuligheder (§4.2). Ikke-owner
    → 403. Read-only projektion af provider-router-targets."""
    snap = current_context_snapshot()
    user_id = snap.get("user_id") or ""
    if _current_role(user_id) != "owner":
        raise HTTPException(status_code=403, detail="Jarvis-indstillinger er kun for owner")
    from core.runtime.provider_router import (
        list_provider_router_targets,
        provider_router_lane_targets,
    )

    def _assemble() -> dict[str, Any]:
        ov = build_jarvis_overview(lane_targets=provider_router_lane_targets)
        opts = list_provider_router_targets(lane="visible")
        ov["visible_options"] = [
            {"provider": o.get("provider"), "model": o.get("model")} for o in opts
        ]
        return ov

    return await asyncio.to_thread(_assemble)


@router.post("/jarvis/visible-model")
async def account_set_visible_model(payload: dict = Body(default={})) -> dict[str, Any]:
    """Owner-only: vælg provider/model for visible-lane. Body: {provider, model}.
    Ikke-owner → 403; ukendt/ugyldig provider+model → error. Validerer mod
    router-targets før select_main_agent_target kaldes."""
    snap = current_context_snapshot()
    user_id = snap.get("user_id") or ""
    if _current_role(user_id) != "owner":
        raise HTTPException(status_code=403, detail="model-valg er kun for owner")
    provider = str((payload or {}).get("provider") or "").strip()
    model = str((payload or {}).get("model") or "").strip()
    if not provider or not model:
        return {"status": "error", "error": "provider og model er påkrævet"}
    import core.runtime.provider_router as pr

    def _apply() -> dict[str, Any]:
        opts = pr.list_provider_router_targets(lane="visible")
        valid = any(str(o.get("provider")) == provider and str(o.get("model")) == model for o in opts)
        if not valid:
            return {"status": "error", "error": "ukendt provider/model for visible-lane"}
        pr.select_main_agent_target(provider=provider, model=model)
        return {"status": "ok", "provider": provider, "model": model}

    return await asyncio.to_thread(_apply)


def build_apps_overview(
    *,
    available: Callable[[], list[Any]],
    get_status: Callable[[str], dict[str, Any]],
) -> dict[str, Any]:
    """Connectede apps (§4.5) = plugin-registry filtreret til kind='connector'.
    Selve connector-implementationerne (Gmail/Calendar/GitHub OAuth) er separate
    moduler der registrerer sig — her er management-fladen."""
    apps = []
    for m in available() or []:
        if getattr(m, "kind", "") != "connector":
            continue
        st = get_status(getattr(m, "plugin_id", "")) or {}
        apps.append({
            "plugin_id": getattr(m, "plugin_id", ""),
            "name": getattr(m, "name", ""),
            "status": str(st.get("status") or "offline"),
            "detail": str(st.get("detail") or ""),
        })
    return {"apps": apps}


@router.get("/apps")
async def account_apps() -> dict[str, Any]:
    """Connectede apps (§4.5): plugin-registry filtreret til kind='connector'
    med status pr. app via build_apps_overview."""
    from core.plugins.base_plugin import available_plugins, get_status

    def _assemble() -> dict[str, Any]:
        return build_apps_overview(available=available_plugins, get_status=get_status)

    return await asyncio.to_thread(_assemble)


@router.get("/mcp")
async def account_mcp() -> dict[str, Any]:
    """List registrerede MCP-servere. Returnerer {"servers": [...]}."""
    from core.services.mcp_registry import list_mcp_servers
    servers = await asyncio.to_thread(list_mcp_servers)
    return {"servers": servers}


@router.get("/mcp/catalog")
async def account_mcp_catalog() -> dict[str, Any]:
    """List kuraterede MCP-servere og markér dem der allerede er registreret."""
    from core.services.mcp_catalog import catalog_with_installation_status
    from core.services.mcp_registry import list_mcp_servers

    installed = await asyncio.to_thread(list_mcp_servers)
    return {"servers": catalog_with_installation_status(installed)}


@router.post("/mcp/catalog/{catalog_id}/install")
async def account_mcp_catalog_install(catalog_id: str) -> dict[str, Any]:
    """Owner-only: installer en kurateret server gennem det eksisterende registry."""
    snap = current_context_snapshot()
    if _current_role(snap.get("user_id") or "") != "owner":
        raise HTTPException(status_code=403, detail="MCP-servere kan kun ændres af owner")

    from core.services.mcp_catalog import get_mcp_catalog_entry
    from core.services.mcp_registry import add_mcp_server

    entry = get_mcp_catalog_entry(catalog_id)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"Ukendt MCP-katalog-id: {catalog_id}")

    # Installation er kun registrering. Den må aldrig auto-godkende serveren;
    # mcp_trust.allow er fortsat Bjørns separate, eksplicitte beslutning.
    return await asyncio.to_thread(
        add_mcp_server,
        entry["name"],
        entry.get("url", ""),
        command=entry.get("command", ""),
        args=entry.get("args"),
        transport=entry["transport"],
    )


@router.post("/mcp")
async def account_mcp_add(payload: dict = Body(default={})) -> dict[str, Any]:
    """Owner-only: tilføj en MCP-server. Body: {name, url}. Ikke-owner → 403.
    Delegerer til add_mcp_server."""
    snap = current_context_snapshot()
    user_id = snap.get("user_id") or ""
    if _current_role(user_id) != "owner":
        raise HTTPException(status_code=403, detail="MCP-servere kan kun ændres af owner")
    name = str((payload or {}).get("name") or "")
    url = str((payload or {}).get("url") or "")
    from core.services.mcp_registry import add_mcp_server
    return await asyncio.to_thread(add_mcp_server, name, url)


@router.delete("/mcp/{server_id}")
async def account_mcp_remove(server_id: str) -> dict[str, Any]:
    """Owner-only: fjern MCP-serveren med `server_id`. Ikke-owner → 403.
    Delegerer til remove_mcp_server."""
    snap = current_context_snapshot()
    user_id = snap.get("user_id") or ""
    if _current_role(user_id) != "owner":
        raise HTTPException(status_code=403, detail="MCP-servere kan kun ændres af owner")
    from core.services.mcp_registry import remove_mcp_server
    return await asyncio.to_thread(remove_mcp_server, server_id)


@router.get("/mcp/trust")
async def account_mcp_trust() -> dict[str, Any]:
    """Hvilke servere er GODKENDT, og hvad er de pinnet til?

    Registeret (`/mcp`) er en adressebog; det her er beslutningen. Uden denne
    rute kunne man tilfoeje en server i UI'et og ALDRIG godkende den derfra —
    saa var den tilfoejet og ubrugelig.
    """
    from core.services.mcp_manager import status as mcp_status
    return await asyncio.to_thread(mcp_status)


@router.post("/mcp/{server_name}/allow")
async def account_mcp_allow(server_name: str) -> dict[str, Any]:
    """Owner-only: godkend en MCP-server til at koere paa Bjoerns vegne.

    Samme graense som operator-kanalen: det er en fremmed server der faar lov
    at handle. Foerste forbindelse pinner maalet (sha256 for stdio, vaert for
    http); skifter det bagefter, blokeres den indtil den godkendes paa ny.
    """
    snap = current_context_snapshot()
    if _current_role(snap.get("user_id") or "") != "owner":
        raise HTTPException(status_code=403, detail="Kun owner kan godkende en MCP-server")
    from core.services.mcp_trust import allow
    return await asyncio.to_thread(allow, server_name)


@router.post("/mcp/{server_name}/revoke")
async def account_mcp_revoke(server_name: str) -> dict[str, Any]:
    """Owner-only: tilbagekald godkendelsen OG drop pinnen.

    Pinnen ryger med, saa en genkendelse er en ny beslutning frem for en tavs
    genoptagelse af den gamle tillid.
    """
    snap = current_context_snapshot()
    if _current_role(snap.get("user_id") or "") != "owner":
        raise HTTPException(status_code=403, detail="Kun owner kan tilbagekalde en MCP-server")
    from core.services.mcp_trust import revoke
    return await asyncio.to_thread(revoke, server_name)


_APP_BRIDGE_DENIED = "MCP App-kald kræver verificeret app-scope"


async def _app_bridge_body(request: Request) -> dict[str, Any]:
    """Læs kroppen uden nogensinde at ekko den; alt andet end et objekt afvises."""
    try:
        body = await request.json()
    except Exception:
        body = None
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="Ugyldigt MCP App-kald")
    return body


def _app_bridge_principal() -> str:
    """Principal kommer ALTID fra den autentificerede kontekst — aldrig fra kroppen."""
    snap = current_context_snapshot()
    user_id = str(snap.get("user_id") or "")
    if _current_role(user_id) != "owner":
        raise HTTPException(status_code=403, detail="Kun owner kan bruge MCP Apps")
    return user_id


def _app_bridge_result(result: Any) -> dict[str, Any]:
    if not isinstance(result, dict) or result.get("status") == "error":
        # Ens svar for ubundet/fremmed/tilbagekaldt: ingen oracle om instansen findes.
        raise HTTPException(status_code=403, detail=_APP_BRIDGE_DENIED)
    return result


@router.post("/mcp/{server_name}/apps/call")
async def account_mcp_app_call(server_name: str, request: Request) -> dict[str, Any]:
    """MCP App -> dens egen godkendte server, kun via verificeret instansbinding.

    Principal udledes af den autentificerede kontekst; app_instance fra kroppen
    skal være bundet til netop denne principal + server (mcp_apps.verify_app_instance).
    """
    principal = _app_bridge_principal()
    body = await _app_bridge_body(request)
    tool, instance = body.get("tool"), body.get("app_instance")
    arguments = body.get("arguments")
    if not isinstance(tool, str) or not isinstance(instance, str) or not (
            arguments is None or isinstance(arguments, dict)):
        raise HTTPException(status_code=400, detail="Ugyldigt MCP App-kald")
    from core.services import mcp_manager
    result = await asyncio.to_thread(
        mcp_manager.call_raw, server_name, tool, arguments,
        app_instance=instance, principal=principal)
    return _app_bridge_result(result)


@router.post("/mcp/{server_name}/apps/resource")
async def account_mcp_app_resource(server_name: str, request: Request) -> dict[str, Any]:
    """Læs instansens egen ui://-resource; fremmed URI/principal afvises."""
    principal = _app_bridge_principal()
    body = await _app_bridge_body(request)
    uri, instance = body.get("uri"), body.get("app_instance")
    if not isinstance(uri, str) or not isinstance(instance, str):
        raise HTTPException(status_code=400, detail="Ugyldigt MCP App-kald")
    from core.services import mcp_manager
    result = await asyncio.to_thread(
        mcp_manager.read_resource, server_name, uri,
        app_instance=instance, principal=principal)
    return _app_bridge_result(result)


@router.get("/quota")
async def account_quota() -> dict[str, Any]:
    """Self-scope kvote-overblik for den aktuelle bruger: tier + forbrug pr. type
    via build_quota_overview."""
    snap = current_context_snapshot()
    user_id = snap.get("user_id") or ""
    return await asyncio.to_thread(build_quota_overview, user_id, check_quota=quota_store.check_quota)


def build_data_export(
    user_id: str,
    *,
    get_user: Callable[[str], dict[str, Any] | None],
    get_tier: Callable[[str], str],
) -> dict[str, Any]:
    """GDPR-dataportabilitet (Art. 20): saml brugerens EGNE data i ét bundt.

    Ren projektion, kun læsning. Connector-tokens udelades (kun status), så
    eksporten aldrig lækker hemmeligheder.
    """
    profile = build_account_profile(user_id, get_user=get_user, get_tier=get_tier)
    connectors: list[dict[str, Any]] = []
    try:
        from core.services.connectors import list_for_user
        for c in list_for_user(user_id):
            connectors.append({
                k: c.get(k) for k in ("id", "name", "kind", "status", "connected", "enabled")
            })
    except Exception:
        pass
    notes: list[dict[str, Any]] = []
    try:
        from core.services.notes_connector import list_notes
        notes = list_notes(user_id, limit=100).get("notes", [])
    except Exception:
        pass
    # De fire hukommelses-lag hører MED i eksporten. Noten herunder sagde før at
    # chat-historik og hukommelse «kan udleveres på forespørgsel» — men
    # portabilitet betyder at man FÅR sine data, ikke at man skal bede om dem.
    # Fejler et lag, bærer det sin egen fejl-note: en delvis eksport er mere
    # værd end ingen.
    data: dict[str, Any] = {}
    try:
        from core.services.account_data_controls import export_all
        data = export_all(user_id)
    except Exception as exc:
        data = {"error": f"{type(exc).__name__}: {exc}"}

    return {
        "exported_for": user_id or "owner",
        "profile": profile,
        "connectors": connectors,
        "notes": notes,
        "sessions": data.get("sessions"),
        "senses": data.get("senses"),
        "brain": data.get("brain"),
        "identity": data.get("identity"),
        "exported_at": data.get("exported_at"),
        # README lover at feltet findes: redaktørens tællere skal ud i selve bundtet.
        "redaction": data.get("redaction"),
        "note": "Connector-tokens er bevidst udeladt af eksporten.",
    }


@router.get("/export")
async def account_export() -> dict[str, Any]:
    """Hent ALLE dine egne data som JSON (GDPR-portabilitet). Self-scoped."""
    snap = current_context_snapshot()
    user_id = snap.get("user_id") or ""
    return await asyncio.to_thread(
        build_data_export,
        user_id,
        get_user=user_db.get_user,
        get_tier=quota_store.get_tier,
    )


# ── ZIP-eksport (besluttet 24/10-2026) ──────────────────────────────────────
#
# Bjørn valgte ZIP frem for et udløbende link. Grunden står i MEMORY: et link
# der dør efter 24 timer gør portabilitet til en TIDSBEGRÆNSET rettighed, og
# GDPR Art. 20 handler om at FÅ sine data — ikke om at få et vindue.
#
# Derfor er dette en STREAMET download: arkivet bygges i hukommelsen og sendes
# med det samme. Ingen fil efterlades på disken, intet link kan rådne i en
# mail, og der er intet at rydde op bagefter.
#
# Indholdet er PRÆCIS det samme bundt som JSON-ruten giver — bygget af
# `build_data_export`, som allerede går gennem redaktøren. ZIP'en er en anden
# emballage, ikke en anden eksport: den må ikke kunne omgå redaktionen.

_ZIP_README = """J.A.R.V.I.S. — dine data
=========================

Dette arkiv indeholder de data systemet har om dig, eksporteret på din
anmodning (GDPR Art. 20 — dataportabilitet).

Filer:
  data.json   — hele bundtet som JSON: profil, connectors, noter, samtaler,
                sansninger, hvidbog og identitet.
  README.txt  — denne fil.

Om redaktionen
--------------
Eksporten går gennem en redaktør FØR den forlader systemet. Nøgler, tokens og
adgangskoder er fjernet fra DENNE KOPI. De findes stadig i systemet — eksporten
er en kopi, ikke en flytning. Feltet "redaction" i data.json siger hvor mange
værdier der blev fjernet, så du kan se hvad der blev gjort.

Arkivet er genereret {tid}.
"""


def build_export_zip(bundle: dict[str, Any], *, now: str | None = None) -> bytes:
    """Pak eksport-bundtet som et ZIP-arkiv i hukommelsen.

    Ren funktion: tager bundtet ind, giver bytes ud. Ingen disk, ingen
    tidsstempler fra filsystemet (de ville gøre arkivet ikke-reproducerbart),
    ingen netværk. Testbar uden HTTP.
    """
    import io
    import json
    import zipfile

    tid = now or str(bundle.get("exported_at") or "")
    buf = io.BytesIO()
    # ZIP_STORED, ikke DEFLATED: JSON komprimerer fint, men arkivet skal kunne
    # åbnes af alt — og en eksport er ikke et sted at spare bytes.
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        # fast tidsstempel på begge poster, så samme bundt giver samme arkiv
        info = zipfile.ZipInfo("data.json", date_time=(1980, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        zf.writestr(info, json.dumps(bundle, ensure_ascii=False, indent=2))
        info2 = zipfile.ZipInfo("README.txt", date_time=(1980, 1, 1, 0, 0, 0))
        info2.compress_type = zipfile.ZIP_DEFLATED
        zf.writestr(info2, _ZIP_README.format(tid=tid or "ukendt tidspunkt"))
    return buf.getvalue()


@router.get("/export.zip")
async def account_export_zip() -> Any:
    """Samme bundt som /export, pakket som ZIP og streamet. Self-scoped.

    Streamet med vilje: intet link, ingen fil på disken, ingen udløbstid.
    """
    from fastapi import Response

    snap = current_context_snapshot()
    user_id = snap.get("user_id") or ""
    bundle = await asyncio.to_thread(
        build_data_export,
        user_id,
        get_user=user_db.get_user,
        get_tier=quota_store.get_tier,
    )
    arkiv = await asyncio.to_thread(build_export_zip, bundle)
    navn = f"jarvis-mine-data-{datetime.now(UTC).strftime('%Y%m%d')}.zip"
    return Response(
        content=arkiv,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{navn}"'},
    )


@router.post("/erase")
async def account_erase(payload: dict = Body(default={})) -> dict[str, Any]:
    """GDPR Art. 17: slet dine EGNE data. Self-scoped + email-bekræftelse påkrævet.

    Body: {confirm: "<din-email>", mode: "soft"|"hard"}. Default soft (reversibel).
    Owner kan ikke self-slettes. Hard kræver eksplicit mode + korrekt email.
    """
    snap = current_context_snapshot()
    uid = snap.get("user_id") or ""
    if not uid:
        raise HTTPException(status_code=403, detail="Ejeren kan ikke slettes via app'en")
    row = user_db.get_user(uid) or {}
    email = str(row.get("email") or "").strip().lower()
    confirm = str((payload or {}).get("confirm") or "").strip().lower()
    if not email or confirm != email:
        raise HTTPException(status_code=400, detail="Skriv din egen email for at bekræfte sletning")
    mode = str((payload or {}).get("mode") or "soft")

    # SHADOW-observe (§28): route slette-beslutningen gennem delete_policy →
    # cluster="mutation" (SECURITY-shadow) for cluster-tag + trace + fail-safe.
    # HÅRDT INVARIANT: resultatet BRUGES IKKE — erase_user kører præcis som før,
    # uanset verdict. Alt i try/except så observabiliteten aldrig kan kaste ind i
    # den beskyttede slette-sti.
    try:
        from core.services.central_core import central
        from core.services.delete_policy import resolve_delete_action
        from core.services.gate_kernel import Decision, GateClass, Verdict

        def _delete_shadow_fn(ctx: dict) -> Verdict:
            action = resolve_delete_action(
                role=str(ctx.get("role") or "owner"),
                is_own_workspace=True,
                gdpr_erasure=(str(ctx.get("mode")) == "hard"),
            )
            m = str(action.get("mode"))
            dec = Decision.RED if m == "deny" else Decision.GREEN
            return Verdict(
                "delete_policy", dec,
                str(action.get("reason") or ""),
                action=("block" if m == "deny" else "none"),
                klass=GateClass.SECURITY,
                evidence={"mode": m, "confirmations": action.get("confirmations")},
            )

        central().decide(
            "delete_policy",
            {"role": str(row.get("role") or "owner"), "is_own_workspace": True, "mode": mode},
            _delete_shadow_fn, cluster="mutation", klass=GateClass.SECURITY,
        )
    except Exception:
        pass  # ren observabilitet — må ALDRIG påvirke slette-stien

    from core.services.data_erasure import erase_user
    return await asyncio.to_thread(erase_user, uid, mode=mode, actor="self")


# ── Datakontrol (GDPR) ───────────────────────────────────────────────────────
#
# Bjørn 3. sept.: appen manglede kontoinfo og muligheden for at slette sine
# sessioner og sin hukommelse, «lige som GDPR-loven foreskriver».
#
# Sletning er LAGVIS med vilje. «Slet alt» findes, men som en sammensætning af
# de fire lag — ikke som en femte, skjult vej. Se
# core/services/account_data_controls.py for hvorfor.


@router.get("/data")
async def account_data_overview() -> dict[str, Any]:
    """Hvad har vi om dig, lag for lag. Rene tal — intet indhold.

    Tallene skal stå ved siden af sletteknappen: en knap uden et tal beder folk
    om at gætte hvad de mister.
    """
    snap = current_context_snapshot()
    user_id = snap.get("user_id") or ""
    from core.services.account_data_controls import data_overview
    return await asyncio.to_thread(data_overview, user_id)


@router.delete("/data/{layer}")
async def account_delete_layer(layer: str) -> dict[str, Any]:
    """Slet ét lag: sessions | senses | brain | identity — eller `all`.

    Almindelig sletning er fortrydelig i 7 dage (``deletion_undo_archive``;
    ``POST /account/restore`` gendanner base-lagene). Endelig sletning via
    ``erase_user(hard)`` er uigenkaldelig. Bekræftelsen hører hjemme i klienten;
    her udføres den. Alt er user-scopet: en bruger kan aldrig ramme en andens data.
    """
    snap = current_context_snapshot()
    user_id = snap.get("user_id") or ""
    from core.services.account_data_controls import delete_all, delete_layer

    from core.services.deletion_undo import DeletionStopped

    key = str(layer or "").strip().lower()
    if key == "all":
        try:
            return await asyncio.to_thread(delete_all, user_id)
        except DeletionStopped as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
    try:
        return await asyncio.to_thread(delete_layer, user_id, key)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except DeletionStopped as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/restore")
async def account_restore() -> dict[str, Any]:
    """Fortryd en almindelig sletning inden for 7 dage.

    Self-scoped: brugeren er den aktive session, aldrig et parameter — ruten kan
    ikke gendanne en andens data. Kun BASE-lag (samtaler, sanser, brain, identitet)
    ligger i arkivet; afledte lag genopbygges ikke.
    """
    snap = current_context_snapshot()
    user_id = snap.get("user_id") or ""
    if not user_id:
        raise HTTPException(status_code=403, detail="Ingen fortrydelse for denne konto")
    from core.services.deletion_undo import restore_user
    return await asyncio.to_thread(restore_user, user_id)


