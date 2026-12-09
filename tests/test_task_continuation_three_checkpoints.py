"""Side task side-410243f5c8: three read-only checkpoints that continue mechanically in one conversation.

Real here: the side-task store, the `activate_side_task` / `dismiss_side_task` executors, chat sessions and messages, the `visible_runs`
start row, the tool-event evidence reader, the segment exit, the wake journal and the recovery dispatcher.
Faked: the model (this test performs each step) and the act of starting a visible run.
"""
from __future__ import annotations

import asyncio
import inspect
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

OWNER = "owner-1"
FILES = (
    "docs/specs/2026-12-08-in-session-task-continuation.md",
    "core/services/task_continuation_policy.py",
    "core/services/task_continuation.py",
)
REPO = Path(__file__).resolve().parents[1]


@pytest.fixture
def env(isolated_runtime, monkeypatch):
    from core.identity import workspace_context
    from core.services import chat_sessions, in_flight_runs as ifr, session_context_resolve, side_tasks
    from core.services import task_continuation as tc, visible_run_recovery_dispatcher as dispatcher
    import core.services.visible_runs_sections.detached_run as dr
    from core.services.visible_runs_outcomes import persist_visible_run_start

    ifr._mutate(lambda r: r.clear())
    store: list = []
    monkeypatch.setattr(side_tasks, "load_json", lambda _k, _d: json.loads(json.dumps(store)))
    monkeypatch.setattr(side_tasks, "save_json", lambda _k, items: store.__setitem__(slice(None), items))
    monkeypatch.delenv("JARVIS_TASK_CONTINUATION", raising=False)
    monkeypatch.setattr(tc, "_owner_user_id", lambda: OWNER)
    monkeypatch.setattr(chat_sessions, "get_session_owner", lambda sid: OWNER)
    session = chat_sessions.create_chat_session(title="tre checkpoints")
    sid = str(session.get("session_id") or session.get("id"))
    current = {"run": ""}
    monkeypatch.setattr(session_context_resolve, "aktiv_session_id", lambda *_a: sid)
    monkeypatch.setattr(session_context_resolve, "aktivt_run_id", lambda *_a: current["run"])
    monkeypatch.setattr(workspace_context, "current_user_id", lambda: OWNER)
    started: list[dict] = []

    def begin(run_id: str, message: str, task_id: str = "") -> None:
        current["run"] = run_id
        ifr.mark_started(run_id=run_id, session_id=sid, user_message=message, task_id=task_id)
        persist_visible_run_start(SimpleNamespace(run_id=run_id, session_id=sid, user_message=message, user_id=OWNER,
                                                  lane="primary", provider="test", model="test"))

    def start(**kw):
        run_id = f"visible-wave-{len(started) + 1}"
        started.append({**kw, "run_id": run_id})
        begin(run_id, kw["message"], kw.get("recovery_task_id") or "")
        return run_id

    monkeypatch.setattr(dr, "start_user_run_detached", start)
    yield SimpleNamespace(session=sid, started=started, begin=begin, dispatch=lambda: dispatcher.recover_due_once(owner="t"))
    ifr._mutate(lambda r: r.clear())


def tool_ok(run_id: str, tool: str) -> None:
    from core.runtime.db import connect
    with connect() as conn:
        conn.execute("INSERT INTO events (kind, payload_json, created_at) VALUES ('tool.completed', ?, '2026-12-09T12:00:00+00:00')",
                     (json.dumps({"run_id": run_id, "tool": tool, "status": "ok"}),))
        conn.commit()


def count_lines(run_id: str, rel: str) -> int:
    n = len((REPO / rel).read_text(encoding="utf-8").splitlines())
    tool_ok(run_id, "read_file")
    return n


def end_with_tools(env, run_id: str):
    from core.services.visible_run_segment_exit import afgoer_segment_udfald
    return afgoer_segment_udfald(run_id=run_id, session_id=env.session, exit_reason="completed", final_text="Checkpoint.")


def end_text_only(env, monkeypatch, run_id: str) -> None:
    """The tool-less completion path, through the real `stream_terminal_delivery` (only the provider stream is faked)."""
    from core.services import visible_delivery
    from core.services.visible_runs_sections import delivery_settlement as ds

    async def delivered(run, *, turn, **_kw):
        turn.delivery_status = "completed"
        yield "frame"

    monkeypatch.setattr(visible_delivery, "complete_delivery", delivered)

    async def drain():
        async for _ in ds.stream_terminal_delivery(
                SimpleNamespace(run_id=run_id, session_id=env.session), turn=SimpleNamespace(delivery_status=""),
                outcome_state=SimpleNamespace(status="completed"), controller=None, work_text="ok", reason=ds.TEXT_ONLY_REASON):
            pass

    asyncio.run(drain())
    # What the detached wrapper does once a wave is terminal: close its own wake row.
    from core.services import in_flight_runs as ifr
    wake = str((ifr.get_record(run_id) or {}).get("task_id") or "")
    if wake.startswith("taskcont-"):
        ifr.settle_terminal(wake, status="completed", reason="recovery-run-terminal")


