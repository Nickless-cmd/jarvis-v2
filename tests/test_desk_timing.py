"""Den målte Desk-tur fra 30/12. Uret er simuleret, rundeløkken og v2 er ægte."""
import json

import pytest

from core.services import visible_followup as vf, visible_runs as vr
from core.services.run_trailing import RundeHale
from core.services.visible_followup_events import FollowupDelta, FollowupDone, FollowupToolCalls
from core.services.visible_model_types import (
    VisibleModelDelta, VisibleModelResult, VisibleModelStreamDone, VisibleModelToolCalls,
)
from core.services.visible_runs_sections.silent_progress import SilentProgress
from core.services.visible_runs_sse_v2 import translate_to_v2
from core.services.visible_turn_accumulator import TurnAccumulator
from tests.test_visible_delivery_runtime import parse, runtime  # noqa: F401
from tests.test_visible_followup_recovery import _call, _row


def run_for(surface="desk", **kw):
    return vr.VisibleRun(run_id="r-" + surface, session_id="s-" + surface, lane="primary",
                         provider="deepseek", model="visible-model", user_message="Sammenlign datoerne",
                         surface=surface, **kw)


def test_quiet_clock_uses_visible_text_including_retry_and_ignores_thoughts():
    t = [0.]
    turn = TurnAccumulator(ur=lambda: t[0])
    turn.begin_round("r:0")
    t[0] = 5
    turn.add_text("Fund")
    t[0] = 14
    turn.begin_round("r:1")
    turn.add_text("  ")
    turn.add_thinking("intern")
    assert turn.quiet_seconds() == 9
    turn.mark_round_partial()
    turn.add_text("Kasseret")
    assert turn.quiet_seconds() == 0
    turn.discard_round_partial()
    t[0] = 17
    assert turn.quiet_seconds() == 12


def test_advice_is_temporary_and_yields_to_pending_actions():
    from core.services.visible_runs_sections.desk_timing import add_progress_note, TOOL_NOTE

    t = [0.]
    turn = TurnAccumulator(ur=lambda: t[0])
    turn.begin_round("r:0")
    p, tail = SilentProgress("r", silent_rounds=2), RundeHale()

    def advise(run, required=False, pause=False):
        add_progress_note(tail, p, turn, run, pause=pause, required=required)
        return str(tail.som_liste())

    t[0] = 11.99
    assert TOOL_NOTE not in advise(run_for())
    t[0] = 12.
    for run in (run_for("mobil"), run_for(autonomous=True), run_for(origin="wakeup"), run_for(local_tool_exec=True)):
        assert TOOL_NOTE not in advise(run)
    assert TOOL_NOTE not in advise(run_for(), required=True)
    tail.tilfoej_naeste("Udestående handling")
    tail.ny_runde()
    assert TOOL_NOTE not in advise(run_for())
    tail.ny_runde()
    assert TOOL_NOTE in advise(run_for())
    assert tail.raadgivning_i_runden == len(tail) == 1
    tail.ny_runde()
    t[0] += 18
    assert TOOL_NOTE not in advise(run_for())  # ignorering er ikke en grund til at gentage
    assert "kort mellemstatus" in advise(run_for(), pause=True)


@pytest.mark.asyncio
@pytest.mark.parametrize("surface,reply", [("desk", False), ("desk", True), ("mobil", False)])
async def test_measured_silence_with_all_tools_and_one_answer(runtime, monkeypatch, surface, reply):  # noqa: F811
    times = [13.4, 16.6, 23.1, 31.1, 35.4, 39.1, 48.8, 52.2, 54.9, 58.2, 60.7, 83.7, 91.1, 94.6]
    now = [0.]
    monkeypatch.setattr(TurnAccumulator, "_nu", lambda self: now[0])
    turns, called = [], []
    answer = "Begge kilder angiver den samme dato."
    opening = "Jeg sammenligner kilderne."
    interim = "Jeg har fundet den første dato i listen. Jeg tjekker den anden kilde, før jeg sammenligner dem."
    own = "Den anden kilde har to datoer. Jeg tjekker hvilken der gælder for det konkrete tilfælde."
    suffix = f"{surface}-{reply}"

    def call(i):
        c = _call(str(i))
        c["function"]["arguments"] = json.dumps({"topic": f"{suffix}-{i}"})
        return c

    def first(**kw):
        now[0] = 7.3
        yield VisibleModelDelta(opening)
        yield VisibleModelToolCalls([call(0)])
        yield VisibleModelStreamDone(VisibleModelResult(opening, 10, 5, 0))

    def execute(batch, **kw):
        called.extend(c["id"] for c in batch)
        now[0] = times[len(called) - 1]
        return [_row(c["id"], "PRIVATE_" + c["id"]) for c in batch]

    def model(**kw):
        turns.append((str(kw["trailing_messages"]), kw["tool_choice"], kw["thinking_mode"],
                      kw["model"], len(kw["exchanges"]), str(kw["tool_definitions"])))
        i = len(turns)
        if i >= 14:
            text = "Jeg kan nu se begge datoer." if kw["tool_choice"] == "none" else "[[jarvis:answer]]" + answer
            yield FollowupDelta(text)
            yield FollowupDone(text)
            return
        text = interim if i == 5 else own if reply and i in (3, 8) else ""
        if text:
            now[0] = {3: 25, 5: 37.4, 8: 53.9}[i]
            yield FollowupDelta(text)
        yield FollowupToolCalls([call(i)])
        yield FollowupDone(text)

    monkeypatch.setattr(vr, "stream_visible_model", first)
    monkeypatch.setattr(vr, "_execute_simple_tool_calls", execute)
    monkeypatch.setattr("core.services.simple_tool_executor._execute_simple_tool_calls", execute)
    monkeypatch.setattr(vr, "_update_cognitive_systems_async", lambda *a, **k: None)
    monkeypatch.setattr(vf, "stream_visible_followup", model)
    monkeypatch.setattr("core.services.affect_modulation.compute_agentic_loop_budget",
                        lambda **kw: dict(max_rounds=45, max_empty_text_rounds=20, max_tool_only_rounds=20))
    run = run_for(surface)
    run.run_id += suffix
    run.session_id += suffix
    frames = [parse(f) async for f in translate_to_v2(
        vr._stream_visible_run(run), run_id=run.run_id, session_id=run.session_id)]
    notes = [i for i, t in enumerate(turns, 1) if "samme runde" in t[0] and "nyt fund" in t[0]]
    assert notes == ([] if surface == "mobil" else [3, 8, 12] if reply else [3, 8])
    assert called == [str(i) for i in range(14)]
    assert [t[4] for t in turns[:14]] == list(range(1, 15))
    assert all(t[1] != "none" for t in turns[:13])
    assert len({t[2:4] for t in turns}) == len({t[5] for t in turns}) == 1
    assert len(turns) == (14 if reply else 15)
    assert sum(k == "message_stop" for k, _ in frames) == 1
    assert len(runtime) == 1 and runtime[0][0].endswith(answer)
    assert "nyt fund" not in str(frames) and "nyt fund" not in str(runtime)
    assert [b["text"] for b in runtime[0][1]["blocks"] if b.get("delivery") == "terminal"] == [answer]


