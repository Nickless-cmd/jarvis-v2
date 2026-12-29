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
    monkeypatch.setattr("core.runtime.state_store.save_json_strict", _save)
    return data


@pytest.fixture
def absorbed(monkeypatch):
    calls: list = []
    monkeypatch.setattr(smp, "_absorb", lambda *a, **k: calls.append((a, k)) or True)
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


# ── Codex-review af 1794a6d7b: seks blokeringer ─────────────────────────────


@pytest.fixture
def real_store(isolated_runtime, monkeypatch):
    """Rigtig state_store i isoleret HOME; kun tick-kilden er slået fra."""
    from core.runtime import state_store
    monkeypatch.setattr(smp, "_tick_quality_stats", lambda days=14: {})
    return state_store


def _due(state_store, metric="tick_quality.avg", threshold=60.0):
    made = datetime.now(UTC) - timedelta(hours=200)
    state_store.save_json("tick_quality_evaluations", [
        {"evaluated_at": (made + timedelta(hours=i)).isoformat(), "score": 20}
        for i in range(20)
    ])
    assert smp.record_prediction(metric, threshold, True, 0.6, made_at=made.isoformat())


def test_1_laering_naar_modtageren_uden_at_aabne_egress(real_store):
    from core.eventbus.bus import event_bus
    from core.services import central_learning, internal_cadence

    _due(real_store)
    subscriber = event_bus.subscribe()
    try:
        spec = internal_cadence.ProducerSpec(
            name="test_self_model_prediction", cooldown_minutes=30,
            visible_grace_minutes=0, run_fn=smp.run_prediction_cycle)
        out = internal_cadence._run_producer_bounded(
            spec, trigger="test", last_visible_at="", timeout_s=30)
        event_bus.flush()
        seen = []
        while not subscriber.empty():
            seen.append(subscriber.get_nowait())
    finally:
        internal_cadence._stop_worker(spec.name)
        event_bus.unsubscribe(subscriber)

    assert (out["status"], out["newly_scored"]) == ("ok", 1)
    (got,) = central_learning.received_learning("self:prediction_accuracy")
    assert got["value"]["n"] == 1 and got["value"]["accuracy"] == 0.0
    assert central_learning.learning_summary()["received"] == [got]
    assert not [e for e in seen if str(e.get("kind", "")).startswith("central.")]
    assert smp.run_prediction_cycle()["newly_scored"] == 0
    assert len(central_learning.received_learning()) == 1


def test_1_fejlet_levering_meldes_og_proeves_igen_uden_dublet(real_store, monkeypatch):
    from core.services import central_learning

    _due(real_store)

    def _fail(*a, **k):
        raise OSError("disk")

    with monkeypatch.context() as m:
        m.setattr(real_store, "save_json_private", _fail)
        assert smp.run_prediction_cycle()["status"] == "error"
    assert central_learning.received_learning() == []
    # Levering lykkes, men kvitteringen på recorden fejler → samme id, ingen dublet.
    with monkeypatch.context() as m:
        m.setattr(smp, "_mark_learned", lambda *a: False)
        assert smp.run_prediction_cycle()["status"] == "error"
    assert smp.run_prediction_cycle()["status"] == "ok"
    assert len(central_learning.received_learning()) == 1
    assert real_store.load_json("self_model_predictions", [])[0]["learned"] is True


@pytest.mark.parametrize("mode", ["raises", "silently_dropped"])
def test_2_fejlet_skrivning_melder_ikke_succes(real_store, absorbed, monkeypatch, mode):
    _due(real_store)

    def _save(*a, **k):
        if mode == "raises":
            raise OSError("disk")

    monkeypatch.setattr(real_store, "save_json_strict", _save)
    for _ in range(2):
        out = smp.run_prediction_cycle()
        assert (out["status"], out["newly_scored"]) == ("error", 0)
    res = smp.score_predictions()
    assert res["save_failed"] is True and res["persisted"] is False
    assert (res["scored"], res["n"], res["last_scored_at"]) == (0, 0, None)
    assert smp.record_prediction("tick_quality.avg", 1.0, True, 0.5) is False
    assert absorbed == []


def test_3_budget_scoring_laerer_ikke_gamle_tick_tal(real_store, absorbed, monkeypatch):
    monkeypatch.setattr("core.services.budget_experience_bridge.rounds_per_run_samples",
                        lambda start, end: [5.0] * 20)
    old = [_rec(i, said=True, happened=False, p=0.9) for i in range(6)]
    real_store.save_json("self_model_predictions", old)
    _due(real_store, "budget.rounds_per_run", 3.0)
    out = smp.run_prediction_cycle()
    assert out["newly_by_metric"] == {"budget.rounds_per_run": 1}
    ((args, kwargs),) = absorbed
    assert args[1] == "prediction_accuracy:budget.rounds_per_run"
    assert kwargs["learn_key"] == "self:prediction_accuracy:budget.rounds_per_run"
    assert (args[2]["n"], args[2]["accuracy"], args[2]["newly_scored"]) == (1, 1.0, 1)
    assert not kwargs["flag_if"](args[2])


@pytest.mark.parametrize("bad", [
    {"predicted_above": None},
    {"predicted_above": "false"},
    {"actual": "NaN", "hit": None, "brier": None},
    {"actual": float("nan")},
    {"threshold": "inf"},
    {"probability": "NaN"},
    {"probability": 1.5},
    {"horizon_hours": "NaN"},
    {"horizon_hours": 1e300},
])
def test_4_5_6_ugyldig_post_isoleres(store, bad):
    broken = {**_rec(0, said=False, happened=False), **bad}
    good = _rec(1, said=True, happened=True)
    res = _evaluate(store, [broken, good])
    m = res["by_metric"]["tick_quality.avg"]
    assert m["confusion_matrix"] == {"tp": 1, "fp": 0, "tn": 0, "fn": 0}
    assert (res["n"], m["invalid_records"]) == (1, 1)


@pytest.mark.parametrize("bad", [
    {"horizon_hours": "NaN"}, {"horizon_hours": 0}, {"predicted_above": "false"},
    {"threshold": "NaN"},
])
def test_6_ugyldig_uscoret_post_voides(store, bad):
    rec = {**_rec(0, said=True, happened=True), "scored": False, **bad}
    store["self_model_predictions"] = [rec]
    res = smp.score_predictions()
    assert (res["void"], res["scored"], res["pending"]) == (1, 0, 0)
    assert store["self_model_predictions"][0]["void"] is True


def test_5_ikke_endelige_maalinger_taelles_ikke(store):
    made = datetime.now(UTC) - timedelta(hours=200)
    store["tick_quality_evaluations"] = [
        {"evaluated_at": (made + timedelta(hours=i)).isoformat(), "score": "NaN"}
        for i in range(20)
    ]
    smp.record_prediction("tick_quality.avg", 50.0, True, 0.6, made_at=made.isoformat())
    res = smp.score_predictions()
    assert (res["scored"], res["insufficient"]) == (0, 1)


@pytest.mark.parametrize("args", [
    ("tick_quality.avg", float("nan"), True, 0.5),
    ("tick_quality.avg", 1.0, "false", 0.5),
    ("tick_quality.avg", 1.0, True, float("inf")),
])
def test_ugyldigt_input_gemmes_ikke(store, args):
    assert smp.record_prediction(*args) is False
    assert "self_model_predictions" not in store
