"""Server-owned owner+home mutation guard verified inside a dedicated BEGIN IMMEDIATE transaction.

Native routine tool mutations must never rely solely on preflight reads or a frozen actor.
This module captures an opaque internal capability from verified server context and re-reads
durable users, chat_sessions, and encrypted booking metadata directly on the writer connection
without touching any pooled connection.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict, dataclass
from typing import Any, Mapping

from core.services.inbox_binding import InboxScope
from core.services.routine_authorization import RoutineForbidden
from core.services.routine_booking import booked_scope
from core.services.routine_types import RoutinePrincipal

_GUARD_TOKEN = object()


@dataclass(frozen=True, slots=True)
class ScopedMutationGuard:
    """Opaque internal server capability for native owner-scoped routine mutations."""

    _token: object
    owner_user_id: str
    required_role: str
    scope: InboxScope
    expected_version: int
    expected_status: str
    expected_booking_revision: int


def require_guard_token(guard: object) -> ScopedMutationGuard:
    if not isinstance(guard, ScopedMutationGuard) or guard._token is not _GUARD_TOKEN:
        raise RoutineForbidden("trusted server mutation guard required")
    return guard


def capture_owner_authority() -> tuple[RoutinePrincipal, InboxScope]:
    """Capture verified owner-only principal and exact Chat/Code scope from server context."""
    from core.identity.workspace_context import current_role, current_user_id
    from core.services.attachment_authorization import current_verified_principal
    from core.services.inbox_binding import capture_authenticated_scope
    from core.services.routine_identity import resolve_principal
    from core.tools.tool_scoping import current_tool_scope

    from core.services.bridge_identity import samme_identitet

    subject = current_verified_principal()
    # Den verificerede principal er tokenets `sub` (K for en kanonisk token), mens konteksten bærer kontekst-id'et (L for en ejer med eksternt id): samme ejer, to former.
    # Strengt: kun præcis lighed eller samme AKTIVE kanoniske konto; ukendt/tvetydigt er aldrig «samme». `actor.canonical_user_id != subject` nedenfor kræver
    # stadig at selve tokenet er kanonisk.
    if not subject or not samme_identitet(subject, current_user_id()):
        raise RoutineForbidden("verified owner principal required")
    mode = current_tool_scope()
    if mode not in {"chat", "code"}:
        raise RoutineForbidden("authenticated chat or code scope required")
    actor = resolve_principal(subject)
    if (actor.canonical_user_id != subject or actor.actor_kind != "user"
            or actor.role != "owner" or current_role() != "owner"):
        raise RoutineForbidden("native routine operations require owner authority")
    scope = capture_authenticated_scope()
    if (scope is None or scope.owner_id != actor.canonical_user_id
            or scope.domain != mode or scope.session_id.startswith("auto-")):
        raise RoutineForbidden("authenticated routine session scope unavailable")
    return actor, scope


def capture_owner_mutation_guard(
    view: Any, *, expected_version: int | None = None, expected_status: str | None = None,
) -> tuple[RoutinePrincipal, InboxScope, ScopedMutationGuard]:
    """Build a server-owned mutation guard bound to the resolved routine and current home."""
    from core.services.routine_service import InvalidRoutineTransition, StaleRoutineVersion

    actor, scope = capture_owner_authority()
    if (view is None or getattr(view, "owner_user_id", None) != actor.canonical_user_id
            or getattr(view, "access_scope", None) != "user_private"):
        raise RoutineForbidden("routine unavailable in current scope")
    delivery = dict(getattr(view, "delivery_policy", None) or {})
    home = booked_scope({
        "routine_id": getattr(view, "routine_id", ""),
        "owner_user_id": getattr(view, "owner_user_id", ""),
        "delivery_policy": delivery,
    })
    if home is None or home != scope:
        raise RoutineForbidden("routine home does not match current scope")
    booking = delivery.get("booking") if isinstance(delivery, Mapping) else None
    revision = booking.get("revision") if isinstance(booking, Mapping) else None
    if type(revision) is not int or revision < 1:
        raise RoutineForbidden("routine booking revision unavailable")
    version = int(view.version)
    if expected_version is not None and int(expected_version) != version:
        raise StaleRoutineVersion("routine version changed")
    status = str(view.status)
    if expected_status is not None and str(expected_status) != status:
        raise InvalidRoutineTransition(f"routine status is {status}, expected {expected_status}")
    guard = ScopedMutationGuard(
        _token=_GUARD_TOKEN,
        owner_user_id=actor.canonical_user_id,
        required_role="owner",
        scope=scope,
        expected_version=version,
        expected_status=status,
        expected_booking_revision=revision,
    )
    return actor, scope, guard


def read_user_key_on_conn(conn: sqlite3.Connection, owner_user_id: str) -> bytes:
    """Read the existing headless user key directly through the active writer connection."""
    from core.runtime import config
    from core.services import keyring_store

    if keyring_store._keyring() is not None:
        raise RoutineForbidden("headless routine key required")
    key = keyring_store.read_existing_headless_user_key(
        owner_user_id, conn=conn, settings_file=config.SETTINGS_FILE,
    )
    if not isinstance(key, bytes) or len(key) != 32:
        raise RoutineForbidden("routine key unavailable")
    return key


def verify_booked_home_on_conn(
    conn: sqlite3.Connection,
    *,
    owner_user_id: str,
    workspace: str,
    session_id: str,
    row: sqlite3.Row,
    key: bytes,
    expected_domain: str | None = None,
    require_booking: bool = True,
) -> tuple[InboxScope, int] | None:
    """Verify session and encrypted booking metadata strictly on the given transaction connection."""
    from core.services.encryption import decrypt

    if not owner_user_id or not workspace or not session_id or session_id.startswith("auto-"):
        raise RoutineForbidden("invalid routine session scope")
    session = conn.execute(
        "SELECT owner_user_id, kind, archived, workspace_kind, workspace_root "
        "FROM chat_sessions WHERE session_id=?",
        (session_id,),
    ).fetchone()
    if not session or session["archived"] or str(session["owner_user_id"] or "") != owner_user_id:
        raise RoutineForbidden("routine home session unavailable")
    kind = str(session["kind"] or "")
    if kind not in {"chat", "code"} or (expected_domain is not None and kind != expected_domain):
        raise RoutineForbidden("routine home mode mismatch")
    wk, wr = str(session["workspace_kind"] or ""), str(session["workspace_root"] or "")
    if kind == "code" and (not wk or not wr):
        raise RoutineForbidden("code routine workspace incomplete")
    try:
        ws = json.loads(decrypt(bytes(row["workspace_enc"]), key).decode("utf-8"))
        delivery_policy = json.loads(decrypt(bytes(row["delivery_policy_enc"]), key).decode("utf-8"))
    except Exception as exc:
        raise RoutineForbidden("routine metadata unreadable") from exc
    if not isinstance(ws, dict) or ws.get("name") != workspace or not isinstance(delivery_policy, dict):
        raise RoutineForbidden("routine workspace mismatch")
    if "booking" not in delivery_policy:
        if require_booking:
            raise RoutineForbidden("unbound routine requires explicit booking")
        return None
    expected_scope = InboxScope(owner_user_id, kind, session_id, workspace, wk, wr)
    booked = booked_scope({
        "routine_id": str(row["routine_id"]),
        "owner_user_id": str(row["owner_user_id"]),
        "delivery_policy": delivery_policy,
    })
    if (booked is None or booked != expected_scope
            or str(row["capability_scope"]) != kind
            or str(ws.get("kind") or "") != wk
            or str(ws.get("root") or "") != wr):
        raise RoutineForbidden("routine booked home mismatch")
    classification = dict(delivery_policy.get("classification") or {})
    if classification.get("execution_mode") != "session":
        raise RoutineForbidden("booked routine requires session execution mode")
    revision = delivery_policy["booking"].get("revision")
    if type(revision) is not int or revision < 1:
        raise RoutineForbidden("invalid routine booking revision")
    return booked, revision


def verify_update_changes(guard: ScopedMutationGuard, changes: Mapping[str, object]) -> None:
    """Ensure a guarded definition update preserves home and increments booking revision by 1."""
    require_guard_token(guard)
    for field, expected in (
        ("capability_scope", guard.scope.domain),
        ("workspace_name", guard.scope.workspace),
        ("workspace_kind", guard.scope.workspace_kind),
        ("workspace_root", guard.scope.workspace_root),
    ):
        if field in changes and changes[field] != expected:
            raise RoutineForbidden("routine home change requires explicit repair")
    if "delivery_policy" in changes:
        policy = changes["delivery_policy"]
        booking = policy.get("booking") if isinstance(policy, Mapping) else None
        if (not isinstance(booking, Mapping)
                or booking.get("scope") != asdict(guard.scope)
                or booking.get("revision") != guard.expected_booking_revision + 1):
            raise RoutineForbidden("routine booking preservation mismatch")


def verify_in_transaction(
    conn: sqlite3.Connection, row: sqlite3.Row, guard: ScopedMutationGuard,
) -> tuple[InboxScope, int]:
    """Re-verify durable owner role, exact home, version, status, and booking revision under BEGIN IMMEDIATE."""
    from core.identity.workspace_context import current_role, current_user_id
    from core.services.attachment_authorization import current_verified_principal

    require_guard_token(guard)
    from core.services.bridge_identity import samme_identitet

    if (not samme_identitet(current_verified_principal(), guard.owner_user_id)
            or not samme_identitet(current_user_id(), guard.owner_user_id)
            or current_role() != guard.required_role):
        raise RoutineForbidden("live routine mutation authority changed")
    user = conn.execute(
        "SELECT user_id, role, workspace, deleted_at FROM users WHERE user_id=?",
        (guard.owner_user_id,),
    ).fetchone()
    if (not user or user["deleted_at"] is not None
            or str(user["role"] or "") != guard.required_role
            or str(user["workspace"] or "") != guard.scope.workspace):
        raise RoutineForbidden("durable owner authority revoked or changed")
    if (str(row["owner_user_id"]) != guard.owner_user_id
            or str(row["access_scope"]) != "user_private"
            or str(row["capability_scope"]) != guard.scope.domain):
        raise RoutineForbidden("routine ownership or scope changed")
    key = read_user_key_on_conn(conn, guard.owner_user_id)
    verified = verify_booked_home_on_conn(
        conn,
        owner_user_id=guard.owner_user_id,
        workspace=guard.scope.workspace,
        session_id=guard.scope.session_id,
        row=row,
        key=key,
        expected_domain=guard.scope.domain,
        require_booking=True,
    )
    if verified is None:
        raise RoutineForbidden("routine booking missing")
    booked, revision = verified
    if booked != guard.scope:
        raise RoutineForbidden("routine home changed")
    if int(row["version"]) != guard.expected_version or revision != guard.expected_booking_revision:
        raise ValueError("stale routine version")
    if str(row["status"]) != guard.expected_status:
        raise ValueError("stale routine status")
    return booked, revision
