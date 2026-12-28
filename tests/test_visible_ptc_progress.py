"""One real dispatch + translator path. No tool or model access."""
import asyncio
import json
import sqlite3
import threading
from types import SimpleNamespace

import pytest

from core.services import execution_budget as eb
from core.services import ptc_dispatch as pd
from core.services.ptc_bridge import Call
from core.services.visible_run_wire import _sse
from core.services.visible_runs_sse_v2 import translate_to_v2
from core.services.visible_tool_exec import run_tool_batch
from core.tools.tool_execution_gateway import mark_dispatched


@pytest.mark.parametrize("protocol", [True, False])
def test_observed_children_only_on_single_wrapper(tmp_path, monkeypatch, isolated_runtime, protocol):
    _roundtrip(tmp_path, monkeypatch, protocol)


def test_owner_previews_live_and_stored_once(tmp_path, monkeypatch, isolated_runtime):
    _roundtrip(tmp_path, monkeypatch, True, owner=True)


def _roundtrip(tmp_path, monkeypatch, protocol, owner=False):
    from core.services import chat_sessions
    from core.services.tool_client_projection import project_historical_session
    from core.services.visible_followup_results import med_react_nudge, to_followup_results
    from core.services.visible_runs_outcomes import _persist_session_assistant_message
    from core.services.visible_turn_accumulator import TurnAccumulator
    from core.tools import simple_tools

    sid = chat_sessions.create_chat_session(title="PTC")["id"]
    run = SimpleNamespace(run_id="r", session_id=sid, model="test", provider="test", user_id="test", origin="interactive",
                          autonomous=False, local_tool_exec=False, trust_all=False, user_message="")
    key = "r:round:0"
    monkeypatch.setattr(eb, "_conn", lambda: sqlite3.connect(str(tmp_path / "budget.db")))
    monkeypatch.setattr(eb, "haarde_graenser", lambda: eb.Graenser(
        max_dispatched=20, max_concurrent=8, max_attempts=10, max_seconds=0.0))
    monkeypatch.setattr(pd, "_forudsaetning_afvisning", lambda *_: "")
    monkeypatch.setattr("core.tools.tool_scoping.is_tool_allowed", lambda **_: True)
    executed = []
    observed_while_running = threading.Event()
    real_gateway = simple_tools.execute_tool

    def read_stub(args):
        executed.append(args["path"])
        if args["path"] == "private-2":
            assert observed_while_running.wait(timeout=2)
        return {"status": "ok", "content": "file text" if owner else "private result", "hidden": "PRIVATE"}

    monkeypatch.setitem(simple_tools._TOOL_HANDLERS, "read_file", read_stub)

    def gateway(name, args):
        if args["path"] == "private-1":
            return {"status": "denied", "error": "private rejection"}
        outcome = real_gateway(name, args)
        if args["path"] == "private-3":
            mark_dispatched(name)  # a duplicate mark cannot create another row
            raise TimeoutError("private timeout")
        return outcome

    def wrapper(name, args, **kw):
        assert name == "run_code"
        ctx = pd.for_run(run_id="r", session_id=sid, round_key=key,
                         parent_call_id=args["_runtime_tool_use_id"], role="owner" if owner else "")
        call = pd.build_dispatch(ctx, execute=gateway)
        assert not call(Call(1, "read_file", {"path": "private-1"})).ok
        assert call(Call(2, "read_file", {"path": "private-2"})).ok
        with pytest.raises(TimeoutError):
            call(Call(3, "read_file", {"path": "private-3"}))
        return {"status": "ok"}

    monkeypatch.setattr(simple_tools, "execute_tool", wrapper)
    monkeypatch.setattr(simple_tools, "execute_tool_force", wrapper)

    out = {}
    calls = [{"id": "batch", "function": {"name": "run_code", "arguments": {
        "description": "Læser data", "code": "inspect(1)"}}}]

    async def frames():
        yield _sse("round_start", {"run_id": "r", "round_key": key, "round_index": 0})
        async for frame in run_tool_batch(
            calls, run=run, loop=asyncio.get_running_loop(), tool_scope="", step_counter=0,
            heartbeat_interval_s=0.2, heartbeat_phase="agentic_tools", out=out, round_key=key,
        ):
            yield frame
        yield _sse("done", {"run_id": "r", "status": "completed"})

    async def collect():
        events = []
        async for f in translate_to_v2(frames(), run_id="r", session_id=sid):
            if "data: " not in f:
                continue
            event = json.loads(f.split("data: ", 1)[1])
            events.append(event)
            if event.get("kind") == "ptc_subcall" and event["payload"]["seq"] == 2:
                if event["payload"]["status"] == "running":
                    observed_while_running.set()
        return events

    stream = asyncio.run(collect())
    assert executed == ["private-2", "private-3"]
    assert [b["content_block"]["id"] for b in stream
            if b.get("content_block", {}).get("type") == "tool_use"] == ["batch"]
    children = [b["payload"] for b in stream if b.get("kind") == "ptc_subcall"]
    assert [(p["seq"], p["status"]) for p in children] == [
        (2, "running"), (2, "done"), (3, "running"), (3, "unknown")]
    terminal_rows = [{k: p[k] for k in ("tool_use_id", "seq", "tool", "detail", "status", "duration_ms",
                                       "command_preview", "output_preview") if k in p}
                     for p in children if p["status"] != "running"]
    for item in children:
        if owner:
            assert item.pop("command_preview") == f"read_file private-{item['seq']}"
            if item["status"] == "done":
                assert item.pop("output_preview") == "file text"
        terminal = item["status"] != "running"
        duration = item.pop("duration_ms", None)
        assert (isinstance(duration, int) and duration >= 0) if terminal else duration is None
        assert item == {"run_id": "r", "round_key": key, "parent_tool_use_id": "batch",
                        "tool_use_id": f"batch-{item['seq']}", "seq": item["seq"],
                        "status": item["status"], "tool": "read_file", "detail": "Læser fil"}

    def history(results, round_key=key):
        turn = TurnAccumulator(content_protocol=protocol)
        turn.begin_round(round_key)
        turn.add_tools(calls, results)
        turn.add_tools(calls, results)
        if protocol:
            turn.add_delivery_text("Færdig.")
        return turn.build_blocks("Færdig.")

    results = out["results"]

    def followup(batch, run_id="r", session_id=sid):
        return to_followup_results(calls, batch, {}, source_run_id=run_id, source_session_id=session_id)

    settled = followup(results)
    assert "ptc_children" not in json.dumps(results)
    for blocks in (
        history(followup(results, run_id="other")),
        history(followup(results, session_id="other")),
        history(settled, "r:round:1"),
        history(med_react_nudge(settled)),
        history(followup([{**results[0], "ptc_children": terminal_rows}])),
    ):
        assert "ptc_children" not in json.dumps(blocks)
    with monkeypatch.context() as guarded:
        guarded.setattr("core.services.tool_client_projection._enabled", lambda: True)
        assert "ptc_children" not in json.dumps(history(settled))

    _persist_session_assistant_message(run, "Færdig.", blocks=history(settled))
    session = chat_sessions.get_chat_session(sid)
    assert "ptc_children" not in json.dumps(project_historical_session(session, session_id=sid))
    messages = session["messages"]
    assert len(messages) == 1 and messages[0]["role"] == "assistant"
    restored = messages[0]["content_json"]
    if owner:
        assert "PRIVATE" not in json.dumps(restored)
        assert json.dumps(restored).count("file text") == 1
    else:
        assert "private" not in json.dumps(restored)
    assert [b["id"] for b in restored if b["type"] == "tool_use"] == ["batch"]
    assert [(b["tool_use_id"], b.get("ptc_children")) for b in restored if b["type"] == "tool_result"] == [
        ("batch", terminal_rows)]
    return restored


