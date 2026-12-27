"""Fixed server-owned `agent_result` source authority and atomic scoped ACK (M4).

Transaction invariant: all IMMEDIATE writers use dedicated `ClosingConnection`
instances via `db_core._make_connection(db_core.ClosingConnection)` so nested
read-only pooled queries never roll back a writer reservation. Schema ensures
happen strictly BEFORE critical write transactions; resolvers are pure SELECTs.
"""
from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
from typing import Any, Callable

from core.services import inbox_binding

logger = logging.getLogger(__name__)

SOURCE_KIND = "agent_result"
BINDING_VERSION = 1
_ALLOWED_ROLES = frozenset({"owner", "member", "admin"})


def _read_conn() -> sqlite3.Connection:
    """Pure read-only checkout; never runs DDL under a dedicated writer lock."""
    from core.runtime import db_core
    return db_core.connect()


def _ensure_tables_ready() -> None:
    """Ensure contract + feed tables BEFORE entering a dedicated writer TX."""
    from core.runtime.db_agent_contract import _conn
    conn = _conn()
    if conn.in_transaction:
        conn.commit()


def _assignment_lineage(
    *,
    assignment_id: str,
    agent_id: str,
    owner_id: str,
    session_id: str,
    parent_agent_id: str,
    parent_run_id: str,
    operation: str,
    created_at: str,
) -> str:
    payload = {
        "assignment_id": assignment_id,
        "agent_id": agent_id,
        "owner_id": owner_id,
        "session_id": session_id,
        "parent_agent_id": parent_agent_id,
        "parent_run_id": parent_run_id,
        "operation": operation,
        "created_at": created_at,
    }
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:32]
    return f"agent_assignment:{digest}"


def _canon(value: Any) -> str:
    """Kanonisk owner-id; raa discord-id og kanonisk hash giver samme resultat."""
    raw = str(value or "").strip()
    if not raw:
        return ""
    try:
        return inbox_binding.canonical_owner(raw) or raw
    except Exception as exc:  # noqa: BLE001
        logger.warning("agent_result_inbox_adapter: canonical_owner fejlede: %s", exc)
        return raw


def _authenticated_code_context() -> tuple[inbox_binding.InboxScope, str] | None:
    """Read-only live validation of current authenticated scope, user, and role."""
    from core.identity.workspace_context import current_role
    from core.runtime import db

    scope = inbox_binding.capture_authenticated_scope()
    if scope is None or scope.domain not in inbox_binding.SOURCE_DOMAINS[SOURCE_KIND]:
        return None
    role = str(current_role() or "").strip()
    if role not in _ALLOWED_ROLES:
        return None
    user = db.get_user_row(scope.owner_id)
    if not user or user.get("deleted_at") or str(user.get("role") or "") != role:
        return None
    return scope, role


def capture_assignment_creation_context(
    *, owner_user_id: str, origin_session_id: str,
) -> dict[str, Any] | None:
    """Read-only live capture of authenticated M1 creation scope; None if missing/mismatched."""
    try:
        ctx = _authenticated_code_context()
        if ctx is None:
            return None
        scope, role = ctx
        raw_owner = str(owner_user_id or "").strip()
        if not raw_owner or _canon(raw_owner) != scope.owner_id:
            return None
        if str(origin_session_id or "").strip() != scope.session_id:
            return None
        return {
            "scope": scope,
            "role": role,
            "owner_user_id": scope.owner_id,
            "origin_session_id": scope.session_id,
        }
    except Exception:  # self-safe: scope kan ikke udledes → None, aldrig et gæt
        return None


