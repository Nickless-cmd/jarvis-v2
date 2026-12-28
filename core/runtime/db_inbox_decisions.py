"""Fenced SQLite transactions for bounded inbox done/drop decisions.

Reuses inbox_items claim/lifecycle columns under a dedicated ClosingConnection
writer so nested authority lookups on the pooled db_core.connect() reader never
roll back the reservation transaction, and never holds a SQLite writer lock
across external source file locks or callbacks.
"""
from __future__ import annotations

from dataclasses import replace as dc_replace
from typing import Any, Callable
from uuid import uuid4

INFLIGHT_STATES = frozenset({'starting', 'accepting', 'accepted', 'needs_reconcile', 'terminal'})
ALLOWED_DECISION_ROLES = frozenset({'owner', 'member', 'admin'})
DECISION_PENDING_PREFIX = 'decision_pending:'
DECISION_TOKEN_PREFIX = 'decision:'


def _authority_connection():
    """Dedicated non-pooled connection for BEGIN IMMEDIATE decision fences."""
    from core.runtime.db_core import ClosingConnection, _make_connection
    return _make_connection(ClosingConnection)


def _denied(post_id: str) -> dict[str, Any]:
    return {
        'status': 'denied',
        'id': post_id,
        'reason': 'denied',
        'error': 'decision denied',
    }


def capture_verified_decision_scope(conn: Any | None = None) -> tuple[Any | None, str]:
    """Verify authenticated scope AND fresh durable user role == authenticated role."""
    from core.identity.workspace_context import current_role
    from core.runtime import db
    from core.services import inbox_binding as binding

    try:
        auth_role = str(current_role() or '').strip().lower()
        if auth_role not in ALLOWED_DECISION_ROLES:
            return None, ''
        scope = binding.capture_authenticated_scope()
        if scope is None or not binding.validate_scope(scope):
            return None, ''
        if conn is not None:
            user_row = conn.execute(
                'SELECT role, workspace, deleted_at FROM users WHERE user_id=?',
                (scope.owner_id,),
            ).fetchone()
        else:
            user_row = db.get_user_row(scope.owner_id)
        if not user_row:
            return None, ''
        user = dict(user_row)
        if user.get('deleted_at'):
            return None, ''
        durable_role = str(user.get('role') or '').strip().lower()
        if durable_role not in ALLOWED_DECISION_ROLES or durable_role != auth_role:
            return None, ''
        if str(user.get('workspace') or '') != scope.workspace:
            return None, ''
        return scope, durable_role
    except Exception:  # self-safe: durable bruger/scope kan ikke slås op → ingen autoritet (None), aldrig et gæt
        return None, ''


def _parse_trusted_binding(row: Any, fresh: dict[str, Any]):
    from core.services import inbox_binding as binding
    if int(row['binding_version'] or 0) < 1:
        return None
    raw = fresh.get('binding')
    if not isinstance(raw, dict) or not raw:
        return None
    try:
        auth = binding.authority_from_dict(raw)
    except (TypeError, ValueError, KeyError):  # self-safe: ulæselig lagret autoritet → None (afvist), aldrig et gæt
        return None
    if auth.source_kind not in binding.SOURCE_DOMAINS:
        return None
    if (str(row['bruger_id'] or '') != auth.scope.owner_id
            or str(row['session_id'] or '') != auth.scope.session_id):
        return None
    return auth


