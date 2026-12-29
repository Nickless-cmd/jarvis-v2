"""Authenticated side-task origin and current execution authority for the inbox."""
import logging
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from core.services import inbox_binding as binding

logger = logging.getLogger(__name__)


def capture_origin(owner, supplied_session):
    scope = binding.capture_authenticated_scope()
    if not scope or (supplied_session and supplied_session != scope.session_id):
        return None
    if owner and binding.canonical_owner(owner) != scope.owner_id:
        return None
    from core.services.run_autonomy_context import current_run_id
    return {'schema_version': 1, 'scope': asdict(scope),
            'lineage': 'authenticated-session:' + scope.session_id,
            'parent_run_id': str(current_run_id() or '')}


def authorization_evidence(record, auth):
    origin = record.get('inbox_origin') or {}
    scope = origin.get('scope') or {}
    verified = False
    if origin.get('schema_version') == 1:
        if auth.get('kind') == 'mandate':
            # authorize_by_mandate already verifies coverage; the resolver
            # repeats it at every effect. It must name this exact origin.
            verified = bool(scope.get('session_id') and auth.get('session_id') == scope['session_id'])
        elif auth.get('kind') == 'owner_accept':
            from core.identity.workspace_context import current_role
            current = binding.capture_authenticated_scope()
            verified = bool(current and asdict(current) == scope and current_role() == 'owner'
                and binding.canonical_owner(auth.get('accepted_by', '')) == current.owner_id)
    return {'inbox_authorized': verified,
            'inbox_revision': int((record.get('authorization') or {}).get('inbox_revision') or 0) + 1}


def occurrence(record):
    attempts = int(record.get('autonomy_attempts') or 0)
    return 'attempt:' + str(attempts if record.get('status') in {'activated', 'running'} else attempts + 1)


def authority_for(record, occurrence_id, *, require_occurrence=True):
    from core.services import side_tasks
    origin = record.get('inbox_origin') or {}
    if origin.get('schema_version') != 1 or (require_occurrence and occurrence(record) != occurrence_id):
        return None
    scope = binding.InboxScope(**origin['scope'])
    if (record.get('owner_user_id') != scope.owner_id
            or record.get('origin_session_id') != scope.session_id):
        return None
    auth = record.get('authorization') or {}
    if auth.get('inbox_authorized') is not True or record.get('mandate_required') is not True:
        return None
    authorized = auth.get('inbox_authorized') is True and side_tasks.dispatch_gate(record)[0]
    if auth.get('kind') == 'mandate' and auth.get('session_id') != scope.session_id:
        authorized = False
    elapsed = record.get('elapsed_inbox_timer') or {}
    due = record.get('not_before') or (elapsed.get('due') if elapsed.get('attempt') == occurrence_id else '')
    due = max(str(due or ''), str(record.get('autonomy_retry_after') or ''))
    return binding.SourceAuthority(scope, 'side_task', record['side_task_id'], occurrence_id,
        str(auth.get('mandate_id') or ('owner-accept:' + str(auth.get('authorized_at') or ''))),
        int(auth.get('inbox_revision') or 1), wake_allowed=authorized,
        active=authorized and record.get('status') not in side_tasks._TERMINALE,
        due_at=due, lineage=str(origin.get('lineage') or ''))


def resolve_authority(source_id, occurrence_id):
    from core.services import side_tasks
    record = side_tasks.get(source_id)
    return authority_for(record, occurrence_id) if record else None


def wake_gate(authority):
    from core.services import side_tasks, autonomous_side_task_dispatcher as dispatcher
    record = side_tasks.get(authority.source_id) or {}
    if record.get('status') not in {'pending', 'queued', 'activated', 'running'}:
        return False, 'source_not_pending'
    if not dispatcher._idle_long_enough():
        return False, 'source_not_idle'
    if not dispatcher._daily_budget_allows():
        return False, 'source_daily_cap'
    return True, ''


def submit(source_id):
    from core.services import side_tasks, autonomous_side_task_dispatcher as dispatcher
    from core.services.wake_gateway import anmod_om_vaekning
    record = side_tasks.get(source_id)
    if not record:
        return {'status': 'rejected', 'grund': 'source_missing'}
    return anmod_om_vaekning(kilde='side_task', sag=source_id,
        tekst=dispatcher._directive(record), source_kind='side_task', source_id=source_id,
        occurrence_id=occurrence(record), bruger_id=record.get('owner_user_id', ''),
        task_id=source_id, origin='side-task-' + str(record.get('autonomy_mode') or 'inspect'),
        max_tool_calls=int(record.get('max_tool_calls') or 12),
        max_seconds=float(int(record.get('max_minutes') or 20) * 60))


