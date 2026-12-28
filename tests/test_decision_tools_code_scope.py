"""Interactive owner Code can discover decisions without widening other catalogues."""
from contextlib import contextmanager

import pytest

from core.identity import workspace_context
from core.services import plan_mode, run_autonomy_context
from core.tools import native_tool_gate, tool_scoping
from core.tools.load_more_tools import _tool_load_more_tools
from core.tools.simple_tools import get_tool_definitions

DECISIONS = (
    "decision_create", "decision_update", "decision_list",
    "decision_get", "decision_review", "decision_revoke",
)


@contextmanager
def _code(role, *, autonomous=False, present=False):
    ctx = workspace_context.set_context(workspace_name="fixture", user_id="fixture", role=role)
    scope = tool_scoping.set_tool_scope("code")
    run = run_autonomy_context.set_autonomous(autonomous)
    presence = run_autonomy_context.set_user_present(present)
    try:
        yield
    finally:
        run_autonomy_context.reset_user_present(presence)
        run_autonomy_context.reset_autonomous(run)
        tool_scoping.reset_tool_scope(scope)
        workspace_context.reset_context(ctx)


def _check_discovery(expected):
    catalogue = [d for d in get_tool_definitions() if d["function"]["name"] in DECISIONS]
    assert sorted(d["function"]["name"] for d in catalogue) == sorted(expected)
    loaded = _tool_load_more_tools({"names": list(DECISIONS)})
    if expected:
        assert loaded["status"] == "ok"
        assert sorted(loaded["added"]) == sorted(expected)
        assert sorted(d["function"]["name"] for d in loaded["tool_definitions"]) == sorted(expected)
    else:
        assert loaded["status"] == "error"
        assert not loaded.get("tool_definitions")


def test_interactive_owner_code_can_discover_all_six_registered_decisions():
    with _code("owner"):
        assert tool_scoping.allowed_tool_names(
            role="owner", scope="code", all_names=DECISIONS,
        ) == set(DECISIONS)
        assert tool_scoping.allowed_tool_names(
            role="owner", scope="code", all_names=["decision_create"],
        ) == {"decision_create"}
        _check_discovery(DECISIONS)


@pytest.mark.parametrize("role", ["member", "guest", ""])
def test_other_roles_keep_original_code_catalogue(role):
    with _code(role):
        _check_discovery([])
        # Even an elevated presentation role does not change the bound user.
        if role:
            assert not tool_scoping.allowed_tool_names(
                role="owner", scope="code", all_names=DECISIONS,
            )


@pytest.mark.parametrize("present", [False, True])
def test_autonomous_code_stays_unchanged_even_when_owner_present(present):
    with _code("owner", autonomous=True, present=present):
        _check_discovery([])


@pytest.mark.asyncio
async def test_plan_cannot_load_decisions_from_code():
    with _code("owner"):
        async with plan_mode.stream_context(True):
            result = _tool_load_more_tools({"names": list(DECISIONS)})
            assert result["status"] == "error"
            assert not result.get("tool_definitions")


def test_native_lock_still_hides_create_in_code(monkeypatch):
    monkeypatch.setattr(native_tool_gate, "disabled_tools", lambda: {"decision_create"})
    with _code("owner"):
        _check_discovery(set(DECISIONS) - {"decision_create"})


def test_explicit_role_cannot_substitute_for_bound_owner():
    with _code(""):
        assert not tool_scoping.allowed_tool_names(role="owner", scope="code", all_names=DECISIONS)


def test_decisions_not_added_to_agent_or_wake_catalogue(monkeypatch):
    with _code("owner"):
        with run_autonomy_context.run_identity_scope("wake", "inbox"):
            _check_discovery([])
        monkeypatch.setattr("core.runtime.db_agent_lease.er_i_agent_koersel", lambda: True)
        _check_discovery([])
