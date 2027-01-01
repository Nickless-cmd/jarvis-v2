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
