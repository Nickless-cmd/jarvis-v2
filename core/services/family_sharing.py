"""Fase 2 familie: privat, delt og gaest — een delings-post pr. ting.

Grundregel: hvem kan se hvad er altid synligt, foer deling sker. Privat er
standard (ingen post = kun ejeren). Delt er et eksplicit valg pr. ting med
navngivne modtagere. Gaest er tidsbegraenset og afgraenset til een ting.
Deling udloeber som standard; evig deling er et bevidst valg (eternal=True),
ikke en forglemmelse.

Adgangslog skrives server-side ved hver laesning og er synlig for ejeren.
Tilbagekaldelse virker fremad, propagerer til registrerede flader (cache,
soegning, push, offline-koe) og giver kvittering pr. flade; allerede set kan
ikke usynliggoeres, og kvitteringen siger det aerligt med antallet.

Konto-scope udledes server-side fra sessionen af kalderen (API-ruten);
denne service stoler aldrig paa en klient-oplyst ejer alene — ejeren er
parameteren, ruten saetter den fra sessionen.

DB-backed (runtime_state_kv), samme moenster som share_guard_store.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Callable

from core.identity.household import is_valid_role
from core.runtime.db import get_runtime_state_value, set_runtime_state_value

_SHARES_KEY = "family_shares"
_LOG_KEY = "family_access_log"
_MAX_SHARES = 1000
_MAX_LOG = 5000
DEFAULT_EXPIRY_DAYS = 30

# Flader tilbagekaldelse skal ramme. Registreres af de systemer der ejer
# fladen; en uregistreret flade er en navngivet mangel i kvitteringen,
# ikke en tavs succes.
_SURFACES: dict[str, Callable[[dict], None]] = {}
KNOWN_SURFACES = ("cache", "search", "push", "offline_queue")


def register_surface(name: str, invalidate: Callable[[dict], None]) -> None:
    if name not in KNOWN_SURFACES:
        raise ValueError(f"ukendt flade: {name}")
    _SURFACES[name] = invalidate


def _now(now: datetime | None) -> datetime:
    return now or datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _parse(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _load_shares() -> list[dict]:
    raw = get_runtime_state_value(_SHARES_KEY, [])
    return raw if isinstance(raw, list) else []


def _save_shares(items: list[dict]) -> None:
    set_runtime_state_value(_SHARES_KEY, items[-_MAX_SHARES:])


def _load_log() -> list[dict]:
    raw = get_runtime_state_value(_LOG_KEY, [])
    return raw if isinstance(raw, list) else []


def _save_log(items: list[dict]) -> None:
    set_runtime_state_value(_LOG_KEY, items[-_MAX_LOG:])


def _find(item_kind: str, item_id: str) -> dict | None:
    for rec in _load_shares():
        if rec.get("item_kind") == item_kind and rec.get("item_id") == item_id:
            return rec
    return None


def create_share(
    *,
    owner_user_id: str,
    item_kind: str,
    item_id: str,
    recipients: list[dict],
    visibility: str = "shared",
    expires_days: int | None = None,
    eternal: bool = False,
    now: datetime | None = None,
) -> dict:
    """Opret eller erstat delings-posten for een ting. Returnerer posten.

    recipients: [{user_id, role}] med roller fra household.VALID_ROLES.
    Gaest kraever udloeb; eternal er kun tilladt som bevidst valg og
    aldrig for gaest.
    """
    owner = str(owner_user_id or "").strip()
    if not owner:
        raise ValueError("owner_user_id required")
    if visibility not in ("shared", "guest"):
        raise ValueError("visibility must be shared or guest")
    clean: list[dict] = []
    for r in recipients or []:
        uid = str(r.get("user_id") or "").strip()
        role = str(r.get("role") or "").strip().lower()
        if not uid or uid == owner:
            continue
        if not is_valid_role(role) or role == "external_peer":
            raise ValueError(f"ugyldig rolle for modtager: {role}")
        if visibility == "guest" and role != "guest":
            raise ValueError("guest-deling kan kun have guest-modtagere")
        clean.append({"user_id": uid, "role": role})
    if not clean:
        raise ValueError("mindst een navngiven modtager kraeves")
    if eternal and visibility == "guest":
        raise ValueError("gaest kan ikke deles evigt")
    created = _now(now)
    if eternal:
        expires_at = None
    else:
        days = expires_days if expires_days is not None else DEFAULT_EXPIRY_DAYS
        if days <= 0:
            raise ValueError("expires_days must be positive")
        expires_at = _iso(created + timedelta(days=days))
    rec = {
        "id": uuid.uuid4().hex,
        "item_kind": str(item_kind),
        "item_id": str(item_id),
        "owner_user_id": owner,
        "recipients": clean,
        "visibility": visibility,
        "created_at": _iso(created),
        "expires_at": expires_at,
        "eternal": bool(eternal),
        "revoked_at": None,
        "revoked_by": None,
    }
    items = [r for r in _load_shares()
             if not (r.get("item_kind") == rec["item_kind"]
                     and r.get("item_id") == rec["item_id"])]
    items.append(rec)
    _save_shares(items)
    return rec


def _active(rec: dict | None, now: datetime) -> bool:
    if rec is None or rec.get("revoked_at"):
        return False
    expires = _parse(rec.get("expires_at"))
    return expires is None or expires > now


def who_can_see(*, item_kind: str, item_id: str, owner_user_id: str,
                now: datetime | None = None) -> dict:
    """Hvem-kan-se-hvad til selve tingen. Ingen post = privat."""
    rec = _find(str(item_kind), str(item_id))
    moment = _now(now)
    if rec is None or rec.get("owner_user_id") != str(owner_user_id):
        return {"visibility": "private", "owner_user_id": str(owner_user_id),
                "recipients": [], "expires_at": None}
    if not _active(rec, moment):
        return {"visibility": "private", "owner_user_id": rec["owner_user_id"],
                "recipients": [], "expires_at": rec.get("expires_at"),
                "revoked_at": rec.get("revoked_at")}
    return {"visibility": rec["visibility"], "owner_user_id": rec["owner_user_id"],
            "recipients": list(rec["recipients"]),
            "expires_at": rec.get("expires_at"), "eternal": rec.get("eternal", False)}


def can_read(*, user_id: str, item_kind: str, item_id: str,
             owner_user_id: str, now: datetime | None = None) -> bool:
    uid = str(user_id or "").strip()
    if not uid:
        return False
    if uid == str(owner_user_id):
        return True
    rec = _find(str(item_kind), str(item_id))
    if rec is None or rec.get("owner_user_id") != str(owner_user_id):
        return False
    if not _active(rec, _now(now)):
        return False
    return any(r.get("user_id") == uid for r in rec.get("recipients", []))


def record_access(*, user_id: str, item_kind: str, item_id: str,
                  owner_user_id: str, now: datetime | None = None) -> dict:
    """Server-side adgangslog ved hver laesning. Returnerer logposten
    med allowed, saa kalderen kan afvise i samme greb."""
    moment = _now(now)
    allowed = can_read(user_id=user_id, item_kind=item_kind, item_id=item_id,
                       owner_user_id=owner_user_id, now=moment)
    entry = {
        "id": uuid.uuid4().hex,
        "item_kind": str(item_kind),
        "item_id": str(item_id),
        "owner_user_id": str(owner_user_id),
        "user_id": str(user_id or ""),
        "allowed": allowed,
        "at": _iso(moment),
    }
    log = _load_log()
    log.append(entry)
    _save_log(log)
    return entry


def list_access_log(*, owner_user_id: str, item_kind: str | None = None,
                    item_id: str | None = None) -> list[dict]:
    """Adgangslog synlig for ejeren — kun ejerens egne ting."""
    out = []
    for entry in _load_log():
        if entry.get("owner_user_id") != str(owner_user_id):
            continue
        if item_kind is not None and entry.get("item_kind") != item_kind:
            continue
        if item_id is not None and entry.get("item_id") != item_id:
            continue
        out.append(entry)
    return out


def revoke_share(*, owner_user_id: str, item_kind: str, item_id: str,
                 now: datetime | None = None) -> dict:
    """Tilbagekald deling. Kun ejeren. Propagerer til registrerede
    flader og returnerer kvittering pr. flade plus aerlig besked om
    allerede set."""
    rec = _find(str(item_kind), str(item_id))
    if rec is None or rec.get("owner_user_id") != str(owner_user_id):
        raise ValueError("ingen deling fundet for ejeren")
    moment = _now(now)
    if not rec.get("revoked_at"):
        rec["revoked_at"] = _iso(moment)
        rec["revoked_by"] = str(owner_user_id)
        items = [rec if r.get("id") == rec["id"] else r for r in _load_shares()]
        _save_shares(items)
    surfaces: dict[str, str] = {}
    for name in KNOWN_SURFACES:
        fn = _SURFACES.get(name)
        if fn is None:
            surfaces[name] = "not_registered"
            continue
        try:
            fn(dict(rec))
            surfaces[name] = "invalidated"
        except Exception as exc:  # kvitteringen skal sige det, ikke skjule det
            surfaces[name] = f"error: {exc}"
    already_seen = sum(
        1 for e in list_access_log(owner_user_id=owner_user_id,
                                   item_kind=str(item_kind), item_id=str(item_id))
        if e.get("allowed") and e.get("user_id") != str(owner_user_id))
    return {
        "status": "revoked",
        "item_kind": str(item_kind),
        "item_id": str(item_id),
        "revoked_at": rec["revoked_at"],
        "surfaces": surfaces,
        "already_seen_count": already_seen,
        "note": "Tilbagekaldelse virker fremad. Allerede set kan ikke usynliggoeres.",
    }
