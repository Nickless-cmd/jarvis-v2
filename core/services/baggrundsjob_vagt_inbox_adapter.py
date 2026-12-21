"""Inbox-adapter for `baggrundsjob_vagt`-vækninger (baggrundsjob færdigt).

ÆRLIG BEGRÆNSNING: jobbet lever på operatørens maskine (bro-kald) og har ingen
lokal durabel række at verificere mod. Authority er derfor kun «operatørens
silo findes og jobbet er navngivet» — owner-binding er durabel, jobbets
eksistens er ikke. Se rapporten; en fuld booking-verifikation kræver at vagten
persisterer sit fund (fx i `state_store`) før den beder om vækning.
"""
from __future__ import annotations

from core.services import inbox_wake_common as common
from core.services.inbox_binding import SourceAuthority

SOURCE_KIND = "baggrundsjob_vagt"


def build_occurrence(job_id: str, exit_code: object) -> str:
    return f"{job_id}:{exit_code if exit_code not in (None, '') else 'ukendt'}"


def resolve_authority(source_id: str, occurrence_id: str) -> SourceAuthority | None:
    jid = str(source_id or "").strip()
    occ = str(occurrence_id or "").strip()
    if not jid or not occ.startswith(f"{jid}:"):
        return None
    scope = common.silo_scope(common.operator_owner())
    if scope is None:
        return None
    return common.authority(SOURCE_KIND, jid, occ, scope, lineage=f"baggrundsjob:{jid}")


def wake_gate(auth: SourceAuthority) -> tuple[bool, str]:
    return common.wake_gate(SOURCE_KIND, auth)
