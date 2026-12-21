"""Idempotent repair of open inbox rows that predate owner-binding (binding_version=0).

Kanonisk vej: ``db_inbox_admission.rebind_item`` med en authority genopbygget af
kildens egen durable post. Rækken selv er ingen kilde — en tom ``binding_json``
oplyser hverken kilde, occurrence eller scope. Derfor binder vi KUN når:

1. rækkens ``kilde_id`` præcis matcher ``occurrence_key(owner, kind, source_id,
   occurrence)`` for en kilde vi kender fra durable journal-poster, og
2. kildens resolver (``evaluate_authority(action='register')``) stadig kan
   rekonstruere en aktiv authority, og
3. ``rebind_item`` (ejer-autentificeret, start-reservation) godkender.

Alt andet bliver stående som ``legacy_unbound`` med en synlig grund i
``admission_reason`` (``legacy_unbound:<hvorfor>``). Intet bliver droppet, og
intet bliver gættet. Kør i ejerens autentificerede kontekst (rebind_item kræver
``current_user_id() == bruger_id``).
"""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

REPAIR_REASON = "legacy_repair:source_verified"
NO_SOURCE = "legacy_unbound:no_durable_source"
# Transiente afslag må ikke brændes ind som grund — næste kørsel prøver igen.
_TRANSIENT = frozenset({"busy", "owner_required", "authority_unavailable"})


def _journal_sources(owner: str) -> dict[str, tuple[str, str, str]]:
    """kilde_id -> (kind, source_id, occurrence) fra durable wake-journal."""
    from core.runtime.db_inbox_admission import occurrence_key
    from core.services import in_flight_runs as ifr
    from core.services.inbox_binding import canonical_owner

    index: dict[str, tuple[str, str, str]] = {}
    for rec in ifr._load().values():
        kind = str(rec.get("source_kind") or "").strip()
        sid = str(rec.get("source_id") or "").strip()
        occ = str(rec.get("occurrence_id") or "").strip()
        raw_owner = str(rec.get("force_user_id") or "").strip()
        if not (kind and sid and occ and raw_owner):
            continue
        if canonical_owner(raw_owner) != owner:
            continue
        index[occurrence_key(owner, kind, sid, occ)] = (kind, sid, occ)
    return index


def _set_reason(row_id: int, reason: str) -> bool:
    from core.runtime import db_inbox as db
    with db.connect() as conn:
        cur = conn.execute(
            "UPDATE inbox_items SET admission_reason=? WHERE id=? AND binding_version=0 "
            "AND status=? AND admission_state='unassigned' AND admission_reason!=?",
            (reason, row_id, db.STATUS_AABEN, reason))
        conn.commit()
        return cur.rowcount > 0


def repair_legacy_unbound(*, owner: str, dry_run: bool = False) -> dict[str, Any]:
    """Bind det der kan bindes; markér resten. Idempotent (bundne rækker springes over)."""
    from core.runtime import db_inbox as db
    from core.runtime.db_inbox_admission import rebind_item
    from core.services.inbox_binding import canonical_owner, evaluate_authority

    owner = canonical_owner(owner)
    out: dict[str, Any] = {"owner": owner, "dry_run": dry_run, "bound": 0, "marked": 0,
                           "unchanged": 0, "retry_later": 0, "reasons": {}, "bound_ids": []}
    if not owner:
        out["status"] = "unknown_owner"
        return out
    with db.connect() as conn:
        db._ensure_skema(conn)
        rows = conn.execute(
            "SELECT * FROM inbox_items WHERE bruger_id=? AND status=? AND binding_version=0 "
            "AND admission_state='unassigned' ORDER BY id", (owner, db.STATUS_AABEN)).fetchall()
    sources = _journal_sources(owner)

    def tally(reason: str) -> None:
        out["reasons"][reason] = out["reasons"].get(reason, 0) + 1

    for row in rows:
        post = db._post_fra_raekke(row)
        src = sources.get(row["kilde_id"])
        if src is None:
            reason = NO_SOURCE
        else:
            decision = evaluate_authority(*src, action="register")
            if decision.allowed:
                if dry_run:
                    out["bound"] += 1
                    tally("would_bind")
                    continue
                res = rebind_item(post, decision.authority, reason=REPAIR_REASON)
                if res.get("status") == "ok":
                    out["bound"] += 1
                    out["bound_ids"].append(row["kilde_id"])
                    tally("bound")
                    continue
                why = str(res.get("reason") or "denied")
                if why in _TRANSIENT:
                    out["retry_later"] += 1
                    tally(why)
                    continue
                reason = f"legacy_unbound:{why}"
            else:
                if decision.reason in _TRANSIENT:
                    out["retry_later"] += 1
                    tally(decision.reason)
                    continue
                reason = f"legacy_unbound:{decision.reason}"
        tally(reason)
        if dry_run:
            continue
        if _set_reason(row["id"], reason):
            out["marked"] += 1
        else:
            out["unchanged"] += 1
    out["status"] = "ok"
    return out
