"""Række 65: produktionsvejen mcp_tool -> publish binder instansen til principalen."""
import pytest

from core.services import mcp_apps, mcp_manager
from core.tools import mcp_tool

URI = "ui://vejr/app"


@pytest.fixture(autouse=True)
def _rent():
    mcp_apps.release_app_instances()
    yield
    mcp_apps.release_app_instances()


def test_mcp_tool_publish_binder_instans_til_aktuel_principal(monkeypatch):
    fanget = {}

    def _publish(**kw):
        fanget.update(kw)
        fanget["inst"] = mcp_apps.bind_app_instance(
            principal=kw["principal"], server=kw["server"],
            tool_name=kw["tool_name"], resource=kw["resource"], run_id=kw["run_id"])
        return {}

    monkeypatch.setattr(mcp_manager, "call_with_app",
                        lambda s, t, a: ({"status": "ok"}, {"uri": URI, "result": {}, "html": "<p/>"}))
    monkeypatch.setattr("core.services.tool_client_projection._enabled", lambda: False)
    monkeypatch.setattr("core.identity.workspace_context.current_context_snapshot",
                        lambda: {"user_id": "u1"})
    monkeypatch.setattr(mcp_apps, "publish", _publish)
    mcp_tool.exec_mcp({"action": "call", "server": "vejr", "tool": "forecast",
                       "arguments": {}, "_runtime_run_id": "r1"})
    assert fanget["principal"] == "u1" and fanget["resource"] == URI
    assert mcp_apps.verify_app_instance(fanget["inst"], principal="u1", server="vejr")
    assert not mcp_apps.verify_app_instance(fanget["inst"], principal="u2", server="vejr")
