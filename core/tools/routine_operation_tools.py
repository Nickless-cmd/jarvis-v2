'''Canonical M3 routine tools for Chat/Code: schedule_recurring, routine_change, scoped list/cancel.

Authority comes only from the verified principal and the authenticated exact Chat/Code scope.
Model arguments never carry owner, workspace, mode or home. Booking idempotency is the explicit
``booking_key``: to retry after a lost response, resend the IDENTICAL call with the SAME key (the
server replays the same routine and home); use a NEW key for a deliberately new routine. The key is
never derived from the clock or randomness. Success is reported only after durable read-back.
Legacy recurring rows stay parked: never listed, adopted, modified or deleted here.
'''
from __future__ import annotations

import logging
import re
from typing import Any

logger = logging.getLogger(__name__)

_UNIT_SECONDS = {'minutes': 60, 'hours': 3600, 'days': 86400}
_TARGETS = {'current_session': 'CURRENT_SESSION', 'new_dedicated_session': 'NEW_DEDICATED_SESSION'}
_KEY = re.compile(r'[A-Za-z0-9._:-]{1,128}')
_SCHEDULE_KEYS = frozenset({'purpose', 'name', 'schedule', 'timezone', 'target', 'delivery',
                            'wake_allowed', 'booking_key'})
_LEGACY_ARGS = frozenset({'focus', 'interval', 'unit', 'delay_minutes', 'weekdays', 'weekday_times',
                          'mode', 'destination', 'execution_mode', 'workspace', 'session_id',
                          'home_choice', 'channel'})
_ACTION_KEYS = {'rename': {'name'}, 'reschedule': {'schedule', 'timezone'},
                'pause': set(), 'resume': set(), 'cancel': set()}
_GENERIC = 'Handlingen kan ikke udføres.'
_DENIED_TEXT = 'Rutinen er ikke tilgængelig her.'


class _Fail(Exception):
    def __init__(self, code: str, message: str = ''):
        super().__init__(code)
        self.code = code
        self.message = message or _GENERIC


def _error(code: str, message: str = '') -> dict:
    return {'status': 'error', 'code': code, 'error': message or _GENERIC}


def _fail_result(exc: _Fail) -> dict:
    return _error(exc.code, exc.message)


def _denied() -> _Fail:
    return _Fail('denied', _DENIED_TEXT)


def _public(arguments: dict) -> dict:
    return {k: v for k, v in arguments.items() if not str(k).startswith('_runtime_')}


def retired_legacy(name: str) -> dict:
    replacement = 'routine_change' if name.startswith('set_recurring') else 'schedule_recurring'
    return {'status': 'retired', 'code': 'legacy_recurring_retired', 'tool': name,
            'replacement': replacement,
            'error': f'{name} is retired; the legacy recurring scheduler is parked. Use {replacement}.'}


# ---------------------------------------------------------------- definitions

SCHEDULE_DEFINITION = {'type': 'function', 'function': {
    'name': 'schedule_recurring',
    'description': (
        'Book a recurring routine in an exact Chat or Code home. You MUST choose target explicitly: '
        'current_session (this session) or new_dedicated_session (a new session of the same mode). '
        'Schedule, timezone, delivery and wake_allowed are required. booking_key is a stable idempotency '
        'key: to retry after a lost response resend the identical call with the same key; use a new key '
        'only for a deliberately new routine. Returns the durable routine id, verified home and schedule.'),
    'parameters': {'type': 'object', 'properties': {
        'purpose': {'type': 'string', 'minLength': 1, 'maxLength': 2000,
                    'description': 'What the routine should do each time it fires.'},
        'name': {'type': 'string', 'minLength': 1, 'maxLength': 160},
        'schedule': {'type': 'object', 'properties': {
            'every': {'type': 'integer', 'minimum': 1},
            'unit': {'type': 'string', 'enum': ['minutes', 'hours', 'days']},
        }, 'required': ['every', 'unit'], 'additionalProperties': False},
        'timezone': {'type': 'string', 'description': 'IANA timezone, e.g. Europe/Copenhagen.'},
        'target': {'type': 'string', 'enum': ['current_session', 'new_dedicated_session']},
        'delivery': {'type': 'string', 'enum': ['home_session']},
        'wake_allowed': {'type': 'boolean'},
        'booking_key': {'type': 'string', 'minLength': 1, 'maxLength': 128},
    }, 'required': ['purpose', 'schedule', 'timezone', 'target', 'delivery', 'wake_allowed', 'booking_key'],
        'additionalProperties': False},
}}

