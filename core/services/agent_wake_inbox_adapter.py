"""M2 wake-contract (`agent_result` wait: prefix) adapter & shared canonical wake lifecycle.

Lock ordering (deadlock-free, no nested writers):
  1. Resolvers and wake gates are strictly read-only (closed SQLite connections,
     no DDL, no `in_flight_runs._mutate`).
  2. `wake_gateway.anmod_om_vaekning` is always called OUTSIDE `ifr._mutate`.
  3. `source_event` holds `ifr._mutate` (existing FileLock) and performs only
     short pure SELECTs against SQLite (`inbox_items`, `visible_runs`, `users`,
     `chat_sessions`, `agent_wait_contracts`, `agent_assignments`) before
     committing durable exact-claim receipts atomically. No auto-ACK of
     `agent_result_outbox` or `agent_feed_refs`.
"""
from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any, Callable

from core.services import in_flight_runs as ifr
from core.services import inbox_binding
from core.services.inbox_binding import (
    SOURCE_DOMAINS,
    SourceAuthority,
    authority_dict,
    authority_from_dict,
    canonical_owner,
    validate_scope,
)

logger = logging.getLogger(__name__)


def assess_legacy_closure(
    conn: sqlite3.Connection, row: dict[str, Any], identity: dict[str, Any],
) -> dict[str, Any]:
    """Read historical agent-wait facts without manufacturing a wake binding.

    Old ``vaekning`` rows have no M1 binding or session. Even fully acknowledged
    assignment results do not prove that the wake was treated or that any
    follow-up is represented. This hook can only retain or request review.
    """
    task_id = str(row.get("task_id") or "")
    if not task_id.startswith("agentwake-") or len(task_id) <= len("agentwake-"):
        return {"disposition": "review", "reason_code": "legacy_wake_source_unknown",
                "obligations": ["unknown"], "remaining_work": "Identify the exact wake source"}
    contract_id = task_id.removeprefix("agentwake-")
    result: dict[str, Any] = {
        "source_kind": "agent_wait_legacy", "source_id": contract_id,
        "occurrence_id": task_id, "disposition": "review",
        "reason_code": "agent_wait_source_unverified", "target_status": None,
        "obligations": ["wait_result_delivery", "wake_treatment", "followup_review"],
        "evidence_refs": [f"agent_wait_contracts:{contract_id}"],
        "remaining_work": "Verify owner, home, exact result receipts and wake treatment",
    }
    wait = conn.execute(
        "SELECT * FROM agent_wait_contracts WHERE contract_id=?", (contract_id,)
    ).fetchone()
    if wait is None:
        result["reason_code"] = "agent_wait_contract_missing"
        return result
    w = dict(wait)
    if w.get("wake_task_id") != task_id:
        result["reason_code"] = "agent_wait_occurrence_conflict"
        return result
    try:
        ids = json.loads(w.get("assignment_ids_json") or "[]")
    except (TypeError, ValueError):  # Historical assignment list cannot be guessed from text.
        result["reason_code"] = "agent_wait_assignment_list_invalid"
        return result
    if (not isinstance(ids, list) or not ids or len(ids) > 100
            or any(not isinstance(a, str) or not a.strip() for a in ids)
            or len(set(ids)) != len(ids)):
        result["reason_code"] = "agent_wait_assignment_list_invalid"
        return result
    result["assignment_count"] = len(ids)
    result["condition"] = w.get("condition")
    result["wait_status"] = w.get("status")
    result["owner_relation"] = (
        "exact" if w.get("owner_user_id") == row.get("bruger_id")
        else "needs_fresh_two_way_alias_proof"
    )
    result["home_relation"] = (
        "exact" if w.get("origin_session_id") and w.get("origin_session_id") == row.get("session_id")
        else "historical_home_unverified"
    )
    if w.get("status") != "fired":
        result["reason_code"] = "agent_wait_not_fired"
        return result
    if w.get("condition") not in {"all_terminal", "first_terminal"}:
        result["reason_code"] = "agent_wait_condition_unknown"
        return result
    terminal = {"completed", "failed", "cancelled", "timed_out", "declined"}
    child_facts = []
    acknowledged = 0
    for aid in ids:
        assignment = conn.execute(
            "SELECT status, owner_user_id, origin_session_id, terminal_at "
            "FROM agent_assignments WHERE assignment_id=?", (aid,)
        ).fetchone()
        if assignment is None:
            result["reason_code"] = "agent_wait_assignment_missing"
            return result
        a = dict(assignment)
        if (a["owner_user_id"] != w.get("owner_user_id")
                or a["origin_session_id"] != w.get("origin_session_id")):
            result["reason_code"] = "agent_wait_assignment_scope_conflict"
            return result
        outboxes = conn.execute(
            "SELECT message_id, delivery_status, owner_user_id, origin_session_id "
            "FROM agent_result_outbox WHERE assignment_id=? AND result_type='agent_result'",
            (aid,),
        ).fetchall()
        feeds = conn.execute(
            "SELECT acknowledged_at, owner_user_id, origin_session_id "
            "FROM agent_feed_refs WHERE ref_kind='agent' AND ref_id=?", (aid,)
        ).fetchall()
        if len(outboxes) > 1 or len(feeds) > 1:
            result["reason_code"] = "agent_wait_ambiguous_result_receipts"
            return result
        o, f = dict(outboxes[0]) if outboxes else {}, dict(feeds[0]) if feeds else {}
        if (o and (o.get("owner_user_id") != w.get("owner_user_id")
                   or o.get("origin_session_id") != w.get("origin_session_id"))
                or f and (f.get("owner_user_id") != w.get("owner_user_id")
                          or f.get("origin_session_id") != w.get("origin_session_id"))):
            result["reason_code"] = "agent_wait_result_scope_conflict"
            return result
        ack = bool(a["status"] in terminal and o.get("delivery_status") == "acknowledged"
                   and f.get("acknowledged_at"))
        acknowledged += int(ack)
        child_facts.append([aid, a["status"], a["terminal_at"],
                            o.get("message_id"), o.get("delivery_status"),
                            f.get("acknowledged_at")])
        result["evidence_refs"].extend(
            [f"agent_assignments:{aid}", f"agent_result_outbox:{o.get('message_id') or aid}",
             f"agent_feed_refs:agent:{aid}"])
    result["acknowledged_assignments"] = acknowledged
    evidence = {"wait": [contract_id, w.get("status"), w.get("updated_at"),
                         w.get("condition"), w.get("owner_user_id"),
                         w.get("origin_session_id")], "children": child_facts}
    result["source_revision"] = hashlib.sha256(json.dumps(
        evidence, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    if acknowledged != len(ids):
        result["reason_code"] = "agent_wait_result_ack_pending"
        result["remaining_work"] = "Preserve the wait while exact result receipts are incomplete"
    elif w.get("condition") == "first_terminal":
        result["reason_code"] = "agent_wait_trigger_and_other_outcomes_unverified"
    else:
        result["reason_code"] = "agent_wait_ack_not_treatment"
        result["remaining_work"] = "Verify wake treatment, follow-up, owner and home"
    return result

WAIT_SOURCE_KIND = "agent_result"
WAIT_SOURCE_PREFIX = "wait:"
ALLOWED_ROLES = frozenset({"owner", "member", "admin"})


def durable_user_role(owner_id: str) -> tuple[str, str] | None:
    """Pure read-only durable `(role, workspace)` check from SQLite `users`."""
    oid = str(owner_id or "").strip()
    if not oid:
        return None
    try:
        from core.runtime import db
        user = db.get_user_row(oid)
    except Exception:  # self-safe: uventet fejl ved opslag → tomt svar (None) – aldrig et gæt
        return None
    if not user or user.get("deleted_at"):
        return None
    role = str(user.get("role") or "").strip().lower()
    ws = str(user.get("workspace") or "").strip()
    if role not in ALLOWED_ROLES or not ws:
        return None
    return (role, ws)


def _wait_lineage(*, contract_id: str, owner_id: str, session_id: str,
                  parent_run_id: str, condition: str, assignment_ids: list[str],
                  asg_lineages: list[str], created_at: str) -> str:
    payload = {
        "contract_id": contract_id, "owner_id": owner_id,
        "session_id": session_id, "parent_run_id": parent_run_id,
        "condition": condition, "assignment_ids": assignment_ids,
        "assignment_lineages": asg_lineages, "created_at": created_at,
    }
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:32]
    return f"agent_wait:{digest}"


def _parse_wait_source_id(source_id: str, occurrence_id: str) -> str | None:
    sid = str(source_id or "").strip()
    occ = str(occurrence_id or "").strip()
    if not sid.startswith(WAIT_SOURCE_PREFIX):
        return None
    cid = sid[len(WAIT_SOURCE_PREFIX):].strip()
    if not cid or occ != f"agentwake-{cid}":
        return None
    return cid


def _resolve_wait_proof(contract_id: str) -> tuple[SourceAuthority | None, str, str, bool]:
    """Pure SELECT proof correlating wait contract, assignments, bindings, stops, and outbox.

    Returns `(authority_or_None, role, error_reason, is_active)`.
    """
    from core.runtime import db_core
    from core.runtime.db_agent_contract import ASSIGNMENT_TERMINAL, RESULT_TYPE
    from core.runtime.db_agent_wait import _stop_reason
    from core.services.agent_result_inbox_adapter import _parse_binding_for_row

    cid = str(contract_id or "").strip()
    if not cid:
        return (None, "", "unbound", False)
    try:
        with db_core.connect() as conn:
            c = conn.execute(
                "SELECT * FROM agent_wait_contracts WHERE contract_id=?", (cid,),
            ).fetchone()
            if c is None:
                return (None, "", "unbound", False)
            try:
                asg_ids = sorted({
                    str(a).strip() for a in json.loads(c["assignment_ids_json"] or "[]")
                    if str(a).strip()
                })
            except (TypeError, ValueError):  # self-safe: malformet binding/metadata → tomt svar (None) – aldrig et gæt
                return (None, "", "unbound", False)
            if not asg_ids:
                return (None, "", "unbound", False)
            marks = ",".join("?" * len(asg_ids))
            rows = conn.execute(
                f"SELECT * FROM agent_assignments WHERE assignment_id IN ({marks})",
                asg_ids,
            ).fetchall()
            if len(rows) != len(asg_ids):
                return (None, "", "unbound", False)
            by_id = {str(r["assignment_id"]): r for r in rows}
            c_owner = str(c["owner_user_id"] or "").strip()
            c_sid = str(c["origin_session_id"] or "").strip()
            c_parent = str(c["parent_run_id"] or "").strip()
            bound_scope = None
            bound_role = ""
            asg_lineages: list[str] = []
            terminal_with_outbox = 0
            for aid in asg_ids:
                row = by_id.get(aid)
                if row is None:
                    return (None, "", "unbound", False)
                if str(row["owner_user_id"] or "") != c_owner or str(row["origin_session_id"] or "") != c_sid:
                    return (None, "", "binding_mismatch", False)
                r_parent = str(row["parent_run_id"] or "").strip()
                if not c_parent or r_parent != c_parent:
                    return (None, "", "lineage_mismatch", False)
                parsed = _parse_binding_for_row(row)
                if parsed is None:
                    return (None, "", "unbound", False)
                scope, role, lineage = parsed
                if bound_scope is None:
                    bound_scope, bound_role = scope, role
                elif scope != bound_scope or role != bound_role:
                    return (None, "", "binding_mismatch", False)
                asg_lineages.append(lineage)
                if str(row["status"] or "") in ASSIGNMENT_TERMINAL:
                    ob = conn.execute(
                        "SELECT sender_agent_id FROM agent_result_outbox "
                        "WHERE assignment_id=? AND result_type=? AND owner_user_id=? AND origin_session_id=?",
                        (aid, RESULT_TYPE, scope.owner_id, scope.session_id),
                    ).fetchone()
                    if ob is not None and str(ob["sender_agent_id"] or "") == str(row["agent_id"] or ""):
                        terminal_with_outbox += 1
            parent_stopped = bool(c_parent and _stop_reason(conn, c_parent) is not None)
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc).lower():
            return (None, "", "unbound", False)
        raise

    if bound_scope is None or bound_scope.domain not in SOURCE_DOMAINS[WAIT_SOURCE_KIND]:
        return (None, "", "source_policy", False)
    if bound_scope.owner_id != c_owner or bound_scope.session_id != c_sid:
        return (None, "", "binding_mismatch", False)
    durable = durable_user_role(bound_scope.owner_id)
    role_ok = durable is not None and durable[0] == bound_role and durable[1] == bound_scope.workspace
    scope_ok = validate_scope(bound_scope)
    cond = str(c["condition"] or "")
    cond_ok = cond in {"first_terminal", "all_terminal"} and ((terminal_with_outbox >= 1) if cond == "first_terminal" else (terminal_with_outbox == len(asg_ids)))
    occ = f"agentwake-{cid}"
    lineage = _wait_lineage(
        contract_id=cid, owner_id=bound_scope.owner_id, session_id=bound_scope.session_id,
        parent_run_id=c_parent, condition=cond, assignment_ids=asg_ids,
        asg_lineages=asg_lineages, created_at=str(c["created_at"] or ""),
    )
    auth = SourceAuthority(
        scope=bound_scope, source_kind=WAIT_SOURCE_KIND,
        source_id=f"{WAIT_SOURCE_PREFIX}{cid}", occurrence_id=occ,
        authority_ref=f"agent_wait:{cid}", revision=1,
        wake_allowed=True, active=True, lineage=lineage,
    )
    is_active = (
        str(c["status"] or "") == "fired"
        and not str(c["stop_reason"] or "").strip()
        and not parent_stopped
        and role_ok and scope_ok and cond_ok
    )
    if not is_active:
        return (replace(auth, active=False), bound_role, "inactive_authority", False)
    return (auth, bound_role, "", True)


