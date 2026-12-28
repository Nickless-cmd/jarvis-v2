"""Tests for exec-operationen (fase 2) — sandkassede kommandoer på Nexus.

Dækker: operationen er i det lukkede register, capability-gaten stemmer 1:1,
og gatewayen klassificerer exec.run som worktree-write (ikke read).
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


def test_capability_gate_stemmer_med_registeret():
    assert caps.required_for_operation("exec.run") == ("nexus.exec.run", True)


def test_gateway_klassificerer_exec_som_worktree_write():
    assert "exec.run" in gateway.WORKER_OPERATIONS
    assert gateway._side_effect_for("exec.run") == "worktree-write"


def test_ukendt_operation_faar_ikke_hoejere_side_effect():
    assert gateway._side_effect_for("inspect.read") == "read"
    assert gateway._side_effect_for("noget.nyt") == "read"


def test_operations_modulet_har_exec_run():
    assert set(nexus_ops_exec.OPERATIONS) == {"exec.run"}

