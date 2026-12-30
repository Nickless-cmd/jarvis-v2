"""The dream inputs repeatedly ask for exactly the same bounded stale sweep."""
from datetime import datetime, timedelta, timezone

from core.runtime import db_runtime_self_review as review
from core.runtime.db_core import connect
from core.runtime.db_self_review_outcome_schema import AGE_KEY
from core.services import signal_tracking_framework as tracking


def test_indexed_sweep_same_rowids_across_batches_and_upgrades(isolated_runtime):
    now = datetime.now(timezone.utc)
    old = (now - timedelta(days=19)).isoformat()
    recent = now.isoformat()
    stamps = [("active", old, ""), ("fading", old, recent), ("stale", old, old),
              ("fresh", recent, "2019-08-03T00:02:21-04:00"), ("active", old, "bad"),
              ("active", recent, old), ("fresh", old, "now"), ("active", old, "2451545.0")]
    with connect() as db:
        review._ensure_runtime_self_review_outcome_table(db)
        db.execute("DROP INDEX IF EXISTS idx_review_outcome_age")
        db.executemany("INSERT INTO runtime_self_review_outcomes "
                       "(outcome_id, outcome_type, status, created_at, updated_at) VALUES (?, 'test', ?, ?, ?)",
                       [(str(i), *row) for i, row in enumerate(stamps)])
        review._ensure_runtime_self_review_outcome_table(db)
        review._ensure_runtime_self_review_outcome_table(db)
        assert any(row[1] == "idx_review_outcome_age" for row in db.execute(
            "PRAGMA index_list(runtime_self_review_outcomes)"))
        probe = tracking._stale_candidates("runtime_self_review_outcomes", "?, ?, ?", age_key=AGE_KEY)
        plan = db.execute("EXPLAIN QUERY PLAN " + probe, ("active", "fresh", "fading", old, old, 1))
        assert any("idx_review_outcome_age" in row[3] for row in plan)

    for expected in [2, 2, 0]:
        with connect() as db:
            prior = {tuple(r) for r in db.execute("SELECT id,status FROM runtime_self_review_outcomes")}
            ids = {row[0] for row in db.execute(
                "SELECT rowid FROM runtime_self_review_outcomes WHERE status IN ('active','fresh','fading') "
                "AND datetime(COALESCE(NULLIF(updated_at,''),created_at)) < datetime(?) ORDER BY rowid LIMIT 2",
                ((now - timedelta(days=14)).isoformat(),))}
        assert len(ids) == expected
        assert tracking.sweep_stale_rows(table="runtime_self_review_outcomes",
                                         statuses=("active","fresh","fading"), stale_after_days=14,
                                         batch=2, stale_reason="test") == expected
        with connect() as db:
            assert {tuple(r) for r in db.execute("SELECT id,status FROM runtime_self_review_outcomes")} == {
                (rid, "stale" if rid in ids else status) for rid, status in prior}
            assert all(row[0] == "test" for row in db.execute(
                "SELECT status_reason FROM runtime_self_review_outcomes WHERE id IN (?,?)", tuple(ids) or (-1,-1)))