def authorise(env) -> str:
    from core.services import side_tasks, side_task_tools as tools
    task = side_tasks.flag(title="TEST: 3 checkpoints", prompt="Kun laesning", owner_user_id=OWNER, session_id=env.session)["side_task_id"]
    env.begin("visible-user-1", "Koer testen og fortsaet selv")
    out = tools._exec_activate_side_task({"side_task_id": task, "status": "running", "continue_in_session": True, "max_waves": 3,
                                          "next_step": f"Trin 1: tael {FILES[0]}", "scope": "kun laesning"})
    assert out["continuation"]["status"] == "ok", out
    return task


def test_three_read_only_checkpoints_continue_without_a_manual_continue(env):
    from core.services import side_tasks, side_task_tools as tools, task_continuation as tc
    from core.services.chat_sessions import append_chat_message

    task = authorise(env)
    # The owner's one and only message. It precedes every later run, so it must not read as "the user is active".
    append_chat_message(session_id=env.session, role="user", content="Koer testen og fortsaet selv")
    env.begin("visible-user-1", "Koer testen og fortsaet selv")
    before = {f: (REPO / f).read_bytes() for f in FILES}
    numbers, run_id = [], "visible-user-1"
    for step in (0, 1):
        numbers.append(count_lines(run_id, FILES[step]))
        assert tools._exec_activate_side_task({"side_task_id": task, "status": "running",
                                               "next_step": f"Trin {step + 2}: tael {FILES[step + 1]}"})["status"] == "ok"
        tool_ok(run_id, "activate_side_task")
        end_with_tools(env, run_id)                                    # checkpoint: the turn ends, the task stays open
        assert side_tasks.get(task)["status"] == "running", side_tasks.get(task)
        assert env.dispatch()["started"] == 1, side_tasks.get(task)["continuation"]
        wave = env.started[-1]
        assert wave["session_id"] == env.session and wave["origin"] == "agent-wake"
        assert f"Trin {step + 2}" in wave["message"] and wave["recovery_task_id"] == tc.wake_task_id(task, step + 1)
        run_id = wave["run_id"]
    numbers.append(count_lines(run_id, FILES[2]))
    assert side_tasks.resolve(task, decision="completed", lukket_af="jarvis",
                              bevis=f"Linjetal for de tre filer: {numbers}")["status"] == "ok"
    end_with_tools(env, run_id)                                        # checkpoint 3 = delivery
    assert env.dispatch()["started"] == 0 and len(env.started) == 2
    assert all(n > 0 for n in numbers)
    assert before == {f: (REPO / f).read_bytes() for f in FILES}       # read-only
    assert [x["wave"] for x in side_tasks.get(task)["continuation"]["lineage"]] == [1, 2]


def test_tool_less_waves_continue_once_then_park_the_task(env, monkeypatch):
    from core.services import side_tasks

    task = authorise(env)
    tool_ok("visible-user-1", "activate_side_task")
    end_with_tools(env, "visible-user-1")
    assert env.dispatch()["started"] == 1
    end_text_only(env, monkeypatch, env.started[-1]["run_id"])
    assert side_tasks.get(task)["continuation"]["last_reason"] == "continue-after-quiet-wave"
    assert env.dispatch()["started"] == 1
    end_text_only(env, monkeypatch, env.started[-1]["run_id"])
    assert env.dispatch()["started"] == 0
    found = side_tasks.get(task)
    assert (found["status"], found["continuation"]["last_reason"]) == ("paused", "no-progress")


def test_the_owners_own_tool_less_answer_never_starts_a_continuation(env, monkeypatch):
    from core.services import side_tasks

    task = authorise(env)
    end_text_only(env, monkeypatch, "visible-user-1")
    assert env.dispatch()["started"] == 0 and side_tasks.get(task)["continuation"]["waves"] == 0


def test_the_text_only_reason_is_the_one_production_passes():
    from core.services import visible_runs
    from core.services.visible_runs_sections.delivery_settlement import TEXT_ONLY_REASON

    assert inspect.getsource(visible_runs).count(f'reason="{TEXT_ONLY_REASON}"') == 1
