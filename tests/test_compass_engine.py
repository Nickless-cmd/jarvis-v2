from core.services import compass_engine


def _capture_update(monkeypatch, loops):
    captured = {}
    monkeypatch.setattr(
        compass_engine, "get_latest_cognitive_compass_state", lambda: None
    )
    monkeypatch.setattr(
        compass_engine,
        "upsert_cognitive_compass_state",
        lambda **kwargs: captured.update(kwargs) or dict(kwargs),
    )
    monkeypatch.setattr(compass_engine.event_bus, "publish", lambda *_a, **_k: None)
    compass_engine.maybe_update_compass(open_loops=loops)
    return captured


def test_compass_names_its_attention_scope_when_no_active_items(monkeypatch) -> None:
    update = _capture_update(monkeypatch, [])

    assert "opmærksomhedsfladen" in update["bearing"]
    assert update["open_loop_count"] == 0


def test_compass_names_prioritized_population_instead_of_global_truth(monkeypatch) -> None:
    loops = [
        {"title": f"Loop {index}", "runtime_status": "active"}
        for index in range(6)
    ]
    update = _capture_update(monkeypatch, loops)

    assert "prioriterede aktive loops" in update["bearing"]
    assert update["open_loop_count"] == 6
