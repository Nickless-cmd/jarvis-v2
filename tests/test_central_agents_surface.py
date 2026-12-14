"""Roster-wiring for build_agents_surface (/central/agents live route).

build_agents_surface() (served by routes/central.py::central_agents — registered
before the shadowed central_absorb_routes.get_agents) must now expose the full
model roster from core.services.agents so the CLI can consume it, WITHOUT dropping
any pre-existing key. Roster sourcing is self-safe: a failure → roster == [].
"""
from __future__ import annotations

import core.services.agents as agents_mod
from core.services.central_agents_surface import build_agents_surface

_ROSTER = [
    {"model_key": "prov/mA", "provider": "prov", "model": "mA", "status": "active",
     "last_run_at": "2026-07-16T00:00:00+00:00", "tokens_in": 10, "tokens_out": 5,
     "cost_usd": 0.0, "current_activity": "agent: ok", "tool_calls": 1, "role": "agent"},
    {"model_key": "prov/mB", "provider": "prov", "model": "mB", "status": "inactive",
     "last_run_at": "", "tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0,
     "current_activity": "", "tool_calls": 0, "role": ""},
]

# Keys build_agents_surface exposed BEFORE roster was added — all must survive.
_PREEXISTING_KEYS = {
    "windows", "lane_breakdown", "breakdown_window", "dispatches", "recent",
    "note", "generated_at",
}


def test_roster_present_and_backward_compatible(monkeypatch):
    monkeypatch.setattr(
        agents_mod, "agents_summary",
        lambda *a, **k: {"roster": _ROSTER}, raising=True,
    )
    body = build_agents_surface(window="today")

    # New key: the roster is exposed verbatim.
    assert isinstance(body.get("roster"), list)
    assert body["roster"] == _ROSTER

    # Backward compatible: every pre-existing key still present.
    for key in _PREEXISTING_KEYS:
        assert key in body, f"pre-existing key {key!r} was dropped"


def test_roster_self_safe_on_error(monkeypatch):
    def _boom(*a, **k):
        raise RuntimeError("roster source down")
    monkeypatch.setattr(agents_mod, "agents_summary", _boom, raising=True)

    body = build_agents_surface(window="today")
    # A roster failure must never break the surface — roster falls back to [].
    assert body.get("roster") == []
    for key in _PREEXISTING_KEYS:
        assert key in body


def test_runtime_agents_exposed_alongside_roster(isolated_runtime, monkeypatch):
    """Regression for Mission Control /central/agents: eksponér både `roster`
    (model-pool til CLI) og `agents` + `count` (subagenter fra agent_registry)."""
    from core.runtime.db import connect
    from core.runtime.db_agent_runtime import _ensure_agent_runtime_tables

    monkeypatch.setattr(
        agents_mod, "agents_summary",
        lambda *a, **k: {"roster": _ROSTER}, raising=True,
    )
    with connect() as conn:
        _ensure_agent_runtime_tables(conn)
        conn.execute(
            """INSERT INTO agent_registry
               (agent_id, parent_agent_id, owner_agent_id, kind, role, goal, status,
                lane, provider, model, tokens_burned, created_at, updated_at)
               VALUES (?, 'jarvis', 'jarvis', 'subagent', 'researcher', 'Tjek data',
                       'completed', 'agent', 'openai', 'gpt-5', 500,
                       '2026-12-06T00:00:00Z', '2026-12-06T00:10:00Z')""",
            ("agent-done",),
        )
        conn.execute(
            """INSERT INTO agent_registry
               (agent_id, parent_agent_id, owner_agent_id, kind, role, goal, status,
                lane, provider, model, tokens_burned, created_at, updated_at)
               VALUES (?, 'jarvis', 'jarvis', 'subagent', 'executor', 'Ret fejl',
                       'active', 'agent', 'openai', 'gpt-5', 120,
                       '2026-12-06T00:01:00Z', '2026-12-06T00:05:00Z')""",
            ("agent-live",),
        )
        conn.commit()

    body = build_agents_surface(window="today", limit=50)
    assert body["roster"] == _ROSTER
    assert body["count"] == 2
    assert [a["agent_id"] for a in body["agents"]] == ["agent-live", "agent-done"]
    assert body["agents"][0]["role"] == "executor"
    assert body["agents"][0]["status"] == "active"
    assert body["agents"][0]["tokens_burned"] == 120
    assert "degraded" not in body


def test_agents_surface_marks_degraded_on_db_error(monkeypatch):
    import core.services.central_agents_surface as cas

    def _boom(*a, **k):
        raise RuntimeError("db nede")

    monkeypatch.setattr(cas, "connect", _boom)
    monkeypatch.setattr(
        agents_mod, "agents_summary",
        lambda *a, **k: {"roster": _ROSTER}, raising=True,
    )
    body = build_agents_surface(window="today")
    assert body["agents"] == []
    assert body["count"] == 0
    assert body["degraded"] is True
    assert body["error_type"] == "RuntimeError"
