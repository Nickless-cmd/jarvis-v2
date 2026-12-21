"""Fixed server-owned routine source resolver and lifecycle adapter for inbox."""
from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime
from typing import Any

from core.runtime import db_routines
from core.services import inbox_binding as binding, routine_booking
from core.services.routine_authorization import Action, authorize
from core.services.routine_identity_readonly import resolve_canonical_principal_readonly as resolve_principal
from core.services.routine_types import AccessScope

_HOLDER_RE = re.compile(r"^inbox:([^:]+):e(\d+):v(\d+):(.+)$")
_DEFINITION_OCC_RE = re.compile(r"^definition:([1-9][0-9]*)$")

_ALLOWED_ROLES = frozenset({"owner", "admin", "member", "partner"})
_DEFINITION_VISIBLE_STATUSES = frozenset({"active", "paused", "stopped"})
_SESSION_LEASE_SECONDS = 900
_TERMINAL_STATUSES = frozenset({"succeeded", "failed", "cancelled", "skipped"})


def definition_occurrence_id(version: int) -> str:
    if isinstance(version, bool) or type(version) is not int or version < 1:
        raise ValueError("routine definition version must be a positive integer")
    return f"definition:{version}"


def parse_definition_occurrence(occurrence_id: str) -> int | None:
    match = _DEFINITION_OCC_RE.fullmatch(str(occurrence_id or "").strip())
    if not match:
        return None
    return int(match.group(1))


def _extract_workspace(record: dict[str, Any]) -> tuple[str, str, str] | None:
    ws = record.get("workspace")
    flat = (
        str(record.get("workspace_name") or ""),
        str(record.get("workspace_kind") or ""),
        str(record.get("workspace_root") or ""),
    )
    if isinstance(ws, dict):
        nested = (
            str(ws.get("name") or ""),
            str(ws.get("kind") or ""),
            str(ws.get("root") or ""),
        )
        for n_val, f_val in zip(nested, flat):
            if n_val and f_val and n_val != f_val:
                return None
        return tuple(n_val or f_val for n_val, f_val in zip(nested, flat))
    return flat


def _routine_version(record: dict[str, Any]) -> int | None:
    raw = record.get("current_version")
    if raw is None:
        raw = record.get("version")
    if raw is None or isinstance(raw, bool):
        return None
    try:
        val = int(raw)
    except (TypeError, ValueError):  # self-safe: malformet binding/metadata → tomt svar (None) – aldrig et gæt
        return None
    return val if val >= 1 else None


def _extract_booking(
    record: dict[str, Any], *, routine_id: str, owner: str,
) -> tuple[binding.InboxScope, dict[str, Any]] | None:
    delivery = record.get("delivery_policy")
    if not isinstance(delivery, dict):
        return None
    classification = delivery.get("classification")
    if not isinstance(classification, dict) or classification.get("execution_mode") != "session":
        return None
    booking = delivery.get("booking")
    if not isinstance(booking, dict):
        return None
    scope = routine_booking.booked_scope({
        "routine_id": routine_id,
        "owner_user_id": owner,
        "delivery_policy": delivery,
    })
    if scope is None:
        return None
    if (
        type(booking.get("revision")) is not int
        or type(booking.get("wake_allowed")) is not bool
        or booking.get("booked_role") not in _ALLOWED_ROLES
        or scope.domain not in {"chat", "code"}
        or not scope.session_id
        or scope.session_id.startswith("auto-")
    ):
        return None
    try:
        origin_scope = binding.InboxScope(**dict(booking["origin_scope"]))
    except (KeyError, TypeError, ValueError):  # self-safe: malformet binding/metadata → tomt svar (None) – aldrig et gæt
        return None
    if (
        origin_scope.owner_id != owner
        or origin_scope.domain != scope.domain
        or origin_scope.workspace != scope.workspace
        or origin_scope.workspace_kind != scope.workspace_kind
        or origin_scope.workspace_root != scope.workspace_root
        or not origin_scope.session_id
        or origin_scope.session_id.startswith("auto-")
        or str(booking.get("lineage") or "") != f"authenticated-session:{origin_scope.session_id}"
    ):
        return None
    if booking["home_choice"] == "CURRENT_SESSION" and scope.session_id != origin_scope.session_id:
        return None
    if str(record.get("capability_scope") or "") != scope.domain:
        return None
    ws = _extract_workspace(record)
    if ws != (scope.workspace, scope.workspace_kind, scope.workspace_root):
        return None
    return scope, booking


