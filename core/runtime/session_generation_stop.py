"""Explicit database stop for a future session-generation migration.

This is a write outage, not a generation fence that permits safe live writes.
It is never engaged automatically. Installation requires a caller-owned
transaction. Reopening is unavailable until a live fence is implemented.
"""
from __future__ import annotations

_TABLES = ('chat_sessions', 'chat_messages', 'session_events',
           'session_write_leases', 'projection_checkpoints', 'tool_router_decisions')
_OPERATIONS = ('INSERT', 'UPDATE', 'DELETE')


def _require_transaction(conn):
    if not conn.in_transaction:
        raise ValueError('caller transaction required')


def engage(conn):
    """Stop writes on the listed tables, including writes from old workers."""
    _require_transaction(conn)
    existing = {str(r[0]) for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not set(_TABLES) <= existing:
        raise RuntimeError('session generation stop tables are not initialized')
    triggers = {str(r[0]) for r in conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
    reserved = {f'session_generation_stop_{table}_{operation.lower()}'
                for table in _TABLES for operation in _OPERATIONS}
    if triggers & reserved:
        raise RuntimeError('reserved stop trigger already exists')
    for table in _TABLES:
        for operation in _OPERATIONS:
            name = f'session_generation_stop_{table}_{operation.lower()}'
            conn.execute(f'''CREATE TRIGGER {name} BEFORE {operation} ON {table}
                             BEGIN SELECT RAISE(ABORT, 'session generation stop'); END''')


def release(conn):
    """Refuse to reopen until a persistent live generation fence exists."""
    _require_transaction(conn)
    raise RuntimeError('safe live fence unavailable')
