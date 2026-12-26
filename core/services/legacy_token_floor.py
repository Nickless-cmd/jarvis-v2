"""Vedvarende ``iat``-graense for LEGACY-tokens (uden ``canonical_generation``) — rollback maa ikke genaktivere doede tokens.

PROBLEMET (plan §7): med ``canonical_token_generation_pilot`` TIL afvises legacy-tokens; slaas piloten FRA igen, accepteres de.
Legacy-tokens uden ``jti`` kan ikke tilbagekaldes enkeltvis, saa et rollback genoplivede dem — og en fornyelse/refresh af dem
udstedte et NYT legacy-token med friskt ``iat`` derefter.

LOESNINGEN: en monoton, vedvarende nedre graense i ``runtime_state_kv`` (``legacy_token_iat_floor``, epoch-sekunder). Et token
uden generation og med ``iat`` under graensen afvises UANSET pilotens tilstand. Stemplede tokens (generation) og
serviceprincipal-tokens (registeret er autoriteten) ramnes ikke. Haandhaeves i ``verify_token``, ``token_renewal.renew`` og
opaque refresh (``refresh_tokens``); pairing-/API-noegle-tokens er JWT'er og gaar gennem ``verify_token``.

REGLER
* Ingen nogle sat = ingen graense (adfaerden er uaendret). Nogle sat men ulaeselig/ugyldig = legacy-tokens AFVISES (en
  graense vi ikke kan laese kan ikke udelukkes) — afviger bevidst fra plan §7 pkt. 6, der foreslog fail-open.
* Graensen kan kun HAEVES af ``raise_floor`` (atomisk, ``BEGIN IMMEDIATE``, aldrig over nu + skaev). En saenkning er et separat,
  navngivet kald (``lower_floor``) der kraever aarsag og aktoer; begge skriver en revisionspost i SAMME transaktion.
* Laesning er FRISK mod databasen (ingen proces-cache): jarvis-api og jarvis-runtime er to processer.
"""
from __future__ import annotations

import json
import math
import time

KEY = "legacy_token_iat_floor"
AUDIT_KEY = "legacy_token_iat_floor_audit"
_SKAEV_S = 5
_MAX_AUDIT = 200
_FREMTID_S = 300


class FloorViolation(ValueError):
    """Tokenets iat er ugyldigt eller ligger under den laesbare graense."""


class FloorUnavailable(RuntimeError):
    """Graensen kan ikke laeses; adgang skal afvises uden at doemme tokenet ugyldigt."""


def _connect():
    from core.runtime import db_core
    from core.runtime.readonly_shared import shared_readonly
    return shared_readonly(db_core.DB_PATH)


def read_floor() -> int | None:
    """Graensen, ``None`` hvis den aldrig er sat. ``ValueError`` hvis den ER sat men ugyldig."""
    conn = _connect()
    try:
        row = conn.execute("SELECT value_json FROM runtime_state_kv WHERE key=?", (KEY,)).fetchone()
    finally:
        conn.close()
    if row is None:
        return None
    value = json.loads(row[0])
    if type(value) is not int or value <= 0:
        raise ValueError("legacy token floor invalid")
    return value


def kraev_over_graensen(iat: object, *, now: float | None = None) -> None:
    """Afvis legacy-token ved brud; en ulæselig graense fejler lukket separat."""
    try:
        floor = read_floor()
    except Exception as exc:  # graensen er sat men ulaeselig: legacy-tokens kan ikke frikendes
        raise FloorUnavailable("legacy token floor unreadable") from exc
    if floor is None:
        return
    if type(iat) not in (int, float) or isinstance(iat, bool) or not math.isfinite(iat) or iat <= 0:
        raise FloorViolation("legacy token iat invalid")
    if iat > (time.time() if now is None else now) + _FREMTID_S:
        raise FloorViolation("legacy token iat in the future")
    if iat < floor:
        raise FloorViolation("legacy token below floor")


