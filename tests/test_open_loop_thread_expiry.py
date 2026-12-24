"""Forfaldet skal ogsaa se traade uden aktivt signal.

Maalt 24/12-2026: 300 aabne traade i ``runtime_thread_registry`` med 0 aktive
signaler naaede loftet ``MAX_ACTIVE_OPEN_LOOPS``, saa al ny autonomi blev
afvist med ``OpenLoopLimitReached``. Forfaldet loeb kun over signal-raekker og
kunne derfor aldrig udloebe en traad hvis signal aldrig blev skrevet.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from core.runtime import db_runtime_executive_signals as registry
from core.runtime import db_runtime_open_loop_threads as thread_store


def _open_thread_without_signal(*, name: str, age_days: int) -> dict:
    opened = datetime.now(UTC) - timedelta(days=age_days)
    return thread_store.declare_runtime_thread(
        name=name,
        declared_by="jarvis",
        opened_at=opened.isoformat(),
        opened_in_run_id="run-old",
    )


def test_open_thread_without_signal_expires_after_the_inactivity_window(
    isolated_runtime,
) -> None:
    tracking = isolated_runtime.open_loop_tracking
    thread = _open_thread_without_signal(name="Traad uden signal", age_days=20)

    result = tracking.refresh_runtime_open_loop_signal_statuses()

    row = registry.get_runtime_thread(thread["thread_id"])
    assert result["expired_threads"] == 1
    assert row is not None and row["status"] == "expired"


def test_fresh_thread_without_signal_is_left_open(isolated_runtime) -> None:
    tracking = isolated_runtime.open_loop_tracking
    thread = _open_thread_without_signal(name="Frisk traad uden signal", age_days=1)

    result = tracking.refresh_runtime_open_loop_signal_statuses()

    row = registry.get_runtime_thread(thread["thread_id"])
    assert result["expired_threads"] == 0
    assert row is not None and row["status"] == "open"


def test_thread_with_an_active_signal_is_not_expired(isolated_runtime) -> None:
    tracking = isolated_runtime.open_loop_tracking
    declared = tracking.declare_open_loop_thread(
        name="Traad med aktivt signal",
        declared_by="jarvis",
        run_id="run-A",
        session_id="s1",
    )
    thread_id = declared["thread"]["thread_id"]

    result = tracking.refresh_runtime_open_loop_signal_statuses()

    row = registry.get_runtime_thread(thread_id)
    assert result["expired_threads"] == 0
    assert row is not None and row["status"] == "open"
