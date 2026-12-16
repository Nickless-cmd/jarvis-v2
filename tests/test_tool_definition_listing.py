"""Tool definition listing filters by role, scope and rollout gate."""
from core.tools import tool_definition_listing as tdl


def test_returns_list_for_explicit_role_and_scope(monkeypatch):
    monkeypatch.setattr("core.tools.approval_rollout_gate.may_advertise", lambda name: (True, "ok"))
    out = tdl.get_tool_definitions(role="member", scope="chat")
    assert isinstance(out, list)
    assert all("function" in d for d in out)


def test_rollout_gate_removes_unadvertised_tools(monkeypatch):
    monkeypatch.setattr("core.tools.approval_rollout_gate.may_advertise", lambda name: (False, "ny"))
    assert tdl.get_tool_definitions(role="owner", scope="chat") == []


def test_gate_failure_fails_open(monkeypatch):
    def boom(name):
        raise RuntimeError("nede")

    monkeypatch.setattr("core.tools.approval_rollout_gate.may_advertise", boom)
    assert isinstance(tdl.get_tool_definitions(role="owner", scope="chat"), list)
