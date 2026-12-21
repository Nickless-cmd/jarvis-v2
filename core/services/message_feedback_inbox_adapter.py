"""Inbox-adapter for den månedlige `message_feedback`-gennemgang.

Durabelt bevis: `message_feedback`-tabellen indeholder stemmer (up/down).
Gennemgangen markeres først gennemgået EFTER vækningen er planlagt, så
resolveren må ikke kræve ugennemgåede rækker (ellers bliver authority inaktiv
lige efter booking). Scope er ejerens silo.
"""
from __future__ import annotations

from core.services import inbox_wake_common as common
from core.services.inbox_binding import SourceAuthority

SOURCE_KIND = "message_feedback"
SOURCE_ID = "maanedlig"


def build_occurrence(nu_iso: str, message_ids: list[str]) -> str:
    return f"{str(nu_iso)[:7]}:{common.digest(*sorted(message_ids))}"


def _har_stemmer() -> bool:
    from core.runtime.db_core import ClosingConnection, _make_connection
    try:
        with _make_connection(ClosingConnection) as conn:
            row = conn.execute(
                "SELECT 1 FROM message_feedback WHERE vote IN ('up','down') LIMIT 1"
            ).fetchone()
    except Exception:  # self-safe: manglende tabel/DB → ingen stemmer (fail-closed)
        return False
    return row is not None


def resolve_authority(source_id: str, occurrence_id: str) -> SourceAuthority | None:
    occ = str(occurrence_id or "").strip()
    if str(source_id or "").strip() != SOURCE_ID or not occ or not _har_stemmer():
        return None
    scope = common.silo_scope(common.operator_owner())
    if scope is None:
        return None
    return common.authority(SOURCE_KIND, SOURCE_ID, occ, scope,
                            lineage="message_feedback:maanedlig")


def wake_gate(auth: SourceAuthority) -> tuple[bool, str]:
    return common.wake_gate(SOURCE_KIND, auth)
