"""Authenticated exact-home routine booking; no runtime/session guessing."""
from __future__ import annotations

import base64
import hashlib
import json
import re
from dataclasses import asdict

from core.services.inbox_binding import InboxScope
from core.services.routine_authorization import RoutineForbidden

HOME_CHOICES = frozenset({'CURRENT_SESSION', 'NEW_DEDICATED_SESSION'})
COMMAND_FIELDS = ('home_choice', 'booking_key', 'origin_session_id', 'wake_allowed')


def discard_booking_commands(values: dict) -> None:
    for key in COMMAND_FIELDS:
        values.pop(key, None)


def capture_booking(actor, values: dict) -> tuple[object, InboxScope, str, str, bool, str]:
    """Client addresses are checked against authenticated durable scope."""
    from core.identity.workspace_context import current_user_id, current_role
    from core.services.routine_identity import resolve_principal
    from core.services.inbox_binding import canonical_owner, capture_booking_scope

    if actor.actor_kind != 'user':
        raise RoutineForbidden('user routine booking requires an authenticated user')
    try:
        fresh = resolve_principal(current_user_id())
    except Exception as exc:
        raise RoutineForbidden('authenticated routine principal unavailable') from exc
    if (fresh.role not in {'owner', 'admin', 'member', 'partner'} or current_role() != fresh.role
            or canonical_owner(actor.canonical_user_id) != fresh.canonical_user_id
            or actor.role != fresh.role):
        raise RoutineForbidden('routine booking principal or role changed')
    scope = capture_booking_scope(str(values.get('origin_session_id') or ''))
    if scope is None or scope.owner_id != fresh.canonical_user_id or scope.session_id.startswith('auto-'):
        raise RoutineForbidden('authenticated routine origin unavailable')
    if values.get('capability_scope') != scope.domain:
        raise RoutineForbidden('routine mode must match authenticated origin')
    choice = values.get('home_choice')
    if choice not in HOME_CHOICES:
        raise ValueError('explicit current or new dedicated routine home is required')
    key = values.get('booking_key')
    if not isinstance(key, str) or not re.fullmatch(r'[A-Za-z0-9._:-]{1,128}', key):
        raise ValueError('a bounded explicit booking_key is required')
    wake = values.get('wake_allowed')
    if type(wake) is not bool:
        raise ValueError('wake_allowed must be an explicit boolean')
    if values.get('execution_mode') not in ('', 'session', None):
        raise ValueError('user routines require exact-session execution')
    if 'booking' in dict(values.get('delivery_policy') or {}):
        raise ValueError('routine booking metadata is server-owned')
    for key_name, trusted in [('workspace_name', scope.workspace), ('workspace_kind', scope.workspace_kind), ('workspace_root', scope.workspace_root)]:
        supplied = values.get(key_name)
        if supplied and supplied != trusted:
            raise RoutineForbidden('routine workspace must match authenticated origin')
        values[key_name] = trusted
    # Hash the canonical request, not generated IDs, ambient settings or now().
    payload = dict(values)
    discard_booking_commands(payload)
    instruction = payload.get('instruction', b'')
    payload['instruction'] = base64.b64encode(instruction if isinstance(instruction, bytes) else str(instruction).encode()).decode()
    payload.update(origin_scope=asdict(scope), home_choice=choice, wake_allowed=wake,
                   execution_mode='session', booked_role=fresh.role)
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()).hexdigest()
    discard_booking_commands(values)
    values['execution_mode'] = 'session'
    return fresh, scope, str(choice), str(key), wake, digest


def prepare_booking_home(conn, routine_id: str, *, origin_scope: InboxScope,
                         choice: str, title: str, role: str, wake_allowed: bool,
                         delivery_policy: dict) -> dict:
    from core.services.routine_session import create_routine_home
    scope = create_routine_home(conn, routine_id=routine_id, title=title,
                                origin_scope=origin_scope, home_choice=choice,
                                actor_role=role)
    policy = dict(delivery_policy)
    policy['booking'] = {'schema_version': 1, 'scope': asdict(scope),
                         'origin_scope': asdict(origin_scope), 'home_choice': choice,
                         'authority_ref': f'routine-booking:{routine_id}', 'revision': 1,
                         'wake_allowed': wake_allowed, 'booked_role': role,
                         'lineage': f'authenticated-session:{origin_scope.session_id}'}
    return policy


def booked_scope(record: dict) -> InboxScope | None:
    """Read typed persisted provenance; callers still revalidate authorization."""
    try:
        booking = record['delivery_policy']['booking']
        scope = InboxScope(**booking['scope'])
        if (booking['schema_version'] != 1 or booking['revision'] < 1
                or booking['home_choice'] not in HOME_CHOICES
                or booking['authority_ref'] != f"routine-booking:{record['routine_id']}"
                or scope.owner_id != record['owner_user_id']):
            return None
        return scope
    except (KeyError, TypeError, ValueError):  # mangler/forkert formet booking-felt → ingen scope (fail closed)
        return None


def preserve_booking_on_update(record: dict, changes: dict) -> None:
    """Schedule/content edits retain home; destination/authority repair is explicit."""
    delivery = dict(record.get('delivery_policy') or {})
    original = delivery.get('booking')
    policy = dict(changes.get('delivery_policy') or {}) if 'delivery_policy' in changes else dict(delivery)
    if 'delivery_policy' in changes and 'booking' in policy:
        raise ValueError('routine booking metadata requires explicit authorized repair')
    if not original:
        return
    scope = booked_scope(record)
    if scope is None:
        raise RoutineForbidden('invalid routine booking requires explicit repair')
    for field, expected in [('capability_scope', scope.domain), ('workspace_name', scope.workspace), ('workspace_kind', scope.workspace_kind), ('workspace_root', scope.workspace_root)]:
        if field in changes and changes[field] != expected:
            raise RoutineForbidden('routine home change requires explicit authorized repair')
    classification = dict(policy.get('classification') or delivery.get('classification') or {})
    if classification.get('execution_mode') != 'session':
        raise ValueError('booked user routines require exact-session execution')
    policy['classification'] = classification
    # Every definition/mandate edit fences admission of the old source snapshot.
    policy['booking'] = {**original, 'revision': int(original['revision']) + 1}
    changes['delivery_policy'] = policy