def source_event(post, event):
    from core.services import side_tasks, autonomous_side_task_dispatcher as dispatcher
    expected = binding.authority_from_dict(post['binding'])
    receipt = ':'.join([post['claim_token'], str(post['claim_epoch']),
                        str(post['binding_version']), post['admitted_run_id'], event])
    with side_tasks.med_laas(side_tasks._STATE_KEY):
        rows = side_tasks._load_all()
        record = next((r for r in rows if r.get('side_task_id') == expected.source_id), None)
        if record is None:
            return False
        receipts = record.setdefault('inbox_receipts', [])
        if receipt in receipts:
            return True
        if event == 'accepted':
            current = authority_for(record, expected.occurrence_id)
            if (current != expected or not binding.validate_scope(expected.scope)
                    or not current.wake_allowed or not current.active
                    or record.get('status') not in {'pending', 'queued'}
                    or not dispatcher._daily_budget_allows() or not dispatcher._idle_long_enough()
                    or side_tasks.sovende(record)
                    or int(record.get('autonomy_attempts') or 0) >= side_tasks._AUTONOMY_MAX_ATTEMPTS):
                return False
            now = datetime.now(UTC)
            record['autonomy_previous_status'] = record['status']
            side_tasks.apply_transition(record, 'activated', actor=post['claim_token'], now=now)
            record['autonomy_lease_owner'] = post['claim_token']
            record['autonomy_lease_until'] = (now + timedelta(minutes=70)).isoformat()
            record['autonomy_attempts'] = int(record.get('autonomy_attempts') or 0) + 1
            record['arbejds_session'], record['arbejds_run_id'] = expected.scope.session_id, post['admitted_run_id']
            side_tasks.apply_transition(record, 'running', actor=post['claim_token'], now=now)
            record['autonomy_started_at'] = now.isoformat()
        elif event == 'terminal':
            if record.get('arbejds_run_id') != post['admitted_run_id']:
                return False
            # Match reconcile_run: explicit task decisions win, ordinary turn
            # completion pauses rather than inventing task completion.
            if record.get('status') in side_tasks.ACTIVE_STATUSES:
                target = 'failed' if post['afgjort_grund'] == 'failed' else 'paused'
                side_tasks.apply_transition(record, target, actor='runtime',
                    reason='Inbox run ended without an explicit task completion receipt')
        else:
            return False
        receipts.append(receipt)
        # Charge before committing the source receipt. A failure can charge
        # conservatively twice, but can never acknowledge an uncharged start.
        if event == 'accepted':
            dispatcher._note_daily_start(expected.source_id)
        side_tasks._save_all(rows)
    return True


