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

logger = logging.getLogger(__name__)

STATUS_LEVELS = ("declared", "implemented", "tested", "observed")


@dataclass(frozen=True)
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
            "service": self.service,
            "evidence": self.evidence,
            "input_schema": self.input_schema,
            "output_schema": self.output_schema,
            "limits": self.limits,
            "status": self.status,
        }


_EMPTY_INPUT: dict[str, Any] = {"type": "object", "properties": {}, "additionalProperties": False}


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
        # ── inbox / threads (GPT list A, §5 of the tool catalog) ──────────
        _declared("inbox.list", "inbox", "Your pending and previous messages",
                  "nexus.inbox.read", boundary="own messages only",
                  service="nexus_inbox.list_messages", evidence="message rows, no bodies",
                  params={"limit": {"type": "integer"}}),
        _declared("inbox.read", "inbox", "One of your messages with its body",
                  "nexus.inbox.read", boundary="own messages only",
                  service="nexus_inbox.read_message", evidence="message record",
                  params={"message_id": {"type": "string"}}),
        _declared("inbox.ack", "inbox", "Record that you have handled your own message",
                  "nexus.inbox.ack", mutation=True, boundary="own messages only",
                  service="nexus_inbox.acknowledge", evidence="ack row + event",
                  params={"message_id": {"type": "string"}}),
        _declared("outbox.list", "inbox", "Your sent messages and their delivery state",
                  "nexus.inbox.read", boundary="own outbox only",
                  service="nexus_inbox.list_outbox", evidence="outbox rows with per-attempt log"),
        _declared("thread.list", "thread", "Active and historical collaboration threads",
                  "nexus.thread.read", boundary="threads you participate in",
                  service="nexus_inbox.list_threads", evidence="thread index"),
        _declared("thread.read", "thread", "One complete collaboration thread",
                  "nexus.thread.read", boundary="threads you participate in",
                  service="nexus_inbox.read_thread", evidence="ordered messages",
                  params={"thread_id": {"type": "string"}}),
        # ── tasks / workforce ─────────────────────────────────────────────
        _declared("tasks.search", "task", "Search authorised side tasks",
                  "nexus.task.read", boundary="tasks authorised for this principal",
                  service="side_tasks.search", evidence="task rows"),
        _declared("task.read", "task", "One task with its full mandate",
                  "nexus.task.read", boundary="tasks authorised for this principal",
                  service="side_tasks.read", evidence="task record",
                  params={"side_task_id": {"type": "string"}}),
        _declared("task.history", "task", "Status changes and evidence for one task",
                  "nexus.task.read", boundary="tasks authorised for this principal",
                  service="side_tasks.history", evidence="lifecycle journal",
                  params={"side_task_id": {"type": "string"}}),
        _declared("task.relations", "task", "Parent, child, dependency, run and assignment links",
                  "nexus.task.read", boundary="tasks authorised for this principal",
                  service="side_tasks.relations", evidence="relation rows",
                  params={"side_task_id": {"type": "string"}}),
        _declared("workforce.list", "workforce", "Agent register, roles and capacity",
                  "nexus.workforce.read", boundary="no prompts, no credentials",
                  service="agent pool registry", evidence="agent rows"),
        _declared("assignment.list", "workforce", "Active and historical assignments",
                  "nexus.workforce.read", boundary="no tool payloads, no secrets",
                  service="agent artifacts", evidence="assignment rows"),
        _declared("assignment.read", "workforce", "One assignment: mandate, iterations, result",
                  "nexus.workforce.read", boundary="no raw tool output",
                  service="agent artifacts", evidence="result.json + diff summary",
                  params={"assignment_id": {"type": "string"}}),
        # ── repository / git (§6: stricter, credential-aware) ─────────────
        _declared("repo.tree", "repo", "Directory structure of an authorised repository",
                  "nexus.repo.read", boundary="allowlisted roots; never .env or key material",
                  service="repository inspector", evidence="path listing",
                  params={"path": {"type": "string"}, "depth": {"type": "integer"}}),
        _declared("repo.search", "repo", "Text, regex and symbol search in an authorised repository",
                  "nexus.repo.read", boundary="results redacted for secrets, including in history",
                  service="repository inspector", evidence="match list with redaction",
                  params={"query": {"type": "string"}, "glob": {"type": "string"}}),
        _declared("repo.read", "repo", "Read a file or line range from an authorised repository",
                  "nexus.repo.read", boundary="allowlisted paths; credential files refused",
                  service="repository inspector", evidence="content hash + range",
                  params={"path": {"type": "string"}, "start": {"type": "integer"},
                          "end": {"type": "integer"}}),
        _declared("git.log", "repo", "Local git history of an authorised repository",
                  "nexus.repo.read", boundary="messages and ids; no diff bodies by default",
                  service="git", evidence="commit list",
                  params={"limit": {"type": "integer"}}),
        _declared("git.diff", "repo", "Staged, unstaged or revision diff",
                  "nexus.repo.read", boundary="redacted for secrets, including removed lines",
                  service="git", evidence="diff with redaction map",
                  params={"target": {"type": "string"}, "staged": {"type": "boolean"}}),
        # ── runtime / economy ─────────────────────────────────────────────
        _declared("runtime.status", "runtime", "Service, deployment and run lifecycle state",
                  "nexus.runtime.read", boundary="no logs with credentials, no shell",
                  service="runtime inspector", evidence="status snapshot"),
        _declared("runtime.cost", "runtime", "Token, cost and cache telemetry by lane",
                  "nexus.runtime.read", boundary="aggregates only, no prompt text",
                  service="cost surface", evidence="measured rows with cutoff"),
        _declared("runtime.providers", "runtime", "Provider health, quotas and circuit breakers",
                  "nexus.runtime.read", boundary="no keys, no balances tied to an account",
                  service="provider health", evidence="health snapshot"),
        _declared("session.list", "session", "Authorised work-related sessions",
                  "nexus.session.read", boundary="own or explicitly shared sessions",
                  service="session inspector", evidence="session metadata"),
        _declared("run.list", "session", "Visible and autonomous runs",
                  "nexus.session.read", boundary="metadata only",
                  service="run inspector", evidence="run rows"),
        _declared("artifact.list", "artifact", "Artifacts and measurements for one assignment",
                  "nexus.artifact.read", boundary="allowlisted artifact roots",
                  service="agent artifacts", evidence="artifact metadata with lineage",
                  params={"assignment_id": {"type": "string"}}),
        # ── evidence / review ─────────────────────────────────────────────
        _declared("evidence.list", "evidence", "Existing evidence for a claim or correlation id",
                  "nexus.evidence.read", boundary="evidence you may see",
                  service="evidence store", evidence="evidence rows",
                  params={"correlation_id": {"type": "string"}}),
        _declared("evidence.submit", "evidence", "Submit new evidence as external data",
                  "nexus.evidence.submit", mutation=True, boundary="writes to the inbox store only",
                  service="nexus_inbox.post_to_jarvis", evidence="stored row + lineage",
                  params={"summary": {"type": "string"}, "idempotency_key": {"type": "string"}}),
        _declared("review.list", "review", "Pending and previous reviews for you",
                  "nexus.review.read", boundary="reviews addressed to this principal",
                  service="review contract", evidence="review rows"),
        _declared("review.read", "review", "One review request with mandate and criteria",
                  "nexus.review.read", boundary="reviews addressed to this principal",
                  service="review contract", evidence="review record",
                  params={"review_id": {"type": "string"}}),
        _declared("review.submit", "review", "Submit a structured, version-bound review",
                  "nexus.review.submit", mutation=True, approval="none",
                  boundary="writes a review artifact; never changes the reviewed work",
                  service="review contract", evidence="version-bound review artifact",
                  params={"review_id": {"type": "string"}, "verdict": {"type": "string"}}),
        # ── collaboration context ─────────────────────────────────────────
        _declared("context.read", "context", "Rebuild the collaboration context",
                  "nexus.context.read", boundary="only your own history",
                  service="collaboration continuity", evidence="context digest"),
        _declared("changes.since", "context", "What changed since your last contact",
                  "nexus.context.read", boundary="only your own history",
                  service="collaboration continuity", evidence="change digest with ids",
                  params={"since": {"type": "string"}}),
        # ── owner-only mutations (never reachable from the external surface) ──
        _declared("proposal.submit", "proposal", "Submit a version-bound proposal",
                  "proposal.submit", mutation=True, approval="owner",
                  boundary="writes the proposal store; hand-over needs owner approval",
                  service="nexus_collaboration", evidence="proposal record"),
    ]
    return {op.id: op for op in ops}


