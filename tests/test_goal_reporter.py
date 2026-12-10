"""Tests for goal_reporter — de tre målinger føres tilbage til målet.

Kernen i testen er den beslutning der er let at tage fejl af: at det svageste
led bestemmer progress, ikke gennemsnittet.
"""
from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest

from core.services import goal_reporter as gr


def test_criterion_fulfilment_caps_at_one_and_handles_none():
    assert gr._criterion_fulfilment(75, 75) == 1.0
    assert gr._criterion_fulfilment(150, 75) == 1.0  # i mål er i mål
    assert gr._criterion_fulfilment(37.5, 75) == 0.5
    assert gr._criterion_fulfilment(None, 75) is None
    assert gr._criterion_fulfilment("skrald", 75) is None


def test_progress_is_governed_by_the_weakest_criterion():
    # tick i mål (93 ≥ 75), dækning langt fra (36% < 80%) → 36/80 = 45%
    p = gr.compute_progress(tick_score=93.2, coverage_rate=0.36)
    assert p["progress_pct"] == 45
    assert p["weakest"] == "dækning"


def test_progress_is_100_only_when_both_criteria_are_met():
    p = gr.compute_progress(tick_score=93.2, coverage_rate=0.85)
    assert p["progress_pct"] == 100


def test_progress_is_none_without_measurements():
    p = gr.compute_progress(tick_score=None, coverage_rate=None)
    assert p["progress_pct"] is None
    assert p["weakest"] is None


def test_missing_coverage_gives_no_score():
    p = gr.compute_progress(tick_score=90.0, coverage_rate=None)
    assert p["progress_pct"] is None  # tick alene må ikke bære målet


def test_report_writes_update_to_the_goal(monkeypatch):
    written: dict = {}
    monkeypatch.setattr(
        gr,
        "collect_metrics",
        lambda *, days=7: {
            "tick_score": 90.0,
            "coverage_rate": 0.5,
            "adherence": 3.8,
            "window_days": days,
        },
    )
    monkeypatch.setattr(
        gr, "_find_goal", lambda *, title_fragment: {"goal_id": "goal_x", "progress_pct": 0}
    )

    import core.runtime.db_goals as dbg

    def fake_append(**kw):
        written.update(kw)
        return {"progress_pct": 62}

    monkeypatch.setattr(dbg, "append_goal_update", fake_append)

    res = gr.report_goal_metrics()

    assert res["status"] == "ok"
    assert written["goal_id"] == "goal_x"
    assert written["source"] == "goal_reporter"
    assert written["progress_delta"] == 62
    assert res["to_progress"] == 62
    assert "decision-adherence: 3.8%" in res["note"]


def test_dry_run_does_not_write(monkeypatch):
    monkeypatch.setattr(
        gr,
        "collect_metrics",
        lambda *, days=7: {"tick_score": 90.0, "coverage_rate": 0.5, "adherence": None,
                           "window_days": days},
    )
    monkeypatch.setattr(
        gr, "_find_goal", lambda *, title_fragment: {"goal_id": "goal_x", "progress_pct": 10}
    )

    import core.runtime.db_goals as dbg

    def explode(**kw):  # pragma: no cover — må ikke kaldes
        raise AssertionError("dry_run skrev til målet")

    monkeypatch.setattr(dbg, "append_goal_update", explode)

    res = gr.report_goal_metrics(dry_run=True)
    assert res["dry_run"] is True
    assert res["to_progress"] == 62


def test_missing_goal_is_reported_not_silent(monkeypatch):
    monkeypatch.setattr(
        gr,
        "collect_metrics",
        lambda *, days=7: {"tick_score": 90.0, "coverage_rate": 0.5, "adherence": None,
                           "window_days": days},
    )
    monkeypatch.setattr(gr, "_find_goal", lambda *, title_fragment: None)

    res = gr.report_goal_metrics()
    assert res["status"] == "error"
    assert "matcher" in res["error"]


@pytest.mark.parametrize(
    "verified_after_minutes, expected_progress, expected_status",
    [
        (None, 0, "active"),  # hurtig reaktion, nul dækning
        (30, 100, "completed"),  # langsom reaktion, fuld dækning
    ],
)
def test_goal_is_judged_on_coverage_not_reaction_time(
    isolated_runtime, monkeypatch, verified_after_minutes, expected_progress, expected_status
):
    """Hele ledningen: ægte telemetri, ægte events-tabel, ægte mål-lager.

    I første tilfælde reageres der inden 10 s med en ren læsning (heed-rate
    100%), men intet bliver verificeret.
    """
    from core.runtime import db_goals
    from core.runtime.db import connect
    from core.services import agent_self_evaluation as ase
    from core.services import verification_gate_telemetry as vgt
    from core.services.verification_gate import _VERIFY_TOOLS

    state: dict = {}
    monkeypatch.setattr(vgt, "load_json", lambda key, default: state.get(key, default))
    monkeypatch.setattr(vgt, "save_json", lambda key, value: state.__setitem__(key, value))
    monkeypatch.setattr(ase, "tick_quality_summary", lambda *, days=7: {"avg_score": 95.0})
    monkeypatch.setattr(ase, "decision_adherence_summary", lambda: {"score": None})

    warned_at = datetime.now(UTC) - timedelta(hours=2)
    # Producenten sætter altid `targets` (verification_gate_telemetry:143). Uden
    # dem er advarslen ikke målbar, og heed-raten bliver None frem for 0/1.
    state[vgt._TELEMETRY_KEY] = {
        "surfaces": [
            {"at": warned_at.isoformat(), "kind": "unverified", "targets": ["read_file"]}
        ],
        "reactions": [],
    }
    if verified_after_minutes is None:
        vgt.record_verify_event(
            tool="read_file",
            status="ok",
            at=warned_at + timedelta(seconds=10),
            verify_kind="light",
        )
    # events-tabellen oprettes af den isolerede runtime
    with connect() as conn:
        if verified_after_minutes is not None:
            conn.execute(
                "INSERT INTO events (kind, payload_json, created_at) VALUES (?, ?, ?)",
                (
                    "tool.completed",
                    json.dumps({"tool": sorted(_VERIFY_TOOLS)[0], "status": "ok"}),
                    (warned_at + timedelta(minutes=verified_after_minutes)).isoformat(),
                ),
            )

    goal = db_goals.create_goal(title="Bevis pålidelighed")

    res = gr.report_goal_metrics()

    assert res["status"] == "ok"
    assert res["metrics"]["coverage_error"] is None
    # `record_verify_event(verify_kind="light")` sætter `reacted_at`, ikke
    # `heeded_by` (målt). En hurtig reaktion er derfor ikke heed — og målet må
    # ikke belønnes for latens. Det er testens pointe, ikke en undtagelse.
    assert res["metrics"]["heed_rate"] == 0.0
    assert res["to_progress"] == expected_progress
    after = db_goals.get_goal(goal["goal_id"])
    assert after["progress_pct"] == expected_progress
    assert after["status"] == expected_status
