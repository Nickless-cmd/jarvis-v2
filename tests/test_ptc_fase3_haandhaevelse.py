"""Fase 3 — håndhævelse i PTC-dispatch (hul 1, 5a/5b og cancellation).

Regressionstests for hullerne fundet i fase 1 og lukket i fase 3.
"""
from __future__ import annotations

import sqlite3

import pytest

from core.services import execution_budget as eb
from core.services import ptc_dispatch as pd
from core.services.ptc_bridge import Call

RUN = "run-fase3-1"
ROUND = "round-fase3-1"


@pytest.fixture(autouse=True)
def _isoleret_db(tmp_path, monkeypatch):
    db = tmp_path / "budget.db"

    def _conn():
        c = sqlite3.connect(str(db))
        c.execute("PRAGMA busy_timeout = 5000")
        return c

    monkeypatch.setattr(eb, "_conn", _conn)
    eb.aabn_runde(RUN, ROUND, bestilt=10)
    return db


def _ctx(**over):
    base = dict(
        run_id=RUN, round_key=ROUND, session_id="s1", tool_scope="",
        role="owner", mandate="m1", target="server:chat",
        owner="bjorn", workspace="bjorn", parent_call_id="call-TEST",
    )
    base.update(over)
    return pd.for_run(**base)


def _call(tool="read_file", **args):
    return Call(1, tool, args or {"path": "/tmp/x"})


def test_run_code_er_ikke_bundet_i_ptc_toolbox():
    assert "run_code" not in pd.authorized_bindings(role="owner", scope="")
    assert "run_code" not in pd.authorized_bindings(role="owner", scope="chat")


def test_nested_run_code_afvises_uanset_allow_mutations(monkeypatch):
    monkeypatch.setattr("core.tools.tool_scoping.is_tool_allowed", lambda **_: True)
    monkeypatch.setattr(eb, "effektklasse", lambda name, args=None: "read_only")
    kaldt: list[str] = []
    dispatch = pd.build_dispatch(
        _ctx(allow_mutations=True),
        execute=lambda n, a: kaldt.append(n) or {"status": "ok"},
    )

    result = dispatch(_call("run_code", code="inspect(1)", description="d"))

    assert result.ok is False
    assert "nested" in result.error
    assert kaldt == []


def test_plan_mode_gaten_gaelder_ogsaa_subkald(monkeypatch):
    monkeypatch.setattr("core.tools.tool_scoping.is_tool_allowed", lambda **_: True)
    monkeypatch.setattr(eb, "effektklasse", lambda name, args=None: "read_only")
    monkeypatch.setattr("core.services.plan_mode.tool_allowed", lambda *a, **k: False)
    kaldt: list[str] = []
    dispatch = pd.build_dispatch(_ctx(), execute=lambda n, a: kaldt.append(n) or {"status": "ok"})

    result = dispatch(_call())

    assert result.ok is False
    assert "Plan mode" in result.error
    assert kaldt == []


def test_ugyldigt_session_mandat_afviser_subkald(monkeypatch):
    monkeypatch.setattr("core.tools.tool_scoping.is_tool_allowed", lambda **_: True)
    monkeypatch.setattr(eb, "effektklasse", lambda name, args=None: "read_only")
    kaldt: list[str] = []
    dispatch = pd.build_dispatch(
        _ctx(mandate="man_findesikke"),
        execute=lambda n, a: kaldt.append(n) or {"status": "ok"},
    )

    result = dispatch(_call())

    assert result.ok is False
    assert "mandat" in result.error.lower()
    assert kaldt == []