def _skriv(value: int | None, *, action: str, reason: str, actor: str, guard) -> dict:
    from core.runtime import db_core
    reason, actor = str(reason or "").strip(), str(actor or "").strip()
    if not reason or not actor:
        raise ValueError("reason and actor are required")
    with db_core.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT value_json FROM runtime_state_kv WHERE key=?", (KEY,)).fetchone()
        old = None
        if row is not None:
            try:
                old = json.loads(row[0])
            except ValueError:  # ulaeselig JSON: kan kun repareres af lower_floor
                old = "<ulaeselig>"
            if (type(old) is not int or old <= 0) and action == "raise":
                raise ValueError("existing legacy token floor is invalid; repair with lower_floor")
            if type(old) is not int or old <= 0:
                old = f"<ugyldig:{str(row[0])[:40]}>"
        guard(old)
        stamp = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
        if value is None:
            conn.execute("DELETE FROM runtime_state_kv WHERE key=?", (KEY,))
        else:
            conn.execute("INSERT INTO runtime_state_kv (key,value_json,updated_at) VALUES (?,?,?) "
                         "ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, updated_at=excluded.updated_at",
                         (KEY, json.dumps(value), stamp))
        arow = conn.execute("SELECT value_json FROM runtime_state_kv WHERE key=?", (AUDIT_KEY,)).fetchone()
        audit = json.loads(arow[0]) if arow is not None else []
        audit.append({"at": stamp, "action": action, "old": old, "new": value, "actor": actor, "reason": reason})
        conn.execute("INSERT INTO runtime_state_kv (key,value_json,updated_at) VALUES (?,?,?) "
                     "ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, updated_at=excluded.updated_at",
                     (AUDIT_KEY, json.dumps(audit[-_MAX_AUDIT:]), stamp))
    from core.runtime import db_core
    db_core.clear_runtime_state_cache()  # raa SQL ovenfor omgaar skrive-gennemloebet; ingen anden laeser i egen proces maa se en gammel vaerdi
    return {"old": old, "new": value, "action": action}


def raise_floor(value: int, *, reason: str, actor: str) -> dict:
    """Haev graensen til ``value`` (idempotent ved lighed). ``ValueError`` hvis det ville saenke den eller ligge i fremtiden."""
    if type(value) is not int or value <= 0:
        raise ValueError("floor must be a positive integer")
    if value > time.time() + _SKAEV_S:
        raise ValueError("floor must not be in the future")

    def guard(old):
        if old is not None and value < old:
            raise ValueError("floor can only be raised; use lower_floor")
    return _skriv(value, action="raise", reason=reason, actor=actor, guard=guard)


def lower_floor(value: int | None, *, expected_old: int | str | None, bekraeft: str, reason: str, actor: str) -> dict:
    """Eksplicit, revideret saenkning (``None`` fjerner graensen). Genaktiverer legacy-tokens mellem de to graenser.

    Beskyttet mod utilsigtet brug: (1) ``expected_old`` SKAL vaere den vaerdi graensen har lige nu (compare-and-set i samme
    transaktion — en forældet eller gættet forudsætning afvises), (2) ``bekraeft`` skal vaere noejagtigt ``bekraeftelse(old, new)``
    (viser konsekvensen), (3) ingen rute/daemon kalder den (AST-vagt i testen); kun ``scripts/legacy_floor.py``."""
    if value is not None and (type(value) is not int or value <= 0):
        raise ValueError("floor must be a positive integer or None")

    def guard(old):
        if old != expected_old and not (isinstance(old, str) and old.startswith("<") and expected_old == "invalid"):
            raise ValueError(f"expected_old does not match the current floor ({old!r})")
        if bekraeft != bekraeftelse(old, value):
            raise ValueError("confirmation text does not match")
    return _skriv(value, action="lower", reason=reason, actor=actor, guard=guard)


def bekraeftelse(old: object, new: int | None) -> str:
    """Den noegagtige tekst der skal gives til ``lower_floor`` — vist af CLI'en sammen med konsekvensen."""
    gammel = "UGYLDIG" if isinstance(old, str) else ("INGEN" if old is None else old)
    return f"JEG FORSTAAR AT LEGACY-TOKENS MED iat MELLEM {new if new is not None else 'INGEN'} OG {gammel} GENAKTIVERES"
