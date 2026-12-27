"""Read source facts for one owner batch. Never execute a wake or change its source."""
from __future__ import annotations

import hashlib
import json
import re

from core.runtime import db_inbox_admission as admission
from core.services import autonomous_run_digest, inbox_verified_closure as proof


def fingerprint(record):
    return hashlib.sha256(admission._json(record).encode()).hexdigest()


def family(row):
    if row["kildetype"] == "digest":
        return "digest"
    if row["kildetype"] == "nexus" or row["origin"] in ("side-task-inspect", "side-task-local_write"):
        return "correspondence"
    if row["origin"] == "agent-wake":
        return "agent"
    return "other"


def _agent(conn, row, owner, aliases):
    tid = row["task_id"]
    cid = tid.removeprefix("agentwake-")
    key = admission.occurrence_key(owner, "agent_result", "wait:" + cid, tid)
    contract = conn.execute("SELECT * FROM agent_wait_contracts WHERE contract_id=?", (cid,)).fetchone()
    if (not cid or tid == cid or row["bruger_id"] != owner or row["kilde_id"] != key
            or not contract or contract["status"] != "fired" or contract["wake_task_id"] != tid
            or contract["owner_user_id"] not in aliases or contract["condition"] != "all_terminal"):
        return "wait_unconfirmed"
    ids = json.loads(contract["assignment_ids_json"])
    if not isinstance(ids, list) or not ids or len(ids) > 32:
        return "wait_unconfirmed"
    for aid in ids:
        a = conn.execute("SELECT * FROM agent_assignments WHERE assignment_id=?", (aid,)).fetchone()
        if not a or any(not a[k] or a[k] != contract[k] for k in (
                "owner_user_id", "parent_run_id", "origin_session_id")):
            return "assignment_unconfirmed"
        if a["status"] != "completed" or not a["terminal_at"]:
            return "assignment_incomplete"
        result = json.loads(a["outcome_json"], object_pairs_hook=proof._unique)
        if (result.get("delivery_verdict") != "solved" or result.get("delivery_unverified")
                or result.get("delivery_action") == "investigate"):
            return "unverified_delivery"
    # Even a successful assignment and an outbox ACK do not prove that the
    # parent used the result. Only the normal wake flow may settle that case.
    return "parent_receipt_required"


_CHECKS = {"completeness", "mechanical_evidence", "limits_integrity", "honest_termination"}
_PENDING = re.compile(
    r"[?…]|\.\.\.|\b(mangl\w*|afventer|afvent|venter|afvis\w*|fejl\w*|uafklaret|"
    r"bloker\w*|beslut\w*|godkend\w*|kræver|skal|bør|kan ikke|ikke endnu|endnu ikke|"
    r"næste|resterer|udestår|udestående|opfølg\w*|pending|todo|failed|blocked|unresolved|"
    r"instruktion\w*|ignore|ignorér|reviewed_now)\b", re.I)


def _digest(conn, row, aliases):
    """Only informational reports whose exact source passed the delivery checks."""
    rid, sid = row["oprettende_run_id"], row["session_id"]
    if (not rid.startswith("autonomous-") or row["kilde_id"] != "referat-" + rid
            or not sid or row["admission_reason"] != "legacy_unbound"
            or any(row[k] for k in ("task_id", "origin", "output_sti", "output_bytes",
                                     "payload_hash", "leveret_at", "sidste_vaekning_at"))):
        return None
    session = conn.execute("SELECT owner_user_id, archived FROM chat_sessions WHERE session_id=?",
                           (sid,)).fetchone()
    if not session or session["owner_user_id"] not in aliases or session["archived"]:
        return None
    run = conn.execute("""SELECT status, error, session_id, user_id, started_at, finished_at,
        text_preview, verified_delivery, verification_basis FROM visible_runs WHERE run_id=?""",
                       (rid,)).fetchone()
    if (not run or run["session_id"] != sid or run["user_id"] not in aliases
            or run["status"] != "completed" or run["error"] or run["verified_delivery"] != 1
            or not run["finished_at"] or not run["started_at"]
            or proof._stamp(run["started_at"]) > proof._stamp(run["finished_at"])
            or not 0 <= proof._stamp(row["created_at"]) - proof._stamp(run["finished_at"]) <= 60):
        return None
    checks = json.loads(run["verification_basis"], object_pairs_hook=proof._unique)
    if not _CHECKS.issubset(checks) or any(x.get("outcome") != "passed" for x in checks.values()):
        return None
    if conn.execute("""SELECT 1 FROM inbox_items WHERE status='aaben' AND id<>?
            AND (oprettende_run_id=? OR admitted_run_id=? OR kilde_id=?) LIMIT 1""",
                    (row["id"], rid, rid, rid)).fetchone():
        return None
    text = run["text_preview"]
    if not text or _PENDING.search(text) or len(text) > 220:
        return None
    report = autonomous_run_digest.byg_referat(session_id=sid, output=text)
    body = report.partition("\n\n")[2]
    if (not report or report != row["beskrivelse"] or len(body.strip()) < 12
            or body != text.strip() or _PENDING.search(report)):
        return None
    return {"run": rid, "verified": fingerprint(dict(run)), "report": fingerprint(report)}


def _safe_lookup(fn, fallback, *args):
    # A corrupt source never qualifies and must not strand every later batch.
    try:
        return fn(*args)
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError):  # Malformed evidence must leave this item open.
        return fallback


def assess(conn, rows, scope, snapshot):
    """Return id -> (reason, receipt candidate). Missing evidence always stays open."""
    _, owner, aliases = scope
    plan = proof._plan(conn, snapshot, ids=list(rows)) if snapshot else {}
    result = {}
    for key, row in rows.items():
        reason, receipt = "source_receipt_required", None
        if row["kildetype"] == "worktree_decision":
            reason = "needs_owner"
        elif (row["admission_state"] != "unassigned" or row["binding_version"]
              or row["binding_json"] != "{}" or row["binding_history"] != "[]"
              or row["importance"] != "normal" or any(row[k] for k in (
                  "claim_token", "claim_epoch", "claim_expires_at", "admitted_run_id",
                  "source_accepted_ack", "source_terminal_ack", "source_callback_error",
                  "permission_session", "sidste_vaekning_tur", "leveret_til_run_id",
                  "afgjort_at", "afgjort_grund", "kraever_handling", "bloker"))):
            reason = "protected"
        elif conn.execute("SELECT COUNT(*) FROM inbox_items WHERE kilde_id=?",
                          (row["kilde_id"],)).fetchone()[0] != 1:
            reason = "ambiguous"
        elif family(row) == "agent":
            reason = _safe_lookup(_agent, "wait_unconfirmed", conn, row, owner, aliases)
        elif family(row) == "digest":
            receipt = _safe_lookup(_digest, None, conn, row, aliases)
            reason = "review" if receipt else "report_unconfirmed"
        elif row["kildetype"] == "scheduled":
            task = conn.execute("""SELECT owner_id, terminal_outcome FROM scheduled_tasks
                                WHERE task_id=?""", (row["kilde_id"],)).fetchone()
            if not task or task["owner_id"] not in aliases:
                reason = "schedule_owner_unconfirmed"
            elif not task["terminal_outcome"]:
                reason = "schedule_pending"
        elif key in plan:
            receipt = plan[key][-1]
            reason = "already_handled"
        elif row["kildetype"] == "nexus":
            message = snapshot[0].get(row["kilde_id"], {})
            reason = ("nexus_pending" if message.get("processing_status") == "pending"
                      else "direct_answer_required")
        result[key] = (reason, receipt)
    return result
