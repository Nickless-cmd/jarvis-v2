"""Atomic, conservative authorization for connection-bound render reports.

The pilot accepts only an active SQLite account and a session stamped with the
exact bearer subject. Legacy unstamped sessions and alias/owner access remain
unknown. This intentionally does not replace general session authorization.
Only generation-stamped bearers are accepted here. Legacy bearer and mixed
worker fleets do not acquire generation safety merely by enabling this pilot.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def record_scoped(authorization, scope, connection, ticket, outcome, broker) -> str:
    """Som `_record_scoped_inner`, men tæller afvist/ukendt status særskilt (række 78/81).

    Kun faste kategorier skrives (`flade_server_taeller.noter`): hverken run-, session-,
    bruger- eller ticket-id. Accepteret/duplikat er ikke en fejl og tælles ikke. En tæller
    der fejler må aldrig ændre svaret.
    """
    result = _record_scoped_inner(authorization, scope, connection, ticket, outcome, broker)
    if result not in ('accepted', 'duplicate'):
        try:
            from core.services import flade_server_taeller
            flade_server_taeller.noter('ack_afvist' if result == 'rejected' else 'ack_ukendt')
        except Exception:  # noqa: BLE001
            logger.debug('render-ack: kunne ikke tælle afvist/ukendt status')
    return result


def _record_scoped_inner(authorization, scope, connection, ticket, outcome, broker) -> str:
    """Linearize fresh SQLite authority checks and the bounded in-memory record.

    Signature verification happens before opening an independent SQLite
    connection. No pooled or nested connection is used while the short write
    lock is held. Contention or unreadable state fails closed.
    """
    if not isinstance(authorization, str) or not authorization.lower().startswith('bearer '):
        logger.info('render-ack: record_scoped afvist grund=authorization_header')
        return 'rejected'
    try:
        import json
        import math
        import sqlite3
        import time
        from core.runtime.jarvisx_auth import verify_token
        from core.identity.user_db import _REVOKED_KEY
        from core.runtime import db_core

        claims = verify_token(authorization)
        from core.services.flade_render_ack_state import canonical_principal
        principal = canonical_principal(str(claims.get('sub') or '')) or str(claims.get('sub') or '').strip()
        jti = str(claims.get('jti') or '').strip()
        role = str(claims.get('role') or '').strip()
        expiry = claims.get('exp')
        from core.services.flade_render_login import render_generation
        generation = render_generation(claims, principal)
        if (not principal or not jti or principal != scope.principal or not role
                or type(generation) is not int or generation <= 0
                or type(expiry) not in (int, float) or not math.isfinite(expiry)):
            logger.info('render-ack: record_scoped afvist grund=claims principal_match=%s jti=%s role=%s generation=%s expiry_ok=%s',
                        principal == scope.principal, bool(jti), bool(role), type(generation).__name__,
                        type(expiry) in (int, float) and math.isfinite(expiry))
            return 'rejected'
        conn = sqlite3.connect(str(db_core.DB_PATH), timeout=0.1, isolation_level=None)
        try:
            conn.execute('BEGIN IMMEDIATE')
            row = conn.execute('SELECT value_json FROM runtime_state_kv WHERE key = ?', (_REVOKED_KEY,)).fetchone()
            revoked = json.loads(row[0]) if row else []
            account = conn.execute('SELECT workspace, role, deleted_at, id FROM users WHERE user_id = ?', (principal,)).fetchone()
            session = conn.execute('SELECT owner_user_id FROM chat_sessions WHERE session_id = ?', (scope.session,)).fetchone()
            if (time.time() >= expiry or not isinstance(revoked, list) or jti in revoked or not account or account[0] != scope.workspace
                    or account[1] != role or account[2] is not None or account[3] != generation or not session or session[0] != principal):
                logger.info('render-ack: record_scoped afvist grund=db expiry=%s revoked_ok=%s jti_revoked=%s account=%s ws=%s role=%s deleted=%s id_matches=%s session=%s owner=%s',
                            time.time() >= expiry, isinstance(revoked, list), jti in revoked, bool(account),
                            bool(account) and account[0] == scope.workspace, bool(account) and account[1] == role,
                            bool(account) and account[2] is None, bool(account) and account[3] == generation,
                            bool(session), bool(session) and session[0] == principal)
                return 'rejected'
            from core.services.flade_late_tickets import active_offer_authorized_locked
            if not active_offer_authorized_locked(conn, scope, connection, ticket, now=time.time()):
                logger.info('render-ack: record_scoped afvist grund=offer')
                return 'rejected'
            def commit_observation():
                # Called with DB, broker and offer locks held, in that order.
                # Recovery cannot see this report unless the copy commits.
                from core.services.flade_late_tickets import _nonce_hash
                from core.services.routine_pause_authority_epoch import verify_shared
                verify_shared(conn)
                updated = conn.execute('''UPDATE flade_late_tickets SET observation=?
                    WHERE principal=? AND workspace=? AND session_id=? AND run_id=?
                      AND connection_id=? AND surface_id=? AND revision=? AND nonce_hash=? AND expires>?
                      AND EXISTS (SELECT 1 FROM chat_sessions s JOIN users u ON u.user_id=s.owner_user_id
                          WHERE s.session_id=flade_late_tickets.session_id
                            AND s.id=flade_late_tickets.session_generation
                            AND s.flade_authority_epoch=flade_late_tickets.authority_epoch
                            AND s.owner_user_id=flade_late_tickets.principal
                            AND u.workspace=flade_late_tickets.workspace AND u.deleted_at IS NULL)''',
                    (outcome, scope.principal, scope.workspace, scope.session, scope.run,
                     connection, ticket.surface_id, ticket.revision, _nonce_hash(ticket.nonce), time.time()))
                if updated.rowcount != 1:
                    raise ValueError('observation unavailable')
                if time.time() >= expiry:
                    raise ValueError('bearer expired')
                conn.commit()
            recorded = broker.record(scope, connection, ticket, outcome, before_publish=commit_observation)
            if recorded not in ('accepted', 'duplicate'):
                logger.info('render-ack: record_scoped afvist grund=broker_record result=%s ts=%.3f', recorded, time.time())
            else:
                logger.info('render-ack: record_scoped result=%s ts=%.3f', recorded, time.time())
            return recorded

        finally:
            if conn.in_transaction:
                conn.rollback()
            conn.close()
    except Exception as exc:
        logger.info('render-ack: record_scoped afvist grund=exception type=%s', type(exc).__name__)
        return 'rejected'
