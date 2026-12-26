"""Bounded durable evidence for an offered surface after a normal terminal.

This store contains hashes, never bearer tokens, raw nonces or surface text.
Only the trusted stream wrapper may call issue/finish. A ticket is not a
substitute for fresh authorization: consumers must check account, revocation,
owner, expiry and ticket within their *same* write transaction.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import sqlite3
import time
from dataclasses import dataclass

from core.services.flade_render_ack_state import RunScope, Ticket

_PENDING_SECONDS = 600
_TERMINAL_SECONDS = 120
_CAPACITY = 4096


@dataclass(frozen=True, slots=True)
class AuthorityStamp:
    generation: int
    epoch: int


def _connect():
    from core.runtime import db_core
    return sqlite3.connect(str(db_core.DB_PATH), timeout=.1, isolation_level=None)


def initialize() -> None:
    """Install the bounded store and automatic session/account deletion hooks."""
    with _connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute('''CREATE TABLE IF NOT EXISTS flade_late_tickets (
            principal TEXT NOT NULL, workspace TEXT NOT NULL,
            session_id TEXT NOT NULL, run_id TEXT NOT NULL, producer_run TEXT NOT NULL,
            connection_id TEXT NOT NULL, surface_id TEXT NOT NULL,
            revision INTEGER NOT NULL, nonce_hash BLOB NOT NULL,
            surface_hash TEXT NOT NULL, terminal INTEGER NOT NULL DEFAULT 0,
            followup_id TEXT NOT NULL DEFAULT '',
            expires REAL NOT NULL, session_generation INTEGER,
            PRIMARY KEY (connection_id, surface_id, revision)
        )''')
        columns = {row[1] for row in conn.execute('PRAGMA table_info(flade_late_tickets)')}
        if 'session_generation' not in columns:
            # Existing tickets lack provenance and remain unreadable.
            conn.execute('ALTER TABLE flade_late_tickets ADD COLUMN session_generation INTEGER')
        if 'authority_epoch' not in columns:
            conn.execute('ALTER TABLE flade_late_tickets ADD COLUMN authority_epoch INTEGER')
        if 'failure_context' not in columns:
            # Kompakt JSON {type,title,failed_at} skrevet i samme transaktion som den sene fejl (flade_late_followup.deliver).
            conn.execute('ALTER TABLE flade_late_tickets ADD COLUMN failure_context TEXT')
        if 'observation' not in columns:
            # Existing rows have no reliable outcome provenance.
            conn.execute("ALTER TABLE flade_late_tickets ADD COLUMN observation TEXT NOT NULL DEFAULT 'unknown'")
        from core.services import routine_pause_authority_epoch
        routine_pause_authority_epoch.install_shared(conn)
        conn.execute('CREATE INDEX IF NOT EXISTS idx_flade_late_expiry ON flade_late_tickets(expires)')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_flade_late_session_pending ON flade_late_tickets(session_id, followup_id)')
        conn.execute('''CREATE TRIGGER IF NOT EXISTS flade_late_session_delete
            AFTER DELETE ON chat_sessions BEGIN
            DELETE FROM flade_late_tickets WHERE session_id=OLD.session_id; END''')
        conn.execute('''CREATE TRIGGER IF NOT EXISTS flade_late_user_delete
            AFTER DELETE ON users BEGIN
            DELETE FROM flade_late_tickets WHERE principal=OLD.user_id; END''')
        conn.execute('''CREATE TRIGGER IF NOT EXISTS flade_late_user_deactivate
            AFTER UPDATE OF deleted_at ON users WHEN NEW.deleted_at IS NOT NULL BEGIN
            DELETE FROM flade_late_tickets WHERE principal=NEW.user_id; END''')
        conn.execute('''CREATE TRIGGER IF NOT EXISTS flade_late_session_owner_change
            AFTER UPDATE OF owner_user_id ON chat_sessions WHEN NEW.owner_user_id IS NOT OLD.owner_user_id BEGIN
            DELETE FROM flade_late_tickets WHERE session_id=OLD.session_id; END''')
        conn.execute('''CREATE TRIGGER IF NOT EXISTS flade_late_user_authority_change
            AFTER UPDATE OF workspace,role ON users
            WHEN NEW.workspace IS NOT OLD.workspace OR NEW.role IS NOT OLD.role BEGIN
            DELETE FROM flade_late_tickets WHERE principal=OLD.user_id; END''')




def _nonce_hash(value: str) -> bytes:
    if not isinstance(value, str) or not value.isascii() or not 1 <= len(value) <= 200:
        raise ValueError('invalid ticket')
    return hashlib.sha256(value.encode('ascii')).digest()


def surface_tag(scope: RunScope, surface_hash: str, *, producer_run: str = '') -> str:
    """Domain-separated scoped MAC; auth-secret rotation invalidates old tags."""
    from core.runtime.secrets import read_runtime_key
    if not isinstance(scope, RunScope) or not re.fullmatch('[0-9a-f]{64}', surface_hash):
        raise ValueError('invalid surface digest')
    secret = read_runtime_key('jarvisx_auth_secret', env_override='JARVISX_AUTH_SECRET')
    if not isinstance(secret, str) or len(secret) < 32:
        raise ValueError('invalid signing key')
    actual_producer = producer_run or scope.run
    if not isinstance(actual_producer, str) or not 1 <= len(actual_producer) <= 200:
        raise ValueError('invalid producer')
    body = json.dumps([scope.principal, scope.workspace, scope.session, scope.run, actual_producer, surface_hash],
                      ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return hmac.new(secret.encode('utf-8'), b'jarvis:late-render-surface:v1\0' + body, hashlib.sha256).hexdigest()


def capture_generation(scope: RunScope) -> AuthorityStamp | None:
    """Capture the currently active canonical owner and session generation."""
    if not isinstance(scope, RunScope):
        return None
    try:
        with _connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            from core.services.routine_pause_authority_epoch import verify_shared
            verify_shared(conn)
            row = conn.execute('''SELECT s.id,s.flade_authority_epoch FROM chat_sessions s JOIN users u ON u.user_id=s.owner_user_id
                                  WHERE s.session_id=? AND s.owner_user_id=? AND u.workspace=?
                                    AND u.deleted_at IS NULL''',
                               (scope.session, scope.principal, scope.workspace)).fetchone()
            return AuthorityStamp(row[0], row[1]) if row and type(row[0]) is int and row[0] > 0 and type(row[1]) is int and row[1] >= 0 else None
    except (sqlite3.Error, PermissionError):
        return None


def issue(scope: RunScope, connection: str, ticket: Ticket, surface_hash: str, *, producer_run: str = '',
          expected_generation: AuthorityStamp | None = None) -> bool:
    """Record an existing trusted offer; capacity or uncertainty fails closed."""
    if (not isinstance(scope, RunScope) or not isinstance(ticket, Ticket)
            or not isinstance(expected_generation, AuthorityStamp)
            or type(expected_generation.generation) is not int or expected_generation.generation <= 0
            or type(expected_generation.epoch) is not int or expected_generation.epoch < 0
            or not isinstance(connection, str) or not 1 <= len(connection) <= 200
            or not isinstance(ticket.surface_id, str) or not 1 <= len(ticket.surface_id) <= 200
            or type(ticket.revision) is not int or ticket.revision != 1
            or not isinstance(surface_hash, str) or not re.fullmatch('[0-9a-f]{64}', surface_hash)):
        return False
    try:
        actual_producer = producer_run or scope.run
        if not isinstance(actual_producer, str) or not 1 <= len(actual_producer) <= 200:
            return False
        digest = _nonce_hash(ticket.nonce)
        tag = surface_tag(scope, surface_hash, producer_run=actual_producer)
        now = time.time()
        with _connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            from core.services.routine_pause_authority_epoch import verify_shared
            verify_shared(conn)
            row = conn.execute('''SELECT 1 FROM chat_sessions s JOIN users u ON u.user_id=s.owner_user_id
                                  WHERE s.session_id=? AND s.id=? AND s.flade_authority_epoch=? AND s.owner_user_id=? AND u.workspace=?
                                    AND u.deleted_at IS NULL''',
                               (scope.session, expected_generation.generation, expected_generation.epoch, scope.principal, scope.workspace)).fetchone()
            if not row:
                return False
            _prune_locked(conn, now)
            if conn.execute('SELECT COUNT(*) FROM flade_late_tickets').fetchone()[0] >= _CAPACITY:
                conn.rollback()
                return False
            conn.execute('''INSERT INTO flade_late_tickets
                (principal,workspace,session_id,run_id,producer_run,connection_id,surface_id,revision,nonce_hash,surface_hash,expires,session_generation,authority_epoch,observation)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                (scope.principal, scope.workspace, scope.session, scope.run, actual_producer, connection,
                 ticket.surface_id, ticket.revision, digest, tag, now + _PENDING_SECONDS,
                 expected_generation.generation, expected_generation.epoch, 'unknown'))
            conn.commit()
            return True
    except Exception:
        return False


def finish(scope: RunScope, connection: str, *, terminal: bool) -> bool:
    """Commit evidence only after normal delivery; disconnect drops it."""
    if not isinstance(scope, RunScope) or not isinstance(connection, str) or type(terminal) is not bool:
        return False
    try:
        with _connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            from core.services.routine_pause_authority_epoch import verify_shared
            verify_shared(conn)
            params = (scope.principal, scope.workspace, scope.session, scope.run, connection)
            where = 'principal=? AND workspace=? AND session_id=? AND run_id=? AND connection_id=?'
            if terminal:
                conn.execute('UPDATE flade_late_tickets SET terminal=1, expires=MIN(expires, ?) WHERE terminal=0 AND ' + where,
                             (time.time() + _TERMINAL_SECONDS, *params))
            else:
                # En uafklaret fejl fra den AKTIVE tur (`mark_active_failure`) er evidens til naeste tur og maa overleve at den aktive genopretning er
                # forbrugt (`was_recovered` ⇒ terminal=False): raekken beholdes som terminal med ticketens normale levetid. INGEN sentinel i followup_id:
                # `_prune_locked` bevarer raekker med et followup_id uden tilhoerende besked som «durable projection work» for evigt (laekage + kapacitet).
                # Duplet-notits forhindres i stedet af `flade_late_followup.deliver`, der afviser en raekke med failure_context via='aktiv'.
                conn.execute('DELETE FROM flade_late_tickets WHERE failure_context IS NULL AND ' + where, params)
                conn.execute("UPDATE flade_late_tickets SET terminal=1, expires=MIN(expires, ?) WHERE failure_context IS NOT NULL AND " + where,
                             (time.time() + _TERMINAL_SECONDS, *params))
            conn.commit()
        return True
    except (sqlite3.Error, PermissionError):
        return False


# En raekke med failure_context via='aktiv' er KUN feedback-evidens til naeste tur: den er usynlig for alle sene/aktive opslag (ingen sen notits, ingen sen positiv,
# ingen genaabning) — samme invariant som foer rækken blev bevaret (tests/test_flade_ack_two_process.py).
def lookup_evidence_locked(conn, scope: RunScope, connection: str, ticket: Ticket, *, now: float) -> tuple[str, str] | None:
    """Read exact terminal evidence; acceptance must hold a write lock."""
    if not isinstance(scope, RunScope) or not isinstance(ticket, Ticket) or type(ticket.revision) is not int:
        return None
    try:
        from core.services.routine_pause_authority_epoch import verify_shared
        verify_shared(conn)
        digest = _nonce_hash(ticket.nonce)
        row = conn.execute('''SELECT t.nonce_hash,t.surface_hash,t.producer_run FROM flade_late_tickets t
            JOIN chat_sessions s ON s.session_id=t.session_id AND s.id=t.session_generation
                                AND s.flade_authority_epoch=t.authority_epoch AND s.owner_user_id=t.principal
            JOIN users u ON u.user_id=t.principal AND u.workspace=t.workspace AND u.deleted_at IS NULL
            WHERE t.principal=? AND t.workspace=? AND t.session_id=? AND t.run_id=? AND t.connection_id=?
              AND t.surface_id=? AND t.revision=? AND t.terminal=1 AND t.expires>?
              AND (t.failure_context IS NULL OR t.failure_context NOT LIKE '%"via":"aktiv"%')''',
            (scope.principal, scope.workspace, scope.session, scope.run, connection,
             ticket.surface_id, ticket.revision, now)).fetchone()
        if row and hmac.compare_digest(bytes(row[0]), digest):
            return str(row[1]), str(row[2])
    except (sqlite3.Error, ValueError, TypeError, PermissionError):
        pass
    return None


def active_offer_authorized_locked(conn, scope: RunScope, connection: str, ticket: Ticket, *, now: float) -> bool:
    """Revalidate the issued offer and its captured session authority under lock."""
    if not isinstance(scope, RunScope) or not isinstance(ticket, Ticket) or type(ticket.revision) is not int:
        return False
    try:
        from core.services.routine_pause_authority_epoch import verify_shared
        verify_shared(conn)
        digest = _nonce_hash(ticket.nonce)
        row = conn.execute('''SELECT t.nonce_hash FROM flade_late_tickets t
            JOIN chat_sessions s ON s.session_id=t.session_id AND s.id=t.session_generation
              AND s.flade_authority_epoch=t.authority_epoch AND s.owner_user_id=t.principal
            JOIN users u ON u.user_id=t.principal AND u.workspace=t.workspace AND u.deleted_at IS NULL
            WHERE t.principal=? AND t.workspace=? AND t.session_id=? AND t.run_id=?
              AND t.connection_id=? AND t.surface_id=? AND t.revision=? AND t.expires>?
              AND (t.failure_context IS NULL OR t.failure_context NOT LIKE '%"via":"aktiv"%')''',
            (scope.principal, scope.workspace, scope.session, scope.run, connection,
             ticket.surface_id, ticket.revision, now)).fetchone()
        return bool(row and hmac.compare_digest(bytes(row[0]), digest))
    except (sqlite3.Error, ValueError, TypeError, PermissionError):
        return False


def lookup_locked(conn, scope: RunScope, connection: str, ticket: Ticket, *, now: float) -> str | None:
    evidence = lookup_evidence_locked(conn, scope, connection, ticket, now=now)
    return evidence[0] if evidence else None


def _prune_locked(conn, now: float) -> int:
    # A committed ledger event whose compatibility row is missing is durable
    # projection work, not an expired client credential. Keep its bounded
    # marker until projection succeeds or the account/session is deleted.
    return int(conn.execute('''DELETE FROM flade_late_tickets WHERE expires <= ?
        AND (followup_id = '' OR EXISTS (SELECT 1 FROM chat_messages m
             WHERE m.session_id=flade_late_tickets.session_id AND m.message_id=flade_late_tickets.followup_id))''', (now,)).rowcount)


def prune_expired() -> int:
    """Remove expired records; safe before first initialization."""
    try:
        with _connect() as conn:
            return _prune_locked(conn, time.time())
    except sqlite3.Error:
        return 0


def mark_active_failure(scope: RunScope, surfaces: list[tuple[str, dict]]) -> int:
    """Skriv `failure_context` (via='aktiv') paa tickets for flader hvis render_failed blev observeret i den AKTIVE tur og forblev uafklaret.

    Rører kun raekker der allerede er `observation='render_failed'` for præcis dette scope+run (sat af flade_ack_authority) og endnu ingen kontekst har
    (en senere/sen fejl overskriver ikke og dubleres ikke). Returnerer antal raekker. Metadata er type/titel — aldrig fladens indhold.
    """
    if not isinstance(scope, RunScope) or not surfaces:
        return 0
    import json as _json
    skrevet = 0
    with _connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        for surface_id, meta in surfaces:
            ctx = _json.dumps({'type': str((meta or {}).get('type') or ''), 'title': str((meta or {}).get('title') or ''),
                               'failed_at': time.time(), 'via': 'aktiv'}, ensure_ascii=False, separators=(',', ':'))
            skrevet += conn.execute(
                "UPDATE flade_late_tickets SET failure_context=? WHERE principal=? AND workspace=? AND session_id=? AND run_id=? "
                "AND surface_id=? AND observation='render_failed' AND failure_context IS NULL",
                (ctx, scope.principal, scope.workspace, scope.session, scope.run, str(surface_id))).rowcount
        conn.commit()
    return skrevet
