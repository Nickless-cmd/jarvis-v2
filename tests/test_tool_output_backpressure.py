from __future__ import annotations

import asyncio
import json
import threading
from types import SimpleNamespace

import pytest

from core.services import simple_tool_executor
from core.services.tool_execution_trace import OutputDelta
from core.services.tool_execution_trace import BoundedOutputBuffer
from core.services.visible_tool_exec import run_tool_batch


def _event(frame: str) -> tuple[str, dict]:
    lines = frame.strip().splitlines()
    return lines[0].split(":", 1)[1].strip(), json.loads(lines[1].split(":", 1)[1])


@pytest.mark.asyncio
async def test_live_chunks_are_yielded_before_executor_finishes(monkeypatch):
    release = threading.Event()

    def execute(_calls, *, output_buffer, **_kwargs):
        output_buffer.put(OutputDelta("call-1", "stdout", 1, "før\x1b[3"))
        output_buffer.put(OutputDelta("call-1", "stdout", 2, "1mrød\x1b[0m\n"))
        release.wait(timeout=2)
        return [{"tool_name": "bash", "status": "ok", "result_text": "done"}]

    monkeypatch.setattr(simple_tool_executor, "_execute_simple_tool_calls", execute)
    monkeypatch.setattr(
        "core.runtime.settings.load_settings",
        lambda: SimpleNamespace(live_tool_output_enabled=True),
    )
    run = SimpleNamespace(
        run_id="run-1", session_id="s", autonomous=False,
        user_message="go", local_tool_exec=False, user_id="owner", origin="",
    )
    out = {}
    stream = run_tool_batch(
        [{"id": "call-1", "function": {"name": "bash", "arguments": "{}"}}],
        run=run,
        loop=asyncio.get_running_loop(),
        tool_scope="",
        step_counter=0,
        heartbeat_interval_s=5,
        heartbeat_phase="test",
        out=out,
    )

    first = _event(await anext(stream))
    assert first[0] == "working_step"
    delta = _event(await asyncio.wait_for(anext(stream), timeout=1))
    assert delta[0] == "tool_output_delta"
    assert delta[1]["chunk"] == "førrød\n"
    assert "\x1b" not in delta[1]["chunk"]
    assert not release.is_set()
    release.set()
    async for _frame in stream:
        pass
    assert out["results"][0]["call_id"] == "call-1"


@pytest.mark.asyncio
async def test_disabled_live_output_emits_no_delta_and_preserves_result(monkeypatch):
    def execute(_calls, *, output_buffer=None, **_kwargs):
        assert output_buffer is None
        return [{"tool_name": "bash", "status": "ok", "result_text": "done", "call_id": "call-2"}]

    monkeypatch.setattr(simple_tool_executor, "_execute_simple_tool_calls", execute)
    monkeypatch.setattr(
        "core.runtime.settings.load_settings",
        lambda: SimpleNamespace(live_tool_output_enabled=False),
    )
    run = SimpleNamespace(
        run_id="run-2", session_id="s", autonomous=False,
        user_message="go", local_tool_exec=False, user_id="owner", origin="",
    )
    out = {}
    frames = [frame async for frame in run_tool_batch(
        [{"id": "call-2", "function": {"name": "bash", "arguments": "{}"}}],
        run=run,
        loop=asyncio.get_running_loop(),
        tool_scope="",
        step_counter=0,
        heartbeat_interval_s=5,
        heartbeat_phase="test",
        out=out,
    )]
    assert all(_event(frame)[0] != "tool_output_delta" for frame in frames)
    assert out["results"][0]["result_text"] == "done"


@pytest.mark.asyncio
async def test_executor_exception_lukker_live_jobbet_foer_den_rejses(monkeypatch):
    """Et kast maa ikke efterlade Desk-kortet i `running` til app-genstart."""
    from core.services import live_job_events

    def execute(_calls, **_kwargs):
        raise RuntimeError("executor braek")

    monkeypatch.setattr(simple_tool_executor, "_execute_simple_tool_calls", execute)
    monkeypatch.setattr(
        "core.runtime.settings.load_settings",
        lambda: SimpleNamespace(live_tool_output_enabled=False),
    )
    live_job_events.reset_for_tests()
    subscription = live_job_events.subscribe(session_id="s-error", after=0)
    run = SimpleNamespace(
        run_id="run-error", session_id="s-error", autonomous=False,
        user_message="go", local_tool_exec=False, user_id="owner", origin="",
    )

    with pytest.raises(RuntimeError, match="executor braek"):
        async for _frame in run_tool_batch(
            [{"id": "call-error", "function": {
                "name": "bash", "arguments": '{"command":"npm test"}',
            }}],
            run=run, loop=asyncio.get_running_loop(), tool_scope="",
            step_counter=0, heartbeat_interval_s=5, heartbeat_phase="test", out={},
        ):
            pass

    await asyncio.sleep(0)
    events = []
    while not subscription.queue.empty():
        events.append(subscription.queue.get_nowait())
    subscription.close()
    assert [event.event_type for event in events] == ["job_started", "job_finished"]
    assert events[-1].payload["status"] == "error"


