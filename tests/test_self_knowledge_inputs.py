"""One map uses fresh, bounded inputs. The operator status view remains complete."""
from unittest.mock import Mock, call

import pytest

from core.services import non_visible_lane_execution as lane
from core.services import runtime_self_knowledge as knowledge


def test_one_snapshot_per_map_and_no_history_across_maps(isolated_runtime, monkeypatch):
    def brain(*, limit):
        return {"active": True, "record_count": 1,
                "excerpts": [{"type": "x", "focus": "current", "summary": "fresh"}]}

    caps = Mock(side_effect=[
        {"runtime_capabilities": [
            {"capability_id": "first", "runtime_status": "approval-required"},
            {"capability_id": "other", "runtime_status": "unavailable"},
        ]},
        {"runtime_capabilities": []},
    ])
    history = Mock(side_effect=brain)
    select = Mock(side_effect=[{"provider": "p", "model": "m"}, {"provider": "p", "model": "m", "active": False}])
    status = Mock(return_value={"providers": []})
    monkeypatch.setattr("core.tools.workspace_capabilities.load_workspace_capabilities", caps)
    monkeypatch.setattr("core.services.session_distillation.build_private_brain_context", history)
    monkeypatch.setattr(lane, "select_cheap_lane_target", select)
    monkeypatch.setattr(lane, "cheap_lane_status_surface", status)

    def labels(mapping):
        return {item["id"] for group in mapping.values() for item in group.get("items", [])}

    first, second = [labels(knowledge.build_runtime_self_knowledge_map()) for _ in range(2)]
    assert {"private-brain-continuity", "brain-carry:x"} <= first & second
    changing = {"capability:first", "capability-inactive:other", "internal-fallback-lane"}
    assert changing <= first and not changing.intersection(second)
    assert history.call_args_list == [call(limit=4)] * 2
    assert caps.call_count == 2
    assert select.call_args_list == [call(persist_trace=False)] * 2
    status.assert_not_called()


@pytest.mark.parametrize("target, available", [
    ({"provider": "p", "model": "m"}, True),
    ({"provider": "p", "model": "m", "active": False}, False),
    ({"provider": "", "model": "m"}, False),
    ({"provider": "p", "model": "  "}, False), ({}, False),
])
def test_readiness_matches_full_status_without_building_operator_view(monkeypatch, target, available):
    status = Mock(return_value={"provider_count": 1, "providers": [{"provider": "p"}]})
    monkeypatch.setattr(lane, "select_cheap_lane_target", Mock(return_value=target))
    monkeypatch.setattr(lane, "cheap_lane_status_surface", status)
    assert lane.cheap_lane_can_execute() is available
    status.assert_not_called()
    full = lane.cheap_lane_execution_truth()
    status.assert_called_once_with()
    assert full["can_execute"] is available
    assert full["provider_count"] == 1 and full["providers"] == [{"provider": "p"}]


def test_transient_failure_can_retry_for_the_second_consumer(isolated_runtime, monkeypatch):
    caps = Mock(side_effect=[OSError("unavailable"), {"runtime_capabilities": [
        {"capability_id": "retry", "runtime_status": "unavailable"},
    ]}])
    monkeypatch.setattr("core.tools.workspace_capabilities.load_workspace_capabilities", caps)
    monkeypatch.setattr(lane, "select_cheap_lane_target", Mock(return_value={}))
    mapping = knowledge.build_runtime_self_knowledge_map()
    assert any(i["id"] == "capability-inactive:retry" for i in mapping["unavailable_or_inactive"]["items"])
    assert caps.call_count == 2
