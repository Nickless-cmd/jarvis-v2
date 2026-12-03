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

__all__ = ["OPERATIONS", "OperationRefused"]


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
    return {"status": "ok", "found": True, "review": row}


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
