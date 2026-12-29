"""Binding/claim transitions on inbox_items, not a second queue or scheduler."""
from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

COLUMNS = (
    ('binding_json', "TEXT NOT NULL DEFAULT '{}'"),
    ('binding_version', 'INTEGER NOT NULL DEFAULT 0'),
    ('binding_history', "TEXT NOT NULL DEFAULT '[]'"),
    ('payload_hash', "TEXT NOT NULL DEFAULT ''"),
    ('admission_state', "TEXT NOT NULL DEFAULT 'unassigned'"),
    ('admission_reason', "TEXT NOT NULL DEFAULT 'legacy_unbound'"),
    ('claim_token', "TEXT NOT NULL DEFAULT ''"),
    ('claim_epoch', 'INTEGER NOT NULL DEFAULT 0'),
    ('claim_expires_at', "TEXT NOT NULL DEFAULT ''"),
    ('admitted_run_id', "TEXT NOT NULL DEFAULT ''"),
    ('source_accepted_ack', 'INTEGER NOT NULL DEFAULT 0'),
    ('result_ack_at', "TEXT NOT NULL DEFAULT ''"),
    ('source_terminal_ack', 'INTEGER NOT NULL DEFAULT 0'),
    ('source_callback_error', "TEXT NOT NULL DEFAULT ''"),
)


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False)


def occurrence_key(owner: str, kind: str, source_id: str, occurrence: str) -> str:
    # Full identifiers: no punctuation normalization or prefix truncation.
    raw = _json([owner, kind, source_id, occurrence])
    return 'inbox-' + hashlib.sha256(raw.encode()).hexdigest()


def register_occurrence(*, owner: str, kind: str, source_id: str, occurrence: str,
                        payload: dict, authority=None, reason='unbound') -> dict:
    from core.runtime import db_inbox as db
    from core.services.inbox_binding import authority_dict
    binding = authority_dict(authority) if authority is not None else {}
    fingerprint = hashlib.sha256(_json([payload, binding]).encode()).hexdigest()
    with db.connect() as conn:
        db._ensure_skema(conn)
        conn.execute('BEGIN IMMEDIATE')
        # Nøglen indeholder ejeren, så UNIQUE beskytter IKKE på tværs af aliaser. Med flaget tændt slås forekomsten derfor op under
        # HVER verificeret kandidat (samme invarianter som db_inbox.opret_eller_hent): præcist match vinder, flere match = konflikt,
        # og en ny forekomst skrives under det kanoniske id når kanonisk skrivning er tændt.
        from core.runtime import db_inbox_alias as alias
        eff_owner = owner
        found = []
        if alias.aktiv():
            kand = list(alias.kandidater(owner))
            if alias.skriv_aktiv():
                eff_owner = alias.kanonisk_for_skrivning(owner) or owner
            for c in dict.fromkeys([owner, *kand, eff_owner]):
                kc = occurrence_key(c, kind, source_id, occurrence)
                row = conn.execute('SELECT * FROM inbox_items WHERE bruger_id=? AND kilde_id=?', (c, kc)).fetchone()
                if row is not None:
                    found.append((c, kc, row))
        else:
            kc = occurrence_key(owner, kind, source_id, occurrence)
            row = conn.execute('SELECT * FROM inbox_items WHERE bruger_id=? AND kilde_id=?', (owner, kc)).fetchone()
            if row is not None:
                found.append((owner, kc, row))
        exact = [f for f in found if f[0] == owner]
        if len(found) > 1 and not exact:
            alias.tael["tvetydig"] += 1
            return {'status': 'conflict', 'reason': 'tvetydig_ejer', 'kilde_id': found[0][1]}
        if found:
            _c, kid, previous = (exact or found)[0]
            if previous['payload_hash'] != fingerprint:
                return {'status': 'conflict', 'reason': 'occurrence_changed', 'kilde_id': kid}
            return {'status': 'deduped', 'reason': previous['admission_reason'], 'kilde_id': kid,
                    'post': db._post_fra_raekke(previous)}
        owner = eff_owner
        kid = occurrence_key(owner, kind, source_id, occurrence)
        ci_result = authority is not None and kind == 'ci_svar' and occurrence == 'result'
        central_post = authority is not None and kind == 'central' and occurrence == 'post'
        conn.execute(
            'INSERT INTO inbox_items (bruger_id,kildetype,kilde_id,created_at,beskrivelse,'
            'session_id,verificeret_ejer,kraever_handling,origin,task_id,permission_session,tool_scope,'
            'max_tool_calls,max_seconds,importance,binding_json,binding_version,'
            'payload_hash,admission_state,admission_reason,expires_at) '
            'VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (owner, 'ci_svar' if ci_result else ('central' if central_post else 'vaekning'), kid, db._nu(), payload['tekst'],
             authority.scope.session_id if authority else '', db.EJER_JARVIS,
             int(ci_result), payload.get('origin') or kind, payload.get('task_id', ''),
             authority.scope.session_id if authority else '',
             authority.scope.domain if authority else '',
             payload.get('max_tool_calls', 0), payload.get('max_seconds', 0),
             payload.get('importance', 'normal'), _json(binding), 1 if authority else 0,
             fingerprint, 'bound' if authority else 'unassigned', reason,
             authority.expires_at if authority else ''),
        )
        post = conn.execute('SELECT * FROM inbox_items WHERE bruger_id=? AND kilde_id=?',
                            (owner, kid)).fetchone()
        return {'status': 'queued' if authority else 'parked', 'reason': reason,
                'kilde_id': kid, 'post': db._post_fra_raekke(post)}


