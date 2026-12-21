"""Narrow tool producer for an owner-approved routine pause surface."""
from __future__ import annotations

DEFINITION = {'type': 'function', 'function': {
    'name': 'prepare_routine_pause',
    'description': 'Prepare a pause of one of your routines for explicit user approval.',
    'parameters': {'type': 'object', 'properties': {
        'routine_id': {'type': 'string', 'minLength': 1, 'maxLength': 200},
    }, 'required': ['routine_id'], 'additionalProperties': False},
}}


def prepare_pause(arguments: dict) -> dict:
    from core.services.routine_pause_run_scope import enabled
    from core.services.routine_pause_transaction import prepare_from_tool
    if not enabled():
        return {'status': 'error', 'code': 'approval_unavailable', 'error': 'Godkendelsen er ikke tilgængelig.'}
    if not isinstance(arguments, dict):
        return {'status': 'error', 'code': 'invalid_request', 'error': 'Godkendelsen er ikke tilgængelig.'}
    # The executor adds private runtime fields after removing model-supplied
    # lookalikes. Authority comes from the bound context, never those fields.
    public = {key: value for key, value in arguments.items() if not str(key).startswith('_runtime_')}
    if set(public) != {'routine_id'} or not isinstance(public['routine_id'], str) or not 1 <= len(public['routine_id']) <= 200:
        return {'status': 'error', 'code': 'invalid_request', 'error': 'Godkendelsen er ikke tilgængelig.'}
    try:
        # Exact bound-home, owner-only, credential, session and run-scope checks
        # execute inside the dedicated BEGIN IMMEDIATE transaction.
        prepare_from_tool(public['routine_id'], expected_tool='prepare_routine_pause')
        return {'status': 'approval_pending'}
    except Exception:
        return {'status': 'error', 'code': 'approval_unavailable', 'error': 'Godkendelsen er ikke tilgængelig.'}
