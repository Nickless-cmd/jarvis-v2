"""Nexus read operations for evidence, workforce, decisions and outbox.

OPERATIONS
  evidence.read   nexus.evidence.read   read   one evidence record (own scope, redacted body)
  workforce.read  nexus.workforce.read  read   one agent's reduced workforce detail (no prompts)
  decisions.read  decisions.read        read   one behavioral decision with reviews, or list
  outbox.read     nexus.inbox.read      read   one outbox event's delivery rows and attempt log

Note on ``tasks.read``: single-task detail reading already exists in
``core/services/nexus_ops_inbox.py`` as ``task.read`` (alongside ``tasks.search``
and ``task.history``), so no duplicate operation is defined here.

INVARIANTS
  * Strictly read-only: no mutation, no DB writes, no file writes.
  * Fail-closed on unknown/missing/malformed IDs (``NOT_FOUND`` / ``INVALID_PARAMS``),
    never an empty success.
  * Defence-in-depth principal verification: every handler validates the verified
    mandate and capability even when invoked directly outside the registry gate.
  * Anti-probing on principal-scoped objects (``evidence.read``, ``outbox.read``):
    foreign IDs return the exact same ``NOT_FOUND`` refusal as nonexistent IDs.
  * Reuses authoritative services (``nexus_inbox``, ``agent_runtime_surfaces``,
    ``behavioral_decisions``, ``nexus_events.outbox``) — no parallel readers.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import replace
from pathlib import Path
from typing import Any

from core.services import agent_runtime_surfaces, behavioral_decisions, nexus_inbox
from core.services.nexus_central_gateway import UnsafeProjection, _reduce
from core.services.nexus_events import outbox as nexus_outbox
from core.services.nexus_operation_contract import Operation
from core.services.nexus_ops_repo import (
    MAX_OUTPUT_CHARS,
    OperationRefused,
    _redact_text,
)

logger = logging.getLogger(__name__)

MAX_ID_LEN = 120
MAX_DECISIONS_LIMIT = 100
DEFAULT_DECISIONS_LIMIT = 20
MAX_DECISIONS_SCAN = 500
MAX_REVIEW_LIMIT = 50
DEFAULT_REVIEW_LIMIT = 10
MAX_BODY_READ_BYTES = nexus_inbox.MAX_BODY + 4096

_SAFE_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,120}\Z")
_SAFE_FILENAME_ID = re.compile(r"^[A-Za-z0-9_-]{1,80}\Z")
_DECISION_STATUSES = frozenset({"active", "all", "paused", "revoked", "fulfilled"})


# ── authorisation & input validation ─────────────────────────────────────
def _principal(mandate: dict[str, Any] | None, capability: str) -> tuple[str, bool]:
    """Verify principal identity, active mandate state and capability fail-closed.

    Returns ``(principal_id, is_wildcard)``. The registry gate checks the
    capability first; enforcing it again here keeps direct handler calls
    fail-closed as well.
    """
    if not isinstance(mandate, dict):
        raise OperationRefused("missing active mandate", code="DENIED")
    if "state" in mandate and str(mandate.get("state") or "").strip().lower() != "active":
        raise OperationRefused("mandate is not active", code="DENIED")
    principal = str(mandate.get("principal_id") or "").strip()
    if not principal:
        raise OperationRefused("missing verified principal_id", code="DENIED")
    held = {str(c) for c in (mandate.get("capabilities") or ())}
    is_wildcard = "*" in held
    if not is_wildcard and capability not in held:
        raise OperationRefused(f"principal lacks {capability}", code="DENIED")
    return principal, is_wildcard


def _ensure_params(params: Any) -> dict[str, Any]:
    if params is None:
        return {}
    if not isinstance(params, dict):
        raise OperationRefused("params must be an object", code="INVALID_PARAMS")
    return params


def _require_id(params: dict[str, Any], key: str) -> str:
    raw = params.get(key)
    if not isinstance(raw, str):
        raise OperationRefused(f"{key} is required", code="INVALID_PARAMS")
    val = raw.strip()
    if not val or len(val) > MAX_ID_LEN or "\x00" in val or ".." in val or "/" in val or "\\" in val:
        raise OperationRefused(f"invalid {key}", code="INVALID_PARAMS")
    if not _SAFE_ID.fullmatch(val):
        raise OperationRefused(f"invalid {key}", code="INVALID_PARAMS")
    return val


def _optional_id(params: dict[str, Any], key: str) -> str | None:
    if key not in params or params.get(key) is None:
        return None
    return _require_id(params, key)


def _parse_int(
    params: dict[str, Any], key: str, *, default: int, minimum: int, maximum: int
) -> int:
    raw = params.get(key, default)
    if raw is None:
        return default
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise OperationRefused(f"{key} must be an integer", code="INVALID_PARAMS")
    if raw < minimum:
        raise OperationRefused(f"{key} must be >= {minimum}", code="INVALID_PARAMS")
    return min(raw, maximum)


def _safe_text(value: Any, *, max_chars: int = 2_000) -> str:
    """Redact credentials, URLs, emails, IPs and host paths from one text field."""
    if value is None:
        return ""
    return str(_reduce(str(value)[:max_chars]))


def _is_own_message(record: dict[str, Any], principal: str) -> bool:
    return (
        str(record.get("sender_principal") or "") == principal
        or str(record.get("recipient_principal") or "") == principal
    )


# ── evidence.read ────────────────────────────────────────────────────────
def _read_evidence_body(message_id: str) -> tuple[str | None, bool]:
    """Read an evidence body strictly inside ``nexus_inbox._root()`` and redact it."""
    if not _SAFE_FILENAME_ID.fullmatch(message_id):
        return None, False
    root = Path(nexus_inbox._root()).resolve()
    candidate = root / f"{message_id}.md"
    try:
        if candidate.is_symlink():
            return None, False
        resolved = candidate.resolve()
        if resolved.parent != root or not resolved.is_file():
            return None, False
        with resolved.open("rb") as handle:
            raw = handle.read(MAX_BODY_READ_BYTES + 1)
    except OSError:
        logger.warning("nexus_ops_reads: could not read evidence body %s", message_id, exc_info=True)
        return None, False
    decoded = raw[:MAX_BODY_READ_BYTES].decode("utf-8", errors="replace")
    return _redact_text(decoded, max_chars=MAX_OUTPUT_CHARS), True


def _evidence_read(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    """Read one evidence record owned by or addressed to the calling principal."""
    principal, is_wildcard = _principal(mandate, "nexus.evidence.read")
    p = _ensure_params(params)
    evidence_id = _require_id(p, "evidence_id")

    record = nexus_inbox._load().get(evidence_id)
    if (
        not isinstance(record, dict)
        or str(record.get("message_type") or "") != "evidence"
        or (not is_wildcard and not _is_own_message(record, principal))
    ):
        raise OperationRefused("unknown evidence record", code="NOT_FOUND")

    message_id = str(record.get("message_id") or evidence_id)
    body, body_available = _read_evidence_body(message_id)
    return {
        "evidence": {
            "evidence_id": message_id,
            "thread_id": str(record.get("thread_id") or ""),
            "sender_principal": str(record.get("sender_principal") or ""),
            "recipient_principal": str(record.get("recipient_principal") or ""),
            "message_type": str(record.get("message_type") or ""),
            "priority": str(record.get("priority") or ""),
            "summary": _safe_text(record.get("summary"), max_chars=240),
            "body": body,
            "body_available": body_available,
            "body_bytes": int(record.get("body_bytes") or 0),
            "evidence_refs": [_safe_text(ref, max_chars=200) for ref in (record.get("evidence_refs") or [])],
            "response_refs": [_safe_text(ref, max_chars=200) for ref in (record.get("response_refs") or [])],
            "correlation_id": str(record.get("correlation_id") or ""),
            "task_id": str(record.get("task_id") or ""),
            "run_id": str(record.get("run_id") or ""),
            "assignment_id": str(record.get("assignment_id") or ""),
            "reply_to": str(record.get("reply_to") or ""),
            "processing_status": str(record.get("processing_status") or ""),
            "created_at": record.get("created_at"),
        },
    }


# ── workforce.read ───────────────────────────────────────────────────────
def _project_run(run: dict[str, Any]) -> dict[str, Any]:
    return {
        "run_id": str(run.get("run_id") or ""),
        "assignment_id": str(run.get("assignment_id") or ""),
        "status": str(run.get("status") or ""),
        "execution_mode": str(run.get("execution_mode") or ""),
        "provider": str(run.get("provider") or ""),
        "model": str(run.get("model") or ""),
        "started_at": str(run.get("started_at") or ""),
        "finished_at": str(run.get("finished_at") or ""),
        "input_tokens": int(run.get("input_tokens") or 0),
        "output_tokens": int(run.get("output_tokens") or 0),
        "cost_usd": round(float(run.get("cost_usd") or 0.0), 6),
        "error_code": str(run.get("error_code") or ""),
        "error_phase": str(run.get("error_phase") or ""),
        "failure_reason": _safe_text(run.get("failure_reason"), max_chars=300),
    }


def _project_schedule(schedule: dict[str, Any]) -> dict[str, Any]:
    return {
        "schedule_id": str(schedule.get("schedule_id") or ""),
        "schedule_kind": str(schedule.get("schedule_kind") or ""),
        "next_fire_at": str(schedule.get("next_fire_at") or ""),
        "last_fire_at": str(schedule.get("last_fire_at") or ""),
        "active": bool(schedule.get("active", False)),
    }


def _workforce_read(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    """Read one agent's reduced workforce detail without prompts, messages or paths."""
    _principal(mandate, "nexus.workforce.read")
    p = _ensure_params(params)
    agent_id = _require_id(p, "agent_id")

    detail = agent_runtime_surfaces.build_agent_detail_surface(agent_id)
    if not isinstance(detail, dict) or not detail:
        raise OperationRefused("unknown agent", code="NOT_FOUND")

    runs = [
        _project_run(r)
        for r in (detail.get("runs") or [])
        if isinstance(r, dict)
    ]
    schedules = [
        _project_schedule(s)
        for s in (detail.get("schedules") or [])
        if isinstance(s, dict)
    ]
    allowed_tools = [
        str(tool) for tool in (detail.get("allowed_tools") or []) if str(tool)
    ]
    return {
        "agent": {
            "agent_id": str(detail.get("agent_id") or agent_id),
            "parent_agent_id": str(detail.get("parent_agent_id") or ""),
            "council_id": str(detail.get("council_id") or ""),
            "kind": str(detail.get("kind") or ""),
            "role": str(detail.get("role") or ""),
            "goal": _safe_text(detail.get("goal"), max_chars=400),
            "status": str(detail.get("status") or ""),
            "progress_label": str(detail.get("progress_label") or ""),
            "lane": str(detail.get("lane") or ""),
            "provider": str(detail.get("provider") or ""),
            "model": str(detail.get("model") or ""),
            "tool_policy": str(detail.get("tool_policy") or ""),
            "allowed_tools": allowed_tools,
            "persistent": bool(detail.get("persistent", False)),
            "ttl_seconds": int(detail.get("ttl_seconds") or 0),
            "budget_tokens": int(detail.get("budget_tokens") or 0),
            "tokens_burned": int(detail.get("tokens_burned") or 0),
            "max_turns": int(detail.get("max_turns") or 0),
            "turns_completed": int(detail.get("turns_completed") or 0),
            "failure_count": int(detail.get("failure_count") or 0),
            "last_error": _safe_text(detail.get("last_error"), max_chars=300),
            "policy_hash": str(detail.get("policy_hash") or ""),
            "created_at": str(detail.get("created_at") or ""),
            "updated_at": str(detail.get("updated_at") or ""),
            "completed_at": str(detail.get("completed_at") or ""),
            "expired_at": str(detail.get("expired_at") or ""),
            "run_count": len(runs),
            "message_count": int(detail.get("message_count") or 0),
            "tool_call_count": int(detail.get("tool_call_count") or 0),
            "runs": runs,
            "schedules": schedules,
        },
    }


