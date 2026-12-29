"""Målevaliditet for den prædiktive selvmodel (spor 2, 29/12-2026).

A: en hit-rate uden variation må ikke læses som kompetence.
B: ét udfald på fuld præcision i accuracy, Brier og kalibrering.
C: læsninger ændrer ingen tilstand; skrivning og læring har én vej.
"""
from __future__ import annotations

import copy
from datetime import UTC, datetime, timedelta

import pytest

from core.services import self_model_predictive as smp


@pytest.fixture
def store(monkeypatch):
    data: dict = {"_saves": 0}

    def _save(name, value):
        data["_saves"] += 1
        data[name] = copy.deepcopy(value)

    # Kopi ved læsning: en read-only-sti må ikke kunne mutere storen ad bagvejen.
    monkeypatch.setattr("core.runtime.state_store.load_json",
                        lambda name, default=None: copy.deepcopy(data.get(name, default)))
    monkeypatch.setattr("core.runtime.state_store.save_json", _save)
    return data


@pytest.fixture
def absorbed(monkeypatch):
    calls: list = []
    monkeypatch.setattr(smp, "_absorb", lambda *a, **k: calls.append((a, k)))
    return calls


def _rec(i: int, *, said: bool, happened: bool, metric="tick_quality.avg", p=0.4) -> dict:
    made = datetime.now(UTC) - timedelta(hours=600 - i * 6)
    return {
        "v": 2, "metric": metric, "threshold": 60.0, "predicted_above": said,
        "probability": p, "made_at": made.isoformat(), "horizon_hours": 168.0,
        "scored": True, "hit": said == happened, "brier": round((p - happened) ** 2, 4),
        "actual": 70.0 if happened else 40.0,
    }


def _evaluate(store, records):
    store["self_model_predictions"] = records
    return smp.score_predictions(persist=False)


# ── A ───────────────────────────────────────────────────────────────────────


def test_ingen_positive_udfald_er_ikke_kompetence(store):
    res = _evaluate(store, [_rec(i, said=False, happened=False) for i in range(30)])
    m = res["by_metric"]["tick_quality.avg"]
    assert res["accuracy"] == 1.0
    assert res["interpretable"] is False
    assert m["confusion_matrix"] == {"tp": 0, "fp": 0, "tn": 30, "fn": 0}
    assert m["baselines"]["always_negative_accuracy"] == 1.0
    assert m["baselines"]["always_positive_accuracy"] == 0.0
    assert m["recall"] is None and m["balanced_accuracy"] is None and m["mcc"] is None
    assert m["overlap"]["independent_windows"] < 3
    assert m["overlap"]["mean_overlap_with_previous"] > 0.9


def test_modproeve_reel_skelneevne_er_tolkelig(store):
    records = [_rec(i, said=bool(i % 2), happened=bool(i % 2)) for i in range(30)]
    res = _evaluate(store, records)
    m = res["by_metric"]["tick_quality.avg"]
    assert res["interpretable"] is True
    assert m["balanced_accuracy"] == 1.0 and m["mcc"] == 1.0


def test_modproeve_variation_uden_at_slaa_baseline(store):
    records = [_rec(i, said=False, happened=i % 3 == 0) for i in range(30)]
    res = _evaluate(store, records)
    assert res["interpretable"] is False
    assert "konstant klassifikator" in res["caveat"]


def test_metrikker_og_producenter_blandes_ikke(store):
    records = [_rec(i, said=False, happened=False) for i in range(5)]
    records += [_rec(i, said=True, happened=False, metric="budget.rounds_per_run")
                for i in range(5)]
    res = _evaluate(store, records)
    assert (res["n"], res["accuracy"]) == (5, 1.0)
    budget = res["by_metric"]["budget.rounds_per_run"]
    assert (budget["producer"], budget["accuracy"]) == ("budget_experience_bridge", 0.0)


def test_tomt_grundlag_er_udefineret(store):
    res = _evaluate(store, [])
    assert res["accuracy"] is None and res["brier"] is None
    assert res["interpretable"] is False


