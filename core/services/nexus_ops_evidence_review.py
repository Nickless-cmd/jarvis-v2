"""Evidence and proposal handlers for Nexus — §7 evidence/proposal domains.

WHY THIS FILE EXISTS
The registry declared `evidence.list`, `evidence.submit`, `review.list`,
`review.read`, `review.submit` and `proposal.submit` without a handler, so an
external principal got NOT_IMPLEMENTED for six advertised operations. Before
building, each backing service was measured:

* `evidence.submit`  — carried by `nexus_inbox.post_to_jarvis` (message_type
  "evidence"; idempotent, bounded, lands in Jarvis' inbox as DATA).
* `evidence.list`    — there is NO separate evidence store. The only evidence an
  external principal can legitimately see is what it submitted itself, which the
  inbox index records (`message_type == "evidence"`, `sender_principal`). Jarvis'
  internal evidence (decision_evidence etc.) is never read here.
* `proposal.submit`  — carried by `nexus_collaboration.submit_proposal`.
* `review.list` / `review.read` / `review.submit` — NOT BUILT. No review
  contract or review store exists anywhere in `core/`: nothing creates a review
  request addressed to a principal, and no version store to bind a verdict to.
  Inventing a data source would make these operations look alive while
  returning fiction, so they stay `declared` in the registry.

PRINCIPAL ISOLATION
The principal always comes from the verified mandate, never from params. Every
read filters on it; a foreign id answers like an unknown one.

MISSING RESOURCES ARE REPORTED
A read that finds nothing returns ``found: false`` with a reason, not an empty
object that could be mistaken for "nothing to see".
"""

from __future__ import annotations

import logging
from typing import Any

from core.services import nexus_collaboration, nexus_inbox
from core.services.nexus_operation_contract import Operation

logger = logging.getLogger(__name__)

CAP_EVIDENCE_READ = "nexus.evidence.read"
CAP_EVIDENCE_SUBMIT = "nexus.evidence.submit"
CAP_PROPOSAL_SUBMIT = "proposal.submit"


class OperationRefused(ValueError):
    """Caller refused by the contract; ``code`` becomes the structured error code."""

    def __init__(self, message: str, code: str = "DENIED") -> None:
        super().__init__(message)
        self.code = code


def _require(mandate: dict[str, Any] | None, capability: str) -> str:
    """Fail closed: active mandate, verified principal and the exact capability."""
    if not isinstance(mandate, dict):
        raise OperationRefused("no active mandate")
    if "state" in mandate and str(mandate.get("state") or "").strip().lower() != "active":
        raise OperationRefused("mandate is not active")
    principal = str(mandate.get("principal_id") or "").strip()
    if not principal:
        raise OperationRefused("missing verified principal_id")
    allowed, reason = nexus_collaboration.may(mandate, capability)
    if not allowed:
        raise OperationRefused(reason or f"missing capability {capability}")
    return principal


def _evidence_list(mandate: dict[str, Any] | None, params: dict[str, Any]) -> Any:
    """The caller's OWN submitted evidence, optionally for one correlation id."""
    principal = _require(mandate, CAP_EVIDENCE_READ)
    correlation = str(params.get("correlation_id") or "").strip()
    rows = [
        record for record in nexus_inbox.list_for(principal, message_type="evidence")
        if not correlation or record.get("correlation_id") == correlation
    ]
    rows.sort(key=lambda r: float(r.get("created_at") or 0), reverse=True)
    if not rows:
        scope = f" with correlation_id {correlation!r}" if correlation else ""
        return {"status": "ok", "found": False, "count": 0, "evidence": [],
                "reason": f"no evidence submitted by this principal{scope}"}
    items = [{
        "message_id": r.get("message_id"), "summary": r.get("summary"),
        "correlation_id": r.get("correlation_id"), "evidence_refs": r.get("evidence_refs", []),
        "created_at": r.get("created_at"), "processing_status": r.get("processing_status"),
    } for r in rows[:100]]
    return {"status": "ok", "found": True, "count": len(items), "evidence": items}


