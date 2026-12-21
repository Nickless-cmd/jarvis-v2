"""Read-only projection of exact-home canonical routines into the unified inbox (M4).

Strict invariants:
- Pure read-only: never runs DDL / schema ensure, never creates encryption keys,
  never marks seen / ACKs / auto-books, and never invents run events.
- Validates authenticated owner, exact Chat/Code home, workspace, and live role
  BEFORE counts, decryption, or full projection.
- Parks unbound/legacy rows without leaking foreign metadata or counts and
  reports typed SourceCoverage (`complete` | `partial` | `unknown`).
"""
from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any, Final

from core.services import inbox_binding, routine_inbox_adapter
from core.services.routine_authorization import Action, authorize
from core.services.routine_crypto import (
    RoutineKeyUnavailableError,
    _read_existing_owner_key,
    open_sealed_readonly,
)
from core.services.routine_identity_readonly import resolve_canonical_principal_readonly as resolve_principal
from core.services.routine_types import AccessScope

logger = logging.getLogger(__name__)

_ALLOWED_ROLES: Final[frozenset[str]] = frozenset({"owner", "admin", "member", "partner"})
_VISIBLE_STATUSES: Final[frozenset[str]] = frozenset({"active", "paused", "stopped"})
_EXCLUDED_STATUSES: Final[frozenset[str]] = frozenset({"deleted", "archived", "draft"})
_STATUS_DA: Final[dict[str, str]] = {
    "active": "aktiv",
    "paused": "pauset",
    "stopped": "stoppet",
}
_NEXT_DUE_COLUMNS: Final[tuple[str, ...]] = (
    "next_run_at",
    "next_due_at",
    "next_trigger_at",
    "next_fire_at",
    "next_scheduled_at",
)
_TRIGGER_TABLES: Final[tuple[str, ...]] = ("routine_triggers", "routine_schedules")
_SQL_IN_CHUNK: Final[int] = 400


class _CorruptRecordError(ValueError):
    """Raised when a routine row has missing or malformed persisted payloads."""


def _decrypt_blob_readonly(owner_user_id: str, blob: Any, *, key: bytes) -> bytes:
    if not isinstance(blob, (bytes, bytearray, memoryview)) or not blob:
        raise _CorruptRecordError("missing_ciphertext")
    try:
        return bytes(open_sealed_readonly(owner_user_id, bytes(blob), key=key))
    except RoutineKeyUnavailableError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise _CorruptRecordError("invalid_ciphertext") from exc


def _open_json_readonly(owner_user_id: str, blob: Any, *, key: bytes) -> Any:
    raw = _decrypt_blob_readonly(owner_user_id, blob, key=key)
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise _CorruptRecordError("invalid_json") from exc


def _valid_iso_due(raw: Any) -> str:
    text = str(raw or "").strip()
    if not text:
        return ""
    try:
        stamp = datetime.fromisoformat(text)
    except ValueError:  # self-safe: ugyldigt tidsstempel → tom streng, aldrig et gæt
        return ""
    if stamp.tzinfo is None:
        return ""
    return text


def _iso_to_ts(iso_value: str) -> float | None:
    if not iso_value:
        return None
    try:
        return datetime.fromisoformat(iso_value).timestamp()
    except ValueError:  # self-safe: ugyldigt tidsstempel → None, aldrig et gæt
        return None


def _schedule_summary(trigger_kind: str, trigger_config: dict[str, Any]) -> str:
    kind = str(trigger_kind or "").strip().lower()
    if kind == "interval":
        raw_sec = trigger_config.get("seconds")
        if isinstance(raw_sec, (int, float)) and not isinstance(raw_sec, bool) and raw_sec > 0:
            sec = int(raw_sec)
            if sec % 86400 == 0:
                return f"hver {sec // 86400} d"
            if sec % 3600 == 0:
                return f"hver {sec // 3600} t"
            if sec % 60 == 0:
                return f"hver {sec // 60} min"
            return f"hver {sec} sek"
        return "interval"
    if kind == "cron":
        expr = str(trigger_config.get("expression") or trigger_config.get("cron") or "").strip()
        return f"cron: {expr}" if expr else "cron"
    if kind:
        when = str(trigger_config.get("time") or trigger_config.get("at") or "").strip()
        return f"{kind} ({when})" if when else kind
    return "ukendt plan"


