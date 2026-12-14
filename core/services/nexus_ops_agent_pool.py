"""External Agent Pool fase 1 as Nexus operations — a door, not a second engine.

Eight operations in the closed registry; no new top-level MCP tool. Reads go
through ``nexus_read`` (``nexus.pool.read``), delegation and cancellation
through ``nexus_act`` (``nexus.pool.delegate``). The authoritative service is
``external_agent_pool``; the engine it drives is ``dispatch_agent``.
"""
from __future__ import annotations

from core.services import external_agent_pool as pool
from core.services.nexus_operation_contract import Operation

_RUN = {"type": "object", "required": ["run"], "properties": {"run": {"type": "string"}}}
_BOUNDARY_OWN = "only runs bound to the calling principal; another principal's run answers not_found"

OPERATIONS: dict[str, Operation] = {
    "pool.roles": Operation(
        id="pool.roles", version="1", domain="pool", principal_scope="external",
        summary="Agent roles you may delegate to, and whether there is room now",
        capability="nexus.pool.read", mutation=False, approval="none",
        object_boundary="the role catalogue; `delegable` is computed against YOUR ceiling",
        service="external_agent_pool.roles", status="tested", load=pool.roles,
        evidence="role list with ceiling verdict per role"),
    "pool.capacity": Operation(
        id="pool.capacity", version="1", domain="pool", principal_scope="external",
        summary="Free/busy slots, house budget state and your own budget",
        capability="nexus.pool.read", mutation=False, approval="none",
        object_boundary="aggregate counts only; no other principal's runs",
        service="external_agent_pool.capacity", status="tested", load=pool.capacity,
        evidence="slot counters from the engine's own tables"),
    "pool.runs": Operation(
        id="pool.runs", version="1", domain="pool", principal_scope="external",
        summary="Your own delegated runs",
        capability="nexus.pool.read", mutation=False, approval="none",
        object_boundary=_BOUNDARY_OWN, service="external_agent_pool.list_runs",
        input_schema={"type": "object", "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 200}}},
        limits={"max_rows": 200}, status="tested", load=pool.list_runs,
        evidence="delegation rows"),
    "pool.run": Operation(
        id="pool.run", version="1", domain="pool", principal_scope="external",
        summary="Follow one of your runs and fetch its result when terminal",
        capability="nexus.pool.read", mutation=False, approval="none",
        object_boundary=_BOUNDARY_OWN, service="external_agent_pool.get_run",
        input_schema=_RUN, status="tested", load=pool.get_run,
        evidence="persisted result text, frozen at the terminal state"),
    "pool.lineage": Operation(
        id="pool.lineage", version="1", domain="pool", principal_scope="external",
        summary="principal → agent → mandate → model → tool calls → result → evidence → resources",
        capability="nexus.pool.read", mutation=False, approval="none",
        object_boundary=_BOUNDARY_OWN + "; tool-call arguments are never exposed",
        service="external_agent_pool.get_lineage", input_schema=_RUN,
        status="tested", load=pool.get_lineage, evidence="append-only lineage rows"),
    "pool.ref": Operation(
        id="pool.ref", version="1", domain="pool", principal_scope="external",
        summary="Resolve a `pool-run:<id>` reference quoted in a comment, review or message",
        capability="nexus.pool.read", mutation=False, approval="none",
        object_boundary=_BOUNDARY_OWN, service="external_agent_pool.resolve_ref",
        input_schema={"type": "object", "required": ["ref"], "properties": {"ref": {"type": "string"}}},
        status="tested", load=pool.resolve_ref, evidence="same as pool.run"),
    "pool.delegate": Operation(
        id="pool.delegate", version="1", domain="pool", principal_scope="external",
        summary="Delegate one bounded read-only task to a house agent, bound to your principal id",
        capability="nexus.pool.delegate", mutation=True, approval="none",
        object_boundary=("agent mandate is capped by YOUR ceiling and by phase 1 (read only, no tools "
                         "beyond the pool set, no onward delegation, no production mutation)"),
        service="external_agent_pool.delegate",
        input_schema={"type": "object", "required": ["role", "goal"], "properties": {
            "role": {"type": "string", "enum": sorted(pool.ROLE_SIDE_EFFECT)},
            "goal": {"type": "string", "maxLength": pool.MAX_GOAL_LEN},
            "budget_tokens": {"type": "integer", "minimum": 1, "maximum": pool.MAX_BUDGET_TOKENS},
            "side_effect": {"type": "string"}, "model": {"type": "string"},
            "idempotency_key": {"type": "string"}}},
        limits={"max_active_per_principal": pool.MAX_ACTIVE_PER_PRINCIPAL,
                "daily_tokens": pool.DAILY_TOKENS_PER_PRINCIPAL},
        status="tested", load=pool.delegate,
        evidence="delegation row plus principal/agent/mandate/model lineage"),
    "pool.cancel": Operation(
        id="pool.cancel", version="1", domain="pool", principal_scope="external",
        summary="Request a stop of one of YOUR OWN runs",
        capability="nexus.pool.delegate", mutation=True, approval="none",
        object_boundary=_BOUNDARY_OWN, service="external_agent_pool.cancel",
        input_schema=_RUN, status="tested", load=pool.cancel,
        evidence="status `cancel_requested` — a stop request, not a promise"),
}
