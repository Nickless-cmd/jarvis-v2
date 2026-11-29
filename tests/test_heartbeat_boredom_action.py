"""Boredom action reports the source counts it actually used.

``source_open_loop_count`` exists so a boredom value of 0 can be told apart
from "the compass source was unavailable": a broken bridge must not look like
a calm mind.
"""
from __future__ import annotations

import core.runtime.db as db
import core.services.boredom_engine as boredom_engine
from core.services import heartbeat_boredom_action as module


def test_compass_open_loop_count_is_reported_as_source(monkeypatch) -> None:
    monkeypatch.setattr(
        db, "get_latest_cognitive_compass_state", lambda: {"open_loop_count": 7}
    )
    monkeypatch.setattr(
        boredom_engine,
        "update_boredom_state",
        lambda **kwargs: {
            "boredom": 0.2,
            "open_loop_count": kwargs.get("open_loop_count"),
        },
    )

    result = module.execute_boredom_update()

    assert result["source_open_loop_count"] == 7
    assert result["open_loop_count"] == 7


def test_unavailable_compass_degrades_to_zero_without_raising(monkeypatch) -> None:
    def _boom() -> dict:
        raise RuntimeError("compass nede")

    monkeypatch.setattr(db, "get_latest_cognitive_compass_state", _boom)
    monkeypatch.setattr(
        boredom_engine, "update_boredom_state", lambda **_kw: {"boredom": 0.0}
    )

    result = module.execute_boredom_update()

    assert result["source_open_loop_count"] == 0