def resolve_wait_authority(source_id: str, occurrence_id: str) -> SourceAuthority | None:
    """Pure read-only M1 authority resolver for `agent_result` wait-contract wakes."""
    cid = _parse_wait_source_id(source_id, occurrence_id)
    if cid is None:
        return None
    auth, _role, _err, is_active = _resolve_wait_proof(cid)
    if auth is None:
        return None
    rec = ifr._load().get(auth.occurrence_id)
    if rec is not None:
        raw_bind = rec.get("m1_binding")
        if not isinstance(raw_bind, dict):
            return None
        try:
            stored = authority_from_dict(raw_bind)
        except (TypeError, ValueError, KeyError):  # self-safe: malformet binding/metadata → tomt svar (None) – aldrig et gæt
            return None
        if stored != replace(auth, active=True):
            return None
        st = str(rec.get("status") or "")
        if st in {"completed", "cancelled", "failed_terminal", "parked"} or rec.get("m1_terminal"):
            is_active = False
    return auth if is_active else replace(auth, active=False)


def wait_wake_gate(auth: SourceAuthority) -> tuple[bool, str]:
    """Pure read-only wake gate for wait-contract wakes."""
    resolved = resolve_wait_authority(auth.source_id, auth.occurrence_id)
    if resolved is None:
        return (False, "unbound")
    if resolved != auth or not resolved.active or not resolved.wake_allowed:
        return (False, "inactive_authority")
    rec = ifr._load().get(auth.occurrence_id)
    if rec is None:
        return (False, "unbound")
    if rec.get("m1_binding") != authority_dict(auth):
        return (False, "authority_changed")
    if rec.get("m1_terminal"):
        return (False, "already_terminal")
    if rec.get("m1_accepted"):
        return (False, "already_accepted")
    if str(rec.get("status") or "") in {"completed", "cancelled", "failed_terminal", "parked"}:
        return (False, "inactive_authority")
    return (True, "ok")


