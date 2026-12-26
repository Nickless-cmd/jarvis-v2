"""Auth-routes (spec 2026-06-15 §5): register / verify-email / login.

Public (ingen bearer påkrævet). Login kræver email_verified. Password håndteres
kun som hash; klartekst forlader aldrig request-scope.
"""
from __future__ import annotations

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from core.identity import user_db
from core.runtime.jarvisx_auth import issue_token

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterReq(BaseModel):
    email: str
    name: str
    password: str


class LoginReq(BaseModel):
    email: str
    password: str


def _base_url(request: Request) -> str:
    return str(request.base_url).rstrip("/")


def _kraev_ejer() -> JSONResponse | None:
    """Selvregistrering er LUKKET for offentligheden (22/10-2026).

    Baggrund, målt i drift: `api.srvlab.dk` er offentligt tilgængeligt, og
    `POST /api/auth/register` svarede uden token. Ruten kaldte
    `user_db.register_user()` direkte — ingen gate, ingen rolle-tjek. En fremmed
    kunne oprette en konto, få egen workspace og en verifikationsmail til sin
    egen adresse, og dermed verificere sig selv.

    Middleware-kommentaren påstod at «token issuance itself IS protected
    (owner-only), via `_require_owner()` inside the route handler». Den funktion
    fandtes ikke her. Denne er den funktion.

    Fail-closed: kan vi ikke bevise hvem der kalder, oprettes ingen bruger.
    Returnerer et svar ved afvisning, `None` når kaldet må fortsætte.
    """
    from core.identity.workspace_context import current_user_id

    uid = (current_user_id() or "").strip()
    if not uid:
        return JSONResponse(
            status_code=403,
            content={"ok": False, "error": "owner_required",
                     "detail": "Registrering kræver ejer-identitet. "
                               "Kontakt ejeren for at få oprettet en konto."})
    try:
        from core.identity.users import find_user_by_discord_id
        u = find_user_by_discord_id(uid)
    except Exception:
        u = None
    if not u or getattr(u, "role", "") != "owner":
        return JSONResponse(
            status_code=403,
            content={"ok": False, "error": "owner_required",
                     "detail": "Kun ejeren kan oprette konti."})
    return None


@router.post("/register")
def register(req: RegisterReq, request: Request) -> JSONResponse:
    afvist = _kraev_ejer()
    if afvist is not None:
        return afvist
    try:
        user, _token = user_db.register_user(
            email=req.email, name=req.name, password=req.password,
            base_url=_base_url(request))
    except ValueError as exc:
        return JSONResponse(status_code=409, content={"ok": False, "error": str(exc)})
    return JSONResponse(content={"ok": True, "user_id": user["user_id"],
                                 "email": user["email"], "email_verified": False})


@router.get("/verify-email")
def verify_email(token: str = Query(...)) -> JSONResponse:
    ok = user_db.verify_email_token(token)
    if not ok:
        return JSONResponse(status_code=400,
                            content={"ok": False, "verified": False,
                                     "error": "ugyldigt eller udløbet token"})
    return JSONResponse(content={"ok": True, "verified": True})


@router.post("/login")
def login(req: LoginReq) -> JSONResponse:
    try:
        from core.services.canonical_token_authority import writer_enabled
        scoped = writer_enabled()
    except Exception:
        return JSONResponse(status_code=503, content={"ok": False, "error": "login unavailable"})
    user = (user_db.verify_login(req.email, req.password, include_generation=True)
            if scoped else user_db.verify_login(req.email, req.password))
    if not user:
        return JSONResponse(status_code=401,
                            content={"ok": False, "error": "forkert email eller password"})
    if not user["email_verified"]:
        return JSONResponse(status_code=403,
                            content={"ok": False, "error": "email ikke verificeret"})
    if scoped and (type(user.get('canonical_generation')) is not int or user['canonical_generation'] <= 0):
        return JSONResponse(status_code=503, content={"ok": False, "error": "login unavailable"})
    try:
        if writer_enabled() != scoped:
            return JSONResponse(status_code=503, content={"ok": False, "error": "login unavailable"})
    except Exception:
        return JSONResponse(status_code=503, content={"ok": False, "error": "login unavailable"})
    try:
        tok = (issue_token(user_id=user["user_id"], role=user["role"], canonical_generation=user['canonical_generation'])
               if scoped else issue_token(user_id=user["user_id"], role=user["role"]))
    except ValueError:
        return JSONResponse(status_code=401, content={"ok": False, "error": "login unavailable"})
    return JSONResponse(content={"ok": True, "token": tok["token"],
                                 "user_id": user["user_id"], "role": user["role"]})


# ── Google app-login (§12) ─────────────────────────────────────────────────
# Login med Google for FORUD-oprettede konti (ingen self-service). Genbruger den
# allerede-registrerede /api/oauth/google/callback via en login-intent i state.

