"""«Ikke målt» skal kunne stå i long_horizon_goals (14/12-2026).

Før: progress_pct INTEGER NOT NULL + «delta=None = rør ikke» → et mål der
stod på 20 forblev på 20 selv når reporteren ikke kunne måle noget.
"""
from __future__ import annotations

from core.runtime import db_goals as dbg
from core.services import goal_reporter as gr
from core.services import long_horizon_goals as lhg


def _goal(isolated_runtime, pct=20):
    g = dbg.create_goal(title="Reporter-mål")
    dbg.append_goal_update(goal_id=g["goal_id"], note="start", absolute_progress=pct)
    return g["goal_id"]


def test_ikke_maalt_overskriver_den_gamle_procent(isolated_runtime):
    gid = _goal(isolated_runtime, 20)
    assert dbg.get_goal(gid)["progress_measured"] == 1

    row = dbg.append_goal_update(goal_id=gid, note="ingen dækning", progress_delta=None, measured=False)

    assert row["progress_measured"] == 0
    assert row["progress_pct"] != 20


def test_maalt_tal_saetter_maalet_igen(isolated_runtime):
    gid = _goal(isolated_runtime, 20)
    dbg.append_goal_update(goal_id=gid, note="x", measured=False)

    row = dbg.append_goal_update(goal_id=gid, note="y", progress_delta=35)

    assert row["progress_measured"] == 1
    assert row["progress_pct"] == 35  # delta regnes fra 0, ikke fra de gamle 20


def test_ren_note_roerer_ikke_flaget(isolated_runtime):
    gid = _goal(isolated_runtime, 20)
    dbg.append_goal_update(goal_id=gid, note="x", measured=False)
    row = dbg.append_goal_update(goal_id=gid, note="bare en note")
    assert row["progress_measured"] == 0
    row = dbg.append_goal_update(goal_id=gid, note="m", absolute_progress=50)
    row = dbg.append_goal_update(goal_id=gid, note="bare en note")
    assert (row["progress_measured"], row["progress_pct"]) == (1, 50)


def test_heartbeat_viser_ikke_maalt(isolated_runtime):
    gid = _goal(isolated_runtime, 20)
    assert "(20%" in lhg.format_active_goals_for_heartbeat() or "20%" in lhg.format_active_goals_for_heartbeat()
    dbg.append_goal_update(goal_id=gid, note="x", measured=False)
    txt = lhg.format_active_goals_for_heartbeat()
    assert "ikke målt" in txt and "20%" not in txt


def test_reporter_end_to_end_20_til_ikke_maalt_til_tal(isolated_runtime, monkeypatch):
    gid = _goal(isolated_runtime, 20)
    monkeypatch.setattr(gr, "_find_goal", lambda *, title_fragment: dbg.get_goal(gid))

    def metrics(coverage):
        return {"tick_score": 90.0, "coverage_rate": coverage, "coverage_axis": None,
                "adherence": None, "window_days": 7}

    monkeypatch.setattr(gr, "collect_metrics", lambda *, days=7: metrics(None))
    dry = gr.report_goal_metrics(dry_run=True)
    assert (dry["from_progress"], dry["to_progress"]) == (20, None)
    assert dbg.get_goal(gid)["progress_pct"] == 20  # tør-kørsel skriver intet

    res = gr.report_goal_metrics()
    assert res["to_progress"] is None
    g = dbg.get_goal(gid)
    assert g["progress_measured"] == 0 and g["progress_pct"] != 20

    dry2 = gr.report_goal_metrics(dry_run=True)
    assert dry2["from_progress"] is None

    monkeypatch.setattr(gr, "collect_metrics", lambda *, days=7: metrics(0.5))
    res = gr.report_goal_metrics()
    g = dbg.get_goal(gid)
    assert g["progress_measured"] == 1
    assert g["progress_pct"] == res["to_progress"] and res["to_progress"] is not None
