"""Wire lifecycle boundaries are independent of model/run completion."""
import json

from core.services.visible_run_wire import _sse, round_complete


def test_round_complete_preserves_parallel_call_identity():
    frame = round_complete("r", [{"id": "a"}, {"id": "b"}])
    assert frame.startswith("event: round_complete\n")
    assert json.loads(frame.split("data: ")[1]) == {
        "run_id": "r", "round_id": "a", "tool_use_ids": ["a", "b"],
    }


def test_sse_compatibility():
    assert _sse("delta", {"delta": "æ"}) == 'event: delta\ndata: {"delta": "æ"}\n\n'
