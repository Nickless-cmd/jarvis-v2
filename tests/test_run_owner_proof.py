"""The shared run proof rejects missing and contradictory ownership."""
from __future__ import annotations

from uuid import uuid4


def test_proven_owner_runs_are_unique_across_both_sources(isolated_runtime):
    from core.runtime.db import connect
    from core.runtime.db_private_brain import _ensure_private_brain_records_table
    from core.services.run_owner_proof import proven_owner_runs_sql

    with connect() as conn:
        _ensure_private_brain_records_table(conn)
        for run, owner in (("own-a", "owner-a"), ("own-b", "owner-b"),
                           ("conflict", "owner-a"), ("blank-link", "")):
            conn.execute(
                "INSERT INTO visible_runs "
                "(run_id, lane, provider, model, status, finished_at, user_id) "
                "VALUES (?, 'chat', 'synthetic', 'synthetic', 'completed', '2026-12-26', ?)",
                (run, owner),
            )
        for run, owner in (("brain-a", "owner-a"), ("conflict", "owner-b"),
                           ("blank-link", "owner-a")):
            conn.execute(
                "INSERT INTO private_brain_records "
                "(record_id, run_id, user_id, created_at, updated_at) "
                "VALUES (?, ?, ?, '2026-12-26', '2026-12-26')",
                (f"brain-{uuid4().hex}", run, owner),
            )
        sql = proven_owner_runs_sql(conn)
        assert {row[0] for row in conn.execute(sql, {"owner": "owner-a"})} == {"own-a", "brain-a"}
        assert {row[0] for row in conn.execute(sql, {"owner": "owner-b"})} == {"own-b"}
        assert list(conn.execute(sql, {"owner": ""})) == []
