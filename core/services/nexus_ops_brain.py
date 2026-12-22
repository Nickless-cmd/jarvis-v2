"""Read-only Nexus operations for Jarvis Brain and canonical identity files.

OPERATIONS
  brain.search   nexus.brain.read     read   bounded search over public_safe brain entries
  brain.read     nexus.brain.read     read   read one public_safe brain entry by id
  identity.read  nexus.identity.read  read   read canonical shared/IDENTITY.md and/or SOUL.md

Low-level read-only SQLite URI access, disk frontmatter verification, redaction,
and content-free auditing live in ``core/services/nexus_brain_readonly.py``.
"""
from __future__ import annotations

import logging
import math
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from core.runtime.workspace_paths import shared_dir
from core.services import jarvis_brain, nexus_brain_readonly as ro
from core.services.nexus_brain_readonly import (
    ALLOWED_VISIBILITY,
    AUDIT_BRAIN_EVENT,
    AUDIT_IDENTITY_EVENT,
    MAX_EXCERPT_CHARS,
    TRUST_BOUNDARY,
    VALID_KINDS,
    VALID_STATUSES,
)
from core.services.nexus_operation_contract import Operation
from core.services.nexus_ops_repo import OperationRefused

logger = logging.getLogger(__name__)

CAP_BRAIN_READ = "nexus.brain.read"
CAP_IDENTITY_READ = "nexus.identity.read"

SEARCH_MODES = frozenset({"hybrid", "semantic", "text"})
IDENTITY_DOCUMENT_CHOICES = frozenset({"IDENTITY.md", "SOUL.md", "both"})
CANONICAL_IDENTITY_FILES = ("IDENTITY.md", "SOUL.md")

DEFAULT_SEARCH_LIMIT = 5
MAX_SEARCH_LIMIT = 20
MAX_SEARCH_OFFSET = 100
DEFAULT_MIN_COSINE = 0.5
MIN_ALLOWED_COSINE = 0.5
MAX_QUERY_CHARS = 500
MAX_DOMAIN_CHARS = 80
MAX_TAGS = 10
MAX_TAG_CHARS = 64
MAX_SCAN_CANDIDATES = 5000

DEFAULT_READ_MAX_LINES = 120
MAX_READ_LINES = 200
MAX_READ_CHARS = 8_000
MAX_IDENTITY_CHARS = 8_000
MAX_TITLE_CHARS = 240

_SAFE_ENTRY_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,95}\Z")
_WORD_RE = re.compile(r"[^\W_]{2,}", re.UNICODE)

_SEARCH_ALLOWED_PARAMS = frozenset({
    "query", "limit", "offset", "kinds", "domain", "tags",
    "date_from", "date_to", "include_archived", "min_cosine", "mode",
})
_READ_ALLOWED_PARAMS = frozenset({"entry_id", "start_line", "max_lines", "include_archived"})
_IDENTITY_ALLOWED_PARAMS = frozenset({"document", "start_line", "max_lines"})


# ── Scoring helpers (relevance-only; no private salience or temporal edges) ──
def _text_match_score(query: str, title: str, tags: list[str], body: str) -> float:
    q_norm = query.strip().lower()
    if not q_norm:
        return 0.0
    title_l = title.lower()
    tags_l = " ".join(t.lower() for t in tags)
    body_l = body.lower()
    if q_norm in title_l:
        return 1.0
    if q_norm in tags_l:
        return 0.9
    if q_norm in body_l:
        return 0.85
    tokens = list(dict.fromkeys(_WORD_RE.findall(q_norm)))
    if not tokens:
        return 0.0
    combined = f"{title_l}\n{tags_l}\n{body_l}"
    if sum(1 for tok in tokens if tok in combined) < len(tokens):
        return 0.0
    title_hits = sum(1 for tok in tokens if tok in title_l)
    return round(min(0.84, 0.55 + 0.25 * (title_hits / len(tokens))), 4)


