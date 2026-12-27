"""JarvisX bearer-token authentication.

Threat model: today the runtime trusts X-JarvisX-User as identity.
Anyone who can hit the API can claim to be Bjørn by setting that
header. Fine on localhost-only deployments, catastrophic the moment
a port opens to the LAN or the internet.

This module introduces signed bearer tokens so the API can verify
*who* is calling, not just what they claim. Owner mints tokens for
each device/user via /api/auth/issue; tokens carry user_id + role +
expiry; middleware verifies the HMAC signature on every request.

Design choices:

  - JWT format (HS256). Standard, well-tested libs, easy to debug.
    Not because we need to interop — we don't — but because pyjwt
    is already a runtime dep and rolling our own MAC framing is the
    classic "just one bug away from forgeable tokens" hole.

  - Secret stored in ~/.jarvis-v2/config/runtime.json under
    "jarvisx_auth_secret". Auto-generated on first use if missing
    (32 random bytes, hex-encoded). Rotating it invalidates every
    issued token, by design — that's the "panic button" if a token
    leaks.

  - Token claims: sub (user_id), role, iat, exp, iss="jarvisx".
    No nbf — clock skew between machines is a real problem on
    LAN-deployed Jarvis instances and not worth the complexity.

  - No revocation list yet. If a token is compromised before its
    exp, the only fix is rotating the secret (kills *all* tokens).
    Acceptable for v1 with a 30-day default TTL; revocation list is
    a future upgrade if the user base ever grows past family-and-
    friends scale.
"""
from __future__ import annotations

import json
import logging
import os
import secrets as _secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import jwt  # PyJWT

from core.runtime.config import CONFIG_DIR

logger = logging.getLogger(__name__)

_SETTINGS_FILE = Path(CONFIG_DIR) / "runtime.json"
_SECRET_KEY = "jarvisx_auth_secret"  # pragma: allowlist secret
_ALGO = "HS256"
_ISSUER = "jarvisx"
_DEFAULT_TTL_DAYS = 30
_MIN_SECRET_BYTES = 32


class AuthError(RuntimeError):
    """Raised when a token is missing, malformed, expired, or forged."""


class _UlaeseligConfig(RuntimeError):
    """runtime.json FINDES, men kunne ikke læses som et settings-dokument.

    Forskellen til en manglende fil er hele sagen. En manglende fil har intet
    at tabe og må oprettes. En fil der findes bærer stadig sine nøgler — også
    når vi ikke kan parse dem — og må ikke skrives over af en kalder der
    troede den var tom.
    """


def _load_settings() -> dict[str, Any]:
    """Læs runtime.json.

    `{}` betyder «filen findes ikke». En fil der findes men ikke kan læses
    rejser `_UlaeseligConfig` — den er ikke tom, den er ulæselig, og de to må
    ikke smelte sammen: begge kaldere nedenfor skriver tilbage til filen.
    """
    if not _SETTINGS_FILE.is_file():
        return {}
    try:
        data = json.loads(_SETTINGS_FILE.read_text(encoding="utf-8"))
    except Exception as exc:
        raise _UlaeseligConfig(str(exc)) from exc
    if not isinstance(data, dict):
        # Gyldig JSON, men ikke et settings-dokument (fx `[1, 2, 3]` eller `42`).
        # Uden dette ville `data.get(...)` kaste AttributeError i kalderen.
        raise _UlaeseligConfig(f"forventede et objekt, fik {type(data).__name__}")
    return data