def _same_claim(row, claim: dict) -> bool:
    return bool(row and row['claim_token'] and all(row[name] == claim.get(name) for name in
                ('bruger_id', 'kilde_id', 'binding_version', 'claim_token', 'claim_epoch')))


def _authority_connection():
    """Keep the writer reservation separate from nested source/identity reads.

    db_core.connect() reuses a thread-local connection and rolls back an open
    transaction on checkout. Authority resolvers legitimately call that reader
    API, so this writer must not be in its pool. Reuse the normal connection
    factory for runtime path selection, test guard and SQLite configuration.
    """
    from core.runtime.db_core import _make_connection, ClosingConnection
    return _make_connection(ClosingConnection)


def _confirmed_interrupted_wake(conn, row) -> bool:
    """An interrupted self-wake stays fenced itself, not as a live session."""
    if (row["origin"] != "self_wakeup" or row["admission_state"] != "needs_reconcile"
            or row["admission_reason"] != "visible_interrupted"
            or row["source_callback_error"] != "terminal:interrupted"
            or not row["source_accepted_ack"] or row["source_terminal_ack"]
            or not row["admitted_run_id"] or row["permission_session"] != row["session_id"]):
        return False
    return conn.execute(
        "SELECT 1 FROM visible_runs WHERE run_id=? AND user_id=? AND session_id=? "
        "AND status='interrupted' AND finished_at!=''",
        (row["admitted_run_id"], row["bruger_id"], row["session_id"]),
    ).fetchone() is not None


