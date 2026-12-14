"""Unit tests for core.services.nexus_ops_shared_workspace."""
from __future__ import annotations

from core.services import mcp_capabilities as gate
from core.services import nexus_operations as ops
from core.services import nexus_ops_shared_workspace as shared_ops


def test_all_shared_operations_registered_and_capability_bound():
    assert len(shared_ops.OPERATIONS) == 20
    for op_id, op in shared_ops.OPERATIONS.items():
        assert op_id in ops.OPERATIONS
        assert op.domain == "shared_workspace"
        cap, mut = gate.required_for_operation(op_id)
        assert cap == op.capability
        assert bool(mut) == bool(op.mutation)
        assert callable(op.load)
