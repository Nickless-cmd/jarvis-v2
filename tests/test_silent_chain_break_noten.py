"""Noten skal navngive hvad der gik tabt — ikke kædens længde som brud-punkt.

Målt 12/12-2026 (runde 36-37): noten skrev `len(led)` som brud-punkt, så en
fire-leds kæde der brød ved led 2 fik «efter led 4» — hvilket læses som om intet
gik tabt. Den navngav heller aldrig de led der ikke kørte.

Målt på 1.418 knæk over 7 døgn: 91,3 % mistede et SAGLIGT sidste led
(21,7 % pytest, 3,2 % verify-script, 65,6 % python-heredoc). Kun 8,7 % var ren
visning. Det tabte led er altså næsten altid det der skulle verificere arbejdet.
"""
from __future__ import annotations

import inspect

from core.services import silent_chain_break as scb


def test_noten_bruger_ikke_kaedens_laengde_som_brud_punkt():
    fund = scb.silent_chain_break("cd x && grep -c y z && pytest -q && cp a b", 1)
    assert fund is not None
    assert fund["led"] == 4
    # Den gamle note sagde «efter led 4» — det læses som om bruddet var sidst.
    assert "efter led 4" not in fund["reason"]
    assert "efter 4 led" not in fund["reason"]


def test_noten_navngiver_det_sidste_led_ordret():
    fund = scb.silent_chain_break("cd x && grep -c y z && pytest tests/test_a.py -q", 1)
    assert fund is not None
    assert fund["sidste_led"] == "pytest tests/test_a.py -q"
    assert "pytest tests/test_a.py -q" in fund["reason"]


def test_alle_led_efter_det_foerste_er_kandidater():
    """Led 1 kørte beviseligt; resten kan være sprunget over."""
    fund = scb.silent_chain_break("a && b && c", 1)
    assert fund is not None
    assert fund["mulige_sprangte_led"] == ["b", "c"]


def test_et_flerlinjet_led_klippes_til_en_linje():
    """Heredocs er 65,6 % af de tabte led — de må ikke sprænge noten."""
    fund = scb.silent_chain_break("cd x && python - <<'PY'\nprint(1)\nPY", 1)
    assert fund is not None
    assert "\n" not in fund["sidste_led"]
    assert "print(1)" in fund["sidste_led"]


def test_laeringen_navngiver_det_sidste_led(monkeypatch):
    skrevet: list[dict] = []
    monkeypatch.setattr(
        "core.runtime.db_lessons.upsert_lesson",
        lambda **kw: skrevet.append(kw) or {"outcome": "created"},
    )
    scb.observe("bash", {"command": "cd x && grep -c y z && pytest -q"}, {"exit_code": 1})
    assert len(skrevet) == 1
    assert "pytest -q" in skrevet[0]["lesson"]
    assert "kørte ikke" in skrevet[0]["lesson"]


def test_record_taaler_et_fund_uden_sidste_led():
    """`_record` kaldes også fra ældre veje uden feltet — den må ikke kaste."""
    scb._record({"kind": "silent_chain_break", "command": "a && b",
                 "exit_code": 1, "led": 2})


def test_note_kroppen_i_simple_tools_navngiver_sidste_led():
    from core.tools import simple_tools

    src = inspect.getsource(simple_tools._execute_tool_impl)
    assert "sidste_led" in src, "noten navngiver ikke det tabte led"
    assert "efter led {_scb_fund['led']}" not in src, "længden bruges igen som brud-punkt"