def claim_item(post: dict, *, lease_seconds: float = 120) -> dict:
    from core.runtime import db_inbox as db
    from core.services.inbox_binding import decision_for_item
    with _authority_connection() as conn:
        db._ensure_skema(conn)
        # Exact admitted-run lookups (fence membership) must not scan inbox_items.
        conn.execute('CREATE INDEX IF NOT EXISTS idx_inbox_admitted_run ON inbox_items(admitted_run_id)')
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute('SELECT * FROM inbox_items WHERE bruger_id=? AND kilde_id=?',
                           (post['bruger_id'], post['kilde_id'])).fetchone()
        if not row:
            return {'status': 'denied', 'reason': 'not_found'}
        fresh = db._post_fra_raekke(row)
        now = db._nu()
        if fresh['binding_version'] != post.get('binding_version'):
            return {'status': 'denied', 'reason': 'stale_binding'}
        decision = decision_for_item(fresh)
        if not decision.allowed:
            conn.execute('UPDATE inbox_items SET admission_reason=? WHERE id=?',
                         (decision.reason, row['id']))
            return {'status': 'denied', 'reason': decision.reason}
        if (row['status'] != db.STATUS_AABEN or fresh['udloebet']
                or row['admission_state'] in {'starting', 'accepting', 'accepted', 'needs_reconcile', 'terminal'}
                or (row['claim_token'] and row['claim_expires_at'] > now)):
            return {'status': 'denied', 'reason': 'claimed_or_terminal'}
        competing = conn.execute(
            "SELECT * FROM inbox_items WHERE bruger_id=? AND session_id=? AND id!=? "
            "AND status=? AND (admission_state IN ('starting','accepting','accepted','needs_reconcile') OR "
            "(admission_state='claimed' AND claim_expires_at>?))",
            (row['bruger_id'], row['session_id'], row['id'], db.STATUS_AABEN, now),
        ).fetchall()
        for other in competing:
            if _confirmed_interrupted_wake(conn, other):
                continue
            if other["origin"] == "routine" and row["origin"] == "routine":
                from core.runtime.db_routine_inbox import parked_before_schedule

                if parked_before_schedule(conn, other, row, authority=decision.authority, now=now):
                    continue
            return {'status': 'denied', 'reason': 'session_claimed'}
        token = uuid4().hex
        until = (datetime.now(UTC) + timedelta(seconds=max(1, lease_seconds))).isoformat()
        conn.execute(
            "UPDATE inbox_items SET claim_token=?, claim_epoch=claim_epoch+1, "
            "claim_expires_at=?, admission_state='claimed', admission_reason='', "
            "sidste_vaekning_tur=?,sidste_vaekning_at=? WHERE id=?",
            (token, until, token, now, row['id']),
        )
        row = conn.execute('SELECT * FROM inbox_items WHERE id=?', (row['id'],)).fetchone()
        return {'status': 'ok', 'claim': db._post_fra_raekke(row)}


def start_claim(claim: dict) -> bool:
    """Record ambiguity BEFORE entering the starter. Age never retries it."""
    return _transition(claim, expected='claimed', state='starting', validate=True)


def accept_claim(claim: dict, *, run_id: str, session_id: str) -> bool:
    if not run_id or session_id != claim.get('session_id'):
        return False
    return _transition(claim, expected='starting', state='accepted',
                       validate=True, run_id=run_id)


def prepare_accept_claim(claim: dict, *, run_id: str, session_id: str) -> bool:
    """Reserve the allocated identity before source effects, not a started run.

    A crash here must stay fenced: maintenance cannot safely replay an effect
    and then pretend the caller's pre-start continuation still exists.
    """
    if not run_id or session_id != claim.get('session_id'):
        return False
    return _transition(claim, expected='starting', state='accepting',
                       validate=True, run_id=run_id)


def confirm_accept_claim(claim: dict, *, run_id: str) -> bool:
    """Only a durably acknowledged source bind may finish canonical admission."""
    return _transition(claim, expected='accepting', state='accepted',
                       run_id=run_id, require_source_ack=True)


def park_prestart_claim(claim: dict, *, run_id: str) -> bool:
    """Pre-start caller proves no thread started; source/confirm may have committed.

    Never use after returning from mandatory admission: later start ambiguity
    belongs to reconciliation, not a claim that the run definitely never began.
    """
    from core.runtime import db_inbox as db
    with _authority_connection() as conn:
        db._ensure_skema(conn)
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute('SELECT * FROM inbox_items WHERE bruger_id=? AND kilde_id=?',
                           (claim['bruger_id'], claim['kilde_id'])).fetchone()
        if (not _same_claim(row, claim) or row['admitted_run_id'] != run_id
                or row['admission_state'] not in {'accepting', 'accepted'}):
            return False
        conn.execute("UPDATE inbox_items SET admission_state='needs_reconcile', "
                     "admission_reason='prestart_source_rejected', source_callback_error="
                     "CASE WHEN source_callback_error='' THEN 'accepted:prestart_rejected' "
                     "ELSE source_callback_error END WHERE id=?", (row['id'],))
        return True


