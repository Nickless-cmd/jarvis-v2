"""Audit the exact outbound tool payload, including any live session constraints."""
import json
from types import SimpleNamespace

import pytest

from core.services import session_tool_pin as pin, tool_router as router
from core.services.run_autonomy_context import run_identity_scope
from core.services.turens_vaerktoejer import vaerktoejer_for_turen
from core.services.visible_runs_sections.first_pass_action import action_context
from core.tools.simple_tools import get_tool_definitions


@pytest.fixture
def scenario(monkeypatch, isolated_runtime):
    from core.runtime import settings
    from core.services import tool_embeddings

    catalog = get_tool_definitions(role="owner", scope="code")
    calls, decisions = [], []
    assert settings.load_settings().visible_tools_unified
    names = [(d.get("function") or d)["name"] for d in catalog]
    monkeypatch.setattr(router, "_always_core_set", lambda n: names[:5])
    monkeypatch.setattr(tool_embeddings, "top_k_similar",
                        lambda *a, **k: calls.append(1) or [("bash", .82)])
    real = router._persist

    def audit(sel, *args):
        decisions.append(sel)
        real(sel, *args)

    monkeypatch.setattr(router, "_persist", audit)
    monkeypatch.delenv("JARVIS_DESK_PIN_FAST_PATH", raising=False)
    run = SimpleNamespace(provider="deepseek", run_id="visible-test", session_id="s",
                          surface="desk", origin="interactive", autonomous=False)

    def send(*, lane="visible", recovery=False, sid="s"):
        with run_identity_scope(run.run_id), action_context(run, recovery=recovery):
            return vaerktoejer_for_turen(catalog, user_message="Find vejledningen", session_id=sid, lane=lane)
    old = send()
    assert len(calls) == 1 and pin.get_pinned("s") and old
    return send, old, calls, decisions, run


@pytest.mark.parametrize("recovery", [False, True])
def test_valid_pin_same_full_definitions_without_new_ranking(scenario, recovery, monkeypatch):
    send, old, calls, decisions, _ = scenario
    with monkeypatch.context() as m:
        m.setenv("JARVIS_DESK_PIN_FAST_PATH", "0")
        normal = send(recovery=recovery)
    assert normal == old and len(calls) == 2
    new = send(recovery=recovery)
    assert json.dumps(new) == json.dumps(normal)
    assert len(calls) == 2
    names = [(d.get("function") or d)["name"] for d in new]
    assert decisions[-1].selected_names == names
    assert decisions[-1].fallback_reason == "session-pin"
    assert decisions[-1].confidence is None and not decisions[-1].fallback_used
    with router.connect() as db:
        row = db.execute("SELECT selected_names_json, confidence, fallback_reason "
                         "FROM tool_router_decisions ORDER BY id DESC LIMIT 1").fetchone()
    assert json.loads(row[0]) == names and row[1] is None and row[2] == "session-pin"


@pytest.mark.parametrize("change", ["compact", "lost", "missing", "foreign", "disabled",
                                    "autonomous", "other", "empty", "wrong-run"])
def test_unproven_pins_still_use_live_selection(scenario, monkeypatch, change):
    send, _, calls, decisions, run = scenario
    kwargs = {}
    if change == "compact":
        epoch = pin._compact_epoch("s")
        monkeypatch.setattr(pin, "_compact_epoch", lambda _: epoch + 1)
    if change == "lost":
        pin.extend("s", ["revoked"])
    if change == "missing":
        from core.services import turens_vaerktoejer as builder
        available = [(d.get("function") or d)["name"] for d in get_tool_definitions(role="owner", scope="code")]
        extra = next(n for n in available if n not in pin.get_pinned("s"))
        monkeypatch.setattr(builder, "_session_extras", lambda scope: {extra})
    if change == "foreign":
        pin.pin("x", pin.get_pinned("s"))
        kwargs["sid"] = "x"
    if change == "disabled":
        monkeypatch.setattr(pin, "pin_enabled", lambda: False)
    if change == "autonomous":
        kwargs["lane"] = "autonomous"
    if change == "other":
        run.surface = "telegram"
    if change == "empty":
        pin.clear("s")
    if change == "wrong-run":
        monkeypatch.setattr("core.services.run_autonomy_context.current_run_id", lambda: "other")
    out = send(**kwargs)
    assert len(calls) == 2 and decisions[-1].fallback_reason != "session-pin"
    assert out and "revoked" not in [(d.get("function") or d)["name"] for d in out]