def _build() -> dict[str, Operation]:
    registry: dict[str, Operation] = {}
    for source in (_central_operations(), _implemented_operations(), _declared_operations()):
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


def _visible(operation_id: str, capabilities: frozenset[str]) -> Operation | None:
    """An operation is visible only if the principal holds its capability."""
    op = OPERATIONS.get(str(operation_id or "").strip())
    if op is None or not _holds(capabilities, op.capability):
        return None
    return op


# ── discovery (§4: selective, never authorising) ─────────────────────────
def domains(capabilities: frozenset[str]) -> dict[str, Any]:
    """Domain overview — counts of what THIS principal can actually reach."""
    seen: dict[str, dict[str, int]] = {}
    for op in OPERATIONS.values():
        if not _holds(capabilities, op.capability):
            continue
        bucket = seen.setdefault(op.domain, {"operations": 0, "implemented": 0})
        bucket["operations"] += 1
        if op.load is not None:
            bucket["implemented"] += 1
    return {"status": "ok", "domains": [
        {"domain": name, **counts} for name, counts in sorted(seen.items())
    ]}


def search(query: str, capabilities: frozenset[str]) -> dict[str, Any]:
    """Free-text match on id, summary and domain — filtered by capability."""
    needle = str(query or "").strip().lower()
    if not needle:
        return _denied("INVALID_QUERY", "query must be a non-empty string")
    hits = [
        {"id": op.id, "domain": op.domain, "summary": op.summary,
         "mutation": op.mutation, "status": op.status}
        for op in sorted(OPERATIONS.values(), key=lambda o: o.id)
        if _holds(capabilities, op.capability)
        and (needle in op.id.lower() or needle in op.summary.lower() or needle in op.domain.lower())
    ]
    return {"status": "ok", "query": needle, "results": hits[:100]}


