"""Collaboration-context and workforce reads for Nexus — §7 of the contract.

WHY THIS FILE EXISTS
`context.read`, `changes.since` and `workforce.list` were declared in the
registry with no handler, so an external principal got NOT_IMPLEMENTED.

WHAT WAS MEASURED BEFORE BUILDING
* `context.read` / `changes.since`: `nexus_collaboration` (proposals, with a
  timestamped `history`) and `nexus_inbox` (messages, `created_at` epoch,
  `sender_principal`) both key every row to a principal, so isolation is a
  filter on the caller's own principal id.
* `workforce.list`: the `agent_registry` table and `agent_worktrees.quota_status`.
* `task.relations` is deliberately NOT built here. `side_tasks` has no parent,
  child or dependency fields (only run/assignment/session links), so a handler
  would fabricate empty relations. It stays `declared` in `nexus_ops_inbox`.

BOUNDARIES
Never returned: message bodies or body paths, proposal prompts, agent system
prompts, goals, error text, credentials. A missing resource is `found: false`
with a reason, never an empty object.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from core.services import nexus_collaboration as nx
from core.services import nexus_inbox
from core.services.nexus_operation_contract import Operation

logger = logging.getLogger(__name__)

CONTEXT_CAP = "nexus.context.read"
WORKFORCE_CAP = "nexus.workforce.read"

#: agent_registry columns that may leave. No system_prompt, goal, last_error,
#: context_json, tool lists or runtime owner.
_AGENT_COLUMNS = ("agent_id", "kind", "role", "status", "lifecycle_status", "lane",
                  "persistent", "created_at", "updated_at")


class NotAuthorized(PermissionError):
    """The principal's mandate does not hold the capability."""


def _require(mandate: dict[str, Any] | None, capability: str) -> str:
    """Fail closed. Returns the authenticated principal id."""
    ok, reason = nx.may(mandate, capability)
    if not ok:
        raise NotAuthorized(reason)
    principal = str((mandate or {}).get("principal_id") or "").strip()
    if not principal:
        raise NotAuthorized("mandatet har intet principal_id")
    return principal


def _own_proposals(mandate: dict[str, Any], principal: str, limit: int) -> list[dict[str, Any]]:
    res = nx.list_proposals(mandate, limit=limit)
    # Defence in depth: filter again even though list_proposals already does.
    return [p for p in (res.get("proposals") or []) if p.get("principal_id") == principal]


def _own_messages(principal: str) -> list[dict[str, Any]]:
    rows = [m for m in nexus_inbox._load().values() if m.get("sender_principal") == principal]
    rows.sort(key=lambda m: float(m.get("created_at") or 0), reverse=True)
    return rows


def _proposal_view(p: dict[str, Any]) -> dict[str, Any]:
    return {k: str(p.get(k) or "") for k in
            ("proposal_id", "title", "kind", "status", "created_at", "resolved_at",
             "approved_hash", "side_task_id")}


def _message_view(m: dict[str, Any]) -> dict[str, Any]:
    return {"message_id": m.get("message_id"), "thread_id": m.get("thread_id"),
            "message_type": m.get("message_type"), "summary": m.get("summary"),
            "processing_status": m.get("processing_status"), "created_at": m.get("created_at"),
            "response_refs": list(m.get("response_refs") or [])}


def _context_read(mandate: dict[str, Any] | None, params: dict[str, Any]) -> Any:
    principal = _require(mandate, CONTEXT_CAP)
    limit = max(1, min(int(params.get("limit") or 20), 50))
    proposals = _own_proposals(mandate or {}, principal, limit)
    messages = _own_messages(principal)[:limit]
    if not proposals and not messages:
        return {"status": "ok", "found": False,
                "reason": "ingen forslag eller beskeder fra denne principal endnu"}
    return {"status": "ok", "found": True, "principal_id": principal,
            "proposals": [_proposal_view(p) for p in proposals],
            "messages": [_message_view(m) for m in messages]}


def _parse_ts(value: Any) -> float | None:
    """ISO-8601 or epoch seconds -> epoch, or None if unparseable."""
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        # Not an epoch — the ISO-8601 branch below is the intended fallback,
        # so this failure is expected and carries no information.
        pass
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        # Neither epoch nor ISO-8601: the caller gets None and answers INVALID
        # rather than silently treating an unparseable timestamp as "now".
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.timestamp()


