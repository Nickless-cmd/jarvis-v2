"""Production operational capability and shared stable rules, without providers."""
from pathlib import Path
import ast
import pytest
from core.services.inbox_operational_rules import operational_rules


@pytest.mark.parametrize('scope', ['chat', 'code'])
def test_owner_rules_explain_native_operations_and_explicit_targets(scope):
    text = operational_rules(role='owner', scope=scope)
    for value in ('inbox', 'inbox_ack', 'inbox_done', 'inbox_drop', 'schedule_recurring',
                  'routine_change', 'schedule_self_wakeup', 'cancel_self_wakeup',
                  'schedule_task', 'cancel_task', 'new_dedicated_session', 'notify_only',
                  'booking_key', 'data, ikke mandat'):
        assert value in text
    assert text == operational_rules(role='owner', scope=scope)


def test_member_and_system_rules_never_advertise_owner_scheduler_or_agent_ack():
    for scope in ('chat', 'code'):
        text = operational_rules(role='member', scope=scope)
        from core.services.permission_engine import allowed_tools
        assert bool(text) == ('inbox' in allowed_tools(role='member', mode=scope))
        for name in ('schedule_recurring', 'routine_change', 'schedule_self_wakeup', 'inbox_ack'):
            assert name not in text
    for role, scope in [('owner', 'system'), ('owner', ''), ('guest', 'chat'), ('', 'code')]:
        assert operational_rules(role=role, scope=scope) == ''


def test_live_and_warmer_share_existing_visible_rule_owner():
    source = ast.parse(Path('core/services/prompt_contract.py').read_text())
    calls = [node for node in ast.walk(source) if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Name) and node.func.id == '_visible_chat_rules_instruction']
    assert len(calls) == 2  # existing live assembly and stable-prefix warmer


@pytest.mark.parametrize('scope', ['chat', 'code'])
def test_registered_owner_operations_materialize_without_pilot_catalog_gate(isolated_runtime, monkeypatch, scope):
    from core.tools import tool_scoping as sc, routine_readonly_tool, simple_tools
    from core.tools.tool_definition_listing import get_tool_definitions
    monkeypatch.setattr(sc, '_owner_has_live_phone', lambda: False)
    monkeypatch.setattr(sc, '_adb_er_opsat', lambda: False)
    monkeypatch.setattr(sc, '_forbundne_connector_vaerktoejer', lambda: set())
    monkeypatch.setattr(routine_readonly_tool, 'enabled', lambda: False)
    required = {'schedule_recurring', 'routine_change', 'schedule_self_wakeup',
                'cancel_self_wakeup', 'schedule_task', 'cancel_task',
                'inbox', 'inbox_ack', 'inbox_done', 'inbox_drop'}
    defs = get_tool_definitions(role='owner', scope=scope)
    names = {d['function']['name'] for d in defs}
    assert required <= names
    assert all(callable(simple_tools._TOOL_HANDLERS.get(n)) for n in required)
    member = {d['function']['name'] for d in get_tool_definitions(role='member', scope=scope)}
    assert not {'schedule_recurring', 'routine_change', 'schedule_self_wakeup'} & member
    if scope == 'chat':
        assert not {'bash', 'write_file', 'Task', 'dispatch_agent'} & names


def test_actual_catalog_rejects_missing_native_handler(isolated_runtime, monkeypatch):
    from core.tools import simple_tools, tool_scoping as sc
    from core.tools.tool_definition_listing import get_tool_definitions
    from core.tools.operational_core_tools import MissingRequiredToolDefinitionError
    monkeypatch.setattr(sc, '_owner_has_live_phone', lambda: False)
    monkeypatch.setattr(sc, '_adb_er_opsat', lambda: False)
    monkeypatch.setattr(sc, '_forbundne_connector_vaerktoejer', lambda: set())
    monkeypatch.delitem(simple_tools._TOOL_HANDLERS, 'inbox_ack')
    with pytest.raises(MissingRequiredToolDefinitionError) as error:
        get_tool_definitions(role='owner', scope='code')
    assert error.value.unregistered_tools == ('inbox_ack',)


@pytest.mark.parametrize('scope', ['chat', 'code'])
def test_unknown_role_never_inherits_owner_operational_catalog(scope):
    from core.tools.tool_definition_listing import get_tool_definitions
    names = {d['function']['name'] for d in get_tool_definitions(role='', scope=scope)}
    assert not names & {'routine_change', 'schedule_recurring', 'schedule_self_wakeup',
                        'cancel_self_wakeup', 'schedule_task', 'cancel_task'}