@pytest.mark.asyncio
@pytest.mark.parametrize("heartbeat,offset", [(0.02, 15), (15, 10)])
async def test_real_slow_batch_preserves_heartbeat_and_reports_only_elapsed_time(tmp_path, monkeypatch, heartbeat, offset):
    import asyncio
    import threading
    from core.services import visible_tool_exec as vte
    from tests.test_visible_tool_exec import _isoler_budget_db

    _isoler_budget_db(tmp_path, monkeypatch)
    run = run_for()
    out, frames, done = {}, [], threading.Event()

    def slow(calls, **kwargs):
        done.wait(timeout=2)
        return [_row(c["id"], "PRIVATE") for c in calls]

    monkeypatch.setattr("core.services.simple_tool_executor._execute_simple_tool_calls", slow)
    loop = asyncio.get_running_loop()
    try:
        async for f in vte.run_tool_batch([_call("long")], run=run, loop=loop, tool_scope="",
                                          step_counter=0, heartbeat_interval_s=heartbeat,
                                          heartbeat_phase="agentic_tools", out=out,
                                          exec_start=loop.time() - offset, round_key="r-desk:round:11"):
            kind, data = parse(f)
            frames.append((kind, data))
            if (kind == "heartbeat" and data.get("beat") == 2) or (
                    heartbeat == 15 and kind == "working_step" and data.get("action") == "progress"):
                done.set()
    finally:
        done.set()
    assert len(out["results"]) == 1
    beats = sum(k == "heartbeat" for k, _ in frames)
    assert (beats >= 2) if heartbeat < 1 else (beats == 0)
    steps = [d for k, d in frames if k == "working_step" and d.get("action") == "progress"]
    assert len(steps) == 1
    assert steps[0]["run_id"] == "r-desk" and steps[0]["round_key"] == "r-desk:round:11"
    detail = steps[0]["detail"]
    assert detail.startswith("Venter på værktøj") and "PRIVATE" not in str(steps)
    assert offset <= int(detail.split()[-2]) < offset + 3
    assert not any(k == "delta" for k, _ in frames)


@pytest.mark.asyncio
async def test_wait_step_at_ten_seconds_is_only_round_status_on_v2():
    from core.services.visible_runs_sections.desk_timing import wait_step
    from tests.test_visible_runs_sse_v2 import _legacy_sse

    run = run_for()
    key = run.run_id + ":round:11"
    assert wait_step(run, key, 9.99, 0, 3) is None
    assert wait_step(run, key, 19.99, 10, 4) is None
    assert wait_step(run_for("mobil"), key, 20, 10, 4) is None
    assert wait_step(run_for(autonomous=True), key, 20, 10, 4) is None
    assert wait_step(run_for(local_tool_exec=True), key, 20, 10, 4) is None

    async def stream():
        yield _legacy_sse("round_start", {"run_id": run.run_id, "round_key": key, "round_index": 11})
        for i in (1, 2):
            yield _legacy_sse("working_step", wait_step(run, key, 10 * i, 10 * (i - 1), i + 2))
        yield _legacy_sse("done", {"run_id": run.run_id})

    events = [parse(f) async for f in translate_to_v2(
        stream(), run_id=run.run_id, session_id=run.session_id)]
    steps = [e["payload"] for k, e in events if k == "system_event" and e["kind"] == "working_step"]
    assert [s["detail"] for s in steps] == ["Venter på værktøj · 10 s", "Venter på værktøj · 20 s"]
    assert all(s["round_key"] == key and "tool_id" not in s for s in steps)
    assert not any(k.startswith("content_block") for k, _ in events)
