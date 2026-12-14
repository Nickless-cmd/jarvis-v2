"""Counted pre-dispatch rejections must have one terminal telemetry event."""
import pytest
from core.eventbus.bus import event_bus
from core.services import tool_lifecycle_hooks as hooks
from core.tools import tool_execution_gateway as gateway


@pytest.fixture
def rig(monkeypatch):
    seen, observed = [], []
    monkeypatch.setattr(event_bus, 'publish', lambda kind, payload: seen.append((kind, payload)))
    monkeypatch.setattr('core.tools.tool_call_observation.observe_tool_call', lambda *args: observed.append(args))
    monkeypatch.setattr('core.services.tool_contract_shadow.observe', lambda *args: [])
    monkeypatch.setattr('core.tools.chat_scope_gate.chat_scope_afvisning', lambda *args: None)
    monkeypatch.setattr(gateway, '_genstart_afvisning', lambda *args: None)
    monkeypatch.setattr('core.services.tool_shell_hooks.ensure_loaded', lambda: None)
    hooks.clear_hooks(); hooks.set_enabled(True)
    yield seen, observed
    hooks.clear_hooks(); hooks.set_enabled(False)


@pytest.mark.parametrize('force', [False, True])
def test_blocking_hook_has_terminal_event_without_execution(rig, force):
    class Block:
        def before_tool(self, *args):
            return hooks.HookDecision.block('test gate')
    hooks.register_hook(Block())
    fn = gateway.execute_force_tool_call if force else gateway.execute_tool_call
    result = fn('vis_widget', {'_runtime_tool_use_id': 'qa-call'}, execute=lambda: pytest.fail('must not execute'), internal=False)
    seen, observed = rig
    assert len(observed) == 1
    assert len(seen) == 1
    assert seen[0][0] == 'tool.completed'
    assert seen[0][1]['execution_started'] is False
    assert seen[0][1]['status'] == result['status']


@pytest.mark.parametrize('gate', ['chat', 'restart'])
def test_early_gate_has_terminal_event(rig, monkeypatch, gate):
    reject = lambda *args: {'status': 'error', 'error': 'qa blocked'}
    target = 'core.tools.chat_scope_gate.chat_scope_afvisning' if gate == 'chat' else 'core.tools.tool_execution_gateway._genstart_afvisning'
    monkeypatch.setattr(target, reject)
    gateway.execute_tool_call('vis_widget', {}, execute=lambda: pytest.fail('must not execute'), internal=False)
    assert len(rig[0]) == len(rig[1]) == 1
    assert rig[0][0][1]['execution_started'] is False


@pytest.mark.parametrize('force', [False, True])
def test_executed_path_does_not_duplicate_inner_terminal_event(rig, force):
    def execute():
        event_bus.publish('tool.completed', {'tool': 'vis_widget', 'status': 'ok'})
        return {'status': 'ok'}
    fn = gateway.execute_force_tool_call if force else gateway.execute_tool_call
    fn('vis_widget', {}, execute=execute, internal=False)
    assert len(rig[0]) == len(rig[1]) == 1


def test_telemetry_failure_does_not_bypass_rejection(rig, monkeypatch):
    monkeypatch.setattr(gateway, '_genstart_afvisning', lambda *args: {'status': 'error', 'error': 'blocked'})
    def unavailable(*args):
        raise RuntimeError('event sink unavailable')
    monkeypatch.setattr(event_bus, 'publish', unavailable)
    result = gateway.execute_tool_call('vis_widget', {}, execute=lambda: pytest.fail('must not execute'), internal=False)
    assert result['error'] == 'blocked'
    assert len(rig[1]) == 1


def test_schema_rejection_has_one_event(rig, monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr('core.services.tool_contract_shadow.observe', lambda *args: [SimpleNamespace(haard=True)])
    monkeypatch.setattr('core.services.tool_contract_shadow.haandhaever', lambda: True)
    monkeypatch.setattr('core.tools.tool_schema_contract.afvisning', lambda *args: {'status': 'error', 'error': 'schema'})
    result = gateway.execute_tool_call('vis_widget', {}, execute=lambda: pytest.fail('must not execute'), internal=False)
    assert result['error'] == 'schema'
    assert len(rig[0]) == len(rig[1]) == 1