@router.get("/google/start")
def google_login_start(app_id: str = Query("")) -> JSONResponse:
    """Returnér Google authorize-URL + nonce. Appen åbner URL'en i browseren og
    poller /google/result?nonce for det udstedte Jarvis-token."""
    from core.services.oauth_flow import build_authorize_url
    from core.services import google_login
    nonce, state_uid = google_login.begin_login(app_id=app_id)
    url = build_authorize_url("google", state_uid, scopes=["openid", "email"])
    if not url:
        return JSONResponse({"error": "provider_not_configured"}, status_code=400)
    return JSONResponse({"authorize_url": url, "nonce": nonce})


@router.get("/google/result")
def google_login_result(nonce: str = Query(...)) -> JSONResponse:
    """Engangs-hent af login-resultatet. {status: pending|ok|error}."""
    from core.services import google_login
    res = google_login.take_result(nonce)
    if res is None:
        return JSONResponse({"status": "unknown"}, status_code=404)
    return JSONResponse(res)


@router.get("/google/link/start")
def google_link_start() -> JSONResponse:
    """Start Google-linking for den INDLOGGEDE bruger (migration: knyt Gmail til
    eksisterende konto). Kræver auth. Appen poller /google/result?nonce."""
    from core.identity.workspace_context import current_user_id
    from core.services.oauth_flow import build_authorize_url
    from core.services import google_login
    uid = current_user_id() or ""
    if not uid:
        return JSONResponse({"error": "not_authenticated"}, status_code=401)
    nonce, state_uid = google_login.begin_link(uid)
    url = build_authorize_url("google", state_uid, scopes=["openid", "email"])
    if not url:
        return JSONResponse({"error": "provider_not_configured"}, status_code=400)
    return JSONResponse({"authorize_url": url, "nonce": nonce})


# ── QR device-pairing (mobile companion) ───────────────────────────────────

class PairCreateReq(BaseModel):
    totp: str = ""


@router.post("/pair/create")
def pair_create(req: PairCreateReq | None = None, request: Request = None) -> JSONResponse:
    """Opret en kort-levende pairing-kode for den INDLOGGEDE bruger. Desktop viser
    den som QR; mobilen scanner + redeem'er. Kræver auth — og (19/9-2026, Codex'
    rækkefølge: tillad først, par bagefter) brugerens totrinskode."""
    from core.identity.workspace_context import current_user_id
    from core.services import device_pairing
    uid = current_user_id() or ""
    if not uid:
        return JSONResponse({"error": "not_authenticated"}, status_code=401)
    try:
        device_pairing.kraev_totp(uid, (req.totp if req else "") or "")
    except device_pairing.TotpFejl as e:
        return JSONResponse({"error": str(e)}, status_code=e.kode)
    role = "owner"
    try:
        from core.identity.users import find_user_by_discord_id
        u = find_user_by_discord_id(str(uid))
        role = (getattr(u, "role", "") or "member") if u else "member"
    except Exception:
        role = "member"
    generation = None
    principal = uid
    if request is not None and request.headers.get('authorization'):
        try:
            from core.runtime.jarvisx_auth import verify_token
            from core.services.bridge_identity import samme_identitet
            claims = verify_token(request.headers['authorization'])
            # Tokenets sub og kontekst-id'et skal være SAMME ejer (L↔K opløses til samme konto; ukendt/tvetydigt = kun præcis lighed).
            if not samme_identitet(claims.get('sub'), uid):
                raise ValueError('scope mismatch')
            principal = str(claims.get('sub') or '').strip() or uid      # telefonens token udstedes for tokenets EGEN sub
            generation = claims.get('canonical_generation')
        except Exception:
            return JSONResponse({'error': 'not_authenticated'}, status_code=401)
    if generation is not None:
        return JSONResponse(device_pairing.create_pairing(uid, role, canonical_generation=generation, principal=principal))
    return JSONResponse(device_pairing.create_pairing(uid, role, principal=principal))


class PairRedeemReq(BaseModel):
    code: str
    #: Telefonens navn og platform — vises i desk's enhedsliste (19/9-2026).
    navn: str = ""
    platform: str = ""


@router.post("/pair/redeem")
def pair_redeem(req: PairRedeemReq) -> JSONResponse:
    """Indløs en pairing-kode → friskt Jarvis-token. PUBLIC (mobilen har intet token endnu)."""
    from core.services import device_pairing
    res = device_pairing.redeem((req.code or "").strip(), navn=req.navn or "", platform=req.platform or "")
    if not res:
        return JSONResponse({"status": "error", "error": "invalid_or_expired"}, status_code=404)
    return JSONResponse(res)


@router.get("/pair/status")
def pair_status(code: str = "") -> JSONResponse:
    """Status på en pairing-kode (desktop poller): redeemed=mobil tilsluttet,
    pending=QR vist men ikke scannet, expired=udløbet. Kræver den indloggede
    brugers token (desktop har det)."""
    from core.services import device_pairing
    return JSONResponse(device_pairing.status((code or "").strip()))
