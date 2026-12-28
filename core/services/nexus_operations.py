"""The authoritative Nexus operation registry.

WHY THIS FILE EXISTS
The consolidated contract (§2) requires one server-side registry where every
operation declares identity, version, schema, capability, object boundary,
side-effect class, approval requirement, resource limits, authoritative
service, evidence contract and status. Without it, ``nexus_read`` would become
the generic dispatch §3 forbids.

WHAT IS **NOT** HERE
Authorisation. It lives in ``mcp_capabilities.OPERATION_CAPABILITIES`` — the
same file and the same ``allowed()`` that judges the house tools, because two
authorisation registries means two places to forget a revocation. This module
carries the CONTRACT (schema, service, handler); the gate carries the DECISION.
``tests/test_nexus_operations.py`` binds them: an operation without a gate
entry, or a gate entry without an operation, fails the test.

WHY A CLOSED DICT AND NOT DYNAMIC IMPORT
``OPERATIONS`` is written in source. ``read()`` looks up the exact key and
refuses unknown ones fail-closed. No path, module name, URL, function name or
arbitrary argument ever comes from the caller — the same shape as
``nexus_central_gateway.AREAS``.

THE FOUR STATUS LEVELS (§7)
``declared``     — in the registry with a contract, no handler yet.
``implemented``  — code exists and is called.
``tested``       — a test has seen it behave.
``observed``     — the actual runtime branch has been seen running.

An operation with ``status="declared"`` and ``load is None`` answers
``NOT_IMPLEMENTED``. It is registered anyway, on purpose: the full functional
scope from the mapping stays visible from day one, and filling it in is a
matter of setting ``load`` and moving the status — not of inventing a new MCP
tool. That is what §7's traceable mapping is for.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Callable

from core.services import mcp_capabilities as gate

from core.services.nexus_operation_contract import Operation, _EMPTY_INPUT

logger = logging.getLogger(__name__)

STATUS_LEVELS = ("declared", "implemented", "tested", "observed")


def _central_operations() -> dict[str, Operation]:
    """One operation per named Central area, built from the gateway's own catalog.

    The area names are NOT duplicated here: ``nexus_central_gateway.AREAS`` is the
    closed source of truth for which areas exist, and it is itself the service.
    Adding an area there makes it discoverable here without touching this file.
    """
    from core.services import nexus_central_gateway as cg

    return {
        f"central.{name}": Operation(
            id=f"central.{name}",
            version="1",
            domain="central",
            summary=area.description,
            capability=cg.READ_CAPABILITY,
            mutation=False,
            approval="none",
            object_boundary="one named Central projection; sensitive fields removed server-side",
            service=f"nexus_central_gateway.AREAS[{name!r}]",
            evidence="nexus.central_denied audit event on every refusal",
            output_schema={"type": "object", "description": "reduced projection"},
            limits={"max_depth": 12, "max_items": 200, "max_string": 2000},
            status="tested",
            load=(lambda mandate, params, _name=name: cg.read(mandate, _name)),
        )
        for name, area in cg.AREAS.items()
    }


def _implemented_operations() -> dict[str, Operation]:
    """Operations whose authoritative service already exists today."""

    def _inbox_status(mandate: dict[str, Any] | None, params: dict[str, Any]) -> Any:
        from core.services import nexus_inbox as nxi

        return nxi.status(mandate, str(params.get("message_id") or ""))

    def _proposals(mandate: dict[str, Any] | None, params: dict[str, Any]) -> Any:
        from core.services import nexus_collaboration as nx

        return nx.list_proposals(mandate)

    def _proposal_read(mandate: dict[str, Any] | None, params: dict[str, Any]) -> Any:
        from core.services import nexus_collaboration as nx

        return nx.read_proposal(mandate, str(params.get("proposal_id") or ""))

    def _observability(mandate: dict[str, Any] | None, params: dict[str, Any]) -> Any:
        from core.services import nexus_observability as obs

        return obs.snapshot(
            correlation_id=str(params.get("correlation_id") or ""),
            principal_id=str(params.get("principal_id") or ""),
            limit=int(params.get("limit") or 20),
        )

    return {
        "inbox.status": Operation(
            id="inbox.status", version="1", domain="inbox",
            summary="Status of one message YOU sent, by its message id",
            capability="collaboration.read", mutation=False, approval="none",
            object_boundary="only messages posted by the calling principal",
            service="nexus_inbox.status",
            evidence="message row plus per-stage trace",
            input_schema={"type": "object", "required": ["message_id"],
                          "properties": {"message_id": {"type": "string"}}},
            status="tested", load=_inbox_status,
        ),
        "proposal.list": Operation(
            id="proposal.list", version="1", domain="proposal",
            summary="Your own proposals and their lifecycle state",
            capability="collaboration.read", mutation=False, approval="none",
            object_boundary="own proposals only",
            service="nexus_collaboration.list_proposals",
            evidence="proposal records with status",
            status="implemented", load=_proposals,
        ),
        "proposal.read": Operation(
            id="proposal.read", version="1", domain="proposal",
            summary="One of your own proposals, with mandate and review state",
            capability="collaboration.read", mutation=False, approval="none",
            object_boundary="own proposals only",
            service="nexus_collaboration.read_proposal",
            evidence="proposal record",
            input_schema={"type": "object", "required": ["proposal_id"],
                          "properties": {"proposal_id": {"type": "string"}}},
            status="implemented", load=_proposal_read,
        ),
        "observability.trace": Operation(
            id="observability.trace", version="1", domain="observability",
            summary="Stage-by-stage trace of produced/queued/delivered/woken/handled",
            capability="nexus.observability.read", mutation=False, approval="none",
            object_boundary="event and inbox metadata, no payloads or callback paths",
            service="nexus_observability.snapshot",
            evidence="per-attempt outbox log; woken is never inferred from HTTP 200",
            input_schema={"type": "object", "properties": {
                "correlation_id": {"type": "string"}, "principal_id": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100}}},
            limits={"max_rows": 100},
            status="tested", load=_observability,
        ),
    }


def _declared(operation_id: str, domain: str, summary: str, capability: str, *,
              mutation: bool = False, approval: str = "none",
              boundary: str, service: str, evidence: str,
              params: dict[str, Any] | None = None) -> Operation:
    """A registered-but-not-yet-built operation. The functional scope stays visible."""
    return Operation(
        id=operation_id, version="1", domain=domain, summary=summary,
        capability=capability, mutation=mutation, approval=approval,
        object_boundary=boundary, service=service, evidence=evidence,
        input_schema=({"type": "object", "properties": params} if params else dict(_EMPTY_INPUT)),
        status="declared",
    )


def _declared_operations() -> dict[str, Operation]:
    """The rest of the agreed functional scope, declared with contracts.

    These are NOT reachable: ``load is None`` makes the gateway answer
    NOT_IMPLEMENTED. They exist so the mapping in §7 is complete from the start
    and so an agent filling one in sets ``load`` + status instead of adding a
    twenty-first MCP tool.
    """
    ops = [
        # ── inbox / threads / tasks ───────────────────────────────────────
        # These live in `nexus_ops_inbox` (see `_inbox_operations`): the module
        # owns its own contracts and object boundaries, and duplicating them
        # here would give the registry two answers for the same operation id.
        # ── workforce ─────────────────────────────────────────────────────
        # `workforce.list` lives in `nexus_ops_context` (see `_context_operations`).
        # `assignment.list` / `assignment.read` live in `nexus_ops_artifacts`
        # (see `_artifact_operations`): that module owns the artifact store and
        # the rule that a prompt or output body is never handed out.
        # ── repository / git / runtime / session ──────────────────────────
        # These live in `nexus_ops_repo` (see `_repo_operations`): §6 gives them
        # stricter boundaries than the rest of the registry, and that module owns
        # the path allowlist, credential refusal and redaction. Declaring them
        # here as well would be a second source of truth for the same ids.
        # ── evidence / review ─────────────────────────────────────────────
        # `evidence.list`, `evidence.submit`, `proposal.submit` live in
        # `nexus_ops_evidence_review` (see `_evidence_review_operations`), and
        # `review.list`, `review.read`, `review.submit` live in `nexus_ops_review`
        # (see `_review_operations`) on top of `nexus_review_store`. Declaring any
        # of them here as well would be a second source of truth for the same ids.
        # ── collaboration context ─────────────────────────────────────────
        # `context.read` and `changes.since` live in `nexus_ops_context`
        # (see `_context_operations`).
        # ── owner-only mutations (never reachable from the external surface) ──
        # `proposal.submit` lives in `nexus_ops_evidence_review`.
    ]
    return {op.id: op for op in ops}


def _repo_operations() -> dict[str, Operation]:
    """The repository/git/runtime operations, built by their own module.

    Kept in a separate module because §6 gives them stricter boundaries than the
    rest of the registry: path allowlist, credential refusal, redaction of
    secrets in history and diffs. The module owns that logic; this function only
    lifts its operations into the one authoritative table.
    """
    # A plain import is safe because the cycle is broken BELOW both modules:
    # `Operation` lives in `nexus_operation_contract`, so `nexus_ops_repo` no
    # longer imports this module at load time. Dynamic import is reserved for
    # dispatch, and §3 forbids it here.
    from core.services import nexus_ops_repo

    return dict(nexus_ops_repo.build_operations())


def _inbox_operations() -> dict[str, Operation]:
    """The inbox/thread/task operations, built by their own module.

    Same reason as `_repo_operations`: the module owns the object boundaries —
    own messages only, own outbox only, tasks authorised for this principal —
    and the registry only lifts its table in.
    """
    from core.services import nexus_ops_inbox

    return dict(nexus_ops_inbox.OPERATIONS)


def _artifact_operations() -> dict[str, Operation]:
    """The agent-pool and artifact reads, built by their own module.

    Same reason as the other domain modules: it owns the artifact store, the
    readable/not-readable split and the §12 rule that a missing artifact is
    reported with a reason instead of returned as an empty object.
    """
    from core.services import nexus_ops_artifacts

    return dict(nexus_ops_artifacts.OPERATIONS)


def _test_operations() -> dict[str, Operation]:
    """The §13 test-execution operations, built by their own module.

    Same reason as the other domain modules: it owns the test-path allowlist,
    the argv-only command construction and the rule that a test run is not a
    hidden general shell capability.
    """
    from core.services import nexus_ops_tests

    return dict(nexus_ops_tests.OPERATIONS)


def _read_operations() -> dict[str, Operation]:
    """The detail read operations (evidence, workforce, decisions, outbox).

    Same reason as the other domain modules: it owns the safe projections,
    principal scoping and fail-closed unknown-id rules for these reads, and
    this registry only lifts its table in.
    """
    from core.services import nexus_ops_reads

    return dict(nexus_ops_reads.OPERATIONS)


def _workspace_operations() -> dict[str, Operation]:
    """The §14 isolated-workspace operations, built by their own module.

    Same reason as the other domain modules: it owns the path isolation, the
    principal-derived root, the closed runner allowlist and the rule that a
    write is confined to the principal's own directory. The registry only
    lifts its table in.
    """
    from core.services import nexus_ops_workspace

    return dict(nexus_ops_workspace.OPERATIONS)


def _context_operations() -> dict[str, Operation]:
    """The collaboration-context and workforce reads, built by their own module.

    Same reason as the other domain modules: it owns the principal filter on
    proposals and messages, the timestamp parsing for `changes.since`, and the
    closed column list for `workforce.list` that keeps prompts and credentials
    out of the answer.
    """
    from core.services import nexus_ops_context

    return dict(nexus_ops_context.OPERATIONS)


def _evidence_review_operations() -> dict[str, Operation]:
    """The evidence, review and proposal operations, built by their own module.

    Same reason as the other domain modules: it owns the rule that evidence is
    external data written to the inbox store, and that a review is version-bound
    and never changes the work it reviews.
    """
    from core.services import nexus_ops_evidence_review

    return dict(nexus_ops_evidence_review.OPERATIONS)


def _review_operations() -> dict[str, Operation]:
    """The external review operations, built by their own module.

    Same reason as the other domain modules: it owns the review store's
    principal filter and the rule that a review is a version-bound request for a
    verdict — it never changes the work it reviews. Measured 3/12-2026: no
    authoritative review source existed, so the store was built rather than a
    projection invented.
    """
    from core.services import nexus_ops_review

    return dict(nexus_ops_review.OPERATIONS)


def _task_shared_operations() -> dict[str, Operation]:
    """The shared-queue read and the task comment, built by their own module.

    Same reason as the other domain modules: it owns the visibility rule for the
    shared queue (open and not hidden from the chat card) and the rule that a
    comment is external data in its own table — it never writes the task record,
    so it cannot change a status, a mandate or an assignment, and cannot start a
    run.
    """
    from core.services import nexus_ops_task_shared

    return dict(nexus_ops_task_shared.OPERATIONS)


def _peer_operations() -> dict[str, Operation]:
    """Direct principal-to-principal messaging and shared rooms (Phase 1).

    Reuses the existing ``nexus_messages`` inbox store for all messages and
    threads; this module owns communication-mandate enforcement, explicit room
    membership, three-field status separation and reply-loop protection.
    """
    from core.services import nexus_ops_peer

    return dict(nexus_ops_peer.OPERATIONS)
def _agent_pool_operations() -> dict[str, Operation]:
    """External Agent Pool fase 1, built by its own module.

    It owns the mandate ceiling, own-run-only lifecycle and the lineage; the
    registry only lifts its table in. Every call lands on `dispatch_agent` —
    the house's one agent engine — so this is a door, not a second engine.
    """
    from core.services import nexus_ops_agent_pool

    return dict(nexus_ops_agent_pool.OPERATIONS)


def _shared_workspace_operations() -> dict[str, Operation]:
    """Nexus Shared Workspace & share-link operations (side-018223b90f).

    Owns persistent CAS file storage, optimistic concurrency versioning,
    private/public share links, and owner standing public-share mandate enforcement.
    """
    from core.services import nexus_ops_shared_workspace

    return dict(nexus_ops_shared_workspace.OPERATIONS)


def _brain_operations() -> dict[str, Operation]:
    """Read-only Jarvis Brain and canonical identity operations (side-18033ef0d1).

    Owns SQLite read-only URI access, authoritative frontmatter verification,
    hard-locked public_safe visibility boundary, secret/host-path redaction,
    and content-free access auditing.
    """
    from core.services import nexus_ops_brain

    return dict(nexus_ops_brain.OPERATIONS)


def _inbox_change_operations() -> dict[str, Operation]:
    from core.services.nexus_inbox_changes import OPERATIONS
    return dict(OPERATIONS)


def _event_operations() -> dict[str, Operation]:
    from core.services.nexus_ops_events import OPERATIONS
    return dict(OPERATIONS)


def _grant_operations() -> dict[str, Operation]:
    """Versioned delegated authority grant operations (2026-12-08 spec)."""
    from core.services import nexus_ops_grants

    return dict(nexus_ops_grants.OPERATIONS)


def _exec_operations() -> dict[str, Operation]:
    from core.services import nexus_ops_exec

    return dict(nexus_ops_exec.OPERATIONS)


def _inspect_operations() -> dict[str, Operation]:
    from core.services import nexus_ops_inspect

    return dict(nexus_ops_inspect.OPERATIONS)


def _audit_read_operations() -> dict[str, Operation]:
    """Owner-approved audit grant reads (2026-12-28): runtime/workspace/brain/db/tools."""
    from core.services import nexus_ops_audit_read

    return dict(nexus_ops_audit_read.OPERATIONS)


def _visible_audit_operations() -> dict[str, Operation]:
    """Owner-approved visible-conversation audit v2 (2026-12-28): runs/rounds/calls/script/summary."""
    from core.services import nexus_ops_visible_audit

    return dict(nexus_ops_visible_audit.OPERATIONS)


def _build() -> dict[str, Operation]:
    registry: dict[str, Operation] = {}
    for source in (_inbox_change_operations(), _event_operations(), _central_operations(), _implemented_operations(), _repo_operations(),
                   _inbox_operations(), _artifact_operations(), _test_operations(),
                   _read_operations(), _workspace_operations(),
                   _context_operations(), _evidence_review_operations(),
                   _review_operations(), _task_shared_operations(),
                   _peer_operations(), _inspect_operations(), _exec_operations(), _agent_pool_operations(),
                   _shared_workspace_operations(),
                   _brain_operations(),
                   _grant_operations(),
                   _audit_read_operations(),
                   _visible_audit_operations(),
                   _declared_operations()):
        for key, op in source.items():
            if key in registry:
                raise RuntimeError(f"duplicate Nexus operation id: {key}")
            registry[key] = op
    return registry


OPERATIONS: dict[str, Operation] = _build()


# ── refusal helpers ──────────────────────────────────────────────────────
def _audit(code: str, operation_id: str = "") -> None:
    try:
        from core.eventbus.bus import event_bus

        safe = "".join(ch for ch in str(operation_id).lower() if ch.isalnum() or ch in "._-")[:80]
        event_bus.publish("nexus.operation_denied", {"code": code, "operation": safe})
    except Exception:
        logger.warning("nexus operations: refusal audit failed code=%s", code, exc_info=True)


def _denied(code: str, error: str, *, operation_id: str = "") -> dict[str, Any]:
    _audit(code, operation_id)
    return {"status": "error", "code": code, "error": error}


def _capabilities_for(mandate: dict[str, Any] | None) -> frozenset[str]:
    if not mandate:
        return frozenset()
    return frozenset(str(c) for c in (mandate.get("capabilities") or ()))


def _holds(capabilities: frozenset[str], capability: str) -> bool:
    """Does the principal hold this capability?

    `*` is the gate's wildcard (`mcp_capabilities.allowed`), so the registry must
    read it the same way. Measured 3/12-2026: without this, a principal whose
    mandate carried `*` saw ZERO operations in discovery while the gate would
    have allowed every one of them — discovery and authorisation disagreeing
    about the same principal.
    """
    return "*" in capabilities or capability in capabilities


def _visible(operation_id: str, capabilities: frozenset[str], principal_id: str | None = None) -> Operation | None:
    """An operation is visible only if the principal holds its capability."""
    op = OPERATIONS.get(str(operation_id or "").strip())
    if op is None or not _holds(capabilities, op.capability) or not op.applies_to(principal_id):
        return None
    return op


# ── discovery (§4: selective, never authorising) ─────────────────────────
def domains(capabilities: frozenset[str], *, principal_id: str | None = None) -> dict[str, Any]:
    """Domain overview — counts of what THIS principal can actually reach."""
    seen: dict[str, dict[str, int]] = {}
    for op in OPERATIONS.values():
        if not _holds(capabilities, op.capability) or not op.applies_to(principal_id):
            continue
        bucket = seen.setdefault(op.domain, {"operations": 0, "implemented": 0})
        bucket["operations"] += 1
        if op.load is not None:
            bucket["implemented"] += 1
    return {"status": "ok", "domains": [
        {"domain": name, **counts} for name, counts in sorted(seen.items())
    ]}


def search(query: str, capabilities: frozenset[str], *, principal_id: str | None = None) -> dict[str, Any]:
    """Free-text match on id, summary and domain — filtered by capability."""
    needle = str(query or "").strip().lower()
    if not needle:
        return _denied("INVALID_QUERY", "query must be a non-empty string")
    hits = [
        {"id": op.id, "domain": op.domain, "summary": op.summary,
         "mutation": op.mutation, "status": op.status}
        for op in sorted(OPERATIONS.values(), key=lambda o: o.id)
        if _holds(capabilities, op.capability) and op.applies_to(principal_id)
        and (needle in op.id.lower() or needle in op.summary.lower() or needle in op.domain.lower())
    ]
    return {"status": "ok", "query": needle, "results": hits[:100]}


def describe(operation_id: str, capabilities: frozenset[str], *, principal_id: str | None = None) -> dict[str, Any]:
    """The full contract for one operation the principal may reach."""
    op = _visible(operation_id, capabilities, principal_id)
    if op is None:
        return _denied("UNKNOWN_OPERATION", "unknown or unauthorised operation",
                       operation_id=operation_id)
    return {"status": "ok", "operation": op.public()}


def catalogue(capabilities: frozenset[str], *, principal_id: str | None = None) -> dict[str, Any]:
    """Every operation this principal may reach, contract included."""
    return {"status": "ok", "operations": [
        op.public() for op in sorted(OPERATIONS.values(), key=lambda o: o.id)
        if _holds(capabilities, op.capability) and op.applies_to(principal_id)
    ]}


# ── dispatch (§3: the closed table is the only path) ─────────────────────
def _execute(op: Operation, mandate: dict[str, Any] | None,
             params: dict[str, Any]) -> dict[str, Any]:
    if op.load is None:
        return _denied("NOT_IMPLEMENTED",
                       f"operation {op.id} is declared with a contract but has no handler yet",
                       operation_id=op.id)
    try:
        value = op.load(mandate, params)
    except Exception as exc:
        # A refusal is the caller's problem, not the service's: a missing or
        # invalid parameter must answer DENIED, never OPERATION_FAILED. The
        # handler names its own code so the two cannot be confused.
        code = str(getattr(exc, "code", "") or "")
        if code:
            return _denied(code, str(exc)[:200], operation_id=op.id)
        logger.warning("nexus operations: handler failed id=%s type=%s", op.id, type(exc).__name__)
        return _denied("OPERATION_FAILED", "the authoritative service failed", operation_id=op.id)
    try:
        json.dumps(value, ensure_ascii=False, allow_nan=False, default=str)
    except (TypeError, ValueError):  # ikke tavs: en userialiserbar projection afvises eksplicit nedenfor, ikke sendt halvt
        return _denied("NON_SERIALISABLE", "the service returned a non-serialisable result",
                       operation_id=op.id)
    return {"status": "ok", "operation": op.id, "version": op.version, "result": value}


def _verify_delegated_grant_if_present(
    op: Operation, mandate: dict[str, Any] | None, principal_uid: str | None
) -> dict[str, Any] | None:
    """Intersect any server-bound ``delegated_grant_id`` on the mandate fail-closed."""
    if not isinstance(mandate, dict):
        return None
    grant_id = str(mandate.get("delegated_grant_id") or "").strip()
    if not grant_id:
        return None
    try:
        from core.services import nexus_delegated_authority as auth

        auth.verify_grant(
            grant_id=grant_id,
            subject_principal=str(principal_uid or mandate.get("principal_id") or "").strip(),
            operation=op.id,
            recipient_capabilities=_capabilities_for(mandate),
            operation_capability=op.capability,
        )
    except Exception as exc:
        code = str(getattr(exc, "code", "") or "GRANT_VERIFICATION_FAILED")
        return _denied(code, str(exc)[:200], operation_id=op.id)
    return None


def read(mandate: dict[str, Any] | None, role: str | None, principal_uid: str | None,
         operation_id: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Authorised read through the closed operation table.

    Two gates, both required: the caller must hold the gateway tool's own
    capability (checked by ``CapabilityGate`` before we are reached) AND this
    operation's capability (checked here). Access to ``nexus_read`` is not
    access to every read surface.
    """
    op = OPERATIONS.get(str(operation_id or "").strip())
    if op is None:
        return _denied("UNKNOWN_OPERATION", "unknown operation", operation_id=operation_id)
    if op.mutation:
        return _denied("WRONG_GATE", "this operation mutates state; use nexus_act",
                       operation_id=op.id)
    ok, reason = gate.authorize_operation(role, op.id, principal_uid)
    if not ok:
        return _denied("DENIED", reason, operation_id=op.id)
    if not _holds(_capabilities_for(mandate), op.capability):
        return _denied("DENIED", "the active mandate does not grant this operation", operation_id=op.id)
    if (grant_err := _verify_delegated_grant_if_present(op, mandate, principal_uid)) is not None:
        return grant_err
    return _execute(op, mandate, dict(params or {}))