# ── decisions.read ───────────────────────────────────────────────────────
def _project_review(review: dict[str, Any]) -> dict[str, Any]:
    return {
        "review_id": str(review.get("review_id") or ""),
        "decision_id": str(review.get("decision_id") or ""),
        "created_at": str(review.get("created_at") or ""),
        "verdict": str(review.get("verdict") or ""),
        "note": _safe_text(review.get("note"), max_chars=500) if review.get("note") else None,
        "evidence": _safe_text(review.get("evidence"), max_chars=500) if review.get("evidence") else None,
    }


def _project_decision(record: dict[str, Any], *, include_reviews: bool) -> dict[str, Any]:
    out: dict[str, Any] = {
        "decision_id": str(record.get("decision_id") or ""),
        "directive": _safe_text(record.get("directive"), max_chars=1_000),
        "rationale": _safe_text(record.get("rationale"), max_chars=1_000) if record.get("rationale") else None,
        "trigger_cue": _safe_text(record.get("trigger_cue"), max_chars=500) if record.get("trigger_cue") else None,
        "trigger_name": str(record.get("trigger_name") or "") or None,
        "status": str(record.get("status") or ""),
        "priority": int(record.get("priority") or 0),
        "created_at": str(record.get("created_at") or ""),
        "updated_at": str(record.get("updated_at") or ""),
        "last_reviewed_at": record.get("last_reviewed_at"),
        "adherence_score": record.get("adherence_score"),
        "source_record_id": record.get("source_record_id"),
        "source_type": record.get("source_type"),
        "created_by": record.get("created_by"),
        "revoked_reason": (
            _safe_text(record.get("revoked_reason"), max_chars=500)
            if record.get("revoked_reason") else None
        ),
        "revoked_evidence": (
            _safe_text(record.get("revoked_evidence"), max_chars=500)
            if record.get("revoked_evidence") else None
        ),
    }
    if include_reviews:
        out["last_fired_at"] = record.get("last_fired_at")
        out["recent_reviews"] = [
            _project_review(r)
            for r in (record.get("recent_reviews") or [])
            if isinstance(r, dict)
        ]
    return out