def _read_secret() -> str:
    """Read the auth secret, generating one on first use.

    Generation only happens once per machine; subsequent reads return
    the same value. We mutate runtime.json directly instead of asking
    the user to seed it because forcing manual setup for a security
    primitive is the fastest way to get people to skip it.
    """
    env = os.environ.get("JARVISX_AUTH_SECRET")
    if env and len(env) >= _MIN_SECRET_BYTES:
        return env
    try:
        data = _load_settings()
    except _UlaeseligConfig as exc:
        # Filen findes men kan ikke læses. Vi må IKKE skrive over den: den bærer
        # stadig nøglerne, og de kan måske reddes. Generér i hukommelsen så
        # processen kan køre — prisen er at tokens dør ved næste genstart,
        # hvilket er langt billigere end at slette hele konfigurationen.
        logger.error(
            "jarvisx_auth: %s findes men kan ikke laeses (%s). Genererer en "
            "midlertidig secret i hukommelsen og ROER IKKE filen — ret den, "
            "ellers doer udstedte tokens ved naeste genstart.",
            _SETTINGS_FILE, exc,
        )
        return _secrets.token_hex(32)
    secret = str(data.get(_SECRET_KEY) or "")
    if secret and len(secret) >= _MIN_SECRET_BYTES:
        return secret
    # First-run generation — 32 random bytes, hex-encoded (64 chars)
    secret = _secrets.token_hex(32)
    try:
        # Central skriver: lås + «sæt hvis fraværende» (samtidige første-gangs-genereringer ender med SAMME secret), 0600 fra første øjeblik.
        from core.runtime.runtime_json_io import set_if_absent
        secret = str(set_if_absent(_SECRET_KEY, secret, path=_SETTINGS_FILE))
    except Exception as exc:
        # Non-fatal: we'll just regenerate next call. Better than crashing
        # the whole API boot. Logged loudly so it's noticed.
        logger.error(
            "jarvisx_auth: failed to persist generated secret to %s: %s. "
            "Tokens issued in this process will not survive restart.",
            _SETTINGS_FILE, exc,
        )
    else:
        logger.warning(
            "jarvisx_auth: generated new auth secret in %s. "
            "Back this up — rotating it invalidates every issued token.",
            _SETTINGS_FILE,
        )
    return secret


