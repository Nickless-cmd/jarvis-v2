"""Tests for MC dashboard-endpoints (scheduled-tasks / run-detail / daily-costs)."""
from __future__ import annotations

from apps.api.jarvis_api.routes import mission_control_dashboard as mcd


def test_scheduled_tasks_shape(isolated_runtime):
    out = mcd.mc_scheduled_tasks(limit=5)
    assert isinstance(out["items"], list)
    assert "pending_count" in out["summary"]


def test_costs_daily_shape(isolated_runtime):
    out = mcd.mc_costs_daily(days=7)
    assert isinstance(out["days"], list)
    assert len(out["days"]) <= 7


def test_run_detail_missing_run_is_safe(isolated_runtime):
    out = mcd.mc_run_detail("does-not-exist")
    assert out["found"] is False
    assert out["run"] is None
    assert out["steps"] == []


def test_event_to_step_picks_summary():
    class _Row(dict):
        def __getitem__(self, k):
            return dict.__getitem__(self, k)

    row = _Row(kind="tool.invoked", created_at="2026-07-01T00:00:00Z",
               payload_json='{"run_id": "r1", "tool": "operator_bash", "reason": "kør ls"}')
    step = mcd._event_to_step(row)
    assert step["tool"] == "operator_bash"
    assert step["summary"] == "kør ls"
    assert step["kind"] == "tool.invoked"


def test_prompt_manifest_shape(isolated_runtime):
    """Ruten er den kalder `visible_prompt_manifest.status()` aldrig havde.

    Uden den skrev lageret til tre tabeller som ingen flade kunne læse — og et
    lager der kun findes i koden er en skjult mekanisme (Bjørn 2/12-2026).
    """
    out = mcd.mc_prompt_manifest(limit=3)
    assert out["ok"] is True
    assert "sektioner" in out and "antal" in out["sektioner"]
    assert isinstance(out["ture"], int)
    assert isinstance(out["runder"], int)
    assert isinstance(out["seneste"], list)
    assert len(out["seneste"]) <= 3


def test_prompt_manifest_ukendt_run_er_ikke_en_tom_prompt(isolated_runtime):
    """Et ukendt run må ikke se ud som en prompt uden indhold.

    Samme fejlklasse som `/runs/{id}/prompt` blev skrevet for at undgå: en tom
    liste kan betyde «prompten var tom» ELLER «vi kender ikke run'et». Her
    svarer `rekonstruerbar: False`, så de to kan skelnes.
    """
    out = mcd.mc_prompt_manifest(limit=3, run_id="findes-ikke")
    assert out["ok"] is True
    assert out["run"]["tur"] is None
    assert out["run"]["rekonstruerbar"] is False
    assert out["run"]["runder"] == []