def _cosine_similarity(qv: np.ndarray, qn: float, blob: bytes | None, dim: int | None) -> float | None:
    if blob is None or dim is None or qn <= 0.0:
        return None
    try:
        emb_dim = int(dim)
    except (TypeError, ValueError) as exc:  # ugyldig dimensionsværdi i indeks-række — springes over
        logger.debug("nexus_ops_brain: ugyldig embedding-dimension (%s)", type(exc).__name__)
        return None
    if emb_dim != int(qv.shape[0]) or len(blob) != emb_dim * 4:
        return None
    try:
        ev = np.frombuffer(blob, dtype=np.float32)
        en = float(np.linalg.norm(ev))
        if en <= 0.0 or not math.isfinite(en):
            return None
        cos = float(np.dot(qv, ev) / (qn * en))
    except Exception as exc:  # korrupt embedding-blob eller numerisk fejl — springes over
        logger.warning("nexus_ops_brain: cosine-beregning fejlede (%s)", type(exc).__name__)
        return None
    return max(-1.0, min(1.0, cos)) if math.isfinite(cos) else None


def _parse_search_params(params: dict[str, Any]) -> dict[str, Any]:
    clean = ro.validate_params_dict(params, _SEARCH_ALLOWED_PARAMS)
    raw_query = clean.get("query")
    if raw_query is not None and not isinstance(raw_query, str):
        raise OperationRefused("query must be a string", code="INVALID_PARAMS")
    query = (raw_query or "").strip()
    if len(query) > MAX_QUERY_CHARS:
        raise OperationRefused(f"query must be at most {MAX_QUERY_CHARS} characters", code="INVALID_PARAMS")

    date_from_dt, date_from_iso = ro.parse_iso_bound(clean.get("date_from"), key="date_from", end_of_day=False)
    date_to_dt, date_to_iso = ro.parse_iso_bound(clean.get("date_to"), key="date_to", end_of_day=True)
    if date_from_dt and date_to_dt and date_from_dt > date_to_dt:
        raise OperationRefused("date_from must not be after date_to", code="INVALID_PARAMS")
    if not query and date_from_dt is None and date_to_dt is None:
        raise OperationRefused("query or date_from/date_to filter is required", code="INVALID_PARAMS")

    limit = ro.parse_int_param(clean, "limit", default=DEFAULT_SEARCH_LIMIT, minimum=1, maximum=MAX_SEARCH_LIMIT)
    offset = ro.parse_int_param(clean, "offset", default=0, minimum=0, maximum=MAX_SEARCH_OFFSET)
    include_archived = ro.parse_bool_param(clean, "include_archived", default=False)

    raw_mode = clean.get("mode")
    if raw_mode is None:
        mode = "hybrid"
    elif isinstance(raw_mode, str) and raw_mode.strip().lower() in SEARCH_MODES:
        mode = raw_mode.strip().lower()
    else:
        raise OperationRefused("mode must be one of: hybrid, semantic, text", code="INVALID_PARAMS")

    raw_min_cos = clean.get("min_cosine")
    if raw_min_cos is None:
        min_cosine = DEFAULT_MIN_COSINE
    elif isinstance(raw_min_cos, bool) or not isinstance(raw_min_cos, (int, float)):
        raise OperationRefused("min_cosine must be a number", code="INVALID_PARAMS")
    else:
        min_cosine = float(raw_min_cos)
        if not math.isfinite(min_cosine) or min_cosine < MIN_ALLOWED_COSINE or min_cosine > 1.0:
            raise OperationRefused(f"min_cosine must be between {MIN_ALLOWED_COSINE} and 1.0", code="INVALID_PARAMS")

    kinds: list[str] | None = None
    if clean.get("kinds") is not None:
        raw_kinds = clean["kinds"]
        if not isinstance(raw_kinds, list) or not raw_kinds:
            raise OperationRefused("kinds must be a non-empty list", code="INVALID_PARAMS")
        kinds = []
        for item in raw_kinds:
            if not isinstance(item, str) or item.strip() not in VALID_KINDS:
                raise OperationRefused(f"invalid kind; allowed: {', '.join(sorted(VALID_KINDS))}", code="INVALID_PARAMS")
            if item.strip() not in kinds:
                kinds.append(item.strip())

    domain: str | None = None
    if clean.get("domain") is not None:
        raw_domain = clean["domain"]
        if not isinstance(raw_domain, str):
            raise OperationRefused("domain must be a string", code="INVALID_PARAMS")
        dom = raw_domain.strip()
        if len(dom) > MAX_DOMAIN_CHARS:
            raise OperationRefused("domain is too long", code="INVALID_PARAMS")
        domain = dom or None

    tags: list[str] | None = None
    if clean.get("tags") is not None:
        raw_tags = clean["tags"]
        if not isinstance(raw_tags, list):
            raise OperationRefused("tags must be a list of strings", code="INVALID_PARAMS")
        if len(raw_tags) > MAX_TAGS:
            raise OperationRefused(f"at most {MAX_TAGS} tags allowed", code="INVALID_PARAMS")
        parsed_tags: list[str] = []
        for item in raw_tags:
            if not isinstance(item, str) or not item.strip() or len(item.strip()) > MAX_TAG_CHARS:
                raise OperationRefused("each tag must be a non-empty string", code="INVALID_PARAMS")
            if item.strip() not in parsed_tags:
                parsed_tags.append(item.strip())
        tags = parsed_tags or None

    return {
        "query": query, "date_from_dt": date_from_dt, "date_from_iso": date_from_iso,
        "date_to_dt": date_to_dt, "date_to_iso": date_to_iso, "limit": limit, "offset": offset,
        "include_archived": include_archived, "mode": mode, "min_cosine": min_cosine,
        "kinds": kinds, "domain": domain, "tags": tags,
    }