def _terminal_authority_matches(fresh: dict[str, Any], stored_auth: Any, scope: Any) -> bool:
    """Authorize idempotent same-decision retries only for exact binding (except active)."""
    from core.services import inbox_binding as binding
    from core.services import inbox_source_adapters

    if str(fresh.get('source_callback_error') or '').strip():
        return False
    decision = binding.decision_for_item(fresh, action='read')
    if decision.allowed:
        return bool(decision.authority == stored_auth and decision.authority.scope == scope)
    if (decision.reason != 'inactive_authority'
            or str(fresh.get('admission_state') or '') != 'terminal'):
        return False
    resolver = binding._resolvers.get(stored_auth.source_kind)
    if resolver is None:
        try:
            resolver = inbox_source_adapters.resolver(stored_auth.source_kind)
        except Exception:  # self-safe: kilde-resolver kan ikke findes → autoritet kan ikke bevises, afvis (False)
            return False
    if resolver is None:
        return False
    try:
        current = resolver(stored_auth.source_id, stored_auth.occurrence_id)
    except Exception:  # self-safe: kilden kan ikke aflæses → autoritet kan ikke bevises, afvis (False)
        return False
    if not isinstance(current, binding.SourceAuthority) or current.active:
        return False
    if not binding.validate_scope(current.scope) or current.scope != scope:
        return False
    return dc_replace(current, active=stored_auth.active) == stored_auth


def _settle_projected_agent_result(conn, scope, post_id, *, action):
    """Close a projected agent_result by marking its outbox row handled.

    Projected agent results are not rows in ``inbox_items``; the inbox row is a
    read projection. ``inbox_done`` (and ``inbox_drop``) therefore writes the
    handled-mark on the source row: ``resolved_at``. Results that still carry an
    undecided worktree are settled by that decision instead, so acknowledged-
    but-unhandled results stay visible until someone acts on them.
    """
    from core.runtime import db_inbox as db
    from core.services import inbox_binding as binding

    if not str(post_id or '').startswith('asg-'):
        return None
    try:
        out = conn.execute(
            "SELECT message_id, owner_user_id, origin_session_id, resolved_at "
            "FROM agent_result_outbox "
            "WHERE assignment_id=? AND result_type='agent_result'",
            (post_id,),
        ).fetchone()
    except Exception:  # self-safe: kilden kan ikke aflæses → None (afvist), aldrig et gæt
        return None
    if out is None:
        return None
    if binding.canonical_owner(out['owner_user_id']) != scope.owner_id:
        return None
    if str(out['origin_session_id'] or '') != scope.session_id:
        return None
    if str(out['resolved_at'] or '').strip():
        return {'status': 'ok', 'type': 'agent_result', 'id': post_id, 'allerede': 'behandlet'}
    now = db._nu()
    conn.execute(
        'UPDATE agent_result_outbox SET resolved_at=?, updated_at=? WHERE message_id=?',
        (now, now, out['message_id']),
    )
    return {'status': 'ok', 'type': 'agent_result', 'id': post_id,
            'settled': True, 'owner_id': scope.owner_id}


