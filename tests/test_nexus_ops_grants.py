"""Registry binding & negative tests for ``core.services.nexus_ops_grants``."""
from __future__ import annotations

from core.services import mcp_capabilities as gate
from core.services import nexus_collaboration as nx
from core.services import nexus_operations as ops
from core.services import nexus_ops_grants as grant_ops


def test_grant_operations_match_gate_and_external_capability_catalog():
    assert set(grant_ops.OPERATIONS) == {
        "grant.list",
        "grant.read",
        "grant.verify",
        "grant.delegate",
        "grant.revoke",
    }
    for op_id, op in grant_ops.OPERATIONS.items():
        assert op_id in ops.OPERATIONS
        assert gate.OPERATION_CAPABILITIES[op_id] == (op.capability, op.mutation)
        assert op.capability in nx.EXTERNAL_CAPABILITIES
        assert op.capability not in nx.FORBIDDEN_FOR_EXTERNAL


def test_grant_operations_refuse_caller_without_capability():
    mandate = {"principal_id": "external:claude", "state": "active", "capabilities": ["nexus.repo.read"]}
    out = ops.act(mandate, "external_peer", "external:claude", "grant.delegate", {})
    assert out["status"] == "error" and out["code"] == "DENIED"
