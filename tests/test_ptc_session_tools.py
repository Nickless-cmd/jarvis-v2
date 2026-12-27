"""Regression: an autonomous run reduced a shared code pin to 22 names."""
from types import SimpleNamespace

import pytest

from core.services import run_autonomy_context as autonomy
from core.services import session_tool_pin as pins
from core.services.turens_vaerktoejer import vaerktoejer_for_session, vaerktoejer_for_turen
from core.services.visible_agentic_toolbox import build_agentic_toolbox
from core.services.hentede_vaerktoejer import udvid_laasen


@pytest.fixture
def isolated_pins(monkeypatch):
    state = {}
    monkeypatch.setattr(pins, "_state_get", lambda sid: state.get(sid, {}))
    monkeypatch.setattr(pins, "_state_set", lambda sid, v: state.__setitem__(sid, v))
    monkeypatch.setattr(pins, "_compact_epoch", lambda sid: 1)
    monkeypatch.setattr("core.services.tool_router.select_tools", lambda **kw:
                        SimpleNamespace(fallback_used=False, selected_names=["read_file", "run_code"]))


@pytest.fixture
def shared(monkeypatch, isolated_pins):
    monkeypatch.setattr(pins, "pin_enabled", lambda: True)
    monkeypatch.setattr("core.runtime.settings.load_settings",
                        lambda: SimpleNamespace(visible_tools_unified=True, visible_tools_frozen=False))
    return "ptc-shared"


def catalog(*names):
    return [{"type": "function", "function": {"name": n, "description": n,
             "parameters": {"type": "object", "properties": {}}}} for n in names]


def names(tools):
    return {t["function"]["name"] for t in tools}


@pytest.mark.parametrize("old", [[], ["read_file", "run_code", "extra_read"]])
@pytest.mark.parametrize("first_pass", [True, False])
def test_autonomous_subset_never_replaces_visible_pin(shared, old, first_pass):
    if old:
        pins.pin(shared, old)
    token = autonomy.set_autonomous(first_pass)
    try:
        tools = vaerktoejer_for_turen(catalog("read_file"), user_message="", session_id=shared,
                                      lane="visible" if first_pass else "autonomous")
        assert "read_file" in names(tools)
        assert not names(tools) & {"run_code", "extra_read"}
        assert pins.get_pinned(shared) == sorted(old)
    finally:
        autonomy.reset_autonomous(token)


def test_autonomous_load_more_does_not_change_shared_pin(shared):
    pins.pin(shared, ["read_file"])
    token = autonomy.set_autonomous(True)
    try:
        assert not udvid_laasen(shared, ["extra_read"])
        assert pins.get_pinned(shared) == ["read_file"]
    finally:
        autonomy.reset_autonomous(token)


@pytest.mark.parametrize("scope", ["chat", "code"])
def test_existing_pin_recovers_ptc_only_with_authorized_schema(shared, scope):
    pins.pin(shared, ["read_file"])
    run = SimpleNamespace(session_id=shared, autonomous=False)
    for allowed in (True, False):
        definitions = catalog("read_file", "run_code") if allowed else catalog("read_file")
        warm = vaerktoejer_for_session(definitions, session_id=shared)
        first = vaerktoejer_for_turen(definitions, session_id=shared, user_message="")
        follow = build_agentic_toolbox(run, tool_scope=scope, get_definitions=lambda **kw: definitions)
        assert warm == first == follow
        assert ("run_code" in names(first)) is allowed


@pytest.mark.parametrize("scope", ["chat", "code"])
def test_real_owner_catalog_recovers_after_restricted_turn(isolated_pins, scope):
    from core.tools.simple_tools import get_tool_definitions

    sid = "ptc-owner"
    pins.pin(sid, ["read_file", "search", "find_files"])
    owner = get_tool_definitions(role="owner", scope=scope)
    assert "run_code" in names(owner)
    first = vaerktoejer_for_turen(owner, session_id=sid, user_message="")
    assert "run_code" in names(first)
    token = autonomy.set_autonomous(True)
    try:
        restricted = get_tool_definitions(role="owner", scope=scope)
        subset = vaerktoejer_for_turen(restricted, session_id=sid, user_message="")
        assert "run_code" not in names(subset)
    finally:
        autonomy.reset_autonomous(token)
    follow = build_agentic_toolbox(SimpleNamespace(session_id=sid), tool_scope=scope,
                                   get_definitions=lambda **kw: get_tool_definitions(role="owner", **kw))
    assert vaerktoejer_for_session(owner, session_id=sid) == first == follow