LIST_DEFINITION = {'type': 'function', 'function': {
    'name': 'list_recurring',
    'description': 'List the routines booked in THIS exact session home (legacy recurring rows are parked and not listed).',
    'parameters': {'type': 'object', 'properties': {
        'include_cancelled': {'type': 'boolean'}}, 'required': [], 'additionalProperties': False},
}}

CANCEL_DEFINITION = {'type': 'function', 'function': {
    'name': 'cancel_recurring',
    'description': 'Cancel (stop) a routine booked in this exact session home. task_id is the routine_id from list_recurring.',
    'parameters': {'type': 'object', 'properties': {
        'task_id': {'type': 'string', 'minLength': 1, 'maxLength': 200}},
        'required': ['task_id'], 'additionalProperties': False},
}}

ROUTINE_CHANGE_DEFINITION = {'type': 'function', 'function': {
    'name': 'routine_change',
    'description': (
        'Change one of your routines booked in this exact session home: rename, reschedule '
        '(schedule + timezone required), pause (needs your approval), resume or cancel. '
        'Success is reported only after the change is verified as persisted.'),
    'parameters': {'type': 'object', 'properties': {
        'action': {'type': 'string', 'enum': ['rename', 'reschedule', 'pause', 'resume', 'cancel']},
        'routine_id': {'type': 'string', 'minLength': 1, 'maxLength': 200},
        'name': {'type': 'string', 'minLength': 1, 'maxLength': 160},
        'schedule': {'type': 'object', 'properties': {
            'every': {'type': 'integer', 'minimum': 1},
            'unit': {'type': 'string', 'enum': ['minutes', 'hours', 'days']},
        }, 'required': ['every', 'unit'], 'additionalProperties': False},
        'timezone': {'type': 'string'},
        'expected_version': {'type': 'integer', 'minimum': 1},
    }, 'required': ['action', 'routine_id'], 'additionalProperties': False},
}}


def canonical_recurring_definitions() -> list[dict[str, Any]]:
    import copy
    return [copy.deepcopy(d) for d in (SCHEDULE_DEFINITION, LIST_DEFINITION, CANCEL_DEFINITION)]


# ------------------------------------------------------------------ helpers

def _parse_schedule(schedule: Any, timezone: Any) -> tuple[int, str]:
    if not isinstance(schedule, dict) or set(schedule) != {'every', 'unit'}:
        raise _Fail('schedule_invalid', 'schedule must be {every:int, unit:minutes|hours|days}.')
    every, unit = schedule['every'], schedule['unit']
    if type(every) is not int or every < 1 or unit not in _UNIT_SECONDS:
        raise _Fail('schedule_invalid', 'schedule must be {every:int, unit:minutes|hours|days}.')
    seconds = every * _UNIT_SECONDS[unit]
    if seconds < 300 or seconds > 366 * 86400:
        raise _Fail('schedule_invalid', 'Interval must be between 5 minutes and 366 days.')
    if not isinstance(timezone, str) or not timezone.strip() or len(timezone) > 64:
        raise _Fail('timezone_required', 'An explicit IANA timezone is required.')
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo(timezone.strip())
    except Exception:
        raise _Fail('timezone_invalid', 'Unknown IANA timezone.')
    return seconds, timezone.strip()