def serialize_assignment_binding(
    creation_ctx: dict[str, Any] | None,
    *,
    assignment_id: str,
    agent_id: str,
    owner_user_id: str,
    origin_session_id: str,
    parent_agent_id: str,
    parent_run_id: str,
    operation: str,
    created_at: str,
) -> str:
    """Pure serialization of validated creation context (zero DB/pooled calls)."""
    if not creation_ctx:
        return ""
    scope = creation_ctx.get("scope")
    role = str(creation_ctx.get("role") or "")
    if not isinstance(scope, inbox_binding.InboxScope) or role not in _ALLOWED_ROLES:
        return ""
    if (
        _canon(owner_user_id) != scope.owner_id
        or str(origin_session_id or "").strip() != scope.session_id
        or creation_ctx.get("owner_user_id") != scope.owner_id
        or creation_ctx.get("origin_session_id") != scope.session_id
    ):
        return ""
    lineage = _assignment_lineage(
        assignment_id=assignment_id,
        agent_id=agent_id,
        owner_id=scope.owner_id,
        session_id=scope.session_id,
        parent_agent_id=parent_agent_id,
        parent_run_id=parent_run_id,
        operation=operation,
        created_at=created_at,
    )
    record = {
        "version": BINDING_VERSION,
        "source_kind": SOURCE_KIND,
        "scope": {
            "owner_id": scope.owner_id,
            "domain": scope.domain,
            "session_id": scope.session_id,
            "workspace": scope.workspace,
            "workspace_kind": scope.workspace_kind,
            "workspace_root": scope.workspace_root,
        },
        "role": role,
        "assignment_id": assignment_id,
        "agent_id": agent_id,
        "parent_agent_id": parent_agent_id,
        "parent_run_id": parent_run_id,
        "operation": operation,
        "created_at": created_at,
        "authority_ref": f"agent_assignment:{assignment_id}",
        "lineage": lineage,
    }
    return json.dumps(record, sort_keys=True, separators=(",", ":"))


def _parse_binding_for_row(
    row: sqlite3.Row,
) -> tuple[inbox_binding.InboxScope, str, str] | None:
    """Pure in-memory verification of stored binding JSON against immutable row columns."""
    raw = str(row["source_binding_json"] or "").strip()
    if not raw:
        return None
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            return None
        if data.get("version") != BINDING_VERSION or data.get("source_kind") != SOURCE_KIND:
            return None
        scope = inbox_binding.InboxScope(**data["scope"])
    except (ValueError, TypeError, KeyError):  # self-safe: ulæselig/ugyldig binding → None (afvist)
        return None
    if scope.domain not in inbox_binding.SOURCE_DOMAINS[SOURCE_KIND]:
        return None
    role = str(data.get("role") or "")
    if role not in _ALLOWED_ROLES:
        return None
    if _canon(row["owner_user_id"]) != scope.owner_id:
        return None
    if str(row["origin_session_id"] or "") != scope.session_id:
        return None
    expected_lineage = _assignment_lineage(
        assignment_id=str(row["assignment_id"]),
        agent_id=str(row["agent_id"]),
        owner_id=scope.owner_id,
        session_id=scope.session_id,
        parent_agent_id=str(row["parent_agent_id"] or ""),
        parent_run_id=str(row["parent_run_id"] or ""),
        operation=str(row["operation"] or ""),
        created_at=str(row["created_at"] or ""),
    )
    if (
        data.get("assignment_id") != str(row["assignment_id"])
        or data.get("agent_id") != str(row["agent_id"])
        or data.get("parent_agent_id") != str(row["parent_agent_id"] or "")
        or data.get("parent_run_id") != str(row["parent_run_id"] or "")
        or data.get("operation") != str(row["operation"] or "")
        or data.get("created_at") != str(row["created_at"] or "")
        or data.get("lineage") != expected_lineage
    ):
        return None
    return scope, role, expected_lineage