def act(mandate: dict[str, Any] | None, role: str | None, principal_uid: str | None,
        operation_id: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Authorised mutation through the closed operation table.

    An operation with ``approval="owner"`` is refused here unconditionally: an
    external principal can never approve its own work, and the gateway is not a
    path to the owner's approval.
    """
    op = OPERATIONS.get(str(operation_id or "").strip())
    if op is None:
        return _denied("UNKNOWN_OPERATION", "unknown operation", operation_id=operation_id)
    if not op.mutation:
        return _denied("WRONG_GATE", "this operation is read-only; use nexus_read",
                       operation_id=op.id)
    if op.approval == "owner":
        return _denied("OWNER_APPROVAL_REQUIRED",
                       "this operation requires the owner's approval and is not reachable here",
                       operation_id=op.id)
    ok, reason = gate.authorize_operation(role, op.id, principal_uid)
    if not ok:
        return _denied("DENIED", reason, operation_id=op.id)
    if not _holds(_capabilities_for(mandate), op.capability):
        return _denied("DENIED", "the active mandate does not grant this operation", operation_id=op.id)
    if (grant_err := _verify_delegated_grant_if_present(op, mandate, principal_uid)) is not None:
        return grant_err
    return _execute(op, mandate, dict(params or {}))


def self_view(mandate: dict[str, Any] | None) -> dict[str, Any]:
    """Principal, mandate, capabilities and what the gateway can reach for them."""
    if not mandate:
        return _denied("NO_MANDATE", "no active Nexus mandate for this principal")
    from core.services.nexus_contract_revisions import contract_revisions

    capabilities = _capabilities_for(mandate)
    principal_id = str(mandate.get("principal_id") or "")
    reachable = [op.id for op in OPERATIONS.values()
                 if _holds(capabilities, op.capability) and op.applies_to(principal_id)]
    built = [op.id for op in OPERATIONS.values()
             if op.id in reachable and op.load is not None]
    return {
        "status": "ok",
        **contract_revisions(mandate, OPERATIONS),
        "principal": mandate.get("principal_id", ""),
        "client": mandate.get("client", ""),
        "state": mandate.get("state", ""),
        "expires_at": mandate.get("expires_at", ""),
        "capabilities": sorted(capabilities),
        "allowed_recipients": sorted(str(r) for r in (mandate.get("allowed_recipients") or ())),
        "operations_reachable": len(reachable),
        "operations_implemented": len(built),
        "domains": domains(capabilities, principal_id=principal_id).get("domains", []),
    }
