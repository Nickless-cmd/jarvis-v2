"""Owner- and workspace-scoped routine list for the opt-in chat pilot."""
from __future__ import annotations

DEFINITION = {'type': 'function', 'function': {
    'name': 'list_my_routines',
    'description': 'List your routines in this workspace, read-only.',
    'parameters': {'type': 'object', 'properties': {}, 'additionalProperties': False},
}}


def enabled() -> bool:
    import json
    try:
        from core.runtime.db_core import connect
        from core.services.flade_ui_kill_switch import is_active
        with connect() as conn:
            if is_active(conn):
                return False
            row = conn.execute('SELECT value_json FROM runtime_state_kv WHERE key=?', ('routine_card_pilot',)).fetchone()
        return bool(row and json.loads(row[0]) is True)
    except Exception as exc:
        import logging
        logging.getLogger(__name__).warning("routine_readonly_tool.enabled fail-closed: %s", exc)
        return False


def list_routines(arguments: dict) -> dict:
    """Use server-owned identity and the routine service, never requester arguments."""
    denied = {'status': 'error', 'error': 'Rutinerne er ikke tilgængelige.'}
    if not enabled() or not isinstance(arguments, dict) or any(not str(k).startswith('_runtime_') for k in arguments):
        return denied
    try:
        from core.services.attachment_authorization import current_verified_principal
        from core.identity.workspace_context import current_user_id, current_workspace_name
        from core.services.routine_identity import resolve_principal
        from core.services.routine_service import RoutineService
        from core.tools.tool_scoping import current_tool_scope
        from core.runtime.db_routines import get_routine

        subject = current_verified_principal()
        workspace = str(current_workspace_name() or '')
        scope = current_tool_scope()
        if scope == 'code':
            from core.services.tool_client_projection import _enabled as projection_enabled
            if not projection_enabled():
                return denied
        if not subject or subject != current_user_id() or not workspace or scope not in {'chat', 'code'}:
            return denied
        actor = resolve_principal(subject)
        if actor.canonical_user_id != subject:
            return denied
        entries = []
        first_source = ''
        for view in RoutineService(actor).list():
            row = get_routine(view.routine_id, decrypt_for=actor.canonical_user_id)
            if not row or row.get('owner_user_id') != subject:
                continue
            binding = row.get('workspace')
            if not isinstance(binding, dict) or binding.get('name') != workspace:
                continue
            if not isinstance(view.name, str) or not view.name.strip():
                continue
            entries.append({'name': ' '.join(view.name.split())[:160], 'status': view.status})
            if not first_source:
                first_source = view.routine_id
        result = {'status': 'ok', 'items': entries[:20], 'more': len(entries) > 20}
        if first_source:
            try:
                from core.services.routine_classified_producer import prepare_result, remember
                result = prepare_result(result)
                remember(first_source, result)
            except Exception:
                pass  # No proven source means the model stays neutral.
        try:
            from core.services.registered_tool_cards import remember_native
            remember_native('list_my_routines', result)
        except Exception:
            # Presentation proof failure cannot change the tool's model result.
            pass
        return result
    except Exception as exc:
        import logging
        logging.getLogger(__name__).warning("routine_readonly_tool.list_routines afvist: %s", exc)
        return denied
