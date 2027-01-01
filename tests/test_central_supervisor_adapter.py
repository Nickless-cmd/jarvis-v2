"""Supervisor-adapteren for `central`-kildetypen — manglende tick og dæmon-fejl.

Adapteren udleder alt fra det der findes (`get_all_daemon_states`) og publicerer
gennem den verificerede `central_inbox_adapter.publish`-vej. Testen låser at
signalet når indbakken med kildetype `central`, at en frisk dæmon ikke giver
støj, og at samme dæmon kun giver én post pr. dag.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from core.runtime.db import connect
from core.services import central_inbox_adapter as C
from core.services import central_supervisor_adapter as S
from tests.inbox_admission_support import world  # noqa: F401 — fixture


@pytest.fixture
def central(world, monkeypatch):
    monkeypatch.setattr(C.common, "operator_owner", lambda: "owner")
    yield C


def _daemon(name="somatic", *, enabled=True, kadence=15, timer_siden=0.0):
    nu = datetime.now(UTC)
    last = "" if timer_siden is None else (nu - timedelta(hours=timer_siden)).isoformat()
    return {
        "name": name, "enabled": enabled,
        "default_cadence_minutes": kadence,
        "effective_cadence_minutes": kadence,
        "last_run_at": last,
    }


def test_stale_daemon_giver_en_central_post(world, central, monkeypatch):
    monkeypatch.setattr(
        "core.services.daemon_manager.get_all_daemon_states",
        lambda: [_daemon("somatic", kadence=15, timer_siden=2.0)],
    )
    svar = S.scan()
    assert svar["status"] == "ok"
    assert [p["daemon"] for p in svar["publiceret"]] == ["somatic"]
    assert svar["publiceret"][0]["status"] == "queued", svar
    with connect() as c:
        rows = c.execute(
            "SELECT kildetype, beskrivelse FROM inbox_items WHERE kildetype='central'"
        ).fetchall()
    assert len(rows) == 1
    assert "somatic" in rows[0]["beskrivelse"]


def test_frisk_daemon_giver_ingen_post(world, central, monkeypatch):
    monkeypatch.setattr(
        "core.services.daemon_manager.get_all_daemon_states",
        lambda: [_daemon("somatic", kadence=15, timer_siden=0.1)],
    )
    assert S.scan()["publiceret"] == []
    assert central.posts() == {}


def test_daemon_uden_koersel_er_ikke_stale(world, central, monkeypatch):
    """Tom `last_run_at` er «ved det ikke», ikke «død» — ingen falsk alarm."""
    monkeypatch.setattr(
        "core.services.daemon_manager.get_all_daemon_states",
        lambda: [_daemon("somatic", kadence=15, timer_siden=None)],
    )
    assert S.stale_daemons() == []


def test_disabled_daemon_ignoreres(world, central, monkeypatch):
    monkeypatch.setattr(
        "core.services.daemon_manager.get_all_daemon_states",
        lambda: [_daemon("somatic", enabled=False, kadence=15, timer_siden=99.0)],
    )
    assert S.scan()["publiceret"] == []


def test_samme_daemon_giver_kun_en_post_pr_dag(world, central, monkeypatch):
    monkeypatch.setattr(
        "core.services.daemon_manager.get_all_daemon_states",
        lambda: [_daemon("somatic", kadence=15, timer_siden=2.0)],
    )
    foerste = S.scan()
    anden = S.scan()
    assert foerste["publiceret"][0]["status"] == "queued"
    assert anden["publiceret"][0]["status"] == "deduped", anden
    with connect() as c:
        n = c.execute("SELECT COUNT(*) FROM inbox_items WHERE kildetype='central'").fetchone()[0]
    assert n == 1


def test_daemon_fejl_publiceres_og_er_idempotent(world, central):
    foerste = S.report_failure("somatic", "RuntimeError: tick væltede")
    anden = S.report_failure("somatic", "RuntimeError: tick væltede")
    assert foerste["status"] == "queued", foerste
    assert anden["status"] == "deduped", anden
    with connect() as c:
        rows = c.execute(
            "SELECT beskrivelse FROM inbox_items WHERE kildetype='central'"
        ).fetchall()
    assert len(rows) == 1
    assert "somatic" in rows[0]["beskrivelse"]


def test_tomt_daemonnavn_afvises(world, central):
    assert S.report_failure("", "fejl")["status"] == "rejected"


# ---------------------------------------------------------------------------
# Wiringen (1/1-2027): daemonen skal staa i registret OG kaldes af hjerteslaget.
#
# Uden dette var adapteren ren kode med groenne tests — den «teater»-form hvor
# evnen findes og aldrig kaldes.
# ---------------------------------------------------------------------------


def test_central_supervisor_er_registreret_og_taendt_som_standard():
    from core.services import daemon_manager as dm

    assert "central_supervisor" in dm.get_daemon_names()
    assert dm.is_enabled("central_supervisor") is True


def test_record_daemon_tick_boeger_navnet_i_registret(world):
    """record_daemon_tick returnerer tavst for ukendte navne — saa maa den maales."""
    from core.services import daemon_manager as dm

    dm.record_daemon_tick("central_supervisor", {"status": "ok", "publiceret": []})
    tilstand = {d["name"]: d for d in dm.get_all_daemon_states()}
    assert tilstand["central_supervisor"]["last_run_at"], (
        "registret kender ikke navnet — tick-bogfoeringen blev droppet"
    )


def test_hjerteslaget_kalder_supervisor_scan():
    """Kaldet skal staa i `_run_heartbeat_tick_locked` selv, ikke i en action-gren.

    Parses frem for at koere tikket: et fuldt tik kalder LLM-providers, og
    husets test-vagt standser netadgang — det ville maale nettet, ikke wiringen.
    """
    import ast
    import inspect
    import textwrap

    import core.services.heartbeat_runtime as hr

    trae = ast.parse(textwrap.dedent(inspect.getsource(hr._run_heartbeat_tick_locked)))
    kald = [
        n for n in ast.walk(trae)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Name)
        and n.func.id == "_daemon_tick_with_deadline"
        and n.args
        and isinstance(n.args[0], ast.Constant)
        and n.args[0].value == "central_supervisor"
    ]
    assert kald, "hjerteslaget kalder ikke central_supervisor"