@pytest.mark.asyncio
async def test_start_event_foretraekker_modellens_jobbeskrivelse(monkeypatch):
    """`bash` er værktøjet; beskrivelsen er navnet på den konkrete opgave."""
    from core.services import live_job_events, tool_execution_trace as trace

    monkeypatch.setattr(
        simple_tool_executor,
        "_execute_simple_tool_calls",
        lambda _calls, **_kwargs: [{
            "tool_name": "bash", "status": "ok", "result_text": "done",
        }],
    )
    monkeypatch.setattr(
        "core.runtime.settings.load_settings",
        lambda: SimpleNamespace(live_tool_output_enabled=False),
    )
    live_job_events.reset_for_tests()
    subscription = live_job_events.subscribe(session_id="s-title", after=0)
    run = SimpleNamespace(
        run_id="run-title", session_id="s-title", autonomous=False,
        user_message="go", local_tool_exec=False, user_id="owner", origin="",
    )

    async for _frame in run_tool_batch(
        [{"id": "call-title", "function": {"name": "bash", "arguments": json.dumps({
            "command": "npm test", "description": "Kører Desk-tests",
        })}}],
        run=run, loop=asyncio.get_running_loop(), tool_scope="",
        step_counter=0, heartbeat_interval_s=5, heartbeat_phase="test", out={},
    ):
        pass

    await asyncio.sleep(0)
    started = subscription.queue.get_nowait()
    subscription.close()
    assert started.payload["title"] == "Kører Desk-tests"
    trace.surface_result("call-title", status="ok")


@pytest.mark.asyncio
async def test_mixed_stream_chunks_keep_global_sequence_order(monkeypatch):
    def execute(_calls, *, output_buffer, **_kwargs):
        output_buffer.put(OutputDelta("call-mixed", "stdout", 1, "A"))
        output_buffer.put(OutputDelta("call-mixed", "stderr", 2, "B"))
        output_buffer.put(OutputDelta("call-mixed", "stdout", 3, "C"))
        return [{"tool_name": "operator_bash", "status": "ok", "result_text": "done"}]

    monkeypatch.setattr(simple_tool_executor, "_execute_simple_tool_calls", execute)
    monkeypatch.setattr(
        "core.runtime.settings.load_settings",
        lambda: SimpleNamespace(live_tool_output_enabled=True),
    )
    run = SimpleNamespace(
        run_id="run-mixed", session_id="s", autonomous=False,
        user_message="go", local_tool_exec=False, user_id="owner", origin="",
    )
    out = {}
    frames = [frame async for frame in run_tool_batch(
        [{"id": "call-mixed", "function": {"name": "operator_bash", "arguments": "{}"}}],
        run=run, loop=asyncio.get_running_loop(), tool_scope="",
        step_counter=0, heartbeat_interval_s=5, heartbeat_phase="test", out=out,
    )]
    deltas = [payload for frame in frames
              for name, payload in [_event(frame)] if name == "tool_output_delta"]
    assert [delta["seq"] for delta in deltas] == [1, 2, 3]
    assert [(delta["stream"], delta["chunk"]) for delta in deltas] == [
        ("stdout", "A"), ("stderr", "B"), ("stdout", "C"),
    ]


