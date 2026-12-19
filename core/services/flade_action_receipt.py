"""Durable at-most-once admission for deferred surface tool calls.

A claimed call is never redispatched automatically, even if its process dies
before storing the result. An unresolved claim means the outcome is unknown.

Standard surface actions are keyed per rendered node. Before that they were keyed
per (message, tool, arguments): the *legacy* key. Legacy rows are never rewritten.
They count towards, and block, every node with that tool and arguments. Each node
claim is also mirrored into the legacy slot, so that rolled-back code still sees
it. ``mirror:<slot>:<node action id>`` rows tell mirror slots from real legacy
rows, and a mirror slot stays unresolved while any of its members is.

Three identities are kept apart. *Node*: which button (``std:<node>:<n>``).
*Transport*: the pilot client's ``actionId``, which only dedupes its own retries.
*Effect*: the underlying call (message, tool, arguments), stored in the legacy
slot ``std:<effect>:<n>``. Both paths reserve the effect slot, so neither a flag
switch nor a second client can run an unresolved effect again.

A pilot row from before this binding has no ``bound:<actionId>`` marker, and its
hash cannot be turned back into an effect. It therefore acts as a tombstone for
every effect the pilot could run, within its conversation: settled rows count in
the revision, unresolved ones block. It is read live, never migrated once, so
rows written by a rolled-back server are covered too.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import sqlite3
from typing import Any

_SETTLED = ('delivered', 'failed', 'approval_required')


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
    # Fence rolled-back pilot code, which only knows its transport id: it may not
    # admit a new one in a conversation that already holds effect receipts.
    conn.execute('''CREATE TRIGGER IF NOT EXISTS flade_action_receipts_effect_fence
        BEFORE INSERT ON flade_action_receipts
        WHEN instr(NEW.action_id, ':') = 0
         AND NOT EXISTS (SELECT 1 FROM flade_action_receipts WHERE principal = NEW.principal
             AND conversation = NEW.conversation AND action_id = 'bound:' || NEW.action_id)
         AND EXISTS (SELECT 1 FROM flade_action_receipts WHERE principal = NEW.principal
             AND conversation = NEW.conversation AND substr(action_id, 1, 4) = 'std:')
        BEGIN SELECT RAISE(ABORT, 'flade effect receipts require upgraded workers'); END''')


def migrate() -> None:
    """Install the guard with all workers stopped, before serving traffic."""
    with _connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        _schema(conn)
        conn.execute('''CREATE TABLE IF NOT EXISTS flade_action_receipt_migration (
            id INTEGER PRIMARY KEY CHECK (id = 1), applied_at TEXT NOT NULL
        )''')
        conn.execute(
            "INSERT OR IGNORE INTO flade_action_receipt_migration (id, applied_at) "
            "VALUES (1, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))")


def migration_verified() -> bool:
    """True only once ``migrate()`` has recorded the guard in this database."""
    with _connect() as conn:
        try:
            row = conn.execute(
                'SELECT 1 FROM flade_action_receipt_migration WHERE id = 1').fetchone()
        except sqlite3.OperationalError:  # marker table absent: never migrated
            return False
    return row is not None


def _secret() -> str:
    from core.runtime.secrets import read_runtime_key

    # Do not generate a process-local fallback: receipt comparisons must use
    # the same durable key as authentication across processes and restarts.
    secret = read_runtime_key('jarvisx_auth_secret', env_override='JARVISX_AUTH_SECRET')
    if not isinstance(secret, str) or len(secret) < 32:
        raise RuntimeError('action receipt key unavailable')
    return secret


def _encode(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, ensure_ascii=False,
                      separators=(',', ':'), allow_nan=False)


def _digest(secret: str, principal: str, workspace: str, conversation: str,
            action_id: str, encoded: str) -> str:
    scoped = json.dumps([principal, workspace, conversation, action_id, encoded],
                        ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return 'h1:' + hmac.new(secret.encode('utf-8'),
                            b'jarvis:flade-action-receipt:v1\0' + scoped,
                            hashlib.sha256).hexdigest()


def _admit(conn, principal: str, workspace: str, conversation: str, action_id: str,
           encoded: str, digest: str) -> tuple[str, dict[str, Any] | None]:
    """``claim`` inside the caller's write transaction."""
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