def reserve_or_settle_decision(
    *,
    bruger_id: str,
    post_id: str,
    action: str,
    target_status: str,
    grund: str,
    plan_source_effect: Callable[[dict[str, Any], Any, str], tuple[str, str, str]],
) -> dict[str, Any]:
    """Authorize and either settle immediately (no source effect) or reserve a durable fence.

    `plan_source_effect(fresh, stored_auth, action)` must be lock-free and return
    `(mode, reason, error)` where `mode` is one of:
      - `'none'`: settle atomically inside this BEGIN IMMEDIATE transaction.
      - `'effect'`: reserve durable `'accepting'` fence; caller runs source effect outside TX.
      - `'unavailable'` / `'invalid'`: fail closed before mutating the row.
    """
    from core.runtime import db_inbox as db
    from core.services import inbox_binding as binding

    post_id = str(post_id or '').strip()
    bruger_id = str(bruger_id or '').strip()
    if not post_id or not bruger_id:
        return _denied(post_id)
    if target_status not in db.TERMINALE_STATUSSER:
        return {'status': 'fejl', 'id': post_id, 'reason': 'invalid_status', 'error': f'ikke en terminal status: {target_status}'}

    with _authority_connection() as conn:
        db._ensure_skema(conn)
        conn.execute('BEGIN IMMEDIATE')

        scope, _durable_role = capture_verified_decision_scope(conn)
        if scope is None or binding.canonical_owner(bruger_id) != scope.owner_id:
            return _denied(post_id)

        row = conn.execute(
            'SELECT * FROM inbox_items WHERE bruger_id=? AND kilde_id=?',
            (scope.owner_id, post_id),
        ).fetchone()
        if row is None:
            handled = _settle_projected_agent_result(conn, scope, post_id, action=action)
            if handled is not None:
                return handled
            return _denied(post_id)

        fresh = db._post_fra_raekke(row)
        stored_auth = _parse_trusted_binding(row, fresh)
        if stored_auth is None or stored_auth.scope != scope:
            return _denied(post_id)

        source_kind = stored_auth.source_kind
        if source_kind == 'nexus' and row['status'] == db.STATUS_AABEN:
            return {'status': 'denied', 'type': source_kind, 'id': post_id,
                    'reason': 'source_evidence_required',
                    'error': 'Nexus kræver kildebevis. En kvittering afgør ikke posten.'}
        ci_result = source_kind == 'ci_svar' and stored_auth.occurrence_id == 'result'
        if action == 'ack':
            if not ci_result:
                return _denied(post_id)
            if row['result_ack_at']:
                if not _terminal_authority_matches(fresh, stored_auth, scope):
                    return _denied(post_id)
                return {'status': 'ok', 'id': post_id, 'acknowledged': True, 'replayed': True}
            decision = binding.decision_for_item(fresh, action='read')
            if not decision.allowed or row['status'] != db.STATUS_AABEN:
                return _denied(post_id)
            conn.execute('UPDATE inbox_items SET result_ack_at=? WHERE id=?', (db._nu(), row['id']))
            conn.commit()
            return {'status': 'ok', 'id': post_id, 'acknowledged': True, 'replayed': False}
        if source_kind == 'agent_result' or (ci_result and not row['result_ack_at']):
            return {
                'status': 'denied',
                'type': source_kind,
                'id': post_id,
                'reason': 'use_inbox_ack',
                'error': f'{source_kind} items must be acknowledged via inbox_ack',
            }

        cur_status = str(row['status'] or '')
        adm_state = str(row['admission_state'] or '')
        if cur_status in db.TERMINALE_STATUSSER or adm_state == 'terminal':
            if cur_status != target_status:
                return {
                    'status': 'fejl',
                    'type': source_kind,
                    'id': post_id,
                    'reason': 'conflicting_terminal_state',
                    'error': f'post is already {cur_status}',
                }
            if not _terminal_authority_matches(fresh, stored_auth, scope):
                return _denied(post_id)
            return {
                'status': 'ok',
                'type': source_kind,
                'id': post_id,
                'allerede': cur_status,
                'settled': False,
            }

        if cur_status != db.STATUS_AABEN or fresh.get('udloebet'):
            return _denied(post_id)

        decision = binding.decision_for_item(fresh, action='read')
        if (not decision.allowed
                or decision.authority != stored_auth
                or decision.authority.scope != scope):
            return _denied(post_id)

        if source_kind == 'routine' and action == 'done':
            return {
                'status': 'denied',
                'type': source_kind,
                'id': post_id,
                'reason': 'automatic_source_cannot_be_manually_completed',
                'error': 'automatic routine cannot be manually marked done',
            }

        now = db._nu()
        if adm_state in INFLIGHT_STATES:
            reason_code = 'needs_reconcile' if adm_state == 'needs_reconcile' else 'item_in_flight'
            return {
                'status': 'denied',
                'type': source_kind,
                'id': post_id,
                'reason': reason_code,
                'error': f'cannot manually decide item in state {adm_state}',
            }
        if adm_state == 'claimed' and row['claim_token'] and str(row['claim_expires_at'] or '') > now:
            return {
                'status': 'denied',
                'type': source_kind,
                'id': post_id,
                'reason': 'item_claimed',
                'error': 'cannot manually decide actively claimed item',
            }
        if adm_state not in {'bound', 'claimed'}:
            return _denied(post_id)

        mode, plan_reason, plan_error = plan_source_effect(fresh, stored_auth, action)
        if mode in {'unavailable', 'invalid'}:
            return {
                'status': 'fejl',
                'type': source_kind,
                'id': post_id,
                'reason': plan_reason,
                'error': plan_error,
            }

        if mode == 'none':
            cur = conn.execute(
                "UPDATE inbox_items SET status=?, kraever_handling=0, afgjort_at=?, "
                "afgjort_grund=?, admission_state='terminal', admission_reason=?, "
                "claim_token='', claim_expires_at='', claim_epoch=claim_epoch+1, "
                "source_callback_error='' "
                "WHERE id=? AND bruger_id=? AND kilde_id=? AND status=? "
                "AND binding_version=? AND claim_epoch=?",
                (
                    target_status, now, str(grund or ''), f'manual_{action}',
                    row['id'], scope.owner_id, post_id, db.STATUS_AABEN,
                    row['binding_version'], row['claim_epoch'],
                ),
            )
            if cur.rowcount != 1:
                return {
                    'status': 'fejl',
                    'type': source_kind,
                    'id': post_id,
                    'reason': 'concurrent_modification',
                    'error': 'item changed concurrently',
                }
            return {
                'status': 'ok',
                'type': source_kind,
                'id': post_id,
                'settled': True,
                'owner_id': scope.owner_id,
            }

        if mode != 'effect':
            return _denied(post_id)

        token = f'{DECISION_TOKEN_PREFIX}{action}:{uuid4().hex}'
        cur = conn.execute(
            "UPDATE inbox_items SET admission_state='accepting', admission_reason=?, "
            "claim_token=?, claim_epoch=claim_epoch+1, claim_expires_at='', "
            "admitted_run_id='', source_callback_error='' "
            "WHERE id=? AND bruger_id=? AND kilde_id=? AND status=? "
            "AND binding_version=? AND claim_epoch=?",
            (
                f'{DECISION_PENDING_PREFIX}{action}', token,
                row['id'], scope.owner_id, post_id, db.STATUS_AABEN,
                row['binding_version'], row['claim_epoch'],
            ),
        )
        if cur.rowcount != 1:
            return {
                'status': 'fejl',
                'type': source_kind,
                'id': post_id,
                'reason': 'concurrent_modification',
                'error': 'item changed concurrently',
            }
        updated = conn.execute('SELECT * FROM inbox_items WHERE id=?', (row['id'],)).fetchone()
        return {
            'status': 'reserved',
            'type': source_kind,
            'id': post_id,
            'owner_id': scope.owner_id,
            'post': db._post_fra_raekke(updated),
            'authority': stored_auth,
        }


