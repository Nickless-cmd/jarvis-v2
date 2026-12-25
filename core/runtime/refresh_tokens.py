"""Refresh-token-rotation (spec §22.6).

Eksisterende JWT (jarvisx_auth) er access-token. Dette lag tilføjer:
- **Access token**: kortlivet (default 30 min) — udstedt via jarvisx_auth.issue_token
- **Refresh token**: 7 dages TTL, opaque (secrets), lagret KUN som sha256-hash i
  runtime_state (rå token forlader aldrig serveren efter udstedelse)
- **Rotation**: hvert refresh invaliderer den gamle refresh-token + udsteder en ny
- **Revocation**: revoke_all(user_id) invaliderer alle brugerens refresh-tokens

Additivt — rører ikke eksisterende issue_token/verify_token. Cross-proces via
runtime_state-DB. Token-tyveri giver derved kun kortvarig adgang.
"""
from __future__ import annotations

import hashlib
import json
import secrets
import time

_ACCESS_TTL_SECONDS = 30 * 60     # 30 minutter
_REFRESH_TTL_SECONDS = 7 * 24 * 3600
_DB_PREFIX = "refresh:"
_USER_INDEX_PREFIX = "refresh_user:"


def _hash(token: str) -> str:
    return hashlib.sha256(str(token or "").encode("utf-8")).hexdigest()


def _now() -> float:
    return time.time()


def _kv():
    from core.runtime.db import get_runtime_state_value, set_runtime_state_value
    return get_runtime_state_value, set_runtime_state_value


def _index_add(user_id: str, h: str) -> None:
    get, set_ = _kv()
    key = _USER_INDEX_PREFIX + user_id
    try:
        hashes = json.loads(get(key, "[]") or "[]")
    except Exception:
        hashes = []
    if h not in hashes:
        hashes.append(h)
    set_(key, json.dumps(hashes))


def issue_refresh_token(user_id: str, *, canonical_generation: int | None = None) -> str:
    """Udsted en ny refresh-token til brugeren. Returnerer den RÅ token (vises kun
    her); kun hash'en lagres."""
    uid = str(user_id or "").strip()
    if not uid:
        raise ValueError("user_id påkrævet")
    try:
        from core.services.user_erasure_jobs import account_blocked
        if account_blocked(uid):
            raise ValueError('user removed')
    except ValueError:
        raise
    except Exception:
        raise ValueError('account state unavailable') from None
    try:
        from core.services.canonical_token_authority import active_generation, require_generation, writer_enabled
        pilot = writer_enabled()
        if canonical_generation is None and pilot:
            canonical_generation = active_generation(uid)
        if canonical_generation is not None:
            require_generation(uid, canonical_generation)
        if writer_enabled() != pilot:
            raise ValueError('token pilot state changed')
    except Exception:
        raise ValueError('account generation unavailable') from None
    token = secrets.token_urlsafe(32)
    h = _hash(token)
    _, set_ = _kv()
    record = {
        "user_id": uid, "expires_at": _now() + _REFRESH_TTL_SECONDS, "active": True,
        "issued_at": int(_now()),  # legacy-iat-graensen (core/services/legacy_token_floor.py) maaler mod dette
    }
    if canonical_generation is not None:
        record['canonical_generation'] = canonical_generation
    set_(_DB_PREFIX + h, json.dumps(record))
    _index_add(uid, h)
    return token


def _verified_refresh_record(token: str) -> dict | None:
    get, _ = _kv()
    try:
        rec = json.loads(get(_DB_PREFIX + _hash(token), "") or "{}")
    except Exception:
        return None
    if not rec or not rec.get("active"):
        return None
    if float(rec.get("expires_at") or 0) < _now():
        return None
    uid = str(rec.get("user_id") or "")
    if not uid:
        return None
    try:
        from core.services.user_erasure_jobs import account_blocked
        if account_blocked(uid):
            return None
        from core.services.canonical_token_authority import validate_claim, writer_enabled
        if 'canonical_generation' not in rec and writer_enabled():
            return None
        validate_claim(uid, rec)
        if 'canonical_generation' not in rec:
            # Poster fra foer issued_at fandtes har intet bevis for at ligge efter graensen: afvises hvis en graense er sat.
            from core.services.legacy_token_floor import kraev_over_graensen
            kraev_over_graensen(rec.get('issued_at'))
        return rec
    except Exception:
        return None


