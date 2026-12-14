"""SQLite-tests for ``core.runtime.db_goal_pursuit`` mod rigtig isoleret DB."""
from __future__ import annotations

import pytest

from core.runtime import db_goal_pursuit, db_goals


def test_create_attach_og_list_pursuit_step(isolated_runtime):
    goal = db_goals.create_goal(title="Testmål", priority=80)
    step = db_goal_pursuit.create_pursuit_step(
        goal_id=goal["goal_id"],
        step_title="Undersøg flaskehals i heartbeat og log måling",
        rationale="Første skridt",
        baseline_progress_pct=20,
        baseline_update_count=1,
    )
    assert step["step_id"].startswith("pursuit_")
    assert step["status"] == "open"
    assert step["moved_goal"] is False
    assert step["baseline_progress_pct"] == 20
    assert step["baseline_update_count"] == 1

    attached = db_goal_pursuit.attach_initiative(step["step_id"], "init-abc123")
    assert attached is not None
    assert attached["initiative_id"] == "init-abc123"

    open_step = db_goal_pursuit.get_open_pursuit_step(goal["goal_id"])
    assert open_step is not None
    assert open_step["step_id"] == step["step_id"]

    listed = db_goal_pursuit.list_pursuit_steps(goal_id=goal["goal_id"], status="open")
    assert [s["step_id"] for s in listed] == [step["step_id"]]


def test_record_pursuit_evaluation_lukker_aabent_skridt(isolated_runtime):
    goal = db_goals.create_goal(title="Evalueringsmål", priority=90)
    step = db_goal_pursuit.create_pursuit_step(
        goal_id=goal["goal_id"],
        step_title="Kør første afgrænsede skridt",
        baseline_progress_pct=10,
    )
    evaluated = db_goal_pursuit.record_pursuit_evaluation(
        step_id=step["step_id"],
        evaluated_progress_pct=35,
        progress_delta=25,
        initiative_status="acted",
        moved_goal=True,
        outcome="moved",
        evaluation_note="Flyttede målet +25%",
        next_step_hint="Tag næste delkriterium",
    )
    assert evaluated is not None
    assert evaluated["status"] == "evaluated"
    assert evaluated["moved_goal"] is True
    assert evaluated["progress_delta"] == 25
    assert evaluated["evaluated_at"] is not None
    assert db_goal_pursuit.get_open_pursuit_step(goal["goal_id"]) is None


def test_validering_afviser_tomme_eller_ugyldige_vaerdier(isolated_runtime):
    with pytest.raises(ValueError):
        db_goal_pursuit.create_pursuit_step(goal_id="", step_title="x")
    with pytest.raises(ValueError):
        db_goal_pursuit.create_pursuit_step(goal_id="g1", step_title="   ")
    with pytest.raises(ValueError):
        db_goal_pursuit.record_pursuit_evaluation(
            step_id="pursuit_x",
            evaluated_progress_pct=0,
            progress_delta=0,
            initiative_status="",
            moved_goal=False,
            outcome="ugyldig",
            evaluation_note="",
            next_step_hint="",
        )
    assert db_goal_pursuit.attach_initiative("pursuit_findes_ikke", "init-1") is None
    assert db_goal_pursuit.get_pursuit_step("pursuit_findes_ikke") is None


def test_count_progress_updates_taeller_kun_reelle_deltaer(isolated_runtime):
    goal = db_goals.create_goal(title="Delta-tæller")
    gid = goal["goal_id"]
    assert db_goal_pursuit.count_progress_updates(gid) == 0

    db_goals.append_goal_update(goal_id=gid, note="ren note", progress_delta=None, source="test")
    assert db_goal_pursuit.count_progress_updates(gid) == 0

    db_goals.append_goal_update(goal_id=gid, note="målt 0", progress_delta=0, source="test")
    db_goals.append_goal_update(goal_id=gid, note="målt +15", progress_delta=15, source="test")
    assert db_goal_pursuit.count_progress_updates(gid) == 2