def claim(principal: str, workspace: str, conversation: str, action_id: str,
          payload: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
    """Atomically reserve a scoped id, or return its existing result/conflict."""
    encoded = _encode(payload)
    digest = _digest(_secret(), principal, workspace, conversation, action_id, encoded)
    with _connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        _schema(conn)
        return _admit(conn, principal, workspace, conversation, action_id, encoded, digest)


def _rows(conn, principal: str, workspace: str, conversation: str,
          prefix: str) -> list[tuple[str, str | None]]:
    return [(row[0], row[1]) for row in conn.execute(
        'SELECT action_id, outcome FROM flade_action_receipts '
        'WHERE principal=? AND workspace=? AND conversation=? AND substr(action_id, 1, ?)=?',
        (principal, workspace, conversation, len(prefix), prefix),
    ).fetchall()]


def _unbound_pilot_rows(conn, principal: str, conversation: str) -> list[tuple[str, str | None]]:
    """Pilot rows without an effect binding. Not filtered by workspace: wider is safer."""
    return [(row[0], row[1]) for row in conn.execute(
        'SELECT action_id, outcome FROM flade_action_receipts AS r '
        "WHERE principal=? AND conversation=? AND instr(action_id, ':')=0 AND NOT EXISTS ("
        'SELECT 1 FROM flade_action_receipts WHERE principal=r.principal '
        "AND conversation=r.conversation AND action_id='bound:' || r.action_id)",
        (principal, conversation),
    ).fetchall()]


def _state(conn, principal: str, workspace: str, conversation: str,
           node: str, legacy: str, pilot_effect: bool) -> tuple[int, str | None]:
    scope = (principal, workspace, conversation)
    # 'mirror:<slot>:std:<node>:<n>' -> '<slot>'
    mirrored = {marker[len('mirror:'):].split(':std:', 1)[0]
                for marker, _ in _rows(conn, *scope, 'mirror:' + legacy)}
    old = [row for row in _rows(conn, *scope, legacy) if row[0] not in mirrored]
    if pilot_effect:
        old += _unbound_pilot_rows(conn, principal, conversation)
    own = _rows(conn, *scope, node)
    current = sum(outcome in _SETTLED for _, outcome in old + own)
    for action_id, outcome in own:
        if outcome not in _SETTLED:
            return int(action_id[len(node):]), action_id
    return current, next((a for a, outcome in old if outcome not in _SETTLED), None)


def node_state(principal: str, workspace: str, conversation: str, node: str,
               legacy: str, *, pilot_effect: bool = False) -> tuple[int, str | None]:
    """``(revision, unresolved action id or None)`` for one node's action.

    The revision counts settled dispatches under the node key and under the
    legacy key, so a receipt written before the upgrade keeps its effect.
    ``pilot_effect``: the pilot could have run this call, so unbound rows apply.
    """
    with _connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        _schema(conn)
        return _state(conn, principal, workspace, conversation, node, legacy, pilot_effect)


def claim_node(principal: str, workspace: str, conversation: str, node: str,
               legacy: str, content_revision: int, payload: dict[str, Any], *,
               pilot_effect: bool = False) -> tuple[str, dict[str, Any] | None]:
    """Claim ``node<revision>`` and mirror it into the legacy slot, atomically."""
    secret = _secret()
    scope = (principal, workspace, conversation)
    action_id = f'{node}{content_revision}'
    encoded = _encode(payload)
    digest = _digest(secret, *scope, action_id, encoded)
    with _connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        _schema(conn)
        current, unresolved = _state(conn, *scope, node, legacy, pilot_effect)
        known = conn.execute(
            'SELECT 1 FROM flade_action_receipts WHERE principal=? AND conversation=? AND action_id=?',
            (principal, conversation, action_id),
        ).fetchone()
        if not known and (unresolved or current != content_revision):
            return 'unknown', None
        state = _admit(conn, *scope, action_id, encoded, digest)
        if state[0] != 'claimed':
            return state
        # The slot rolled-back code would claim next: it counts every settled row.
        old_revision = sum(outcome in _SETTLED for _, outcome in _rows(conn, *scope, legacy))
        slot = f'{legacy}{old_revision}'
        slot_digest = _digest(secret, *scope, slot,
                              _encode({**payload, 'contentRevision': old_revision}))
        for row_id, row_hash in ((slot, slot_digest), (f'mirror:{slot}:{action_id}', digest)):
            conn.execute(
                'INSERT OR IGNORE INTO flade_action_receipts '
                '(principal, workspace, conversation, action_id, payload_hash) VALUES (?, ?, ?, ?, ?)',
                (*scope, row_id, row_hash),
            )
        return state


def claim_effect(principal: str, workspace: str, conversation: str, action_id: str,
                 effect: str, content_revision: int,
                 payload: dict[str, Any]) -> tuple[str, dict[str, Any] | None, int]:
    """Reserve a pilot transport id together with the effect slot, atomically.

    Returns ``(state, previous, revision)``. A known ``action_id`` answers from its
    own row. A new one is admitted only when the effect has no unresolved receipt
    (``unknown``) and ``content_revision`` is its current revision (``stale``).
    """
    secret = _secret()
    scope = (principal, workspace, conversation)
    encoded = _encode(payload)
    digest = _digest(secret, *scope, action_id, encoded)
    with _connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        _schema(conn)
        known = conn.execute(
            'SELECT 1 FROM flade_action_receipts WHERE principal=? AND conversation=? AND action_id=?',
            (principal, conversation, action_id),
        ).fetchone()
        if known:
            return (*_admit(conn, *scope, action_id, encoded, digest), content_revision)
        rows = _rows(conn, *scope, effect) + _unbound_pilot_rows(conn, principal, conversation)
        current = sum(outcome in _SETTLED for _, outcome in rows)
        if any(outcome not in _SETTLED for _, outcome in rows):
            return 'unknown', None, current
        if content_revision != current:
            return 'stale', None, current
        # Slot numbers count the effect's own rows only, as rolled-back code does.
        slot = f'{effect}{sum(o in _SETTLED for _, o in _rows(conn, *scope, effect))}'
        # The marker goes first: the fence trigger requires it.
        for row_id, row_hash in ((f'bound:{action_id}', digest), (action_id, digest),
                                 (slot, _digest(secret, *scope, slot, encoded))):
            conn.execute(
                'INSERT INTO flade_action_receipts '
                '(principal, workspace, conversation, action_id, payload_hash) VALUES (?, ?, ?, ?, ?)',
                (*scope, row_id, row_hash),
            )
        return 'claimed', None, current


def finish_effect(principal: str, workspace: str, conversation: str, action_id: str,
                  effect: str, outcome: str) -> None:
    """Settle the transport row and its effect slot in one transaction."""
    if outcome not in {"delivered", "failed", "unknown", "approval_required"}:
        raise ValueError('invalid receipt outcome')
    with _connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        _schema(conn)
        # While this claim is open nothing else can take a slot, so the only
        # unsettled effect row is the one reserved together with ``action_id``.
        cur = conn.execute(
            'UPDATE flade_action_receipts SET outcome=? WHERE principal=? AND workspace=? '
            'AND conversation=? AND (action_id=? OR substr(action_id, 1, ?)=?) AND outcome IS NULL',
            (outcome, principal, workspace, conversation, action_id, len(effect), effect),
        )
        if cur.rowcount != 2:
            raise RuntimeError('action receipt could not be settled')


def _settle_mirror(conn, principal: str, workspace: str, conversation: str,
                   action_id: str, outcome: str) -> None:
    """Settle this member; settle its legacy slot once no member is unresolved."""
    scope = (principal, workspace, conversation)
    suffix = ':' + action_id
    markers = conn.execute(
        'SELECT action_id FROM flade_action_receipts WHERE principal=? AND workspace=? '
        "AND conversation=? AND substr(action_id, 1, 7)='mirror:' AND substr(action_id, ?)=?",
        (*scope, -len(suffix), suffix),
    ).fetchall()
    for marker in [row[0] for row in markers]:
        conn.execute(
            'UPDATE flade_action_receipts SET outcome=? '
            'WHERE principal=? AND workspace=? AND conversation=? AND action_id=?',
            (outcome, *scope, marker),
        )
        slot = marker[len('mirror:'):-len(suffix)]
        members = _rows(conn, *scope, f'mirror:{slot}:')
        if all(result in _SETTLED for _, result in members):
            total = 'delivered' if any(r == 'delivered' for _, r in members) else 'failed'
            conn.execute(
                'UPDATE flade_action_receipts SET outcome=? WHERE principal=? AND workspace=? '
                'AND conversation=? AND action_id=? AND outcome IS NULL',
                (total, *scope, slot),
            )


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
        _settle_mirror(conn, principal, workspace, conversation, action_id, outcome)