def _transition(claim: dict, *, expected: str, state: str, validate=False,
                run_id: str = '', require_source_ack: bool = False) -> bool:
    from core.runtime import db_inbox as db
    from core.services.inbox_binding import decision_for_item
    with _authority_connection() as conn:
        db._ensure_skema(conn)
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute('SELECT * FROM inbox_items WHERE bruger_id=? AND kilde_id=?',
                           (claim['bruger_id'], claim['kilde_id'])).fetchone()
        if not _same_claim(row, claim) or row['admission_state'] != expected:
            return False
        if row['status'] != db.STATUS_AABEN:
            return False
        if require_source_ack and (row['source_accepted_ack'] != 1
                                   or not run_id or row['admitted_run_id'] != run_id):
            return False
        if validate and (row['claim_expires_at'] <= db._nu()
                         or not decision_for_item(db._post_fra_raekke(row)).allowed):
            return False
        reason = 'prestart_incomplete' if state == 'accepting' else ''
        conn.execute('UPDATE inbox_items SET admission_state=?,admitted_run_id=?,admission_reason=? WHERE id=?',
                     (state, run_id, reason, row['id']))
        return True


def release_claim(claim: dict, *, start_rejected: bool = False) -> bool:
    """Only definite no-start may release starting; accepted/unknown stays fenced."""
    from core.runtime import db_inbox as db
    with db.connect() as conn:
        db._ensure_skema(conn)
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute('SELECT * FROM inbox_items WHERE bruger_id=? AND kilde_id=?',
                           (claim['bruger_id'], claim['kilde_id'])).fetchone()
        allowed = {'claimed', 'starting'} if start_rejected else {'claimed'}
        if not _same_claim(row, claim) or row['admission_state'] not in allowed:
            return False
        conn.execute("UPDATE inbox_items SET admission_state='bound',claim_token='', "
                     "claim_expires_at='',sidste_vaekning_tur='',sidste_vaekning_at='' WHERE id=?",
                     (row['id'],))
        return True


def settle_claim(claim: dict, *, run_id: str, outcome: str) -> bool:
    from core.runtime import db_inbox as db
    outcome = {'done': 'completed', 'error': 'failed'}.get(outcome, outcome)
    with _authority_connection() as conn:
        db._ensure_skema(conn)
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute('SELECT * FROM inbox_items WHERE bruger_id=? AND kilde_id=?',
                           (claim['bruger_id'], claim['kilde_id'])).fetchone()
        if (not _same_claim(row, claim) or row['admission_state'] != 'accepted'
                or row['admitted_run_id'] != run_id or row['status'] != db.STATUS_AABEN):
            return False
        # Interrupted is not definite failure/success. Unknown callbacks are
        # equally unsafe: record a durable diagnostic, never replay a new turn
        # or invoke a source's terminal success/failure effect.
        if outcome not in {'completed', 'failed', 'cancelled'}:
            reason = ('visible_interrupted' if outcome == 'interrupted'
                      else 'terminal_outcome_unknown')
            diagnostic = 'terminal:' + str(outcome or 'missing')[:80]
            conn.execute("UPDATE inbox_items SET admission_state='needs_reconcile', "
                         "admission_reason=?,source_callback_error=?,afgjort_grund=? WHERE id=?",
                         (reason, diagnostic, str(outcome or 'missing')[:80], row['id']))
            return False
        # Routine occurrences with open/unknown tool effects must park, not settle
        # (same writer TX as the effect ledger; claim preserved; no terminal callback).
        try:
            source = json.loads(row['binding_json'] or '{}')
        except ValueError:
            source = {}
        if source.get('source_kind') == 'routine':
            from core.runtime.db_routine_park import park_uncertain_effects
            if park_uncertain_effects(conn, str(source.get('occurrence_id') or '')):
                conn.execute("UPDATE inbox_items SET admission_state='needs_reconcile', "
                             "admission_reason='routine_effect_outcome_unknown', "
                             "source_callback_error='terminal:routine_effect_outcome_unknown' WHERE id=?",
                             (row['id'],))
                return False
        status = {'completed': db.STATUS_DONE, 'failed': db.STATUS_FEJLET,
                  'cancelled': db.STATUS_DROP}[outcome]
        conn.execute("UPDATE inbox_items SET admission_state='terminal',status=?,"
                     'afgjort_at=?,afgjort_grund=? WHERE id=?',
                     (status, db._nu(), outcome, row['id']))
        return True


