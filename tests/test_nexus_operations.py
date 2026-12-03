"""The operation registry and the capability gate must not be able to diverge.

WHY THESE TESTS EXIST
The contract (§2.1) puts authorisation in `mcp_capabilities` and the operation
CONTRACT in `nexus_operations`. Two files means two chances to forget one of
them — the same failure shape that made a deleted external identity keep its
access on 2/12. The first test below binds the two sets exactly: add an
operation without a gate entry and the suite fails, add a gate entry without an
operation and it fails. That is the only mechanism that keeps one of them from
silently becoming the weaker gate.

The rest are the negative cross-calls §3 requires: a principal holding the
gateway must still be refused the operations it does not hold, and a read must
never be reachable through `act` or the other way round.
"""
from __future__ import annotations

import pytest

from core.services import mcp_capabilities as gate
from core.services import nexus_operations as ops


# ── the binding: one operation, one gate entry ───────────────────────────
def test_hver_operation_har_praecis_en_gate_post():
    """Exact set equality in both directions — the whole point of §2.1."""
    operations = set(ops.OPERATIONS)
    declared = set(gate.OPERATION_CAPABILITIES)
    assert operations == declared, (
        f"operation uden gate-post: {sorted(operations - declared)} · "
        f"gate-post uden operation: {sorted(declared - operations)}"
    )


def test_kapabilitet_og_mutation_stemmer_mellem_de_to_filer():
    """The registry's contract and the gate's decision must say the same thing."""
    mismatches = []
    for op_id, op in ops.OPERATIONS.items():
        capability, mutation = gate.required_for_operation(op_id)
        if capability != op.capability:
            mismatches.append(f"{op_id}: registry={op.capability} gate={capability}")
        if bool(mutation) != bool(op.mutation):
            mismatches.append(f"{op_id}: registry.mutation={op.mutation} gate.mutation={mutation}")
    assert not mismatches, mismatches


def test_ingen_operation_deler_kapabilitet_med_en_husstandsrolle():
    """Målt 3/12-2026: `events.read` var allerede givet til member/partner.

    A namespaced or Nexus-specific capability is the only safe kind here. If a
    house role holds the same string, that role can reach the operation through
    `nexus_read` without anyone intending it.
    """
    house = set()
    for role, caps in gate.ROLE_CAPABILITIES.items():
        if role == "owner":
            continue
        house |= set(caps)
    leaked = sorted({op.capability for op in ops.OPERATIONS.values()} & house)
    assert not leaked, f"operation-kapabiliteter som husets roller allerede har: {leaked}"


# ── fail-closed dispatch ─────────────────────────────────────────────────
def _owner():
    return {"principal_id": "test-owner", "capabilities": ["*"]}, "owner", "test-owner"


def test_ukendt_operation_afvises():
    mandate, role, uid = _owner()
    out = ops.read(mandate, role, uid, "does.not.exist")
    assert out["status"] == "error" and out["code"] == "UNKNOWN_OPERATION"


def test_tomt_operation_id_afvises():
    mandate, role, uid = _owner()
    out = ops.read(mandate, role, uid, "")
    assert out["status"] == "error" and out["code"] == "UNKNOWN_OPERATION"


def test_læseoperation_kan_ikke_nås_gennem_act():
    mandate, role, uid = _owner()
    out = ops.act(mandate, role, uid, "central.cost")
    assert out["status"] == "error" and out["code"] == "WRONG_GATE"


def test_skriveoperation_kan_ikke_nås_gennem_read():
    mandate, role, uid = _owner()
    out = ops.read(mandate, role, uid, "inbox.ack")
    assert out["status"] == "error" and out["code"] == "WRONG_GATE"


def test_ejer_godkendelse_afvises_altid_gennem_gatewayen():
    """An external principal can never approve its own work (§5, §3)."""
    mandate, role, uid = _owner()
    out = ops.act(mandate, role, uid, "proposal.submit")
    assert out["status"] == "error" and out["code"] == "OWNER_APPROVAL_REQUIRED"