def _changes_since(mandate: dict[str, Any] | None, params: dict[str, Any]) -> Any:
    principal = _require(mandate, CONTEXT_CAP)
    since = _parse_ts(params.get("since"))
    if since is None:
        return {"status": "error", "code": "INVALID",
                "error": "since er påkrævet som ISO-tidspunkt eller epoch-sekunder"}
    changes: list[dict[str, Any]] = []
    for p in _own_proposals(mandate or {}, principal, 100):
        for event in p.get("history") or []:
            at = _parse_ts(event.get("at"))
            if at is not None and at > since:
                changes.append({"kind": "proposal", "id": p.get("proposal_id"),
                                "event": str(event.get("event") or ""), "at": event.get("at"),
                                "_t": at})
    for m in _own_messages(principal):
        at = float(m.get("created_at") or 0)
        if at > since:
            changes.append({"kind": "message", "id": m.get("message_id"),
                            "event": str(m.get("processing_status") or ""), "at": at, "_t": at})
    if not changes:
        return {"status": "ok", "found": False, "since": params.get("since"),
                "reason": "ingen ændringer i dine egne data siden dette tidspunkt"}
    changes.sort(key=lambda c: c["_t"])
    for c in changes:
        c.pop("_t")
    return {"status": "ok", "found": True, "since": params.get("since"),
            "count": len(changes), "changes": changes}


def _workforce_list(mandate: dict[str, Any] | None, params: dict[str, Any]) -> Any:
    _require(mandate, WORKFORCE_CAP)
    limit = max(1, min(int(params.get("limit") or 50), 100))
    from core.runtime.db_agent_contract import _conn
    from core.services import agent_worktrees
    try:
        rows = _conn().execute(
            f"SELECT {', '.join(_AGENT_COLUMNS)} FROM agent_registry "
            "ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()
        capacity = agent_worktrees.quota_status()
    except Exception as exc:  # noqa: BLE001 — reported, not hidden
        logger.warning("nexus workforce.list: registry unreadable: %s", type(exc).__name__)
        return {"status": "error", "code": "UNAVAILABLE",
                "error": f"agent-registeret kunne ikke læses: {type(exc).__name__}"}
    agents = [{c: row[c] for c in _AGENT_COLUMNS} for row in rows]
    if not agents:
        return {"status": "ok", "found": False, "reason": "agent-registeret er tomt",
                "capacity": capacity}
    return {"status": "ok", "found": True, "count": len(agents), "agents": agents,
            "capacity": capacity}


def _build_operations() -> dict[str, Operation]:
    return {
        "context.read": Operation(
            id="context.read", version="1", domain="context",
            summary="Rebuild the collaboration context",
            capability=CONTEXT_CAP, mutation=False, approval="none",
            object_boundary="only your own history",
            service="nexus_ops_context._context_read", evidence="context digest",
            input_schema={"type": "object", "properties": {
                "limit": {"type": "integer", "minimum": 1, "maximum": 50}}},
            limits={"max_rows": 50},
            status="implemented", load=_context_read),
        "changes.since": Operation(
            id="changes.since", version="1", domain="context",
            summary="What changed since your last contact",
            capability=CONTEXT_CAP, mutation=False, approval="none",
            object_boundary="only your own history",
            service="nexus_ops_context._changes_since", evidence="change digest with ids",
            input_schema={"type": "object", "required": ["since"],
                          "properties": {"since": {"type": "string"}}},
            status="implemented", load=_changes_since),
        "workforce.list": Operation(
            id="workforce.list", version="1", domain="workforce",
            summary="Agent register, roles and capacity",
            capability=WORKFORCE_CAP, mutation=False, approval="none",
            object_boundary="no prompts, no credentials",
            service="nexus_ops_context._workforce_list", evidence="agent rows",
            input_schema={"type": "object", "properties": {
                "limit": {"type": "integer", "minimum": 1, "maximum": 100}}},
            limits={"max_rows": 100},
            status="implemented", load=_workforce_list),
    }


OPERATIONS: dict[str, Operation] = _build_operations()
