"""Værktøjsstatus -> afregningsudfald (`afregnings_udfald_for_status`)."""
from __future__ import annotations

import sqlite3

import pytest

from core.services import execution_budget as eb

_OK = ("ok", "executed", "nochange", "filed", "created")
_AFVIST = (
    "rejected", "guard_blocked", "gate_blocked", "gated", "disabled",
    "skipped", "no_repo", "mangler_input", "no_key",
)
_UKENDT = (
    "timeout", "unconfirmed", "pending", "queued", "runnable",
    "unavailable", "empty", "something_weird", "",
)
_FORVENTET = {
    **dict.fromkeys(_OK, "ok"),
    **dict.fromkeys(_AFVIST, "rejected_before_execution"),
    **dict.fromkeys(_UKENDT, "unknown_outcome"),
    "failed": "error",
    "error": "error",
    "blocked": "blocked",
    "approval_needed": "approval_needed",
    "approval_requested": "approval_needed",
    "partial": "partial",
}


@pytest.fixture(autouse=True)
def _isoleret_db(tmp_path, monkeypatch):
    """Aldrig den levende drifts-DB."""
    db = tmp_path / "budget.db"

    def _conn():
        c = sqlite3.connect(str(db))
        c.execute("PRAGMA busy_timeout = 5000")
        return c

    monkeypatch.setattr(eb, "_conn", _conn)


def _dispatched(call_id: str = "c1", round_key: str = "r1") -> bool:
    eb.aabn_runde("run", round_key, bestilt=1)
    if not eb.reserver("run", round_key, call_id,
                       operation_key="op", effect_class="read_only"):
        return False
    assert eb.noter_dispatch("run", round_key, call_id)
    return True


def _raekke() -> tuple[int, str]:
    with eb._conn() as conn:
        return conn.execute(
            "SELECT settled, outcome_state FROM execution_budget_calls "
            "WHERE call_id = 'c1'"
        ).fetchone()


@pytest.mark.parametrize("status,udfald", sorted(_FORVENTET.items()))
def test_status_mappes(status, udfald):
    assert eb.afregnings_udfald_for_status(status) == udfald


def test_gyldige_udfald_passerer_uaendret():
    for udfald in eb._GYLDIGE_AFREGNINGS_UDFALD:
        assert eb.afregnings_udfald_for_status(udfald) == udfald


@pytest.mark.parametrize("status", sorted(_FORVENTET))
def test_afregn_med_mappet_status(status):
    assert _dispatched()
    udfald = eb.afregnings_udfald_for_status(status)
    uafklaret = udfald in ("unknown_outcome", "partial")
    assert eb.afregn("run", "r1", call_id="c1", udfald=udfald) is not uafklaret
    assert _raekke() == (0 if uafklaret else 1, udfald)


def test_nochange_afregnes_og_samme_kald_kan_gentages():
    """git_actions' `nochange` gav ValueError og en hængende række."""
    assert _dispatched()
    udfald = eb.afregnings_udfald_for_status("nochange")
    assert eb.afregn("run", "r1", call_id="c1", udfald=udfald) is True
    assert _raekke() == (1, "ok")
    assert _dispatched("c2", "r2"), "en vellykket afregning må ikke spærre gentagelse"


def test_approval_requested_afregnes_og_blokerer_ikke_operationen():
    """En ren godkendelsesanmodning er ikke et ukendt udfald (asg-c3cf41ef513a4a3f)."""
    assert _dispatched()
    udfald = eb.afregnings_udfald_for_status("approval_requested")
    assert eb.afregn("run", "r1", call_id="c1", udfald=udfald)
    assert _raekke()[0] == 1
    assert eb.operation_tilstand("run", operation_key="op")["uafklaret_ukendt"] is False
