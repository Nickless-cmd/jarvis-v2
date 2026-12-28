"""Tests for exec-operationerne (fase 2) — sandkassede kommandoer på Nexus.

Dækker: operationerne er i det lukkede register, capability-gaten stemmer 1:1,
og gatewayen klassificerer skrive-operationerne som worktree-write (ikke read).
"""
from __future__ import annotations

from core.services import mcp_capabilities as caps
from core.services import nexus_operations as registry
from core.services import nexus_ops_exec
from core.services import nexus_worker_gateway as gateway


def test_exec_run_er_i_registeret():
    op = registry.OPERATIONS.get("exec.run")
    assert op is not None
    assert op.capability == "nexus.exec.run"
    assert op.mutation is True
    assert op.status == "implemented"


def test_exec_patch_proposal_er_i_registeret():
    op = registry.OPERATIONS.get("exec.patch_proposal")
    assert op is not None
    assert op.capability == "nexus.exec.patch_proposal"
    assert op.mutation is True
    assert op.status == "implemented"


def test_exec_patch_read_er_i_registeret():
    op = registry.OPERATIONS.get("exec.patch_read")
    assert op is not None
    assert op.capability == "nexus.exec.read"
    assert op.mutation is False
    assert op.status == "implemented"


def test_capability_gate_stemmer_med_registeret():
    assert caps.required_for_operation("exec.run") == ("nexus.exec.run", True)
    assert caps.required_for_operation("exec.patch_proposal") == ("nexus.exec.patch_proposal", True)
    assert caps.required_for_operation("exec.patch_read") == ("nexus.exec.read", False)


def test_gateway_klassificerer_exec_som_worktree_write():
    assert "exec.run" in gateway.WORKER_OPERATIONS
    assert gateway._side_effect_for("exec.run") == "worktree-write"
    assert gateway._side_effect_for("exec.patch_proposal") == "worktree-write"
    assert gateway._side_effect_for("exec.patch_read") == "read"


def test_ukendt_operation_faar_ikke_hoejere_side_effect():
    assert gateway._side_effect_for("inspect.read") == "read"
    assert gateway._side_effect_for("noget.nyt") == "read"


def test_operations_modulet_har_exec_operationerne():
    assert set(nexus_ops_exec.OPERATIONS) == {
        "exec.run", "exec.patch_proposal", "exec.patch_read",
    }
