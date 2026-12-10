"""Persistens af ventetilstanden for en Routine-occurrence."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest


def test_since_flytter_sig_kun_naar_tilstand_eller_grund_skifter(isolated_runtime):
    from core.runtime import db_routine_activation as activation

    start = datetime(2026, 12, 10, 8, 0, tzinfo=UTC)
    later = start + timedelta(minutes=5)
    busy = {"state": "waiting_presence", "reason_code": "busy"}
    activation.record_activation("run-1", now=start, **busy)
    activation.record_activation("run-1", now=later, **busy)
    row = activation.get_activation("run-1")
    assert row["since"] == start.isoformat()
    assert row["last_checked_at"] == later.isoformat()

    activation.record_activation(
        "run-1", state="waiting_presence", reason_code="unknown", now=later,
    )
    assert activation.get_activation("run-1")["since"] == later.isoformat()

    activation.clear_activation("run-1")
    assert activation.get_activation("run-1") is None


def test_ukendt_tilstand_afvises_uden_at_skrive(isolated_runtime):
    from core.runtime import db_routine_activation as activation

    with pytest.raises(ValueError):
        activation.record_activation("run-2", state="ready_maybe")
    assert activation.get_activation("run-2") is None
