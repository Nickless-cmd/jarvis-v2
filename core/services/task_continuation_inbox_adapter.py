"""M2 `task_continuation` source adapter (Code/System only; Chat denied even if latest).

Standard M1 adapter interface: `resolve_authority`, `wake_gate`, `source_event`,
`build_execution_prompt`. Reuses `agent_wake_inbox_adapter` canonical receipt
engine and `in_flight_runs` FileLock with zero nested writers.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import replace
from typing import Any

from core.services import in_flight_runs as ifr
from core.services.agent_wake_inbox_adapter import (
    ALLOWED_ROLES,
    durable_user_role,
    handle_wake_source_event,
    mark_journal_queued,
    register_wake_with_gateway,
)
from core.services.inbox_binding import (
    SOURCE_DOMAINS,
    InboxScope,
    SourceAuthority,
    _session_scope,
    authority_dict,
    authority_from_dict,
    canonical_owner,
    validate_scope,
)

SOURCE_KIND = "task_continuation"


def _wave_lineage(*, side_task_id: str, wave: int, owner_id: str, session_id: str,
                  authorised_by: str, authorised_at: str, parent_run_id: str) -> str:
    payload = {
        "side_task_id": side_task_id, "wave": int(wave), "owner_id": owner_id,
        "session_id": session_id, "authorised_by": authorised_by,
        "authorised_at": authorised_at, "parent_run_id": parent_run_id,
    }
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:32]
    return f"task_continuation:{digest}"


def capture_task_scope(
    *, task: dict[str, Any], session_id: str, actor_user_id: str,
) -> tuple[InboxScope | None, str, str]:
    """Verify durable session scope for task continuation; deny Chat even if latest."""
    from core.runtime import db_core

    sid = str(session_id or "").strip()
    if not sid:
        return (None, "", "missing-session")
    try:
        with db_core.connect() as conn:
            row = conn.execute(
                "SELECT owner_user_id, kind, archived FROM chat_sessions WHERE session_id=?",
                (sid,),
            ).fetchone()
    except sqlite3.OperationalError:  # self-safe: sessions-tabel kan ikke læses → invalid-scope, aldrig et gæt
        return (None, "", "invalid-scope")
    if row is None or row["archived"]:
        return (None, "", "invalid-scope")
    kind = str(row["kind"] or "").strip()
    if kind == "chat" or kind not in SOURCE_DOMAINS[SOURCE_KIND]:
        return (None, "", "source-policy-chat-denied")
    session_owner = canonical_owner(str(row["owner_user_id"] or "").strip())
    if not session_owner:
        return (None, "", "unbound-session")
    task_owner = str(task.get("owner_user_id") or "").strip()
    if task_owner and canonical_owner(task_owner) != session_owner:
        return (None, "", "owner-mismatch")
    scope = _session_scope(session_owner, sid)
    if scope is None:
        return (None, "", "invalid-scope")
    if scope.domain not in SOURCE_DOMAINS[SOURCE_KIND]:
        return (None, "", "source-policy-chat-denied")
    durable = durable_user_role(scope.owner_id)
    if durable is None or durable[1] != scope.workspace:
        return (None, "", "revoked-role")
    if not canonical_owner(str(actor_user_id or "").strip()):
        return (None, "", "invalid-actor")
    return (scope, durable[0], "")


def _parse_task_bound_scope(task: dict[str, Any]) -> tuple[InboxScope | None, str, str]:
    cont = task.get("continuation") if isinstance(task, dict) else None
    if not isinstance(cont, dict) or not isinstance(cont.get("bound_scope"), dict):
        return (None, "", "unbound-task")
    try:
        scope = InboxScope(**cont["bound_scope"])
    except (TypeError, ValueError, KeyError):  # self-safe: malformet bound_scope → unbound-task, aldrig et gæt
        return (None, "", "unbound-task")
    if scope.domain not in SOURCE_DOMAINS[SOURCE_KIND]:
        return (None, "", "source-policy-chat-denied")
    role = str(cont.get("booking_role") or "").strip().lower()
    if role not in ALLOWED_ROLES:
        return (None, "", "unbound-task")
    if scope.domain != "system" and str(task.get("arbejds_session") or "") != scope.session_id:
        return (None, "", "session-mismatch")
    return (scope, role, "")


def verify_task_binding(*, task: dict[str, Any], krav: dict[str, Any]) -> str:
    """Fresh read-only recheck of bound scope, policy, role, and wake record."""
    scope, role, err = _parse_task_bound_scope(task)
    if scope is None:
        return err
    if (str(krav.get("session_id") or "") != scope.session_id
            or canonical_owner(str(krav.get("force_user_id") or "")) != scope.owner_id):
        return "binding-mismatch"
    durable = durable_user_role(scope.owner_id)
    if durable is None or durable[0] != role or durable[1] != scope.workspace:
        return "role-revoked"
    if not validate_scope(scope):
        return "scope-revoked"
    return ""


def build_wave_authority(
    *, task: dict[str, Any], wave: int, parent_run_id: str,
) -> tuple[SourceAuthority | None, str, str]:
    from core.services.task_continuation import wake_task_id

    scope, role, err = _parse_task_bound_scope(task)
    if scope is None:
        return (None, "", err)
    durable = durable_user_role(scope.owner_id)
    if durable is None or durable[0] != role or durable[1] != scope.workspace:
        return (None, "", "role-revoked")
    if not validate_scope(scope):
        return (None, "", "scope-revoked")
    sid = str(task.get("side_task_id") or "").strip()
    if not sid or int(wave) < 1:
        return (None, "", "malformed-wave")
    cont = task.get("continuation") or {}
    occ = wake_task_id(sid, int(wave))
    lineage = _wave_lineage(
        side_task_id=sid, wave=int(wave), owner_id=scope.owner_id,
        session_id=scope.session_id, authorised_by=str(cont.get("authorised_by") or ""),
        authorised_at=str(cont.get("authorised_at") or ""), parent_run_id=str(parent_run_id or ""),
    )
    auth = SourceAuthority(
        scope=scope, source_kind=SOURCE_KIND, source_id=sid, occurrence_id=occ,
        authority_ref=f"{SOURCE_KIND}:{sid}:w{int(wave)}", revision=int(wave),
        wake_allowed=True, active=True, lineage=lineage,
    )
    return (auth, role, "")


def register_wave_wake(task_id: str) -> dict[str, Any]:
    rec = ifr._load().get(task_id)
    if not isinstance(rec, dict) or not isinstance(rec.get("m1_binding"), dict):
        return {"status": "rejected", "reason": "unbound"}
    try:
        auth = authority_from_dict(rec["m1_binding"])
    except (TypeError, ValueError, KeyError):  # self-safe: malformet binding → afvist som unbound (fail-closed)
        return {"status": "rejected", "reason": "unbound"}
    kv = register_wake_with_gateway(rec, auth=auth)
    st = str((kv or {}).get("status") or "")
    kid = str((kv or {}).get("kilde_id") or "")
    if st in {"queued", "deduped"}:
        mark_journal_queued(task_id, kilde_id=kid, gateway_status=st)
    return kv or {"status": "rejected", "reason": "authority_unavailable"}


def resolve_authority(source_id: str, occurrence_id: str) -> SourceAuthority | None:
    """Pure read-only M1 authority resolver for `task_continuation`."""
    from core.services import side_tasks
    from core.services.task_continuation import enabled, parse_wake_task_id
    from core.services.task_continuation_policy import ACTIVE_TASK_STATUSES, max_waves_for

    parsed_id = parse_wake_task_id(str(occurrence_id or "").strip())
    if parsed_id is None or parsed_id[0] != str(source_id or "").strip() or parsed_id[1] < 1:
        return None
    sid, wave = parsed_id
    task = side_tasks.get(sid)
    if task is None:
        return None
    scope, role, _err = _parse_task_bound_scope(task)
    if scope is None:
        return None
    rec = ifr._load().get(occurrence_id)
    if not isinstance(rec, dict) or str(rec.get("wake_kind") or "") != "task_continue":
        return None
    cont = dict(task.get("continuation") or {})
    parent_run_id = str(rec.get("parent_run_id") or "")
    lineage_entries = cont.get("lineage") or []
    if not any(
        isinstance(e, dict) and int(e.get("wave") or 0) == wave and str(e.get("wake") or "") == occurrence_id
        for e in lineage_entries
    ):
        return None
    expected_lineage = _wave_lineage(
        side_task_id=sid, wave=wave, owner_id=scope.owner_id, session_id=scope.session_id,
        authorised_by=str(cont.get("authorised_by") or ""),
        authorised_at=str(cont.get("authorised_at") or ""), parent_run_id=parent_run_id,
    )
    auth = SourceAuthority(
        scope=scope, source_kind=SOURCE_KIND, source_id=sid, occurrence_id=occurrence_id,
        authority_ref=f"{SOURCE_KIND}:{sid}:w{wave}", revision=wave,
        wake_allowed=True, active=True, lineage=expected_lineage,
    )
    if rec.get("m1_binding") != authority_dict(auth):
        return None
    durable = durable_user_role(scope.owner_id)
    role_ok = durable is not None and durable[0] == role and durable[1] == scope.workspace
    gate_ok, _why = side_tasks.dispatch_gate(task)
    st = str(rec.get("status") or "")
    is_active = (
        enabled() and bool(cont.get("enabled"))
        and str(task.get("status") or "") in ACTIVE_TASK_STATUSES
        and not bool(side_tasks.sovende(task))
        and bool(gate_ok) and role_ok and validate_scope(scope)
        and wave <= max_waves_for(cont)
        and st not in {"completed", "cancelled", "failed_terminal", "parked"}
        and not rec.get("m1_terminal")
    )
    return auth if is_active else replace(auth, active=False)


def wake_gate(auth: SourceAuthority) -> tuple[bool, str]:
    """Pure read-only M1 wake gate rechecking preflight, mandate, and user activity."""
    from core.services import task_continuation
    from core.services.visible_run_recovery_dispatcher import _samtalen_gik_videre

    resolved = resolve_authority(auth.source_id, auth.occurrence_id)
    if resolved is None:
        return (False, "unbound")
    if resolved != auth or not resolved.active or not resolved.wake_allowed:
        return (False, "inactive_authority")
    rec = ifr._load().get(auth.occurrence_id)
    if not isinstance(rec, dict) or rec.get("m1_binding") != authority_dict(auth):
        return (False, "authority_changed")
    if rec.get("m1_terminal"):
        return (False, "already_terminal")
    if rec.get("m1_accepted"):
        return (False, "already_accepted")
    stop = task_continuation.preflight(rec)
    if stop:
        return (False, f"task_continuation:{stop}")
    since = str(rec.get("first_interrupted_at") or rec.get("started_at") or "")
    if auth.scope.session_id and since and _samtalen_gik_videre(auth.scope.session_id, since):
        return (False, "user_active")
    return (True, "ok")


def build_execution_prompt(post: dict[str, Any]) -> str:
    from core.services import side_tasks, task_continuation

    if not isinstance(post, dict):
        return ""
    try:
        expected = authority_from_dict(post.get("binding") or {})
    except (TypeError, ValueError, KeyError):  # self-safe: malformet binding → tom streng, aldrig et gæt
        return ""
    if expected.source_kind != SOURCE_KIND:
        return ""
    if (str(post.get("bruger_id") or "") != expected.scope.owner_id
            or str(post.get("session_id") or "") != expected.scope.session_id):
        return ""
    ok, _reason = wake_gate(expected)
    if not ok:
        return ""
    parsed = task_continuation.parse_wake_task_id(expected.occurrence_id)
    task = side_tasks.get(expected.source_id) if parsed else None
    if parsed is None or task is None:
        return ""
    return task_continuation.build_message(task, parsed[1])


def source_event(post: dict[str, Any], event: str) -> bool:
    """Canonical M1 lifecycle callback (`accepted` and `terminal`) for `task_continuation`."""
    from core.services import task_continuation
    from core.services.visible_run_recovery_dispatcher import _samtalen_gik_videre

    def _verify(auth: SourceAuthority, rec: dict[str, Any], ev: str) -> bool:
        resolved = resolve_authority(auth.source_id, auth.occurrence_id)
        if resolved is None or replace(resolved, active=True) != auth:
            return False
        if ev == "accepted":
            if not resolved.active:
                return False
            if task_continuation.preflight(rec):
                return False
            since = str(rec.get("first_interrupted_at") or rec.get("started_at") or "")
            if auth.scope.session_id and since and _samtalen_gik_videre(auth.scope.session_id, since):
                return False
        return True

    return handle_wake_source_event(
        post, event, expected_source_kind=SOURCE_KIND,
        verify_fresh_source=_verify,
        on_newly_accepted=task_continuation.on_wave_started,
    )
