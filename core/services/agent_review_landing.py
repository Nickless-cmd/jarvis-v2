"""Record the existing Git ancestor observation outside inbox reads."""
from __future__ import annotations

import hashlib
import json

from core.runtime.db_agent_contract import _conn, _now_iso


def landing_detail(row, decided_at: str) -> str:
    """Bind the exact reviewed integration, not the authorized second parent."""
    keys = ("approval_id", "builder", "worktree_id", "repo_path", "target_ref",
            "target_commit", "integrate_commit", "diff", "applied", "decision_note", "args_digest")
    fields = [row[key] for key in keys]
    data = json.dumps([*fields, decided_at], ensure_ascii=True, separators=(",", ":"))
    return "review-landed-v1 " + row["integrate_commit"] + " " + hashlib.sha256(data.encode("ascii")).hexdigest()


def record_observation(row, decided_at: str) -> None:
    """Only invoked after the reconciler observed this commit and decided the worktree.

    An interruption between the worktree decision and this optional receipt
    leaves the follow-up visible. A manual decision never issues a receipt.
    """
    if not decided_at or not row["applied"] or not row["exact_review"]:
        return
    from core.services import agent_worktree_git as g
    observed = _now_iso()
    if not g.is_ancestor(row["repo_path"], row["integrate_commit"], row["target_ref"]):
        return
    with _conn() as db:
        db.execute(
            "INSERT INTO agent_approval_audit(approval_id,event,actor,detail,at) "
            "SELECT ?, 'review_landed', 'runtime:reconcile', ?, ? WHERE NOT EXISTS ("
            "SELECT 1 FROM agent_approval_audit WHERE approval_id=? AND event='review_landed')",
            (row["approval_id"], landing_detail(row, decided_at), observed, row["approval_id"]),
        )