# ── B ───────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("over, expected", [(4, True), (0, False)])
def test_eet_udfald_paa_fuld_praecision(store, over, expected):
    """4×51 + 996×50 = 50,004 (positiv); 1000×50 = præcis tærsklen (negativ)."""
    made = datetime.now(UTC) - timedelta(hours=200)
    store["tick_quality_evaluations"] = [
        {"evaluated_at": (made + timedelta(minutes=i)).isoformat(),
         "score": 51 if i < over else 50, "score_max": 100, "rubric_version": 2}
        for i in range(1000)
    ]
    smp.record_prediction("tick_quality.avg", 50.0, True, 0.6, made_at=made.isoformat())
    res = smp.score_predictions()
    rec = store["self_model_predictions"][0]
    assert rec["actual"] == 50.0 and rec["outcome"] is expected
    assert rec["hit"] is expected
    assert res["accuracy"] == float(expected)
    assert res["brier"] == (0.16 if expected else 0.36)
    assert res["calibration"][0]["observed"] == float(expected)


def test_historik_rekonstrueres_kun_ved_entydig_evidens(store):
    # Afrundet til tærsklen, men hit/brier beviser positivt udfald.
    ok = {**_rec(0, said=True, happened=True), "threshold": 50.0, "actual": 50.0}
    # hit siger positiv, brier siger negativ → ukendt.
    conflict = {**_rec(1, said=True, happened=True), "brier": 0.16}
    # Kun afrundet tal på tærsklen → ukendt.
    bare = _rec(2, said=True, happened=True)
    for key in ("hit", "brier"):
        bare.pop(key)
    bare["actual"] = 60.0
    store["self_model_predictions"] = [ok, conflict, bare]
    res = smp.score_predictions()
    saved = store["self_model_predictions"]
    assert [r["outcome"] for r in saved] == [True, None, None]
    assert [r["outcome_source"] for r in saved] == ["reconstructed", "unknown", "unknown"]
    for old, new in zip([ok, conflict, bare], saved):
        assert all(new[k] == v for k, v in old.items())  # intet overskrevet
    assert res["n"] == 1
    assert res["by_metric"]["tick_quality.avg"]["unknown_outcomes"] == 2


# ── C ───────────────────────────────────────────────────────────────────────


def _due_state(store):
    made = datetime.now(UTC) - timedelta(hours=200)
    store["tick_quality_evaluations"] = [
        {"evaluated_at": (made + timedelta(hours=i)).isoformat(), "score": 20}
        for i in range(20)
    ]
    smp.record_prediction("tick_quality.avg", 60.0, True, 0.6, made_at=made.isoformat())
    store["_saves"] = 0


@pytest.mark.parametrize("read", [
    smp.build_self_model_predictive_surface,
    smp.build_predictive_self_model,
    smp.predictive_self_model_section,
])
def test_laesning_aendrer_intet(store, absorbed, monkeypatch, read):
    monkeypatch.setattr(smp, "_tick_quality_stats",
                        lambda days=14: {"avg": 60, "samples": 20, "trend": "stable"})
    _due_state(store)
    before = copy.deepcopy(store)
    first = read()
    assert read() == first
    assert store == before
    assert absorbed == []


def test_cyklussen_scorer_og_laerer_een_gang(store, absorbed, monkeypatch):
    monkeypatch.setattr(smp, "_tick_quality_stats",
                        lambda days=14: {"avg": 60, "samples": 20, "trend": "stable"})
    _due_state(store)
    assert smp.run_prediction_cycle()["newly_scored"] == 1
    assert smp.run_prediction_cycle()["newly_scored"] == 0
    assert len(store["self_model_predictions"]) == 2  # debounce holder
    assert len(absorbed) == 1
    assert absorbed[0][1]["learn_key"] == "self:prediction_accuracy"


def test_cyklussen_er_wiret():
    import inspect

    from core.services import internal_cadence_central_wiring as wiring

    assert "register_self_model_prediction_producer" in inspect.getsource(wiring)