def _decisions_read(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    """Read one behavioral decision with reviews, or list decisions via ``behavioral_decisions``."""
    _principal(mandate, "decisions.read")
    p = _ensure_params(params)
    decision_id = _optional_id(p, "decision_id")
    review_limit = _parse_int(
        p, "review_limit", default=DEFAULT_REVIEW_LIMIT, minimum=0, maximum=MAX_REVIEW_LIMIT
    )

    if decision_id is not None:
        record = behavioral_decisions.get_decision_with_reviews(decision_id, review_limit=review_limit)
        if record is None:
            raise OperationRefused("unknown decision", code="NOT_FOUND")
        return {"decision": _project_decision(record, include_reviews=True)}

    limit = _parse_int(
        p, "limit", default=DEFAULT_DECISIONS_LIMIT, minimum=1, maximum=MAX_DECISIONS_LIMIT
    )
    raw_status = p.get("status", "active")
    if raw_status is None:
        status_filter = "active"
    elif isinstance(raw_status, str):
        status_filter = raw_status.strip().lower()
    else:
        raise OperationRefused("status must be a string", code="INVALID_PARAMS")
    if status_filter not in _DECISION_STATUSES:
        raise OperationRefused(
            f"status must be one of {sorted(_DECISION_STATUSES)}", code="INVALID_PARAMS"
        )

    if status_filter == "active":
        rows = behavioral_decisions.list_active_decisions(limit=limit)
    elif status_filter == "all":
        rows = behavioral_decisions.list_all_decisions(limit=limit)
    else:
        rows = [
            d for d in behavioral_decisions.list_all_decisions(limit=MAX_DECISIONS_SCAN)
            if str(d.get("status") or "").strip().lower() == status_filter
        ][:limit]

    return {
        "status_filter": status_filter,
        "decisions": [_project_decision(d, include_reviews=False) for d in rows],
        "count": len(rows),
    }


# ── outbox.read ──────────────────────────────────────────────────────────
def _outbox_body_fields(raw: Any) -> tuple[str, Any]:
    """Extract correlation_id and reduced payload from an outbox body string."""
    if not isinstance(raw, str) or not raw:
        return "", None
    try:
        parsed = json.loads(raw)
    except ValueError:  # non-JSON body: omit payload cleanly without hiding the delivery row
        return "", None
    correlation_id = ""
    if isinstance(parsed, dict):
        data = parsed.get("data")
        if isinstance(data, dict):
            correlation_id = str(data.get("correlation_id") or "").strip()
    try:
        reduced = _reduce(parsed)
    except UnsafeProjection:  # overly deep or unsupported payload value: drop payload, keep delivery metadata
        reduced = None
    return correlation_id, reduced


def _project_outbox_row(row: dict[str, Any]) -> dict[str, Any]:
    correlation_id, payload = _outbox_body_fields(row.get("body"))
    log_entries = []
    for entry in (row.get("log") or []):
        if not isinstance(entry, dict):
            continue
        item: dict[str, Any] = {
            "at": entry.get("at"),
            "state": entry.get("state"),
            "attempt": entry.get("attempt"),
            "http_status": entry.get("http_status"),
            "error": _safe_text(entry.get("error"), max_chars=240),
            "redelivery": int(entry.get("redelivery") or 0),
        }
        if entry.get("note"):
            item["note"] = _safe_text(entry.get("note"), max_chars=200)
        log_entries.append(item)
    return {
        "event_id": str(row.get("event_id") or ""),
        "event_name": str(row.get("event_name") or ""),
        "subscription_id": str(row.get("subscription_id") or ""),
        "state": str(row.get("state") or ""),
        "attempts": int(row.get("attempts") or 0),
        "redeliveries": int(row.get("redeliveries") or 0),
        "created_at": row.get("created_at"),
        "next_attempt_at": row.get("next_attempt_at"),
        "finished_at": row.get("finished_at"),
        "last_status": row.get("last_status"),
        "last_error": _safe_text(row.get("last_error"), max_chars=240),
        "correlation_id": correlation_id,
        "payload": payload,
        "log": log_entries,
    }


def _outbox_read(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    """Read one durable outbox event's delivery rows and attempt logs for the calling principal."""
    principal, is_wildcard = _principal(mandate, "nexus.inbox.read")
    p = _ensure_params(params)
    event_id = _require_id(p, "event_id")
    subscription_id = _optional_id(p, "subscription_id")

    rows = [
        row for row in nexus_outbox.rows_for_event(event_id)
        if isinstance(row, dict)
        and (is_wildcard or str(row.get("principal_id") or "") == principal)
        and (subscription_id is None or str(row.get("subscription_id") or "") == subscription_id)
    ]
    if not rows:
        raise OperationRefused("unknown outbox event", code="NOT_FOUND")

    rows.sort(key=lambda r: (float(r.get("created_at") or 0.0), str(r.get("subscription_id") or "")))
    deliveries = [_project_outbox_row(r) for r in rows]
    return {
        "event_id": event_id,
        "count": len(deliveries),
        "deliveries": deliveries,
    }


# ── contracts ────────────────────────────────────────────────────────────
def _op(
    operation_id: str,
    domain: str,
    summary: str,
    capability: str,
    *,
    boundary: str,
    service: str,
    evidence: str,
    params: dict[str, Any],
    required: list[str] | None = None,
    limits: dict[str, Any] | None = None,
    load: Any,
) -> Operation:
    input_schema: dict[str, Any] = {
        "type": "object",
        "properties": params,
        "additionalProperties": False,
    }
    if required:
        input_schema["required"] = required
    return Operation(
        id=operation_id,
        version="1",
        domain=domain,
        summary=summary,
        capability=capability,
        mutation=False,
        approval="none",
        object_boundary=boundary,
        service=service,
        evidence=evidence,
        input_schema=input_schema,
        output_schema={"type": "object"},
        limits=dict(limits or {}),
        status="implemented",
        load=load,
    )


def _build_operations() -> dict[str, Operation]:
    ops = [
        _op(
            "evidence.read",
            "evidence",
            "Read one evidence record owned by or addressed to the calling principal",
            "nexus.evidence.read",
            boundary="own evidence records only; body redacted; no host paths",
            service="nexus_ops_reads._evidence_read",
            evidence="evidence record with redacted body and refs",
            params={"evidence_id": {"type": "string"}},
            required=["evidence_id"],
            limits={"max_body_bytes": MAX_BODY_READ_BYTES},
            load=_evidence_read,
        ),
        _op(
            "workforce.read",
            "workforce",
            "Detailed state of one agent in the workforce pool",
            "nexus.workforce.read",
            boundary="reduced agent metadata and run summaries; no prompts, messages or credentials",
            service="nexus_ops_reads._workforce_read",
            evidence="agent registry entry plus recent runs and schedules",
            params={"agent_id": {"type": "string"}},
            required=["agent_id"],
            limits={"max_runs": 20},
            load=_workforce_read,
        ),
        _op(
            "decisions.read",
            "decisions",
            "Read one behavioral decision with reviews, or list behavioral decisions",
            "decisions.read",
            boundary="read-only view over behavioral_decisions; redacted for secrets/paths",
            service="nexus_ops_reads._decisions_read",
            evidence="behavioral decision record(s) and adherence reviews",
            params={
                "decision_id": {"type": "string"},
                "status": {"type": "string", "enum": sorted(_DECISION_STATUSES)},
                "limit": {"type": "integer", "minimum": 1, "maximum": MAX_DECISIONS_LIMIT},
                "review_limit": {"type": "integer", "minimum": 0, "maximum": MAX_REVIEW_LIMIT},
            },
            limits={"max_rows": MAX_DECISIONS_LIMIT, "max_reviews": MAX_REVIEW_LIMIT},
            load=_decisions_read,
        ),
        _op(
            "outbox.read",
            "inbox",
            "Read one durable outbox event with its delivery attempts and reduced payload",
            "nexus.inbox.read",
            boundary="own outbox events only; no signing keys or callback paths",
            service="nexus_ops_reads._outbox_read",
            evidence="outbox delivery rows with per-attempt log",
            params={
                "event_id": {"type": "string"},
                "subscription_id": {"type": "string"},
            },
            required=["event_id"],
            limits={"max_log_entries": nexus_outbox.MAX_LOG},
            load=_outbox_read,
        ),
    ]
    return {op.id: replace(op) for op in ops}


def build_operations() -> dict[str, Operation]:
    return _build_operations()


OPERATIONS: dict[str, Operation] = _build_operations()
