"""Continuity-v1 inkrement 4: pagineret detaljevisning («scoped read operation», spec §8.1).

Projektionen til modellen er bevidst kort; her kan de præcise rækker hentes, side for side.
Hver side GENAUTORISERES mod den nuværende revision og det nuværende publikum og destination:
en tilbagekaldelse mellem to sider giver ingen flere rækker. En cursor er bundet til revisionen,
publikummet og et udløb; en udløbet reference kræver en ny autoriseret forespørgsel. Svaret bærer
kildetider og en ENS redaktionsmarkering («audience_scoped»), så en afvisning ikke afslører hvor
meget der blev skjult. En slettet post kan ikke genskabes: den findes ikke i den nuværende revision.

Det er et bibliotek: det er IKKE registreret som et værktøj Jarvis kan kalde. Det kræver en
beslutning om hans værktøjsregister og følger med inkrement 5.
"""
from __future__ import annotations

import base64
import hashlib
import json
from datetime import datetime, timedelta
from typing import Any

from core.services.continuity_records import Audience, parse_utc, utc_iso
from core.services.continuity_store import ContinuityStore
from core.services.continuity_views import authorized_view_current
from core.services.continuity_voice import safe_reason

DEFAULT_PAGE = 20
MAX_PAGE = 100
CURSOR_TTL_SECONDS = 600

#: Hvilke felter en sektion må udlevere (hvidliste), og hvilket der er rækkens kildetid.
_SECTIONS: dict[str, dict[str, Any]] = {
    "episodes": {
        "fields": ("subject", "opened_at", "closed_at", "count", "duration_s", "evidence_ids", "time_uncertain"),
        "start": "opened_at", "end": "closed_at",
    },
    "unknown_intervals": {
        "fields": ("source", "start", "end", "state", "reason", "evidence_ids"),
        "start": "start", "end": "end",
    },
    "obligations": {
        "fields": ("obligation_id", "type", "state", "facets", "due_at", "opened_at", "evidence_ids"),
        "start": "opened_at", "end": None,
    },
}


def _audience_hash(audience: Audience) -> str:
    raw = f"{audience.owner_id}|{audience.workspace}|{audience.mode}|{audience.destination}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]


def _encode(payload: dict[str, Any]) -> str:
    return base64.urlsafe_b64encode(json.dumps(payload, sort_keys=True).encode("utf-8")).decode("ascii")


def _decode(cursor: str) -> dict[str, Any] | None:
    try:
        data = json.loads(base64.urlsafe_b64decode(cursor.encode("ascii") + b"=" * (-len(cursor) % 4)))
    except (ValueError, UnicodeError):  # ikke en cursor vi har udstedt
        return None
    if not isinstance(data, dict) or not {"rev", "ref", "aud", "off", "sec", "exp"} <= data.keys():
        return None
    return data


def _result(status: str, **extra: Any) -> dict[str, Any]:
    return {"status": status, "rows": [], "remaining": 0, "next_cursor": None,
            "redaction": "audience_scoped", **extra}


def _overlaps(row: dict[str, Any], spec: dict[str, Any], interval: tuple[str, str], now: datetime) -> bool:
    start = parse_utc(row[spec["start"]])
    end_value = row.get(spec["end"]) if spec["end"] else None
    end = parse_utc(end_value) if end_value else now
    return start <= parse_utc(interval[1]) and end >= parse_utc(interval[0])


def _shape(row: dict[str, Any], spec: dict[str, Any], fields: tuple[str, ...]) -> dict[str, Any]:
    shaped = {f: row.get(f) for f in fields}
    if "reason" in shaped:
        shaped["reason"] = safe_reason(str(shaped["reason"] or ""))
    shaped["source_time"] = row[spec["start"]]
    return shaped


def read_detail(
    store: ContinuityStore, partition: str, audience: Audience, *,
    detail_ref: str, section: str, now: datetime,
    interval: tuple[str, str] | None = None, fields: list[str] | None = None,
    page_size: Any = DEFAULT_PAGE, cursor: str | None = None,
) -> dict[str, Any]:
    view = authorized_view_current(store, partition, audience)
    if view["status"] != "ok":
        return _result(view["status"])  # forældet eller tom: ingen rækker ud fra den gamle
    if detail_ref != view["detail_ref"]:
        return _result("expired")       # referencen hører til en ældre revision
    spec = _SECTIONS.get(section)
    if spec is None:
        return _result("invalid_section")
    if isinstance(page_size, bool) or not isinstance(page_size, int) or page_size < 1:
        return _result("invalid_page_size")
    page_size = min(page_size, MAX_PAGE)

    offset = 0
    if cursor is not None:
        data = _decode(cursor)
        if data is None or data["aud"] != _audience_hash(audience) or data["sec"] != section:
            return _result("cursor_invalid")
        if data["ref"] != view["detail_ref"] or data["rev"] != view["revision"]:
            return _result("expired")
        try:
            if parse_utc(data["exp"]) < now:
                return _result("expired")
            offset = int(data["off"])
        except (ValueError, TypeError):  # en cursor med ødelagt udløb eller offset er ikke vores
            return _result("cursor_invalid")

    rows = list(view[section])
    if interval is not None:
        rows = [r for r in rows if _overlaps(r, spec, interval, now)]
    rows.sort(key=lambda r: (parse_utc(r[spec["start"]]), json.dumps(r, sort_keys=True, default=str)))
    chosen = tuple(f for f in (fields or spec["fields"]) if f in spec["fields"])
    page = rows[offset:offset + page_size]
    remaining = max(0, len(rows) - (offset + len(page)))
    expires = utc_iso(now + timedelta(seconds=CURSOR_TTL_SECONDS))
    next_cursor = _encode({
        "rev": view["revision"], "ref": view["detail_ref"], "aud": _audience_hash(audience),
        "off": offset + len(page), "sec": section, "exp": expires,
    }) if remaining else None
    return {
        "status": "ok", "section": section, "rows": [_shape(r, spec, chosen) for r in page],
        "remaining": remaining, "next_cursor": next_cursor, "redaction": "audience_scoped",
        "revision": view["revision"], "detail_ref": view["detail_ref"], "expires_at": expires,
    }