def verify_refresh_token(token: str) -> str | None:
    """Returnér user_id hvis refresh-token er gyldig (aktiv + ikke udløbet), ellers None."""
    rec = _verified_refresh_record(token)
    return str(rec['user_id']) if rec else None


def _deactivate(h: str) -> None:
    get, set_ = _kv()
    try:
        rec = json.loads(get(_DB_PREFIX + h, "") or "{}")
    except Exception:
        rec = {}
    if rec:
        rec["active"] = False
        set_(_DB_PREFIX + h, json.dumps(rec))


def rotate_refresh_token(token: str, *, app_id: str = "") -> dict:
    """Veksl en refresh-token til et nyt access+refresh-par. Den gamle refresh-token
    invalideres (rotation, §22.6). Returnerer {ok, access_token, refresh_token} eller
    {ok: False, reason}."""
    rec = _verified_refresh_record(token)
    if rec is None:
        return {"ok": False, "reason": "invalid_or_expired"}
    uid = str(rec['user_id'])
    _deactivate(_hash(token))                     # rotation: gammel ugyldiggøres
    try:
        new_refresh = (issue_refresh_token(uid, canonical_generation=rec['canonical_generation'])
                       if 'canonical_generation' in rec else issue_refresh_token(uid))
    except ValueError:
        return {"ok": False, "reason": "invalid_or_expired"}
    # Rollen følger brugeren (issue_token defaulter member); ukendt → member.
    role = "member"
    try:
        from core.identity.users import find_user_by_discord_id
        from core.services.bridge_identity import kontekst_id
        u = find_user_by_discord_id(kontekst_id(uid))        # en kanonisk principal (K) opløses til kontoens eksterne id; ellers ville ejeren blive «member»
        if u is not None and getattr(u, "role", "") in {"owner", "member", "guest"}:
            role = u.role
    except Exception:
        pass
    from core.runtime.jarvisx_auth import issue_token
    try:
        args = {'user_id': uid, 'role': role, 'ttl_seconds': _ACCESS_TTL_SECONDS, 'app_id': app_id}
        if 'canonical_generation' in rec:
            args['canonical_generation'] = rec['canonical_generation']
        access = issue_token(**args)
    except ValueError:
        _deactivate(_hash(new_refresh))
        return {"ok": False, "reason": "invalid_or_expired"}
    return {"ok": True, "access_token": access.get("token", ""), "refresh_token": new_refresh}


def revoke_all(user_id: str) -> int:
    """Invalidér ALLE brugerens refresh-tokens (§22.6 + !revoke-override). Returnerer
    antal deaktiverede."""
    uid = str(user_id or "").strip()
    get, _ = _kv()
    # Alle id-former for samme ejer (rå, kanonisk, kontekst): en tilbagekaldelse må ikke overse tokens der er indekseret under den anden form.
    from core.services.bridge_identity import bro_noegle, kontekst_id
    former = list(dict.fromkeys(x for x in (uid, bro_noegle(uid), kontekst_id(uid)) if x))
    hashes: list[str] = []
    for f in former:
        try:
            hashes.extend(h for h in json.loads(get(_USER_INDEX_PREFIX + f, "[]") or "[]") if h not in hashes)
        except Exception:  # et ulæseligt indeks for én id-form må ikke stoppe tilbagekaldelsen af de øvrige former
            continue
    n = 0
    for h in hashes:
        _deactivate(h)
        n += 1
    return n
