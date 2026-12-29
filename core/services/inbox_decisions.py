"""Bounded source decisions (done/drop) for the unified inbox.

Enforces fresh canonical authenticated principal + exact current Chat/Code
session/workspace, immutable stored binding, and fresh source authority at the
effect boundary. Source effects execute outside SQLite writer transactions
under a durable decision fence; uncertain failures park in `needs_reconcile`.
"""
from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import Any, Callable

from core.runtime import db_inbox, db_inbox_decisions

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SourceEffectResult:
    outcome: str  # 'ok' | 'rejected' | 'uncertain'
    reason: str = ''
    error: str = ''
    definite_no_effect: bool = False


def _server_close_source() -> Callable[[dict[str, Any]], Any] | None:
    """Lazy server-owned lookup of inbox_state._luk_kilden; never caller-injectable."""
    from core.services import inbox_state
    fn = getattr(inbox_state, '_luk_kilden', None)
    return fn if callable(fn) else None


def _spor_afgjort(owner_id: str, post_id: str, action: str, source_kind: str, grund: str = '') -> None:
    try:
        from core.services import inbox_state
        payload: dict[str, Any] = {
            'bruger_id': owner_id,
            'kilde_id': post_id,
            'udfald': action,
            'kildetype': source_kind,
        }
        if action == 'drop':
            payload['grund'] = grund
        inbox_state._spor('inbox.afgjort', payload)
    except Exception as exc:  # noqa: BLE001
        logger.warning('inbox_decisions: kunne ikke spore afgoerelse %s/%s: %s', action, post_id, exc)


def _adapter_decision_hook(source_kind: str):
    from core.services import inbox_source_adapters
    mod = inbox_source_adapters.adapter(source_kind)
    if mod is None:
        return None, None
    hook = getattr(mod, 'source_decision', None)
    return mod, hook if callable(hook) else None


def _plan_source_effect(
    fresh: dict[str, Any],
    authority: Any,
    action: str,
    *,
    bevis: str,
    reason: str,
) -> tuple[str, str, str]:
    """Closed lock-free source-decision policy; no blanket trust of arbitrary kinds."""
    kind = authority.source_kind

    if kind == 'ci_svar' and authority.occurrence_id == 'result':
        return 'none', '', ''

    if kind == 'side_task':
        from core.services import side_task_resolution, side_tasks
        decision = 'completed' if action == 'done' else 'dismissed'
        _, arg_error = side_task_resolution.validate_resolve_args(
            decision, reason=reason, bevis=bevis, min_bevis=side_tasks._MIN_BEVIS,
        )
        if arg_error:
            return 'invalid', 'validation_failed', arg_error
        _, hook = _adapter_decision_hook('side_task')
        if hook is not None:
            return 'effect', '', ''
        return 'unavailable', 'side_task_source_decision_unavailable', 'side_task source handler unavailable'

    if kind == 'self_wakeup':
        mod, hook = _adapter_decision_hook('self_wakeup')
        if hook is not None:
            return 'effect', '', ''
        if mod is not None:
            return 'unavailable', 'self_wakeup_source_decision_unavailable', 'self_wakeup source decision handler unavailable'
        if action == 'done':
            if _server_close_source() is not None:
                return 'effect', '', ''
            return 'unavailable', 'self_wakeup_source_decision_unavailable', 'self_wakeup source decision handler unavailable'
        return 'none', '', ''

    # All other sources (`routine` drop, `nexus`, `reminder`, `task_continuation`,
    # `proactive_transfer`) require an explicit server-owned adapter `source_decision`.
    _, hook = _adapter_decision_hook(kind)
    if hook is not None:
        return 'effect', '', ''
    return 'unavailable', f'{kind}_source_decision_unavailable', f'{kind} source decision handler unavailable'