def resolve_authority(source_id: str, occurrence_id: str) -> inbox_binding.SourceAuthority | None:
    """Pure SELECT reconstruction of `SourceAuthority` (no schema DDL, no writes)."""
    from core.runtime import db
    from core.runtime.db_agent_contract import ASSIGNMENT_TERMINAL, DELIVERY_STATES, RESULT_TYPE

    asg_id = str(source_id or "").strip()
    msg_id = str(occurrence_id or "").strip()
    if not asg_id or not msg_id:
        return None
    if asg_id.startswith("wait:"):
        from core.services.agent_wake_inbox_adapter import resolve_wait_authority
        return resolve_wait_authority(asg_id, msg_id)
    try:
        with _read_conn() as conn:
            row = conn.execute(
                "SELECT * FROM agent_assignments WHERE assignment_id=?", (asg_id,),
            ).fetchone()
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc).lower():
            return None
        raise
    if row is None or str(row["status"] or "") not in ASSIGNMENT_TERMINAL:
        return None
    parsed = _parse_binding_for_row(row)
    if parsed is None:
        return None
    scope, role, lineage = parsed
    if not inbox_binding._validate_scope(scope):
        return None
    user = db.get_user_row(scope.owner_id)
    if not user or user.get("deleted_at") or str(user.get("role") or "") != role:
        return None
    try:
        with _read_conn() as conn:
            outbox = conn.execute(
                "SELECT * FROM agent_result_outbox "
                "WHERE assignment_id=? AND result_type=? AND origin_session_id=?",
                (asg_id, RESULT_TYPE, scope.session_id),
            ).fetchone()
            feed = conn.execute(
                "SELECT owner_user_id, origin_session_id, acknowledged_at "
                "FROM agent_feed_refs WHERE ref_kind='agent' AND ref_id=?",
                (asg_id,),
            ).fetchone()
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc).lower():
            return None
        raise
    if (outbox is None or _canon(outbox["owner_user_id"]) != scope.owner_id
            or str(outbox["message_id"] or "") != msg_id):
        return None
    if str(outbox["sender_agent_id"] or "") != str(row["agent_id"] or ""):
        return None
    delivery_status = str(outbox["delivery_status"] or "")
    if delivery_status not in DELIVERY_STATES:
        return None
    feed_acked = False
    if feed is not None:
        if (_canon(feed["owner_user_id"]) != scope.owner_id
                or str(feed["origin_session_id"] or "") != scope.session_id):
            return None
        feed_acked = bool(str(feed["acknowledged_at"] or "").strip())
    fully_acked = (delivery_status == "acknowledged") and feed_acked
    revision = DELIVERY_STATES.index(delivery_status) + 1 + (1 if fully_acked else 0)
    return inbox_binding.SourceAuthority(
        scope=scope,
        source_kind=SOURCE_KIND,
        source_id=asg_id,
        occurrence_id=msg_id,
        authority_ref=f"{SOURCE_KIND}:{asg_id}:{msg_id}",
        revision=revision,
        wake_allowed=False,
        active=not fully_acked,
        lineage=lineage,
    )