def _read_persisted_next_due_readonly(
    conn: Any,
    tables: set[str],
    raw_rows: list[dict[str, Any]],
) -> dict[str, str]:
    """Extract actual persisted trigger next-due timestamps only; never invent due."""
    next_due: dict[str, str] = {}
    missing_ids: list[str] = []
    for row in raw_rows:
        rid = str(row.get("routine_id") or "").strip()
        if not rid:
            continue
        found = ""
        for col in _NEXT_DUE_COLUMNS:
            if col in row:
                found = _valid_iso_due(row.get(col))
                if found:
                    break
        if found:
            next_due[rid] = found
        else:
            missing_ids.append(rid)

    if not missing_ids:
        return next_due

    for tbl in _TRIGGER_TABLES:
        if tbl not in tables or not missing_ids:
            continue
        cols = {str(r[1]) for r in conn.execute(f"PRAGMA table_info({tbl})").fetchall()}
        if "routine_id" not in cols:
            continue
        due_col = next((c for c in _NEXT_DUE_COLUMNS if c in cols), "")
        if not due_col:
            continue
        still_missing: list[str] = []
        for idx in range(0, len(missing_ids), _SQL_IN_CHUNK):
            chunk = missing_ids[idx : idx + _SQL_IN_CHUNK]
            placeholders = ",".join("?" for _ in chunk)
            q = f"SELECT routine_id, {due_col} FROM {tbl} WHERE routine_id IN ({placeholders})"
            for trow in conn.execute(q, chunk).fetchall():
                trid = str(trow[0] or "").strip()
                tdue = _valid_iso_due(trow[1])
                if trid and tdue and trid not in next_due:
                    next_due[trid] = tdue
        for rid in missing_ids:
            if rid not in next_due:
                still_missing.append(rid)
        missing_ids = still_missing
    return next_due