def _interpret_source_response(res: Any, *, allow_bool_true: bool = False) -> SourceEffectResult:
    if allow_bool_true and res is True:
        return SourceEffectResult(outcome='ok')
    if isinstance(res, dict):
        status = str(res.get('status') or '')
        if status in ('ok', 'already'):
            return SourceEffectResult(outcome='ok')
        if status in ('rejected', 'denied') and res.get('definite_no_effect') is True:
            return SourceEffectResult(
                outcome='rejected',
                reason=str(res.get('reason') or 'source_rejected'),
                error=str(res.get('error') or status),
                definite_no_effect=True,
            )
        return SourceEffectResult(
            outcome='uncertain',
            reason=str(res.get('reason') or 'source_callback_failed'),
            error=str(res.get('error') or res),
            definite_no_effect=False,
        )
    return SourceEffectResult(
        outcome='uncertain',
        reason='source_callback_failed',
        error=f'unexpected source decision result: {res!r}',
        definite_no_effect=False,
    )


def _execute_source_effect(
    reserved: dict[str, Any],
    authority: Any,
    action: str,
    *,
    reason: str,
    bevis: str,
) -> SourceEffectResult:
    """Run source effect outside SQLite TX under the reserved durable fence."""
    kind = authority.source_kind
    _, hook = _adapter_decision_hook(kind)
    if hook is not None:
        try:
            res = hook(reserved, action, reason=reason, bevis=bevis)
        except Exception as exc:  # noqa: BLE001
            return SourceEffectResult(
                outcome='uncertain',
                reason='source_callback_exception',
                error=str(exc),
                definite_no_effect=False,
            )
        return _interpret_source_response(res, allow_bool_true=True)

    if kind == 'self_wakeup' and action == 'done':
        close_fn = _server_close_source()
        if close_fn is None:
            return SourceEffectResult(
                outcome='rejected',
                reason='self_wakeup_source_decision_unavailable',
                error='self_wakeup source decision handler unavailable',
                definite_no_effect=True,
            )
        try:
            res = close_fn(reserved)
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                'inbox_decisions: _luk_kilden(%s) kastede: %s',
                reserved.get('kilde_id'), exc,
            )
            return SourceEffectResult(
                outcome='uncertain',
                reason='source_callback_exception',
                error=str(exc),
                definite_no_effect=False,
            )
        return _interpret_source_response(res, allow_bool_true=False)

    return SourceEffectResult(
        outcome='rejected',
        reason=f'{kind}_source_decision_unavailable',
        error=f'{kind} source decision handler unavailable',
        definite_no_effect=True,
    )