def build_wait_execution_prompt(post: dict[str, Any]) -> str:
    if not isinstance(post, dict):
        return ""
    try:
        expected = authority_from_dict(post.get("binding") or {})
    except (TypeError, ValueError, KeyError):  # self-safe: malformet binding/metadata → tom streng – aldrig et gæt
        return ""
    if expected.source_kind != WAIT_SOURCE_KIND or not expected.source_id.startswith(WAIT_SOURCE_PREFIX):
        return ""
    if (str(post.get("bruger_id") or "") != expected.scope.owner_id
            or str(post.get("session_id") or "") != expected.scope.session_id):
        return ""
    resolved = resolve_wait_authority(expected.source_id, expected.occurrence_id)
    if resolved is None or resolved != expected or not resolved.active:
        return ""
    rec = ifr._load().get(expected.occurrence_id)
    if not isinstance(rec, dict) or rec.get("m1_binding") != authority_dict(expected):
        return ""
    return str(rec.get("original_request") or "").strip()


def register_wake_with_gateway(rec: dict[str, Any], *, auth: SourceAuthority | None) -> dict[str, Any]:
    """Register a wake with exact `wake_gateway.anmod_om_vaekning` contract (no guessing)."""
    from core.services.wake_gateway import anmod_om_vaekning

    tid = str(rec.get("task_id") or "").strip()
    tekst = str(rec.get("original_request") or rec.get("excerpt") or "").strip() or f"unbound wake {tid}"
    if auth is not None:
        return anmod_om_vaekning(
            kilde=auth.source_kind,
            sag=f"{auth.source_kind}:{auth.occurrence_id}",
            tekst=tekst,
            bruger_id=auth.scope.owner_id,
            session_id=auth.scope.session_id,
            permission_session=auth.scope.session_id,
            tool_scope=auth.scope.domain,
            task_id=tid,
            origin="agent-wake",
            importance="normal",
            source_kind=auth.source_kind,
            source_id=auth.source_id,
            occurrence_id=auth.occurrence_id,
        )
    raw_owner = str(rec.get("force_user_id") or "").strip()
    owner = canonical_owner(raw_owner) if raw_owner else ""
    sk = str(rec.get("source_kind") or rec.get("wake_kind") or "unknown_wake").strip()
    return anmod_om_vaekning(
        kilde=sk,
        sag=f"unbound:{tid or 'missing'}",
        tekst=tekst,
        bruger_id=owner,
        session_id="",
        permission_session="",
        tool_scope="",
        task_id=tid,
        origin="agent-wake",
        importance="normal",
        source_kind=sk,
        source_id=str(rec.get("source_id") or tid),
        occurrence_id=str(rec.get("occurrence_id") or tid),
    )


