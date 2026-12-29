"""Plan and equivalence checks for the four private prompt lookups."""
from __future__ import annotations

import sqlite3
from contextlib import nullcontext

import pytest

from core.services.growth_owner_reader import recent_owner_growth_notes
from core.services.private_signal_owner_reader import latest_owner_temporal_signal, recent_owner_inner_notes
from core.services.retained_owner_reader import recent_owner_retained_records


@pytest.mark.parametrize("reader", [
    recent_owner_inner_notes, recent_owner_growth_notes,
    recent_owner_retained_records, latest_owner_temporal_signal,
])
def test_prompt_lookup_uses_run_indexes_without_writes(isolated_runtime, monkeypatch, reader):
    from core.runtime import db
    from core.runtime.db_private_brain import _ensure_private_brain_records_table

    with db.connect() as conn:
        _ensure_private_brain_records_table(conn)
        monkeypatch.setattr(db, "connect", lambda: nullcontext(conn))
        sql = []
        conn.execute("PRAGMA query_only=ON")
        conn.set_trace_callback(sql.append)
        try:
            reader("owner")
        finally:
            conn.set_trace_callback(None)
            conn.execute("PRAGMA query_only=OFF")
        query, = [s for s in sql if "visible_runs" in s and "private_brain_records" in s]
        plan = [r[3] for r in conn.execute("EXPLAIN QUERY PLAN " + query)]
        for table in ("visible_runs", "private_brain_records"):
            assert any(f"SEARCH {table} USING" in r and "run_id=?" in r for r in plan), plan
        assert not any("TEMP B-TREE" in r or "SCAN visible_runs" in r
                       or "SCAN private_brain_records" in r for r in plan), plan


@pytest.mark.parametrize("indexed", [False, True])
def test_latest_proof_matches_full_ledger_without_truncating_history(indexed):
    from core.services.run_owner_proof import prompt_owner_predicate, proven_owner_runs_sql

    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE visible_runs (run_id TEXT UNIQUE, user_id TEXT)")
        db.execute("CREATE TABLE private_brain_records (run_id TEXT, user_id TEXT)")
        if indexed:
            db.execute("CREATE INDEX by_run ON private_brain_records(run_id,user_id)")
        db.execute("CREATE TABLE signals (run_id TEXT)")
        db.executemany("INSERT INTO visible_runs VALUES (?, ?)", [
            ("old", "A"), ("both", " A "), ("mixed", "A"), ("blank", "A"), ("null", "A"),
            ("", "A"), ("other", "B"),
        ])
        db.executemany("INSERT INTO private_brain_records VALUES (?, ?)", [
            ("both", "A"), ("mixed", "B"), ("blank", " "), ("null", None),
            ("private", " A"), ("private", "A "), ("two", "A"), ("two", "B"),
        ])
        ids = ["old"] + ["other"] * 300 + [
            "both", "mixed", "blank", "null", "", None, "missing", "private", "two",
        ]
        db.executemany("INSERT INTO signals VALUES (?)", [(key,) for key in ids])
        for owner in ("A", "B", "unknown", ""):
            def read(condition):
                return db.execute(
                    f"SELECT r.run_id FROM signals AS r WHERE {condition} ORDER BY r.rowid DESC LIMIT 5",
                    {"owner": owner},
                ).fetchall()

            actual = read(prompt_owner_predicate(db))
            assert actual == read(f"r.run_id IN ({proven_owner_runs_sql(db)})")
            if owner == "A":
                assert actual == [("private",), ("both",), ("old",)]
