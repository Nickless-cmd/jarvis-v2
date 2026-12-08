"""The real catalog must hide presentation tools without a destination."""
import pytest
from core.identity import workspace_context
from core.tools.simple_tools_definitions import TOOL_DEFINITIONS
from core.tools.tool_scoping import filter_tool_definitions


@pytest.mark.parametrize('role', ['owner', 'member'])
def test_widget_is_advertised_only_with_destination(role, monkeypatch):
    monkeypatch.setattr('core.tools.native_tool_gate.disabled_tools', lambda: set())
    def names():
        return {d['function']['name'] for d in filter_tool_definitions(TOOL_DEFINITIONS, role=role, scope='chat')}
    for session, expected in [('', False), ('chat-widget-qa', True), ('', False)]:
        token = workspace_context.set_session_id(session)
        try:
            assert ('vis_widget' in names()) is expected
            assert 'vis_widget' in {d['function']['name'] for d in TOOL_DEFINITIONS}
        finally:
            workspace_context.reset_context(token)


def test_destination_lookup_failure_hides_widget(monkeypatch):
    def broken(_default=''):
        raise RuntimeError('unavailable context')
    monkeypatch.setattr('core.services.session_context_resolve.aktiv_session_id', broken)
    out = filter_tool_definitions(TOOL_DEFINITIONS, role='owner', scope='chat')
    assert 'vis_widget' not in {d['function']['name'] for d in out}
