"""Registret og gaten er enige om pool-operationerne, og pool-kapabiliteterne er ikke husrolle-kapabiliteter."""
from __future__ import annotations

from core.services import mcp_capabilities as gate
from core.services import nexus_operations as ops
from core.services.nexus_collaboration import EXTERNAL_CAPABILITIES, FORBIDDEN_FOR_EXTERNAL, resolve_external
from core.services.nexus_ops_agent_pool import OPERATIONS

READS = {"pool.roles", "pool.capacity", "pool.runs", "pool.run", "pool.lineage", "pool.ref"}
WRITES = {"pool.delegate", "pool.cancel"}


def test_registret_og_gaten_er_bundet():
    assert set(OPERATIONS) == READS | WRITES
    for op_id, op in OPERATIONS.items():
        assert gate.OPERATION_CAPABILITIES[op_id] == (op.capability, op.mutation), op_id
        assert op.load is not None and op_id in ops.OPERATIONS


def test_laese_og_skrive_har_hver_sin_kapabilitet():
    assert {OPERATIONS[i].capability for i in READS} == {"nexus.pool.read"}
    assert {OPERATIONS[i].capability for i in WRITES} == {"nexus.pool.delegate"}
    assert all(not OPERATIONS[i].mutation for i in READS) and all(OPERATIONS[i].mutation for i in WRITES)


def test_ingen_operation_kraever_ejergodkendelse_eller_er_husrolle_kapabilitet():
    assert all(op.approval == "none" for op in OPERATIONS.values())
    for cap in ("nexus.pool.read", "nexus.pool.delegate"):
        assert cap in EXTERNAL_CAPABILITIES and cap not in FORBIDDEN_FOR_EXTERNAL
        assert not any(gate.allowed(r, cap) for r in ("member", "guest")), cap   # ejeren har `*`; husets øvrige roller må ikke have dem


def test_begge_eksterne_principaler_faar_samme_loft_og_ingen_runtime_myndighed():
    a, b = resolve_external("external:chatgpt"), resolve_external("external:claude")
    assert a["agent_pool"] == b["agent_pool"] == {"delegation": "read-only", "max_side_effect": "read"}
    for m in (a, b):                                    # puljen ændrer ikke den eksisterende runtime-myndighed
        assert (m["max_side_effect"], m["runtime_authority"], m["delegation"]) == ("none", "none", "none")