def _evidence_submit(mandate: dict[str, Any] | None, params: dict[str, Any]) -> Any:
    """Submit evidence as external data via the inbox (which re-checks its own gate)."""
    _require(mandate, CAP_EVIDENCE_SUBMIT)
    refs = params.get("evidence_refs")
    return nexus_inbox.post_to_jarvis(
        mandate, message_type="evidence", summary=params.get("summary"),
        body=params.get("body") or "", priority=params.get("priority") or "normal",
        thread_id=params.get("thread_id") or "", task_id=params.get("task_id") or "",
        run_id=params.get("run_id") or "", evidence_refs=refs if refs is None or isinstance(refs, list) else [None],
        idempotency_key=params.get("idempotency_key") or "",
        correlation_id=params.get("correlation_id") or "")


def _proposal_submit(mandate: dict[str, Any] | None, params: dict[str, Any]) -> Any:
    """File a proposal. No operational effect; hand-over needs owner approval."""
    _require(mandate, CAP_PROPOSAL_SUBMIT)
    return nexus_collaboration.submit_proposal(
        mandate, title=params.get("title"), prompt=params.get("prompt"),
        rationale=params.get("rationale") or "", kind=params.get("kind") or "read_only_task",
        room_id=params.get("room_id") or "")


def _build_operations() -> dict[str, Operation]:
    """Contracts copied verbatim from `nexus_operations._declared_operations`.

    Only the three operations a service can truly carry are built; the review
    trio stays declared there (see module docstring).
    """
    ops = [
        Operation(
            id="evidence.list", version="1", domain="evidence",
            summary="Existing evidence for a claim or correlation id",
            capability=CAP_EVIDENCE_READ, mutation=False, approval="none",
            object_boundary="evidence you may see",
            service="nexus_ops_evidence_review._evidence_list", evidence="evidence rows",
            input_schema={"type": "object", "properties": {"correlation_id": {"type": "string"}}},
            limits={"max_rows": 100},
            status="implemented", load=_evidence_list),
        Operation(
            id="evidence.submit", version="1", domain="evidence",
            summary="Submit new evidence as external data",
            capability=CAP_EVIDENCE_SUBMIT, mutation=True, approval="none",
            object_boundary="writes to the inbox store only",
            service="nexus_inbox.post_to_jarvis", evidence="stored row + lineage",
            input_schema={"type": "object", "properties": {
                "summary": {"type": "string"}, "idempotency_key": {"type": "string"}}},
            status="implemented", load=_evidence_submit),
        Operation(
            id="proposal.submit", version="1", domain="proposal",
            summary="Submit a version-bound proposal",
            capability=CAP_PROPOSAL_SUBMIT, mutation=True, approval="owner",
            object_boundary="writes the proposal store; hand-over needs owner approval",
            service="nexus_ops_evidence_review._proposal_submit", evidence="proposal record",
            # 3/12-2026 (målt af external:claude gennem nexus_discover, bekræftet her):
            # kontrakten erklærede et TOMT skema — `{"properties": {}, "additionalProperties":
            # false}` — mens handleren læste fire felter. Den der byggede kaldet efter
            # kontrakten fik altså afvist et kald som handleren kunne have båret, og den
            # eneste vej der virkede var værktøjet `nexus_proposal_submit`, som discovery
            # ikke pegede på. Skemaet beskriver nu præcis de felter `_proposal_submit`
            # sender videre, og testen `test_proposal_submit_schema_declares_the_fields_
            # the_handler_reads` binder de to sider sammen, så de ikke kan drive fra
            # hinanden igen. `approval="owner"` er UÆNDRET: at udvide skemaet gør kaldet
            # beskriveligt, ikke tilladt — overdragelsen kræver stadig ejerens ja.
            input_schema={"type": "object", "properties": {
                "title": {"type": "string"}, "prompt": {"type": "string"},
                "rationale": {"type": "string"}, "kind": {"type": "string"},
                "room_id": {"type": "string"}},
                "required": ["title", "prompt"], "additionalProperties": False},
            status="implemented", load=_proposal_submit),
    ]
    return {op.id: op for op in ops}


OPERATIONS: dict[str, Operation] = _build_operations()
