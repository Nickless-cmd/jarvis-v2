#!/usr/bin/env python3
"""Retire the unused, empty legacy budget column without discarding data.

This is an explicit maintenance migration, not a per-request schema mutation.
The current runtime uses (run_id, round_key, call_id) and operation_key instead.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3


def migrate(conn: sqlite3.Connection, *, apply: bool = False) -> dict:
    if conn.in_transaction:
        raise ValueError('migration requires its own transaction')
    conn.execute('BEGIN IMMEDIATE' if apply else 'BEGIN')
    try:
        columns = {row[1]: row for row in conn.execute('PRAGMA table_info(execution_budget_calls)')}
        if not columns:
            raise ValueError('execution_budget_calls does not exist')
        if 'idempotency_key' not in columns:
            result = {'status': 'already_absent'}
        elif 'tool_name' in columns:
            #: `tool_name` findes kun i det NYE skema, hvor `idempotency_key`
            #: er genindfoert og faktisk bruges af afregningen (8/12-2026).
            #: At fjerne den her ville slette en kolonne i brug — scriptet er
            #: en engangs-migration for legacy-DB'er og skal naegte.
            result = {'status': 'in_use'}
        else:
            if conn.execute("SELECT 1 FROM execution_budget_calls WHERE coalesce(idempotency_key, '') <> '' LIMIT 1").fetchone():
                raise ValueError('refusing to discard nonempty idempotency_key values')
            rows = conn.execute('SELECT count(*) FROM execution_budget_calls').fetchone()[0]
            if apply:
                # SQLite refuses DROP if a dependent index/trigger/view needs it.
                conn.execute('ALTER TABLE execution_budget_calls DROP COLUMN idempotency_key')
            result = {'status': 'removed' if apply else 'eligible', 'rows_preserved': rows}
        conn.commit()
        return result
    except Exception:
        conn.rollback()
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, required=True)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    mode = 'rw' if args.apply else 'ro'
    with sqlite3.connect(f'{args.db.resolve().as_uri()}?mode={mode}', uri=True, timeout=5) as conn:
        print(json.dumps(migrate(conn, apply=args.apply)))


if __name__ == '__main__':
    main()
