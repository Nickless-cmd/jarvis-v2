"""Server-owned inbox source adapter for legacy `recurring_tasks` wakes.

Målt 21/12-2026: `recurring_tasks._fire_due` kaldte `anmod_om_vaekning` uden
`source_kind`/`source_id`/`occurrence_id`. `evaluate_authority('', '', '')`
svarede `unknown_source`, og hver eneste recurring-vækning blev parkeret som
`unassigned` (`binding_version=0`) — så `inbox_idle_waker` (som kun ser
`binding_version>0`) aldrig så den. Rutinerne var stille døde efter rev3.

Authority udledes udelukkende af den durabare `recurring_tasks`-række:
ejerskab, status, og den konkrete forekomst (`next_fire_at`).
"""
from __future__ import annotations

from typing import Any

from core.services import inbox_binding as binding
from core.services.inbox_binding import InboxScope, SourceAuthority

SOURCE_KIND = "recurring"


def _read_task(task_id: str) -> dict[str, Any] | None:
    """Pure SELECT på en dedikeret forbindelse. Ingen skrivning, ingen DDL."""
    from core.runtime.db_core import ClosingConnection, _make_connection

    try:
        with _make_connection(ClosingConnection) as conn:
            row = conn.execute(
                "SELECT * FROM recurring_tasks WHERE task_id=?", (str(task_id),),
            ).fetchone()
    except Exception:  # self-safe: manglende tabel/DB → tomt svar (None), aldrig et gæt
        return None
    return dict(row) if row is not None else None


def _scope_for(task: dict[str, Any], owner: str) -> InboxScope | None:
    """Session-scope når opgaven hører til en samtale, ellers ejerens silo."""
    session = str(task.get("session_id") or "").strip()
    if not session and str(task.get("execution_mode") or "") == "session":
        try:
            from core.services.recurring_tasks import fire_session_id

            session = str(fire_session_id(str(task.get("task_id") or "")) or "").strip()
        except Exception:  # self-safe: ukendt adresse → siloen, aldrig et gæt
            session = ""
    if session:
        return binding._session_scope(owner, session)
    from core.runtime import db

    user = db.get_user_row(owner)
    if not user or user.get("deleted_at") or not user.get("workspace"):
        return None
    return InboxScope(
        owner_id=owner, domain="system", session_id="",
        workspace=str(user.get("workspace") or ""),
        workspace_kind="", workspace_root="",
    )


def resolve_authority(source_id: str, occurrence_id: str) -> SourceAuthority | None:
    """Pure SELECT resolver for en recurring_tasks-forekomst."""
    task_id = str(source_id or "").strip()
    occ = str(occurrence_id or "").strip()
    if not task_id or not occ:
        return None
    task = _read_task(task_id)
    if task is None:
        return None
    owner = binding.canonical_owner(str(task.get("user_id") or ""))
    if not owner:
        return None
    next_fire = str(task.get("next_fire_at") or "")
    last_fired = str(task.get("last_fired_at") or "")
    # Forekomsten er next_fire_at ved fyring; efter _advance er den flyttet til
    # last_fired_at, mens posten stadig bærer den gamle next_fire_at.
    if occ != next_fire and occ != last_fired:
        return None
    scope = _scope_for(task, owner)
    if scope is None:
        return None
    status = str(task.get("status") or "").strip().lower()
    return SourceAuthority(
        scope=scope,
        source_kind=SOURCE_KIND,
        source_id=task_id,
        occurrence_id=occ,
        authority_ref=f"recurring:{task_id}:{occ}",
        revision=1,
        wake_allowed=(str(task.get("execution_mode") or "") == "session"),
        active=(status == "active"),
        due_at=occ,
        lineage=f"recurring:{task_id}",
    )


def wake_gate(auth: SourceAuthority) -> tuple[bool, str]:
    """Fail-closed gate: kun en aktiv session-rutine må vække en samtale."""
    if not isinstance(auth, SourceAuthority) or auth.source_kind != SOURCE_KIND:
        return False, "source_mismatch"
    if not auth.active:
        return False, "inactive_authority"
    if auth.wake_allowed is not True:
        return False, "notify_only"
    return True, "ok"
