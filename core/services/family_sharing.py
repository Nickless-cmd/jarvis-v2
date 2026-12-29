"""Fase 2 familie: privat, delt og gaest — een delings-post pr. ting.

Aktiveret objekttype (Codex-krav): kun chat_document. Ejeren kommer fra
kilden (chat_sessions.owner_user_id via dokumentets session), versionen fra
selve dokumentet, og modtagerrollen fra brugerregistret — aldrig fra
klienten. record_access kaldes i dokumentets laesevej.

Afgrænsning: (owner_user_id, item_kind, item_id) er noeglen; hver erstatning
oeeger generation i samme transaktion (BEGIN IMMEDIATE), saa gamle modtagere
aldrig overlever en ny deling, og en anden ejers post med samme item_id er
en anden post. Delingen er bundet til objektversionen ved oprettelse; en ny
version kraever ny deling.

Gaesteudloeb er pr. modtager og foelger modtagerens rolle fra kilden, ikke
delingens visibility: en gaest i en blandet shared-gruppe kraever et
eksplicit gyldigt udloeb og kan aldrig vaere evig. Rollen genbekraeftes ved
laesning; en rolle, der er aendret siden oprettelse (eller er ugyldig/
slettet), lukker adgangen, indtil ejeren deler paa ny. Ugyldig tidsgrænse
fejler lukket baade ved oprettelse og ved laesning af en korrupt post.
Hvem-kan-se-hvad returneres ved selve objektet.

already_seen_count ved tilbagekaldelse taeller unikke ikke-ejer-modtagere
med tilladt adgang i netop den generation, der tilbagekaldes (beregnet i
samme transaktion); already_seen_access_count er det samlede antal
tilladte laesninger i den generation.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from typing import Callable

from core.identity.household import is_valid_role
from core.runtime.db import connect

SUPPORTED_ITEM_KINDS = ("chat_document",)
DEFAULT_EXPIRY_DAYS = 30
KNOWN_SURFACES = ("cache", "search", "push", "offline_queue")
_SURFACES: dict[str, Callable[[dict], None]] = {}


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
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:  # ugyldig tidsstempel-tekst = ingen gyldig frist (fail-closed)
        return None
    return parsed if parsed.tzinfo else None


def _ensure(conn: sqlite3.Connection) -> None:
    conn.execute("""CREATE TABLE IF NOT EXISTS family_shares (
        owner_user_id TEXT NOT NULL, item_kind TEXT NOT NULL,
        item_id TEXT NOT NULL, generation INTEGER NOT NULL,
        object_version INTEGER NOT NULL, visibility TEXT NOT NULL,
        recipients_json TEXT NOT NULL, created_at TEXT NOT NULL,
        expires_at TEXT, eternal INTEGER NOT NULL DEFAULT 0,
        revoked_at TEXT, revoked_by TEXT,
        PRIMARY KEY (owner_user_id, item_kind, item_id))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS family_access_log (
        id TEXT PRIMARY KEY, owner_user_id TEXT NOT NULL,
        item_kind TEXT NOT NULL, item_id TEXT NOT NULL,
        generation INTEGER, object_version INTEGER,
        user_id TEXT NOT NULL, allowed INTEGER NOT NULL, at TEXT NOT NULL)""")


def _row_to_rec(row: sqlite3.Row) -> dict:
    rec = dict(row)
    try:
        rec["recipients"] = json.loads(rec.pop("recipients_json"))
    except (ValueError, TypeError):
        rec["recipients"] = []
    rec["eternal"] = bool(rec.get("eternal"))
    return rec


def _find(conn: sqlite3.Connection, owner: str, kind: str, item: str) -> dict | None:
    row = conn.execute(
        "SELECT * FROM family_shares WHERE owner_user_id=? AND item_kind=? AND item_id=?",
        (owner, kind, item)).fetchone()
    return _row_to_rec(row) if row else None


def _default_role(user_id: str) -> str | None:
    from core.identity.user_db import get_user
    user = get_user(user_id)
    if not user or user.get("deleted_at"):
        return None
    return str(user.get("role") or "").strip().lower() or None


def create_share(*, owner_user_id: str, item_kind: str, item_id: str,
                 object_version: int, recipients: list[dict],
                 visibility: str = "shared", expires_days: int | None = None,
                 eternal: bool = False, now: datetime | None = None,
                 role_resolver: Callable[[str], str | None] | None = None) -> dict:
    """Opret/erstat deling. recipients: [{user_id, expires_days?}] — rollen
    slaas op i kilden; en klient-oplyst rolle ignoreres."""
    owner = str(owner_user_id or "").strip()
    if not owner:
        raise ValueError("owner_user_id required")
    if item_kind not in SUPPORTED_ITEM_KINDS:
        raise ValueError(f"understoettet objekttype kraeves: {SUPPORTED_ITEM_KINDS}")
    if not isinstance(object_version, int) or isinstance(object_version, bool) or object_version < 1:
        raise ValueError("object_version must be a positive int from the source object")
    if visibility not in ("shared", "guest"):
        raise ValueError("visibility must be shared or guest")
    if eternal and visibility == "guest":
        raise ValueError("gaest kan ikke deles evigt")
    resolve = role_resolver or _default_role
    created = _now(now)
    clean: list[dict] = []
    seen: set[str] = set()
    for r in recipients or []:
        uid = str(r.get("user_id") or "").strip()
        if not uid or uid == owner or uid in seen:
            continue
        seen.add(uid)
        role = str(resolve(uid) or "").strip().lower()
        if not is_valid_role(role) or role == "external_peer":
            raise ValueError(f"modtager uden gyldig rolle i kilden: {uid}")
        if visibility == "guest" and role != "guest":
            raise ValueError("guest-deling kan kun have guest-modtagere")
        if eternal and role == "guest":
            raise ValueError("gaest kan ikke deles evigt")
        days = r.get("expires_days", expires_days)
        if eternal:
            rec_expires = None
        else:
            if days is None:
                if role == "guest":
                    raise ValueError(
                        "gaest kraever eksplicit gyldigt udloeb (fail-closed)")
                days = DEFAULT_EXPIRY_DAYS
            if not isinstance(days, int) or isinstance(days, bool) or days <= 0:
                raise ValueError("ugyldig tidsgrænse for modtager (fail-closed)")
            rec_expires = _iso(created + timedelta(days=days))
        clean.append({"user_id": uid, "role": role, "expires_at": rec_expires})
    if not clean:
        raise ValueError("mindst een navngiven modtager kraeves")
    share_expires = None if eternal else max(
        (c["expires_at"] for c in clean if c["expires_at"]), default=None)
    with connect() as conn:
        conn.row_factory = sqlite3.Row
        _ensure(conn)
        conn.execute("BEGIN IMMEDIATE")
        try:
            prev = _find(conn, owner, item_kind, str(item_id))
            generation = int(prev["generation"]) + 1 if prev else 1
            conn.execute(
                """INSERT INTO family_shares VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(owner_user_id,item_kind,item_id) DO UPDATE SET
                   generation=excluded.generation,
                   object_version=excluded.object_version,
                   visibility=excluded.visibility,
                   recipients_json=excluded.recipients_json,
                   created_at=excluded.created_at,
                   expires_at=excluded.expires_at, eternal=excluded.eternal,
                   revoked_at=NULL, revoked_by=NULL""",
                (owner, item_kind, str(item_id), generation, object_version,
                 visibility, json.dumps(clean), _iso(created), share_expires,
                 int(eternal), None, None))
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        return _find(conn, owner, item_kind, str(item_id))


def _recipient_active(recipient: dict, rec: dict, moment: datetime,
                      resolve: Callable[[str], str | None]) -> bool:
    uid = str(recipient.get("user_id") or "").strip()
    stored_role = str(recipient.get("role") or "").strip().lower()
    if not uid or not is_valid_role(stored_role) or stored_role == "external_peer":
        return False
    # Genbekraeft rollen i kilden ved laesning. Aendret, ugyldig eller
    # slettet rolle lukker adgangen (fail-closed), ogsaa hvis den nye rolle
    # er gaest paa en evig deling eller ikke-laengere-gaest paa en
    # gaestedeling; ejeren maa dele paa ny med den aktuelle rolle.
    current_role = str(resolve(uid) or "").strip().lower()
    if current_role != stored_role:
        return False
    if current_role == "guest" or not rec.get("eternal"):
        expires = _parse(recipient.get("expires_at"))
        return expires is not None and expires > moment  # ugyldig = lukket
    return True


def _active_recipients(rec: dict, moment: datetime,
                       role_resolver: Callable[[str], str | None] | None = None
                       ) -> list[dict]:
    if rec.get("revoked_at"):
        return []
    resolve = role_resolver or _default_role
    return [r for r in rec.get("recipients", [])
            if isinstance(r, dict) and _recipient_active(r, rec, moment, resolve)]


def who_can_see(*, item_kind: str, item_id: str, owner_user_id: str,
                object_version: int | None = None,
                now: datetime | None = None,
                role_resolver: Callable[[str], str | None] | None = None) -> dict:
    base = {"visibility": "private", "owner_user_id": str(owner_user_id),
            "recipients": [], "expires_at": None, "item_kind": item_kind,
            "item_id": str(item_id)}
    with connect() as conn:
        conn.row_factory = sqlite3.Row
        _ensure(conn)
        rec = _find(conn, str(owner_user_id), item_kind, str(item_id))
    if rec is None:
        return base
    if object_version is not None and rec["object_version"] != object_version:
        return {**base, "generation": rec["generation"],
                "shared_object_version": rec["object_version"]}
    active = _active_recipients(rec, _now(now), role_resolver)
    if not active:
        return {**base, "generation": rec["generation"],
                "expires_at": rec.get("expires_at"),
                "revoked_at": rec.get("revoked_at")}
    return {"visibility": rec["visibility"], "owner_user_id": rec["owner_user_id"],
            "recipients": active, "expires_at": rec.get("expires_at"),
            "eternal": rec["eternal"], "generation": rec["generation"],
            "object_version": rec["object_version"],
            "item_kind": item_kind, "item_id": str(item_id)}


def can_read(*, user_id: str, item_kind: str, item_id: str,
             owner_user_id: str, object_version: int | None = None,
             now: datetime | None = None,
             role_resolver: Callable[[str], str | None] | None = None) -> bool:
    uid = str(user_id or "").strip()
    if not uid:
        return False
    if uid == str(owner_user_id):
        return True
    seen = who_can_see(item_kind=item_kind, item_id=item_id,
                       owner_user_id=owner_user_id,
                       object_version=object_version, now=now,
                       role_resolver=role_resolver)
    return any(r.get("user_id") == uid for r in seen["recipients"])


def record_access(*, user_id: str, item_kind: str, item_id: str,
                  owner_user_id: str, object_version: int | None = None,
                  now: datetime | None = None,
                  role_resolver: Callable[[str], str | None] | None = None) -> dict:
    """Adgangslog i laesevejen, samme transaktion som afgoerelsen laeses."""
    moment = _now(now)
    with connect() as conn:
        conn.row_factory = sqlite3.Row
        _ensure(conn)
        conn.execute("BEGIN IMMEDIATE")
        try:
            rec = _find(conn, str(owner_user_id), item_kind, str(item_id))
            uid = str(user_id or "").strip()
            allowed = bool(uid) and (
                uid == str(owner_user_id) or (
                    rec is not None
                    and (object_version is None
                         or rec["object_version"] == object_version)
                    and any(r.get("user_id") == uid
                            for r in _active_recipients(rec, moment, role_resolver))))
            entry = {"id": uuid.uuid4().hex, "owner_user_id": str(owner_user_id),
                     "item_kind": item_kind, "item_id": str(item_id),
                     "generation": rec["generation"] if rec else None,
                     "object_version": object_version, "user_id": uid,
                     "allowed": allowed, "at": _iso(moment)}
            conn.execute(
                "INSERT INTO family_access_log VALUES (?,?,?,?,?,?,?,?,?)",
                (entry["id"], entry["owner_user_id"], item_kind, str(item_id),
                 entry["generation"], object_version, uid, int(allowed),
                 entry["at"]))
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return entry


def list_access_log(*, owner_user_id: str, item_kind: str | None = None,
                    item_id: str | None = None) -> list[dict]:
    with connect() as conn:
        conn.row_factory = sqlite3.Row
        _ensure(conn)
        rows = conn.execute(
            "SELECT * FROM family_access_log WHERE owner_user_id=? ORDER BY at, rowid",
            (str(owner_user_id),)).fetchall()
    out = []
    for row in rows:
        entry = dict(row)
        entry["allowed"] = bool(entry["allowed"])
        if item_kind is not None and entry["item_kind"] != item_kind:
            continue
        if item_id is not None and entry["item_id"] != item_id:
            continue
        out.append(entry)
    return out


def revoke_share(*, owner_user_id: str, item_kind: str, item_id: str,
                 now: datetime | None = None) -> dict:
    moment = _now(now)
    with connect() as conn:
        conn.row_factory = sqlite3.Row
        _ensure(conn)
        conn.execute("BEGIN IMMEDIATE")
        try:
            rec = _find(conn, str(owner_user_id), item_kind, str(item_id))
            if rec is None:
                conn.rollback()
                raise ValueError("ingen deling fundet for ejeren")
            # Generationen, der tilbagekaldes: den aktuelle foer oegning,
            # eller (ved gentaget tilbagekaldelse) den allerede
            # tilbagekaldte generation, som er den aktuelle minus een.
            revoked_generation = int(rec["generation"]) - (
                1 if rec.get("revoked_at") else 0)
            row = conn.execute(
                """SELECT COUNT(DISTINCT user_id), COUNT(*)
                   FROM family_access_log
                   WHERE owner_user_id=? AND item_kind=? AND item_id=?
                     AND generation=? AND allowed=1 AND user_id<>?""",
                (str(owner_user_id), item_kind, str(item_id),
                 revoked_generation, str(owner_user_id))).fetchone()
            already_seen, already_seen_accesses = int(row[0]), int(row[1])
            if not rec.get("revoked_at"):
                conn.execute(
                    """UPDATE family_shares SET revoked_at=?, revoked_by=?,
                       generation=generation+1
                       WHERE owner_user_id=? AND item_kind=? AND item_id=?""",
                    (_iso(moment), str(owner_user_id), str(owner_user_id),
                     item_kind, str(item_id)))
                rec = _find(conn, str(owner_user_id), item_kind, str(item_id))
            conn.commit()
        except ValueError:
            raise
        except Exception:
            conn.rollback()
            raise
    surfaces: dict[str, str] = {}
    for name in KNOWN_SURFACES:
        fn = _SURFACES.get(name)
        if fn is None:
            surfaces[name] = "not_registered"
            continue
        try:
            fn(dict(rec))
            surfaces[name] = "invalidated"
        except Exception as exc:
            surfaces[name] = f"error: {exc}"
    return {"status": "revoked", "item_kind": item_kind,
            "item_id": str(item_id), "generation": rec["generation"],
            "revoked_generation": revoked_generation,
            "revoked_at": rec["revoked_at"], "surfaces": surfaces,
            "already_seen_count": already_seen,
            "already_seen_access_count": already_seen_accesses,
            "note": "Tilbagekaldelse virker fremad. Allerede set kan ikke usynliggoeres."}
