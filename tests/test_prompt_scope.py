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


def test_real_visible_turn_carries_fresh_inbox_to_followup(world, monkeypatch):
    """Removing run_user_id at the real post-tool call site must break this test."""
    from tests.test_visible_runs_provider_not_supported import _patch_hermetic
    from core.services import visible_followup

    _patch_hermetic(monkeypatch)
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
    model = visible_runs.stream_visible_model

    def start(**kwargs):
        initial.append(render())
        second.append(register(world, add(occurrence="2", source="new"))["post"]["id"])
        yield from model(**kwargs)

    def follow(**kwargs):
        received.extend(kwargs["base_messages"])
        yield visible_followup.FollowupDelta(delta="Et færdigt svar på din besked.")
        yield visible_followup.FollowupDone(text="Et færdigt svar på din besked.")

    monkeypatch.setattr(visible_runs, "stream_visible_model", start)
    monkeypatch.setattr(visible_runs, "_build_visible_input",
                        lambda *a, **k: [{"role": "user", "content": render()}])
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
    assert first in received[0]["content"] and second[0] in received[0]["content"]
