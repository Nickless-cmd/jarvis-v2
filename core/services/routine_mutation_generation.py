"""SQLite generation evidence for future approval-bound Routine mutations.

Install under a stopped-worker migration barrier, before enabling any consumer.
This does not authorize or dispatch actions, nor fence legacy entry points.
Generation rows are tombstones: routine deletion must never delete them.
"""
from __future__ import annotations

_TRIGGER_SQL = {
    'routine_mutation_generation_insert': '''CREATE TRIGGER routine_mutation_generation_insert
        AFTER INSERT ON routines BEGIN
        INSERT INTO routine_mutation_generations (routine_id, generation)
        VALUES (NEW.routine_id, 1) ON CONFLICT(routine_id)
        DO UPDATE SET generation = generation + 1;
        END''',
    'routine_mutation_generation_update': '''CREATE TRIGGER routine_mutation_generation_update
        AFTER UPDATE ON routines BEGIN
        INSERT INTO routine_mutation_generations (routine_id, generation)
        VALUES (NEW.routine_id, 1) ON CONFLICT(routine_id)
        DO UPDATE SET generation = generation + 1;
        END''',
    'routine_mutation_generation_delete': '''CREATE TRIGGER routine_mutation_generation_delete
        AFTER DELETE ON routines BEGIN
        INSERT INTO routine_mutation_generations (routine_id, generation)
        VALUES (OLD.routine_id, 1) ON CONFLICT(routine_id)
        DO UPDATE SET generation = generation + 1;
        END''',
}


def _normal(sql: str) -> str:
    return ' '.join(sql.split()).lower()


def verify(conn) -> None:
    for name, expected in _TRIGGER_SQL.items():
        row = conn.execute("SELECT tbl_name, sql FROM sqlite_master WHERE type='trigger' AND name=?", (name,)).fetchone()
        if not row or row[0] != 'routines' or _normal(row[1] or '') != _normal(expected):
            raise RuntimeError('routine generation barrier is unavailable')


def install() -> None:
    """Install exactly once; a damaged existing barrier must never be repaired silently."""
    from core.runtime.db_core import connect
    with connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='routine_mutation_generations'").fetchone()
        if exists:
            verify(conn)
            return
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='routines'").fetchone():
            raise RuntimeError('routine schema is unavailable')
        conn.execute('''CREATE TABLE routine_mutation_generations (
            routine_id TEXT PRIMARY KEY, generation INTEGER NOT NULL CHECK(generation >= 1))''')
        conn.execute('INSERT INTO routine_mutation_generations SELECT routine_id, 1 FROM routines')
        for sql in _TRIGGER_SQL.values():
            conn.execute(sql)
        verify(conn)


def current(conn, routine_id: str) -> int:
    """Read inside the caller's write transaction; validate barrier every time."""
    verify(conn)
    row = conn.execute('SELECT generation FROM routine_mutation_generations WHERE routine_id=?', (routine_id,)).fetchone()
    if not row or type(row[0]) is not int or row[0] < 1:
        raise RuntimeError('routine generation is unavailable')
    return row[0]