def test_parallel_executor_binds_each_real_call_id_and_marks_boundaries(monkeypatch):
    import importlib

    executor = importlib.import_module("core.services.simple_tool_executor")
    tool_execution_trace = importlib.import_module("core.services.tool_execution_trace")
    simple_tools = importlib.import_module("core.tools.simple_tools")
    tool_concurrency = importlib.import_module("core.services.tool_concurrency")

    monkeypatch.setattr(
        executor,
        "_prepare_call",
        lambda tc, **_kwargs: ("run", {
            "name": tc["function"]["name"], "arguments": {},
            "signature": tc["id"], "soft_warn": "", "run_id": "", "inbox_varsel": "",
        }),
    )
    monkeypatch.setattr(
        executor,
        "_finalize_call",
        lambda token, raw, **_kwargs: {"tool_name": token["name"], "status": "ok", "raw": raw},
    )
    monkeypatch.setattr(tool_concurrency, "is_parallelizable", lambda *_args, **_kwargs: True)
    monkeypatch.setattr(tool_concurrency, "concurrency_mode", lambda: "on")
    monkeypatch.setattr(executor, "_tag_checkpoint_hvis_redigering", lambda *_args: None)
    boundaries = []
    monkeypatch.setattr(tool_execution_trace, "mark_dispatch", lambda call_id: boundaries.append(("start", call_id)))
    monkeypatch.setattr(tool_execution_trace, "mark_execution_complete", lambda call_id: boundaries.append(("end", call_id)))

    def execute(_name, _args):
        tool_execution_trace.emit_current_output("stdout", "x")
        return {"status": "ok"}

    monkeypatch.setattr(simple_tools, "execute_tool", execute)
    output = BoundedOutputBuffer()
    calls = [
        {"id": "call-a", "function": {"name": "read_file", "arguments": {}}},
        {"id": "call-b", "function": {"name": "search", "arguments": {}}},
    ]
    executor._execute_simple_tool_calls(calls, output_buffer=output)
    assert {delta.tool_use_id for delta in output.drain()} == {"call-a", "call-b"}
    assert set(boundaries) == {
        ("start", "call-a"), ("end", "call-a"),
        ("start", "call-b"), ("end", "call-b"),
    }


@pytest.mark.parametrize(
    ("tool_name", "expected_source"),
    [("bash", "tool"), ("operator_bash", "tool_operator")],
)
def test_output_fans_out_to_visible_buffer_and_job_hub(
    tool_name, expected_source,
):
    from core.services import live_job_events, tool_execution_trace

    live_job_events.reset_for_tests()
    after = live_job_events.snapshot_cursor()
    subscription = live_job_events.subscribe(session_id="session-1", after=after)
    output = BoundedOutputBuffer()

    with tool_execution_trace.bind_execution(
        "call-live",
        output,
        run_id="run-live",
        session_id="session-1",
        tool_name=tool_name,
    ):
        tool_execution_trace.emit_current_output("stderr", "arbejder", seq=7)

    assert output.drain() == [
        OutputDelta("call-live", "stderr", 7, "arbejder"),
    ]
    event = subscription.queue.get_nowait()
    assert event.event_type == "job_output"
    assert event.job_key == "call-live"
    assert event.session_id == "session-1"
    assert event.source == expected_source
    assert event.payload == {
        "run_id": "run-live",
        "tool_use_id": "call-live",
        "tool": tool_name,
        "stream": "stderr",
        "seq": 7,
        "chunk": "arbejder",
        "truncated": False,
    }
    subscription.close()


def test_approval_gate_does_not_close_execution_before_approved_run(monkeypatch):
    import importlib

    executor = importlib.import_module("core.services.simple_tool_executor")
    tool_execution_trace = importlib.import_module("core.services.tool_execution_trace")
    simple_tools = importlib.import_module("core.tools.simple_tools")
    tool_concurrency = importlib.import_module("core.services.tool_concurrency")

    monkeypatch.setattr(executor, "_prepare_call", lambda tc, **_kwargs: (
        "run", {"name": "bash", "arguments": {}, "signature": tc["id"],
                "soft_warn": "", "run_id": "", "inbox_varsel": ""},
    ))
    monkeypatch.setattr(executor, "_finalize_call", lambda _token, raw, **_kwargs: {
        "tool_name": "bash", "status": raw["status"], "result": raw,
    })
    monkeypatch.setattr(tool_concurrency, "is_parallelizable", lambda *_args, **_kwargs: False)
    monkeypatch.setattr(executor, "_tag_checkpoint_hvis_redigering", lambda *_args: None)
    boundaries = []
    monkeypatch.setattr(tool_execution_trace, "mark_dispatch",
                        lambda call_id: boundaries.append(("start", call_id)))
    monkeypatch.setattr(tool_execution_trace, "mark_execution_complete",
                        lambda call_id: boundaries.append(("end", call_id)))
    monkeypatch.setattr(simple_tools, "execute_tool",
                        lambda _name, _args: {"status": "approval_needed"})

    executor._execute_simple_tool_calls([
        {"id": "call-approval", "function": {"name": "bash", "arguments": {}}},
    ])
    assert boundaries == [("start", "call-approval")]