# ── Operation 1: brain.search ─────────────────────────────────────────────
def brain_search(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    trace_id = ro.new_trace_id()
    ro.require_principal(
        mandate, CAP_BRAIN_READ, event_name=AUDIT_BRAIN_EVENT,
        operation="brain.search", trace_id=trace_id, visibility_scope=ALLOWED_VISIBILITY,
    )
    try:
        p = _parse_search_params(params)
    except OperationRefused as exc:
        ro.emit_audit(
            AUDIT_BRAIN_EVENT, mandate=mandate, operation="brain.search",
            status="denied", code=exc.code, trace_id=trace_id, visibility_scope=ALLOWED_VISIBILITY,
        )
        raise

    conn = ro.open_index_readonly()
    if conn is None:
        ro.emit_audit(
            AUDIT_BRAIN_EVENT, mandate=mandate, operation="brain.search",
            status="error", code="INDEX_UNAVAILABLE", trace_id=trace_id, visibility_scope=ALLOWED_VISIBILITY,
        )
        raise OperationRefused("brain index is not available", code="INDEX_UNAVAILABLE")

    sql = (
        "SELECT id, path, kind, visibility, domain, title, created_at, updated_at, "
        "       tags, status, embedding, embedding_dim "
        "FROM brain_index WHERE visibility = ?"
    )
    sql_params: list[Any] = [ALLOWED_VISIBILITY]
    if not p["include_archived"]:
        sql += " AND status = 'active'"
    if p["kinds"]:
        sql += f" AND kind IN ({','.join('?' * len(p['kinds']))})"
        sql_params.extend(p["kinds"])
    if p["domain"]:
        sql += " AND domain = ?"
        sql_params.append(p["domain"])
    sql += " ORDER BY created_at DESC LIMIT ?"
    sql_params.append(MAX_SCAN_CANDIDATES)

    try:
        rows = conn.execute(sql, sql_params).fetchall()
    except sqlite3.Error as exc:
        ro.emit_audit(
            AUDIT_BRAIN_EVENT, mandate=mandate, operation="brain.search",
            status="error", code="INDEX_UNAVAILABLE", trace_id=trace_id, visibility_scope=ALLOWED_VISIBILITY,
        )
        raise OperationRefused("brain index could not be queried", code="INDEX_UNAVAILABLE") from exc
    finally:
        conn.close()

    query, mode, min_cosine = p["query"], p["mode"], p["min_cosine"]
    effective_mode = "date_filter" if not query else mode
    qv: np.ndarray | None = None
    qn = 0.0
    if query and mode in ("hybrid", "semantic"):
        try:
            qv = jarvis_brain._brain_embed_text(query)
            qn = float(np.linalg.norm(qv)) if qv is not None else 0.0
            if not math.isfinite(qn):
                qn = 0.0
        except Exception:
            qv, qn = None, 0.0
        if mode == "hybrid" and qn <= 0.0:
            effective_mode = "text_fallback_embedder_unavailable"

    ranked: list[tuple[float, float, dict[str, Any]]] = []
    for row in rows:
        (entry_id, rel_path, kind, vis, _dom, title, created_at, _upd,
         tags_raw, status, emb_blob, emb_dim) = row
        if vis != ALLOWED_VISIBILITY or kind not in VALID_KINDS or status not in VALID_STATUSES:
            continue
        if not p["include_archived"] and status != "active":
            continue
        created_dt = ro.parse_stored_datetime(created_at)
        if p["date_from_dt"] and (created_dt is None or created_dt < p["date_from_dt"]):
            continue
        if p["date_to_dt"] and (created_dt is None or created_dt > p["date_to_dt"]):
            continue
        entry_tags = ro.parse_tags_value(tags_raw)
        if p["tags"] and not all(t in entry_tags for t in p["tags"]):
            continue

        ts_tie = created_dt.timestamp() if created_dt is not None else 0.0
        if not query:
            ranked.append((ts_tie, ts_tie, {
                "entry_id": str(entry_id), "rel_path": str(rel_path),
                "score": None, "score_components": {"mode": "date_filter"}, "preloaded": None,
            }))
        elif effective_mode in ("text", "text_fallback_embedder_unavailable"):
            loaded = ro.load_verified_public_entry(str(entry_id), str(rel_path), include_archived=p["include_archived"])
            if loaded is None:
                continue
            fm, body = loaded
            r_title, _ = ro.redact_text(str(fm.get("title") or title))
            r_body, _ = ro.redact_text(body)
            lex = _text_match_score(query, r_title, ro.parse_tags_value(fm.get("tags")), r_body)
            if lex <= 0.0:
                continue
            ranked.append((lex, ts_tie, {
                "entry_id": str(entry_id), "rel_path": str(rel_path), "score": round(lex, 4),
                "score_components": {"cosine": None, "lexical": round(lex, 4)}, "preloaded": (fm, body),
            }))
        else:
            cos = _cosine_similarity(qv, qn, emb_blob, emb_dim) if qv is not None else None
            if cos is None or cos < min_cosine:
                continue
            title_lex = float(jarvis_brain._title_lexical_score(query, str(title or ""))) if effective_mode == "hybrid" else 0.0
            combined = cos if effective_mode == "semantic" else min(1.0, 0.85 * cos + 0.15 * title_lex)
            ranked.append((combined, ts_tie, {
                "entry_id": str(entry_id), "rel_path": str(rel_path), "score": round(combined, 4),
                "score_components": {"cosine": round(cos, 4), "title_lexical": round(title_lex, 4)},
                "preloaded": None,
            }))

    ranked.sort(key=lambda item: (item[0], item[1]), reverse=True)

    verified_results: list[dict[str, Any]] = []
    any_redacted = False
    needed = p["offset"] + p["limit"] + 1

    for _, _, cand in ranked:
        if len(verified_results) >= needed:
            break
        entry_id = cand["entry_id"]
        loaded = cand["preloaded"] or ro.load_verified_public_entry(
            entry_id, cand["rel_path"], include_archived=p["include_archived"]
        )
        if loaded is None:
            continue
        fm, body = loaded
        fm_kind = str(fm.get("kind") or "").strip()
        fm_domain = str(fm.get("domain") or "").strip()
        fm_status = str(fm.get("status") or "active").strip()
        fm_tags = ro.parse_tags_value(fm.get("tags"))
        fm_created_dt = ro.parse_stored_datetime(fm.get("created_at"))
        if p["kinds"] and fm_kind not in p["kinds"]:
            continue
        if p["domain"] and fm_domain != p["domain"]:
            continue
        if p["tags"] and not all(t in fm_tags for t in p["tags"]):
            continue
        if p["date_from_dt"] and (fm_created_dt is None or fm_created_dt < p["date_from_dt"]):
            continue
        if p["date_to_dt"] and (fm_created_dt is None or fm_created_dt > p["date_to_dt"]):
            continue

        r_title, t_red = ro.redact_text(str(fm.get("title") or "")[:MAX_TITLE_CHARS])
        r_body, b_red = ro.redact_text(body)
        r_tags, tags_red = [], False
        for tag in fm_tags:
            rt, tr = ro.redact_text(tag)
            r_tags.append(rt)
            tags_red = tags_red or tr
        was_redacted = t_red or b_red or tags_red
        any_redacted = any_redacted or was_redacted
        excerpt, excerpt_truncated = ro.make_excerpt(r_body, query=query)

        verified_results.append({
            "entry_id": entry_id,
            "title": r_title,
            "excerpt": excerpt,
            "excerpt_truncated": excerpt_truncated,
            "kind": fm_kind,
            "domain": ro.redact_text(fm_domain)[0],
            "tags": r_tags,
            "status": fm_status,
            "created_at": ro.iso_str(fm.get("created_at")),
            "updated_at": ro.iso_str(fm.get("updated_at") or fm.get("created_at")),
            "score": cand["score"],
            "score_components": cand["score_components"],
            "redacted": was_redacted,
            "representation": "redacted" if was_redacted else "verbatim",
            "provenance": {
                "source_type": "jarvis_brain_entry",
                "logical_ref": f"jarvis_brain/{fm_kind}/{entry_id}",
                "visibility": ALLOWED_VISIBILITY,
                "content_sha256": ro.sha256_text(r_body),
            },
        })

    page = verified_results[p["offset"] : p["offset"] + p["limit"]]
    has_more = len(verified_results) > p["offset"] + p["limit"]
    formulas = {
        "semantic": "cosine(query_embedding, entry_embedding)",
        "hybrid": "min(1.0, 0.85 * cosine + 0.15 * title_lexical)",
        "text": "strict lexical match over authorised public_safe title, tags, and redacted body",
        "text_fallback_embedder_unavailable": "strict lexical match over authorised public_safe title, tags, and redacted body",
        "date_filter": "chronological descending by created_at (date filter without query)",
    }

    ro.emit_audit(
        AUDIT_BRAIN_EVENT, mandate=mandate, operation="brain.search", status="allowed", code="OK",
        trace_id=trace_id, result_count=len(page), visibility_scope=ALLOWED_VISIBILITY, redacted=any_redacted,
    )
    return {
        "query": ro.redact_text(query)[0],
        "mode": effective_mode,
        "filters": {
            "kinds": p["kinds"], "domain": p["domain"], "tags": p["tags"],
            "date_from": p["date_from_iso"], "date_to": p["date_to_iso"],
            "include_archived": p["include_archived"], "min_cosine": min_cosine,
            "visibility_scope": ALLOWED_VISIBILITY,
        },
        "score_definition": {
            "formula": formulas[effective_mode],
            "range": [0.0, 1.0],
            "min_cosine_threshold": min_cosine,
            "excludes_private_signals": True,
            "notes": (
                "Relevance-only ranking over public_safe entries; private salience, "
                "recall counters, and temporal edges are excluded."
            ),
        },
        "results": page,
        "returned_count": len(page),
        "limit": p["limit"],
        "offset": p["offset"],
        "has_more": has_more,
        "trust_boundary": dict(TRUST_BOUNDARY),
        "audit": {"trace_id": trace_id},
    }


# ── Operation 2: brain.read ───────────────────────────────────────────────
def _refuse_brain_unavailable(mandate: Any, trace_id: str) -> None:
    """Generic anti-oracle refusal for any missing, private, or unauthorised entry."""
    ro.emit_audit(
        AUDIT_BRAIN_EVENT, mandate=mandate, operation="brain.read", status="not_found",
        code="NOT_AVAILABLE", trace_id=trace_id, result_count=0, visibility_scope=ALLOWED_VISIBILITY,
    )
    raise OperationRefused("brain entry is not available", code="NOT_AVAILABLE")


def brain_read(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    trace_id = ro.new_trace_id()
    ro.require_principal(
        mandate, CAP_BRAIN_READ, event_name=AUDIT_BRAIN_EVENT,
        operation="brain.read", trace_id=trace_id, visibility_scope=ALLOWED_VISIBILITY,
    )
    try:
        clean = ro.validate_params_dict(params, _READ_ALLOWED_PARAMS)
        raw_id = clean.get("entry_id")
        if not isinstance(raw_id, str) or not _SAFE_ENTRY_ID_RE.fullmatch(raw_id.strip()):
            raise OperationRefused("entry_id must be a valid brain entry identifier", code="INVALID_PARAMS")
        entry_id = raw_id.strip()
        start_line = ro.parse_int_param(clean, "start_line", default=1, minimum=1, maximum=100_000)
        max_lines = ro.parse_int_param(clean, "max_lines", default=DEFAULT_READ_MAX_LINES, minimum=1, maximum=MAX_READ_LINES)
        include_archived = ro.parse_bool_param(clean, "include_archived", default=False)
    except OperationRefused as exc:
        ro.emit_audit(
            AUDIT_BRAIN_EVENT, mandate=mandate, operation="brain.read",
            status="denied", code=exc.code, trace_id=trace_id, visibility_scope=ALLOWED_VISIBILITY,
        )
        raise

    conn = ro.open_index_readonly()
    if conn is None:
        _refuse_brain_unavailable(mandate, trace_id)
        raise AssertionError("unreachable")  # pragma: no cover

    try:
        row = conn.execute(
            "SELECT id, path, visibility, status FROM brain_index WHERE id = ?", (entry_id,)
        ).fetchone()
    except sqlite3.Error:
        conn.close()
        _refuse_brain_unavailable(mandate, trace_id)
        raise AssertionError("unreachable")  # pragma: no cover
    finally:
        try:
            conn.close()
        except Exception as exc:  # oprydning af read-only SQLite-forbindelse i finally
            logger.debug("nexus_ops_brain: kunne ikke lukke read-only forbindelse (%s)", type(exc).__name__)

    if row is None or str(row[2] or "").strip() != ALLOWED_VISIBILITY:
        _refuse_brain_unavailable(mandate, trace_id)
    if not include_archived and str(row[3] or "").strip() != "active":
        _refuse_brain_unavailable(mandate, trace_id)

    loaded = ro.load_verified_public_entry(entry_id, str(row[1] or ""), include_archived=include_archived)
    if loaded is None:
        _refuse_brain_unavailable(mandate, trace_id)
    assert loaded is not None
    fm, body = loaded

    r_title, t_red = ro.redact_text(str(fm.get("title") or "")[:MAX_TITLE_CHARS])
    r_body, b_red = ro.redact_text(body)
    r_tags, tags_red = [], False
    for tag in ro.parse_tags_value(fm.get("tags")):
        rt, tr = ro.redact_text(tag)
        r_tags.append(rt)
        tags_red = tags_red or tr

    was_redacted = t_red or b_red or tags_red
    page = ro.paginate_lines(r_body, start_line=start_line, max_lines=max_lines, max_chars=MAX_READ_CHARS)
    content_sha256 = ro.sha256_text(r_body)
    kind = str(fm.get("kind") or "").strip()
    updated_at = ro.iso_str(fm.get("updated_at") or fm.get("created_at"))

    ro.emit_audit(
        AUDIT_BRAIN_EVENT, mandate=mandate, operation="brain.read", status="allowed", code="OK",
        trace_id=trace_id, result_count=1, visibility_scope=ALLOWED_VISIBILITY, redacted=was_redacted,
    )
    return {
        "entry_id": entry_id,
        "title": r_title,
        "kind": kind,
        "domain": ro.redact_text(str(fm.get("domain") or "").strip())[0],
        "tags": r_tags,
        "status": str(fm.get("status") or "active").strip(),
        "created_at": ro.iso_str(fm.get("created_at")),
        "updated_at": updated_at,
        **page,
        "redacted": was_redacted,
        "representation": "redacted" if was_redacted else "verbatim",
        "revision": f"sha256:{content_sha256[:16]}",
        "content_sha256": content_sha256,
        "provenance": {
            "source_type": "jarvis_brain_entry",
            "logical_ref": f"jarvis_brain/{kind}/{entry_id}",
            "visibility": ALLOWED_VISIBILITY,
            "updated_at": updated_at,
            "hash_basis": "redacted_content" if was_redacted else "verbatim_content",
        },
        "trust_boundary": dict(TRUST_BOUNDARY),
        "audit": {"trace_id": trace_id},
    }


# ── Operation 3: identity.read ────────────────────────────────────────────
def _read_canonical_identity_file(
    base: Path, filename: str, *, start_line: int, max_lines: int
) -> tuple[dict[str, Any], bool]:
    if filename not in CANONICAL_IDENTITY_FILES:
        raise OperationRefused("invalid identity document name", code="INVALID_PARAMS")
    if base.is_symlink():
        raise OperationRefused("canonical shared directory must not be a symlink", code="DENIED")
    raw_path = base / filename
    if raw_path.is_symlink():
        raise OperationRefused("canonical identity document must not be a symlink", code="DENIED")

    base_provenance = {
        "source_type": "canonical_runtime_identity",
        "logical_ref": f"shared/{filename}",
        "authority_basis": "core.runtime.workspace_paths.shared_dir",
        "repo_template_fallback": False,
        "runtime_active_source": True,
    }
    if not raw_path.exists():
        return ({
            "document": filename, "status": "missing", "present": False,
            "reason": "canonical_file_missing", "content": None,
            "start_line": start_line, "end_line": start_line - 1, "total_lines": 0,
            "truncated": False, "has_more": False, "redacted": False,
            "representation": "absent", "revision": None, "content_sha256": None,
            "updated_at": None, "provenance": base_provenance,
        }, False)

    base_resolved = base.resolve()
    resolved = raw_path.resolve()
    if resolved.parent != base_resolved or resolved.name != filename or not resolved.is_file():
        raise OperationRefused("canonical identity document failed path verification", code="DENIED")

    raw_text = resolved.read_text(encoding="utf-8", errors="replace")
    updated_at = datetime.fromtimestamp(resolved.stat().st_mtime, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    redacted_text, was_redacted = ro.redact_text(raw_text)
    page = ro.paginate_lines(redacted_text, start_line=start_line, max_lines=max_lines, max_chars=MAX_IDENTITY_CHARS)
    content_sha256 = ro.sha256_text(redacted_text)
    return ({
        "document": filename, "status": "ok", "present": True, **page,
        "redacted": was_redacted,
        "representation": "redacted" if was_redacted else "verbatim",
        "revision": f"sha256:{content_sha256[:16]}",
        "content_sha256": content_sha256,
        "updated_at": updated_at,
        "provenance": {
            **base_provenance,
            "hash_basis": "redacted_content" if was_redacted else "verbatim_content",
        },
    }, was_redacted)


def identity_read(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    trace_id = ro.new_trace_id()
    ro.require_principal(
        mandate, CAP_IDENTITY_READ, event_name=AUDIT_IDENTITY_EVENT,
        operation="identity.read", trace_id=trace_id, visibility_scope="canonical_shared",
    )
    try:
        clean = ro.validate_params_dict(params, _IDENTITY_ALLOWED_PARAMS)
        raw_doc = clean.get("document")
        if raw_doc is None:
            requested = "both"
        elif isinstance(raw_doc, str) and raw_doc in IDENTITY_DOCUMENT_CHOICES:
            requested = raw_doc
        else:
            raise OperationRefused("document must be one of: IDENTITY.md, SOUL.md, both", code="INVALID_PARAMS")
        start_line = ro.parse_int_param(clean, "start_line", default=1, minimum=1, maximum=100_000)
        max_lines = ro.parse_int_param(clean, "max_lines", default=DEFAULT_READ_MAX_LINES, minimum=1, maximum=MAX_READ_LINES)
    except OperationRefused as exc:
        ro.emit_audit(
            AUDIT_IDENTITY_EVENT, mandate=mandate, operation="identity.read",
            status="denied", code=exc.code, trace_id=trace_id, visibility_scope="canonical_shared",
        )
        raise

    targets = CANONICAL_IDENTITY_FILES if requested == "both" else (requested,)
    base = shared_dir()
    documents, missing_documents, any_redacted = [], [], False
    try:
        for filename in targets:
            doc_obj, was_redacted = _read_canonical_identity_file(
                base, filename, start_line=start_line, max_lines=max_lines
            )
            documents.append(doc_obj)
            if not doc_obj["present"]:
                missing_documents.append(filename)
            any_redacted = any_redacted or was_redacted
    except OperationRefused as exc:
        ro.emit_audit(
            AUDIT_IDENTITY_EVENT, mandate=mandate, operation="identity.read",
            status="denied", code=exc.code, trace_id=trace_id, visibility_scope="canonical_shared",
        )
        raise

    ro.emit_audit(
        AUDIT_IDENTITY_EVENT, mandate=mandate, operation="identity.read", status="allowed", code="OK",
        trace_id=trace_id, result_count=sum(1 for d in documents if d["present"]),
        visibility_scope="canonical_shared", redacted=any_redacted,
    )
    return {
        "requested_document": requested,
        "documents": documents,
        "missing_documents": missing_documents,
        "all_present": len(missing_documents) == 0,
        "trust_boundary": dict(TRUST_BOUNDARY),
        "audit": {"trace_id": trace_id},
    }


# ── Closed operation contracts lifted into nexus_operations.OPERATIONS ────
OPERATIONS: dict[str, Operation] = {
    "brain.search": Operation(
        id="brain.search", version="1", domain="brain",
        summary="Read-only bounded search over Jarvis' public_safe brain entries",
        capability=CAP_BRAIN_READ, mutation=False, approval="none",
        object_boundary=(
            "public_safe Jarvis brain entries only (verified in both read-only SQLite "
            "index and authoritative disk frontmatter); never personal/intimate entries, "
            "jarvis_brain_summary.md, salience/recall counters, or private counts"
        ),
        service="nexus_ops_brain.brain_search",
        evidence="redacted excerpts with stable entry_id, score definition, provenance and content-free nexus.brain_access audit",
        input_schema={
            "type": "object", "additionalProperties": False,
            "properties": {
                "query": {"type": "string", "maxLength": MAX_QUERY_CHARS},
                "limit": {"type": "integer", "minimum": 1, "maximum": MAX_SEARCH_LIMIT, "default": DEFAULT_SEARCH_LIMIT},
                "offset": {"type": "integer", "minimum": 0, "maximum": MAX_SEARCH_OFFSET, "default": 0},
                "kinds": {"type": "array", "items": {"type": "string", "enum": sorted(VALID_KINDS)}},
                "domain": {"type": "string", "maxLength": MAX_DOMAIN_CHARS},
                "tags": {"type": "array", "maxItems": MAX_TAGS, "items": {"type": "string", "maxLength": MAX_TAG_CHARS}},
                "date_from": {"type": "string", "description": "ISO date (YYYY-MM-DD) or UTC timestamp"},
                "date_to": {"type": "string", "description": "ISO date (YYYY-MM-DD) or UTC timestamp"},
                "include_archived": {"type": "boolean", "default": False},
                "min_cosine": {"type": "number", "minimum": MIN_ALLOWED_COSINE, "maximum": 1.0, "default": DEFAULT_MIN_COSINE},
                "mode": {"type": "string", "enum": sorted(SEARCH_MODES), "default": "hybrid"},
            },
        },
        limits={
            "default_limit": DEFAULT_SEARCH_LIMIT, "max_limit": MAX_SEARCH_LIMIT,
            "max_offset": MAX_SEARCH_OFFSET, "max_excerpt_chars": MAX_EXCERPT_CHARS,
            "min_cosine_floor": MIN_ALLOWED_COSINE,
        },
        status="tested", load=brain_search,
    ),
    "brain.read": Operation(
        id="brain.read", version="1", domain="brain",
        summary="Read one authorised public_safe Jarvis brain entry by stable entry_id",
        capability=CAP_BRAIN_READ, mutation=False, approval="none",
        object_boundary=(
            "one public_safe brain entry verified on disk; generic NOT_AVAILABLE on "
            "unknown or unauthorised ids (no existence oracle); no path/SQL/shell input"
        ),
        service="nexus_ops_brain.brain_read",
        evidence="redacted bounded content, revision hash, provenance and content-free nexus.brain_access audit",
        input_schema={
            "type": "object", "additionalProperties": False, "required": ["entry_id"],
            "properties": {
                "entry_id": {"type": "string", "pattern": r"^[A-Za-z0-9][A-Za-z0-9_-]{0,95}$"},
                "start_line": {"type": "integer", "minimum": 1, "default": 1},
                "max_lines": {"type": "integer", "minimum": 1, "maximum": MAX_READ_LINES, "default": DEFAULT_READ_MAX_LINES},
                "include_archived": {"type": "boolean", "default": False},
            },
        },
        limits={"max_lines": MAX_READ_LINES, "max_chars": MAX_READ_CHARS},
        status="tested", load=brain_read,
    ),
    "identity.read": Operation(
        id="identity.read", version="1", domain="identity",
        summary="Read Jarvis' canonical runtime IDENTITY.md and/or SOUL.md from shared_dir()",
        capability=CAP_IDENTITY_READ, mutation=False, approval="none",
        object_boundary=(
            "closed enum (IDENTITY.md, SOUL.md, both) under shared_dir() only; "
            "no repo template fallback, no default workspace, no USER.md/MEMORY.md, no symlinks"
        ),
        service="nexus_ops_brain.identity_read",
        evidence="redacted bounded content, revision hash, runtime provenance and content-free nexus.identity_access audit",
        input_schema={
            "type": "object", "additionalProperties": False,
            "properties": {
                "document": {"type": "string", "enum": ["IDENTITY.md", "SOUL.md", "both"], "default": "both"},
                "start_line": {"type": "integer", "minimum": 1, "default": 1},
                "max_lines": {"type": "integer", "minimum": 1, "maximum": MAX_READ_LINES, "default": DEFAULT_READ_MAX_LINES},
            },
        },
        limits={"max_lines": MAX_READ_LINES, "max_chars": MAX_IDENTITY_CHARS},
        status="tested", load=identity_read,
    ),
}