def rebind_item(post: dict, authority, *, reason: str) -> dict:
    """Explicit authenticated owner repair, under the same start reservation.

    Resolver still rechecks the durable booking. Editing only an inbox row
    cannot create source authority. Started/accepted work cannot be relocated.
    """
    from core.runtime import db_inbox as db
    from core.services.inbox_binding import canonical_owner, evaluate_authority, authority_dict
    from core.identity.workspace_context import current_user_id
    from core.services.background_start_reservation import reserve_background_start
    if not reason.strip() or canonical_owner(current_user_id()) != post['bruger_id']:
        return {'status': 'denied', 'reason': 'owner_required'}
    decision = evaluate_authority(authority.source_kind, authority.source_id,
                                  authority.occurrence_id, expected=authority, action='register')
    if not decision.allowed or authority.scope.owner_id != post['bruger_id']:
        return {'status': 'denied', 'reason': 'invalid_authority'}
    with reserve_background_start(post.get('session_id') or authority.scope.session_id) as reservation:
        if not reservation.acquired:
            return {'status': 'denied', 'reason': 'busy'}
        with _authority_connection() as conn:
            db._ensure_skema(conn)
            conn.execute('BEGIN IMMEDIATE')
            row = conn.execute('SELECT * FROM inbox_items WHERE bruger_id=? AND kilde_id=?',
                               (post['bruger_id'], post['kilde_id'])).fetchone()
            if (not row or row['binding_version'] != post.get('binding_version')
                    or row['admission_state'] in {'starting', 'accepting', 'accepted', 'needs_reconcile', 'terminal'}):
                return {'status': 'denied', 'reason': 'stale_or_started'}
            decision = evaluate_authority(authority.source_kind, authority.source_id,
                                          authority.occurrence_id, expected=authority, action='register')
            if not decision.allowed:
                return {'status': 'denied', 'reason': decision.reason}
            old = json.loads(row['binding_json'])
            if not old and occurrence_key(post['bruger_id'], authority.source_kind,
                                          authority.source_id, authority.occurrence_id) != row['kilde_id']:
                return {'status': 'denied', 'reason': 'source_mismatch'}
            if old and (old['source_kind'], old['source_id'], old['occurrence_id']) != (
                    authority.source_kind, authority.source_id, authority.occurrence_id):
                return {'status': 'denied', 'reason': 'source_mismatch'}
            payload = {'tekst': row['beskrivelse'], 'origin': row['origin'],
                       'task_id': row['task_id'], 'importance': row['importance'],
                       'max_tool_calls': row['max_tool_calls'], 'max_seconds': row['max_seconds']}
            fingerprint = hashlib.sha256(_json([payload, authority_dict(authority)]).encode()).hexdigest()
            history = json.loads(row['binding_history'])
            history.append({'binding': old, 'version': row['binding_version'],
                            'reason': reason, 'actor': authority.scope.owner_id, 'at': db._nu()})
            conn.execute("UPDATE inbox_items SET binding_json=?,binding_history=?,"
                         "payload_hash=?,binding_version=binding_version+1,claim_epoch=claim_epoch+1,claim_token='',"
                         "claim_expires_at='',sidste_vaekning_tur='',sidste_vaekning_at='',"
                         "session_id=?,permission_session=?,tool_scope=?,expires_at=?,admission_reason='authorized',"
                         "admission_state='bound' WHERE id=?",
                         (_json(authority_dict(authority)), _json(history), fingerprint, authority.scope.session_id,
                          authority.scope.session_id, authority.scope.domain, authority.expires_at, row['id']))
            return {'status': 'ok', 'binding_version': row['binding_version'] + 1}