def mark_journal_queued(task_id: str, *, kilde_id: str, gateway_status: str,
                        expected_generation: int | None = None,
                        expected_owner: str = "") -> bool:
    def change(records):
        rec = records.get(task_id)
        if rec is None:
            return False
        if expected_generation is not None:
            if (int(rec.get("recovery_generation") or 0) != int(expected_generation)
                    or str(rec.get("recovery_owner") or "") != str(expected_owner)):
                return False
        if rec.get("m1_accepted") or rec.get("m1_terminal"):
            return True
        if str(rec.get("status") or "") in {"completed", "cancelled", "failed_terminal", "parked"}:
            return False
        rec["status"] = "queued_inbox"
        rec["inbox_kilde_id"] = str(kilde_id or "")
        rec["gateway_status"] = str(gateway_status or "")
        rec["recovery_owner"] = ""
        rec["recovery_lease_until"] = ""
        rec["next_attempt_at"] = ""
        rec["notice_pending"] = False
        return True
    return bool(ifr._mutate(change))


def mark_journal_parked(task_id: str, *, reason: str, kilde_id: str = "",
                        expected_generation: int | None = None,
                        expected_owner: str = "") -> bool:
    def change(records):
        rec = records.get(task_id)
        if rec is None:
            return False
        if expected_generation is not None:
            if (int(rec.get("recovery_generation") or 0) != int(expected_generation)
                    or str(rec.get("recovery_owner") or "") != str(expected_owner)):
                return False
        if rec.get("m1_accepted") or rec.get("m1_terminal"):
            return False
        rec["status"] = "parked"
        rec["parked"] = True
        rec["park_reason"] = str(reason or "unbound")[:160]
        rec["exit_reason"] = f"parked:{str(reason or 'unbound')[:120]}"
        if kilde_id:
            rec["inbox_kilde_id"] = str(kilde_id)
        rec["settled_at"] = ifr._iso()
        rec["recovery_owner"] = ""
        rec["recovery_lease_until"] = ""
        rec["next_attempt_at"] = ""
        rec["notice_pending"] = False
        return True
    return bool(ifr._mutate(change))


