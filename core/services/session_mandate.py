"""Session- eller tidsbundet mandat — så et mandat holder gennem flere ture.

PROBLEMET (målt 3/12-2026)
Bjørn skrev «Du har fuld mandat» som en TUR-instruks. Næste tur var den væk,
og han måtte gentage den. Det er ikke en adfærds-direktiv (det lag er
`behavioral_decisions` — «sådan skal du opføre dig»). Et mandat er en
MYNDIGHED: «dette må du gøre, indtil X». Den skal kunne læses i prompten
hver tur indtil den udløber eller tilbagekaldes.

TO SLAGS SCOPE
* ``session`` — gælder kun den session der gav den, indtil den tilbagekaldes.
  Bruges når mandatet hører til et arbejdsforløb, ikke til en varighed.
* ``time``    — gælder alle sessioner indtil ``expires_at``.

INVARIANT — INGEN NEDTÆLLING
Sektionen må ikke indeholde et tal der ændrer sig hver tur (fx «47 min
tilbage»). Prompt-cachen matcher fra begyndelsen: en sektion der ændrer sig
tur for tur koster hele værktøjsarrayet og samtalen hver gang
(se `prompt_sections/section_placement.py`). Kun det FASTE udløbstidspunkt
vises, så teksten er byte-identisk indtil mandatet skifter tilstand.

UDLØB ER EN MÅLING, IKKE EN PÅSTAND
``active()`` filtrerer på ``time.time()`` ved hvert kald. Et udløbet mandat
forsvinder af sig selv fra prompten uden at nogen skal rydde op — og det
bliver stående i lageret som historik med sin ``expires_at``.
"""
from __future__ import annotations

import logging
import time
import uuid
from typing import Any

from core.runtime import state_store

logger = logging.getLogger(__name__)

STORE = "session_mandates"
SCOPES = ("session", "time")
MAX_TEXT = 2000


def _load() -> dict[str, Any]:
    data = state_store.load_json_private(STORE, {})
    return data if isinstance(data, dict) else {}


def _save(data: dict[str, Any]) -> None:
    state_store.save_json_private(STORE, data)


def _now() -> float:
    return time.time()


def _iso(ts: float | None) -> str:
    if not ts:
        return ""
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


def grant(
    text: str,
    *,
    scope: str = "session",
    session_id: str = "",
    ttl_seconds: int = 0,
    granted_by: str = "bjorn",
    covers: list[str] | tuple[str, ...] | None = None,
    owner_role: str = "",
    owner_principal: str = "",
) -> dict[str, Any]:
    """Giv et mandat. Returnerer posten som den blev gemt.

    ``scope='session'`` kræver ``session_id``. ``scope='time'`` kræver
    ``ttl_seconds > 0`` — ellers ville det være et evigt mandat, og det er
    præcis den slags der aldrig bliver taget tilbage.
    """
    body = str(text or "").strip()
    if not body:
        raise ValueError("mandat-teksten må ikke være tom")
    if len(body) > MAX_TEXT:
        body = body[: MAX_TEXT - 1].rstrip() + "…"
    scope = str(scope or "session").strip().lower()
    if scope not in SCOPES:
        raise ValueError(f"ukendt scope {scope!r} — brug en af {SCOPES}")
    sid = str(session_id or "").strip()
    if scope == "session" and not sid:
        raise ValueError("scope='session' kræver session_id")
    try:
        ttl = int(ttl_seconds or 0)
    except (TypeError, ValueError):
        ttl = 0
    if scope == "time" and ttl <= 0:
        raise ValueError("scope='time' kræver ttl_seconds > 0")

    if covers and not (str(owner_role).lower() == "owner" and str(owner_principal).strip()):
        # The model-facing `mandate_grant` tool never passes these, so a model
        # cannot mint a machine-readable mandate for itself.
        raise ValueError("maskinlæsbar dækning (covers) kræver verificeret ejer-rolle og -identitet")
    cover_list = sorted({str(c).strip() for c in (covers or []) if str(c).strip()})
    now = _now()
    record = {
        "mandate_id": f"man_{uuid.uuid4().hex[:16]}",
        "text": body,
        "scope": scope,
        "session_id": sid,
        "granted_by": str(granted_by or "bjorn"),
        "created_at": now,
        "expires_at": (now + ttl) if ttl > 0 else 0.0,
        "status": "active",
        "revoked_at": 0.0,
        "revoked_reason": "",
        # Maskinlæsbar dækning (4/12-2026). Tekst er en prompt-sektion; kun
        # `covers` kan en gate læse. Et mandat uden `covers` dækker ingen
        # gate — fail closed.
        "covers": cover_list,
    }
    record["seal"] = _seal(record)
    with state_store.med_laas(STORE):
        data = _load()
        data[record["mandate_id"]] = record
        _save(data)
    logger.info(
        "mandat givet: %s scope=%s session=%s ttl=%s",
        record["mandate_id"], scope, sid or "-", ttl or "-",
    )
    return record


