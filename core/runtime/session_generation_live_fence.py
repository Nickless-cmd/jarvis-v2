"""Experimental scoped SQL capability; no production trigger is installed here.

This is not yet a live migration fence. Callers must not use it to release the
stop barrier until all writers, deletion paths and connection types are covered.
"""
from __future__ import annotations

from contextlib import contextmanager
import sqlite3


def pilot_enabled():
    # No runtime switch until every writer and the migration barrier are safe.
    return False


def reset(conn):
    if getattr(conn, '_jarvis_generation_scope', None) is not None:
        conn._jarvis_generation_scope = None
        sqlite3.Connection.set_authorizer(conn, None)


@contextmanager
def authorize(conn, *, table, operation, session_id, generation, owner, workspace):
    from core.runtime.db_core import PooledConnection
    if not isinstance(conn, PooledConnection) or not conn.in_transaction:
        raise RuntimeError('pooled transaction required')
    if getattr(conn, '_jarvis_generation_scope', None) is not None:
        raise RuntimeError('nested session capability')
    if getattr(conn, '_jarvis_existing_authorizer', None) is not None:
        raise RuntimeError('connection already has an authorizer')
    if (not all(isinstance(value, str) and value for value in (table, operation, session_id, owner, workspace))
            or type(generation) is not int or generation <= 0 or operation not in {'INSERT', 'UPDATE', 'DELETE'}):
        raise ValueError('invalid session capability')
    scope = (table, operation, session_id, generation, owner, workspace)
    conn._jarvis_generation_scope = scope
    def authorizer(action, _a, _b, _db, _source):
        if action in (sqlite3.SQLITE_TRANSACTION, sqlite3.SQLITE_SAVEPOINT):
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK
    try:
        conn.create_function('jarvis_session_write_allowed', 6,
                             lambda *args: int(conn.in_transaction and getattr(conn, '_jarvis_generation_scope', None) == args))
        sqlite3.Connection.set_authorizer(conn, authorizer)
        yield
    finally:
        reset(conn)


@contextmanager
def event_insert_transaction(conn, *, session_id, generation, owner, workspace, lease_owner, lease_token):
    """Lock and verify the current session and lease before granting one table capability."""
    from datetime import UTC, datetime
    from core.runtime.db_core import PooledConnection
    from core.runtime.db_session_ledger import _parse
    if not isinstance(conn, PooledConnection) or conn.in_transaction:
        raise RuntimeError('fresh pooled connection required')
    conn.execute('BEGIN IMMEDIATE')
    try:
        def verify():
            row = conn.execute('''SELECT s.id,s.owner_user_id,u.workspace,u.deleted_at,
                                     l.owner,l.fencing_token,l.expires_at
                              FROM chat_sessions s JOIN users u ON u.user_id=s.owner_user_id
                              JOIN session_write_leases l ON l.session_id=s.session_id
                              WHERE s.session_id=?''', (session_id,)).fetchone()
            if (row is None or type(generation) is not int or row[0] != generation or row[1] != owner
                    or row[2] != workspace or row[3] is not None or row[4] != lease_owner
                    or type(lease_token) is not int or row[5] != lease_token
                    or _parse(str(row[6])) <= datetime.now(UTC)):
                raise RuntimeError('session authority changed')
        verify()
        with authorize(conn, table='session_events', operation='INSERT', session_id=session_id,
                       generation=generation, owner=owner, workspace=workspace):
            yield
        verify()
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
