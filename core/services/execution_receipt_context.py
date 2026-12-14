"""Runtime-owned binding carried from execution-ledger to ``tool.completed``.

The model never supplies these values.  Production execution paths derive them
from the admitted ledger operation, then stamp the concrete tool arguments only
after authorization.  ``tool_call_telemetry`` lifts the values into the durable
event payload; `_runtime_*` keys remain excluded from logical operation hashes.
"""
from __future__ import annotations

from typing import Any, Mapping


def stamp_receipt_context(
    arguments: Mapping[str, Any] | None,
    *,
    call_id: str,
    operation_key: str,
    owner: str,
    workspace: str,
    execution_target: str,
    mandate: str,
    run_id: str,
    round_key: str,
) -> dict[str, Any]:
    """Return a copy carrying the exact authorized execution binding."""
    stamped = dict(arguments or {})
    stamped.update({
        "_runtime_tool_use_id": str(call_id or ""),
        "_runtime_operation_key": str(operation_key or ""),
        "_runtime_owner": str(owner or ""),
        "_runtime_workspace": str(workspace or ""),
        "_runtime_execution_target": str(execution_target or ""),
        "_runtime_mandate": str(mandate or ""),
        "_runtime_turn_id": str(run_id or ""),
        "_runtime_round_key": str(round_key or ""),
    })
    return stamped
