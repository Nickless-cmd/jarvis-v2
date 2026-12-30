"""Regression for the first yield between a resumed user's bind and the model pump."""
import asyncio
import contextvars
import json
import time
from types import SimpleNamespace

import pytest

from core.identity import users, workspace_context as wc
from core.services import central_injection_registry as reg
from core.services.visible_runs_sse_v2 import translate_to_v2
from core.tools import tool_scoping as scope


@pytest.fixture
def accounts(isolated_runtime, monkeypatch):
    from core.services import attachment_authorization as auth

    accounts = {
        uid: SimpleNamespace(discord_id=uid, workspace="w-" + uid, name=uid, role=role)
        for uid, role in (("a", "owner"), ("b", "member"))
    }
    owners = {"s-a": "a", "s-b": "b"}

    def verify(sid, uid):
        if owners.get(sid) != uid:
            raise PermissionError("not the session owner")

    monkeypatch.setattr(auth, "require_session_owner", verify)
    monkeypatch.setattr(users, "find_user_by_discord_id", accounts.get)
    monkeypatch.setattr(users, "get_owner", lambda: accounts["a"])
    token = wc.set_context(workspace_name="w-a", user_id="a", role="owner", session_id="s-a")
    try:
        unit = reg.InjectionUnit("cognitive_state", (), 0.5, 180, lambda: "[COGNITIVE STATE] synthetic")
        reg.refresh_unit(unit, time.time())
    finally:
        wc.reset_context(token)
    return owners


def _context(sid, uid, mode="code"):
    from core.services.visible_runs_sections.recovery_context import bind_recovery

    ctx = contextvars.copy_context()
    ctx.run(bind_recovery, sid, uid, mode, False)
    return ctx


def _sample():
    return (wc.current_user_id(), wc.current_workspace_name(), wc.current_session_id(),
            wc.current_role(), wc.current_token_enhed(), scope.current_tool_scope(),
            reg.read_injection("cognitive_state"))


@pytest.mark.asyncio
async def test_two_recovered_streams_keep_separate_users_after_yield_and_into_pump(accounts):
    parent = _sample()

    async def consume(uid, mode):
        seen = []
        sid = "s-" + uid

        async def legacy():
            # The real producer binds on its first advance. The pump starts later.
            wc.set_context(workspace_name="w-" + uid, user_id=uid)
            wc.set_session_id(sid)
            for event in ("start", "working_step", "done"):
                ctx = contextvars.copy_context()
                seen.append(await asyncio.to_thread(ctx.run, _sample))
                payload = dict(type=event, run_id="visible-" + uid, status="completed")
                yield f"event: {event}\ndata: {json.dumps(payload)}\n\n"

        async for _ in translate_to_v2(legacy(), run_id="visible-" + uid, session_id=sid):
            pass
        expected = ("[COGNITIVE STATE] synthetic" if uid == "a" else "")
        assert seen == [(uid, "w-" + uid, sid, "", ("", ""), mode, expected)] * 3

    tasks = [_context("s-" + u, u, m).run(asyncio.create_task, consume(u, m))
             for u, m in (("a", "code"), ("b", "chat"))]
    await asyncio.gather(*tasks)
    assert _sample() == parent


def test_recovery_checks_session_again_and_does_not_inherit_device_or_bearer(accounts):
    token = wc.set_context(workspace_name="w-a", user_id="a", role="owner", session_id="s-a",
                           enhed="device", app_id="desk")
    try:
        ctx = _context("s-a", "a")
        assert ctx.run(_sample)[3:5] == ("", ("", ""))
        assert ctx.run(_sample)[-1]
        accounts["s-a"] = "b"
        assert not ctx.run(_sample)[-1]
        assert wc.current_token_enhed() == ("device", "desk")
    finally:
        wc.reset_context(token)


@pytest.mark.parametrize("sid,uid", [("s-b", "a"), ("s-a", "missing"), ("", "a"), ("s-a", "")])
def test_unverified_recovery_never_creates_a_binding(accounts, sid, uid):
    parent = _sample()
    with pytest.raises(PermissionError):
        _context(sid, uid)
    assert _sample() == parent


def test_detached_recovery_binds_the_actual_sse_parent_before_the_model_thread(accounts, monkeypatch):
    import threading

    from core.services import in_flight_runs, push_dispatcher, run_event_log, visible_runs
    from core.services.visible_runs_sections import detached_run as detached

    parent = _sample()
    finished = threading.Event()
    seen = []

    async def stream(**kw):
        wc.set_context(workspace_name="w-a", user_id=kw["force_user_id"])
        wc.set_session_id(kw["session_id"])
        yield 'event: start\ndata: {"type":"start","run_id":"synthetic"}\n\n'
        yield 'event: working_step\ndata: {"type":"working_step","step":0}\n\n'
        seen.append(await asyncio.to_thread(_sample))
        yield 'event: done\ndata: {"type":"done","status":"completed"}\n\n'

    monkeypatch.setattr(visible_runs, "start_visible_run", stream)
    monkeypatch.setattr(detached, "_afregn_genoptaget_run", lambda *a, **k: None)
    monkeypatch.setattr(detached, "_hold_recovery_lease", lambda *a, **k: None)
    monkeypatch.setattr(in_flight_runs, "stempl_genoptagelse", lambda **kw: None)
    monkeypatch.setattr(push_dispatcher, "on_run_done", lambda *a, **k: None)
    monkeypatch.setattr(run_event_log, "create", lambda *a: None)
    monkeypatch.setattr(run_event_log, "append", lambda *a: True)
    monkeypatch.setattr(run_event_log, "mark_done", lambda *a: finished.set())
    detached.start_user_run_detached(
        message="synthetic", session_id="s-a", tool_scope="code", force_user_id="a",
        recovery_task_id="task", recovery_generation=1, plan_mode=False,
    )
    assert finished.wait(8)
    assert seen == [("a", "w-a", "s-a", "", ("", ""), "code", "[COGNITIVE STATE] synthetic")]
    assert _sample() == parent
