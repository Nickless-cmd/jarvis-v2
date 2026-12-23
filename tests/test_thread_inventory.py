"""Trådinventaret grupperer på navn, melder skalarer til Centralen og kaster aldrig."""
from __future__ import annotations

import threading
from unittest.mock import patch

import pytest

from core.services import central_timeseries as ts
from core.services import thread_inventory as ti


@pytest.mark.parametrize("navn,forventet", [
    ("Thread-12 (loop)", "loop"),
    ("Thread-7", "Thread-?"),
    ("ThreadPoolExecutor-3_7", "ThreadPoolExecutor-3"),
    ("gate_2", "gate"),
    ("MainThread", "MainThread"),
    ("", "ukendt"),
])
def test_gruppenavne(navn, forventet):
    assert ti.gruppe(navn) == forventet


def _traad(navn):
    t = threading.Thread(target=lambda: None, name=navn)
    return t


def test_inventar_taeller_pr_gruppe_stoerst_foerst():
    traade = [_traad("gate_1"), _traad("gate_2"), _traad("gate_3"), _traad("Thread-4 (loop)")]
    assert ti.inventar(traade) == {"gate": 3, "loop": 1}
    assert list(ti.inventar(traade))[0] == "gate"


def test_tick_recorder_total_og_top_grupper():
    traade = [_traad("gate_1"), _traad("gate_2"), _traad("Thread-9 (loop)")]
    with patch.object(ti.threading, "enumerate", return_value=traade):
        ud = ti.run_thread_inventory_tick()
    assert ud == {"status": "ok", "total": 3, "grupper": 2}
    p = ts.recent("system", "traade")[-1]
    assert p.value == 3.0
    assert p.meta["total"] == 3 and p.meta["top1_navn"] == "gate" and p.meta["top1_antal"] == 2
    assert all(isinstance(v, (int, str)) for v in p.meta.values())


def test_tick_kaster_aldrig():
    with patch.object(ti.threading, "enumerate", side_effect=RuntimeError("boom")):
        assert ti.run_thread_inventory_tick() == {"status": "error"}
    with patch.object(ts, "record", side_effect=RuntimeError("nede")):
        assert ti.run_thread_inventory_tick()["status"] == "error"


def test_producenten_registreres_med_den_rigtige_cadence():
    set_ = []
    with patch("core.services.internal_cadence.register_producer", side_effect=set_.append):
        ti.register_thread_inventory_producer()
    assert len(set_) == 1
    assert (set_[0].name, set_[0].cooldown_minutes, set_[0].run_fn) == ("thread_inventory", 10, ti.run_thread_inventory_tick)


def test_wiringen_kalder_registreringen():
    import ast
    import core.services.internal_cadence_central_wiring as w
    traer = ast.parse(open(w.__file__, encoding="utf-8").read())
    kald = [n.func.id for n in ast.walk(traer) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
    assert "register_thread_inventory_producer" in kald
