"""Review handlers for Nexus: review.list, review.read, review.submit.

Backed by the authoritative store `nexus_review_store` (table `nexus_reviews`).
Measured before building: the only review-named tables in jarvis.db are Jarvis'
own self-review signals (runtime_self_review_*, cognitive_self_reviews,
behavioral_decision_reviews) — none is addressed to a principal, so none was
reusable.

The principal always comes from the verified mandate, never from params; a
foreign review id answers like an unknown one. A review is never able to change
the reviewed work: submit only writes the verdict to the review row.
"""

from __future__ import annotations

from typing import Any

from core.services import nexus_review_store as store
from core.services.nexus_ops_evidence_review import OperationRefused, _require
from core.services.nexus_operation_contract import Operation

CAP_REVIEW_READ = "nexus.review.read"
CAP_REVIEW_SUBMIT = "nexus.review.submit"

__all__ = ["OPERATIONS", "OperationRefused", "resolve_delivery"]


def resolve_delivery(row: dict[str, Any]) -> dict[str, Any]:
    """The concrete delivery a review points at, with its actual outcome.

    No new field: an artifact review's `target_ref` is the producer's own
    `artifact_ref` (`<run_id>/<name>`, returned by `write_terminal_artifacts`).
    It is resolved through the `agent_artifacts` row (path + sha256) and the
    `agent_assignments` row, so the reviewer sees what the run really ended as.
    Anything unresolvable is `found: false` with a reason, never an empty object.
    """
    import hashlib
    from pathlib import Path

    from core.runtime.db_agent_contract import _conn
    from core.services.nexus_ops_artifacts import _read_result

    if row.get("target_kind") != "artifact":
        return {"found": False, "reason": "review targets a commit, not an assignment delivery"}
    ref = str(row.get("target_ref") or "")
    run_id, _, name = ref.partition("/")
    if not run_id or not name:
        return {"found": False, "reason": f"target_ref {ref!r} is not '<run_id>/<artifact>'"}
    conn = _conn()
    rec = conn.execute("SELECT * FROM agent_artifacts WHERE run_id=? AND name=?",
                       (run_id, name)).fetchone()
    if rec is None:
        return {"found": False, "ref": ref, "reason": "no such artifact registered for this run"}
    out: dict[str, Any] = {"found": True, "ref": ref, "assignment_id": rec["assignment_id"],
                           "agent_id": rec["agent_id"], "run_id": run_id, "artifact": name,
                           "artifact_path": rec["path"], "artifact_status": rec["status"]}
    path = Path(rec["path"])
    try:
        file_ok = hashlib.sha256(path.read_bytes()).hexdigest() == rec["sha256"]
        out["artifact_integrity"] = "ok" if file_ok else "corrupt"
    except OSError:
        out["artifact_integrity"] = "missing"
    out["result"] = _read_result(path.parent)
    a = conn.execute("SELECT status, terminal_at FROM agent_assignments WHERE assignment_id=?",
                     (rec["assignment_id"],)).fetchone()
    if a is None:
        out["assignment"] = {"found": False, "reason": "assignment row is gone"}
    else:
        out["assignment"] = {"found": True, "status": a["status"], "terminal_at": a["terminal_at"]}
    return out


def _review_list(mandate: dict[str, Any] | None, params: dict[str, Any]) -> Any:
    """Reviews addressed to the caller, newest first; optional status filter."""
    principal = _require(mandate, CAP_REVIEW_READ)
    status = str(params.get("status") or "").strip()
    if status and status not in store.STATUSES:
        raise OperationRefused(f"status must be one of {store.STATUSES}", code="INVALID_PARAMS")
    rows = store.list_reviews(principal, status=status)
    if not rows:
        return {"status": "ok", "found": False, "count": 0, "reviews": [],
                "reason": "no reviews addressed to this principal"}
    return {"status": "ok", "found": True, "count": len(rows), "reviews": rows}


def _review_read(mandate: dict[str, Any] | None, params: dict[str, Any]) -> Any:
    principal = _require(mandate, CAP_REVIEW_READ)
    review_id = str(params.get("review_id") or "").strip()
    if not review_id:
        raise OperationRefused("review_id is required", code="INVALID_PARAMS")
    row = store.get_review(principal, review_id)
    if row is None:
        return {"status": "ok", "found": False,
                "reason": "no such review addressed to this principal"}
    return {"status": "ok", "found": True, "review": row, "delivery": resolve_delivery(row)}


def _review_submit(mandate: dict[str, Any] | None, params: dict[str, Any]) -> Any:
    """Decide one of the caller's own reviews. Verdict + rationale are required."""
    principal = _require(mandate, CAP_REVIEW_SUBMIT)
    review_id = str(params.get("review_id") or "").strip()
    if not review_id:
        raise OperationRefused("review_id is required", code="INVALID_PARAMS")
    try:
        row = store.decide_review(principal, review_id, str(params.get("verdict") or "").strip(),
                                  params.get("rationale") or "")
    except store.ReviewStoreError as exc:
        code = "NOT_FOUND" if "not found" in str(exc) else "INVALID_PARAMS"
        raise OperationRefused(str(exc), code=code) from exc
    return {"status": "ok", "review": row}


def _build_operations() -> dict[str, Operation]:
    ops = [
        Operation(
            id="review.list", version="1", domain="review",
            summary="Pending and previous reviews for you",
            capability=CAP_REVIEW_READ, mutation=False, approval="none",
            object_boundary="reviews addressed to this principal",
            service="nexus_ops_review._review_list", evidence="review rows",
            input_schema={"type": "object", "properties": {"status": {"type": "string"}}},
            limits={"max_rows": 100},
            status="implemented", load=_review_list),
        Operation(
            id="review.read", version="1", domain="review",
            summary="One review request with mandate and criteria",
            capability=CAP_REVIEW_READ, mutation=False, approval="none",
            object_boundary="reviews addressed to this principal",
            service="nexus_ops_review._review_read", evidence="review record",
            input_schema={"type": "object", "properties": {"review_id": {"type": "string"}}},
            status="implemented", load=_review_read),
        Operation(
            id="review.submit", version="1", domain="review",
            summary="Submit a structured, version-bound review",
            capability=CAP_REVIEW_SUBMIT, mutation=True, approval="none",
            object_boundary="writes a review artifact; never changes the reviewed work",
            service="nexus_ops_review._review_submit", evidence="version-bound review artifact",
            input_schema={"type": "object", "properties": {
                "review_id": {"type": "string"}, "verdict": {"type": "string"},
                "rationale": {"type": "string"}}},
            status="implemented", load=_review_submit),
    ]
    return {op.id: op for op in ops}


OPERATIONS: dict[str, Operation] = _build_operations()
