"""Regressioner for rundeidentitet når en tur genåbnes."""
from types import SimpleNamespace

import pytest

from core.services.visible_content_phases import WorkContentProjection
from core.services.visible_turn_accumulator import TurnAccumulator
from core.services.visible_turn_blocks import _build_turn_blocks


@pytest.mark.parametrize("protocol, announce", [(False, False), (False, True), (True, False), (True, True)])
def test_saved_turn_keeps_each_attempt_and_its_status(protocol, announce):
    turn = TurnAccumulator(content_protocol=protocol)
    for key, status in [("r0", "error"), ("r1", "ok")]:
        turn.begin_round(key)
        call = {"id": "same", "function": {"name": "bash", "arguments": {"command": key}}}
        if announce:
            turn.note_tool(call)
        result = SimpleNamespace(tool_call_id="same", tool_name="bash", status=status, content=key)
        turn.add_tools([call], [result])
        turn.add_tools([call], [result])
    blocks = turn.build_blocks("Done")
    assert [(b["round_key"], b["input"]["command"]) for b in blocks if b["type"] == "tool_use"] == [
        ("r0", "r0"), ("r1", "r1")]
    assert [(b["round_key"], b["content"], b["status"]) for b in blocks if b["type"] == "tool_result"] == [
        ("r0", "r0", "error"), ("r1", "r1", "done")]
    if not protocol:
        assert [b["status"] for b in blocks if b["type"] == "progress"] == ["error", "done"]


def test_repeated_id_does_not_copy_the_second_card_to_the_first_result():
    turn = TurnAccumulator()
    for key in ["r0", "r1"]:
        turn.tool_calls.append({"id": "same", "round_key": key, "name": "run_code"})
        turn.tool_results.append({"tool_use_id": "same", "round_key": key, "ptc_children": [key]})
    turn.tool_results[1]["registered_card"] = {"text": "only second"}
    first, second = [b for b in turn.build_blocks("") if b["type"] == "tool_result"]
    assert "registered_card" not in first
    assert second["registered_card"]["text"] == "only second"
    assert [first["ptc_children"], second["ptc_children"]] == [["r0"], ["r1"]]


def test_projection_late_result_does_not_move_to_active_round():
    projection = WorkContentProjection()
    projection.round_key = "r1"
    for key in ["r1", "r0", "r0"]:
        projection.settle_tools([], [{"tool_use_id": "same", "round_key": key, "content": key}])
    assert [(b["round_key"], b["content"]) for b in projection.snapshot()] == [("r1", "r1"), ("r0", "r0")]


def test_unkeyed_legacy_result_needs_a_unique_match_and_cannot_override_a_key():
    def results(keys, result_key):
        blocks = _build_turn_blocks(
            text="", tool_calls=[{"id": "same", "round_key": k} for k in keys],
            tool_results=[{"tool_use_id": "same", "round_key": result_key, "content": "ok"}],
        )
        return [b["content"] for b in blocks if b["type"] == "tool_result"]

    assert results(["r0"], None) == ["ok"]
    assert results([None], "r1") == ["ok"]
    assert results(["r0"], "r1") == []
    assert results(["r0", "r1"], None) == []
    assert results([None, "r1"], None) == []
    assert results(["r0", "r1"], "r1") == ["ok"]