def _time_ready(auth: binding.SourceAuthority) -> bool:
    now = datetime.now(UTC)
    for field, future in ((auth.expires_at, False), (auth.due_at, True)):
        if not field:
            continue
        try:
            stamp = datetime.fromisoformat(field)
        except ValueError:  # self-safe: ugyldig tid/værdi i kilden → afvises (False) – fail-closed
            return False
        if stamp.tzinfo is None:
            return False
        if (stamp > now) if future else (stamp <= now):
            return False
    return True


def _check_live_principal(
    owner: str, booked_role: str, routine_meta: dict[str, Any], run_meta: dict[str, Any],
) -> bool:
    try:
        principal = resolve_principal(owner)
    except Exception:  # self-safe: uventet fejl ved opslag → afvises (False) – fail-closed
        return False
    if (
        principal.actor_kind != "user"
        or principal.role not in _ALLOWED_ROLES
        or principal.role != booked_role
        or binding.canonical_owner(principal.canonical_user_id) != owner
    ):
        return False
    return (
        authorize(principal, Action.RUN, routine_meta).allowed
        and authorize(principal, Action.RUN, run_meta).allowed
    )


def _authority_from_records(
    routine: dict[str, Any], run: dict[str, Any], *, routine_id: str, run_id: str,
) -> tuple[binding.SourceAuthority, str] | None:
    if str(run.get("routine_id") or "") != routine_id:
        return None
    owner = str(routine.get("owner_user_id") or "").strip()
    if (
        not owner
        or binding.canonical_owner(owner) != owner
        or str(run.get("owner_user_id") or "").strip() != owner
    ):
        return None
    r_acc, run_acc = str(routine.get("access_scope") or ""), str(run.get("access_scope") or "")
    if r_acc != run_acc or r_acc == AccessScope.SYSTEM_OWNER.value:
        return None
    try:
        AccessScope(r_acc)
    except ValueError:  # self-safe: ugyldig tid/værdi i kilden → tomt svar (None) – aldrig et gæt
        return None
    cur_ver = _routine_version(routine)
    run_ver = _routine_version({"version": run.get("routine_version")})
    if cur_ver is None or run_ver is None or cur_ver != run_ver:
        return None
    snapshot = run.get("definition_snapshot")
    if not isinstance(snapshot, dict):
        return None
    cur_pair = _extract_booking(routine, routine_id=routine_id, owner=owner)
    snap_pair = _extract_booking(snapshot, routine_id=routine_id, owner=owner)
    if cur_pair is None or snap_pair is None:
        return None
    cur_scope, cur_booking = cur_pair
    snap_scope, snap_booking = snap_pair
    if cur_scope != snap_scope or cur_booking != snap_booking:
        return None
    if dict(routine.get("permission_policy") or {}) != dict(snapshot.get("permission_policy") or {}):
        return None
    bound_sid = str(run.get("session_id") or "").strip()
    if bound_sid and bound_sid != cur_scope.session_id:
        return None
    routine_status = str(routine.get("status") or "")
    run_status = str(run.get("status") or "")
    if routine_status == "deleted":
        return None
    booked_role = str(cur_booking["booked_role"])
    if not _check_live_principal(owner, booked_role, routine, run):
        return None
    exec_ctx = dict(run.get("execution_context") or {})
    due_at = str(
        run.get("scheduled_for") or run.get("due_at")
        or exec_ctx.get("scheduled_for") or exec_ctx.get("due_at") or ""
    ).strip()
    expires_at = str(run.get("expires_at") or exec_ctx.get("expires_at") or "").strip()
    auth = binding.SourceAuthority(
        scope=cur_scope,
        source_kind="routine",
        source_id=routine_id,
        occurrence_id=run_id,
        authority_ref=str(cur_booking["authority_ref"]),
        revision=int(cur_booking["revision"]),
        wake_allowed=bool(cur_booking["wake_allowed"]),
        active=(routine_status == "active" and run_status in {"queued", "running"}),
        due_at=due_at,
        expires_at=expires_at,
        lineage=str(cur_booking["lineage"]),
    )
    return auth, booked_role


