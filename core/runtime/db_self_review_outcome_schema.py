"""Lazy schema and age range for the self-review outcome sweep."""
from __future__ import annotations

import sqlite3

# Only numeric/ISO timestamps enter SQLite's deterministic datetime index.
# SQLite otherwise interprets e.g. 'now' at read time and rejects writes to
# such an index. Legacy values sort first and still pass the original check.
_STAMP = "COALESCE(NULLIF(updated_at, ''), created_at)"
AGE_KEY = f"CASE WHEN {_STAMP} GLOB '[0-9]*' THEN datetime({_STAMP}) ELSE '' END"


def _ensure_runtime_self_review_outcome_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS runtime_self_review_outcomes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            outcome_id TEXT NOT NULL UNIQUE,
            outcome_type TEXT NOT NULL,
            canonical_key TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'fresh',
            title TEXT NOT NULL DEFAULT '',
            summary TEXT NOT NULL DEFAULT '',
            rationale TEXT NOT NULL DEFAULT '',
            source_kind TEXT NOT NULL DEFAULT '',
            confidence TEXT NOT NULL DEFAULT '',
            evidence_summary TEXT NOT NULL DEFAULT '',
            support_summary TEXT NOT NULL DEFAULT '',
            status_reason TEXT NOT NULL DEFAULT '',
            review_run_id TEXT NOT NULL DEFAULT '',
            session_id TEXT NOT NULL DEFAULT '',
            support_count INTEGER NOT NULL DEFAULT 1,
            session_count INTEGER NOT NULL DEFAULT 1,
            merge_count INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_runtime_self_review_outcomes_status
        ON runtime_self_review_outcomes(status, id DESC)
        """
    )
    conn.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_runtime_self_review_outcomes_canonical_key
        ON runtime_self_review_outcomes(canonical_key, id DESC)
        """
    )
    conn.execute(
        f"CREATE INDEX IF NOT EXISTS idx_review_outcome_age "
        f"ON runtime_self_review_outcomes(status, {AGE_KEY})"
    )
