"""Inbox-adapter for `central`-kildetypen — Centralen og dæmoner → fælles inbox.

Den durable post bor i `state_store`-nøglen `central-inbox-posts`, og authority
udledes af netop den record (samme mønster som `ci_inbox_adapter`). En dæmon
publicerer gennem `publish`, som er den verificerede vej gennem `wake_gateway`.
"""
from __future__ import annotations

import logging
from dataclasses import asdict

from core.runtime import state_store
from core.services import inbox_wake_common as common
from core.services.inbox_binding import InboxScope, SourceAuthority, authority_from_dict

logger = logging.getLogger(__name__)
_POSTS = "central-inbox-posts"
SOURCE_KIND = "central"
OCCURRENCE = "post"


def posts() -> dict:
    return state_store.load_json(_POSTS, {})


def _remember(source_id: str, record: dict) -> None:
    with state_store.med_laas(_POSTS):
        saved = posts()
        if source_id not in saved:
            saved[source_id] = record
            state_store.save_json_strict(_POSTS, saved)


def _forget(source_id: str) -> None:
    """Fjern en record hvis registreringen blev afvist — så et nyt forsøg kan prøve."""
    with state_store.med_laas(_POSTS):
        saved = posts()
        if source_id in saved:
            del saved[source_id]
            state_store.save_json_strict(_POSTS, saved)


def resolve_authority(source_id: str, occurrence_id: str) -> SourceAuthority | None:
    record = posts().get(str(source_id or ""))
    if not record or str(occurrence_id or "") != OCCURRENCE:
        return None
    try:
        scope = InboxScope(**(record.get("scope") or {}))
    except TypeError:  # ukendt scope-form → ingen authority (fail-closed)
        return None
    return common.authority(SOURCE_KIND, str(source_id), OCCURRENCE, scope,
                            lineage=f"central:{source_id}")


def wake_gate(auth: SourceAuthority) -> tuple[bool, str]:
    return common.wake_gate(SOURCE_KIND, auth)


def source_event(post: dict, event: str) -> bool:
    binding = post["binding"]
    return (
        event in {"accepted", "terminal"}
        and resolve_authority(binding["source_id"], binding["occurrence_id"])
        == authority_from_dict(binding)
    )


def publish(*, source_id: str, text: str, owner: str = "",
            session_id: str = "", importance: str = "normal") -> dict:
    """Opret (idempotent) en central-post i indbakken gennem den verificerede vej."""
    sid = str(source_id or "").strip()
    tekst = str(text or "").strip()
    if not sid or not tekst:
        return {"status": "rejected", "grund": "mangler_felter"}
    if sid in posts():
        return {"status": "deduped", "grund": "allerede_publiceret", "source_id": sid}
    ejer = str(owner or "").strip() or common.operator_owner()
    if not ejer:
        return {"status": "rejected", "grund": "ingen_bruger"}
    scope = common.scope_for(ejer, session_id)
    if scope is None:
        return {"status": "rejected", "grund": "ingen_scope"}
    _remember(sid, {"scope": asdict(scope), "text": tekst})
    from core.services import wake_gateway
    svar = wake_gateway.anmod_om_vaekning(
        kilde=SOURCE_KIND, sag=sid, tekst=tekst, bruger_id=ejer,
        source_kind=SOURCE_KIND, source_id=sid, occurrence_id=OCCURRENCE,
        importance=importance, origin=SOURCE_KIND,
    )
    if svar.get("status") not in {"queued", "deduped"}:
        _forget(sid)
    return svar
