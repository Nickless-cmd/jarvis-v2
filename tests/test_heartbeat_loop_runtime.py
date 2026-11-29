import pytest

from core.services.heartbeat_loop_runtime import (
    LoopRuntimeSurfaceUnavailable,
    active_attention_loops,
)


def test_missing_items_is_unavailable_not_empty() -> None:
    with pytest.raises(LoopRuntimeSurfaceUnavailable):
        active_attention_loops({"summary": {}})


def test_non_list_items_is_unavailable() -> None:
    with pytest.raises(LoopRuntimeSurfaceUnavailable):
        active_attention_loops({"items": None})


def test_explicit_empty_is_measured_absence() -> None:
    assert active_attention_loops({"items": []}) == []


def test_filters_to_active_only() -> None:
    active = {"runtime_status": "active"}
    got = active_attention_loops({"items": [active, {"runtime_status": "standby"}]})
    assert got == [active]
