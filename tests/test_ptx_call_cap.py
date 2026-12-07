"""The per-round call cap (`_MAX_CAPABILITIES_PER_TURN`) — what actually happens to call 6 and beyond.

Drives the REAL executor and the REAL result pairing with a stubbed tool dispatcher, for 1/2/5/6/10/20
calls. Separates five different numbers that one constant conflates: calls ordered, calls the runtime may
run at once, calls the budget allows, calls actually run, and calls that end in a terminal outcome.
"""
from __future__ import annotations

import pytest

from core.services import simple_tool_executor as ex
from core.services.visible_followup_results import to_followup_results

CAP = 5


def _calls(n: int) -> list[dict]:
    # The path embeds n: the executor de-duplicates identical calls across a run, so parametrised cases must not collide.
    return [{"id": f"call_{n}_{i}", "type": "function",
             "function": {"name": "read_file", "arguments": {"path": f"/f/{n}/{i}.txt"}}} for i in range(n)]


@pytest.fixture
def ran(monkeypatch):
    seen: list[str] = []

    def fake_execute(name, arguments):
        seen.append(arguments["path"])
        return {"status": "ok", "text": f"content of {arguments['path']}"}

    import core.tools.simple_tools as st
    monkeypatch.setattr(st, "execute_tool", fake_execute)
    monkeypatch.setattr(st, "execute_tool_force", fake_execute)
    return seen


@pytest.mark.parametrize("n", [1, 2, 5, 6, 10, 20])
def test_every_call_id_gets_exactly_one_terminal_result_and_nothing_is_invented(n, ran):
    calls = _calls(n)
    results = ex._execute_simple_tool_calls(calls, run_id=f"r-cap-{n}", session_id="s-cap")

    # Calls actually run: the first CAP, in order, and nothing else.
    assert len(results) == min(n, CAP)
    assert ran == [f"/f/{n}/{i}.txt" for i in range(min(n, CAP))]

    paired = to_followup_results(calls, results, {})
    # Protocol: one result per announced id, same order, no id left dangling.
    assert [p.tool_call_id for p in paired] == [c["id"] for c in calls]
    for i, p in enumerate(paired):
        if i < CAP:
            assert p.status != "error" and f"/f/{n}/{i}.txt" in p.content
        else:
            # Never silent, never fabricated: an explicit error that says the call did not run.
            assert p.status == "error"
            assert "not executed" in p.content
            assert f"/f/{n}/{i}.txt" not in p.content  # no content invented for a call that never ran


def test_cap_is_one_number_doing_three_jobs():
    """Document, as an executable fact, that the model-facing limit and the executor slice are the same constant."""
    from core.services import visible_runs
    assert visible_runs._MAX_CAPABILITIES_PER_TURN == CAP
    from core.services.tool_concurrency import _MAX_CONCURRENCY
    # The concurrency cap is a separate number (6) and is currently HIGHER than the order cap (5): it can never bind.
    assert _MAX_CONCURRENCY == 6 and _MAX_CONCURRENCY > CAP


def test_a_nameless_call_in_the_middle_breaks_the_positional_pairing(ran):
    """Open question from phase 2a, now answered with the REAL executor + pairing.

    `_prepare_call` returns ("skip", None) for a call without a name and the executor `continue`s: no result is produced for it.
    `to_followup_results` pairs by POSITION, so the result of call 3 is bound to the id of call 2 and call 3 gets the
    'not executed' error. This is a pairing defect: terminal results exist for every id, but for the wrong ones.
    """
    calls = _calls(3)
    calls[1] = {"id": "call_nameless", "type": "function", "function": {"name": "", "arguments": {}}}
    results = ex._execute_simple_tool_calls(calls, run_id="r-nameless", session_id="s-cap")
    assert len(results) == 2                                           # no result for the nameless call
    paired = to_followup_results(calls, results, {})
    by_id = {p.tool_call_id: p for p in paired}
    assert set(by_id) == {"call_3_0", "call_nameless", "call_3_2"}     # every id is answered ...
    # ... but the content of call_3_2's result sits under call_nameless, and call_3_2 is told it was not executed:
    assert "/f/3/2.txt" in by_id["call_nameless"].content
    assert by_id["call_3_2"].status == "error" and "not executed" in by_id["call_3_2"].content