def describe(operation_id: str, capabilities: frozenset[str]) -> dict[str, Any]:
    """The full contract for one operation the principal may reach."""
    op = _visible(operation_id, capabilities)
    if op is None:
        return _denied("UNKNOWN_OPERATION", "unknown or unauthorised operation",
                       operation_id=operation_id)
    return {"status": "ok", "operation": op.public()}


def catalogue(capabilities: frozenset[str]) -> dict[str, Any]:
    """Every operation this principal may reach, contract included."""
    return {"status": "ok", "operations": [
        op.public() for op in sorted(OPERATIONS.values(), key=lambda o: o.id)
        if _holds(capabilities, op.capability)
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
        logger.warning("nexus operations: handler failed id=%s type=%s", op.id, type(exc).__name__)
        return _denied("OPERATION_FAILED", "the authoritative service failed", operation_id=op.id)
    try:
        json.dumps(value, ensure_ascii=False, allow_nan=False, default=str)
    except (TypeError, ValueError):  # ikke tavs: en userialiserbar projection afvises eksplicit nedenfor, ikke sendt halvt
        return _denied("NON_SERIALISABLE", "the service returned a non-serialisable result",
                       operation_id=op.id)
    return {"status": "ok", "operation": op.id, "version": op.version, "result": value}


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
    return _execute(op, mandate, dict(params or {}))


def self_view(mandate: dict[str, Any] | None) -> dict[str, Any]:
    """Principal, mandate, capabilities and what the gateway can reach for them."""
    if not mandate:
        return _denied("NO_MANDATE", "no active Nexus mandate for this principal")
    capabilities = _capabilities_for(mandate)
    reachable = [op.id for op in OPERATIONS.values() if _holds(capabilities, op.capability)]
    built = [op.id for op in OPERATIONS.values()
             if _holds(capabilities, op.capability) and op.load is not None]
    return {
        "status": "ok",
        "principal": mandate.get("principal_id", ""),
        "client": mandate.get("client", ""),
        "state": mandate.get("state", ""),
        "expires_at": mandate.get("expires_at", ""),
        "capabilities": sorted(capabilities),
        "operations_reachable": len(reachable),
        "operations_implemented": len(built),
        "domains": domains(capabilities).get("domains", []),
    }
