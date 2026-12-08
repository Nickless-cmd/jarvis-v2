import sqlite3

import pytest

from core.services import execution_budget
from scripts.retire_execution_budget_idempotency import migrate


def legacy():
    conn = sqlite3.connect(':memory:')
    execution_budget._ensure(conn)
    conn.execute("ALTER TABLE execution_budget_calls ADD COLUMN idempotency_key TEXT NOT NULL DEFAULT ''")
    conn.execute("INSERT INTO execution_budget_calls (run_id,round_key,call_id,forsog,settled) VALUES ('r','round','c',3,1)")
    conn.commit()
    return conn


def test_removes_only_unused_column_and_matches_fresh_schema():
    with legacy() as conn, sqlite3.connect(':memory:') as fresh:
        before = conn.execute('SELECT run_id,round_key,call_id,forsog,settled FROM execution_budget_calls').fetchall()
        assert migrate(conn) == {'status': 'eligible', 'rows_preserved': 1}
        assert 'idempotency_key' in [r[1] for r in conn.execute('PRAGMA table_info(execution_budget_calls)')]
        assert migrate(conn, apply=True) == {'status': 'removed', 'rows_preserved': 1}
        assert conn.execute('SELECT run_id,round_key,call_id,forsog,settled FROM execution_budget_calls').fetchall() == before
        execution_budget._ensure(fresh)
        assert conn.execute('PRAGMA table_info(execution_budget_calls)').fetchall() == fresh.execute('PRAGMA table_info(execution_budget_calls)').fetchall()
        assert migrate(conn, apply=True) == {'status': 'already_absent'}


def test_refuses_nonempty_column_without_data_loss():
    with legacy() as conn:
        conn.execute("UPDATE execution_budget_calls SET idempotency_key='must-preserve'")
        conn.commit()
        with pytest.raises(ValueError, match='nonempty'):
            migrate(conn, apply=True)
        assert conn.execute('SELECT idempotency_key FROM execution_budget_calls').fetchone()[0] == 'must-preserve'
        assert not conn.in_transaction


def test_dependent_index_rolls_back_migration():
    with legacy() as conn:
        conn.execute('CREATE INDEX legacy_key ON execution_budget_calls(idempotency_key)')
        with pytest.raises(sqlite3.OperationalError):
            migrate(conn, apply=True)
        assert conn.execute('SELECT count(*) FROM execution_budget_calls').fetchone()[0] == 1
        assert conn.execute('SELECT idempotency_key FROM execution_budget_calls').fetchone()[0] == ''
