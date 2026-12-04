"""Direct unit tests for extracted `core/services/side_task_tools.py`."""
from __future__ import annotations

from core.services import side_task_tools, side_tasks


def test_reexports_match_extracted_module_identically() -> None:
    for name in (
        "SIDE_TASK_TOOL_DEFINITIONS",
        "_exec_flag_side_task",
        "_exec_list_side_tasks",
        "_exec_dismiss_side_task",
        "_exec_activate_side_task",
        "_exec_update_side_task",
        "_exec_snooze_side_task",
        "_exec_wake_side_task",
    ):
        assert getattr(side_tasks, name) is getattr(side_task_tools, name)


def test_tool_definitions_cover_expected_tool_names() -> None:
    names = [d["function"]["name"] for d in side_task_tools.SIDE_TASK_TOOL_DEFINITIONS]
    assert names == [
        "flag_side_task",
        "list_side_tasks",
        "update_side_task",
        "dismiss_side_task",
        "activate_side_task",
        "snooze_side_task",
        "wake_side_task",
    ]


def test_exec_dismiss_and_activate_and_update_refuse_invalid_inputs() -> None:
    assert side_task_tools._exec_dismiss_side_task({"side_task_id": "side-1", "decision": "running"})["status"] == "error"
    assert side_task_tools._exec_activate_side_task({"side_task_id": "side-1", "status": "completed"})["status"] == "error"
    assert side_task_tools._exec_update_side_task({"side_task_id": "side-1"})["status"] == "error"
