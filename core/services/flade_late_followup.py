"""Conservative atomic persistence for a scoped late render failure.

The pilot requires trusted terminal evidence and a matching persisted surface.
Uncertainty fails closed.
Legacy bearers without canonical account generation are unavailable here;
older workers remain a separate mixed-version compatibility boundary.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

import hashlib
import hmac
import json
import math
import sqlite3
import time
from datetime import UTC, datetime
from uuid import uuid4

from core.services.flade_render_ack_state import RunScope, Ticket


def _projected_facts(scope, wanted, producer_run):
    """Find one exact, scoped persisted fence; no caller-provided facts."""
    from core.runtime import db_core
    from core.services import chat_crypto
    from core.services.flade_late_tickets import surface_tag
    from core.services.flade_semantic_fallback import fence_meta, semantic_fallback
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        conn.row_factory = sqlite3.Row
        # Source bytes and generation must come from the same SQLite snapshot.
        conn.execute('BEGIN')
        session = conn.execute('SELECT id FROM chat_sessions WHERE session_id=? AND owner_user_id=?',
                               (scope.session, scope.principal)).fetchone()
        if not session:
            return None
        summary = conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(LENGTH(content)+COALESCE(LENGTH(content_json),0)),0) FROM chat_messages "
            "WHERE session_id=? AND run_id=? AND role='assistant'", (scope.session, producer_run)).fetchone()
        if not summary or summary[0] > 64 or summary[1] > 1_000_000:
            return None
        rows = [dict(row) for row in conn.execute(
            "SELECT id AS source_row_id,message_id,content,content_json,user_id,workspace_name,encrypted FROM chat_messages "
            "WHERE session_id=? AND run_id=? AND role='assistant' AND user_id=? AND workspace_name=? ORDER BY id DESC",
            (scope.session, producer_run, scope.principal, scope.workspace))]
        plain = chat_crypto.dekrypter_sessionsraekker(rows, scope.session, conn=conn)
        for row in rows:
            row['source_generation'] = session['id']
    matches = []
    count = 0
    for row, decoded in zip(rows, plain):
        text = str(decoded.get('content') or '')
        structured = decoded.get('content_json')
        if structured:
            try:
                blocks = json.loads(structured)
            except (TypeError, ValueError):  # ugyldig content_json er intet strukturbevis — ikke en fejl
                return None
            if not isinstance(blocks, list):
                return None
            if any(isinstance(block, dict) and block.get('type') == 'text'
                   and not isinstance(block.get('text'), str) for block in blocks):
                return None
            texts = [block['text'] for block in blocks if isinstance(block, dict)
                     and block.get('type') == 'text' and isinstance(block.get('text'), str)]
            # Desktop uses structured text when present, otherwise content.
            sources = texts if texts else [text]
        else:
            sources = [text]
        for source_text in sources:
            pos = 0
            while True:
                start = source_text.find('```jarvis-ui\n', pos)
                prefix = source_text[pos:start] if start >= 0 else source_text[pos:]
                # Other Markdown code delimiters make context ambiguous. Do not
                # mistake an example containing a fence for a rendered surface.
                if '`' in prefix or '~' in prefix:
                    return None
                if start < 0:
                    break
                if start and source_text[start - 1] != '\n':
                    return None
                end = source_text.find('\n```', start + len('```jarvis-ui\n'))
                if end < 0 or (end + 4 < len(source_text) and source_text[end + 4] != '\n'):
                    return None
                count += 1
                if count > 64:
                    return None
                fence = source_text[start:end + 4]
                pos = end + 4
                digest = hashlib.sha256(fence.encode('utf-8')).hexdigest()
                if hmac.compare_digest(surface_tag(scope, digest, producer_run=producer_run), wanted):
                    facts = semantic_fallback(fence)
                    row['fence_meta'] = fence_meta(fence)   # kun type/titel til fejl-evidensen; ikke et felt kilde-sammenligningen bruger
                    matches.append((row, facts))
    return matches[0] if len(matches) == 1 else None


def deliver(authorization: str, scope: RunScope, connection: str, ticket: Ticket) -> str:
    """Commit once or reject; caller must arrange an authorized visible delivery."""
    if not isinstance(scope, RunScope) or not isinstance(ticket, Ticket) or not isinstance(authorization, str):
        return 'rejected'
    handle = None
    try:
        from core.runtime import db_core
        from core.runtime.jarvisx_auth import verify_token
        from core.identity.user_db import _REVOKED_KEY
        from core.runtime.db_session_ledger import append_prepared_events, storage_mode
        from core.runtime.session_handle import open_for_write
        from core.runtime.session_ledger_crypto import prepare_event_keys
        from core.services import chat_crypto
        from core.services.chat_message_write import insert_prepared_legacy_row
        from core.services.flade_late_tickets import lookup_evidence_locked
        from core.services.flade_active_recovery import NOTICE

        if not authorization.lower().startswith('bearer '):
            logger.info('render-ack: deliver afvist grund=authorization_header')
            return 'rejected'
        claims = verify_token(authorization)
        from core.services.flade_render_ack_state import canonical_principal
        principal = canonical_principal(str(claims.get('sub') or '')) or str(claims.get('sub') or '').strip()
        jti, role, exp = str(claims.get('jti') or ''), str(claims.get('role') or ''), claims.get('exp')
        from core.services.flade_render_login import render_generation
        generation = render_generation(claims, principal)
        if (principal != scope.principal or not jti or not role or type(exp) not in (int, float)
                or not math.isfinite(exp) or type(generation) is not int or generation <= 0):
            logger.info('render-ack: deliver afvist grund=claims generation=%s', type(generation).__name__)
            return 'rejected'
        with sqlite3.connect(str(db_core.DB_PATH)) as conn:
            evidence = lookup_evidence_locked(conn, scope, connection, ticket, now=time.time())
        if not evidence:
            logger.info('render-ack: deliver afvist grund=evidence')
            return 'rejected'
        wanted, producer_run = evidence
        found = _projected_facts(scope, wanted, producer_run)
        if not found:
            logger.info('render-ack: deliver afvist grund=projected_facts')
            return 'rejected'
        row, facts = found
        text = NOTICE.strip() + ('\n\nData fra fladen:\n' + facts + '\n\nDataene er gengivet som tekst.' if facts else '')
        identity = json.dumps([scope.principal, scope.workspace, scope.session, scope.run, ticket.surface_id, ticket.revision], separators=(',', ':'), ensure_ascii=False)
        message_id = 'message-render-' + hashlib.sha256(identity.encode()).hexdigest()
        timestamp = datetime.now(UTC).isoformat()
        event = {'event_id':message_id, 'kind':'message', 'payload':{
            'message_id':message_id, 'role':'assistant', 'content':text, 'created_at':timestamp,
            'user_id':principal, 'workspace_name':scope.workspace, 'run_id':scope.run}}
        scoped_member = role in {'member', 'partner', 'guest'}
        keys, members = prepare_event_keys(scope.session, [event],
                                           expected_member_owner=principal if scoped_member else None,
                                           existing_headless_only=scoped_member)
        member = members[0] or None
        if role in {'member', 'partner', 'guest'} and member is None:
            logger.info('render-ack: deliver afvist grund=member')
            return 'rejected'
        encrypted_text = chat_crypto.krypter(text, member, key=keys.get(member)) if member else text
        handle = open_for_write(scope.session, owner='late-render:' + uuid4().hex, ttl_s=3)
        if not handle.writable:
            logger.info('render-ack: deliver afvist grund=handle')
            return 'rejected'
        conn = sqlite3.connect(str(db_core.DB_PATH), timeout=.1, isolation_level=None)
        try:
            conn.execute('BEGIN IMMEDIATE')
            revoked_row = conn.execute('SELECT value_json FROM runtime_state_kv WHERE key=?', (_REVOKED_KEY,)).fetchone()
            revoked = json.loads(revoked_row[0]) if revoked_row else []
            account = conn.execute('SELECT workspace,role,deleted_at,id FROM users WHERE user_id=?', (principal,)).fetchone()
            session = conn.execute('SELECT owner_user_id,id FROM chat_sessions WHERE session_id=?', (scope.session,)).fetchone()
            current_evidence = lookup_evidence_locked(conn, scope, connection, ticket, now=time.time())
            source = conn.execute("SELECT content,content_json,user_id,workspace_name,encrypted,id FROM chat_messages WHERE session_id=? AND message_id=? AND run_id=? AND role='assistant'",
                                  (scope.session, row['message_id'], producer_run)).fetchone()
            same_source = source is not None and tuple(source) == (row['content'], row['content_json'], row['user_id'], row['workspace_name'], row['encrypted'], row['source_row_id'])
            if (time.time() >= exp or not isinstance(revoked, list) or jti in revoked or not account or account[0] != scope.workspace
                    or account[1] != role or account[2] is not None or account[3] != generation or not session or session[0] != principal
                    or session[1] != row['source_generation']
                    or not current_evidence or current_evidence[1] != producer_run
                    or not hmac.compare_digest(current_evidence[0], wanted) or not same_source
                    or chat_crypto.medlem_for_raekke(user_id=principal, workspace_name=scope.workspace, conn=conn) != member):
                return 'rejected'
            ticket_row = conn.execute('SELECT followup_id, failure_context FROM flade_late_tickets WHERE connection_id=? AND surface_id=? AND revision=?',
                                      (connection, ticket.surface_id, ticket.revision)).fetchone()
            old = str(ticket_row[0] or '') if ticket_row else ''
            if ticket_row and '"via":"aktiv"' in str(ticket_row[1] or ''):
                return 'rejected'          # den aktive tur har allerede afsluttet med sin egen notits: ingen sen dublet-notits

            mode = storage_mode(scope.session, conn=conn)
            # The generic ledger projector cannot hold this authority check
            # through materialization. Do not commit or retry it unsafely.
            if mode == 'ledger':
                return 'unavailable'
            if scoped_member:
                from core.runtime.config import SETTINGS_FILE
                from core.services.keyring_store import read_existing_headless_user_key
                current_key = read_existing_headless_user_key(principal, conn=conn, settings_file=SETTINGS_FILE)
                if current_key is None or member not in keys or not hmac.compare_digest(current_key, keys[member]):
                    return 'rejected'
            already = bool(old)
            if already:
                if old != message_id:
                    return 'rejected'
                if not conn.execute('SELECT 1 FROM chat_messages WHERE session_id=? AND message_id=?', (scope.session, message_id)).fetchone():
                    return 'rejected'
            else:
                if conn.execute('SELECT 1 FROM chat_messages WHERE message_id=?', (message_id,)).fetchone() or conn.execute(
                        'SELECT 1 FROM session_events WHERE session_id=? AND event_id=?', (scope.session, message_id)).fetchone():
                    return 'rejected'
                append_prepared_events(conn, scope.session, owner=handle.owner, token=handle.token,
                                       events=[event] if mode in {'shadow', 'ledger'} else [], keys=keys,
                                       members=members if mode in {'shadow', 'ledger'} else [],
                                       expected_session_generation=handle.session_generation,
                                       expected_session_owner=handle.session_owner,
                                       expected_session_workspace=handle.session_workspace)
                if mode != 'ledger':
                    insert_prepared_legacy_row(conn, message_id=message_id, session_id=scope.session, role='assistant',
                        content=encrypted_text, user_id=principal, workspace_name=scope.workspace, reasoning_content='',
                        content_json=None, created_at=timestamp, encrypted=int(bool(member)), run_id=scope.run)
                    conn.execute('UPDATE chat_sessions SET updated_at=? WHERE session_id=?', (timestamp, scope.session))
                # Samme transaktion som beskeden: ticketen bliver den strukturerede evidens naeste tur laeser (flade_render_feedback).
                meta = row.get('fence_meta') if isinstance(row.get('fence_meta'), dict) else {}
                context = json.dumps({'type': meta.get('type', ''), 'title': meta.get('title', ''), 'failed_at': time.time(), 'via': 'sen'},
                                     ensure_ascii=False, separators=(',', ':'))
                conn.execute("UPDATE flade_late_tickets SET followup_id=?, observation='render_failed', failure_context=? "
                             "WHERE connection_id=? AND surface_id=? AND revision=?",
                             (message_id, context, connection, ticket.surface_id, ticket.revision))
            conn.commit()
        finally:
            if conn.in_transaction:
                conn.rollback()
            conn.close()
        return 'duplicate' if already else 'accepted'
    except Exception as exc:
        logger.info('render-ack: deliver afvist grund=exception type=%s ts=%.3f', type(exc).__name__, time.time())
        return 'rejected'
    finally:
        if handle is not None:
            try:
                handle.close()
            except Exception:  # lukning af handle efter et allerede afgjort udfald må ikke overskrive det
                pass
