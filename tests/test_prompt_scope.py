"""Authenticated request context survives on the parent task, session_id does not."""
import asyncio

import pytest

from core.identity import workspace_context as wc
from core.services import visible_runs
from core.services.inbox_prompt_assembly import add_inbox_attention
from tests.inbox_admission_support import register, world


def render(*args, **kwargs):
    # Exercise the actual prompt and operational view, without starting a model.
    seen = []
    before = wc.current_session_id()
    add_inbox_attention(lambda _, name, text: seen.append(text), lambda _, exc: pytest.fail(str(exc)))
    assert wc.current_session_id() == before
    return seen[0] or ""


def rebuild(sid, actor="owner", mode="code"):
    return visible_runs._build_visible_input_with_scope(
        mode, "hello", session_id=sid, caller_phase="post_tool", run_user_id=actor,
    )


@pytest.mark.parametrize("mode", ["code", "chat"])
def test_worker_recovers_only_the_runs_own_inbox(world, monkeypatch, mode):
    _, _, _, code, chat, _, add = world
    sid = code if mode == "code" else chat
    item = register(world, add(kind="ci_svar", sid=sid))['post']
    monkeypatch.setattr(visible_runs, "_build_visible_input", render)

    async def stream():
        # The SSE adapter schedules a new task for each __anext__.
        wc.set_session_id(sid)
        yield render()
        yield await asyncio.to_thread(rebuild, sid, "owner", mode)

    async def read():
        source = stream()
        first = await asyncio.create_task(anext(source))
        assert not wc.current_session_id()
        second = await asyncio.create_task(anext(source))
        await source.aclose()
        return first, second

    first, second = asyncio.run(read())
    assert item['id'] in first
    assert second == first
    assert not wc.current_session_id()


@pytest.mark.parametrize("case", ["missing_role", "guest", "wrong_actor", "foreign", "archived",
                                   "wrong_workspace", "conflict", "no_actor"])
def test_rebuild_does_not_grant_or_redirect_access(world, monkeypatch, case):
    db, _, _, code, chat, _, add = world
    item = register(world, add())['post']
    monkeypatch.setattr(visible_runs, "_build_visible_input", render)
    if case == "archived":
        with db.connect() as conn:
            conn.execute("UPDATE chat_sessions SET archived=1 WHERE session_id=?", (code,))
    user = "other" if case == "foreign" else "owner"
    role = {"missing_role": "", "guest": "guest", "foreign": "member"}.get(case, "owner")
    actor = {"wrong_actor": "other", "no_actor": ""}.get(case, user)
    token = wc.set_context(workspace_name="other" if case == "wrong_workspace" else user,
                           user_id=user, role=role, session_id=chat if case == "conflict" else "")
    try:
        text = rebuild(code, actor)
        assert item["id"] not in text
        assert "ukendt" in text
        assert wc.current_role() == role
        assert wc.current_session_id() == (chat if case == "conflict" else "")
    finally:
        wc.reset_context(token)


@pytest.mark.parametrize("lean", ["1", "0"])
def test_real_visible_turn_carries_fresh_inbox_to_followup(world, monkeypatch, lean):
    """Removing run_user_id at the real post-tool call site must break this test."""
    from tests.test_visible_runs_provider_not_supported import _patch_hermetic
    from core.services import visible_followup

    from tests.test_visible_followup_recovery import _call, _row

    _patch_hermetic(monkeypatch)
    monkeypatch.setattr(visible_runs, "_update_cognitive_systems_async", lambda *a, **k: None)
    monkeypatch.setenv("JARVIS_AGENTIC_LEAN_PROMPT", lean)
    # Terminal background jobs run beyond the isolated database lifetime.
    import threading
    start_thread = threading.Thread.start

    def start_worker(thread):
        if getattr(getattr(thread, "_target", None), "__name__", "") != "_post_process":
            return start_thread(thread)

    monkeypatch.setattr(threading.Thread, "start", start_worker)
    sid = world[3]
    add = world[-1]
    first = register(world, add())["post"]["id"]
    received = []
    initial = []
    second = []
    third = []
    model = visible_runs.stream_visible_model

    def start(**kwargs):
        initial.append(render())
        second.append(register(world, add(occurrence="2", source="new"))["post"]["id"])
        yield from model(**kwargs)

    def follow(**kwargs):
        messages = kwargs["base_messages"]
        received.append((messages[-2]["content"], len(kwargs["exchanges"])))
        if len(received) < 3:
            yield visible_followup.FollowupToolCalls([_call(str(len(received)))])
            yield visible_followup.FollowupDone("")
            return
        yield visible_followup.FollowupDelta(delta="Et færdigt svar på din besked.")
        yield visible_followup.FollowupDone(text="Et færdigt svar på din besked.")

    def execute(batch, **kw):
        if batch[0]["id"] == "c1":
            return visible_runs._execute_simple_tool_calls(batch, **kw)
        if not third:
            third.append(register(world, add(occurrence="3", source="later"))["post"]["id"])
        else:
            db = world[0]
            with db.connect() as conn:
                conn.execute("UPDATE chat_sessions SET archived=1 WHERE session_id=?", (sid,))
        return [_row(c["id"], "response-" + c["id"]) for c in batch]

    def assemble(*a, **k):
        tail = "[AWARENESS]\n" + render() + "\n\nnoise\n\n⚖️ Before you answer"
        return [{"role": "system", "content": "core"}, {"role": "system", "content": tail},
                {"role": "user", "content": "hej"}]

    monkeypatch.setattr("core.services.simple_tool_executor._execute_simple_tool_calls", execute)
    monkeypatch.setattr(visible_runs, "stream_visible_model", start)
    monkeypatch.setattr(visible_runs, "_build_visible_input", assemble)
    monkeypatch.setattr(visible_followup, "stream_visible_followup", follow)
    run = visible_runs.VisibleRun(run_id="visible-inbox-case", lane="primary",
                                  provider="deepseek", model="deepseek-flash",
                                  user_message="hej", user_id="owner", session_id=sid)

    async def drive():
        source = visible_runs._stream_visible_run(run, force_user_id="owner", tool_scope="code")
        try:
            while True:
                await asyncio.create_task(anext(source))
        except StopAsyncIteration:
            pass
        finally:
            await source.aclose()

    asyncio.run(drive())
    assert first in initial[0]
    assert second[0] not in initial[0]
    assert [n for tail, n in received] == [1, 2, 3]
    assert first in received[0][0] and second[0] in received[0][0]
    assert third[0] not in received[0][0]
    assert received[1][0].count(third[0]) == 1
    assert (first in received[1][0] and second[0] in received[1][0])
    assert ("noise" in received[1][0]) == (lean == "0")
    assert "ukendt" in received[2][0]
    assert all(item not in received[2][0] for item in (first, second[0], third[0]))
    assert all(tail.count("📥 DIN INDBAKKE") == 1 for tail, _ in received)
