"""Snævert chat-værktøj: omdøb en af ejerens egne rutiner og vis det native succeskort (acceptrække 01).

Eneste kaldested af ``present_routine_change`` i en chat-tur. Kun navnet kan ændres; ejer, workspace og
version kommer fra den bundne identitet og RoutineService (optimistisk versionstjek), aldrig fra argumenter.
Gated bag samme pilotflag som ``list_my_routines`` (``routine_card_pilot``).
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

DEFINITION = {'type': 'function', 'function': {
    'name': 'routine_change',
    'description': 'Rename one of your routines (name only).',
    'parameters': {'type': 'object', 'properties': {
        'routine_id': {'type': 'string', 'minLength': 1, 'maxLength': 200},
        'name': {'type': 'string', 'minLength': 1, 'maxLength': 160},
    }, 'required': ['routine_id', 'name'], 'additionalProperties': False},
}}

_DENIED = {'status': 'error', 'error': 'Rutinen kan ikke omdøbes.'}


def rename_routine(arguments: dict) -> dict:
    from core.tools.routine_readonly_tool import enabled
    if not enabled() or not isinstance(arguments, dict):
        return dict(_DENIED)
    public = {k: v for k, v in arguments.items() if not str(k).startswith('_runtime_')}
    rid, name = public.get('routine_id'), public.get('name')
    if (set(public) != {'routine_id', 'name'} or not isinstance(rid, str) or not isinstance(name, str)
            or not 1 <= len(rid) <= 200 or not name.strip() or len(name) > 160):
        return dict(_DENIED)
    try:
        from core.services.attachment_authorization import current_verified_principal
        from core.identity.workspace_context import current_user_id
        from core.services.routine_identity import resolve_principal
        from core.services.routine_service import RoutineService
        from core.tools.tool_scoping import current_tool_scope
        subject = current_verified_principal()
        if not subject or subject != current_user_id() or current_tool_scope() != 'chat':
            return dict(_DENIED)
        actor = resolve_principal(subject)
        if actor.canonical_user_id != subject:
            return dict(_DENIED)
        service = RoutineService(actor)
        current = service.get(rid)
        if current is None:
            return dict(_DENIED)
        view = service.update(rid, expected_version=current.version, name=' '.join(name.split()))
        from core.services.routine_change_card import present_routine_change
        return present_routine_change(view, actor=actor)
    except Exception as exc:  # fail-closed: modellen får kun et neutralt afslag, årsagen logges
        logger.warning('routine_change afvist: %s', exc)
        return dict(_DENIED)