def stage_and_register_wait_contract(contract: dict[str, Any]) -> dict[str, Any]:
    """Stage a fired wait contract with immutable proof and register with canonical gateway."""
    from core.services.agent_wake_intentions import WAKE_KIND, stage_parked_wake, stage_wake, wake_message

    cid = str(contract.get("contract_id") or "").strip()
    task_id = f"agentwake-{cid}"
    asg_ids = json.loads(contract.get("assignment_ids_json") or "[]")
    msg = wake_message(condition=str(contract.get("condition") or ""), assignment_ids=asg_ids)
    auth, role, err, is_active = _resolve_wait_proof(cid)
    if auth is None or not is_active:
        reason = err or "inactive_authority"
        stage_parked_wake(
            task_id=task_id, owner_user_id=str(contract.get("owner_user_id") or ""),
            message=msg, parent_run_id=str(contract.get("parent_run_id") or ""),
            wake_kind=WAKE_KIND, source_kind=WAIT_SOURCE_KIND,
            source_id=f"{WAIT_SOURCE_PREFIX}{cid}", occurrence_id=task_id, reason=reason,
        )
        rec = ifr._load().get(task_id) or {"task_id": task_id, "force_user_id": contract.get("owner_user_id"),
                                           "original_request": msg, "source_kind": WAIT_SOURCE_KIND,
                                           "source_id": f"{WAIT_SOURCE_PREFIX}{cid}", "occurrence_id": task_id}
        kv = register_wake_with_gateway(rec, auth=None)
        if kv.get("kilde_id"):
            mark_journal_parked(task_id, reason=reason, kilde_id=str(kv.get("kilde_id") or ""))
        return {"task_id": task_id, "parked": True, "reason": reason, "kilde_id": str(kv.get("kilde_id") or "")}

    staged = stage_wake(
        task_id=task_id, session_id=auth.scope.session_id, owner_user_id=auth.scope.owner_id,
        message=msg, parent_run_id=str(contract.get("parent_run_id") or ""),
        wake_kind=WAKE_KIND, m1_binding=authority_dict(auth), booking_role=role,
        source_kind=auth.source_kind, source_id=auth.source_id, occurrence_id=auth.occurrence_id,
        authority_ref=auth.authority_ref, revision=auth.revision, lineage=auth.lineage,
        signal_dispatcher=False,
    )
    if staged.get("suppressed"):
        return {"task_id": task_id, "suppressed": True}
    if staged.get("conflict"):
        mark_journal_parked(task_id, reason="binding_conflict")
        return {"task_id": task_id, "parked": True, "reason": "binding_conflict"}
    rec = ifr._load().get(task_id)
    if not isinstance(rec, dict):
        return {"task_id": task_id, "registered": False}
    kv = register_wake_with_gateway(rec, auth=auth)
    st = str((kv or {}).get("status") or "")
    kid = str((kv or {}).get("kilde_id") or "")
    if st in {"queued", "deduped"}:
        mark_journal_queued(task_id, kilde_id=kid, gateway_status=st)
        return {"task_id": task_id, "registered": True, "status": st, "kilde_id": kid}
    return {"task_id": task_id, "registered": False, "status": st, "reason": str((kv or {}).get("grund") or "")}