def issue_token(
    *,
    user_id: str,
    role: str = "member",
    ttl_days: int = _DEFAULT_TTL_DAYS,
    ttl_seconds: int = 0,
    app_id: str = "",
    extra_claims: dict[str, Any] | None = None,
    canonical_generation: int | None = None,
    service_principal: str | None = None,
    render_account: tuple[str, int] | None = None,
) -> dict[str, Any]:
    """Mint a signed bearer token for a user.

    ``service_principal`` (se ``service_principal_token``): husets egen interne principal; erstatter kontogenerationen,
    rollen tages fra registret og levetiden er hardt begraenset.

    Returns dict with the token string + metadata so callers can
    show the user when the token expires and what role it grants.

    `app_id` (TOTP Fase 2): UUID4 der binder tokenet til en bestemt
    jarvis-desk-installation. Bruges af session_needs_override til at afgøre
    om owner opererer fra sin egen app (ingen TOTP) eller en fremmed kontekst.
    """
    user_id = (user_id or "").strip()
    if not user_id:
        raise ValueError("user_id required")
    try:
        from core.services.user_erasure_jobs import account_blocked
        if account_blocked(user_id):
            raise ValueError('user removed')
    except ValueError:
        raise
    except Exception:
        raise ValueError('account state unavailable') from None
    try:
        from core.services.canonical_token_authority import writer_enabled
        pilot = writer_enabled()
        if pilot and canonical_generation is None and service_principal is None:
            raise ValueError('account generation unavailable')
    except Exception:
        raise ValueError('account generation unavailable') from None
    if service_principal is not None:
        from core.services import service_principal_token as _sp
        if (canonical_generation is not None or render_account is not None or service_principal != user_id
                or not (0 < int(ttl_seconds or 0) <= _sp.MAX_TTL_S)):
            raise ValueError('service principal token not permitted')
        try:
            role = _sp.registreret_rolle(user_id)
        except ValueError:
            raise
        except Exception:
            raise ValueError('service principal not active') from None
    role = (role or "member").strip().lower()
    from core.identity.household import is_valid_role
    if not is_valid_role(role):
        raise ValueError(f"invalid role: {role!r}")
    now = datetime.now(UTC)
    # ttl_seconds (§22.6: kortlivede access-tokens, fx 30 min) vinder over ttl_days
    # når sat. Ellers clamp ttl_days til [1, 365] som før.
    if ttl_seconds and int(ttl_seconds) > 0:
        exp = now + timedelta(seconds=int(ttl_seconds))
    else:
        ttl_days = max(1, min(int(ttl_days), 365))
        exp = now + timedelta(days=ttl_days)
    payload: dict[str, Any] = {
        "sub": user_id,
        "role": role,
        "iss": _ISSUER,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    if canonical_generation is not None:
        try:
            from core.services.canonical_token_authority import require_generation
            require_generation(user_id, canonical_generation)
        except Exception:
            raise ValueError('account generation unavailable') from None
        payload['canonical_generation'] = canonical_generation
    if service_principal is not None:
        payload["service_principal"] = service_principal
    if render_account is not None:
        from core.services.flade_render_login import verified_render_account
        uid, generation = render_account
        payload["render_account_v1"] = {"user_id": uid, "generation": generation}
        if verified_render_account(payload) != render_account:
            raise ValueError("render account unavailable")
    if app_id:
        payload["app_id"] = str(app_id)
    if extra_claims:
        # Merge but don't let extras overwrite reserved claims
        for k, v in extra_claims.items():
            if k not in payload and k not in ('canonical_generation', 'service_principal', 'render_account_v1'):
                payload[k] = v

    # Hvert token får en jti — også dem der ikke er API-nøgler.
    #
    # Målt 3/12-2026: `verify_token` sprang blokliste-tjekket HELT over når
    # claimet manglede, så et token udstedt her (fx `external:claude`, 180 dage)
    # kunne ikke tilbagekaldes enkeltvis. En blokliste uden jti er en dør uden
    # lås. `extra_claims` kan stadig sætte sin egen jti (fornyelsen gør det, så
    # den kan bogføre den i brugerens indeks) — den respekteres.
    if not payload.get("jti"):
        payload["jti"] = _secrets.token_hex(16)

    # Bogfør jti'en i brugerens indeks, så `revoke_user_tokens` kan ramme den.
    # Uden bogføring er jti'en kun et claim på et token ingen liste kender —
    # afbryderen ville svare 0 for netop den principal der skal kunne stoppes.
    # Fejler bogføringen, udstedes tokenet alligevel: et token uden afbryder er
    # bedre end ingen adgang, og fejlen logges.
    try:
        from core.runtime.token_renewal import _husk_jti
        _husk_jti(user_id, str(payload["jti"]))
    except Exception:
        logging.getLogger(__name__).warning(
            "kunne ikke bogfoere jti for %s — tokenet kan ikke tilbagekaldes enkeltvis",
            user_id, exc_info=True,
        )

    try:
        if writer_enabled() != pilot:
            raise ValueError('token pilot state changed')
    except Exception:
        raise ValueError('account generation unavailable') from None
    token = jwt.encode(payload, _read_secret(), algorithm=_ALGO)
    return {
        "token": token,
        "user_id": user_id,
        "role": role,
        "jti": str(payload["jti"]),
        "issued_at": now.isoformat().replace("+00:00", "Z"),
        "expires_at": exp.isoformat().replace("+00:00", "Z"),
        "ttl_days": ttl_days,
    }


def verify_token(token: str, *, allow_service_principal: bool = False) -> dict[str, Any]:
    """Verify signature + expiry, return the parsed claims.

    Raises AuthError on any failure. Caller should treat any exception
    as "no identity" and fall back to whatever degraded mode applies.
    """
    if not token:
        raise AuthError("missing token")
    token = token.strip()
    if token.lower().startswith("bearer "):
        token = token[7:].strip()
    try:
        claims = jwt.decode(
            token,
            _read_secret(),
            algorithms=[_ALGO],
            issuer=_ISSUER,
            options={"require": ["sub", "exp", "iat"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthError("token expired") from exc
    except jwt.InvalidIssuerError as exc:
        raise AuthError("token issuer mismatch") from exc
    except jwt.InvalidTokenError as exc:
        # Catches signature mismatch, malformed payload, missing claims
        raise AuthError(f"invalid token: {exc}") from exc

    # Defensive — make sure required fields are usable
    if not claims.get("sub"):
        raise AuthError("token missing subject")
    if 'service_principal' in claims and not allow_service_principal:
        # Afvises som standard ALLE steder (WebSocket, bro, vedhaeftninger, ACK, ...); kun Nexus-vejen opt'er ind (se service_principal_token).
        raise AuthError('service principal token not permitted here')
    if 'service_principal' in claims:
        # Husets interne principal har ingen users-raekke: registret er autoriteten (aktiv, ikke tilbagekaldt), og rollen
        # afgoeres HER, ikke af claimet. Se core/services/service_principal_token.py.
        try:
            from core.services.service_principal_token import valider_claims
            claims['role'] = valider_claims(claims)
        except Exception as exc:
            raise AuthError('service principal not valid') from exc
    else:
        try:
            from core.services.canonical_token_authority import validate_claim, writer_enabled
            if 'canonical_generation' not in claims and writer_enabled():
                raise ValueError('account generation unavailable')
            validate_claim(str(claims['sub']), claims)
        except Exception as exc:
            raise AuthError('account generation unavailable') from exc
        if 'canonical_generation' not in claims:
            # Legacy-token: en vedvarende iat-graense overlever rollback af piloten (plan §7).
            try:
                from core.services.legacy_token_floor import kraev_over_graensen
                kraev_over_graensen(claims.get('iat'))
            except Exception as exc:
                raise AuthError('token predates the legacy floor') from exc
    try:
        from core.services.user_erasure_jobs import account_blocked
        if account_blocked(str(claims["sub"])):
            raise AuthError("account disabled")
    except AuthError:
        raise
    except Exception as exc:
        raise AuthError("account state unavailable") from exc
    # Per-token revocation (spec 2026-06-15): en API-nøgle med en jti der står på
    # bloklisten afvises live. JWT'en er ellers selvbærende; dette gør del_user/
    # revoke_api_key effektiv uden at rotere hele auth-secret'en.
    jti = str(claims.get("jti") or "")
    # Et token uden `jti` kan ikke slås ihjel enkeltvis — det er ikke en
    # teoretisk risiko for en ekstern principal: de har lang levetid, står uden
    # for huset, og den eneste udvej ville være at rotere hemmeligheden og
    # smide alle ud. Derfor afvises eksterne tokens uden `jti`: ukendt er ikke
    # det samme som gyldig. Bjørns egne tokens har `sub` uden `external:` og
    # rammes ikke. (3/12-2026: det gamle Claude-token havde 180 dages levetid
    # og kunne ikke tilbagekaldes; det nye bærer en `jti`.)
    if not jti and str(claims.get("sub") or "").startswith("external:"):
        raise AuthError("external token has no jti; reissue required")
    if jti:
        from core.identity.user_db import is_api_key_revoked
        try:
            afvist = is_api_key_revoked(jti)
        except Exception as exc:
            # Ukendt tilstand må ikke betyde «gyldig». En blokliste der ikke kan
            # læses kan ikke udelukke at netop dette token er tilbagekaldt.
            logger.warning(
                "verify_token: blokliste utilgængelig (%s) — afviser token med jti %s",
                exc, jti[:12],
            )
            raise AuthError("revocation state unavailable") from exc
        if afvist:
            raise AuthError("token revoked")
    # En telefon fjernet i desk (19/9-2026, Codex' «Revoke access»): dens tokens
    # dør med det samme — også dem fornyelsen har udstedt siden, for claim'et
    # `enhed` bæres videre. Et register der ikke kan læses kan ikke udelukke at
    # netop denne enhed er fjernet, så ukendt tilstand afviser — samme regel som
    # bloklisten ovenfor (3/12-2026). `telefon_status` svarer `None` for en enhed
    # der ikke er en telefon; det er en KENDT tilstand og afviser ikke.
    enhed = str(claims.get("enhed") or "")
    if enhed:
        from core.runtime.db_devices import telefon_status
        try:
            enheds_status = telefon_status(enhed)
        except Exception as exc:
            logger.warning(
                "verify_token: enhedsregister utilgængeligt (%s) — afviser token med enhed %s",
                exc, enhed[:12],
            )
            raise AuthError("device state unavailable") from exc
        if enheds_status == "fjernet":
            raise AuthError("device removed")
    role = str(claims.get("role") or "member").lower()
    from core.identity.household import is_valid_role
    if not is_valid_role(role):
        raise AuthError(f"invalid role in token: {role!r}")
    claims["role"] = role
    claims["app_id"] = str(claims.get("app_id") or "")
    claims["enhed"] = enhed
    return claims


def session_needs_override(
    claims: dict[str, Any],
    *,
    owner_app_id: str,
    session_id: str,
    now: float | None = None,
) -> bool:
    """True hvis owner-autoritet i denne session KRÆVER en TOTP-override (§6.1).

    Owner-autoritet uden TOTP gælder KUN i owners egen, app-bundne session:
    role==owner OG token.app_id == den registrerede owner_app_id. I enhver anden
    kontekst (fremmed app-ID, member-token, fx Mikkels Discord) kræves TOTP —
    MEDMINDRE override_store allerede har en aktiv, TOTP-verificeret override.

    Override-state læses fra override_store (DB), ALDRIG fra JWT'et — så et stjålet/
    forældet token ikke selv kan bære owner-elevation (bagdørs-invariant §6.0).
    """
    role = str(claims.get("role") or "").lower()
    token_app = str(claims.get("app_id") or "")
    if role == "owner" and owner_app_id and token_app == owner_app_id:
        return False  # bundet owner-session → fri adgang, ingen TOTP
    try:
        from core.services.override_store import is_active
        if is_active(session_id, now=now):
            return False  # gyldig TOTP-override aktiv
    except Exception:
        pass
    return True


def auth_required() -> bool:
    """Should the API reject requests without a valid bearer token?

    Default: false — single-user localhost dev mode is the common case
    and forcing tokens there is friction. Set JARVISX_AUTH_REQUIRED=1
    in the environment (or in runtime.json under "jarvisx_auth_required")
    to flip on full enforcement. Recommended whenever the API is bound
    to anything other than 127.0.0.1.
    """
    env = os.environ.get("JARVISX_AUTH_REQUIRED")
    if env is not None:
        return env.strip() not in {"", "0", "false", "False", "no"}
    try:
        data = _load_settings()
    except _UlaeseligConfig as exc:
        # Kan konfigurationen ikke læses, kan vi ikke vide om auth er slået til
        # — og en ulæselig fil må ikke stille slå den FRA. Fail-closed: hellere
        # afvise end at lukke hvem som helst ind på et gæt.
        logger.error(
            "jarvisx_auth: %s kan ikke laeses (%s) — antager auth PAAKRAEVET.",
            _SETTINGS_FILE, exc,
        )
        return True
    flag = data.get("jarvisx_auth_required")
    if isinstance(flag, bool):
        return flag
    if isinstance(flag, str):
        return flag.strip().lower() in {"1", "true", "yes"}
    return False



from fastapi import Request


# ── FastAPI dependency: owner-only route gate ──────────────────────
# Add to a route with `dependencies=[Depends(require_owner)]` to make it
# return 403 for any caller whose verified bearer token claims a role
# other than owner. Used by Claude-dispatches + Trading endpoints — UI
# already hides those views for members/guests; this is the real fence.

def require_owner(request: Request) -> dict:
    """Raise 401/403 unless the caller carries an owner bearer token.

    Returns the verified claims dict on success so handlers can reuse
    it without re-verifying.
    """
    from fastapi import HTTPException

    auth = request.headers.get("authorization") or ""
    if not auth.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="bearer token required")
    try:
        claims = verify_token(auth)
    except Exception as exc:
        raise HTTPException(status_code=401, detail=f"invalid token: {exc!s}"[:200])
    role = str(claims.get("role") or "").lower()
    if role != "owner":
        raise HTTPException(
            status_code=403,
            detail=f"owner role required (got role={(role or 'none')!r})",
        )
    return claims


# ── FastAPI dependency: husstands-gate ─────────────────────────────
# Til det der er privat for dem der BOR i huset (Sansernes Arkiv).
# Owner og partner slipper ind; member og guest gør ikke.
#
# Dette er IKKE et privilegie-trin mellem member og owner. En partner har
# nøjagtig medlems-rettigheder overalt ellers — se core/identity/household.py.
# Grænsen ligger her, på ruten, og ikke i en klient: en fane kan skiftes ud, og
# en fremtidig desktop-flade skal møde den samme dør.

def require_household(request: Request) -> dict:
    """Raise 401/403 unless the caller lives in the household (owner|partner).

    Returns the verified claims dict on success.
    """
    from fastapi import HTTPException

    from core.identity.household import is_household

    auth = request.headers.get("authorization") or ""
    if not auth.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="bearer token required")
    try:
        claims = verify_token(auth)
    except Exception as exc:
        raise HTTPException(status_code=401, detail=f"invalid token: {exc!s}"[:200])
    role = str(claims.get("role") or "").lower()
    if not is_household(role):
        raise HTTPException(
            status_code=403,
            detail=f"household role required (got role={(role or 'none')!r})",
        )
    return claims
