"""ExecutionBudgetProjection — flag-styret budget-awareness (fase 2).

Låser: default OFF = uændret baseline (ingen note), flag ON = én kompakt
rådgivningsnote med de autoritative tal, diff-gating (samme tal gentages ikke),
knapheds-politikken kun ved knaphed, round_key fra visible_round_identity, og
at en fejl i projektionen aldrig vælter turen.
"""
from __future__ import annotations

import pytest

from core.services import execution_budget as eb
from core.services import execution_budget_projection as ebp
from core.services import round_advisory_notes as ran
from core.services.run_trailing import RAADGIVNING, RundeHale


class _G:
    utilgaengelig = False
    max_concurrent = 12


@pytest.fixture(autouse=True)
def _ren_tilstand(monkeypatch):
    monkeypatch.setattr(ebp, "_sidst_sendt", {})
    yield


def _flag_on(monkeypatch):
    monkeypatch.setattr(ebp, "awareness_enabled", lambda: True)


def _budget(monkeypatch, *, resterende=12, uafgjorte=0, dispatched=0, reserved=0,
            utilgaengelig=False, max_concurrent=12, mode="off"):
    class _GG:
        pass
    g = _GG()
    g.utilgaengelig = utilgaengelig
    g.max_concurrent = max_concurrent
    monkeypatch.setattr(eb, "resterende", lambda run_id, rk: resterende)
    monkeypatch.setattr(eb, "run_tilstand", lambda run_id: {
        "uafgjorte": uafgjorte, "dispatched": dispatched, "reserved": reserved,
    })
    monkeypatch.setattr(eb, "haarde_graenser", lambda: g)
    monkeypatch.setattr("core.services.tool_concurrency.concurrency_mode", lambda: mode)


@pytest.mark.parametrize("raa, forventet", [
    (None, False), ("", False), ("off", False), ("0", False), ("false", False),
    ("on", True), ("1", True), ("true", True), ("yes", True),
])
def test_flag_default_off_og_eksplicit_tilvalg(monkeypatch, raa, forventet):
    monkeypatch.setattr("core.runtime.db.get_runtime_state_value", lambda *a, **k: raa)
    assert ebp.awareness_enabled() is forventet


def test_flag_on_giver_note_med_tal(monkeypatch):
    _flag_on(monkeypatch)
    _budget(monkeypatch, resterende=12, uafgjorte=1, mode="on")
    note = ebp.note_for_round(run_id="run-1", round_index=10, max_rounds=45)
    assert "34 arbejdsrunder tilbage" in note
    assert "12 kald tilbage i runden" in note
    assert "1 uafgjorte kald" in note
    assert "op til 12 samtidige" in note
    assert ebp.KNAP_POLITIK not in note


def test_diff_gate_gentager_ikke_samme_tal(monkeypatch):
    _flag_on(monkeypatch)
    _budget(monkeypatch, resterende=12)
    n1 = ebp.note_for_round(run_id="run-1", round_index=10, max_rounds=45)
    assert n1
    n2 = ebp.note_for_round(run_id="run-1", round_index=10, max_rounds=45)
    assert n2 == ""
    n3 = ebp.note_for_round(run_id="run-2", round_index=10, max_rounds=45)
    assert n3


def test_diff_gate_sender_igen_naar_tal_aendres(monkeypatch):
    _flag_on(monkeypatch)
    _budget(monkeypatch, resterende=12)
    assert ebp.note_for_round(run_id="run-1", round_index=10, max_rounds=45)
    assert ebp.note_for_round(run_id="run-1", round_index=11, max_rounds=45)


def test_knaphed_tilfoejer_leverancekrav(monkeypatch):
    _flag_on(monkeypatch)
    _budget(monkeypatch, resterende=3)
    note = ebp.note_for_round(run_id="run-1", round_index=0, max_rounds=45)
    assert ebp.KNAP_POLITIK in note


def test_ubegraenset_kald_vises_som_ubegraenset(monkeypatch):
    _flag_on(monkeypatch)
    _budget(monkeypatch, resterende=-1)
    note = ebp.note_for_round(run_id="run-1", round_index=0, max_rounds=45)
    assert "kald: ubegrænset" in note


def test_utilgaengelige_graenser_navngives(monkeypatch):
    _flag_on(monkeypatch)
    _budget(monkeypatch, resterende=12, utilgaengelig=True)
    note = ebp.note_for_round(run_id="run-1", round_index=0, max_rounds=45)
    assert "utilgængelige" in note


def test_round_key_er_visible_round_identity(monkeypatch):
    _flag_on(monkeypatch)
    kaldt: list[tuple[str, str]] = []
    monkeypatch.setattr(eb, "resterende", lambda run_id, rk: (kaldt.append((run_id, rk)), 3)[1])
    monkeypatch.setattr(eb, "run_tilstand", lambda run_id: {"uafgjorte": 0, "dispatched": 0, "reserved": 0})
    monkeypatch.setattr(eb, "haarde_graenser", lambda: _G())
    monkeypatch.setattr("core.services.tool_concurrency.concurrency_mode", lambda: "off")
    ebp.note_for_round(run_id="run-9", round_index=0, max_rounds=45)
    assert kaldt == [("run-9", "run-9:round:1")]


def test_flag_off_giver_ingen_note_og_ingen_db_laesning(monkeypatch):
    monkeypatch.setattr(ebp, "awareness_enabled", lambda: False)

    def _forbudt(*a, **k):
        raise AssertionError("flag off må ikke læse budgettet")

    monkeypatch.setattr(eb, "resterende", _forbudt)
    assert ebp.note_for_round(run_id="run-1", round_index=0, max_rounds=45) == ""


def test_fejl_i_projektion_vaelter_ikke_turen(monkeypatch):
    _flag_on(monkeypatch)

    def _boom(**kw):
        raise RuntimeError("boom")

    monkeypatch.setattr(ebp, "build_projection", _boom)
    assert ebp.note_for_round(run_id="run-1", round_index=0, max_rounds=45) == ""


def test_laeg_rundens_noter_tilfoejer_projektion_naar_flag_on(monkeypatch):
    _flag_on(monkeypatch)
    _budget(monkeypatch, resterende=7)
    monkeypatch.setattr(ran, "_nexus_note", lambda run_id: "")
    hale = RundeHale()
    ran.laeg_rundens_noter(hale, round_index=1, max_rounds=45, run_id="run-xyz", tool_scope="code")
    budskaber = hale.som_liste()
    budget = [b for b in budskaber if "Budget:" in b["content"]]
    assert len(budget) == 1
    assert budget[0]["art"] == RAADGIVNING
    assert "7 kald tilbage i runden" in budget[0]["content"]


def test_flag_off_bevarer_baseline(monkeypatch):
    monkeypatch.setattr(ebp, "awareness_enabled", lambda: False)
    hale = RundeHale()
    ran.laeg_rundens_noter(hale, round_index=1, max_rounds=45, run_id="run-xyz", tool_scope="chat")
    assert hale.som_liste() == []