def _durable_notify_evidence(
    routine_meta: dict[str, Any], *, routine_id: str, owner: str, occurrence_id: str,
) -> bool:
    """Verify occurrence_id against actual persisted routine/run lifecycle columns."""
    bkey = str(routine_meta.get("booking_key") or "").strip()
    created_at = str(routine_meta.get("created_at") or "").strip()
    updated_at = str(routine_meta.get("updated_at") or "").strip()
    stopped_at = str(routine_meta.get("stopped_at") or "").strip()
    archived_at = str(routine_meta.get("archived_at") or "").strip()
    r_status = str(routine_meta.get("status") or "")
    prefix = routine_id + ":"
    if occurrence_id.startswith(prefix):
        rest = occurrence_id[len(prefix):]
        ev_type, sep, ts = rest.partition(":")
        if ev_type == "created" and bkey:
            if not sep:
                return True
            return bool(ts) and (ts == created_at or ts == bkey)
        if sep and ts:
            if ev_type == "stopped":
                return bool(stopped_at) and ts == stopped_at
            if ev_type == "archived":
                return bool(archived_at) and ts == archived_at
            if ev_type == "paused":
                return r_status == "paused" and bool(updated_at) and ts == updated_at
            if ev_type in {"updated", "resumed", "restarted", "restored"}:
                return bool(updated_at) and ts == updated_at
        return False
    run_part, sep, outcome = occurrence_id.partition(":")
    if not sep or not run_part or not outcome:
        return False
    run_row = db_routines.read_run_for_routine_readonly(routine_id, run_part, owner)
    if run_row is None:
        return False
    run_status = str(run_row.get("status") or "")
    diag = str(run_row.get("diagnostic_code") or "")
    if outcome in {"succeeded", "failed", "cancelled"}:
        return run_status == outcome
    if outcome == "action-required":
        return run_status == "failed" and diag == "action_required"
    if outcome == "failure-threshold":
        return run_status == "failed" and r_status == "paused"
    if outcome == "delivery-failed":
        return db_routines.has_failed_delivery_readonly(run_part)
    return False


def _resolve_notify_authority(
    routine_id: str, occurrence_id: str,
) -> binding.SourceAuthority | None:
    """Read-only notify authority backed by actual persisted lifecycle records (never wakes)."""
    routine_meta = db_routines.read_routine_readonly(routine_id)
    if not routine_meta or str(routine_meta.get("status") or "") == "deleted":
        return None
    owner = str(routine_meta.get("owner_user_id") or "").strip()
    if not owner or binding.canonical_owner(owner) != owner:
        return None
    r_acc = str(routine_meta.get("access_scope") or "")
    if r_acc == AccessScope.SYSTEM_OWNER.value:
        return None
    try:
        AccessScope(r_acc)
    except ValueError:  # self-safe: ugyldig tid/værdi i kilden → tomt svar (None) – aldrig et gæt
        return None
    if not _durable_notify_evidence(routine_meta, routine_id=routine_id, owner=owner, occurrence_id=occurrence_id):
        return None
    routine = db_routines.read_routine_readonly(routine_id, decrypt_for=owner)
    if not routine:
        return None
    extracted = _extract_booking(routine, routine_id=routine_id, owner=owner)
    if extracted is None:
        return None
    scope, cur_booking = extracted
    try:
        principal = resolve_principal(owner)
    except Exception:  # self-safe: uventet fejl ved opslag → tomt svar (None) – aldrig et gæt
        return None
    if (
        principal.actor_kind != "user"
        or principal.role not in _ALLOWED_ROLES
        or principal.role != cur_booking["booked_role"]
        or binding.canonical_owner(principal.canonical_user_id) != owner
        or not authorize(principal, Action.READ_METADATA, routine_meta).allowed
    ):
        return None
    return binding.SourceAuthority(
        scope=scope,
        source_kind="routine",
        source_id=routine_id,
        occurrence_id=occurrence_id,
        authority_ref=str(cur_booking["authority_ref"]),
        revision=int(cur_booking["revision"]),
        wake_allowed=False,
        active=True,
        lineage=str(cur_booking["lineage"]),
    )