def decide(
    bruger_id: str,
    post_id: str,
    *,
    action: str,
    reason: str = '',
    bevis: str = '',
) -> dict[str, Any]:
    """Execute a bounded manual `done` or `drop` decision."""
    action_n = str(action or '').strip().lower()
    if action_n not in {'done', 'drop'}:
        return {'status': 'fejl', 'id': str(post_id or ''), 'reason': 'invalid_action', 'error': f'ukendt handling: {action}'}

    grund = str(reason or '').strip() if action_n == 'drop' else 'kvitteret'
    if action_n == 'drop' and not grund:
        return {'status': 'fejl', 'id': str(post_id or ''), 'reason': 'reason_required', 'error': 'reason kraeves'}

    target_status = db_inbox.STATUS_DONE if action_n == 'done' else db_inbox.STATUS_DROP

    def _plan(fresh: dict[str, Any], authority: Any, act: str) -> tuple[str, str, str]:
        return _plan_source_effect(
            fresh,
            authority,
            act,
            bevis=bevis,
            reason=grund if act == 'drop' else '',
        )

    phase1 = db_inbox_decisions.reserve_or_settle_decision(
        bruger_id=bruger_id,
        post_id=post_id,
        action=action_n,
        target_status=target_status,
        grund=grund,
        plan_source_effect=_plan,
    )
    status = phase1.get('status')
    if status == 'ok':
        result: dict[str, Any] = {
            'status': 'ok',
            'type': str(phase1.get('type') or ''),
            'id': str(phase1.get('id') or post_id),
        }
        if phase1.get('allerede'):
            result['allerede'] = str(phase1['allerede'])
        elif phase1.get('settled'):
            _spor_afgjort(
                str(phase1.get('owner_id') or ''),
                result['id'],
                action_n,
                result['type'],
                grund,
            )
        return result

    if status != 'reserved':
        return phase1

    reserved = phase1['post']
    authority = phase1['authority']
    source_kind = str(phase1['type'])
    owner_id = str(phase1['owner_id'])
    item_id = str(phase1['id'])

    effect = _execute_source_effect(
        reserved,
        authority,
        action_n,
        reason=grund if action_n == 'drop' else '',
        bevis=bevis,
    )

    if effect.outcome == 'ok':
        try:
            committed = db_inbox_decisions.commit_decision_fence(
                reserved,
                target_status=target_status,
                action=action_n,
                grund=grund,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning('inbox_decisions: commit fejlede for %s: %s', item_id, exc)
            try:
                db_inbox_decisions.park_decision_fence(
                    reserved,
                    action=action_n,
                    reason=f'decision_commit_failed:{action_n}',
                    error=str(exc),
                )
            except Exception:  # noqa: BLE001
                pass
            return {
                'status': 'fejl',
                'type': source_kind,
                'id': item_id,
                'reason': 'needs_reconcile',
                'error': str(exc),
            }
        if committed.get('status') != 'ok':
            return {
                'status': 'fejl',
                'type': source_kind,
                'id': item_id,
                'reason': str(committed.get('reason') or 'fence_lost'),
                'error': str(committed.get('error') or 'decision commit failed'),
            }
        _spor_afgjort(owner_id, item_id, action_n, source_kind, grund)
        return {'status': 'ok', 'type': source_kind, 'id': item_id}

    if effect.outcome == 'rejected' and effect.definite_no_effect:
        try:
            released = db_inbox_decisions.release_decision_fence(
                reserved,
                reason=effect.reason or 'source_rejected',
            )
        except Exception as exc:  # noqa: BLE001
            released = False
            logger.warning('inbox_decisions: kunne ikke frigive fence for %s: %s', item_id, exc)
        if not released:
            try:
                db_inbox_decisions.park_decision_fence(
                    reserved,
                    action=action_n,
                    reason='decision_release_failed',
                    error=effect.error or effect.reason,
                )
            except Exception:  # noqa: BLE001
                pass
        denied_reasons = {'authority_changed', 'source_missing', 'scope_or_role_revoked', 'role_revoked'}
        return {
            'status': 'denied' if effect.reason in denied_reasons else 'fejl',
            'type': source_kind,
            'id': item_id,
            'reason': effect.reason or 'source_rejected',
            'error': effect.error or 'source rejected decision',
        }

    try:
        db_inbox_decisions.park_decision_fence(
            reserved,
            action=action_n,
            reason=f'decision_source_failed:{action_n}',
            error=effect.error or effect.reason,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning('inbox_decisions: kunne ikke parkere %s til reconcile: %s', item_id, exc)
    return {
        'status': 'fejl',
        'type': source_kind,
        'id': item_id,
        'reason': 'needs_reconcile',
        'error': effect.error or effect.reason or 'source effect failed',
    }


def done(bruger_id: str, post_id: str, bevis: str = '') -> dict[str, Any]:
    """Kvittér en bunden indbakke-opgave i den aktuelle autentificerede session."""
    return decide(bruger_id, post_id, action='done', bevis=bevis)


def drop(bruger_id: str, post_id: str, reason: str) -> dict[str, Any]:
    """Afvis en bunden indbakke-opgave med begrundelse i den aktuelle autentificerede session."""
    return decide(bruger_id, post_id, action='drop', reason=reason)


__all__ = ['SourceEffectResult', 'decide', 'done', 'drop']
