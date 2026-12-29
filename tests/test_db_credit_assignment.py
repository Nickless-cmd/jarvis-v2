"""Tests for db_credit_assignment — Lag 1 credit assignment module."""

import sqlite3

from core.runtime.db_credit_assignment import _migrate_table, ensure_credit_assignment_tables


def test_migrate_table_noop_on_missing_table():
    """_migrate_table should not raise when table doesn't exist yet."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    # Table does not exist — should be silent no-op
    _migrate_table(conn, "nonexistent_table", [("col_a", "TEXT")])
    conn.close()


def test_migrate_table_adds_columns_to_existing_table():
    """_migrate_table should add missing columns to an existing table."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE test_t (id INTEGER PRIMARY KEY)")
    conn.commit()

    _migrate_table(conn, "test_t", [("new_col", "TEXT NOT NULL DEFAULT 'x'")])

    # Verify column was added
    cols = {row[1] for row in conn.execute("PRAGMA table_info(test_t)")}
    assert "new_col" in cols
    conn.close()


def test_migrate_table_idempotent():
    """_migrate_table should not fail when column already exists."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE test_t (id INTEGER PRIMARY KEY, existing TEXT)")
    conn.commit()

    # First call adds nothing (column exists)
    _migrate_table(conn, "test_t", [("existing", "TEXT")])
    # Second call should also be fine
    _migrate_table(conn, "test_t", [("existing", "TEXT")])
    conn.close()


def test_ensure_credit_assignment_tables_noop_on_empty_db():
    """ensure_credit_assignment_tables should not raise on a fresh DB with no tables."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    # Fresh DB — no cognitive_decisions table exists yet
    ensure_credit_assignment_tables(conn)
    conn.close()


def test_ensure_credit_assignment_tables_with_existing_table():
    """ensure_credit_assignment_tables should add columns when table exists."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    # Create the table as init_db would (simplified)
    conn.execute(
        """CREATE TABLE cognitive_decisions (
            decision_id TEXT PRIMARY KEY,
            title TEXT, context TEXT, options TEXT, decision TEXT,
            why TEXT, regrets TEXT, refs TEXT, created_at TEXT
        )"""
    )
    conn.execute(
        """CREATE TABLE runtime_self_review_outcomes (
            outcome_id TEXT PRIMARY KEY,
            outcome_type TEXT, canonical_key TEXT, status TEXT,
            title TEXT, summary TEXT, rationale TEXT,
            source_kind TEXT, confidence TEXT, evidence_summary TEXT,
            support_summary TEXT, status_reason TEXT,
            review_run_id TEXT, session_id TEXT,
            support_count INTEGER, session_count INTEGER, merge_count INTEGER,
            created_at TEXT, updated_at TEXT
        )"""
    )
    conn.commit()

    ensure_credit_assignment_tables(conn)

    # Verify columns were added
    cd_cols = {row[1] for row in conn.execute("PRAGMA table_info(cognitive_decisions)")}
    assert "kind" in cd_cols
    assert "outcome_aggregate" in cd_cols

    rsro_cols = {row[1] for row in conn.execute("PRAGMA table_info(runtime_self_review_outcomes)")}
    assert "decision_id" in rsro_cols
    assert "credit_score" in rsro_cols

    conn.close()


# ── Beslutningsgrundlag frosset ved agent-udfald (16/11-2026) ──────────────
#
# Eksperimentet «beslutningskvalitet vs. udfald» kan ikke måles hvis
# begrundelsen skrives EFTER handlingen. Disse tests beviser at rækken
# skrives når udfaldet bliver terminalt, at den bærer assignment_id i refs,
# og at `decision` er TOM — grundlaget er frosset, valget er ikke taget.


def _frosset_db(monkeypatch):
    """Midlertidig DB med de tabeller funktionen rører."""
    import core.runtime.db_credit_assignment as mod

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(
        """CREATE TABLE cognitive_decisions (
               decision_id TEXT PRIMARY KEY, title TEXT NOT NULL DEFAULT '',
               context TEXT NOT NULL DEFAULT '', options TEXT NOT NULL DEFAULT '[]',
               decision TEXT NOT NULL DEFAULT '', why TEXT NOT NULL DEFAULT '',
               regrets TEXT NOT NULL DEFAULT '[]', refs TEXT NOT NULL DEFAULT '[]',
               created_at TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'conversational',
               outcome_aggregate REAL)"""
    )
    conn.commit()
    monkeypatch.setattr(mod, "connect", lambda: conn)
    return mod, conn


def test_agent_udfald_fryser_grundlag_med_assignment_i_refs(monkeypatch):
    mod, conn = _frosset_db(monkeypatch)

    decision_id = mod.record_agent_outcome_choice(
        assignment_id="asg-test123",
        agent_id="agent-abc",
        parent_run_id="run-parent",
        status="failed",
        summary="agenten fejlede i værktøjskaldet",
        error_code="TOOL_ERROR",
        error_phase="execute",
        attempt_run_ids=["run-1", "run-2"],
    )

    assert decision_id is not None
    row = conn.execute(
        "SELECT * FROM cognitive_decisions WHERE decision_id=?", (decision_id,)
    ).fetchone()
    assert row is not None
    assert row["kind"] == "agent_outcome"
    # Koblingen til udfaldet er mekanisk, ikke rekonstrueret bagefter.
    refs = __import__("json").loads(row["refs"])
    assert refs == [{"kind": "agent_assignment", "id": "asg-test123"}]
    # Grundlaget er frosset: valget er IKKE taget endnu.
    assert row["decision"] == ""
    assert row["why"] == ""
    assert row["outcome_aggregate"] is None
    # Alternativerne er de handlinger der var mulige på det tidspunkt.
    options = __import__("json").loads(row["options"])
    assert len(options) >= 3
    # Fejlkonteksten er bevaret, så grundlaget kan læses uden at slå op igen.
    ctx = __import__("json").loads(row["context"])
    assert ctx["assignment_id"] == "asg-test123"
    assert ctx["error_code"] == "TOOL_ERROR"
    assert ctx["attempt_run_ids"] == ["run-1", "run-2"]
    conn.close()


def test_agent_udfald_skriver_ikke_naar_db_fejler(monkeypatch):
    """En fejl i grundlags-skrivningen må ikke kaste — udfaldet er det primære."""
    import core.runtime.db_credit_assignment as mod

    def _boom():
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(mod, "connect", _boom)
    assert mod.record_agent_outcome_choice(
        assignment_id="asg-x", agent_id="a", parent_run_id="r", status="failed"
    ) is None


def test_last_twenty_scores_use_index_without_sort():
    with sqlite3.connect(":memory:") as conn:
        conn.execute("CREATE TABLE runtime_self_review_outcomes(created_at TEXT)")
        ensure_credit_assignment_tables(conn)
        ensure_credit_assignment_tables(conn)
        plan = conn.execute("""EXPLAIN QUERY PLAN SELECT credit_score FROM runtime_self_review_outcomes
                               WHERE decision_id=? AND credit_score IS NOT NULL
                               ORDER BY created_at DESC LIMIT 20""", ("test",)).fetchall()
        assert len(plan) == 1 and "idx_review_credit_by_decision" in plan[0][3]
