"""Normal POSTs wait for the prior producer. Explicit steering is separate."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from apps.api.jarvis_api import chat_admission as gate
from core.services import run_event_log as rel


@pytest.fixture
def active(monkeypatch):
    monkeypatch.setattr(gate, "_POLL", 0.001)
    sid = f"chat-{uuid4().hex}"
    rid, new = rel.claim_or_create(sid)
    assert new
    rel.register_interactive_post(rid, b"one")
    try:
        yield sid, rid
    finally:
        rel.mark_done(rid)
        assert sid not in gate._waiters


@pytest.mark.asyncio
async def test_order_and_cancel_while_other_session_remains_free(active):
    sid, rid = active
    admitted = []

    async def send(n):
        async with gate.admission(sid, None, str(n).encode()):
            admitted.append(n)

    requests = [asyncio.create_task(send(n)) for n in range(3)]
    await asyncio.sleep(0)
    assert len(gate._waiters[sid]) == 3
    requests[1].cancel()
    with pytest.raises(asyncio.CancelledError):
        await requests[1]
    async with gate.admission(sid + "-other", None, b"one") as waited:
        assert not waited
    assert not admitted
    rel.mark_done(rid)
    await asyncio.wait_for(asyncio.gather(requests[0], requests[2]), 2)
    assert admitted == [0, 2]


@pytest.mark.asyncio
@pytest.mark.parametrize("disconnect", [False, True])
async def test_busy_or_disconnected_post_has_no_write_or_subscription(active, monkeypatch, disconnect):
    from apps.api.jarvis_api.routes import chat_stream_v2 as route

    sid, _ = active
    monkeypatch.setattr(route, "get_chat_session", lambda _: {"id": sid})
    monkeypatch.setattr("core.identity.session_access.maa_tilgaa_session", lambda _: True)
    monkeypatch.setattr(route, "load_settings", lambda: SimpleNamespace(server_authoritative_runs=True))
    monkeypatch.setattr(gate, "_MAX_WAIT", 1 if disconnect else 0)
    persist = Mock(side_effect=AssertionError("premature write"))
    monkeypatch.setattr(route, "append_chat_message", persist)
    http = SimpleNamespace(is_disconnected=AsyncMock(return_value=disconnect))
    with pytest.raises(HTTPException) as exc:
        await route.chat_stream_v2(route.ChatStreamRequest(session_id=sid, message="to"), http)
    assert exc.value.status_code == (499 if disconnect else 409)
    persist.assert_not_called()


@pytest.mark.asyncio
async def test_recheck_access_when_waiting(active, monkeypatch):
    from apps.api.jarvis_api.routes import chat_stream_v2 as route

    sid, rid = active
    monkeypatch.setattr(route, "get_chat_session", lambda _: {"id": sid})
    monkeypatch.setattr(route, "session_kind", lambda _: "chat")
    monkeypatch.setattr("core.identity.session_access.maa_tilgaa_session", Mock(side_effect=[True, False]))
    monkeypatch.setattr(route, "load_settings", lambda: SimpleNamespace(server_authoritative_runs=True))
    task = asyncio.create_task(route.chat_stream_v2(route.ChatStreamRequest(session_id=sid, message="to")))
    await asyncio.sleep(0)
    rel.mark_done(rid)
    with pytest.raises(HTTPException) as exc:
        await task
    assert exc.value.status_code == 403


def test_rejected_steer_is_not_a_fresh_turn(monkeypatch):
    from core.services import visible_runs, in_flight_runs
    from core.services.visible_runs_sections import detached_run as dr

    monkeypatch.setattr(rel, "claim_or_create", lambda sid: ("existing", False))
    monkeypatch.setattr(dr, "_runnet_er_afsluttet", lambda _: False)
    monkeypatch.setattr(visible_runs, "append_visible_run_steer", lambda *args: False)
    monkeypatch.setattr(in_flight_runs, "queue_steer", lambda *args: False)
    with pytest.raises(dr.DeliveryRejected):
        dr.start_or_attach_user_run(message="to", session_id="s", reject_unaccepted=True)


@pytest.mark.parametrize("text,expected", [("hej", False), ("!revoke-override", True), ("!unlock 123456", True)])
def test_out_of_band_commands_do_not_wait(text, expected):
    from core.services.override_command import is_override_command
    assert is_override_command(text) is expected


@pytest.mark.asyncio
async def test_duplicate_while_active_or_queued_does_not_run_again(active):
    sid, rid = active
    with pytest.raises(HTTPException, match="duplicate_turn_pending"):
        async with gate.admission(sid, None, b"one"):
            pytest.fail("active turn repeated")
    rel.mark_done(rid)
    async with gate.admission(sid, None, b"one"):
        with pytest.raises(HTTPException, match="duplicate_turn_pending"):
            async with gate.admission(sid, None, b"one"):
                pytest.fail("queued turn repeated")


def test_different_attachments_with_the_same_caption_are_independent():
    from apps.api.jarvis_api.routes.chat import ChatStreamRequest
    a = ChatStreamRequest(message="se", attachment_ids=["a"], surface="mobil")
    b = ChatStreamRequest(message="se ", attachment_ids=["a"], surface="desk")
    assert gate.submission_key(a) == gate.submission_key(b)
    b.attachment_ids = ["b"]
    assert gate.submission_key(a) != gate.submission_key(b)


@pytest.mark.asyncio
@pytest.mark.parametrize("scope", ["chat", "code"])
async def test_two_posts_get_distinct_streams_and_an_overlapping_retry_is_rejected(
    isolated_runtime, monkeypatch, scope,
):
    from apps.api.jarvis_api import sse_v2_events as sse
    from apps.api.jarvis_api.routes import chat_stream_v2 as route
    from core.identity import user_db, workspace_context
    from core.services import chat_sessions
    from core.services.visible_runs_sections import detached_run

    user = user_db.create_user(
        email="offline@example.test", name="Test", password=uuid4().hex, role="owner",
    )
    token = workspace_context.set_context(
        workspace_name=user["workspace"], user_id=user["user_id"], role="owner", channel="web",
    )
    settings = route.load_settings()
    class Config:
        server_authoritative_runs = True

        def __getattr__(self, key):
            return getattr(settings, key)

    monkeypatch.setattr(route, "load_settings", Config)
    monkeypatch.setattr("apps.api.jarvis_api.routes.chat._resolve_visible_target", lambda *a: ("deepseek", "test"))
    monkeypatch.setattr(gate, "_POLL", 0.001)
    runs = []

    def start(**kwargs):
        rid = kwargs["run_id"]
        runs.append(rid)
        for event in (sse.MessageStart(rid, "test", "deepseek", "visible", sid),
                      sse.ContentBlockStart(0, "text"),
                      sse.ContentBlockDelta(0, "text_delta", f"reply-{len(runs)}"),
                      sse.ContentBlockStop(0), sse.MessageDelta("end_turn"), sse.MessageStop()):
            rel.append(rid, event.to_sse_line())
        return rid

    monkeypatch.setattr(detached_run, "start_user_run_detached", start)
    try:
        sid = chat_sessions.create_chat_session(title="To ture", kind=scope)["id"]

        async def send(text):
            return await route.chat_stream_v2(route.ChatStreamRequest(session_id=sid, message=text, mode=scope))

        first = await send("Vis mig den første")
        with pytest.raises(HTTPException, match="duplicate_turn_pending"):
            await send("Vis mig den første")
        second = asyncio.create_task(send("Vis mig den anden"))
        await asyncio.sleep(0)
        assert not second.done()
        assert len(chat_sessions.recent_chat_session_messages(sid, limit=10)) == 1
        rel.mark_done(runs[0])
        last = await asyncio.wait_for(second, 5)
        assert len(runs) == 2 and runs[0] != runs[1]
        assert [response.headers["X-Run-Id"] for response in (first, last)] == runs
        rel.mark_done(runs[1])
        for number, response in enumerate((first, last), 1):
            body = "".join([str(frame) async for frame in response.body_iterator])
            assert body.count(f"reply-{number}") == 1 and f"reply-{3-number}" not in body
    finally:
        for rid in runs:
            rel.mark_done(rid)
        workspace_context.reset_context(token)