def _resolve_definition_authority(
    routine_id: str, occurrence_id: str,
) -> binding.SourceAuthority | None:
    """Read-only authority for a live routine definition view occurrence (never wakes)."""
    expected_ver = parse_definition_occurrence(occurrence_id)
    if expected_ver is None:
        return None
    routine_meta = db_routines.read_routine_readonly(routine_id)
    if not routine_meta:
        return None
    if str(routine_meta.get("status") or "") not in _DEFINITION_VISIBLE_STATUSES:
        return None
    owner = str(routine_meta.get("owner_user_id") or "").strip()
    if not owner or binding.canonical_owner(owner) != owner:
        return None
    r_acc = str(routine_meta.get("access_scope") or "")
    if r_acc == AccessScope.SYSTEM_OWNER.value:
        return None
    try:
        AccessScope(r_acc)
    except ValueError:  # self-safe: ugyldig tid/værdi i kilden → tomt svar (None) – aldrig et gæt
        return None
    meta_ver = _routine_version(routine_meta)
    if meta_ver is None or meta_ver != expected_ver:
        return None
    try:
        principal = resolve_principal(owner)
    except Exception:  # self-safe: uventet fejl ved opslag → tomt svar (None) – aldrig et gæt
        return None
    if (
        principal.actor_kind != "user"
        or principal.role not in _ALLOWED_ROLES
        or binding.canonical_owner(principal.canonical_user_id) != owner
        or not authorize(principal, Action.READ_METADATA, routine_meta).allowed
    ):
        return None
    routine = db_routines.read_routine_readonly(routine_id, decrypt_for=owner)
    if not routine:
        return None
    if (
        str(routine.get("status") or "") not in _DEFINITION_VISIBLE_STATUSES
        or _routine_version(routine) != expected_ver
    ):
        return None
    extracted = _extract_booking(routine, routine_id=routine_id, owner=owner)
    if extracted is None:
        return None
    scope, cur_booking = extracted
    if principal.role != cur_booking["booked_role"]:
        return None
    return binding.SourceAuthority(
        scope=scope,
        source_kind="routine",
        source_id=routine_id,
        occurrence_id=occurrence_id,
        authority_ref=str(cur_booking["authority_ref"]),
        revision=int(cur_booking["revision"]),
        wake_allowed=False,
        active=True,
        lineage=str(cur_booking["lineage"]),
    )


def resolve_authority(source_id: str, occurrence_id: str) -> binding.SourceAuthority | None:
    """Pure read-only authority check over current routine + durable occurrence."""
    routine_id = str(source_id or "").strip()
    occ_id = str(occurrence_id or "").strip()
    if not routine_id or not occ_id:
        return None
    if parse_definition_occurrence(occ_id) is not None:
        return _resolve_definition_authority(routine_id, occ_id)
    routine_meta, run_meta = db_routines.read_routine_and_run_readonly(routine_id, occ_id)
    if not routine_meta:
        return None
    if not run_meta:
        return _resolve_notify_authority(routine_id, occ_id)
    owner = str(routine_meta.get("owner_user_id") or "").strip()
    if not owner or binding.canonical_owner(owner) != owner:
        return None
    routine, run = db_routines.read_routine_and_run_readonly(
        routine_id, occ_id, decrypt_for=owner,
    )
    if not routine or not run:
        return None
    res = _authority_from_records(routine, run, routine_id=routine_id, run_id=occ_id)
    return None if res is None else res[0]


