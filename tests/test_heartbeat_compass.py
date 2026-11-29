from pathlib import Path

from core.services import compass_engine, heartbeat_runtime, loop_runtime


def test_update_compass_receives_active_attention_loops(monkeypatch) -> None:
    active = {
        "loop_id": "open-loop:active",
        "title": "Active loop",
        "runtime_status": "active",
    }
    monkeypatch.setattr(
        loop_runtime,
        "build_loop_runtime_surface",
        lambda: {
            "items": [
                active,
                {
                    "loop_id": "open-loop:standby",
                    "title": "Standby loop",
                    "runtime_status": "standby",
                },
            ],
            "summary": {"active_count": 1, "loop_count": 2},
            "freshness": {"state": "fresh"},
        },
    )
    received: list[list[dict]] = []

    def _update(*, open_loops, recent_decisions=None):
        received.append(open_loops)
        return {"bearing": "Active loop"}

    monkeypatch.setattr(compass_engine, "maybe_update_compass", _update)

    result = heartbeat_runtime._execute_heartbeat_internal_action(
        action_type="update_compass",
        tick_id="tick-compass",
        workspace_dir=Path("."),
    )

    assert result["status"] == "executed"
    assert received == [[active]]


def test_update_compass_does_not_turn_missing_items_into_clean_slate(monkeypatch) -> None:
    monkeypatch.setattr(
        loop_runtime,
        "build_loop_runtime_surface",
        lambda: {
            "summary": {"active_count": 4, "loop_count": 4},
            "freshness": {"state": "fresh"},
        },
    )
    calls = []
    monkeypatch.setattr(
        compass_engine,
        "maybe_update_compass",
        lambda **kwargs: calls.append(kwargs),
    )

    result = heartbeat_runtime._execute_heartbeat_internal_action(
        action_type="update_compass",
        tick_id="tick-missing-compass",
        workspace_dir=Path("."),
    )

    assert result["status"] == "blocked"
    assert result["blocked_reason"] == "compass-loop-surface-unavailable"
    assert calls == []


def test_update_compass_treats_explicit_empty_items_as_measured_absence(monkeypatch) -> None:
    monkeypatch.setattr(
        loop_runtime,
        "build_loop_runtime_surface",
        lambda: {
            "items": [],
            "summary": {"active_count": 0, "loop_count": 0},
            "freshness": {"state": "fresh"},
        },
    )
    calls = []
    monkeypatch.setattr(
        compass_engine,
        "maybe_update_compass",
        lambda **kwargs: calls.append(kwargs),
    )

    result = heartbeat_runtime._execute_heartbeat_internal_action(
        action_type="update_compass",
        tick_id="tick-empty-compass",
        workspace_dir=Path("."),
    )

    assert result["status"] == "executed"
    assert calls == [{"open_loops": []}]
