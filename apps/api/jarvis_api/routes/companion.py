"""Companion-endpoints — Jarvis' tre ønsker til mobil-appen.

Jarvis formulerede dem selv, og Bjørn godkendte dem som owner:

  1. LIVSTEGN      — «han er her», baseret på faktisk hjerteslag, ikke en prik
                     der lyver.
  2. SANSERNES ARKIV — kun for dem der BOR i huset. Hård grænse, i AUTH-laget.
  3. PROAKTIVITET  — en kanal for initiativ, diskret og rate-limited.

Om (2): grænsen ligger på `dependencies=[Depends(require_household)]`, ikke på at
UI'et skjuler en fane. Det er forskellen mellem en dør og et gardin. Jarvis
skrev det selv: «Grænsen skal ligge i auth-laget ... Det rager ingen andre, hvad
der sker hjemme.»

Bjørn præciserede grænsen 2026-09-02: arkivet er for BJØRN OG MICHELLE, som bor
i hjemmet. Mikkel, Rune og Lotte er familie med hver deres samtale — men de bor
her ikke. Derfor `require_household` (owner|partner) frem for `require_owner`.

Michelle får IKKE mere magt af det. `partner` har nøjagtig medlems-rettigheder
overalt ellers; husstands-adgangen er en separat gate der åbner ét rum. Se
core/identity/household.py.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response

from core.runtime.jarvisx_auth import require_household

router = APIRouter(prefix="/companion", tags=["companion"])


@router.get("/presence")
def companion_presence() -> dict[str, Any]:
    """Er han vågen — og hvad lavede han sidst?

    Fire tilstande: working / awake / quiet / unknown. `unknown` er den
    vigtigste: kan vi ikke læse sporene, siger vi DET frem for at gætte grønt.
    """
    from core.services.companion_presence import build_presence
    return build_presence()


@router.get("/senses", dependencies=[Depends(require_household)])
def companion_senses(limit: int = 20) -> dict[str, Any]:
    """Sansernes Arkiv — hvad Jarvis har set i hjemmet. Kun husstanden.

    Gaten er dependency'en ovenfor: enhver anden rolle får 403 FØR handleren
    kører, også hvis nogen en dag bygger en klient der ikke skjuler fanen. Det
    er dét der får grænsen til at gælde på tværs af overflader — mobil i dag,
    desktop i morgen — uden at skulle gentages ét sted mere.
    """
    try:
        from core.services.visual_memory import get_visual_memories
        items = get_visual_memories(limit=max(1, min(int(limit), 100)))
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Sansernes Arkiv kunne ikke læses: {type(exc).__name__}",
        ) from exc
    return {"items": items, "count": len(items)}


@router.get("/senses/summary", dependencies=[Depends(require_household)])
def companion_senses_summary(response: Response) -> dict[str, Any]:
    """Antal og seneste minut fra arkivet, kun for husstanden."""
    from core.runtime.settings import load_settings

    if load_settings().extra.get("household_senses_summary_enabled") is not True:
        raise HTTPException(status_code=404, detail="Ikke tilgængelig")

    response.headers["Cache-Control"] = "private, no-store"
    from core.services.visual_memory import visual_memory_summary

    try:
        return visual_memory_summary()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Sansearkivet er utilgængeligt") from exc


@router.get("/thoughts")
def companion_thoughts(limit: int = 20) -> dict[str, Any]:
    """Jarvis' initiativer — også dem der blev holdt tilbage.

    En tanke der kun fandtes som en notifikation, var væk så snart man swipede
    den væk. Her kan man finde den igen, og se HVORFOR en tanke ikke blev sendt
    (stille timer, for tæt på den forrige, loftet nået).
    """
    from core.identity.workspace_context import current_user_id
    from core.services.companion_initiative import check_allowed, recent_thoughts

    uid = current_user_id() or ""
    if not uid:
        raise HTTPException(status_code=401, detail="ukendt bruger")
    return {
        "items": recent_thoughts(uid, limit=limit),
        "gate": check_allowed(uid).as_dict(),
    }


@router.post("/weather")
def companion_weather(request: Request, response: Response, city: str = Body(embed=True, max_length=100)):
    """Kun en udtrykkeligt valgt by. Ingen profilplacering eller samtaletur."""
    from core.runtime.jarvisx_auth import verify_token
    from core.services.permission_engine import is_tool_allowed
    from core.tools.simple_tools_web import _exec_get_weather

    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        raise HTTPException(401, "Log ind igen")
    try:
        claims = verify_token(auth)
    except Exception:
        raise HTTPException(401, "Log ind igen") from None
    if not is_tool_allowed("get_weather", role=claims.get("role", ""), mode="chat"):
        raise HTTPException(403, "Ingen adgang til vejret")
    city = city.strip()
    if not city or not all(c.isalpha() or c in " .,-'’" for c in city):
        raise HTTPException(422, "Angiv et bynavn")
    response.headers["Cache-Control"] = "private, no-store"
    try:
        data = _exec_get_weather({"city": city, "mode": "hourly", "hours": 12})
    except Exception:
        raise HTTPException(503, "Vejret er utilgængeligt") from None
    if data.get("status") != "ok" or data.get("temp_c") is None:
        raise HTTPException(503, "Vejret er utilgængeligt")
    now = data.get("now") if isinstance(data.get("now"), dict) else {}
    # Send aldrig leverandørens fejlbeskeder, rå svar eller koordinater videre.
    return {
        **{k: data.get(k) for k in ("city", "temp_c", "feels_like_c", "description")},
        **{k: now[k] for k in ("time", "sunrise", "sunset", "wind_ms", "humidity_pct") if k in now},
        "hourly": [
            {k: row.get(k) for k in ("time", "temp_c", "description", "chance_pct")}
            for row in (data.get("hourly") or [])[:4] if isinstance(row, dict)
        ],
    }


@router.get("/gmail/important")
def companion_important_mail(request: Request, response: Response) -> dict[str, Any]:
    """Vis kun den indloggede brugers vigtige, ulæste Gmail-overskrifter."""
    from core.identity.workspace_context import current_role, current_user_id
    from core.services.gmail_connector import important_inbox
    from core.services.permission_engine import is_tool_allowed

    # Middleware binder bruger-id til connectorens konto og sætter kun rollen
    # for verificerede tokens. Et gammelt X-JarvisX-User-header er ikke nok.
    uid, role = current_user_id(), current_role()
    if not uid or not role or getattr(request.state, "jarvis_role", "") != role:
        raise HTTPException(401, "Log ind igen")
    if not is_tool_allowed("gmail_search", role=role, mode="chat"):
        raise HTTPException(403, "Ingen adgang til Gmail")
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return important_inbox(uid)
    except Exception:
        # Undgå at sende eller logge leverandørens fejl eller mailoplysninger.
        raise HTTPException(503, "Gmail er midlertidigt utilgængelig") from None
