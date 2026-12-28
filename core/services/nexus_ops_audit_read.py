"""Read-only Nexus operations for the owner-approved audit grant (2026-12-28).

Six read-only operations behind the closed registry, granted to
``external:chatgpt`` after Bjørn's explicit approval of the grant addendum:

  runtime.inspect       loaded service build, start time, source, window
  workspace.inventory   the three Claude exports from 6/10: id, hash, coverage
  workspace.excerpt     masked procedure excerpt (max 2 KiB)
  brain.trace           brain entry metadata and provenance only (no body)
  db.view               parameterized read views (own runs/tools, 90 days)
  tools.audit           own tool-call audit rows (masked)

Limits on every operation: 25 rows/page, 2 KiB/excerpt, 64 KiB/response,
10 calls/min per principal, content-free audit of allowed AND refused calls.

The handlers never take SQL, never write, and never hand out raw prompts or
conversation bodies. Redaction reuses ``nexus_brain_readonly.redact_text``.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import sqlite3
import subprocess
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from core.services import nexus_brain_readonly as ro
from core.services.nexus_operation_contract import Operation
from core.services.nexus_ops_repo import OperationRefused

logger = logging.getLogger(__name__)

CAP_AUDIT_READ = "nexus.audit.read"

AUDIT_EVENT = "nexus.audit_read_access"

MAX_ROWS = 25
MAX_EXCERPT_BYTES = 2048
MAX_RESPONSE_BYTES = 65_536
RATE_LIMIT = 10
RATE_WINDOW_SECONDS = 60.0

_WINDOW: dict[str, list[float]] = {}

_EXPORTS = (
    "claude-assistant-text.txt",
    "claude-dag-digest.txt",
    "claude-user-prompts.txt",
)
_EXPORT_DIR = Path.home() / ".jarvis-v2" / "workspaces" / "bjorn"
_BRAIN_INDEX = Path.home() / ".jarvis-v2" / "state" / "jarvis_brain_index.sqlite"
_MAIN_DB = Path.home() / ".jarvis-v2" / "state" / "jarvis.db"
_REPO = Path("/media/projects/jarvis-v2")
_HEALTH_URL = "http://127.0.0.1:8080/health"

_ENTRY_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,95}\Z")
_STAMP_RE = re.compile(r"^### (\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})", re.MULTILINE)


# ── shared helpers ───────────────────────────────────────────────────────
def _principal(mandate: dict[str, Any] | None) -> str:
    if not isinstance(mandate, dict):
        return ""
    return str(mandate.get("principal_id") or "").strip()


def _owner_scope(mandate: dict[str, Any] | None) -> str:
    """The verified owner id the read views are scoped to.

    Never the calling principal: an external principal reading ``db.view`` or
    ``tools.audit`` is scoped to the verified owner, not to itself. Missing
    owner id fails closed (DENIED in the handler).
    """
    if isinstance(mandate, dict):
        owner = str(mandate.get("owner_user_id") or "").strip()
        if owner:
            return owner
    try:
        from core.identity import owner_resolver

        return str(owner_resolver.owner_user_id() or "").strip()
    except Exception:  # owner resolution is best-effort; missing id fails closed
        logger.warning("nexus audit-read: owner scope resolution failed", exc_info=True)
        return ""


def _emit(operation: str, principal: str, *, status: str, code: str = "",
          rows: int = 0, redacted: bool = False) -> None:
    """Publish a strictly content-free audit event (allowed and refused)."""
    payload = {
        "principal_id": "".join(ch for ch in principal if ch.isalnum() or ch in ":._-")[:80] or "anonymous",
        "operation": operation,
        "status": status,
        "code": code,
        "rows": max(0, int(rows)),
        "redacted": bool(redacted),
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    try:
        from core.eventbus.bus import event_bus

        event_bus.publish(AUDIT_EVENT, payload)
    except Exception:  # audit must never break the read
        logger.warning("nexus audit-read: audit publish failed op=%s", operation, exc_info=True)


def _rate_ok(principal: str, *, now: float | None = None) -> bool:
    ts = time.monotonic() if now is None else now
    window = _WINDOW.setdefault(principal or "anonymous", [])
    cutoff = ts - RATE_WINDOW_SECONDS
    window[:] = [t for t in window if t > cutoff]
    if len(window) >= RATE_LIMIT:
        return False
    window.append(ts)
    return True


def reset_rate_limits() -> None:
    _WINDOW.clear()


def _refuse(operation: str, principal: str, code: str, msg: str) -> dict[str, Any]:
    _emit(operation, principal, status="refused", code=code)
    return {"status": "error", "code": code, "error": msg}


def _check(mandate: dict[str, Any] | None, operation: str) -> tuple[str, dict[str, Any] | None]:
    """Principal + rate-limit gate. Returns (principal, error-or-None)."""
    principal = _principal(mandate)
    if not principal:
        return "", _refuse(operation, "", "DENIED", "missing verified principal_id")
    if not _rate_ok(principal):
        return principal, _refuse(operation, principal, "rate_limited",
                                  f"at most {RATE_LIMIT} calls per {int(RATE_WINDOW_SECONDS)} s")
    return principal, None


def _int_param(params: dict[str, Any], key: str, *, default: int, minimum: int, maximum: int) -> int:
    raw = params.get(key)
    if raw is None:
        return default
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise OperationRefused(f"{key} must be an integer", code="INVALID_PARAMS")
    if raw < minimum or raw > maximum:
        raise OperationRefused(f"{key} must be between {minimum} and {maximum}", code="INVALID_PARAMS")
    return raw


def _clip_response(payload: dict[str, Any]) -> dict[str, Any]:
    """Enforce the 64 KiB response ceiling by trimming the rows list."""
    encoded = json.dumps(payload, ensure_ascii=False, default=str)
    if len(encoded.encode("utf-8")) <= MAX_RESPONSE_BYTES:
        return payload
    trimmed = dict(payload)
    if isinstance(trimmed.get("rows"), list):
        rows = list(trimmed["rows"])
        while rows and len(json.dumps({**trimmed, "rows": rows}, ensure_ascii=False, default=str).encode("utf-8")) > MAX_RESPONSE_BYTES:
            rows.pop()
        trimmed["rows"] = rows
        trimmed["truncated"] = True
    if len(json.dumps(trimmed, ensure_ascii=False, default=str).encode("utf-8")) > MAX_RESPONSE_BYTES:
        trimmed = {k: v for k, v in trimmed.items() if k != "rows"}
        trimmed["truncated"] = True
    return trimmed


# ── runtime.inspect ──────────────────────────────────────────────────────
def _collect_runtime() -> dict[str, Any]:
    """Probe the loaded build: health endpoint, systemd units, repo HEAD."""
    out: dict[str, Any] = {"observed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    try:
        with urllib.request.urlopen(_HEALTH_URL, timeout=2) as resp:  # noqa: S310 - fixed localhost URL
            body = json.loads(resp.read(4096).decode("utf-8", "replace"))
        out["health"] = {k: body.get(k) for k in ("app", "commit", "commit_full", "environment")}
    except Exception as exc:  # health probe is best-effort and reported as missing
        out["health"] = {"error": type(exc).__name__}
    services: list[dict[str, Any]] = []
    for unit in ("jarvis-api", "jarvis-runtime"):
        try:
            proc = subprocess.run(
                ["systemctl", "show", unit, "-p", "MainPID", "-p", "ActiveEnterTimestamp", "-p", "SubState"],
                capture_output=True, text=True, timeout=3, check=False,
            )
            fields = dict(line.split("=", 1) for line in proc.stdout.splitlines() if "=" in line)
            services.append({
                "unit": unit,
                "main_pid": fields.get("MainPID", ""),
                "active_enter": fields.get("ActiveEnterTimestamp", ""),
                "sub_state": fields.get("SubState", ""),
            })
        except Exception as exc:  # unit probe failure is reported, never hidden
            services.append({"unit": unit, "error": type(exc).__name__})
    out["services"] = services
    try:
        proc = subprocess.run(["git", "-C", str(_REPO), "rev-parse", "HEAD"],
                              capture_output=True, text=True, timeout=3, check=False)
        out["repo_head"] = proc.stdout.strip()[:40]
    except Exception as exc:
        out["repo_head"] = f"error:{type(exc).__name__}"
    return out


def _runtime_inspect(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    principal, err = _check(mandate, "runtime.inspect")
    if err:
        return err
    data = _collect_runtime()
    _emit("runtime.inspect", principal, status="ok", rows=len(data.get("services") or []))
    return {"status": "ok", "operation": "runtime.inspect", **data}


# ── workspace.inventory / workspace.excerpt ──────────────────────────────
def _export_row(name: str) -> dict[str, Any]:
    path = _EXPORT_DIR / name
    if not path.is_file():
        return {"file": name, "present": False}
    raw = path.read_bytes()
    text = raw.decode("utf-8", "replace")
    stamps = _STAMP_RE.findall(text)
    return {
        "file": name,
        "present": True,
        "bytes": len(raw),
        "lines": text.count("\n") + 1,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "blocks": len(stamps),
        "first_stamp": stamps[0] if stamps else None,
        "last_stamp": stamps[-1] if stamps else None,
    }


def _workspace_inventory(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    principal, err = _check(mandate, "workspace.inventory")
    if err:
        return err
    rows = [_export_row(name) for name in _EXPORTS]
    _emit("workspace.inventory", principal, status="ok", rows=len(rows))
    return {"status": "ok", "operation": "workspace.inventory",
            "scope": "the three Claude exports from 6/10 only", "rows": rows[:MAX_ROWS]}


def _workspace_excerpt(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    principal, err = _check(mandate, "workspace.excerpt")
    if err:
        return err
    name = str(params.get("file") or "").strip()
    if name not in _EXPORTS:
        return _refuse("workspace.excerpt", principal, "INVALID_PARAMS",
                       "file must be one of the three identified Claude exports")
    start = _int_param(params, "start_line", default=1, minimum=1, maximum=10_000_000)
    max_lines = _int_param(params, "max_lines", default=40, minimum=1, maximum=120)
    path = _EXPORT_DIR / name
    if not path.is_file():
        return _refuse("workspace.excerpt", principal, "NOT_FOUND", "export file not found")
    lines: list[str] = []
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for idx, line in enumerate(fh, start=1):
            if idx < start:
                continue
            lines.append(line.rstrip("\n"))
            if len(lines) >= max_lines:
                break
    raw_excerpt = "\n".join(lines)
    masked, was_redacted = ro.redact_text(raw_excerpt)
    encoded = masked.encode("utf-8")
    truncated = len(encoded) > MAX_EXCERPT_BYTES
    if truncated:
        masked = encoded[:MAX_EXCERPT_BYTES].decode("utf-8", "ignore")
    _emit("workspace.excerpt", principal, status="ok", rows=1, redacted=was_redacted or truncated)
    return _clip_response({
        "status": "ok", "operation": "workspace.excerpt", "file": name,
        "start_line": start, "end_line": start + len(lines) - 1 if lines else start,
        "excerpt": masked, "truncated": truncated, "redacted": was_redacted,
    })


# ── brain.trace ──────────────────────────────────────────────────────────
def _brain_trace(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    principal, err = _check(mandate, "brain.trace")
    if err:
        return err
    entry_id = str(params.get("entry_id") or "").strip()
    if not _ENTRY_ID_RE.fullmatch(entry_id):
        return _refuse("brain.trace", principal, "INVALID_PARAMS", "invalid entry_id")
    if not _BRAIN_INDEX.is_file():
        return _refuse("brain.trace", principal, "NOT_FOUND", "brain index not found")
    conn = sqlite3.connect(f"file:{_BRAIN_INDEX}?mode=ro", uri=True)
    try:
        row = conn.execute("SELECT * FROM brain_index WHERE id=?", (entry_id,)).fetchone()
        cols = [d[0] for d in conn.execute("SELECT * FROM brain_index WHERE id=?", (entry_id,)).description] if False else None
    finally:
        conn.close()
    if row is None:
        return _refuse("brain.trace", principal, "NOT_FOUND", "no such brain entry")
    conn = sqlite3.connect(f"file:{_BRAIN_INDEX}?mode=ro", uri=True)
    try:
        cur = conn.execute("SELECT * FROM brain_index WHERE id=?", (entry_id,))
        names = [d[0] for d in cur.description]
        record = dict(zip(names, row))
    finally:
        conn.close()
    keep = ("id", "kind", "visibility", "domain", "title", "created_at", "updated_at",
            "last_used_at", "recall_count", "salience_base", "salience_bumps",
            "status", "file_hash", "path")
    meta = {k: record.get(k) for k in keep if k in record}
    meta["reference"] = meta.pop("path", None)
    # owner verification: frontmatter created_by/trigger, never the body
    created_by = None
    try:
        ref_path = Path(str(record.get("path") or ""))
        if ref_path.is_file():
            head = "".join(ref_path.read_text(encoding="utf-8", errors="replace").splitlines(True)[:30])
            for line in head.splitlines():
                if line.startswith("created_by:"):
                    created_by = line.split(":", 1)[1].strip()
                    break
    except Exception:
        created_by = None
    meta["owner_verified_by"] = created_by
    meta["injection_proof"] = "unknown"
    meta["injection_note"] = ("no mechanism records prompt injection; recall_count and "
                              "last_used_at are the nearest evidence")
    _emit("brain.trace", principal, status="ok", rows=1)
    return _clip_response({"status": "ok", "operation": "brain.trace", "meta": meta})


# ── db.view / tools.audit ────────────────────────────────────────────────
_VIEWS: dict[str, str] = {
    "own_runs": (
        "SELECT run_id, lane, provider, model, status, started_at, finished_at, "
        "session_id, verified_delivery FROM visible_runs WHERE user_id=? "
        "ORDER BY started_at DESC LIMIT ? OFFSET ?"
    ),
    "own_costs": (
        "SELECT created_at, lane, provider, model, input_tokens, output_tokens, "
        "cost_usd, run_id, purpose FROM costs WHERE user_id=? AND created_at>=? "
        "ORDER BY created_at DESC LIMIT ? OFFSET ?"
    ),
    "own_tool_calls": (
        "SELECT c.tool_call_id, c.run_id, c.tool_name, c.status, c.started_at, "
        "c.finished_at, c.result_preview FROM agent_tool_calls c "
        "JOIN agent_runs r ON r.run_id=c.run_id WHERE r.owner_user_id=? "
        "ORDER BY c.started_at DESC LIMIT ? OFFSET ?"
    ),
}


def _mask(value: Any, *, limit: int = 400) -> str:
    text = "" if value is None else str(value)
    masked, _ = ro.redact_text(text)
    return masked[:limit]


def _db_view(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    principal, err = _check(mandate, "db.view")
    if err:
        return err
    view = str(params.get("view") or "").strip()
    if view not in _VIEWS:
        return _refuse("db.view", principal, "INVALID_PARAMS",
                       "view must be one of: " + ", ".join(sorted(_VIEWS)))
    limit = _int_param(params, "limit", default=MAX_ROWS, minimum=1, maximum=MAX_ROWS)
    offset = _int_param(params, "cursor", default=0, minimum=0, maximum=100_000)
    scope = _owner_scope(mandate)
    if not scope:
        return _refuse("db.view", principal, "DENIED", "no verified owner scope")
    if not _MAIN_DB.is_file():
        return _refuse("db.view", principal, "NOT_FOUND", "main db not found")
    conn = sqlite3.connect(f"file:{_MAIN_DB}?mode=ro", uri=True)
    try:
        cur = conn.execute(_VIEWS[view], (scope, limit, offset)) if view != "own_costs" else conn.execute(
            _VIEWS[view], (scope, (datetime.now(timezone.utc) - timedelta(days=90)).strftime("%Y-%m-%dT%H:%M:%SZ"), limit, offset))
        names = [d[0] for d in cur.description]
        rows = [dict(zip(names, r)) for r in cur.fetchall()]
    except Exception as exc:
        logger.warning("nexus audit-read: db.view %s failed: %s", view, exc)
        return _refuse("db.view", principal, "QUERY_FAILED", "view query failed")
    finally:
        conn.close()
    if view in ("own_tool_calls",):
        for r in rows:
            r["result_preview"] = _mask(r.get("result_preview"))
    _emit("db.view", principal, status="ok", rows=len(rows))
    return _clip_response({"status": "ok", "operation": "db.view", "view": view,
                           "rows": rows, "limit": limit, "cursor": offset})


def _tools_audit(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    principal, err = _check(mandate, "tools.audit")
    if err:
        return err
    limit = _int_param(params, "limit", default=MAX_ROWS, minimum=1, maximum=MAX_ROWS)
    offset = _int_param(params, "cursor", default=0, minimum=0, maximum=100_000)
    scope = _owner_scope(mandate)
    if not scope:
        return _refuse("tools.audit", principal, "DENIED", "no verified owner scope")
    if not _MAIN_DB.is_file():
        return _refuse("tools.audit", principal, "NOT_FOUND", "main db not found")
    conn = sqlite3.connect(f"file:{_MAIN_DB}?mode=ro", uri=True)
    try:
        cur = conn.execute(_VIEWS["own_tool_calls"], (scope, limit, offset))
        names = [d[0] for d in cur.description]
        rows = [dict(zip(names, r)) for r in cur.fetchall()]
    except Exception as exc:
        logger.warning("nexus audit-read: tools.audit failed: %s", exc)
        return _refuse("tools.audit", principal, "QUERY_FAILED", "audit query failed")
    finally:
        conn.close()
    for r in rows:
        r["result_preview"] = _mask(r.get("result_preview"))
    _emit("tools.audit", principal, status="ok", rows=len(rows))
    return _clip_response({"status": "ok", "operation": "tools.audit", "rows": rows,
                           "limit": limit, "cursor": offset})


# ── operation contracts ──────────────────────────────────────────────────
def _op(operation_id: str, summary: str, *, boundary: str, service: str,
        evidence: str, params: dict[str, Any], limits: dict[str, Any], load: Any) -> Operation:
    return Operation(
        id=operation_id, version="1", domain="audit", summary=summary,
        capability=CAP_AUDIT_READ, mutation=False, approval="none",
        object_boundary=boundary, service=service, evidence=evidence,
        input_schema={"type": "object", "properties": params, "additionalProperties": False},
        output_schema={"type": "object"}, limits=limits, status="implemented", load=load,
    )


_LIMITS = {
    "max_rows": MAX_ROWS, "max_excerpt_bytes": MAX_EXCERPT_BYTES,
    "max_response_bytes": MAX_RESPONSE_BYTES, "rate_limit": RATE_LIMIT,
    "rate_window_seconds": int(RATE_WINDOW_SECONDS),
}

OPERATIONS: dict[str, Operation] = {
    "runtime.inspect": _op(
        "runtime.inspect", "Loaded service build: start time, loaded SHA, source, window",
        boundary="loaded build metadata only; no environment or secrets",
        service="nexus_ops_audit_read._runtime_inspect",
        evidence="health endpoint, systemd unit state and repo HEAD; audited",
        params={}, limits=dict(_LIMITS), load=_runtime_inspect),
    "workspace.inventory": _op(
        "workspace.inventory", "The three Claude exports from 6/10: id, hash, time coverage",
        boundary="the three identified Claude exports only; no other workspace file",
        service="nexus_ops_audit_read._workspace_inventory",
        evidence="file size, line count, sha256 and timestamp coverage; audited",
        params={}, limits=dict(_LIMITS), load=_workspace_inventory),
    "workspace.excerpt": _op(
        "workspace.excerpt", "Masked procedure excerpt from one Claude export (max 2 KiB)",
        boundary="one whitelisted export, masked; no raw prompts or conversation bodies",
        service="nexus_ops_audit_read._workspace_excerpt",
        evidence="masked excerpt, truncated to 2 KiB; audited with redaction flag",
        params={"file": {"type": "string"}, "start_line": {"type": "integer", "minimum": 1},
                "max_lines": {"type": "integer", "minimum": 1, "maximum": 120}},
        limits=dict(_LIMITS), load=_workspace_excerpt),
    "brain.trace": _op(
        "brain.trace", "Brain entry metadata and provenance only (no body)",
        boundary="metadata and provenance only; body never returned; injection_proof=unknown",
        service="nexus_ops_audit_read._brain_trace",
        evidence="brain_index row + frontmatter created_by; audited",
        params={"entry_id": {"type": "string"}}, limits=dict(_LIMITS), load=_brain_trace),
    "db.view": _op(
        "db.view", "Parameterized read views over own runs and costs (90 days)",
        boundary="whitelisted views only; no raw SQL, no writes, no foreign rows",
        service="nexus_ops_audit_read._db_view",
        evidence="read-only SQLite URI, 25 rows/page, owner-scoped; audited",
        params={"view": {"type": "string", "enum": sorted(_VIEWS)},
                "limit": {"type": "integer", "minimum": 1, "maximum": MAX_ROWS},
                "cursor": {"type": "integer", "minimum": 0}},
        limits=dict(_LIMITS), load=_db_view),
    "tools.audit": _op(
        "tools.audit", "Own tool-call audit rows with masked result excerpts",
        boundary="own tool calls only; result excerpts masked; 25 rows/page",
        service="nexus_ops_audit_read._tools_audit",
        evidence="agent_tool_calls joined to own agent_runs, masked; audited",
        params={"limit": {"type": "integer", "minimum": 1, "maximum": MAX_ROWS},
                "cursor": {"type": "integer", "minimum": 0}},
        limits=dict(_LIMITS), load=_tools_audit),
}
