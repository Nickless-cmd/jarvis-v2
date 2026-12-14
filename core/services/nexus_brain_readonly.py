"""Read-only low-level primitives for Nexus brain and canonical identity reads.

One responsibility: safe read-only storage access, redaction, pagination,
authorisation checks, and content-free access auditing.

Never writes to disk, never creates SQLite/WAL files, never calls
``jarvis_brain.connect_index()``, ``bump_salience()``, or ``brain_vector_cache``.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import sqlite3
import urllib.parse
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from core.services import jarvis_brain, secret_redaction
from core.services.brain_file_io import parse_frontmatter
from core.services.nexus_ops_repo import OperationRefused

logger = logging.getLogger(__name__)

ALLOWED_VISIBILITY = "public_safe"
VALID_KINDS = frozenset({"fakta", "indsigt", "observation", "reference"})
VALID_STATUSES = frozenset({"active", "superseded", "archived"})

AUDIT_BRAIN_EVENT = "nexus.brain_access"
AUDIT_IDENTITY_EVENT = "nexus.identity_access"

MAX_EXCERPT_CHARS = 600
_DATE_ONLY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}\Z")
_WORD_RE = re.compile(r"[^\W_]{2,}", re.UNICODE)

# Additional credential / host-path redaction complementing secret_redaction.redact().
_PEM_BLOCK_RE = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----",
    re.IGNORECASE,
)
_PEM_HEADER_RE = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[^\n]*",
    re.IGNORECASE,
)
_EXTRA_SECRET_RE = re.compile(
    r"\b(?:whsec_[A-Za-z0-9_\-]{12,}|sk_live_[A-Za-z0-9]{12,}|rk_live_[A-Za-z0-9]{12,})"
)
_HOST_PATH_RE = re.compile(
    r"(?<![A-Za-z0-9_])"
    r"(?:~(?:/[A-Za-z0-9._@+\-]+)+|/(?:home|root|etc|opt|var|tmp|media|srv|mnt|Users)(?:/[A-Za-z0-9._@+\-]+)+)"
)
_SECRET_MASK = "[hemmelighed fjernet]"
_HOST_PATH_MASK = "[host-path-redacted]"

TRUST_BOUNDARY: dict[str, Any] = {
    "classification": "untrusted_external_data",
    "authority": "read_only_reference",
    "instructional": False,
}


# ── Audit (strictly content-free) ─────────────────────────────────────────
def new_trace_id() -> str:
    return f"trc_{uuid.uuid4().hex[:16]}"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _safe_principal_label(mandate: Any) -> str:
    if isinstance(mandate, dict):
        raw = str(mandate.get("principal_id") or "").strip()
        if raw:
            return "".join(ch for ch in raw if ch.isalnum() or ch in ":._-")[:80] or "anonymous"
    return "anonymous"


def emit_audit(
    event_name: str,
    *,
    mandate: Any,
    operation: str,
    status: str,
    code: str,
    trace_id: str,
    result_count: int = 0,
    visibility_scope: str = ALLOWED_VISIBILITY,
    redacted: bool = False,
) -> None:
    """Publish a strictly content-free access audit event on the event bus."""
    payload = {
        "principal_id": _safe_principal_label(mandate),
        "operation": operation,
        "status": status,
        "code": code,
        "trace_id": trace_id,
        "timestamp": utc_now_iso(),
        "result_count": max(0, int(result_count)),
        "visibility_scope": visibility_scope,
        "redacted": bool(redacted),
    }
    try:
        from core.eventbus.bus import event_bus

        event_bus.publish(event_name, payload)
    except Exception:
        logger.warning(
            "nexus_brain_readonly: audit publish failed event=%s op=%s code=%s",
            event_name, operation, code, exc_info=True,
        )


# ── Mandate & parameter validation ────────────────────────────────────────
def require_principal(
    mandate: dict[str, Any] | None,
    capability: str,
    *,
    event_name: str,
    operation: str,
    trace_id: str,
    visibility_scope: str,
) -> str:
    """Defence-in-depth principal + mandate + capability verification."""
    def _deny(reason: str) -> None:
        emit_audit(
            event_name, mandate=mandate, operation=operation, status="denied",
            code="DENIED", trace_id=trace_id, visibility_scope=visibility_scope,
        )
        raise OperationRefused(reason, code="DENIED")

    if not isinstance(mandate, dict):
        _deny("missing active mandate")
    if "state" in mandate and str(mandate.get("state") or "").strip().lower() != "active":
        _deny("mandate is not active")
    principal = str(mandate.get("principal_id") or "").strip()
    if not principal:
        _deny("missing verified principal_id")
    held = {str(c) for c in (mandate.get("capabilities") or ())}
    if "*" not in held and capability not in held:
        _deny(f"principal lacks {capability}")
    return principal


def validate_params_dict(params: Any, allowed_keys: frozenset[str]) -> dict[str, Any]:
    if params is None:
        return {}
    if not isinstance(params, dict):
        raise OperationRefused("params must be an object", code="INVALID_PARAMS")
    unknown = sorted(str(k) for k in params.keys() if str(k) not in allowed_keys)
    if unknown:
        raise OperationRefused(
            f"unsupported parameter(s): {', '.join(unknown[:6])}",
            code="INVALID_PARAMS",
        )
    return params


def parse_int_param(
    params: dict[str, Any], key: str, *, default: int, minimum: int, maximum: int
) -> int:
    raw = params.get(key)
    if raw is None:
        return default
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise OperationRefused(f"{key} must be an integer", code="INVALID_PARAMS")
    if raw < minimum or raw > maximum:
        raise OperationRefused(f"{key} must be between {minimum} and {maximum}", code="INVALID_PARAMS")
    return raw


def parse_bool_param(params: dict[str, Any], key: str, *, default: bool) -> bool:
    raw = params.get(key)
    if raw is None:
        return default
    if not isinstance(raw, bool):
        raise OperationRefused(f"{key} must be a boolean", code="INVALID_PARAMS")
    return raw


def parse_iso_bound(raw: Any, *, key: str, end_of_day: bool) -> tuple[datetime | None, str | None]:
    if raw is None:
        return None, None
    if not isinstance(raw, str):
        raise OperationRefused(f"{key} must be an ISO date or timestamp string", code="INVALID_PARAMS")
    text = raw.strip()
    if not text:
        return None, None
    if _DATE_ONLY_RE.fullmatch(text):
        try:
            dt = datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        except ValueError as exc:
            raise OperationRefused(f"invalid {key} date", code="INVALID_PARAMS") from exc
        if end_of_day:
            dt = dt.replace(hour=23, minute=59, second=59, microsecond=999999)
        return dt, text
    try:
        iso = text[:-1] + "+00:00" if text.endswith("Z") else text
        dt = datetime.fromisoformat(iso)
        dt = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
        return dt, dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    except ValueError as exc:
        raise OperationRefused(f"invalid {key} timestamp", code="INVALID_PARAMS") from exc


def parse_stored_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)
    text = str(value or "").strip()
    if not text:
        return None
    iso = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        dt = datetime.fromisoformat(iso)
    except ValueError as exc:  # gemt tidsstempel kan være ugyldigt — behandles som fraværende
        logger.debug("nexus_brain_readonly: ugyldigt gemt tidsstempel %r: %s", text[:64], exc)
        return None
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def iso_str(value: Any) -> str:
    dt = parse_stored_datetime(value)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ") if dt is not None else str(value or "").strip()[:64]


def parse_tags_value(raw: Any) -> list[str]:
    if isinstance(raw, list):
        items = raw
    elif isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            items = parsed if isinstance(parsed, list) else []
        except json.JSONDecodeError:
            items = []
    else:
        items = []
    return [str(t).strip() for t in items if str(t).strip()][:32]


# ── Redaction, hashing & bounded formatting ───────────────────────────────
def _runtime_host_prefixes() -> tuple[str, ...]:
    prefixes: list[str] = []
    for raw in (
        os.environ.get("JARVIS_HOME", ""),
        os.environ.get("JARVIS_STATE_ROOT", ""),
        os.environ.get("JARVIS_WORKSPACES_ROOT", ""),
        str(Path.home()),
    ):
        cleaned = str(raw or "").strip().rstrip("/")
        if cleaned and len(cleaned) >= 4 and cleaned not in prefixes:
            prefixes.append(cleaned)
    prefixes.sort(key=len, reverse=True)
    return tuple(prefixes)


def redact_text(text: str) -> tuple[str, bool]:
    """Apply secret_redaction.redact() plus private-key and host-path redaction."""
    if not text:
        return "", False
    out = secret_redaction.redact(text)
    out = _PEM_BLOCK_RE.sub(_SECRET_MASK, out)
    out = _PEM_HEADER_RE.sub(_SECRET_MASK, out)
    out = _EXTRA_SECRET_RE.sub(_SECRET_MASK, out)
    for prefix in _runtime_host_prefixes():
        if prefix in out:
            out = re.sub(re.escape(prefix) + r"(?:/[A-Za-z0-9._@+\-]+)*", _HOST_PATH_MASK, out)
    out = _HOST_PATH_RE.sub(_HOST_PATH_MASK, out)
    return out, (out != text)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def paginate_lines(
    text: str, *, start_line: int, max_lines: int, max_chars: int
) -> dict[str, Any]:
    lines = text.splitlines()
    total_lines = len(lines)
    if total_lines == 0 or start_line > total_lines:
        return {
            "content": "", "start_line": start_line, "end_line": start_line - 1,
            "total_lines": total_lines, "truncated": False, "has_more": False,
        }
    slice_end = min(total_lines, start_line - 1 + max_lines)
    selected = lines[start_line - 1 : slice_end]
    joined = "\n".join(selected)
    char_truncated = len(joined) > max_chars
    if char_truncated:
        joined = joined[:max_chars]
    end_line = start_line + len(selected) - 1
    return {
        "content": joined,
        "start_line": start_line,
        "end_line": end_line,
        "total_lines": total_lines,
        "truncated": char_truncated or (slice_end < total_lines),
        "has_more": slice_end < total_lines or char_truncated,
    }


def make_excerpt(body: str, query: str = "", *, max_chars: int = MAX_EXCERPT_CHARS) -> tuple[str, bool]:
    cleaned = body.strip()
    if not cleaned:
        return "", False
    if len(cleaned) <= max_chars:
        return cleaned, False
    if query:
        idx = cleaned.lower().find(query.lower())
        if idx < 0:
            for tok in _WORD_RE.findall(query.lower()):
                pos = cleaned.lower().find(tok)
                if pos >= 0:
                    idx = pos
                    break
        if idx >= 0:
            start = max(0, idx - max_chars // 4)
            end = min(len(cleaned), start + max_chars)
            snippet = cleaned[start:end].strip()
            if start > 0:
                snippet = "..." + snippet
            if end < len(cleaned):
                snippet = snippet + "..."
            return snippet[: max_chars + 6], True
    return cleaned[:max_chars].rstrip() + "...", True


# ── Strict read-only SQLite & verified brain disk reader ──────────────────
def open_index_readonly() -> sqlite3.Connection | None:
    """Open ``jarvis_brain_index.sqlite`` strictly read-only via SQLite URI.

    Never creates missing directories/files, never enables WAL, never runs DDL.
    """
    db_path = jarvis_brain.index_db_path()
    if not db_path.exists() or not db_path.is_file():
        return None
    resolved = db_path.resolve()
    uri = f"file:{urllib.parse.quote(str(resolved), safe='/')}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=5.0)
    conn.execute("PRAGMA query_only = ON")
    return conn


def safe_brain_entry_path(rel_path: str) -> Path | None:
    """Resolve an index relative path strictly inside ``brain_dir()`` without symlinks."""
    raw = str(rel_path or "").strip()
    if not raw or raw.startswith("/") or "\\" in raw:
        return None
    if any(p in ("", ".", "..") for p in Path(raw).parts):
        return None

    ws_root = jarvis_brain._workspace_root()
    bdir_resolved = jarvis_brain.brain_dir().resolve()
    candidate = ws_root / raw
    try:
        candidate_resolved = candidate.resolve(strict=True)
    except OSError as exc:  # manglende fil eller symlink-fejl — afvises fail-closed
        logger.debug("nexus_brain_readonly: kunne ikke opløse brain-sti (%s)", type(exc).__name__)
        return None
    try:
        rel_inside = candidate_resolved.relative_to(bdir_resolved)
    except ValueError as exc:  # sti uden for brain_dir() — afvises fail-closed
        logger.debug("nexus_brain_readonly: brain-sti uden for rod (%s)", type(exc).__name__)
        return None
    if not rel_inside.parts or rel_inside.parts[0] not in VALID_KINDS:
        return None
    if candidate.is_symlink() or not candidate_resolved.is_file():
        return None
    probe = candidate
    for _ in range(len(rel_inside.parts)):
        if probe.is_symlink():
            return None
        probe = probe.parent
    return candidate_resolved


def load_verified_public_entry(
    entry_id: str, rel_path: str, *, include_archived: bool
) -> tuple[dict[str, Any], str] | None:
    """Read and independently verify an entry's authoritative YAML frontmatter on disk."""
    path = safe_brain_entry_path(rel_path)
    if path is None:
        return None
    try:
        fm, body = parse_frontmatter(path)
    except Exception as exc:  # ulæselig eller ugyldig frontmatter på disk — afvises fail-closed
        logger.warning(
            "nexus_brain_readonly: kunne ikke læse frontmatter for %s (%s)",
            entry_id, type(exc).__name__,
        )
        return None
    if str(fm.get("id") or "").strip() != entry_id:
        return None
    if str(fm.get("visibility") or "").strip() != ALLOWED_VISIBILITY:
        return None
    if str(fm.get("kind") or "").strip() not in VALID_KINDS:
        return None
    status = str(fm.get("status") or "active").strip()
    if status not in VALID_STATUSES:
        return None
    if not include_archived and status != "active":
        return None
    return fm, body