def wake_gate(authority: binding.SourceAuthority) -> tuple[bool, str]:
    if parse_definition_occurrence(authority.occurrence_id) is not None:
        return False, "definition_not_wakeable"
    routine_meta, run_meta = db_routines.read_routine_and_run_readonly(
        authority.source_id, authority.occurrence_id,
    )
    if not routine_meta or not run_meta:
        return False, "source_missing"
    if str(routine_meta.get("status") or "") != "active":
        return False, "routine_inactive"
    if str(run_meta.get("status") or "") not in {"queued", "running"}:
        return False, "run_not_active"
    return True, ""


def _claim_fields(post: dict[str, Any]) -> tuple[str, int, int, str] | None:
    token = str(post.get("claim_token") or "").strip()
    admitted = str(post.get("admitted_run_id") or "").strip()
    raw_epoch, raw_ver = post.get("claim_epoch"), post.get("binding_version")
    if not token or not admitted or isinstance(raw_epoch, bool) or isinstance(raw_ver, bool):
        return None
    try:
        epoch, ver = int(raw_epoch), int(raw_ver)
    except (TypeError, ValueError):  # self-safe: malformet binding/metadata → tomt svar (None) – aldrig et gæt
        return None
    return (token, epoch, ver, admitted) if epoch >= 1 and ver >= 1 else None


def _lease_holder(token: str, epoch: int, ver: int, admitted: str) -> str:
    return f"inbox:{token}:e{epoch}:v{ver}:{admitted}"


def _receipt_digest(token: str, epoch: int, ver: int, admitted: str, event: str) -> str:
    raw = f"{token}:{epoch}:{ver}:{admitted}:{event}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def _parse_lease_holder(holder: str) -> tuple[str, int, int, str] | None:
    match = _HOLDER_RE.fullmatch(str(holder or "").strip())
    if not match:
        return None
    token, epoch_s, ver_s, admitted = match.groups()
    epoch, ver = int(epoch_s), int(ver_s)
    return (token, epoch, ver, admitted) if epoch >= 1 and ver >= 1 and admitted else None


def _project_event(
    owner_id: str, routine_id: str, run_id: str, event_type: str, *, event_id: str = "",
) -> None:
    from core.services.routine_inbox import project_event_to_inbox

    result = project_event_to_inbox({
        "owner_user_id": owner_id,
        "routine_id": routine_id,
        "run_id": run_id,
        "event_id": event_id or f"{run_id}:{event_type}",
        "event_type": event_type,
    })
    if result is False or (
        isinstance(result, dict)
        and str(result.get("status") or "").strip().lower() in {"error", "failed"}
    ):
        raise RuntimeError(f"routine inbox projection failed: {event_type}")


def _handle_accepted(
    expected: binding.SourceAuthority, fields: tuple[str, int, int, str],
) -> bool:
    token, epoch, ver, admitted = fields
    holder = _lease_holder(*fields)
    digest = _receipt_digest(*fields, "accepted")
    routine_id, run_id = expected.source_id, expected.occurrence_id
    booked_role_box: list[str] = []

    def _validate_snapshot(routine: dict[str, Any], run: dict[str, Any]) -> bool:
        res = _authority_from_records(routine, run, routine_id=routine_id, run_id=run_id)
        if res is None:
            return False
        auth, role = res
        if auth != expected or auth.wake_allowed is not True or auth.active is not True:
            return False
        if not _time_ready(auth):
            return False
        booked_role_box[:] = [role]
        return True

    def _validate_live(routine_meta: dict[str, Any], run_meta: dict[str, Any]) -> bool:
        if not booked_role_box:
            return False
        return (
            _check_live_principal(expected.scope.owner_id, booked_role_box[0], routine_meta, run_meta)
            and binding.validate_scope(expected.scope)
            and _time_ready(expected)
        )

    return db_routines.accept_inbox_run(
        run_id,
        routine_id=routine_id,
        owner_user_id=expected.scope.owner_id,
        session_id=expected.scope.session_id,
        visible_run_id=admitted,
        holder=holder,
        claim_token=token,
        claim_epoch=epoch,
        binding_version=ver,
        expected_binding=binding.authority_dict(expected),
        receipt_event_id=f"{run_id}:inbox-accepted:{digest}",
        receipt_payload={
            "session_id": expected.scope.session_id,
            "visible_run_id": admitted,
            "booking_revision": expected.revision,
            "claim_token": token,
            "claim_epoch": epoch,
            "binding_version": ver,
        },
        validate_snapshot=_validate_snapshot,
        validate_live=_validate_live,
        lease_seconds=_SESSION_LEASE_SECONDS,
    )