def _read_owner_routine_rows_readonly(
    owner_user_id: str,
    *,
    scope: inbox_binding.InboxScope,
    principal: Any,
) -> tuple[list[tuple[dict[str, Any], inbox_binding.InboxScope, dict[str, Any], int, str]], bytes | None, bool]:
    """Single pure read-only SQLite scan + existing-key read on the same connection."""
    from core.runtime.db_core import connect

    with connect() as conn:
        tables = {
            str(r[0])
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name IN ('routines', 'routine_legacy_links', 'routine_triggers', 'routine_schedules')"
            ).fetchall()
        }
        if "routines" not in tables:
            return [], None, False

        query = "SELECT * FROM routines WHERE owner_user_id=? AND status != 'deleted'"
        if "routine_legacy_links" in tables:
            query += (
                " AND NOT (created_by='migration' AND EXISTS ("
                "SELECT 1 FROM routine_legacy_links legacy "
                "WHERE legacy.routine_id=routines.routine_id "
                "AND legacy.source_kind='autonomous_session'))"
            )
        query += " ORDER BY updated_at DESC, routine_id"
        raw_rows = [dict(r) for r in conn.execute(query, (owner_user_id,)).fetchall()]
        if not raw_rows:
            return [], None, False

        has_unresolved = False
        candidates: list[tuple[dict[str, Any], dict[str, Any], str, int]] = []
        for row in raw_rows:
            routine_id = str(row.get("routine_id") or "").strip()
            if not routine_id:
                has_unresolved = True
                continue
            status = str(row.get("status") or "").strip()
            if status in _EXCLUDED_STATUSES:
                continue
            if status not in _VISIBLE_STATUSES:
                has_unresolved = True
                continue
            if str(row.get("owner_user_id") or "").strip() != owner_user_id:
                continue
            access_scope = str(row.get("access_scope") or "").strip()
            if access_scope == AccessScope.SYSTEM_OWNER.value:
                continue
            try:
                AccessScope(access_scope)
            except ValueError:
                has_unresolved = True
                continue
            cap_scope = str(row.get("capability_scope") or "").strip()
            if cap_scope in inbox_binding.SOURCE_DOMAINS["routine"]:
                if cap_scope != scope.domain:
                    continue
            else:
                has_unresolved = True
                continue
            cur_ver = routine_inbox_adapter._routine_version(row)
            if cur_ver is None:
                has_unresolved = True
                continue
            meta_only = {k: v for k, v in row.items() if not k.endswith("_enc")}
            if not authorize(principal, Action.READ_METADATA, meta_only).allowed:
                continue
            candidates.append((row, meta_only, routine_id, cur_ver))

        if not candidates:
            return [], None, has_unresolved

        owner_key = _read_existing_owner_key(owner_user_id, conn=conn)
        matched_pre: list[tuple[dict[str, Any], inbox_binding.InboxScope, dict[str, Any], int]] = []
        for row, meta_only, routine_id, cur_ver in candidates:
            try:
                delivery_policy = _open_json_readonly(owner_user_id, row.get("delivery_policy_enc"), key=owner_key)
                workspace = _open_json_readonly(owner_user_id, row.get("workspace_enc"), key=owner_key)
            except _CorruptRecordError:
                has_unresolved = True
                continue
            if not isinstance(delivery_policy, dict) or not isinstance(workspace, dict):
                has_unresolved = True
                continue
            booking_record = {
                **meta_only,
                "delivery_policy": delivery_policy,
                "workspace": workspace,
            }
            extracted = routine_inbox_adapter._extract_booking(
                booking_record, routine_id=routine_id, owner=owner_user_id,
            )
            if extracted is None:
                has_unresolved = True
                continue
            booked_scope, booking = extracted
            if booked_scope != scope:
                continue
            if principal.role != booking.get("booked_role"):
                continue
            matched_pre.append((row, booked_scope, booking, cur_ver))

        if not matched_pre:
            return [], owner_key, has_unresolved
        next_due_map = _read_persisted_next_due_readonly(
            conn, tables, [row for row, _, _, _ in matched_pre],
        )
        matched = [
            (row, b_scope, booking, cur_ver, next_due_map.get(str(row.get("routine_id") or "").strip(), ""))
            for row, b_scope, booking, cur_ver in matched_pre
        ]
        return matched, owner_key, has_unresolved


