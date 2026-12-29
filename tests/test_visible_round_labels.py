"""En baggrundstråd kan levere en etiket flere runder efter det oprindelige kald."""
import pytest

from core.services import visible_run_trace as trace
from core.services.visible_round_identity import round_key
from core.services.visible_turn_accumulator import TurnAccumulator


@pytest.mark.parametrize("protocol", [False, True])
def test_reversed_labels_and_replay_stay_in_their_round(monkeypatch, protocol):
    run = "visible-56"
    monkeypatch.setattr(trace, "_etiket", lambda tools, goal, own: goal)
    monkeypatch.setattr(trace, "_tanke_resume", lambda thought, goal: thought)
    monkeypatch.setattr(trace.event_bus, "publish", lambda *args: None)
    turn = TurnAccumulator(content_protocol=protocol)
    for n in (1, 2, 3):
        turn.begin_round(round_key(run, n))
    for n in (2, 1, 2):
        worker = trace.udsend_runde_etiket(
            run_id=run, round_num=n, vaerktoejer=[{"id": "same", "name": "read_file", "input": {}}],
            hensigt=f"label {n}", tanke=f"thought {n}",
        )
        worker.join(timeout=3)
    events = trace.hoest_etiketter(run, turn)
    trace.ryd_ventende(run)
    assert [event.get("round_key") for event in events] == [round_key(run, n) for n in (2, 1, 2)]
    labels = [b for b in turn.build_blocks("done") if b["type"] == "tool_use_summary"]
    assert [(b["round_key"], b["summary"], b["thinking_summary"]) for b in labels] == [
        (round_key(run, n), f"label {n}", f"thought {n}") for n in (2, 1)]


def test_unkeyed_summary_never_inherits_current_round():
    turn = TurnAccumulator()
    turn.begin_round("r:round:5")
    label = {"tool_use_ids": ["one"], "etiket": "Legacy"}
    turn.add_round_label(label)
    turn.add_round_label(label)
    assert turn.round_labels == [{"type": "tool_use_summary", "summary": "Legacy", "preceding_tool_use_ids": ["one"]}]
