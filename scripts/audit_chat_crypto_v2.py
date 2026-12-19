#!/usr/bin/env python3
"""Read-only inventory of v2 ciphertext; never claims fleet rollback safety."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sqlite3
import sys


def _quote(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def inspect_database(path: Path) -> dict[str, int]:
    if not path.is_file():
        raise ValueError('database unavailable')
    counts = {name: 0 for name in ('chat_messages', 'chat_sessions', 'session_events',
                                     'visible_runs', 'visible_work_notes', 'other')}
    with sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True) as conn:
        # All database counts come from one consistent SQLite read snapshot.
        conn.execute('BEGIN')
        tables = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
        for (table,) in tables:
            columns = conn.execute('SELECT name FROM pragma_table_info(?)', (table,)).fetchall()
            for (column,) in columns:
                sql = f'SELECT COUNT(*) FROM {_quote(table)} WHERE instr(CAST({_quote(column)} AS TEXT), ?) > 0'
                count = int(conn.execute(sql, ('enc:v2:',)).fetchone()[0])
                counts[table if table in counts and table != 'other' else 'other'] += count
    return counts


def inspect_pastes(path: Path) -> int:
    if not path.is_dir() or path.is_symlink():
        raise ValueError('paste directory unavailable')
    total = 0
    def inaccessible(exc):
        raise exc
    for root, dirs, files in os.walk(path, onerror=inaccessible, followlinks=False):
        for name in dirs + files:
            if (Path(root) / name).is_symlink():
                raise ValueError('paste directory contains a symlink')
        for name in files:
            item = Path(root) / name
            marker = b'enc:v2:'
            tail = b''
            with item.open('rb') as stream:
                while chunk := stream.read(65536):
                    block = tail + chunk
                    if marker in block:
                        total += 1
                        break
                    tail = block[-(len(marker) - 1):]
    return total


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', required=True, type=Path)
    parser.add_argument('--paste-dir', required=True, type=Path)
    args = parser.parse_args()
    try:
        database_counts = inspect_database(args.db)
        report = {
            'database_matches': sum(database_counts.values()),
            'database_by_store': database_counts,
            'paste_files_with_matches': inspect_pastes(args.paste_dir),
            # Backups, other stores, processes and concurrent writes require
            # independent inventory and draining, even when both counts are 0.
            'safe_to_rollback': False,
        }
    except (OSError, sqlite3.Error, ValueError):
        print('audit incomplete: an input could not be inspected', file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