def _handle_terminal(
    post: dict[str, Any], expected: binding.SourceAuthority, fields: tuple[str, int, int, str],
) -> bool:
    token, epoch, ver, admitted = fields
    holder = _lease_holder(*fields)
    digest = _receipt_digest(*fields, "terminal")
    routine_id, run_id = expected.source_id, expected.occurrence_id
    grund = str(post.get("afgjort_grund") or "").strip().lower()
    # Only definite terminal outcomes settle a routine; interrupted/unknown park.
    if grund == "completed":
        outcome, diag = "succeeded", ""
    elif grund == "cancelled":
        outcome, diag = "cancelled", "cancelled"
    elif grund == "failed":
        outcome, diag = "failed", "failed"
    else:
        return False
    settled = db_routines.settle_inbox_run(
        run_id,
        routine_id=routine_id,
        owner_user_id=expected.scope.owner_id,
        session_id=expected.scope.session_id,
        visible_run_id=admitted,
        holder=holder,
        claim_token=token,
        claim_epoch=epoch,
        binding_version=ver,
        expected_binding=binding.authority_dict(expected),
        expected_grund=grund,
        outcome=outcome,
        diagnostic_code=diag,
        booking_revision=expected.revision,
        receipt_event_id=f"{run_id}:inbox-terminal:{digest}",
        delivery_id=f"delivery_{digest}",
    )
    if not settled.get("ok"):
        return False
    final_status = str(settled["status"])
    _project_event(expected.scope.owner_id, routine_id, run_id, final_status)
    if settled.get("auto_paused"):
        _project_event(
            expected.scope.owner_id, routine_id, run_id, "auto_paused",
            event_id=f"{run_id}:failure-threshold",
        )
    if final_status == "failed" and not settled.get("replayed"):
        from core.services.routine_runner import publish_operational_failure

        publish_operational_failure(routine_id=routine_id, run_id=run_id, component="inbox_adapter")
    return True


def prepare_execution(post: dict[str, Any]) -> dict[str, Any] | None:
    """Decrypt & build execution prompt at effect time after live authority recheck."""
    from core.services.routine_prompt import build_session_routine_prompt
    from core.services.routine_runner import RoutineRunner

    try:
        expected = binding.authority_from_dict(post.get("binding") or {})
    except (KeyError, TypeError, ValueError):  # self-safe: malformet binding/metadata → tomt svar (None) – aldrig et gæt
        return None
    if expected.source_kind != "routine" or parse_definition_occurrence(expected.occurrence_id) is not None:
        return None
    current = resolve_authority(expected.source_id, expected.occurrence_id)
    if (
        current != expected
        or not binding.validate_scope(expected.scope)
        or current.wake_allowed is not True
        or current.active is not True
        or not _time_ready(current)
    ):
        return None
    _r, run = db_routines.read_routine_and_run_readonly(
        expected.source_id, expected.occurrence_id, decrypt_for=expected.scope.owner_id,
    )
    if not run:
        return None
    snapshot = dict(run.get("definition_snapshot") or {})
    context = RoutineRunner()._context(run, int(run.get("lease_generation") or 0))
    prompt = build_session_routine_prompt(context, instruction=bytes(snapshot["instruction"]))
    return {
        "prompt": prompt,
        "routine_id": expected.source_id,
        "run_id": expected.occurrence_id,
        "routine_version": int(run["routine_version"]),
        "booking_revision": expected.revision,
        "permission_policy": dict(snapshot.get("permission_policy") or {}),
        "capability_scope": expected.scope.domain,
        "scope": expected.scope,
    }


def build_execution_prompt(post: dict[str, Any]) -> str | None:
    prepared = prepare_execution(post)
    return None if prepared is None else str(prepared["prompt"])


