"""A rejected proposal is not work, even if a different round reused its ID."""
from types import SimpleNamespace

from core.services.visible_turn_accumulator import TurnAccumulator


def test_rejection_does_not_hide_previous_or_settled_calls():
    turn = TurnAccumulator(content_protocol=True)
    for n in (1, 2):
        turn.begin_round(f"run:round:{n}")
        turn.note_tool({"name": "read_file", "id": "same"})
    turn.note_tool({"name": "read_file", "id": "done"})
    turn.add_tools([{"name": "read_file", "id": "done"}],
                   [SimpleNamespace(tool_call_id="done", tool_name="read_file", content="ok", status="ok")])
    turn.reject_announcements([{"id": "same"}, {"id": "done"}])
    calls = [(b["round_key"], b["id"]) for b in turn.build_blocks("done") if b["type"] == "tool_use"]
    assert calls == [("run:round:1", "same"), ("run:round:2", "done")]