def dispatch_claimed_wake_registration_only(
    krav: dict[str, Any], *, generation: int, owner: str, retry_after_s: float,
) -> dict[str, Any]:
    """Legacy recovery dispatcher wake branch: registration-only, always `started: 0`."""
    task_id = str(krav.get("task_id") or krav.get("run_id") or "")
    wake_kind = str(krav.get("wake_kind") or "").strip()
    if krav.get("m1_accepted") or krav.get("m1_terminal"):
        return {"started": 0, "released": 0, "claimed": task_id, "registered": 0, "reason": "already_admitted"}

    auth: SourceAuthority | None = None
    park_reason = "unknown_wake_kind"
    raw_bind = krav.get("m1_binding")
    if wake_kind == "agent_wait":
        src_id = str(krav.get("source_id") or "").strip()
        occ_id = str(krav.get("occurrence_id") or task_id).strip()
        resolved = resolve_wait_authority(src_id, occ_id) if src_id else None
        if resolved is not None and resolved.active and isinstance(raw_bind, dict) and raw_bind == authority_dict(resolved):
            auth = resolved
            park_reason = ""
        else:
            park_reason = "unbound_wait_wake"
    elif wake_kind == "task_continue":
        from core.services.task_continuation_inbox_adapter import resolve_authority as resolve_tc
        src_id = str(krav.get("source_id") or "").strip()
        occ_id = str(krav.get("occurrence_id") or task_id).strip()
        resolved = resolve_tc(src_id, occ_id) if src_id else None
        if resolved is not None and resolved.active and isinstance(raw_bind, dict) and raw_bind == authority_dict(resolved):
            auth = resolved
            park_reason = ""
        else:
            park_reason = "unbound_task_continuation"

    if auth is None:
        kv = register_wake_with_gateway(krav, auth=None)
        mark_journal_parked(
            task_id, reason=park_reason, kilde_id=str((kv or {}).get("kilde_id") or ""),
            expected_generation=generation, expected_owner=owner,
        )
        return {"started": 0, "released": 0, "parked": 1, "claimed": task_id, "error": park_reason,
                "kilde_id": str((kv or {}).get("kilde_id") or "")}

    kv = register_wake_with_gateway(krav, auth=auth)
    st = str((kv or {}).get("status") or "")
    kid = str((kv or {}).get("kilde_id") or "")
    grund = str((kv or {}).get("grund") or (kv or {}).get("reason") or "")
    if st in {"queued", "deduped"}:
        mark_journal_queued(
            task_id, kilde_id=kid, gateway_status=st,
            expected_generation=generation, expected_owner=owner,
        )
        return {"started": 0, "released": 0, "registered": 1, "claimed": task_id,
                "kilde_id": kid, "gateway_status": st}
    if grund == "authority_unavailable":
        ifr.release_recovery_claim(
            task_id, generation, owner=owner, reason=grund, retry_after_s=retry_after_s,
        )
        return {"started": 0, "released": 1, "claimed": task_id, "error": grund}
    mark_journal_parked(
        task_id, reason=grund or "gateway_rejected", kilde_id=kid,
        expected_generation=generation, expected_owner=owner,
    )
    return {"started": 0, "released": 0, "parked": 1, "claimed": task_id, "error": grund or "gateway_rejected"}