def _project_routine_row(
    *,
    routine_id: str,
    name: str,
    status: str,
    version: int,
    trigger_kind: str,
    trigger_config: dict[str, Any],
    next_due: str,
    booking: dict[str, Any],
    scope: inbox_binding.InboxScope,
    scope_dict: dict[str, str],
    auth: inbox_binding.SourceAuthority,
    created_at: str,
    updated_at: str,
    stopped_at: str,
) -> dict[str, Any]:
    status_da = _STATUS_DA.get(status, status)
    schedule = _schedule_summary(trigger_kind, trigger_config)
    display_name = name.strip() or routine_id
    home_label = f"{scope.domain}:{scope.session_id}"
    if status == "active":
        due_label = f"næste: {next_due}" if next_due else "næste: ukendt"
        description = f"{display_name} ({status_da}; {schedule}; {due_label}; hjem: {home_label})"
    else:
        description = f"{display_name} ({status_da}; {schedule}; hjem: {home_label})"
    next_due_ts = _iso_to_ts(next_due)
    return {
        "id": routine_id,
        "routine_id": routine_id,
        "kilde_id": routine_id,
        "kildetype": "routine",
        "source_kind": "routine",
        "source_id": routine_id,
        "occurrence_id": auth.occurrence_id,
        "occurrence_kind": "definition",
        "routine_version": version,
        "name": display_name,
        "navn": display_name,
        "title": display_name,
        "titel": display_name,
        "beskrivelse": description,
        "tekst": description,
        "opgave": description,
        "status": status,
        "tilstand": status_da,
        "plan": schedule,
        "frekvens": schedule,
        "trigger_kind": trigger_kind,
        "trigger_config": dict(trigger_config),
        "due_at": next_due,
        "next_run_at": next_due,
        "next_due_at": next_due,
        "naeste_koersel": next_due,
        "naeste_gang": next_due,
        "naeste_tid": next_due,
        "tidspunkt": next_due,
        "naeste_ts": next_due_ts,
        "next_due_known": bool(next_due),
        "next_occurrence": next_due if next_due else "unknown",
        "action": "routine_change" if booking.get("booked_role") == "owner" else "",
        "handling": "routine_change" if booking.get("booked_role") == "owner" else "",
        "kraever_handling": False,
        "bloker": False,
        "wake_allowed": False,
        "routine_wake_allowed": bool(booking.get("wake_allowed", False)),
        "home_choice": str(booking.get("home_choice") or ""),
        "home": dict(scope_dict),
        "scope": dict(scope_dict),
        "bruger_id": scope.owner_id,
        "owner_user_id": scope.owner_id,
        "session_id": scope.session_id,
        "domain": scope.domain,
        "created_at": created_at,
        "updated_at": updated_at,
        "stopped_at": stopped_at,
        "binding": inbox_binding.authority_dict(auth),
    }


