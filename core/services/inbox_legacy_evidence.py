"""Read-only evidence for historical assignment decisions, reminders and digests.

The old rows cannot establish a trusted occurrence or a terminal treatment
receipt. Source facts only narrow the review, even when a decision exists.
"""
from __future__ import annotations

import hashlib
import json


def _worktree(row, facts):
    wid, owner, status, decision, decided_at = facts
    if not wid or not owner or owner != row.get("bruger_id"):
        return "worktree_scope_unverified", "Verify assignment, worktree and owner"
    if status == "retained" and not decision and not decided_at:
        return "worktree_decision_pending", "Await the owner's explicit decision"
    if (status in {"decided", "removed", "archived"} and decided_at
            and decision in {"integrated", "discarded", "kept"}):
        return "worktree_decision_requires_receipt", "Verify the decision revision and Inbox occurrence"
    return "worktree_decision_unverified", "Removal or archival alone is not an owner decision"


def _scheduled(row, facts):
    owner, recipient, session, occurrence, status, accepted, outcome, terminal_at = facts
    if not owner or owner != row.get("bruger_id") or (recipient and recipient != owner):
        return "scheduled_owner_unverified", "Resolve the exact scheduled owner and recipient"
    if not session or session != row.get("session_id") or not occurrence:
        return "scheduled_occurrence_unverified", "Verify the occurrence and original session"
    if not accepted or not outcome or not terminal_at:
        return "scheduled_treatment_unverified", "Verify the accepted run and its terminal result"
    return "scheduled_receipt_required", "Confirm the source receipt and any outstanding follow-up"


def _digest(row, facts):
    owner, session, status = facts
    if not owner or owner != row.get("bruger_id"):
        return "digest_owner_unverified", "Verify the source owner and any historical alias"
    if not session or session != row.get("session_id"):
        return "digest_home_unverified", "Verify the original session"
    if status != "completed":
        return "digest_run_not_completed", "Check the run outcome and outstanding follow-up"
    return "digest_treatment_unverified", "Obtain explicit source evidence of handling the report"


_CHECKS = {
    "worktree_decision": ("agent_worktrees", "assignment_id",
                          "worktree_id,owner_user_id,status,decision,decided_at", _worktree),
    "scheduled": ("scheduled_tasks", "task_id",
                  "owner_id,scheduled_for_user_id,session_id,occurrence_id,status,"
                  "accepted_run_id,terminal_outcome,terminal_at", _scheduled),
    "digest": ("visible_runs", "run_id", "user_id,session_id,status", _digest),
}


def assess_legacy_closure(conn, row, identity):
    """Match one exact source in the planner's existing SQLite read transaction."""
    kind = row["kildetype"]
    table, key, columns, check = _CHECKS[kind]
    occurrence = row.get("kilde_id")
    source = row.get("oprettende_run_id") if kind == "digest" else occurrence
    result = {"disposition": "review", "obligations": ["source_treatment", "owner_review"],
              "source_kind": kind + "_legacy", "target_status": None}
    if (not isinstance(source, str) or not source.strip()
            or (kind == "digest" and occurrence != f"referat-{source}")):
        return dict(result, reason_code="digest_run_identity_unverified" if kind == "digest"
                    else kind + "_identity_unverified", remaining_work="Identify the exact source")
    result.update(source_id=source, occurrence_id=occurrence)
    # Identifiers come exclusively from the closed registry above.
    matches = conn.execute(f"SELECT {columns} FROM {table} WHERE {key}=? LIMIT 2", (source,)).fetchall()
    if len(matches) != 1:
        return dict(result, reason_code=kind + ("_source_ambiguous" if matches else "_source_missing"),
                    remaining_work="Recover one unambiguous source record")
    facts = tuple(matches[0])
    reason, todo = check(row, facts)
    revision = hashlib.sha256(json.dumps([table, source, facts], default=str).encode()).hexdigest()
    return dict(result, reason_code=reason, remaining_work=todo, source_revision=revision,
                evidence_refs=[f"{table}:{source}"])
