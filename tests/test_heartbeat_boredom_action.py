"""Boredom action reports the source counts it actually used.

``source_open_loop_count`` exists so a boredom value of 0 can be told apart
from "the compass source was unavailable": a broken bridge must not look like
a calm mind.
"""
from __future__ import annotations

import pytest

import core.runtime.db as db
import core.services.boredom_engine as boredom_engine
from core.services import heartbeat_boredom_action as module


@pytest.fixture(autouse=True)
def _fresh_boredom_state():
    boredom_engine.reset_boredom_state()
    yield
    boredom_engine.reset_boredom_state()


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


def test_unavailable_compass_is_unknown_not_zero(monkeypatch) -> None:
    def _boom() -> dict:
        raise RuntimeError("compass nede")

    monkeypatch.setattr(db, "get_latest_cognitive_compass_state", _boom)
    monkeypatch.setattr(
        boredom_engine, "update_boredom_state", lambda **_kw: {"boredom": 0.0}
    )

    result = module.execute_boredom_update()

    assert result["source_open_loop_count"] is None


# --- idle-kilden: regression mod brudt import (chat_session_manager fandtes ikke) ---
import importlib
import inspect
import logging
from datetime import UTC, datetime, timedelta


def test_import_targets_exist() -> None:
    """Hver import i modulet skal pege på et eksisterende modul OG symbol."""
    import ast

    tree = ast.parse(inspect.getsource(module))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("core."):
            mod = importlib.import_module(node.module)
            for alias in node.names:
                assert hasattr(mod, alias.name), f"{node.module}.{alias.name} findes ikke"


def test_idle_hours_uses_real_session_source(monkeypatch) -> None:
    import core.services.chat_sessions as cs

    old = (datetime.now(UTC) - timedelta(hours=5)).isoformat()
    monkeypatch.setattr(cs, "list_chat_sessions", lambda: [{"updated_at": old}])
    monkeypatch.setattr(db, "get_latest_cognitive_compass_state", lambda: None)
    seen = {}
    monkeypatch.setattr(
        boredom_engine, "update_boredom_state", lambda **kw: seen.update(kw) or {}
    )
    result = module.execute_boredom_update()
    assert 4.9 < seen["idle_hours"] < 5.1
    assert result["idle_hours_available"] is True


def test_unreadable_idle_source_is_marked_unavailable_and_logged(monkeypatch, caplog) -> None:
    import core.services.chat_sessions as cs

    def _boom():
        raise RuntimeError("db nede")

    monkeypatch.setattr(cs, "list_chat_sessions", _boom)
    monkeypatch.setattr(db, "get_latest_cognitive_compass_state", lambda: None)
    monkeypatch.setattr(boredom_engine, "update_boredom_state", lambda **_k: {})
    with caplog.at_level(logging.ERROR):
        result = module.execute_boredom_update()
    assert result["idle_hours_available"] is False
    assert result["source_idle_hours"] is None
    assert any("UNAVAILABLE" in r.message for r in caplog.records)


def test_latest_session_is_max_not_first() -> None:
    now = datetime.now(UTC)
    sessions = [
        {"updated_at": (now - timedelta(hours=30)).isoformat()},  # pinned, gammel
        {"updated_at": (now - timedelta(hours=1)).isoformat()},
    ]
    assert 0.9 < module._idle_hours_from_sessions(sessions, now) < 1.1
    assert module._idle_hours_from_sessions([], now) is None


def test_pressure_and_compass_import_targets_exist() -> None:
    from core.services import mood_oscillator
    import core.runtime.db as rdb

    assert callable(mood_oscillator.build_mood_oscillator_surface)
    assert callable(rdb.get_latest_cognitive_compass_state)


# --- None-semantik: ukendt er ikke målt nul ---
def _restlessness(**kw) -> float:
    return boredom_engine.update_boredom_state(**kw)["restlessness"]


def test_none_idle_hours_adds_no_idle_contribution() -> None:
    # open_loop_count=3 isolerer idle-leddet; None == ingen bidrag
    assert _restlessness(idle_hours=None, open_loop_count=3) == 0.0
    assert _restlessness(idle_hours=6, open_loop_count=3) == 0.4  # min(0.4, 6/12)


def test_none_open_loop_count_adds_no_plus_point_one() -> None:
    assert _restlessness(idle_hours=None, open_loop_count=None) == 0.0
    assert _restlessness(idle_hours=None, open_loop_count=0) == 0.1


def test_concrete_idle_hours_keeps_its_contribution() -> None:
    assert _restlessness(idle_hours=5, open_loop_count=2) == 0.4  # min(0.4, 5/12)
    assert _restlessness(idle_hours=3, open_loop_count=2) == 0.25


def test_action_passes_none_through_to_engine(monkeypatch) -> None:
    import core.services.chat_sessions as cs

    monkeypatch.setattr(cs, "list_chat_sessions", lambda: [])
    monkeypatch.setattr(db, "get_latest_cognitive_compass_state", lambda: None)
    seen = {}
    monkeypatch.setattr(
        boredom_engine, "update_boredom_state", lambda **kw: seen.update(kw) or {}
    )
    result = module.execute_boredom_update()
    assert seen["idle_hours"] is None
    assert seen["open_loop_count"] is None
    assert set(seen["unavailable"]) == {"idle_hours", "open_loop_count"}
    assert result["idle_hours_available"] is False


def test_none_sources_invalidate_previous_values(monkeypatch) -> None:
    import core.services.chat_sessions as cs

    boredom_engine.update_boredom_state(
        idle_hours=9.0,
        open_loop_count=4,
        source="heartbeat_boredom_action",
    )
    monkeypatch.setattr(cs, "list_chat_sessions", lambda: [])
    monkeypatch.setattr(db, "get_latest_cognitive_compass_state", lambda: None)

    result = module.execute_boredom_update()

    for name in ("idle_hours", "open_loop_count"):
        assert result["fields"][name]["unavailable"]
        assert result["fields"][name]["stale"]


def test_one_invalid_timestamp_does_not_poison_the_rest(caplog) -> None:
    now = datetime.now(UTC)
    sessions = [
        {"id": "bad", "updated_at": "ikke-en-dato"},
        {"id": "ok", "updated_at": (now - timedelta(hours=3)).isoformat()},
    ]
    with caplog.at_level(logging.WARNING):
        idle = module._idle_hours_from_sessions(sessions, now)
    assert 2.9 < idle < 3.1
    assert any("unparseable" in r.message for r in caplog.records)
    assert module._idle_hours_from_sessions([{"updated_at": "x"}], now) is None


def test_failed_idle_source_invalidates_previous_value(monkeypatch) -> None:
    import core.services.chat_sessions as cs

    boredom_engine.update_boredom_state(idle_hours=9.0, source="heartbeat_boredom_action")
    monkeypatch.setattr(db, "get_latest_cognitive_compass_state", lambda: None)

    def boom():
        raise RuntimeError("sessions down")
    monkeypatch.setattr(cs, "list_chat_sessions", boom)
    result = module.execute_boredom_update()
    assert result["idle_hours_available"] is False
    f = result["fields"]["idle_hours"]
    assert f["unavailable"] and f["stale"]
    assert result["restlessness"] == 0.0
