"""Fælles byggeklodser til de fire «system»-vækningskilders inbox-adaptere.

Målt 21/12-2026: `message_feedback`, `living_executive`, `agent_completion` og
`baggrundsjob_vagt` kaldte `anmod_om_vaekning` uden `source_kind`/`bruger_id`.
`evaluate_authority('', '', '')` svarede `unknown_source`, og gatewayen afviste
med `ingen_bruger` — ingen post, ingen vækning. Hver kilde har nu sin egen
adapter (samme mønster som `recurring_inbox_adapter`); dette modul holder kun
det de deler: ejer-opslag, silo-scope og SourceAuthority-bygning. Alt er pure
SELECT — ingen skrivning, ingen DDL.
"""
from __future__ import annotations

import hashlib
import logging
from typing import Any

from core.services import inbox_binding as binding
from core.services.inbox_binding import InboxScope, SourceAuthority

logger = logging.getLogger(__name__)


def digest(*parts: Any) -> str:
    """Stabilt, kort fingeraftryk til occurrence_id (samme input → samme id)."""
    raw = "\x1f".join(str(p or "") for p in parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def operator_owner() -> str:
    """Kanonisk ejer-id for systemkilder, eller "" hvis ejeren ikke kan udledes."""
    try:
        from core.identity.owner_resolver import owner_user_id
        raw = str(owner_user_id() or "").strip()
    except Exception:  # self-safe: intet ejer-opslag → ingen authority (fail-closed)
        return ""
    return binding.canonical_owner(raw) if raw else ""


def silo_scope(owner: str) -> InboxScope | None:
    """Ejerens system-silo; kun hvis brugeren findes, ikke er slettet og har workspace."""
    if not owner:
        return None
    from core.runtime import db
    user = db.get_user_row(owner)
    if not user or user.get("deleted_at") or not user.get("workspace"):
        return None
    return InboxScope(owner_id=owner, domain="system", session_id="",
                      workspace=str(user.get("workspace") or ""),
                      workspace_kind="", workspace_root="")


def scope_for(owner: str, session: str = "") -> InboxScope | None:
    """Verificeret session-scope hvis sessionen er ejerens, ellers silo'en."""
    if session:
        scope = binding._session_scope(owner, session)
        if scope is not None:
            return scope
    return silo_scope(owner)


def authority(kind: str, source_id: str, occurrence_id: str, scope: InboxScope,
              *, lineage: str, active: bool = True) -> SourceAuthority:
    return SourceAuthority(
        scope=scope, source_kind=kind, source_id=source_id,
        occurrence_id=occurrence_id,
        authority_ref=f"{kind}:{source_id}:{occurrence_id}",
        revision=1, wake_allowed=True, active=active,
        due_at="", lineage=lineage,
    )


def wake_gate(kind: str, auth: SourceAuthority) -> tuple[bool, str]:
    if not isinstance(auth, SourceAuthority) or auth.source_kind != kind:
        return False, "source_mismatch"
    if not auth.active:
        return False, "inactive_authority"
    return True, "ok"