def reconcile_visible_terminal(
    run_row: dict[str, Any], *, visible_status: str,
) -> dict[str, Any]:
    """Reconcile a definite terminal visible run via canonical settlement + lifecycle APIs."""
    from core.runtime import db_inbox_admission as admissions, db_inbox_source_lifecycle as lifecycle

    visible = str(visible_status or "").strip().lower()
    if visible not in {"completed", "failed", "cancelled"}:
        return {"ok": False, "reason": "ambiguous_visible_run"}
    run_id = str(run_row.get("run_id") or "").strip()
    routine_id = str(run_row.get("routine_id") or "").strip()
    owner = str(run_row.get("owner_user_id") or "").strip()
    session_id = str(run_row.get("session_id") or "").strip()
    visible_run_id = str(run_row.get("visible_run_id") or "").strip()
    fields = _parse_lease_holder(str(run_row.get("lease_holder") or ""))
    if not fields or not run_id or not routine_id or not owner or not session_id:
        return {"ok": False, "reason": "ambiguous_visible_run"}
    token, epoch, ver, bound_admitted = fields
    if bound_admitted != visible_run_id:
        return {"ok": False, "reason": "ambiguous_visible_run"}
    kid = admissions.occurrence_key(owner, "routine", routine_id, run_id)
    inbox_post = db_routines.find_inbox_post_readonly(owner, kid)
    # Never forge authority from snapshots when the canonical inbox row is missing.
    if inbox_post is None:
        return {"ok": False, "reason": "inbox_row_missing"}
    try:
        auth = binding.authority_from_dict(inbox_post.get("binding") or {})
    except (KeyError, TypeError, ValueError):  # self-safe: malformet binding/metadata → afvises (False) – fail-closed
        return {"ok": False, "reason": "inbox_binding_mismatch"}
    if (
        auth.source_kind != "routine"
        or auth.source_id != routine_id
        or auth.occurrence_id != run_id
        or auth.scope.owner_id != owner
        or auth.scope.session_id != session_id
        or str(inbox_post.get("claim_token") or "") != token
        or int(inbox_post.get("claim_epoch") or 0) != epoch
        or int(inbox_post.get("binding_version") or 0) != ver
        or str(inbox_post.get("admitted_run_id") or "") != visible_run_id
    ):
        return {"ok": False, "reason": "inbox_binding_mismatch"}
    adm_state = str(inbox_post.get("admission_state") or "")
    if adm_state == "accepted":
        if not admissions.settle_claim(inbox_post, run_id=visible_run_id, outcome=visible):
            return {"ok": False, "reason": "reconcile_pending"}
    elif adm_state == "terminal":
        if str(inbox_post.get("afgjort_grund") or "").strip().lower() != visible:
            return {"ok": False, "reason": "terminal_outcome_mismatch"}
    else:
        return {"ok": False, "reason": "reconcile_pending"}
    if not lifecycle.deliver(inbox_post, run_id=visible_run_id, event="terminal"):
        return {"ok": False, "reason": "reconcile_pending"}
    _r, updated = db_routines.read_routine_and_run_readonly(routine_id, run_id)
    st = str((updated or {}).get("status") or "")
    if st not in _TERMINAL_STATUSES:
        return {"ok": False, "reason": "reconcile_pending"}
    return {"ok": True, "status": st}


def source_event(post: dict[str, Any], event: str) -> bool:
    try:
        expected = binding.authority_from_dict(post.get("binding") or {})
    except (KeyError, TypeError, ValueError):  # self-safe: malformet binding/metadata → afvises (False) – fail-closed
        return False
    if expected.source_kind != "routine" or parse_definition_occurrence(expected.occurrence_id) is not None:
        return False
    if post.get("bruger_id") and post.get("bruger_id") != expected.scope.owner_id:
        return False
    if post.get("session_id") and post.get("session_id") != expected.scope.session_id:
        return False
    fields = _claim_fields(post)
    if fields is None:
        return False
    if event == "accepted":
        return _handle_accepted(expected, fields)
    if event == "terminal":
        return _handle_terminal(post, expected, fields)
    return False
