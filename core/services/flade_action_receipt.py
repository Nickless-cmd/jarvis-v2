"""Durable at-most-once admission for deferred surface tool calls.

A claimed call is never redispatched automatically, even if its process dies
before storing the result. An unresolved claim means the outcome is unknown.
"""
from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any


def _connect():
    from core.runtime.db_core import connect
    conn = connect()
    conn.execute('PRAGMA busy_timeout = 5000')
    return conn


def _schema(conn) -> None:
    conn.execute('''CREATE TABLE IF NOT EXISTS flade_action_receipts (
        principal TEXT NOT NULL, workspace TEXT NOT NULL, conversation TEXT NOT NULL, action_id TEXT NOT NULL,
        payload_hash TEXT NOT NULL, outcome TEXT,
        PRIMARY KEY (principal, conversation, action_id)
    )''')
    # Reserve the legacy trigger name with an inert trigger. Older workers use
    # CREATE TRIGGER IF NOT EXISTS under this exact name and otherwise could
    # reinstall deletion after migration. Callers hold a write transaction so
    # replacing the former trigger and installing the guard are atomic.
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='chat_sessions'").fetchone():
        raise RuntimeError('chat session schema is not available')
    conn.execute('DROP TRIGGER IF EXISTS flade_action_receipts_session_delete')
    conn.execute('''CREATE TRIGGER flade_action_receipts_session_delete
        AFTER DELETE ON chat_sessions BEGIN SELECT 1; END''')


def migrate() -> None:
    """Install the guard with all workers stopped, before serving traffic."""
    with _connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        _schema(conn)


def claim(principal: str, workspace: str, conversation: str, action_id: str,
          payload: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
    """Atomically reserve a scoped id, or return its existing result/conflict."""
    from core.runtime.secrets import read_runtime_key

    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False,
                         separators=(',', ':'), allow_nan=False)
    # Do not generate a process-local fallback: receipt comparisons must use
    # the same durable key as authentication across processes and restarts.
    secret = read_runtime_key('jarvisx_auth_secret', env_override='JARVISX_AUTH_SECRET')
    if not isinstance(secret, str) or len(secret) < 32:
        raise RuntimeError('action receipt key unavailable')
    scoped = json.dumps([principal, workspace, conversation, action_id, encoded],
                        ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    digest = 'h1:' + hmac.new(secret.encode('utf-8'),
                              b'jarvis:flade-action-receipt:v1\0' + scoped,
                              hashlib.sha256).hexdigest()
    with _connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        _schema(conn)
        row = conn.execute(
            'SELECT payload_hash, outcome, workspace FROM flade_action_receipts '
            'WHERE principal=? AND conversation=? AND action_id=?',
            (principal, conversation, action_id),
        ).fetchone()
        if row:
            previous_hash = row[0]
            if row[2] != workspace or not isinstance(previous_hash, str):
                return 'conflict', None
            if previous_hash.startswith('h1:'):
                if (len(previous_hash) != 67 or
                        any(c not in '0123456789abcdef' for c in previous_hash[3:]) or
                        not hmac.compare_digest(previous_hash, digest)):
                    return 'conflict', None
            else:
                # Upgrade old unkeyed hashes only when the caller supplied the
                # exact old payload. A mismatch never changes the receipt.
                legacy = hashlib.sha256(encoded.encode('utf-8')).hexdigest()
                if (len(previous_hash) != 64 or
                        any(c not in '0123456789abcdef' for c in previous_hash) or
                        not hmac.compare_digest(previous_hash, legacy)):
                    return 'conflict', None
                conn.execute(
                    'UPDATE flade_action_receipts SET payload_hash=? '
                    'WHERE principal=? AND conversation=? AND action_id=?',
                    (digest, principal, conversation, action_id),
                )
            return ('complete', {'status': 'recorded', 'outcome': row[1], 'retryable': False}) if row[1] else ('unknown', None)
        conn.execute(
            'INSERT INTO flade_action_receipts '
            '(principal, workspace, conversation, action_id, payload_hash) VALUES (?, ?, ?, ?, ?)',
            (principal, workspace, conversation, action_id, digest),
        )
        return 'claimed', None


def revision(principal: str, workspace: str, conversation: str, prefix: str) -> int:
    """Number of settled dispatches for one server-derived action.

    This is the action's current revision. Unresolved and unknown outcomes do
    not advance it, so the same key stays claimed and is never redispatched.
    """
    with _connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        _schema(conn)
        row = conn.execute(
            'SELECT COUNT(*) FROM flade_action_receipts '
            'WHERE principal=? AND workspace=? AND conversation=? AND substr(action_id, 1, ?)=? '
            "AND outcome IN ('delivered', 'failed', 'approval_required')",
            (principal, workspace, conversation, len(prefix), prefix),
        ).fetchone()
    return int(row[0])


def finish(principal: str, workspace: str, conversation: str, action_id: str,
           outcome: str) -> None:
    # Only bounded enum values are stored; result and error payloads are not receipts.
    if outcome not in {"delivered", "failed", "unknown", "approval_required"}:
        raise ValueError('invalid receipt outcome')
    with _connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        _schema(conn)
        cur = conn.execute(
            'UPDATE flade_action_receipts SET outcome=? '
            'WHERE principal=? AND workspace=? AND conversation=? AND action_id=? AND outcome IS NULL',
            (outcome, principal, workspace, conversation, action_id),
        )
        if cur.rowcount != 1:
            raise RuntimeError('action receipt could not be settled')
