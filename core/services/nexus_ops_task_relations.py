"""`task.relations` for Nexus — parent and children of one side task.

WHY THIS FILE EXISTS
`task.relations` stayed `declared` because `side_tasks` (the JSON store
``state/side_tasks.json``, via `state_store`) had no parent/child field; a
handler would have fabricated empty relations. `side_tasks` now persists a real
``parent_id`` on the side-task record (no parallel store). Children are DERIVED:
a child is any task whose ``parent_id`` is this task. Old records without
``parent_id`` simply have no parent.

PRINCIPAL ISOLATION
The principal comes from the verified mandate. The requested task must be
authorised for it (owner, or the handed-over proposal's filer); a foreign or
unknown id both answer ``not_found``. Related tasks the principal may not see
are omitted, and their existence is not revealed (only ``hidden_children`` is
never reported either).
"""

from __future__ import annotations

from typing import Any

from core.services import nexus_collaboration, side_tasks
from core.services.nexus_operation_contract import Operation

CAP_TASK_READ = "nexus.task.read"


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


def _task_relations(mandate: dict[str, Any] | None, params: dict[str, Any]) -> Any:
    """Parent + children of one side task the principal is authorised for.

    Refusals are RETURNED as a ``{"status": "error", "code": ...}`` dict, the
    same shape every other handler in this house uses. Raising here made the
    handler correct through the dispatcher and wrong when called directly —
    measured 3/12-2026 by ``test_principal_without_required_capability_is_refused``.
    """
    try:
        return _task_relations_checked(mandate, params)
    except OperationRefused as exc:  # a refusal IS the answer: it is turned into the contract's error dict below, not swallowed
        return {"status": "error", "code": exc.code, "error": str(exc)}


def _task_relations_checked(mandate: dict[str, Any] | None,
                            params: dict[str, Any]) -> Any:
    principal = _require(mandate, CAP_TASK_READ)
    sid = str((params or {}).get("side_task_id") or "").strip()
    if not sid:
        raise OperationRefused("side_task_id is required", code="INVALID_PARAMS")
    # Lazy: nexus_ops_inbox lifts this module's OPERATIONS into its own table.
    from core.services import nexus_ops_inbox as inbox

    result = side_tasks.relations(sid)
    if result.get("status") != "ok":
        raise OperationRefused("no such task", code="not_found")
    record = side_tasks.get(sid) or {}
    own = inbox._own_proposals_by_task(principal)
    if not inbox._is_authorised_task(record, principal, own):
        raise OperationRefused("no such task", code="not_found")

    def visible(ref: dict[str, Any] | None) -> dict[str, Any] | None:
        if not ref:
            return None
        full = side_tasks.get(ref["side_task_id"]) or {}
        if not inbox._is_authorised_task(full, principal, own):
            return None
        return {k: ref[k] for k in ("side_task_id", "title", "status")}

    parent = visible(result.get("parent"))
    children = [c for c in (visible(r) for r in result["children"]) if c]
    return {"status": "ok", "side_task_id": sid,
            "parent_id": parent["side_task_id"] if parent else "",
            "parent": parent, "children": children, "child_count": len(children)}


def _build_operations() -> dict[str, Operation]:
    op = Operation(
        id="task.relations", version="1", domain="task",
        summary="Parent and children of a side task (derived from parent_id)",
        capability=CAP_TASK_READ, mutation=False, approval="none",
        object_boundary="tasks authorised for this principal",
        service="nexus_ops_task_relations._task_relations", evidence="relation rows",
        input_schema={"type": "object", "required": ["side_task_id"],
                      "properties": {"side_task_id": {"type": "string"}},
                      "additionalProperties": False},
        limits={},
        status="implemented", load=_task_relations)
    return {op.id: op}


OPERATIONS: dict[str, Operation] = _build_operations()
