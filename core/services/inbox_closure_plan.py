"""Read-only, row-complete assessment of Unified Inbox closure evidence.

This module never changes an inbox or source row. An ``eligible`` assessment is
only a proposal: a later transition must revalidate the same facts under the
source lock, reserve the exact row, and write a durable closure receipt.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from collections import Counter
from typing import Any

from core.services import inbox_source_adapters


def _identity(row: dict[str, Any]) -> dict[str, Any]:
    raw = str(row.get("binding_json") or "")
    try:
        binding = json.loads(raw) if raw else {}
    except (TypeError, ValueError):
        binding = {}
    if not isinstance(binding, dict):
        binding = {}
    # A legacy display type is useful for review, but cannot create a trusted
    # source binding or a positive closure finding.
    source_kind = str(binding.get("source_kind") or "")
    has_structured_binding = bool(
        row.get("binding_version") and source_kind
        and binding.get("source_id") and binding.get("occurrence_id")
        and isinstance(binding.get("scope"), dict)
    )
    if not source_kind and str(row.get("kildetype") or "") in inbox_source_adapters.BUILTINS:
        source_kind = str(row["kildetype"])
    digest = hashlib.sha256(json.dumps(row, sort_keys=True, default=str,
        separators=(",", ":")).encode()).hexdigest()
    return {
        "row_id": row.get("id"), "stored_owner": row.get("bruger_id"),
        "session_id": row.get("session_id") or "",
        "kildetype": row.get("kildetype") or "",
        "source_kind": source_kind,
        "source_id": str(binding.get("source_id") or ""),
        "occurrence_id": str(binding.get("occurrence_id") or ""),
        "binding_version": row.get("binding_version") or 0,
        "has_structured_binding": has_structured_binding,
        "row_revision": digest,
    }


def assess_row(conn: sqlite3.Connection, row: dict[str, Any]) -> dict[str, Any]:
    """Return one disposition for one stored row; unknown always needs review."""
    identity = _identity(row)
    base: dict[str, Any] = {
        **identity, "disposition": "review", "target_status": None,
        "reason_code": "source_policy_unavailable", "obligations": ["unknown"],
        "evidence_refs": [], "source_revision": None,
        "remaining_work": "Verify owner, source occurrence and obligations",
    }
    if row.get("status") != "aaben":
        base["reason_code"] = "already_terminal"
        return base
    kind = identity["source_kind"]
    if not identity["has_structured_binding"]:
        legacy = inbox_source_adapters.legacy_closure_assessor(identity["kildetype"])
        if legacy is not None:
            try:
                result = legacy(conn, row, identity)
            except sqlite3.Error as exc:
                base.update(disposition="unavailable", reason_code="source_unavailable",
                            remaining_work=f"Historical source query failed: {type(exc).__name__}")
                return base
            if isinstance(result, dict) and result.get("disposition") in {"retain", "review", "unavailable"}:
                base.update(result)
                base["target_status"] = None
                return base
        base["reason_code"] = "unbound_legacy_source" if kind else "unknown_source_kind"
        return base
    assessor = inbox_source_adapters.closure_assessor(kind) if kind else None
    if assessor is None:
        base["reason_code"] = "unknown_source_kind" if not kind else "source_policy_unavailable"
        return base
    try:
        result = assessor(conn, row, identity)
    except sqlite3.Error as exc:
        base.update(disposition="unavailable", reason_code="source_unavailable",
                    remaining_work=f"Source query failed: {type(exc).__name__}")
        return base
    if not isinstance(result, dict) or result.get("disposition") not in {
        "eligible", "retain", "review", "unavailable"
    }:
        base["reason_code"] = "invalid_source_assessment"
        return base
    base.update(result)
    if base["disposition"] != "eligible":
        base["target_status"] = None
    return base


def assess_all(
    conn: sqlite3.Connection, *, canonical_owner: str = "", legacy_owner: str = "",
) -> dict[str, Any]:
    """Inspect every open row in one read snapshot, including unresolved owners."""
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only=ON")
    conn.execute("BEGIN")
    rows = [assess_row(conn, dict(row)) for row in conn.execute(
        "SELECT * FROM inbox_items WHERE status='aaben' ORDER BY id")]
    count = conn.execute("SELECT COUNT(*) FROM inbox_items WHERE status='aaben'").fetchone()[0]
    if count != len(rows) or len({r["row_id"] for r in rows}) != count:
        raise RuntimeError("incomplete_inbox_snapshot")
    counts = Counter(r["disposition"] for r in rows)
    result = {"total_open": count, "dispositions": dict(counts), "rows": rows,
              "read_only": True, "transition_authorized": False}
    if canonical_owner and legacy_owner and canonical_owner != legacy_owner:
        scoped = sum(r["stored_owner"] in {canonical_owner, legacy_owner} for r in rows)
        result["criterion_8"] = {"scope": "canonical_plus_legacy_owner",
                                 "open": scoped, "threshold": 400,
                                 "breach": scoped >= 400,
                                 "other_or_unresolved_open": count - scoped}
    else:
        result["criterion_8"] = {"status": "unavailable", "reason": "owner_pair_required",
                                 "threshold": 400, "all_owner_open": count}
    return result
