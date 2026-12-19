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
    if not enabled() or not isinstance(arguments, dict):
        return {'status': 'error', 'error': 'Godkendelsen er ikke tilgængelig.'}
    # The executor adds private runtime fields after removing model-supplied
    # lookalikes. Authority comes from the bound context, never those fields.
    public = {key: value for key, value in arguments.items() if not str(key).startswith('_runtime_')}
    if set(public) != {'routine_id'} or not isinstance(public['routine_id'], str) or not 1 <= len(public['routine_id']) <= 200:
        return {'status': 'error', 'error': 'Godkendelsen er ikke tilgængelig.'}
    try:
        # The private intention stays server-side; model and tool output only
        # learn that user approval is pending.
        prepare_from_tool(public['routine_id'])
        return {'status': 'approval_pending'}
    except Exception:
        return {'status': 'error', 'error': 'Godkendelsen er ikke tilgængelig.'}