OWNER_GRANTERS = frozenset({"bjorn", "owner"})


def _seal(record: dict[str, Any]) -> str:
    """Tamper-evident digest over the fields a gate relies on.

    Not a secret-keyed signature: it catches edits to `covers`/`expires_at`/
    `granted_by` made without going through `grant`, not an attacker who can
    rewrite the whole store and recompute it.
    """
    import hashlib
    import json

    core = {k: record.get(k) for k in (
        "mandate_id", "scope", "session_id", "granted_by", "created_at",
        "expires_at", "covers")}
    return hashlib.sha256(
        json.dumps(core, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def verify_valid(
    mandate_id: str, *, session_id: str = "", now: float | None = None,
) -> tuple[bool, str]:
    """Er mandatet ægte, aktivt og i scope — uafhængigt af hvad det dækker?

    Skilt fra ``verify_coverage`` fordi gyldighed og dækning er to spørgsmål:
    et mandat kan være ægte og aktivt uden at dække en given operation, og et
    dækkende mandat kan være udløbet. Et mandat-ID alene er en PÅSTAND, ikke et
    bevis (Bjørn 8/12-2026) — derfor skal begge kunne afgøres hver for sig, så
    en kalder ikke kan nøjes med det ene og tro det andet er bevist.
    """
    mid = str(mandate_id or "").strip()
    if not mid:
        return False, "mandat-id er påkrævet"
    record = _load().get(mid)
    if not isinstance(record, dict):
        return False, f"ukendt mandat {mid}"
    if str(record.get("granted_by") or "").strip().lower() not in OWNER_GRANTERS:
        return False, "mandatet er ikke givet af ejeren"
    if str(record.get("seal") or "") != _seal(record):
        return False, "mandatets segl passer ikke — mandatet er ændret uden om grant()"
    ts = _now() if now is None else float(now)
    if str(record.get("status") or "") != "active":
        return False, f"mandatet er {record.get('status')}"
    if not _is_active(record, now=ts, session_id=session_id):
        return False, "mandatet er udløbet eller gælder ikke for denne session"
    return True, ""


def verify_coverage(
    mandate_id: str, capability: str, *, session_id: str = "", now: float | None = None,
) -> tuple[bool, str]:
    """Does ONE named mandate cover ``capability`` right now?

    Re-reads the store on every call, so revocation and expiry take effect at
    the next dispatch and an authorization can never outlive its mandate.
    ``capability`` is matched exactly or against a ``prefix:*`` cover.

    Gyldighed og scope afgøres først af ``verify_valid``; dækningen kommer
    bagefter. Rækkefølgen er ikke kosmetik: et udløbet mandat må ikke se ud
    som et der blot ikke dækker.
    """
    ok, why = verify_valid(mandate_id, session_id=session_id, now=now)
    if not ok:
        return False, why
    cap = str(capability or "").strip()
    if not cap:
        return False, "kapabilitet er påkrævet"
    record = _load().get(str(mandate_id).strip())
    for cover in record.get("covers") or []:
        c = str(cover)
        if c == cap or (c.endswith(":*") and cap.startswith(c[:-1])):
            return True, ""
    return False, f"mandatet dækker ikke «{cap}»"


def covers_for(mandate_id: str) -> list[str]:
    """Mandatets maskinlæsbare dækning — tom liste hvis det ikke findes.

    Offentlig fordi ``may_delegate`` skal kunne afgøre om et gyldigt mandat
    overhovedet dækker NOGET: et mandat uden ``covers`` er en prompt-sektion,
    ikke en autorisation, og må ikke give delegerbar myndighed.
    """
    record = _load().get(str(mandate_id or "").strip())
    if not isinstance(record, dict):
        return []
    return [str(c).strip() for c in (record.get("covers") or []) if str(c).strip()]


def _is_active(record: dict[str, Any], *, now: float, session_id: str) -> bool:
    if str(record.get("status") or "") != "active":
        return False
    expires = float(record.get("expires_at") or 0.0)
    if expires and expires <= now:
        return False
    if str(record.get("scope") or "") == "session":
        return str(record.get("session_id") or "") == str(session_id or "")
    return True


def active(session_id: str = "", *, now: float | None = None) -> list[dict[str, Any]]:
    """Aktive, ikke-udløbne mandater der gælder for ``session_id``.

    Sorteret nyeste først, så det senest givne mandat læses først.
    """
    ts = _now() if now is None else float(now)
    data = _load()
    hits = [r for r in data.values() if _is_active(r, now=ts, session_id=session_id)]
    hits.sort(key=lambda r: float(r.get("created_at") or 0.0), reverse=True)
    return hits


def list_all() -> list[dict[str, Any]]:
    """Alle mandater, nyeste først — også udløbne og tilbagekaldte."""
    data = _load()
    rows = list(data.values())
    rows.sort(key=lambda r: float(r.get("created_at") or 0.0), reverse=True)
    return rows


def revoke(mandate_id: str, *, reason: str = "") -> dict[str, Any]:
    """Tilbagekald ét mandat. Kræver en grund — et tavst tilbagekald er
    ikke efterprøvbart bagefter."""
    mid = str(mandate_id or "").strip()
    if not mid:
        raise ValueError("mandate_id er påkrævet")
    why = str(reason or "").strip()
    if not why:
        raise ValueError("revoke kræver en reason")
    with state_store.med_laas(STORE):
        data = _load()
        record = data.get(mid)
        if not record:
            raise ValueError(f"ukendt mandat {mid!r}")
        if str(record.get("status") or "") == "revoked":
            return record
        record["status"] = "revoked"
        record["revoked_at"] = _now()
        record["revoked_reason"] = why
        data[mid] = record
        _save(data)
    logger.info("mandat tilbagekaldt: %s — %s", mid, why)
    return record


def section(session_id: str = "", *, now: float | None = None) -> str:
    """Prompt-sektionen, eller ``''`` når intet mandat er aktivt.

    Tom streng er den normale tilstand og koster nul bytes — den stabile
    prompt er byte-identisk med før mandatet blev bygget.
    """
    rows = active(session_id, now=now)
    if not rows:
        return ""
    lines: list[str] = []
    for r in rows:
        expires = float(r.get("expires_at") or 0.0)
        if expires:
            head = (
                f"⚖️ MANDAT FRA {str(r.get('granted_by') or 'bjorn').upper()} "
                f"(aktivt — givet {_iso(float(r.get('created_at') or 0.0))}, "
                f"udløber {_iso(expires)}):"
            )
        else:
            head = (
                f"⚖️ MANDAT FRA {str(r.get('granted_by') or 'bjorn').upper()} "
                f"(aktivt for denne session — givet "
                f"{_iso(float(r.get('created_at') or 0.0))}):"
            )
        lines.append(head)
        lines.append(str(r.get("text") or ""))
    lines.append(
        "Mandatet er givet af Bjørn og gælder indtil det udløber eller "
        "tilbagekaldes — han skal ikke gentage det. Grænsen er stadig "
        "runtime-policy: et mandat udvider hvad jeg må inden for den, "
        "ikke hvad der kræver hans godkendelse i en gate."
    )
    return "\n".join(lines)