def acknowledge_ci_result(bruger_id: str, post_id: str) -> dict[str, Any]:
    from core.runtime import db_inbox as db

    return reserve_or_settle_decision(
        bruger_id=bruger_id, post_id=post_id, action='ack',
        target_status=db.STATUS_DONE, grund='',
        plan_source_effect=lambda *_: ('none', '', ''),
    )


def commit_decision_fence(
    reserved: dict[str, Any],
    *,
    target_status: str,
    action: str,
    grund: str,
) -> dict[str, Any]:
    """Commit terminal receipt only for the exact reserved decision fence."""
    from core.runtime import db_inbox as db
    with _authority_connection() as conn:
        db._ensure_skema(conn)
        conn.execute('BEGIN IMMEDIATE')
        cur = conn.execute(
            "UPDATE inbox_items SET status=?, kraever_handling=0, afgjort_at=?, "
            "afgjort_grund=?, admission_state='terminal', admission_reason=?, "
            "source_terminal_ack=1, source_callback_error='', "
            "claim_token='', claim_expires_at='' "
            "WHERE bruger_id=? AND kilde_id=? AND status=? "
            "AND binding_version=? AND claim_token=? AND claim_epoch=? "
            "AND admission_state='accepting'",
            (
                target_status, db._nu(), str(grund or ''), f'manual_{action}',
                reserved['bruger_id'], reserved['kilde_id'], db.STATUS_AABEN,
                reserved['binding_version'], reserved['claim_token'], reserved['claim_epoch'],
            ),
        )
        if cur.rowcount != 1:
            return {
                'status': 'fejl',
                'reason': 'fence_lost',
                'error': 'decision fence lost before commit',
            }
        return {'status': 'ok'}


