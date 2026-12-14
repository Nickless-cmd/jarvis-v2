"""Inner early returns must leave the same terminal trace as outer gates."""
from types import SimpleNamespace
import pytest
from core.tools import simple_tools as st
from core.eventbus.bus import event_bus


@pytest.mark.parametrize('case', ['unknown', 'force_unknown', 'trust', 'role', 'emotional'])
def test_inner_rejections_publish_once_without_invoking_handler(monkeypatch, case):
    seen = []
    monkeypatch.setattr(event_bus, 'publish', lambda kind, payload: seen.append((kind, payload)))
    monkeypatch.setattr(st, '_record_tool_outcome_memory', lambda *a, **k: None)
    monkeypatch.setattr(st, 'er_internt_kald', lambda: False)
    monkeypatch.setattr('core.identity.workspace_context.effective_role', lambda: 'member' if case == 'role' else 'owner')
    monkeypatch.setattr('core.tools.tool_scoping.current_tool_scope', lambda: 'code')
    monkeypatch.setattr('core.services.gate_execution.check_workspace_trust', lambda name: SimpleNamespace(classification='untrusted', reason='qa trust'))
    monkeypatch.setattr('core.services.emotional_controls.apply_emotional_controls', lambda **kw: ('verify_first', 'qa gate'))
    name = 'qa_missing_tool' if 'unknown' in case else 'bash'
    monkeypatch.setitem(st._TOOL_HANDLERS, 'bash', lambda args: pytest.fail('must not execute'))
    monkeypatch.setitem(st._FORCE_HANDLERS, 'bash', lambda args: pytest.fail('must not execute'))
    fn = st._execute_tool_force_impl if case in ('force_unknown', 'emotional') else st._execute_tool_impl
    result = fn(name, {'_runtime_tool_use_id': 'qa-inner-rejection'})
    assert result['status'] in ('error', 'gated')
    completed = [payload for kind, payload in seen if kind == 'tool.completed']
    assert len(completed) == 1
    assert completed[0]['execution_started'] is False
    assert completed[0]['status'] == result['status']
    assert not any(kind == 'tool.invoked' for kind, _ in seen)


def test_internal_unknown_tool_remains_quiet(monkeypatch):
    seen = []
    monkeypatch.setattr(event_bus, 'publish', lambda *args: seen.append(args))
    monkeypatch.setattr(st, 'er_internt_kald', lambda: True)
    st._execute_tool_impl('qa_missing_tool', {})
    assert seen == []
