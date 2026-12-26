#!/usr/bin/env python3
"""Read-only preflight for alias-reader rollback; never changes the live guard.

This is deliberately a diagnostic, not authorization to switch a flag. The
current pilot guard uses ``skriv_t0`` as an early safe verdict, even though
canonical rows may predate that marker. A successful snapshot still needs a
serialized recheck with the flag writer and proof for every intended reader.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any


def assess(conn: sqlite3.Connection, *, canonical_owner: str, legacy_owner: str) -> dict[str, Any]:
    """Count the canonical rows a legacy-only reader would lose by exact home."""
    canonical = str(canonical_owner or "").strip()
    legacy = str(legacy_owner or "").strip()
    if not canonical or not legacy or canonical == legacy:
        return {"verdict": "unknown", "reason": "invalid_owner_scope",
                "automatic_rollback_safe": False}
    try:
        conn.execute("PRAGMA query_only=ON")
        conn.execute("BEGIN")
        rows = conn.execute(
            "SELECT session_id, status, COUNT(*) AS n FROM inbox_items "
            "WHERE bruger_id=? GROUP BY session_id, status ORDER BY session_id, status",
            (canonical,),
        ).fetchall()
    except sqlite3.Error as exc:  # A failed read cannot establish safe rollback reachability.
        return {"verdict": "unknown", "reason": "source_unavailable",
                "error_type": type(exc).__name__, "automatic_rollback_safe": False}
    homes: dict[str, dict[str, int]] = {}
    for session, status, count in rows:
        home = homes.setdefault(str(session or ""), {"open": 0, "history": 0})
        home["open" if str(status) == "aaben" else "history"] += int(count)
    open_count = sum(home["open"] for home in homes.values())
    history_count = sum(home["history"] for home in homes.values())
    return {
        "verdict": "unsafe" if open_count or history_count else "unknown",
        "reason": ("canonical_obligations_unreachable" if open_count else
                   "canonical_history_unreachable" if history_count else
                   "needs_serialized_reader_and_source_proof"),
        "canonical_owner": canonical,
        "legacy_owner": legacy,
        "canonical_open": open_count,
        "canonical_history": history_count,
        "homes": homes,
        "automatic_rollback_safe": False,
        "needs_serialized_revalidation": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--canonical-owner", required=True)
    parser.add_argument("--legacy-owner", required=True)
    args = parser.parse_args()
    try:
        with closing(sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro",
                                     uri=True, timeout=5)) as conn:
            result = assess(conn, canonical_owner=args.canonical_owner,
                            legacy_owner=args.legacy_owner)
    except sqlite3.Error as exc:
        result = {"verdict": "unknown", "reason": "source_unavailable",
                  "error_type": type(exc).__name__, "automatic_rollback_safe": False}
    print(json.dumps(result, sort_keys=True))
    # Shell callers must never mistake an unsafe or unproven verdict for a
    # successful preflight. There is deliberately no safe exit path yet.
    return 1 if result["verdict"] == "unsafe" else 2


if __name__ == "__main__":
    raise SystemExit(main())