def test_deklareret_men_ikke_bygget_svarer_not_implemented():
    """`declared` with no handler must say so — never a fabricated success.

    `repo.read` was the example until 3/12-2026, when the repository domain got
    its handler. `artifact.list` is still declared on purpose: the Central
    gateway has no assignment-scoped artifact projection, so there is no
    authoritative service to call. It must stay unreachable, not pretend.
    """
    mandate, role, uid = _owner()
    out = ops.read(mandate, role, uid, "artifact.list")
    assert out["status"] == "error" and out["code"] == "NOT_IMPLEMENTED"


# ── negative cross-calls: capability ≠ operation access (§3) ─────────────
def test_principal_med_gateway_men_uden_operation_afvises():
    """Holding `nexus.read` is not holding `nexus.repo.read`."""
    mandate = {"principal_id": "ext-a", "capabilities": ["nexus.read"]}
    ok, reason = gate.authorize_operation("owner", "repo.read", "test-owner")
    assert ok, reason
    # The gate says yes to the ROLE; the registry still refuses because the
    # caller passed a mandate that does not carry the operation capability.
    out = ops.read(mandate, "owner", "test-owner", "repo.read")
    assert out["status"] in ("error",)
    assert out["code"] in ("DENIED", "NOT_IMPLEMENTED")


def test_gæst_uden_gateway_kapabilitet_afvises_på_operationen():
    ok, reason = gate.authorize_operation("guest", "central.cost", "some-guest")
    assert not ok, reason
    assert "nexus.central.read" in reason


def test_ukendt_operation_i_gaten_er_død():
    ok, reason = gate.authorize_operation("owner", "not.declared", "test-owner")
    assert not ok and "ukendt operation" in reason


# ── discovery: selective, never authorising (§4) ─────────────────────────
def test_discovery_viser_kun_det_principalen_har():
    caps = frozenset({"nexus.central.read"})
    out = ops.domains(caps)
    assert out["status"] == "ok"
    domains = {d["domain"] for d in out["domains"]}
    assert domains == {"central"}, domains


def test_discovery_afviser_ukendt_operation_for_principalen():
    caps = frozenset({"nexus.central.read"})
    out = ops.describe("repo.read", caps)
    assert out["status"] == "error" and out["code"] == "UNKNOWN_OPERATION"


def test_discovery_med_tom_query_afvises():
    out = ops.search("   ", frozenset({"nexus.central.read"}))
    assert out["status"] == "error" and out["code"] == "INVALID_QUERY"


def test_søgning_filtrerer_på_kapabilitet():
    narrow = ops.search("central", frozenset({"nexus.central.read"}))
    assert all(r["id"].startswith("central.") for r in narrow["results"])
    wide = ops.search("central", frozenset({"*"}))
    assert len(wide["results"]) >= len(narrow["results"])


# ── the registry itself ──────────────────────────────────────────────────
def test_der_findes_ingen_dynamisk_import_i_registryet():
    """§3 forbids dynamic import / generic dispatch. The table must be literal."""
    import inspect

    source = inspect.getsource(ops)
    assert "importlib" not in source, "registry importerer dynamisk — det er den generiske dispatch §3 forbyder"
    assert "__import__" not in source
    assert "eval(" not in source and "exec(" not in source


def test_alle_operationer_har_stabil_identitet_og_version():
    for op_id, op in ops.OPERATIONS.items():
        assert op.id == op_id
        assert op.version and op.version.isdigit()
        assert op.domain and op.summary and op.service and op.evidence
        assert op.status in ops.STATUS_LEVELS, f"{op_id}: ukendt status {op.status}"
        assert op.approval in ("none", "owner"), f"{op_id}: ukendt approval {op.approval}"


def test_implementeret_status_kræver_en_handler():
    """A declared-as-built operation without a handler is a lie in the mapping."""
    broken = [
        op_id for op_id, op in ops.OPERATIONS.items()
        if op.status in ("implemented", "tested", "observed") and op.load is None
    ]
    assert not broken, f"status siger bygget, men load er None: {broken}"


def test_de_implementerede_operationer_har_en_autoritativ_service():
    for op in ops.OPERATIONS.values():
        if op.load is None:
            continue
        assert "." in op.service, f"{op.id}: service skal navngive modul.funktion"