# ── canonical source_event engine (exact claim/token/epoch/version/run) ──────

def _receipt_key(post: dict[str, Any]) -> dict[str, Any] | None:
    try:
        kilde_id = str(post.get("kilde_id") or "").strip()
        claim_token = str(post.get("claim_token") or "").strip()
        claim_epoch = int(post.get("claim_epoch") or 0)
        binding_version = int(post.get("binding_version") or 0)
        run_id = str(post.get("admitted_run_id") or "").strip()
    except (TypeError, ValueError):  # self-safe: malformet binding/metadata → tomt svar (None) – aldrig et gæt
        return None
    if not kilde_id or not claim_token or not run_id or claim_epoch < 1 or binding_version < 1:
        return None
    return {
        "kilde_id": kilde_id, "claim_token": claim_token,
        "claim_epoch": claim_epoch, "binding_version": binding_version,
        "run_id": run_id,
    }


def _same_receipt(saved: Any, key: dict[str, Any]) -> bool:
    return isinstance(saved, dict) and all(saved.get(f) == key[f] for f in key)


def _read_fresh_m1_claim(post: dict[str, Any], event: str) -> dict[str, Any] | None:
    """Pure SELECT verification of canonical `inbox_items` row (no DDL, closed conn)."""
    from core.runtime import db_inbox

    key = _receipt_key(post)
    owner = str(post.get("bruger_id") or "").strip()
    if key is None or not owner:
        return None
    try:
        with db_inbox.connect() as conn:
            row = conn.execute(
                "SELECT * FROM inbox_items WHERE bruger_id=? AND kilde_id=?",
                (owner, key["kilde_id"]),
            ).fetchone()
    except sqlite3.OperationalError:  # self-safe: canonical tabel/DB er ikke læsbar → tomt svar (None) – aldrig et gæt
        return None
    if row is None:
        return None
    fresh = db_inbox._post_fra_raekke(row)
    if _receipt_key(fresh) != key or fresh.get("binding") != post.get("binding"):
        return None
    state = str(fresh.get("admission_state") or "").strip()
    if event == "accepted":
        if state not in {"accepting", "accepted", "terminal"}:
            return None
    elif event == "terminal":
        if state != "terminal" or str(fresh.get("source_accepted_ack") or "0") != "1":
            return None
    else:
        return None
    return fresh


def _verified_terminal_outcome(fresh_post: dict[str, Any], run_id: str) -> str | None:
    """Require canonical terminal settlement AND exact persisted `visible_runs` outcome."""
    pair = (str(fresh_post.get("status") or ""), str(fresh_post.get("afgjort_grund") or ""))
    canonical = {
        ("done", "completed"): "completed",
        ("fejlet", "failed"): "failed",
        ("drop", "cancelled"): "cancelled",
    }.get(pair)
    if canonical is None:
        return None
    rid = str(run_id or "").strip()
    if not rid:
        return None
    try:
        from core.runtime import db_core
        with db_core.connect() as conn:
            rows = conn.execute(
                "SELECT status FROM visible_runs WHERE run_id=?", (rid,),
            ).fetchall()
    except sqlite3.OperationalError:  # self-safe: canonical tabel/DB er ikke læsbar → tomt svar (None) – aldrig et gæt
        return None
    if not rows:
        return None
    mapped: set[str] = set()
    for row in rows:
        raw = str(row["status"] or "").strip().lower()
        norm = {
            "completed": "completed", "failed": "failed",
            "failed_terminal": "failed", "error": "failed",
            "cancelled": "cancelled", "canceled": "cancelled",
        }.get(raw)
        if norm is None:
            return None
        mapped.add(norm)
    if len(mapped) != 1:
        return None
    persisted = next(iter(mapped))
    return persisted if persisted == canonical else None