def _authority():
    '''(owner actor, exact current Chat/Code scope) from verified server context only.'''
    from core.services.routine_scoped_mutation import capture_owner_authority
    try:
        return capture_owner_authority()
    except Exception:
        raise _denied()


def _record(view) -> dict:
    return {'routine_id': view.routine_id, 'owner_user_id': view.owner_user_id,
            'delivery_policy': view.delivery_policy}


def _home(view):
    from core.services.routine_booking import booked_scope
    return booked_scope(_record(view))


def _revision(view) -> int:
    return int(view.delivery_policy['booking']['revision'])


def _home_view(scope) -> dict:
    return {'domain': scope.domain, 'session_id': scope.session_id, 'workspace': scope.workspace,
            'workspace_kind': scope.workspace_kind}


def _schedule_view(view) -> dict | None:
    config = dict(view.trigger_config or {})
    seconds, tz = config.get('seconds'), config.get('timezone')
    if view.trigger_kind != 'interval' or type(seconds) is not int or seconds < 1:
        return None
    for unit in ('days', 'hours', 'minutes'):
        if seconds % _UNIT_SECONDS[unit] == 0:
            return {'every': seconds // _UNIT_SECONDS[unit], 'unit': unit, 'timezone': tz}
    return {'every': seconds, 'unit': 'seconds', 'timezone': tz}


def _next_occurrence(view) -> str | None:
    '''Only a persisted scheduler timestamp on an active routine is reported; never invented.'''
    if getattr(view, 'status', None) != 'active':
        return None
    from datetime import datetime
    config = dict(view.trigger_config or {})
    candidates = (
        getattr(view, 'next_run_at', None),
        getattr(view, 'next_fire_at', None),
        getattr(view, 'next_occurrence_at', None),
        config.get('next_run_at'),
        config.get('next_fire_at'),
        config.get('next_occurrence_at'),
    )
    for value in candidates:
        if not isinstance(value, str) or not value.strip():
            continue
        try:
            parsed = datetime.fromisoformat(value.strip())
            if parsed.tzinfo is not None:
                return value.strip()
        except ValueError:  # ugyldigt tidsformat → prøv næste kandidat, til sidst None
            continue
    return None


def _resolve(service, actor, scope, routine_id):
    '''ID -> exact bound home equal to the CURRENT authenticated scope; uniform denial otherwise.'''
    from core.services.inbox_binding import validate_scope
    if not isinstance(routine_id, str) or not 1 <= len(routine_id) <= 200:
        raise _denied()
    try:
        view = service.get(routine_id)
    except Exception:
        raise _denied()
    if view is None or view.owner_user_id != actor.canonical_user_id or view.access_scope != 'user_private':
        raise _denied()
    home = _home(view)
    if home is None or home != scope or not validate_scope(home):
        raise _denied()
    try:
        _revision(view)
    except Exception:
        raise _denied()
    return view


def _readback(service, scope, current, delta: int):
    back = service.get(current.routine_id)
    if (back is None or _home(back) != scope or _revision(back) != _revision(current) + delta):
        raise _Fail('unverified', 'Ændringen kunne ikke verificeres som gemt.')
    return back


def _result(action: str, back, scope) -> dict:
    return {'status': 'ok', 'tool': 'routine_change', 'action': action, 'routine_id': back.routine_id,
            'routine_status': back.status, 'version': back.version, 'revision': _revision(back),
            'home': _home_view(scope), 'schedule': _schedule_view(back),
            'next_occurrence': _next_occurrence(back), 'verified': True}


# ------------------------------------------------------------ schedule_recurring

def _validate_schedule_args(public: dict) -> dict:
    unknown = set(public) - _SCHEDULE_KEYS
    if unknown:
        if unknown & _LEGACY_ARGS:
            raise _Fail('legacy_argument_retired', 'Legacy scheduling arguments are retired.')
        raise _Fail('unsupported_argument', 'Unsupported argument.')
    purpose = public.get('purpose')
    if not isinstance(purpose, str) or not ' '.join(purpose.split()) or len(purpose) > 2000:
        raise _Fail('purpose_required', 'purpose is required (max 2000 chars).')
    purpose = ' '.join(purpose.split())
    name = public.get('name')
    if name is None:
        name = purpose[:80].rstrip()
    elif not isinstance(name, str) or not ' '.join(name.split()) or len(name) > 160:
        raise _Fail('name_invalid', 'name must be 1-160 characters.')
    name = ' '.join(name.split())
    if 'target' not in public:
        raise _Fail('target_required', 'target must be explicitly current_session or new_dedicated_session.')
    target = public['target']
    if not isinstance(target, str) or target not in _TARGETS:
        raise _Fail('target_invalid', 'target must be current_session or new_dedicated_session.')
    if public.get('delivery') != 'home_session':
        raise _Fail('delivery_invalid', 'delivery must be home_session.')
    wake = public.get('wake_allowed')
    if type(wake) is not bool:
        raise _Fail('wake_allowed_required', 'wake_allowed must be an explicit boolean.')
    key = public.get('booking_key')
    if not isinstance(key, str) or not _KEY.fullmatch(key):
        raise _Fail('booking_key_required', 'A bounded explicit booking_key is required.')
    seconds, tz = _parse_schedule(public.get('schedule'), public.get('timezone'))
    return {'purpose': purpose, 'name': name, 'target': target, 'wake': wake, 'key': key,
            'seconds': seconds, 'timezone': tz}


def schedule_recurring(arguments: dict) -> dict:
    if not isinstance(arguments, dict):
        return _error('invalid_request')
    try:
        v = _validate_schedule_args(_public(arguments))
        actor, scope = _authority()
        from core.services.routine_service import RoutineService
        from core.services.routine_types import RoutineCreate
        from core.services.inbox_binding import validate_scope
        command = RoutineCreate(
            name=v['name'], instruction=v['purpose'].encode('utf-8'), capability_scope=scope.domain,
            trigger_kind='interval', trigger_config={'seconds': v['seconds'], 'timezone': v['timezone']},
            delivery_policy={'channel': 'home_session'}, home_choice=_TARGETS[v['target']],
            booking_key=v['key'], origin_session_id=scope.session_id, wake_allowed=v['wake'])
        service = RoutineService(actor)
        try:
            created = service.create_and_activate(command)
        except ValueError as exc:
            if 'conflict' in str(exc).lower():
                return _error('booking_conflict', 'booking_key was already used with different arguments.')
            return _error('invalid_request')
        fresh_actor, fresh_scope = _authority()
        if fresh_actor.canonical_user_id != actor.canonical_user_id or fresh_scope != scope:
            return _fail_result(_denied())
        back = service.get(created.routine_id)
        home = _home(back) if back is not None else None
        booking = dict(back.delivery_policy.get('booking') or {}) if back is not None else {}
        ok = (home is not None and validate_scope(home) and home.owner_id == actor.canonical_user_id
              and home.domain == scope.domain and booking.get('wake_allowed') is v['wake']
              and booking.get('booked_role') == 'owner'
              and (home == scope if v['target'] == 'current_session' else home.session_id != scope.session_id))
        if not ok:
            return _error('unverified', 'Rutinen kunne ikke verificeres som gemt.')
        schedule = _schedule_view(back)
        return {'status': 'ok', 'tool': 'schedule_recurring', 'routine_id': back.routine_id,
                'routine_status': back.status, 'target': v['target'], 'home': _home_view(home),
                'schedule': schedule, 'next_occurrence': _next_occurrence(back),
                'wake_allowed': v['wake'], 'booking_key': v['key'],
                'replayed': bool(created.booking_replayed), 'verified': True,
                'text': f'Routine {back.routine_id} booked in session {home.session_id}.'}
    except _Fail as exc:  # _Fail er en kendt, allerede formuleret fejl → returneres som fejlresultat
        return _fail_result(exc)
    except Exception as exc:  # fail closed, neutral message
        logger.warning('schedule_recurring afvist: %s', exc)
        return _error('unavailable')


# ------------------------------------------------------------- routine_change

def routine_change(arguments: dict) -> dict:
    from core.tools.routine_readonly_tool import enabled
    if not enabled():
        return _error('unavailable', 'Rutinen kan ikke ændres i øjeblikket.')
    if not isinstance(arguments, dict):
        return _error('invalid_request')
    public = _public(arguments)
    action = public.pop('action', None)
    expected = public.pop('expected_version', None)
    rid = public.pop('routine_id', None)
    try:
        if action is None:  # explicit safe alias: legacy rename-only call, identical validation
            if set(public) != {'name'}:
                raise _Fail('invalid_request')
            action = 'rename'
        if not isinstance(action, str) or action not in _ACTION_KEYS or set(public) != _ACTION_KEYS[action]:
            raise _Fail('invalid_request')
        if expected is not None and (type(expected) is not int or expected < 1):
            raise _Fail('invalid_request')
        new_name, seconds, tz = None, 0, ''
        if action == 'rename':
            raw = public['name']
            if not isinstance(raw, str) or not ' '.join(raw.split()) or len(raw) > 160:
                raise _Fail('invalid_request')
            new_name = ' '.join(raw.split())
        elif action == 'reschedule':
            seconds, tz = _parse_schedule(public['schedule'], public['timezone'])
        actor, scope = _authority()
        from core.services.routine_scoped_mutation import capture_owner_mutation_guard
        from core.services.routine_service import RoutineService
        service = RoutineService(actor)
        current = _resolve(service, actor, scope, rid)
        if expected is not None and expected != current.version:
            raise _Fail('stale_version', 'Rutinen er ændret siden den blev læst.')
        if action == 'pause':
            if current.status != 'active':
                raise _Fail('invalid_state')
            from core.services.routine_pause_run_scope import enabled as pause_enabled
            from core.services.routine_pause_transaction import prepare_from_tool
            if not pause_enabled():
                raise _Fail('approval_unavailable', 'Godkendelsen er ikke tilgængelig.')
            try:
                prepare_from_tool(current.routine_id, expected_tool='routine_change',
                                  expected_version=current.version)
            except ValueError as exc:
                msg = str(exc).lower()
                if 'stale' in msg:
                    raise _Fail('stale_version', 'Rutinen er ændret siden den blev læst.')
                if 'not active' in msg:
                    raise _Fail('invalid_state')
                if 'payload changed' in msg:
                    raise _Fail('approval_conflict', 'Godkendelsen er allerede bundet til en anden rutine.')
                raise _Fail('approval_unavailable', 'Godkendelsen er ikke tilgængelig.')
            except PermissionError:
                raise _Fail('approval_unavailable', 'Godkendelsen er ikke tilgængelig.')
            return {'status': 'approval_pending', 'tool': 'routine_change', 'action': 'pause',
                    'routine_id': current.routine_id, 'routine_status': current.status, 'verified': False}
        if action == 'rename':
            _, _, guard = capture_owner_mutation_guard(
                current, expected_version=current.version, expected_status=current.status)
            service.update(current.routine_id, expected_version=current.version,
                           expected_status=current.status, mutation_guard=guard, name=new_name)
            back = _readback(service, scope, current, 1)
            if back.name != new_name:
                raise _Fail('unverified', 'Ændringen kunne ikke verificeres som gemt.')
            from core.services.routine_change_card import present_routine_change
            return present_routine_change(back, actor=actor)  # existing success-card contract, rename only
        if action == 'reschedule':
            if current.status not in {'active', 'paused'} or current.trigger_kind != 'interval':
                raise _Fail('invalid_state')
            config = {**dict(current.trigger_config), 'seconds': seconds, 'timezone': tz}
            for stale_key in ('next_run_at', 'next_fire_at', 'next_occurrence_at'):
                config.pop(stale_key, None)
            _, _, guard = capture_owner_mutation_guard(
                current, expected_version=current.version, expected_status=current.status)
            service.update(current.routine_id, expected_version=current.version,
                           expected_status=current.status, mutation_guard=guard, trigger_config=config)
            back = _readback(service, scope, current, 1)
            if back.trigger_config.get('seconds') != seconds or back.trigger_config.get('timezone') != tz:
                raise _Fail('unverified', 'Ændringen kunne ikke verificeres som gemt.')
            return _result('reschedule', back, scope)
        if action == 'resume':
            if current.status != 'paused':
                raise _Fail('invalid_state')
            _, _, guard = capture_owner_mutation_guard(
                current, expected_version=current.version, expected_status='paused')
            service.resume(current.routine_id, expected_version=current.version,
                           expected_status='paused', mutation_guard=guard)
            back = _readback(service, scope, current, 0)
            if back.status != 'active':
                raise _Fail('unverified', 'Ændringen kunne ikke verificeres som gemt.')
            return _result('resume', back, scope)
        # cancel
        if current.status not in {'active', 'paused'}:
            raise _Fail('invalid_state')
        _, _, guard = capture_owner_mutation_guard(
            current, expected_version=current.version, expected_status=current.status)
        service.stop(current.routine_id, expected_version=current.version,
                     expected_status=current.status, mutation_guard=guard)
        back = _readback(service, scope, current, 0)
        if back.status != 'stopped':
            raise _Fail('unverified', 'Ændringen kunne ikke verificeres som gemt.')
        return _result('cancel', back, scope)
    except _Fail as exc:  # _Fail er en kendt, allerede formuleret fejl → returneres som fejlresultat
        return _fail_result(exc)
    except Exception as exc:
        name = type(exc).__name__
        if name == 'StaleRoutineVersion':
            return _error('stale_version', 'Rutinen er ændret siden den blev læst.')
        if name == 'InvalidRoutineTransition':
            return _error('invalid_state')
        logger.warning('routine_change afvist: %s', exc)
        return _fail_result(_denied())


# --------------------------------------------------- legacy public list / cancel

def list_recurring(arguments: dict) -> dict:
    if not isinstance(arguments, dict):
        return _error('invalid_request')
    public = _public(arguments)
    if set(public) - {'include_cancelled'} or type(public.get('include_cancelled', False)) is not bool:
        return _error('invalid_request')
    try:
        actor, scope = _authority()
        from core.services.routine_service import RoutineService
        allowed = {'active', 'paused'} | ({'stopped'} if public.get('include_cancelled') else set())
        items = []
        for view in RoutineService(actor).list():
            if view.status not in allowed or view.access_scope != 'user_private' or _home(view) != scope:
                continue
            items.append({'routine_id': view.routine_id, 'name': view.name, 'routine_status': view.status,
                          'version': view.version, 'schedule': _schedule_view(view),
                          'next_occurrence': _next_occurrence(view), 'home': _home_view(scope)})
            if len(items) >= 100:
                break
        return {'status': 'ok', 'routines': items, 'count': len(items), 'legacy_rows': 'parked_not_listed'}
    except _Fail as exc:  # _Fail er en kendt, allerede formuleret fejl → returneres som fejlresultat
        return _fail_result(exc)
    except Exception as exc:
        logger.warning('list_recurring afvist: %s', exc)
        return _fail_result(_denied())


def cancel_recurring(arguments: dict) -> dict:
    if not isinstance(arguments, dict):
        return _error('invalid_request')
    public = _public(arguments)
    if set(public) != {'task_id'}:
        return _error('invalid_request')
    return routine_change({'action': 'cancel', 'routine_id': public['task_id']})
