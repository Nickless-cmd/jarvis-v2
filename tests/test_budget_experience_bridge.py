"""Fase 6: bro budget-awareness → selvvurdering (prædiktion) og erfaring (lesson)."""
from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from core.runtime import db_lessons as L
from core.services import budget_experience_bridge as bridge
from core.services import central_budget_awareness_surface as surface_mod
from core.services import execution_budget_projection as proj
from core.services import self_model_predictive as smp


@pytest.fixture()
def env(tmp_path, monkeypatch):
    db = tmp_path / "budget.db"
    conn = sqlite3.connect(str(db))
    conn.execute(
        "CREATE TABLE visible_prompt_rounds (run_id TEXT, round_num INTEGER, provider TEXT, "
        "model TEXT, prompt_chars INTEGER, section_count INTEGER, created_at TEXT, "
        "PRIMARY KEY (run_id, round_num))"
    )
    conn.execute(
        "CREATE TABLE execution_budget_runs (run_id TEXT PRIMARY KEY, parent_run_id TEXT, "
        "shared_budget_id TEXT, reserved INTEGER, dispatched INTEGER, settled INTEGER, "
        "haard_loft INTEGER, adaptiv_loft INTEGER, shared_loft INTEGER, max_seconds REAL, aabnet_at TEXT)"
    )
    conn.commit()

    def _conn():
        c = sqlite3.connect(str(db))
        c.execute("PRAGMA busy_timeout = 5000")
        return c

    monkeypatch.setattr(surface_mod, "_conn", _conn)
    lessons_db = tmp_path / "lessons.sqlite"

    def _lconn():
        c = sqlite3.connect(lessons_db)
        c.row_factory = sqlite3.Row
        return c

    monkeypatch.setattr(L, "connect", _lconn)
    store: dict = {}
    monkeypatch.setattr(smp, "_load_predictions", lambda: list(store.get("p", [])))
    monkeypatch.setattr(smp, "_save_predictions", lambda preds: store.__setitem__("p", list(preds)))
    flag = {"on": False}
    monkeypatch.setattr(proj, "awareness_enabled", lambda: flag["on"])
    return {"conn": conn, "flag": flag, "store": store}


def _fyld_runs(conn, n=12, runder=3, hours_ago=1):
    ts = (datetime.now(UTC) - timedelta(hours=hours_ago)).isoformat()
    for i in range(n):
        for r in range(runder):
            conn.execute("INSERT INTO visible_prompt_rounds VALUES (?, ?, 'p', 'm', 1, 1, ?)", (f"r{i}", r, ts))
    conn.commit()


def _udtoem(conn):
    conn.execute("INSERT INTO execution_budget_runs VALUES ('x', NULL, NULL, 5, 5, 5, 5, 0, 0, 0, 'now')")
    conn.commit()


def test_flag_off_skriver_intet(env):
    _fyld_runs(env["conn"])
    _udtoem(env["conn"])
    assert bridge.run_bridge() == {"status": "off"}
    assert env["store"] == {}
    assert L.list_lessons(status=None) == []


def test_flag_on_registrerer_praediktion_og_lesson(env):
    env["flag"]["on"] = True
    _fyld_runs(env["conn"])
    _udtoem(env["conn"])
    out = bridge.run_bridge()
    assert out["prediction"] == "recorded" and out["lesson"] == "written"
    preds = env["store"]["p"]
    assert len(preds) == 1 and preds[0]["metric"] == bridge.METRIC
    assert preds[0]["baseline"] == 3.0 and preds[0]["predicted_above"] is True
    rows = L.list_lessons(status=None, source=bridge.LESSON_SOURCE)
    assert len(rows) == 1 and rows[0]["evidence_count"] == 1


def test_ingen_lesson_uden_depletion_og_dedup_af_gentagne_skriv(env):
    env["flag"]["on"] = True
    _fyld_runs(env["conn"])
    assert bridge.run_bridge()["lesson"] == "no_depletion"
    _udtoem(env["conn"])
    assert bridge.run_bridge()["lesson"] == "written"
    out = bridge.run_bridge()
    assert out["lesson"] == "deduped" and out["prediction"] == "debounced"
    rows = L.list_lessons(status=None, source=bridge.LESSON_SOURCE)
    assert len(rows) == 1 and rows[0]["evidence_count"] == 1
    assert len(env["store"]["p"]) == 1


def test_for_faa_runs_giver_ingen_praediktion(env):
    env["flag"]["on"] = True
    _fyld_runs(env["conn"], n=3)
    assert bridge.run_bridge()["prediction"] == "insufficient"


def test_score_predictions_bruger_budget_vindue_og_brier(env):
    env["flag"]["on"] = True
    _fyld_runs(env["conn"], n=12, runder=3, hours_ago=1)
    bridge.run_bridge()
    rec = env["store"]["p"][0]
    made = datetime.now(UTC) - timedelta(hours=200)
    rec["made_at"] = made.isoformat()
    rec["window_start"] = rec["made_at"]
    rec["window_end"] = (made + timedelta(hours=168)).isoformat()
    # observationer i det adskilte vindue: 5 runder pr. run (> tærskel 3.0)
    ts = (made + timedelta(hours=10)).isoformat()
    for i in range(12):
        for r in range(5):
            env["conn"].execute("INSERT INTO visible_prompt_rounds VALUES (?, ?, 'p', 'm', 1, 1, ?)", (f"w{i}", r, ts))
    env["conn"].commit()
    smp.score_predictions()
    done = env["store"]["p"][0]
    assert done["scored"] is True and done["actual"] == 5.0
    assert done["hit"] is False  # forudsagde ikke-over (ingen depletion)
    assert 0.0 <= done["brier"] <= 1.0


def test_producer_er_wiret_uden_ny_daemon():
    from core.services import internal_cadence_central_wiring as wiring
    import inspect
    assert "register_budget_experience_producer" in inspect.getsource(wiring)