def read_scoped_routines(scope: inbox_binding.InboxScope) -> Any:
    """Canonical read-only M4 source collector for current-home booked routines."""
    from core.services.inbox_view_scope import (
        SourceCoverage,
        _SourceReadResult,
        _UNRESOLVED_REASONS,
        _error_reason,
        _failed_source,
        _scope_dict,
    )

    if not isinstance(scope, inbox_binding.InboxScope):
        return _failed_source("gentagende", "invalid_scope")
    owner = str(scope.owner_id or "").strip()
    if not owner:
        return _failed_source("gentagende", "invalid_scope")
    try:
        canon_owner = str(inbox_binding.canonical_owner(owner) or "").strip()
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_routines_view: canonical_owner fejlede: %s", exc)
        return _failed_source("gentagende", "owner_verification_unavailable")
    if not canon_owner or canon_owner != owner:
        return _failed_source("gentagende", "invalid_scope")

    if scope.domain not in inbox_binding.SOURCE_DOMAINS["routine"]:
        return _SourceReadResult(
            coverage=SourceCoverage(
                source="gentagende",
                status="complete",
                complete=True,
                exhaustive=True,
                count_exact=True,
                authorized_count=0,
                known_total=0,
                reason="domain_not_applicable",
            )
        )

    if (
        not scope.session_id
        or scope.session_id.startswith("auto-")
        or not scope.workspace
        or (scope.domain == "code" and (not scope.workspace_kind or not scope.workspace_root))
    ):
        return _failed_source("gentagende", "invalid_scope")

    if not inbox_binding.validate_scope(scope):
        return _failed_source("gentagende", "invalid_scope")

    try:
        principal = resolve_principal(owner)
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_routines_view: resolve_principal fejlede: %s", exc)
        return _failed_source("gentagende", "principal_unavailable")

    try:
        principal_canon = str(inbox_binding.canonical_owner(principal.canonical_user_id) or "").strip()
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_routines_view: principal canonical_owner fejlede: %s", exc)
        return _failed_source("gentagende", "owner_verification_unavailable")

    if principal.actor_kind != "user" or principal_canon != owner:
        return _failed_source("gentagende", "invalid_principal")

    if principal.role not in _ALLOWED_ROLES:
        return _SourceReadResult(
            coverage=SourceCoverage(
                source="gentagende",
                status="complete",
                complete=True,
                exhaustive=True,
                count_exact=True,
                authorized_count=0,
                known_total=0,
                reason="role_not_authorized",
            )
        )

    try:
        matched, owner_key, has_unresolved = _read_owner_routine_rows_readonly(
            owner, scope=scope, principal=principal,
        )
    except RoutineKeyUnavailableError:  # self-safe: nøgle utilgængelig → eksplicit failed_source, aldrig tomt svar udgivet som sandt
        return _failed_source("gentagende", "encryption_key_unavailable")
    except Exception as exc:  # noqa: BLE001
        reason = _error_reason(exc)
        logger.warning("inbox_routines_view: read-only SQL fejlede (%s): %s", reason, exc)
        return _failed_source("gentagende", reason)

    authorized: list[tuple[dict[str, Any], inbox_binding.SourceAuthority]] = []
    scope_payload = _scope_dict(scope)

    for row, booked_scope, booking, cur_ver, raw_next_due in matched:
        routine_id = str(row.get("routine_id") or "").strip()
        status = str(row.get("status") or "").strip()
        occ_id = routine_inbox_adapter.definition_occurrence_id(cur_ver)
        expected_auth = inbox_binding.SourceAuthority(
            scope=booked_scope,
            source_kind="routine",
            source_id=routine_id,
            occurrence_id=occ_id,
            authority_ref=str(booking["authority_ref"]),
            revision=int(booking["revision"]),
            wake_allowed=False,
            active=True,
            lineage=str(booking["lineage"]),
        )
        decision = inbox_binding.evaluate_authority(
            "routine",
            routine_id,
            occ_id,
            expected=expected_auth,
            action="read",
        )
        if not decision.allowed or decision.authority is None:
            if decision.reason == "authority_unavailable":
                return _failed_source("gentagende", "authority_unavailable")
            if decision.reason in _UNRESOLVED_REASONS:
                has_unresolved = True
            continue
        if decision.authority.scope != scope:
            continue

        if owner_key is None:
            return _failed_source("gentagende", "encryption_key_unavailable")
        try:
            name = _decrypt_blob_readonly(owner, row.get("name_enc"), key=owner_key).decode("utf-8")
            trigger_config = _open_json_readonly(owner, row.get("trigger_config_enc"), key=owner_key)
        except RoutineKeyUnavailableError:  # self-safe: nøgle utilgængelig → eksplicit failed_source, aldrig tomt svar udgivet som sandt
            return _failed_source("gentagende", "encryption_key_unavailable")
        except (_CorruptRecordError, UnicodeDecodeError):
            has_unresolved = True
            continue
        if not isinstance(trigger_config, dict):
            trigger_config = {}

        next_due = raw_next_due if status == "active" else ""
        projected = _project_routine_row(
            routine_id=routine_id,
            name=name,
            status=status,
            version=cur_ver,
            trigger_kind=str(row.get("trigger_kind") or "").strip(),
            trigger_config=trigger_config,
            next_due=next_due,
            booking=booking,
            scope=scope,
            scope_dict=scope_payload,
            auth=decision.authority,
            created_at=str(row.get("created_at") or "").strip(),
            updated_at=str(row.get("updated_at") or "").strip(),
            stopped_at=str(row.get("stopped_at") or "").strip(),
        )
        authorized.append((projected, decision.authority))

    count = len(authorized)
    return _SourceReadResult(
        authorized=authorized,
        coverage=SourceCoverage(
            source="gentagende",
            status="partial" if has_unresolved else "complete",
            complete=not has_unresolved,
            exhaustive=not has_unresolved,
            count_exact=not has_unresolved,
            authorized_count=count,
            known_total=None if has_unresolved else count,
            remaining=0,
            has_unresolved=has_unresolved,
            capped=False,
            reason="unbound_routines" if has_unresolved else "ok",
        ),
    )


__all__ = ["read_scoped_routines"]