def test_worker_identity_and_observed_start_are_both_required():
    from contextvars import copy_context
    from core.services.tool_execution_trace import bind_execution
    from core.services.visible_ptc_progress import PtcWave, bind_child

    with bind_execution("batch", None, run_id="run", session_id="s", tool_name="run_code"):
        worker = copy_context()
    wave = PtcWave(worker, "run", "s", "run:round:4", {"batch", "other"})
    binding = dict(run_id="run", session_id="s", round_key="run:round:ptc", parent_call_id="batch")
    for patch in ({"run_id": "wrong"}, {"session_id": "wrong"}, {"round_key": "run:round:1"},
                  {"parent_call_id": "other"}):
        ctx = pd.for_run(**{**binding, **patch})
        assert bind_child(worker.copy(), ctx, "child", 1, "read_file") is None
    observed = bind_child(worker, pd.for_run(**binding), "child", 1, "read_file")
    assert observed is not None
    worker.run(mark_dispatched, "other")
    observed.finish("error")
    worker.run(mark_dispatched, "read_file")
    assert not list(wave.drain())

    observed = bind_child(worker, pd.for_run(**binding), "child2", 2, "read_file")
    worker.run(mark_dispatched, "read_file")
    observed.finish("error")
    observed.finish("ok")
    assert [(p["round_key"], p["status"]) for p in wave.drain()] == [
        ("run:round:4", "running"), ("run:round:4", "error")]

    assert [(row["seq"], row["status"]) for row in wave.completed["batch"]] == [(2, "error")]
    for child, seq in [("child2", 3), ("other", 2), ("child2", 2), ("past-end", 65)]:
        observed = bind_child(worker, pd.for_run(**binding), child, seq, "read_file")
        worker.run(mark_dispatched, "read_file")
        observed.finish("ok")
    list(wave.drain())
    assert [(row["seq"], row["status"]) for row in wave.completed["batch"]] == [(2, "error")]


@pytest.mark.parametrize("outcome,reason,expected", [
    ("error", "denied", "denied"), ("error", "cancelled", "cancelled"),
    ("error", None, None), ("unknown_outcome", "denied", None),
    ("error", "expired", None), ("denied", None, None),
])
def test_bash_cause_is_optional_and_preserved_in_history(outcome, reason, expected):
    from contextvars import Context

    from core.services.visible_ptc_progress import ObservedResults, PtcWave, _Child

    wave = PtcWave(Context(), "r", "s", "r:round:0", {"batch"})
    child = _Child(wave, "batch", "b", 1, "bash")
    child.started = 0.0
    child.finish(outcome, failure_reason=reason)
    child.finish("error", failure_reason="denied")  # late observation must not overwrite the first outcome
    event, = wave.drain()
    assert event["status"] == ("unknown" if outcome == "unknown_outcome" else "error")
    saved = ObservedResults([], "r", "s", "r:round:0", wave.completed)
    row, = saved.for_history("r:round:0", "batch")
    assert row == {k: v for k, v in event.items() if k not in ("run_id", "round_key", "parent_tool_use_id")}
    assert ("failure_reason" in row) is (expected is not None)
    assert row.get("failure_reason") == expected
    assert saved.for_history("r:round:1", "batch") == []
    assert json.dumps(saved) == "[]"