def handle_wake_source_event(
    post: dict[str, Any],
    event: str,
    *,
    expected_source_kind: str,
    verify_fresh_source: Callable[[SourceAuthority, dict[str, Any], str], bool],
    on_newly_accepted: Callable[[dict[str, Any], str], None] | None = None,
) -> bool:
    """Canonical M1 `source_event` handler under existing `in_flight_runs` FileLock.

    No nested writers: `verify_fresh_source` performs read-only checks inside
    `ifr._mutate`; `on_newly_accepted` runs strictly AFTER releasing FileLock.
    """
    if event not in {"accepted", "terminal"} or not isinstance(post, dict):
        return False
    key = _receipt_key(post)
    if key is None:
        return False
    try:
        expected_auth = authority_from_dict(post.get("binding") or {})
    except (TypeError, ValueError, KeyError):  # self-safe: malformet binding/metadata → afvises (False) – fail-closed
        return False
    if expected_auth.source_kind != expected_source_kind:
        return False
    if (str(post.get("bruger_id") or "") != expected_auth.scope.owner_id
            or str(post.get("session_id") or "") != expected_auth.scope.session_id):
        return False

    newly_accepted_snapshot: dict[str, Any] | None = None

    def change(records):
        nonlocal newly_accepted_snapshot
        fresh_post = _read_fresh_m1_claim(post, event)
        if fresh_post is None:
            return False
        try:
            fresh_auth = authority_from_dict(fresh_post.get("binding") or {})
        except (TypeError, ValueError, KeyError):  # self-safe: malformet binding/metadata → afvises (False) – fail-closed
            return False
        if (fresh_auth != expected_auth
                or fresh_auth.source_kind != expected_source_kind
                or str(fresh_post.get("bruger_id") or "") != fresh_auth.scope.owner_id
                or str(fresh_post.get("session_id") or "") != fresh_auth.scope.session_id):
            return False
        rec = records.get(fresh_auth.occurrence_id)
        if not isinstance(rec, dict) or rec.get("m1_binding") != authority_dict(fresh_auth):
            return False
        booking_role = str(rec.get("booking_role") or "").strip().lower()
        durable = durable_user_role(fresh_auth.scope.owner_id)
        if (durable is None or durable[0] != booking_role
                or durable[1] != fresh_auth.scope.workspace
                or not validate_scope(fresh_auth.scope)):
            return False
        if not verify_fresh_source(fresh_auth, rec, event):
            return False

        now_iso = datetime.now(UTC).isoformat()
        if event == "accepted":
            if rec.get("m1_terminal"):
                return False
            existing = rec.get("m1_accepted")
            if existing is not None:
                return _same_receipt(existing, key)
            if str(rec.get("status") or "") in {"completed", "cancelled", "failed_terminal", "parked"}:
                return False
            rec["m1_accepted"] = {**key, "accepted_at": now_iso}
            rec["admitted_run_id"] = key["run_id"]
            rec["inbox_kilde_id"] = key["kilde_id"]
            rec["status"] = "accepted_inbox"
            rec["recovery_owner"] = ""
            rec["recovery_lease_until"] = ""
            rec["next_attempt_at"] = ""
            rec["notice_pending"] = False
            newly_accepted_snapshot = dict(rec)
            return True

        if not _same_receipt(rec.get("m1_accepted"), key):
            return False
        outcome = _verified_terminal_outcome(fresh_post, key["run_id"])
        if outcome is None:
            return False
        existing_term = rec.get("m1_terminal")
        if existing_term is not None:
            return _same_receipt(existing_term, key) and existing_term.get("outcome") == outcome
        rec["m1_terminal"] = {**key, "outcome": outcome, "settled_at": now_iso}
        rec["status"] = {"completed": "completed", "cancelled": "cancelled", "failed": "failed_terminal"}[outcome]
        rec["exit_reason"] = f"inbox-terminal:{outcome}"
        rec["settled_at"] = now_iso
        rec["recovery_owner"] = ""
        rec["recovery_lease_until"] = ""
        rec["next_attempt_at"] = ""
        rec["notice_pending"] = False
        return True

    try:
        ok = bool(ifr._mutate(change))
    except Exception:
        logger.warning("agent_wake_inbox_adapter: source_event(%s) fejlede", event, exc_info=True)
        return False
    if ok and newly_accepted_snapshot is not None and on_newly_accepted is not None:
        on_newly_accepted(newly_accepted_snapshot, key["run_id"])
    return ok


def wait_source_event(post: dict[str, Any], event: str) -> bool:
    """Canonical M1 callback for wait-contract wakes (`agent_result` `wait:` prefix)."""
    def _verify(auth: SourceAuthority, _rec: dict[str, Any], ev: str) -> bool:
        cid = _parse_wait_source_id(auth.source_id, auth.occurrence_id)
        if cid is None:
            return False
        proof, _role, _err, is_active = _resolve_wait_proof(cid)
        if proof is None or replace(proof, active=True) != auth:
            return False
        if ev == "accepted" and not is_active:
            return False
        return True

    return handle_wake_source_event(
        post, event, expected_source_kind=WAIT_SOURCE_KIND, verify_fresh_source=_verify,
    )
