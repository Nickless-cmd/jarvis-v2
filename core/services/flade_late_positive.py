"""Sen POSITIV render-kvittering efter runtime-terminal (Q, 24/12-2026).

## Hvorfor

Klienten pacer teksten ud, så en flade kan først blive præsenteret nogle sekunder EFTER at runtime-turen er terminal (målt: tilbud→terminal
~1 s, montering +4–17 s). En positiv kvittering der kommer efter terminal blev tidligere kvitteret 204 og kasseret (`_late_positive_ack_for_terminal_run`).
Nu registreres den — inden for ticketens EKSISTERENDE levetid (`flade_late_tickets._TERMINAL_SECONDS`) og med uændret provenance.

## Hvad der IKKE ændres

* Samme bearer-, generation-, konto-, workspace-, session-ejer-, forbindelses-, surface-, revisions- og nonce-kontrol som den aktive vej og som den
  sene fejl (`flade_late_tickets.lookup_evidence_locked`): kun en terminal, uudløbet ticket med præcis dette nonce-hash accepteres.
* Turen genåbnes ikke, terminalstatus røres ikke, og INTET modelkald udløses. Eneste skrivning er ticketens `observation`.
* Monoton: `unknown → rendered → interactive_ready`. `interactive_ready` kræver at `rendered` allerede er set. En allerede observeret `render_failed` kan
  aldrig overskrives af en positiv, og en positiv overskrives aldrig af et lavere trin. Gentagelse er `duplicate`.

Q er IKKE closed-loop-feedback inden terminal: den giver evidens til EFTERFØLGENDE kontekst (`flade_sene_kvitteringer`), ikke til samme tur.
"""
from __future__ import annotations

import json
import logging
import math
import sqlite3
import time

from core.services.flade_render_ack_state import RunScope, Ticket

logger = logging.getLogger(__name__)

_RANG = {'unknown': 0, 'rendered': 1, 'interactive_ready': 2}


def record(authorization: str, scope: RunScope, connection: str, ticket: Ticket, outcome: str) -> str:
    """``accepted`` | ``duplicate`` | ``rejected``. Fejler altid lukket."""
    if (not isinstance(scope, RunScope) or not isinstance(ticket, Ticket) or not isinstance(authorization, str)
            or outcome not in ('rendered', 'interactive_ready')):
        return 'rejected'
    try:
        from core.identity.user_db import _REVOKED_KEY
        from core.runtime import db_core
        from core.runtime.jarvisx_auth import verify_token
        from core.services.flade_late_tickets import _nonce_hash, lookup_evidence_locked
        from core.services.flade_render_ack_state import canonical_principal
        from core.services.routine_pause_authority_epoch import verify_shared

        if not authorization.lower().startswith('bearer '):
            return 'rejected'
        claims = verify_token(authorization)
        principal = canonical_principal(str(claims.get('sub') or '')) or str(claims.get('sub') or '').strip()
        jti, role, exp = str(claims.get('jti') or ''), str(claims.get('role') or ''), claims.get('exp')
        from core.services.flade_render_login import render_generation
        generation = render_generation(claims, principal)
        if (not principal or principal != scope.principal or not jti or not role or type(exp) not in (int, float)
                or not math.isfinite(exp) or type(generation) is not int or generation <= 0):
            logger.info('render-ack: sen positiv afvist grund=claims')
            return 'rejected'
        conn = sqlite3.connect(str(db_core.DB_PATH), timeout=0.1, isolation_level=None)
        try:
            conn.execute('BEGIN IMMEDIATE')
            verify_shared(conn)
            now = time.time()
            row = conn.execute('SELECT value_json FROM runtime_state_kv WHERE key = ?', (_REVOKED_KEY,)).fetchone()
            revoked = json.loads(row[0]) if row else []
            account = conn.execute('SELECT workspace, role, deleted_at, id FROM users WHERE user_id = ?', (principal,)).fetchone()
            session = conn.execute('SELECT owner_user_id FROM chat_sessions WHERE session_id = ?', (scope.session,)).fetchone()
            if (now >= exp or not isinstance(revoked, list) or jti in revoked or not account or account[0] != scope.workspace
                    or account[1] != role or account[2] is not None or account[3] != generation or not session or session[0] != principal):
                logger.info('render-ack: sen positiv afvist grund=db')
                return 'rejected'
            if not lookup_evidence_locked(conn, scope, connection, ticket, now=now):
                logger.info('render-ack: sen positiv afvist grund=ticket')
                return 'rejected'
            digest = _nonce_hash(ticket.nonce)
            key = (scope.principal, scope.workspace, scope.session, scope.run, connection, ticket.surface_id, ticket.revision, digest)
            cur = conn.execute('''SELECT observation FROM flade_late_tickets
                WHERE principal=? AND workspace=? AND session_id=? AND run_id=? AND connection_id=? AND surface_id=? AND revision=?
                  AND nonce_hash=? AND terminal=1 AND expires>?''', (*key, now)).fetchone()
            if not cur:
                return 'rejected'
            have = str(cur[0] or 'unknown')
            if have == 'render_failed' or have not in _RANG:
                return 'rejected'                       # en observeret fejl overskrives aldrig af en positiv
            if _RANG[have] >= _RANG[outcome]:
                return 'duplicate'
            if outcome == 'interactive_ready' and have != 'rendered':
                return 'rejected'                       # interactive_ready forudsætter rendered
            updated = conn.execute('''UPDATE flade_late_tickets SET observation=?
                WHERE principal=? AND workspace=? AND session_id=? AND run_id=? AND connection_id=? AND surface_id=? AND revision=?
                  AND nonce_hash=? AND terminal=1 AND expires>? AND observation=?''', (outcome, *key, now, have))
            if updated.rowcount != 1:
                return 'rejected'
            conn.commit()
            logger.info('render-ack: sen positiv registreret outcome=%s efter_terminal=1 ts=%.3f', outcome, now)
            return 'accepted'
        finally:
            if conn.in_transaction:
                conn.rollback()
            conn.close()
    except Exception as exc:  # noqa: BLE001
        logger.info('render-ack: sen positiv afvist grund=exception type=%s', type(exc).__name__)
        return 'rejected'
