"""Fase 4: Centralen-fladen for budget-awareness — de ni målepunkter.

Fladen skal være read-only, self-safe og læsbar gennem
``nexus_central_gateway.read()`` uden at ``_reduce`` taber felter.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from core.services import central_budget_awareness_surface as surface_mod
from core.services import nexus_central_gateway as gateway


def _mandat(*caps: str) -> dict:
    return {"principal_id": "external:test", "capabilities": caps}


def _nu(offset_timer: int = 0) -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=offset_timer)).isoformat()


@pytest.fixture()
def temp_db(tmp_path, monkeypatch):
    """Isoleret temp-DB med de seks kildetabeller — ingen skrivning til drift."""
    db = tmp_path / "awareness.db"
    conn = sqlite3.connect(str(db))
    conn.execute(
        "CREATE TABLE visible_prompt_rounds (run_id TEXT, round_num INTEGER, "
        "provider TEXT, model TEXT, prompt_chars INTEGER, section_count INTEGER, "
        "created_at TEXT, PRIMARY KEY (run_id, round_num))"
    )
    conn.execute(
        "CREATE TABLE execution_budget_ledger (run_id TEXT, round_key TEXT, "
        "bestilt INTEGER, admitted INTEGER, reserved INTEGER, dispatched INTEGER, "
        "settled INTEGER, forsog INTEGER, forbrugt_ms REAL, haard_loft INTEGER, "
        "adaptiv_loft INTEGER, aabnet_at TEXT, round_loft INTEGER, "
        "PRIMARY KEY (run_id, round_key))"
    )
    conn.execute(
        "CREATE TABLE execution_budget_calls (run_id TEXT, round_key TEXT, "
        "call_id TEXT, forsog INTEGER, settled INTEGER, dispatched INTEGER, "
        "operation_key TEXT, effect_class TEXT, outcome_state TEXT, "
        "operation_scope TEXT, receipt TEXT, reconciled INTEGER, "
        "idempotency_key TEXT, tool_name TEXT, PRIMARY KEY (run_id, round_key, call_id))"
    )
    conn.execute(
        "CREATE TABLE execution_budget_runs (run_id TEXT PRIMARY KEY, "
        "parent_run_id TEXT, shared_budget_id TEXT, reserved INTEGER, "
        "dispatched INTEGER, settled INTEGER, haard_loft INTEGER, "
        "adaptiv_loft INTEGER, shared_loft INTEGER, max_seconds REAL, aabnet_at TEXT)"
    )
    conn.execute(
        "CREATE TABLE costs (id INTEGER PRIMARY KEY AUTOINCREMENT, lane TEXT, "
        "provider TEXT, model TEXT, input_tokens INTEGER, output_tokens INTEGER, "
        "cost_usd REAL, cache_hit_tokens INTEGER, cache_miss_tokens INTEGER, "
        "reasoning_tokens INTEGER, user_id TEXT, run_id TEXT, created_at TEXT)"
    )
    conn.execute(
        "CREATE TABLE visible_runs (id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "run_id TEXT UNIQUE, lane TEXT, provider TEXT, model TEXT, status TEXT, "
        "started_at TEXT, finished_at TEXT, text_preview TEXT, error TEXT, "
        "capability_id TEXT, user_id TEXT, tool_scope TEXT)"
    )
    conn.commit()

    def _conn():
        c = sqlite3.connect(str(db))
        c.execute("PRAGMA busy_timeout = 5000")
        return c

    monkeypatch.setattr(surface_mod, "_conn", _conn)
    yield conn
    conn.close()


def test_fladen_returnerer_de_ni_maalepunkter(temp_db):
    s = surface_mod.build_budget_awareness_surface()
    assert s["active"] is True
    assert tuple(surface_mod.POINTS) == (
        "model_rounds", "tool_calls", "ptc_subcalls", "concurrency",
        "cache_savings", "failures", "retries", "budget_depletion",
        "cost_per_verified_delivery",
    )
    for name in surface_mod.POINTS:
        assert name in s["points"], f"målepunkt mangler: {name}"


def test_model_runder_og_tool_kald_taelles_fra_temp_db(temp_db):
    temp_db.execute(
        "INSERT INTO visible_prompt_rounds VALUES ('r1', 0, 'deepseek', 'deepseek-v4-flash', 10, 1, ?)",
        (_nu(),),
    )
    temp_db.execute(
        "INSERT INTO visible_prompt_rounds VALUES ('r1', 1, 'deepseek', 'deepseek-v4-flash', 10, 1, ?)",
        (_nu(),),
    )
    temp_db.execute(
        "INSERT INTO visible_prompt_rounds VALUES ('r1', 2, 'deepseek', 'deepseek-v4-flash', 10, 1, ?)",
        (_nu(-72),),
    )
    temp_db.execute(
        "INSERT INTO execution_budget_ledger VALUES ('r1', 'r1:round:0', 5, 4, 5, 3, 2, 3, 12.5, 0, 0, ?, 0)",
        (_nu(),),
    )
    temp_db.commit()

    s = surface_mod.build_budget_awareness_surface()
    mr = s["points"]["model_rounds"]
    assert mr["rounds"] == 2, "den 72 timer gamle runde skal falde uden for 24-timers-vinduet"
    assert mr["runs"] == 1
    tc = s["points"]["tool_calls"]
    assert tc["dispatched"] == 3
    assert tc["settled"] == 2
    assert tc["unresolved"] == 1
    assert tc["spent_ms"] == 12.5


def test_ptc_subkald_taelles_paa_tvaers_af_runder(temp_db):
    """Forældrekaldet ligger i round:0, subkaldene i den dedikerede round:ptc."""
    temp_db.execute(
        "INSERT INTO execution_budget_calls (run_id, round_key, call_id, forsog, settled, dispatched, outcome_state, tool_name) "
        "VALUES ('r1', 'r1:round:0', 'call_parent', 1, 1, 1, 'ok', 'run_code')"
    )
    temp_db.execute(
        "INSERT INTO execution_budget_calls (run_id, round_key, call_id, forsog, settled, dispatched, outcome_state, tool_name) "
        "VALUES ('r1', 'r1:round:ptc', 'call_parent-1', 1, 1, 1, 'ok', 'db_query')"
    )
    temp_db.execute(
        "INSERT INTO execution_budget_calls (run_id, round_key, call_id, forsog, settled, dispatched, outcome_state, tool_name) "
        "VALUES ('r1', 'r1:round:ptc', 'call_parent-2', 1, 1, 1, 'error', 'db_query')"
    )
    temp_db.commit()

    s = surface_mod.build_budget_awareness_surface()
    assert s["points"]["ptc_subcalls"]["count"] == 2
    assert s["points"]["failures"]["error"] == 1
    assert s["points"]["failures"]["failed_total"] == 1


def test_udtoemning_og_retries_taelles(temp_db):
    temp_db.execute(
        "INSERT INTO execution_budget_runs VALUES ('r1', '', '', 5, 5, 4, 5, 0, 0, 0, ?)",
        (_nu(),),
    )
    temp_db.execute(
        "INSERT INTO execution_budget_runs VALUES ('r2', '', '', 1, 1, 1, 0, 0, 0, 0, ?)",
        (_nu(),),
    )
    temp_db.execute(
        "INSERT INTO execution_budget_calls (run_id, round_key, call_id, forsog, settled, dispatched, outcome_state) "
        "VALUES ('r1', 'r1:round:0', 'c1', 3, 1, 1, 'ok')"
    )
    temp_db.commit()

    s = surface_mod.build_budget_awareness_surface()
    assert s["points"]["budget_depletion"]["runs"] == 2
    assert s["points"]["budget_depletion"]["runs_at_limit"] == 1
    assert s["points"]["retries"]["calls_with_retry"] == 1
    assert s["points"]["retries"]["extra_attempts"] == 2


def test_pris_og_tid_er_raa_input_men_ikke_maalbar_endnu(temp_db):
    temp_db.execute(
        "INSERT INTO costs (lane, provider, model, cost_usd, created_at) "
        "VALUES ('primary', 'deepseek', 'deepseek-v4-flash', 0.25, ?)",
        (_nu(),),
    )
    temp_db.execute(
        "INSERT INTO visible_runs (run_id, lane, provider, model, status, started_at, finished_at) "
        "VALUES ('r1', 'primary', 'deepseek', 'deepseek-v4-flash', 'done', ?, ?)",
        (_nu(-1), _nu()),
    )
    temp_db.commit()

    s = surface_mod.build_budget_awareness_surface()
    c = s["points"]["cost_per_verified_delivery"]
    assert c["measurable"] is False
    assert "verified_delivery" in c["reason"]
    assert c["cost_usd"] == 0.25
    assert c["runs"] == 1
    assert c["median_duration_ms"] is not None and c["median_duration_ms"] > 0
    assert "cost_per_verified_delivery" in s["not_measurable"]


def test_fladen_er_self_safe_naar_db_fejler(monkeypatch):
    def _fejl():
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(surface_mod, "_conn", _fejl)
    s = surface_mod.build_budget_awareness_surface()
    assert s["active"] is False
    assert "reason" in s
    for name in surface_mod.POINTS:
        assert s["points"][name]["measurable"] is False


def test_flag_tilstanden_spejles_i_fladen(temp_db, monkeypatch):
    monkeypatch.setattr(
        "core.services.execution_budget_projection.awareness_enabled", lambda: True
    )
    s = surface_mod.build_budget_awareness_surface()
    assert s["flag"]["enabled"] is True
    assert s["flag"]["key"] == "execution_budget_awareness_v1"

    monkeypatch.setattr(
        "core.services.execution_budget_projection.awareness_enabled", lambda: False
    )
    s2 = surface_mod.build_budget_awareness_surface()
    assert s2["flag"]["enabled"] is False


def test_gateway_read_er_laesbar_og_bevarer_alle_ni_punkter(temp_db):
    res = gateway.read(_mandat(gateway.READ_CAPABILITY), "budget-awareness")
    assert res["status"] == "ok", res
    proj = res["projection"]
    assert set(surface_mod.POINTS) <= set(proj["points"]), (
        "et målepunkt blev tabt af gateway-reduktionen"
    )
    assert proj["flag"]["key"] == "execution_budget_awareness_v1"


def test_gateway_areas_og_tool_infra_indeholder_fladen():
    assert "budget-awareness" in gateway.AREAS
    from core.services.central_tool_infra_surface import producer_names

    assert "budget_awareness" in producer_names()


def test_timeseries_record_skriver_til_budget_cluster(monkeypatch):
    recorded: list[tuple] = []

    def _rec(cluster, nerve, value=None, *, meta=None):
        recorded.append((cluster, nerve, value))

    monkeypatch.setattr("core.services.central_timeseries.record", _rec)
    surface_mod._record_timeseries({
        "flag": {"enabled": True},
        "points": {
            "model_rounds": {"rounds_per_run": 2.5},
            "tool_calls": {"dispatched": 10},
            "ptc_subcalls": {"count": 3},
            "retries": {"extra_attempts": 1},
            "budget_depletion": {"runs_at_limit": 0},
            "failures": {"failed_total": 2},
            "cache_savings": {"measurable": True, "hit_pct": 93.0},
        },
    })
    names = [nerve for cluster, nerve, _v in recorded]
    assert all(cluster == "budget" for cluster, _n, _v in recorded)
    assert "awareness_enabled" in names
    assert "ptc_subcalls" in names
    assert ("budget", "ptc_subcalls", 3.0) in recorded
