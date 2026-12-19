"""Højniveau-bruger-adapter (spec 2026-06-15) ovenpå users-tabellen.

Følsomme felter (email, discord_id, totp_seed, api_key) krypteres per-bruger med
keyring_store.get_user_key + encryption.encrypt. email_hash (HMAC-SHA256 over
normaliseret email + en server-pepper) er deterministisk så login kan slå op
uden at dekryptere alle brugere. Aldrig klartekst-password lagret (kun bcrypt).
"""
from __future__ import annotations

import hashlib
import hmac
import uuid
from datetime import datetime, timezone
from typing import Any

from core.identity.passwords import hash_password, verify_password
from core.runtime.secrets import read_runtime_key
from core.services.encryption import decrypt, encrypt
from core.services.keyring_store import get_user_key
from core.runtime import db


class AmbiguousRoutineIdentity(RuntimeError):
    """An external account token matched more than one canonical user."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _norm_email(email: str) -> str:
    return (email or "").strip().lower()


def _email_hash(email: str) -> str:
    """Deterministisk opslags-hash. Pepper fra runtime (eller fast fallback)."""
    try:
        pepper = str(read_runtime_key("user_email_pepper"))
    except Exception:
        pepper = "jarvis-user-email-pepper-v1"
    return hmac.new(pepper.encode("utf-8"), _norm_email(email).encode("utf-8"),
                    hashlib.sha256).hexdigest()


def _enc(user_id: str, value: str) -> bytes:
    if not value:
        return b""
    return encrypt(value.encode("utf-8"), get_user_key(user_id))


def _dec(user_id: str, blob: bytes | None) -> str:
    if not blob:
        return ""
    try:
        return decrypt(bytes(blob), get_user_key(user_id)).decode("utf-8")
    except Exception:
        return ""


def _row_to_public(row: dict[str, Any]) -> dict[str, Any]:
    uid = str(row["user_id"])
    return {
        "user_id": uid,
        "email": _dec(uid, row.get("email_enc")),
        "name": row.get("name", ""),
        "role": row.get("role", "member"),
        "workspace": row.get("workspace", ""),
        "discord_id": _dec(uid, row.get("discord_id_enc")),
        "api_key": _dec(uid, row.get("api_key_enc")),
        "api_key_jti": row.get("api_key_jti", "") or "",
        "has_api_key": bool(row.get("api_key_jti")),
        "email_verified": bool(row.get("email_verified")),
        "tier": row.get("tier", "") or "",
        "muted": bool(row.get("muted")),
        "consent_data_processing": bool(row.get("consent_data_processing")),
        "consent_marketing": bool(row.get("consent_marketing")),
        "consent_blind_access": bool(row.get("consent_blind_access")),
        "created_at": row.get("created_at", ""),
        "updated_at": row.get("updated_at", ""),
        "deleted_at": row.get("deleted_at"),
    }


def create_user(*, email: str, name: str, password: str, role: str = "member",
                workspace: str | None = None) -> dict[str, Any]:
    norm = _norm_email(email)
    if not norm:
        raise ValueError("email påkrævet")
    eh = _email_hash(norm)
    if db.get_user_row_by_email_hash(eh):
        raise ValueError("email allerede registreret")
    user_id = uuid.uuid4().hex
    ws = workspace or user_id
    now = _now()
    db.insert_user_row(
        user_id=user_id, email_hash=eh, email_enc=_enc(user_id, norm), name=name,
        role=role, workspace=ws, password_hash=hash_password(password),
        discord_id_enc=b"", totp_seed_enc=b"", created_at=now, updated_at=now,
    )
    return get_user(user_id)  # type: ignore[return-value]


def get_user(user_id: str) -> dict[str, Any] | None:
    row = db.get_user_row(user_id)
    return _row_to_public(row) if row else None


def find_user_by_email(email: str) -> dict[str, Any] | None:
    row = db.get_user_row_by_email_hash(_email_hash(email))
    return _row_to_public(row) if row else None


def find_user_by_discord_id(discord_id: str) -> dict[str, Any] | None:
    """Resolve one encrypted Discord account to one active canonical user.

    Discord IDs are deliberately not indexed in plaintext.  The bounded user
    registry is decrypted row-by-row and ambiguity fails closed rather than
    selecting an arbitrary account.
    """
    token = str(discord_id or "").strip()
    if not token:
        return None
    matches = [
        user for user in list_users()
        if not user.get("deleted_at") and str(user.get("discord_id") or "") == token
    ]
    if len(matches) > 1:
        raise AmbiguousRoutineIdentity("external identity matched multiple canonical users")
    return matches[0] if matches else None


def verify_login(email: str, password: str, *, include_generation: bool = False) -> dict[str, Any] | None:
    row = db.get_user_row_by_email_hash(_email_hash(email))
    if not row or row.get("deleted_at"):
        return None
    if not verify_password(password, str(row.get("password_hash") or "")):
        return None
    user = _row_to_public(row)
    if include_generation:
        user['canonical_generation'] = int(row['id'])
    return user


def set_google_email(user_id: str, google_email: str, role: str = "member") -> bool:
    """Knyt en Google-email til en konto (migration/linking). STORE-AGNOSTISK:
    skriver til google_login_links så det virker uanset om brugeren bor i SQLite-
    user_db ELLER kun i users.json (owner + nogle members). Gemmer KUN et
    deterministisk hash (GDPR-dataminimering) — aldrig rå Google-email."""
    norm = _norm_email(google_email)
    if not norm or not user_id:
        return False
    eh = _email_hash(norm)
    # Hvis brugeren OGSÅ har en SQLite-login-række, hold kolonnen i sync (back-compat).
    if db.get_user_row(user_id):
        db.update_user_row(user_id, {"google_email_hash": eh, "updated_at": _now()})
    return db.set_google_link(eh, user_id, role, _now())


def has_google_link(user_id: str) -> bool:
    """Har brugeren en Google-konto linket? (vedvarende UI-indikator)."""
    return db.has_google_link_for_user(user_id)


def find_user_by_google_email(google_email: str) -> dict[str, Any] | None:
    """Slå en konto op via sin linkede Google-email. Returnerer {user_id, role}.
    None = ingen forud-oprettet konto (Google-login er IKKE self-service)."""
    norm = _norm_email(google_email)
    if not norm:
        return None
    link = db.get_google_link(_email_hash(norm))
    if link:
        return {"user_id": str(link.get("user_id") or ""), "role": str(link.get("role") or "member")}
    # Fallback: ældre SQLite-kolonne-link.
    row = db.get_user_row_by_google_email_hash(_email_hash(norm))
    return _row_to_public(row) if row else None


def set_email_verified(user_id: str, verified: bool = True) -> bool:
    return db.update_user_row(user_id, {"email_verified": 1 if verified else 0,
                                        "updated_at": _now()})


def mute_user(user_id: str) -> bool:
    return db.update_user_row(user_id, {"muted": 1, "updated_at": _now()})


def unmute_user(user_id: str) -> bool:
    return db.update_user_row(user_id, {"muted": 0, "updated_at": _now()})


def set_quota_tier(user_id: str, tier: str) -> bool:
    if tier not in ("free", "plus", "pro", "owner"):
        raise ValueError(f"ukendt tier '{tier}'")
    return db.update_user_row(user_id, {"tier": tier, "updated_at": _now()})


def set_language(user_id: str, language: str) -> bool:
    """Sæt brugerens sprog-præference (da/en/auto). Self-scope via account-route."""
    if language not in ("da", "en", "auto"):
        raise ValueError(f"ukendt sprog '{language}'")
    return db.update_user_row(user_id, {"language": language, "updated_at": _now()})


def set_consent(user_id: str, *, data_processing: bool | None = None,
                marketing: bool | None = None, blind_access: bool | None = None) -> bool:
    fields: dict[str, Any] = {"updated_at": _now()}
    if data_processing is not None:
        fields["consent_data_processing"] = 1 if data_processing else 0
    if marketing is not None:
        fields["consent_marketing"] = 1 if marketing else 0
    if blind_access is not None:
        fields["consent_blind_access"] = 1 if blind_access else 0
    return db.update_user_row(user_id, fields)


def list_users(*, include_deleted: bool = False) -> list[dict[str, Any]]:
    return [_row_to_public(r) for r in db.list_user_rows(include_deleted=include_deleted)]


# ── API-nøgle-livscyklus (Bjørns tilføjelse 2026-06-15) ──────────────────────
# API-nøgle = en langlivet JarvisX-bearer-token (JWT m. jti). Genereres kun hvis
# tier kvalificerer (plus/pro/owner — over guest/member-gratis). Revokerbar via
# jti-bloklist. add_user (owner/Jarvis) opretter pre-verificerede brugere.

_API_KEY_TIERS = ("plus", "pro", "owner")
_REVOKED_KEY = "revoked_api_tokens"


def _effective_tier(user: dict[str, Any]) -> str:
    """Eksplicit tier vinder. Uden eksplicit tier kvalificerer kun owner-rollen
    (Bjørns regel: API-nøgle kun over guest/member-gratis). Member/guest uden
    betalt tier → 'free' (ingen nøgle indtil opgradering)."""
    t = user.get("tier") or ""
    if t in ("free", "plus", "pro", "owner"):
        return t
    return "owner" if (user.get("role") or "") == "owner" else "free"


def create_api_key(user_id: str, *, ttl_days: int = 365) -> str | None:
    """Mint en langlivet API-nøgle (JWT m. jti) hvis brugerens tier kvalificerer.
    Returnerer token-strengen, eller None hvis tier ikke kvalificerer / ukendt bruger."""
    try:
        from core.services.canonical_token_authority import writer_enabled
        scoped = writer_enabled()
        row = db.get_user_row(user_id) if scoped else None
        user = _row_to_public(row) if row and not row.get('deleted_at') else (None if scoped else get_user(user_id))
    except Exception:
        return None
    if not user:
        return None
    if _effective_tier(user) not in _API_KEY_TIERS:
        return None
    from core.runtime.jarvisx_auth import issue_token
    jti = uuid.uuid4().hex
    try:
        args = {'user_id': user_id, 'role': user['role'], 'ttl_days': ttl_days, 'extra_claims': {'jti': jti}}
        if scoped:
            args['canonical_generation'] = int(row['id'])
        minted = issue_token(**args)
    except (ValueError, KeyError, TypeError):
        return None
    token = minted["token"]
    db.update_user_row(user_id, {"api_key_enc": _enc(user_id, token),
                                 "api_key_jti": jti, "updated_at": _now()})
    return token


def revoke_api_key(user_id: str) -> bool:
    """Revokér brugerens API-nøgle: bloklist dens jti + ryd den lagrede nøgle."""
    row = db.get_user_row(user_id)
    if not row:
        return False
    jti = str(row.get("api_key_jti") or "")
    if jti:
        from core.runtime.db import get_runtime_state_value, set_runtime_state_value
        revoked = get_runtime_state_value(_REVOKED_KEY, [])
        if not isinstance(revoked, list):
            revoked = []
        if jti not in revoked:
            revoked.append(jti)
            set_runtime_state_value(_REVOKED_KEY, revoked[-5000:])
    db.update_user_row(user_id, {"api_key_enc": b"", "api_key_jti": "", "updated_at": _now()})
    return True


def is_api_key_revoked(jti: str) -> bool:
    """Er ``jti`` på bloklisten? Ukendt tilstand KASTER — den læses ikke som «nej».

    Målt 3/12-2026: den tidligere form læste en korrupt blokliste som en tom liste,
    så et tilbagekaldt token blev accepteret netop når staten var i stykker.
    """
    if not jti:
        return False
    from core.runtime.db import get_runtime_state_value_strict
    from core.runtime.db_core import RuntimeStateUnreadable
    revoked = get_runtime_state_value_strict(_REVOKED_KEY, [])
    if not isinstance(revoked, list):
        raise RuntimeStateUnreadable(
            f"revocation list {_REVOKED_KEY!r} has unexpected type {type(revoked).__name__}"
        )
    return jti in revoked


def _provision_workspace(user: dict[str, Any]) -> None:
    """Opret + (§16) krypter brugerens workspace ved oprettelse: mappe + baseline-
    filer (USER.md/MEMORY.md tomme stubs + delt identitet). Idempotent. Member-
    filer krypteres når ENCRYPT_ON_WRITE er on (bootstrap er encryption-aware).
    Fail-soft: en registrering kapsejler ikke fordi bootstrap fejler — men logges."""
    try:
        from core.identity.workspace_bootstrap import bootstrap_user_workspace
        bootstrap_user_workspace(str(user.get("workspace") or user["user_id"]),
                                 display_name=str(user.get("name") or ""))
    except Exception as exc:  # noqa: BLE001
        import logging
        logging.getLogger(__name__).warning(
            "workspace-bootstrap fejlede for %s: %s", user.get("user_id"), exc)


def register_user(*, email: str, name: str, password: str, base_url: str,
                  role: str = "member") -> tuple[dict[str, Any], str]:
    """Selvregistrering (officiel vej): opret bruger (email_verified=0) +
    provisionér workspace (mappe + krypterede baseline-filer) + send verifikations-
    mail. API-nøgle oprettes hvis tier kvalificerer (no-op for free).
    Returnerer (user, token)."""
    from core.identity import email_verify
    user = create_user(email=email, name=name, password=password, role=role)
    _provision_workspace(user)
    create_api_key(user["user_id"])  # no-op hvis tier ikke kvalificerer (free/member)
    token = email_verify.send_verification_email(
        user_id=user["user_id"], email=user["email"], base_url=base_url)
    return get_user(user["user_id"]), token  # type: ignore[return-value]


def verify_email_token(token: str) -> bool:
    """Forbrug et verifikations-token → markér brugeren email_verified."""
    from core.identity import email_verify
    user_id = email_verify.consume_token(token)
    if not user_id:
        return False
    return set_email_verified(user_id, True)


def add_user(*, email: str, name: str, password: str, role: str = "member",
             workspace: str | None = None, tier: str = "") -> dict[str, Any]:
    """Owner/Jarvis' manuelle oprettelse: opretter en FÆRDIG-verificeret bruger
    (omgår mail-verifikation) og giver en API-nøgle hvis tier kvalificerer."""
    user = create_user(email=email, name=name, password=password, role=role,
                       workspace=workspace)
    _provision_workspace(user)
    uid = user["user_id"]
    set_email_verified(uid, True)
    if tier in ("free", "plus", "pro", "owner"):
        db.update_user_row(uid, {"tier": tier, "updated_at": _now()})
    create_api_key(uid)  # no-op hvis tier ikke kvalificerer
    return get_user(uid)  # type: ignore[return-value]


# ── GDPR-sletning + audit (spec §6) ──────────────────────────────────────────
_AUDIT_KEY = "user_audit_log"
_AUDIT_MAX = 1000


def _audit(*, user_id: str, action: str, actor: str) -> None:
    """Append ÉN post til revisionsloggen — atomisk i SQL.

    MÅLT 20/11-2026: den tidligere udgave læste hele listen, appende i Python og
    skrev hele blobben tilbage over to forbindelser. To processer der skrev
    samtidigt tabte en post, og ``db_core``'s read-cache gjorde vinduet større.
    En revisionslog der kan tabe poster er ikke et revisionsspor.

    Nu er append'en én sætning: ``json_insert(..., '$[#]', ...)`` lægger posten
    på arrayet inde i SQLite, så samtidige skrivninger serialiseres af SQLite
    selv. Cap'en skærer til de nyeste poster i kronologisk rækkefølge — også i
    samme sætning — og korrupt indhold erstattes frem for at kaste.
    """
    import json as _json

    from core.runtime.db import connect
    from core.runtime.db_core import clear_runtime_state_cache

    post = _json.dumps(
        {"user_id": user_id, "action": action, "actor": actor, "at": _now()},
        ensure_ascii=False,
    )
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO runtime_state_kv (key, value_json, updated_at)
            VALUES (:key, json_array(json(:post)), :ts)
            ON CONFLICT(key) DO UPDATE SET
                value_json = CASE
                    WHEN json_valid(runtime_state_kv.value_json) = 0
                        THEN json_array(json(:post))
                    WHEN json_type(runtime_state_kv.value_json) != 'array'
                        THEN json_array(json(:post))
                    WHEN json_array_length(runtime_state_kv.value_json) >= :cap
                        THEN json_insert(
                            (SELECT json_group_array(json(value)) FROM (
                                SELECT value FROM (
                                    SELECT key, value
                                    FROM json_each(runtime_state_kv.value_json)
                                    ORDER BY key DESC LIMIT :keep
                                ) ORDER BY key ASC
                            )),
                            '$[#]', json(:post))
                    ELSE json_insert(runtime_state_kv.value_json, '$[#]', json(:post))
                END,
                updated_at = excluded.updated_at
            """,
            {
                "key": _AUDIT_KEY,
                "post": post,
                "ts": _now(),
                "cap": _AUDIT_MAX,
                "keep": _AUDIT_MAX - 1,
            },
        )
    # Read-cachen har TTL 2 s og invalideres ikke af en skrivning uden om den.
    # Uden dette læser egen proces en forældet liste lige efter et skift — den
    # målefælde der fik et virkende fix til at se dødt ud (målt 20/11-2026).
    clear_runtime_state_cache()