def source_decision(post, action, *, reason='', bevis=''):
    """Execute a bounded done/drop decision under side_tasks lock reusing resolve lifecycle."""
    from core.runtime import db_inbox_decisions
    from core.services import side_task_resolution, side_tasks

    action_n = str(action or '').strip().lower()
    if action_n == 'done':
        decision = 'completed'
    elif action_n == 'drop':
        decision = 'dismissed'
    else:
        return {
            'status': 'rejected',
            'reason': 'invalid_action',
            'error': 'unknown side-task decision',
            'definite_no_effect': True,
        }

    decision, arg_error = side_task_resolution.validate_resolve_args(
        decision, reason=reason, bevis=bevis, min_bevis=side_tasks._MIN_BEVIS,
    )
    if arg_error:
        return {
            'status': 'rejected',
            'reason': 'validation_failed',
            'error': arg_error,
            'definite_no_effect': True,
        }

    try:
        expected = binding.authority_from_dict(post['binding'])
    except (TypeError, ValueError, KeyError):  # forkert formet binding → afvises nedenfor som rejected (definite_no_effect)
        return {
            'status': 'rejected',
            'reason': 'unbound',
            'error': 'invalid side_task binding',
            'definite_no_effect': True,
        }

    receipt = ':'.join([
        'decision',
        str(post['claim_token']),
        str(post['claim_epoch']),
        str(post['binding_version']),
        decision,
    ])
    saving = False
    gammel_vaekning = ''
    try:
        with side_tasks.med_laas(side_tasks._STATE_KEY):
            scope, durable_role = db_inbox_decisions.capture_verified_decision_scope()
            if scope is None or scope != expected.scope:
                return {
                    'status': 'rejected',
                    'reason': 'scope_or_role_revoked',
                    'error': 'authenticated scope or durable user role invalid',
                    'definite_no_effect': True,
                }
            rows = side_tasks._load_all()
            record = next(
                (r for r in rows if r.get('side_task_id') == expected.source_id),
                None,
            )
            if record is None:
                return {
                    'status': 'rejected',
                    'reason': 'source_missing',
                    'error': 'side task not found',
                    'definite_no_effect': True,
                }
            receipts = record.setdefault('inbox_receipts', [])
            if receipt in receipts:
                return {'status': 'ok'}

            auth = record.get('authorization') or {}
            if auth.get('kind') == 'owner_accept':
                if (durable_role != 'owner'
                        or binding.canonical_owner(str(auth.get('accepted_by') or '')) != scope.owner_id):
                    return {
                        'status': 'rejected',
                        'reason': 'role_revoked',
                        'error': 'owner role required for owner_accept side task',
                        'definite_no_effect': True,
                    }

            current = authority_for(record, expected.occurrence_id)
            if (current != expected
                    or not current.active
                    or not binding.validate_scope(expected.scope)):
                return {
                    'status': 'rejected',
                    'reason': 'authority_changed',
                    'error': 'side task authority changed or revoked',
                    'definite_no_effect': True,
                }

            applied = side_task_resolution.apply_resolve_in_lock(
                record,
                decision,
                dispatch_gate_fn=side_tasks.dispatch_gate,
                lukket_af='inbox',
                reason=str(reason or '').strip(),
                bevis=str(bevis or '').strip(),
            )
            if applied.get('status') != 'ok':
                return {
                    'status': 'rejected',
                    'reason': 'source_transition_rejected',
                    'error': str(applied.get('error') or 'transition rejected'),
                    'definite_no_effect': True,
                }
            gammel_vaekning = str(applied.get('gammel_vaekning') or '')
            receipts.append(receipt)
            saving = True
            side_tasks._save_all(rows)
    except Exception as exc:  # noqa: BLE001
        return {
            'status': 'error',
            'reason': 'source_save_failed' if saving else 'source_lock_failed',
            'error': str(exc),
            'definite_no_effect': not saving,
        }

    side_task_resolution.finalize_terminal_effects(
        expected.source_id,
        decision,
        gammel_vaekning=gammel_vaekning,
        bevis=str(bevis or '').strip(),
        reason=str(reason or '').strip(),
        cancel_wakeup_fn=side_tasks._annuller_vaekning_id,
        close_inbox_fn=lambda tid, dec, *, bevis, reason: side_tasks._luk_indbakke_poster(
            tid,
            dec,
            bevis=bevis,
            reason=reason,
            owner_id=expected.scope.owner_id,
            allowed_session_id=expected.scope.session_id,
        ),
    )
    return {'status': 'ok'}


def timer_missing(record):
    """Retry only after a successful scoped read proving the exact key absent."""
    from core.runtime import db_inbox
    try:
        owner = record['owner_user_id']
        return bool(owner) and db_inbox.hent(
            bruger_id=owner, kilde_id=record['vaekning_id']) is None
    except Exception as exc:
        logger.warning("Side-task Inbox timer read failed (%s)", type(exc).__name__)
        return False


def retime(record, key):
    """Only the authenticated owner may move the deadline on this same binding."""
    from dataclasses import replace
    from core.runtime import db_inbox, db_inbox_admission
    try:
        if not key:
            key = db_inbox_admission.occurrence_key(
                record['owner_user_id'], 'side_task', record['side_task_id'], occurrence(record))
        post = db_inbox.hent(bruger_id=record['owner_user_id'], kilde_id=key)
        if not post or post.get('admission_state') != 'bound':
            return False
        previous = binding.authority_from_dict(post['binding'])
        current = authority_for(record, occurrence(record))
        if (not current or not current.active or previous == current
                or replace(previous, due_at=current.due_at) != current
                or post['session_id'] != current.scope.session_id
                or post['task_id'] != current.source_id):
            return False
        result = db_inbox_admission.rebind_item(post, current, reason='side_task_timer')
        return key if result['status'] == 'ok' else False
    except Exception as exc:
        logger.warning("Side-task Inbox timer rebind failed (%s)", type(exc).__name__)
        return False
