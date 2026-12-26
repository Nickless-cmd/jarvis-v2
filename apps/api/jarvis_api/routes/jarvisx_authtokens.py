"""JarvisX bearer-token issuance + verification route group.

The middleware verifies tokens on every request; these endpoints let the
owner mint new tokens (e.g. for Mikkel's device), rotate refresh tokens,
and let clients self-check a stored token. Extracted from routes/jarvisx.py.

Behavior-preserving: pure code movement, no logic changes.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel

from apps.api.jarvis_api.routes.jarvisx_common import _require_owner
from core.runtime.jarvisx_auth import AuthBackendUnavailable

router = APIRouter(prefix="/api", tags=["jarvisx"])


# ── Authentication: bearer-token issuance + verification ──────────
# The middleware verifies tokens on every request; these endpoints let
# the owner mint new tokens (e.g. for Mikkel's device) and let clients
# self-check that a stored token is still valid.


class _IssueTokenPayload(BaseModel):
    user_id: str
    role: str = "member"
    ttl_days: int = 30


class _RefreshTokenPayload(BaseModel):
    refresh_token: str
    app_id: str = ""


@router.post("/auth/refresh")
def refresh_auth_token(payload: _RefreshTokenPayload) -> dict[str, Any]:
    """Veksl en refresh-token til et nyt access+refresh-par (§22.6). PUBLIC —
    bruges når access-tokenet er udløbet. Den gamle refresh-token roteres væk;
    401 hvis den er ugyldig/udløbet."""
    from core.runtime.refresh_tokens import rotate_refresh_token
    res = rotate_refresh_token(payload.refresh_token, app_id=payload.app_id)
    if not res.get("ok"):
        raise HTTPException(status_code=401, detail=res.get("reason", "invalid_refresh_token"))
    return res


@router.post("/auth/renew")
def renew_auth_token(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    """Veksl DET MEDSENDTE bearer-token til et friskt et. PUBLIC.

    Klienten sender bare sit nuværende token — også hvis det er udløbet. Det er
    hele pointen: Mikkels telefon fik 927 × 401 med `token expired` og havde
    ingen vej tilbage uden at Bjørn bar et nyt token over i hånden.

    Der findes en ældre refresh-token-vej (`/auth/refresh`, §22.6). Den er
    aldrig blevet brugt af nogen klient, fordi `/auth/issue` aldrig har udstedt
    en refresh-token at bruge den med. Denne rute arbejder på det token-format
    der FAKTISK ligger på enhederne.

    Fornyelse giver aldrig mere end tokenet havde — se
    `core.runtime.token_renewal` for reglerne.
    """
    if not authorization:
        raise HTTPException(status_code=401, detail="no Authorization header")
    from core.runtime.token_renewal import renew
    res = renew(authorization)
    if not res.get("ok"):
        reason = res.get("reason", "cannot renew")
        raise HTTPException(status_code=503 if reason == "token floor unavailable" else 401, detail=reason)
    return {
        "token": res["token"],
        "expires_at": res["expires_at"],
        "role": res["role"],
    }


@router.post("/auth/issue")
def issue_auth_token(payload: _IssueTokenPayload, request: Request = None) -> dict[str, Any]:
    """Mint a signed bearer token for a user. Owner-only.

    Returns the token + metadata. The owner is expected to deliver the
    token to the recipient out-of-band (Discord DM, paper, etc.) — we
    don't transport it through any third-party channel.
    """
    _require_owner()
    from core.runtime.jarvisx_auth import AuthError, issue_token, verify_token
    try:
        from core.services.canonical_token_authority import active_generation, writer_enabled
        args = {'user_id': payload.user_id, 'role': payload.role, 'ttl_days': payload.ttl_days}
        pilot = writer_enabled()
        if request is not None and request.headers.get('authorization'):
            claims = verify_token(request.headers['authorization'])
            if claims.get('sub') == payload.user_id and 'canonical_generation' in claims:
                args['canonical_generation'] = claims['canonical_generation']
        if pilot and 'canonical_generation' not in args:
            args['canonical_generation'] = active_generation(payload.user_id)
        if writer_enabled() != pilot:
            raise HTTPException(status_code=503, detail='token issuance unavailable')
        out = issue_token(**args)
    except AuthError:
        raise HTTPException(status_code=401, detail='invalid token') from None
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return out


@router.get("/auth/whoami-token")
def whoami_token(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    """Inspect the bearer token attached to this request.

    Public endpoint (in the middleware's auth-bypass list) so clients
    can verify a stored token without already being authenticated.
    Returns the claims if valid, or the error reason if not.
    """
    if not authorization:
        return {"valid": False, "error": "no Authorization header"}
    try:
        from core.runtime.jarvisx_auth import verify_token
        claims = verify_token(authorization)
    except AuthBackendUnavailable:
        raise HTTPException(status_code=503, detail="token floor unavailable") from None
    except Exception as exc:
        return {"valid": False, "error": str(exc)}
    return {
        "valid": True,
        "user_id": claims.get("sub"),
        "role": claims.get("role"),
        "issued_at": claims.get("iat"),
        "expires_at": claims.get("exp"),
        "issuer": claims.get("iss"),
    }
