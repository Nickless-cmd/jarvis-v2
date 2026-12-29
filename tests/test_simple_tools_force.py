"""Contract at the boundary between the old registry and force dispatch."""
from core.tools import simple_tools as registry
from core.tools import simple_tools_force, tool_execution_gateway


def test_force_uses_same_registry_and_skips_dispatch_for_unregistered_tool(monkeypatch):
    assert registry._execute_tool_force_impl is simple_tools_force._execute_tool_force_impl
    assert registry._BLOCKING_GATE_ACTIONS is simple_tools_force._BLOCKING_GATE_ACTIONS
    monkeypatch.setattr(registry, "_record_tool_outcome_memory", lambda *args, **kwargs: None)
    monkeypatch.setattr(tool_execution_gateway, "_publish_undispatched", lambda *args, **kwargs: None)
    with tool_execution_gateway.track_dispatch() as dispatched:
        result = registry._execute_tool_force_impl("unregistered_fixture_tool", {})
    assert result["status"] == "error"
    assert dispatched == []