def release_decision_fence(reserved: dict[str, Any], *, reason: str) -> bool:
    """Release fence ONLY after a definite pre-effect rejection with zero source write."""
    from core.runtime import db_inbox as db
    with _authority_connection() as conn:
        db._ensure_skema(conn)
        conn.execute('BEGIN IMMEDIATE')
        cur = conn.execute(
            "UPDATE inbox_items SET admission_state='bound', admission_reason=?, "
            "claim_token='', claim_expires_at='', claim_epoch=claim_epoch+1 "
            "WHERE bruger_id=? AND kilde_id=? AND status=? "
            "AND binding_version=? AND claim_token=? AND claim_epoch=? "
            "AND admission_state='accepting'",
            (
                str(reason or '')[:120],
                reserved['bruger_id'], reserved['kilde_id'], db.STATUS_AABEN,
                reserved['binding_version'], reserved['claim_token'], reserved['claim_epoch'],
            ),
        )
        return cur.rowcount == 1


def park_decision_fence(
    reserved: dict[str, Any],
    *,
    action: str,
    reason: str,
    error: str,
) -> bool:
    """Park uncertain/failed source outcomes in needs_reconcile; never fake success or replay."""
    from core.runtime import db_inbox as db
    diagnostic = f'decision:{action}:{str(error or reason)[:120]}'
    with _authority_connection() as conn:
        db._ensure_skema(conn)
        conn.execute('BEGIN IMMEDIATE')
        cur = conn.execute(
            "UPDATE inbox_items SET admission_state='needs_reconcile', "
            "admission_reason=?, source_callback_error=? "
            "WHERE bruger_id=? AND kilde_id=? AND status=? "
            "AND binding_version=? AND claim_token=? AND claim_epoch=? "
            "AND admission_state='accepting'",
            (
                str(reason or f'decision_failed:{action}')[:120], diagnostic,
                reserved['bruger_id'], reserved['kilde_id'], db.STATUS_AABEN,
                reserved['binding_version'], reserved['claim_token'], reserved['claim_epoch'],
            ),
        )
        return cur.rowcount == 1


def reconcile_pending_decisions(owner: str) -> list[str]:
    """Park orphaned manual decision reservations without touching canonical prestart runs.

    Identified strictly via existing inbox_items fields: admission_state='accepting',
    admitted_run_id='', admission_reason LIKE 'decision_pending:%', and
    claim_token LIKE 'decision:%'. Never replays or fakes terminal completion.
    """
    from core.runtime import db_inbox as db
    owner = str(owner or '').strip()
    if not owner:
        return []
    parked: list[str] = []
    with _authority_connection() as conn:
        db._ensure_skema(conn)
        conn.execute('BEGIN IMMEDIATE')
        rows = conn.execute(
            "SELECT id, kilde_id, admission_reason, claim_token, claim_epoch, binding_version "
            "FROM inbox_items WHERE bruger_id=? AND status=? AND admission_state='accepting' "
            "AND admitted_run_id='' AND admission_reason LIKE ? AND claim_token LIKE ?",
            (owner, db.STATUS_AABEN, DECISION_PENDING_PREFIX + '%', DECISION_TOKEN_PREFIX + '%'),
        ).fetchall()
        for row in rows:
            raw_reason = str(row['admission_reason'] or '')
            action = raw_reason[len(DECISION_PENDING_PREFIX):] or 'unknown'
            cur = conn.execute(
                "UPDATE inbox_items SET admission_state='needs_reconcile', "
                "admission_reason=?, source_callback_error=? "
                "WHERE id=? AND admission_state='accepting' AND admitted_run_id='' "
                "AND claim_token=? AND claim_epoch=? AND binding_version=?",
                (
                    f'decision_interrupted:{action}'[:120],
                    f'decision:{action}:interrupted_or_uncommitted'[:140],
                    row['id'], row['claim_token'], row['claim_epoch'], row['binding_version'],
                ),
            )
            if cur.rowcount == 1:
                parked.append(str(row['kilde_id']))
    return parked
