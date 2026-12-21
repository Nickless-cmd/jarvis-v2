"""Inbox-adapter for `living_executive`-impulsvækninger.

Impulsen har ingen egen durabel tabel. Det durable bevis er sessionens
oprettelses-ejer (`chat_sessions.owner_user_id`): `source_id` er sessionen
(eller `silo` uden session), og scope kun session-bundet hvis den tilhører
ejeren. Intet ambient: ejeren er operatørens kanoniske id.
"""
from __future__ import annotations

from core.services import inbox_wake_common as common
from core.services.inbox_binding import SourceAuthority

SOURCE_KIND = "living_executive"
SILO = "silo"


def source_id_for(session_id: str) -> str:
    return str(session_id or "").strip() or SILO


def build_occurrence(impuls_id: str, tekst: str, opgave_id: str = "") -> str:
    return f"{impuls_id or 'ukendt'}:{common.digest(tekst, opgave_id)}"


def resolve_authority(source_id: str, occurrence_id: str) -> SourceAuthority | None:
    sid = str(source_id or "").strip()
    occ = str(occurrence_id or "").strip()
    if not sid or not occ:
        return None
    owner = common.operator_owner()
    if not owner:
        return None
    if sid == SILO:
        scope = common.silo_scope(owner)
    else:
        # Ikke-ejerens session må ALDRIG falde tilbage til silo'en.
        from core.services import inbox_binding as binding
        scope = binding._session_scope(owner, sid)
    if scope is None:
        return None
    return common.authority(SOURCE_KIND, sid, occ, scope, lineage=f"living_executive:{sid}")


def wake_gate(auth: SourceAuthority) -> tuple[bool, str]:
    return common.wake_gate(SOURCE_KIND, auth)
