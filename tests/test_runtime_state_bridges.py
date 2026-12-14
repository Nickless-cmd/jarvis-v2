from __future__ import annotations


def test_compass_open_loops_reach_boredom_action(isolated_runtime, monkeypatch) -> None:
    import importlib
    import core.runtime.db_cognitive as db_cognitive

    db_cognitive = importlib.reload(db_cognitive)
    db_cognitive.upsert_cognitive_compass_state(
        bearing="Close loops", rationale="test", open_loop_count=4
    )

    from core.services import boredom_engine, heartbeat_boredom_action

    seen: dict[str, int] = {}
    real_update = boredom_engine.update_boredom_state

    def observing_update(**kwargs):
        seen["open_loop_count"] = kwargs["open_loop_count"]
        return real_update(**kwargs)

    monkeypatch.setattr(boredom_engine, "update_boredom_state", observing_update)
    result = heartbeat_boredom_action.execute_boredom_update()

    assert seen["open_loop_count"] == 4
    assert result["source_open_loop_count"] == 4


def test_mood_state_creates_nonzero_signal_pressure(monkeypatch) -> None:
    from core.services import mood_oscillator, signal_pressure_accumulator as pressure

    pressure._pressures.clear()
    mood_oscillator.reset_mood_oscillator()
    monkeypatch.setattr(pressure, "insert_private_brain_record", lambda **kwargs: None)
    mood_oscillator.apply_bump(1.0, "bridge-test")

    snapshot = pressure.run_pressure_accumulator_tick()

    mood_pressure = snapshot["pressures"]["engage::mood_positive"]
    assert mood_pressure["accumulated"] > 0
    assert mood_pressure["source_signals"] == ["mood"]