def read_audit_log() -> list[dict[str, Any]]:
    """Læs revisionsloggen direkte fra DB — uden om read-cachen.

    Loggen skal kunne efterprøves lige efter et skift, også fra en anden
    proces. Cachen giver op til 2 s efterslæb, og det gjorde et virkende
    rolleskift usynligt for den der verificerede det (målt 20/11-2026). Loggen
    læses ikke i en varm sti, så en frisk DB-læsning er den rigtige pris.
    """
    import json as _json

    from core.runtime.db import connect

    with connect() as conn:
        row = conn.execute(
            "SELECT value_json FROM runtime_state_kv WHERE key = ?", (_AUDIT_KEY,)
        ).fetchone()
    if row is None:
        return []
    try:
        log = _json.loads(str(row["value_json"]))
    except Exception:  # korrupt JSON: hellere en tom log end et brudt kald
        return []
    return log if isinstance(log, list) else []


def delete_user(user_id: str, *, mode: str = "soft", actor: str = "owner") -> bool:
    """mode='soft' → deleted_at-timestamp (fortryd-venlig, grace-period).
    mode='hard' → permanent sletning af user-row + keyring-DEK (GDPR §6.2).
    API-nøglen revokeres altid; audit logges altid."""
    if mode == "hard":
        # Legacy keys lack an authoritative inventory of historical OS and
        # headless backends. Preserve the account and record the unresolved job.
        from core.services.user_erasure_jobs import block_for_unknown_keys
        try:
            block_for_unknown_keys(user_id)
        except ValueError:
            return False
        return False
    if not db.get_user_row(user_id):
        return False
    revoke_api_key(user_id)  # bloklist + ryd API-nøgle uanset mode
    if mode == "hard":
        def _delete_account() -> bool:
            try:
                from core.services.keyring_store import delete_user_key
                delete_user_key(user_id)
            except Exception:
                pass
            return bool(db.hard_delete_user_row(user_id))
        from core.services.discord_dm_attachments import purge_owner_and_call
        ok = purge_owner_and_call(user_id, _delete_account)
    else:
        ok = db.soft_delete_user_row(user_id, deleted_at=_now())
    if ok:
        _audit(user_id=user_id, action=f"delete:{mode}", actor=actor)
    return ok
