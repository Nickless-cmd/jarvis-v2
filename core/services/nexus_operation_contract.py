"""The Nexus operation contract — one type, no registry.

WHY THIS FILE EXISTS
`Operation` used to live in `nexus_operations.py`. The domain modules
(`nexus_ops_repo`, `nexus_ops_inbox`) need the type to declare their own
contracts, and the registry needs to import those modules to lift the
operations into the one authoritative table. That made the dependency
circular: the registry imported a domain module that imported the registry.

The type now lives here, below both. The registry imports the domain modules;
the domain modules import this. One direction only.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class Operation:
    """One explicitly allowlisted operation behind the Nexus gateway."""

    id: str
    version: str
    domain: str
    summary: str
    capability: str
    mutation: bool
    approval: str  # "none" | "owner"
    object_boundary: str
    service: str
    evidence: str
    input_schema: dict[str, Any] = field(default_factory=dict)
    output_schema: dict[str, Any] = field(default_factory=dict)
    limits: dict[str, Any] = field(default_factory=dict)
    status: str = "declared"
    # ``(mandate, params) -> Any``. None means declared-but-not-built; the
    # gateway answers NOT_IMPLEMENTED rather than pretending.
    load: Callable[[dict[str, Any] | None, dict[str, Any]], Any] | None = None

    principal_scope: str = "any"

    def applies_to(self, principal_id: str | None) -> bool:
        """Known principal boundary for discovery; service authorization still applies."""
        if principal_id is None or self.principal_scope == "any":
            return True
        if self.principal_scope == "external":
            from core.runtime.db_agent_capacity import is_external_owner
            return is_external_owner(principal_id)
        return False

    def public(self) -> dict[str, Any]:
        """The contract as an external principal may see it — never the handler."""
        return {
            "id": self.id,
            "version": self.version,
            "domain": self.domain,
            "summary": self.summary,
            "capability": self.capability,
            "mutation": self.mutation,
            "approval": self.approval,
            "object_boundary": self.object_boundary,
            "principal_scope": self.principal_scope,
            "service": self.service,
            "evidence": self.evidence,
            "input_schema": self.input_schema,
            "output_schema": self.output_schema,
            "limits": self.limits,
            "status": self.status,
        }


_EMPTY_INPUT: dict[str, Any] = {"type": "object", "properties": {}, "additionalProperties": False}