def assess_closure(
    conn: sqlite3.Connection, row: dict[str, Any], identity: dict[str, Any],
) -> dict[str, Any]:
    """Historical direct-result evidence from the planner's read snapshot.

    No active resolver is used: a correctly acknowledged result is inactive by
    design. The wait-contract branch has different obligations and stays in
    review until its own historical assessor exists.
    """
    result: dict[str, Any] = {
        "disposition": "review", "reason_code": "agent_result_identity_unverified",
        "obligations": ["assignment_result_delivery"],
        "delivery_proven": False, "treatment_proven": False,
        "remaining_work": "Verify exact assignment, outbox, feed and source binding",
    }
    asg_id, msg_id = identity["source_id"], identity["occurrence_id"]
    if asg_id.startswith("wait:"):
        result["reason_code"] = "agent_wait_requires_assignment_review"
        return result
    if not asg_id or not msg_id or not row.get("session_id") or not row.get("binding_version"):
        return result
    try:
        binding = json.loads(row.get("binding_json") or "{}")
    except (TypeError, ValueError):  # Malformed historical inbox binding cannot prove source identity.
        return result
    if not isinstance(binding, dict) or not isinstance(binding.get("scope"), dict):
        return result
    if (binding.get("source_kind") != SOURCE_KIND
            or binding.get("source_id") != asg_id
            or binding.get("occurrence_id") != msg_id
            or binding["scope"].get("owner_id") != row.get("bruger_id")
            or binding["scope"].get("session_id") != row.get("session_id")):
        return result
    assignment = conn.execute(
        "SELECT * FROM agent_assignments WHERE assignment_id=?", (asg_id,)
    ).fetchone()
    if assignment is None:
        result["reason_code"] = "assignment_missing"
        return result
    a = dict(assignment)
    if (a["owner_user_id"] != row["bruger_id"]
            or a["origin_session_id"] != row["session_id"]):
        result["reason_code"] = "assignment_scope_conflict"
        return result
    try:
        source_binding = json.loads(a.get("source_binding_json") or "{}")
    except (TypeError, ValueError):  # Malformed assignment binding is review, never closure evidence.
        return result
    if not isinstance(source_binding, dict) or not isinstance(source_binding.get("scope"), dict):
        return result
    source_scope = source_binding["scope"]
    lineage = _assignment_lineage(
        assignment_id=asg_id, agent_id=a["agent_id"],
        owner_id=a["owner_user_id"], session_id=a["origin_session_id"],
        parent_agent_id=a.get("parent_agent_id") or "",
        parent_run_id=a.get("parent_run_id") or "",
        operation=a.get("operation") or "", created_at=a.get("created_at") or "",
    )
    if (source_binding.get("version") != BINDING_VERSION
            or source_binding.get("source_kind") != SOURCE_KIND
            or source_binding.get("assignment_id") != asg_id
            or source_binding.get("agent_id") != a["agent_id"]
            or source_binding.get("created_at") != a.get("created_at")
            or source_binding.get("parent_agent_id") != (a.get("parent_agent_id") or "")
            or source_binding.get("parent_run_id") != (a.get("parent_run_id") or "")
            or source_binding.get("operation") != (a.get("operation") or "")
            or source_binding.get("lineage") != lineage
            or source_binding.get("role") not in _ALLOWED_ROLES
            or source_scope.get("owner_id") != a["owner_user_id"]
            or source_scope.get("session_id") != a["origin_session_id"]
            or source_scope.get("domain") not in inbox_binding.SOURCE_DOMAINS[SOURCE_KIND]
            or binding["scope"] != source_scope
            or binding.get("authority_ref") != f"{SOURCE_KIND}:{asg_id}:{msg_id}"
            or binding.get("lineage") != lineage):
        result["reason_code"] = "assignment_binding_conflict"
        return result
    if a["status"] not in {"completed", "failed", "cancelled", "timed_out", "declined"}:
        result.update(disposition="retain", reason_code="assignment_not_terminal",
                      remaining_work="Wait for the exact assignment result")
        return result
    outbox = conn.execute(
        "SELECT * FROM agent_result_outbox WHERE assignment_id=? AND result_type=? "
        "AND origin_session_id=?", (asg_id, SOURCE_KIND, row["session_id"])
    ).fetchone()
    feed = conn.execute(
        "SELECT * FROM agent_feed_refs WHERE ref_kind='agent' AND ref_id=?", (asg_id,)
    ).fetchone()
    if outbox is None or feed is None:
        result["reason_code"] = "result_receipt_missing"
        return result
    o, f = dict(outbox), dict(feed)
    if (o["owner_user_id"] != row["bruger_id"]
            or o["origin_session_id"] != row["session_id"]
            or o["message_id"] != msg_id
            or o["sender_agent_id"] != a["agent_id"]
            or f["owner_user_id"] != row["bruger_id"]
            or f["origin_session_id"] != row["session_id"]):
        result["reason_code"] = "result_receipt_scope_conflict"
        return result
    evidence = {"assignment": [asg_id, a["status"], a.get("terminal_at")],
                "outbox": [msg_id, o["delivery_status"], o.get("updated_at")],
                "feed": [f.get("acknowledged_at"), f.get("acknowledged_by")]}
    result["source_revision"] = hashlib.sha256(json.dumps(
        evidence, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    result["evidence_refs"] = [f"agent_assignments:{asg_id}",
                                f"agent_result_outbox:{msg_id}",
                                f"agent_feed_refs:agent:{asg_id}"]
    if o["delivery_status"] != "acknowledged" or not f.get("acknowledged_at"):
        result.update(disposition="retain", reason_code="result_ack_pending",
                      remaining_work="Acknowledge this exact result in the owner session")
        return result
    result["delivery_proven"] = True
    if a["status"] != "completed":
        result.update(disposition="review", reason_code="terminal_failure_followup_unverified",
                      remaining_work="Verify any follow-up is fulfilled or durably represented")
        return result
    result.update(disposition="review", target_status=None,
                  reason_code="agent_result_treatment_unverified",
                  obligations=["source_treatment", "follow_up"],
                  remaining_work="Verify source treatment and resolution of follow-up for this result")
    return result


def wake_gate(auth: inbox_binding.SourceAuthority) -> tuple[bool, str]:
    if str(getattr(auth, "source_id", "") or "").startswith("wait:"):
        from core.services.agent_wake_inbox_adapter import wait_wake_gate
        return wait_wake_gate(auth)
    return (False, "notify_only")


def source_event(post: dict[str, Any], event: str) -> bool:
    """Wait-contract wakes use `wait:` prefix; direct agent results stay notify-only."""
    sid = str(((post.get("binding") or {}).get("source_id")) or "").strip() if isinstance(post, dict) else ""
    if sid.startswith("wait:"):
        from core.services.agent_wake_inbox_adapter import wait_source_event
        return wait_source_event(post, event)
    return False


def build_execution_prompt(post: dict[str, Any]) -> str:
    sid = str(((post.get("binding") or {}).get("source_id")) or "").strip() if isinstance(post, dict) else ""
    if sid.startswith("wait:"):
        from core.services.agent_wake_inbox_adapter import build_wait_execution_prompt
        return build_wait_execution_prompt(post)
    return ""


def pending_agent_results(scope: inbox_binding.InboxScope | None = None) -> dict[str, Any]:
    """Pure SELECT query for unacknowledged terminal agent results in exact canonical owner+session."""
    from core.runtime.db_agent_contract import ASSIGNMENT_TERMINAL, RESULT_TYPE

    target_scope = scope if scope is not None else inbox_binding.capture_authenticated_scope()
    if target_scope is None or not inbox_binding.validate_scope(target_scope):
        return {"status": "unknown", "reason": "invalid_scope", "items": [], "parked": 0}
    if target_scope.domain not in inbox_binding.SOURCE_DOMAINS[SOURCE_KIND]:
        return {"status": "ok", "reason": "domain_not_applicable", "items": [], "parked": 0}
    marks = ",".join("?" for _ in ASSIGNMENT_TERMINAL)
    try:
        read_conn = _read_conn()
        # MAALT 24/12-2026: SQL-funktionen kaldes for HVER række i agent_assignments (ca. 1.600), og hvert kald slaar identiteten
        # op i brugertabellen (6.264 kald paa 3 gate-kald, ca. 0,26 s pr. gate-kald). Resultatet huskes derfor pr. RAA ejer-streng
        # INDEN FOR dette ene kald (frisk ved hvert nyt kald; aldrig paa tvaers af kald, jf. inbox_identity: ingen cache til autorisation).
        _husk: dict[str, str] = {}

        def _canon_i_kaldet(value: Any) -> str:
            nøgle = str(value or "")
            if nøgle not in _husk:
                _husk[nøgle] = _canon(value)
            return _husk[nøgle]

        read_conn.create_function("canon_owner", 1, _canon_i_kaldet, deterministic=True)
        rows = read_conn.execute(
            "SELECT a.assignment_id, a.status, a.agent_id, a.goal, a.terminal_at, "
            "a.source_binding_json, o.message_id, o.delivery_status "
            "FROM agent_assignments a "
            "JOIN agent_result_outbox o "
            "  ON o.assignment_id = a.assignment_id "
            " AND o.result_type = ? "
            " AND o.owner_user_id = a.owner_user_id "
            " AND o.origin_session_id = a.origin_session_id "
            f"WHERE canon_owner(a.owner_user_id) = ? AND a.origin_session_id = ? AND a.status IN ({marks}) "
            "ORDER BY a.created_at, a.rowid",
            (RESULT_TYPE, target_scope.owner_id, target_scope.session_id, *sorted(ASSIGNMENT_TERMINAL)),
        ).fetchall()
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc).lower():
            return {"status": "ok", "items": [], "parked": 0}
        raise
    items: list[dict[str, Any]] = []
    parked = 0
    for r in rows:
        if not str(r["source_binding_json"] or "").strip():
            parked += 1
            continue
        auth = resolve_authority(str(r["assignment_id"]), str(r["message_id"]))
        if auth is None:
            parked += 1
            continue
        if auth.scope != target_scope or not auth.active:
            continue
        items.append({
            "assignment_id": auth.source_id,
            "message_id": auth.occurrence_id,
            "status": str(r["status"]),
            "delivery_status": str(r["delivery_status"]),
            "agent_id": str(r["agent_id"]),
            "goal": str(r["goal"] or ""),
            "terminal_at": str(r["terminal_at"] or ""),
            "authority": auth,
            "revision": auth.revision,
        })
    return {"status": "ok", "items": items, "parked": parked}


def acknowledge_agent_result(
    assignment_id: str,
    *,
    actor: str = "",
    _tx_hook: Callable[[str, sqlite3.Connection], None] | None = None,
) -> dict[str, Any]:
    """Atomically ACK feed ref + exact `agent_result_outbox` row on a dedicated ClosingConnection."""
    from core.runtime import db_core
    from core.runtime.db_agent_contract import (
        ASSIGNMENT_TERMINAL,
        CONTRACT_VERSION,
        DELIVERY_STATES,
        RESULT_TYPE,
        _now_iso,
    )

    asg_id = str(assignment_id or "").strip()
    if not asg_id:
        return {"status": "error", "code": "INVALID_ARGUMENT", "error": "id kraeves",
                "acknowledged": False, "contract_version": CONTRACT_VERSION}

    def _unknown() -> dict[str, Any]:
        return {"status": "error", "code": "INVALID_SCOPE",
                "error": "ukendt assignment i aktuelt scope",
                "acknowledged": False, "assignment_id": asg_id,
                "contract_version": CONTRACT_VERSION}

    # Ensure contract + feed tables BEFORE acquiring the dedicated writer lock.
    _ensure_tables_ready()

    with db_core._make_connection(db_core.ClosingConnection) as conn:
        # Aeldre raekker har raa owner_user_id (discord-id); scope er kanonisk.
        conn.create_function("canon_owner", 1, _canon, deterministic=True)
        conn.execute("BEGIN IMMEDIATE")
        try:
            if _tx_hook is not None:
                _tx_hook("inside_tx_before_auth", conn)
            # Live authenticated scope + role check INSIDE the write lock so concurrent
            # principal/session/role revocation cannot be bypassed.
            ctx = _authenticated_code_context()
            if ctx is None:
                conn.rollback()
                return {"status": "error", "code": "INVALID_SCOPE",
                        "error": "ingen gyldig autentificeret code-scope for kvittering",
                        "acknowledged": False, "assignment_id": asg_id,
                        "contract_version": CONTRACT_VERSION}
            scope, role = ctx
            if _tx_hook is not None:
                _tx_hook("after_auth_before_write", conn)
            # Check exact canonical owner + session FIRST so foreign/missing IDs never leak details.
            row = conn.execute(
                "SELECT * FROM agent_assignments "
                "WHERE assignment_id=? AND canon_owner(owner_user_id)=? AND origin_session_id=?",
                (asg_id, scope.owner_id, scope.session_id),
            ).fetchone()
            if row is None:
                conn.rollback()
                return _unknown()
            if not str(row["source_binding_json"] or "").strip():
                conn.rollback()
                return {"status": "error", "code": "MISSING_PROVENANCE",
                        "error": "assignment mangler verificerbar kildebinding",
                        "acknowledged": False, "assignment_id": asg_id,
                        "contract_version": CONTRACT_VERSION}
            parsed = _parse_binding_for_row(row)
            if parsed is None:
                conn.rollback()
                return {"status": "error", "code": "INVALID_PROVENANCE",
                        "error": "ugyldig eller aendret assignment-binding",
                        "acknowledged": False, "assignment_id": asg_id,
                        "contract_version": CONTRACT_VERSION}
            bound_scope, bound_role, _lineage = parsed
            if bound_scope != scope or bound_role != role:
                conn.rollback()
                return _unknown()
            if str(row["status"] or "") not in ASSIGNMENT_TERMINAL:
                conn.rollback()
                return {"status": "error", "code": "INVALID_TRANSITION",
                        "error": "kun et afsluttet assignment kan kvitteres",
                        "acknowledged": False, "assignment_id": asg_id,
                        "contract_version": CONTRACT_VERSION}
            outbox = conn.execute(
                "SELECT * FROM agent_result_outbox "
                "WHERE assignment_id=? AND result_type=? "
                "AND canon_owner(owner_user_id)=? AND origin_session_id=?",
                (asg_id, RESULT_TYPE, scope.owner_id, scope.session_id),
            ).fetchone()
            if outbox is None:
                conn.rollback()
                return {"status": "error", "code": "MISSING_RESULT_OUTBOX",
                        "error": "assignment mangler agent_result i outbox",
                        "acknowledged": False, "assignment_id": asg_id,
                        "contract_version": CONTRACT_VERSION}
            if (str(outbox["sender_agent_id"] or "") != str(row["agent_id"] or "")
                    or str(outbox["delivery_status"] or "") not in DELIVERY_STATES):
                conn.rollback()
                return _unknown()
            feed = conn.execute(
                "SELECT owner_user_id, origin_session_id, acknowledged_at "
                "FROM agent_feed_refs WHERE ref_kind='agent' AND ref_id=?",
                (asg_id,),
            ).fetchone()
            if feed is not None and (
                _canon(feed["owner_user_id"]) != scope.owner_id
                or str(feed["origin_session_id"] or "") != scope.session_id
            ):
                conn.rollback()
                return _unknown()
            existing_ack = str(feed["acknowledged_at"] or "").strip() if feed is not None else ""
            if str(outbox["delivery_status"]) == "acknowledged" and existing_ack:
                conn.rollback()
                return {
                    "status": "ok",
                    "acknowledged": True,
                    "replayed": True,
                    "assignment_id": asg_id,
                    "message_id": str(outbox["message_id"]),
                    "acknowledged_at": existing_ack,
                    "contract_version": CONTRACT_VERSION,
                }
            now = _now_iso()
            ack_actor = str(actor or "").strip() or scope.owner_id
            ack_ts = existing_ack or now
            if feed is None:
                conn.execute(
                    "INSERT INTO agent_feed_refs (ref_kind, ref_id, owner_user_id, "
                    "origin_session_id, agent_id, created_at, acknowledged_at, acknowledged_by) "
                    "VALUES ('agent', ?, ?, ?, ?, ?, ?, ?)",
                    (asg_id, row["owner_user_id"], scope.session_id,
                     row["agent_id"], now, ack_ts, ack_actor),
                )
            elif not existing_ack:
                cur = conn.execute(
                    "UPDATE agent_feed_refs SET acknowledged_at=?, acknowledged_by=? "
                    "WHERE ref_kind='agent' AND ref_id=? AND owner_user_id=? "
                    "AND origin_session_id=? AND acknowledged_at=''",
                    (ack_ts, ack_actor, asg_id, feed["owner_user_id"], scope.session_id),
                )
                if cur.rowcount != 1:
                    raise RuntimeError("feed_ack_conflict")
            if _tx_hook is not None:
                _tx_hook("after_feed_before_outbox", conn)
            if str(outbox["delivery_status"]) != "acknowledged":
                cur = conn.execute(
                    "UPDATE agent_result_outbox SET delivery_status='acknowledged', updated_at=? "
                    "WHERE message_id=? AND assignment_id=? AND result_type=? "
                    "AND owner_user_id=? AND origin_session_id=? AND delivery_status != 'acknowledged'",
                    (now, outbox["message_id"], asg_id, RESULT_TYPE,
                     outbox["owner_user_id"], scope.session_id),
                )
                if cur.rowcount != 1:
                    raise RuntimeError("outbox_ack_conflict")
            if _tx_hook is not None:
                _tx_hook("after_outbox_before_commit", conn)
            conn.commit()
        except Exception as exc:  # noqa: BLE001
            if conn.in_transaction:
                conn.rollback()
            logger.warning("agent_result_inbox_adapter: atomisk ack fejlede for %s: %s", asg_id, exc)
            return {"status": "error", "code": "ACK_FAILED", "error": str(exc),
                    "acknowledged": False, "assignment_id": asg_id,
                    "contract_version": CONTRACT_VERSION}
    try:
        from core.services.agent_contract_projection import invalidate_feed_cache
        invalidate_feed_cache(scope.owner_id)
    except Exception:  # best-effort: feed-cache-invalidering må ikke vælte resultatet; cachen udløber selv
        pass
    return {
        "status": "ok",
        "acknowledged": True,
        "replayed": False,
        "assignment_id": asg_id,
        "message_id": str(outbox["message_id"]),
        "acknowledged_at": ack_ts,
        "contract_version": CONTRACT_VERSION,
    }
