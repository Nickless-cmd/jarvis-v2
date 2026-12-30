"""Fixed server-owned `agent_result` source authority and atomic scoped ACK (M4).

Transaction invariant: all IMMEDIATE writers use dedicated `ClosingConnection`
instances via `db_core._make_connection(db_core.ClosingConnection)` so nested
read-only pooled queries never roll back a writer reservation. Schema ensures
happen strictly BEFORE critical write transactions; resolvers are pure SELECTs.
"""
from __future__ import annotations

from datetime import datetime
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


def pending_agent_results(scope: inbox_binding.InboxScope | None = None, *, with_followups=False) -> dict[str, Any]:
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
        # One worktree per assignment. Keep the extra read out of the mutation gate.
        fields = join = ""
        if with_followups and read_conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='agent_worktrees'").fetchone():
            fields = ", t.status AS tree_status, t.decision, t.decided_at "
            join = ("LEFT JOIN agent_worktrees t ON t.assignment_id=a.assignment_id "
                    "AND t.agent_id=a.agent_id AND t.owner_user_id=a.owner_user_id ")
        rows = read_conn.execute(
            "SELECT a.assignment_id, a.status, a.agent_id, a.goal, a.terminal_at, "
            f"a.source_binding_json, o.message_id, o.delivery_status, g.role AS agent_role {fields}"
            "FROM agent_assignments a "
            "LEFT JOIN agent_registry g ON g.agent_id = a.agent_id "
            "JOIN agent_result_outbox o "
            "  ON o.assignment_id = a.assignment_id "
            " AND o.result_type = ? "
            " AND o.owner_user_id = a.owner_user_id "
            " AND o.origin_session_id = a.origin_session_id "
            f"{join}WHERE canon_owner(a.owner_user_id) = ? AND a.origin_session_id = ? AND a.status IN ({marks}) "
            "ORDER BY a.created_at, a.rowid",
            (RESULT_TYPE, target_scope.owner_id, target_scope.session_id, *sorted(ASSIGNMENT_TERMINAL)),
        ).fetchall()
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc).lower():
            return {"status": "ok", "items": [], "parked": 0}
        raise
    items: list[dict[str, Any]] = []
    followups = []
    parked = 0
    for r in rows:
        if not str(r["source_binding_json"] or "").strip():
            parked += 1
            continue
        auth = resolve_authority(str(r["assignment_id"]), str(r["message_id"]))
        if auth is None:
            parked += 1
            continue
        if auth.scope != target_scope:
            continue
        if not auth.active:
            if not with_followups or _settled(r):
                continue
        target = items if auth.active else followups
        target.append({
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
    result = {"status": "ok", "items": items, "parked": parked}
    if with_followups:
        from core.services.agent_result_review_proof import without_integrated_reviews
        result["followups"] = without_integrated_reviews(target_scope, followups)
    return result


# Reviewers often have no tree of their own. Keep their follow-up until
# without_integrated_reviews proves that the reviewed change actually landed.
_NO_WORKTREE_ROLES = frozenset({
    "researcher", "critic", "planner", "watcher", "synthesizer",
    # Raad- og research-roller der aldrig skriver kode. Maalt 30/12-2026 som de
    # resterende roller med terminale assignments uden worktree-raekke.
    "acceptkritiker", "brugerrejse-efterprøver", "cadence-analytiker", "cli-ruten",
    "dobbeltleverance-dommer", "dobbeltleverance-kontrollant", "dsh-genbrug",
    "kontraktdesigner", "kortlaegger", "release-verifikator", "release-vogter",
    "run-efterforsker", "testdæknings-dommer", "worker-ruten",
})


def _settled(row):
    """Check independent worktree evidence, except for pure advisory roles without a tree."""
    if "tree_status" not in row.keys():
        return False
    role = str(row["agent_role"] or "")
    if row["tree_status"] is None and role in _NO_WORKTREE_ROLES:
        return True
    # En executor der fejlede eller blev annulleret foer den fik en worktree har
    # intet at integrere. En gennemfoert executor uden worktree er en anomali.
    if row["tree_status"] is None and role == "executor" and row["status"] != "completed":
        return True
    if row["tree_status"] not in {"decided", "removed"}:
        return False
    if row["status"] == "completed":
        if row["decision"] != "integrated":
            return False
    elif row["decision"] != "discarded":
        return False
    try:
        decided, terminal = (datetime.fromisoformat(row[k]) for k in ("decided_at", "terminal_at"))
        return bool(decided.tzinfo and terminal.tzinfo and decided >= terminal)
    except (ValueError, TypeError):  # Missing or malformed timestamps are not proof.
        return False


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
    if role == "owner" and scope.domain == "code":
        try:
            from core.services.agent_result_review_proof import confirm_late_ack
            confirm_late_ack(scope, asg_id, outbox["message_id"])
        except Exception:
            logger.warning("Could not verify integration after ACK. Follow-up remains open.", exc_info=True)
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
