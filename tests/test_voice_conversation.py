"""Only spoken requests may talk alongside their own server-owned work."""
import contextvars
from uuid import uuid4

import pytest
from fastapi import HTTPException


@pytest.mark.asyncio
async def test_real_voice_post_and_two_replies_while_parent_open(isolated_runtime, monkeypatch):
    from apps.api.jarvis_api.routes import chat_stream_v2 as route
    from core.identity import user_db, workspace_context as wc
    from core.services import chat_sessions, run_event_log as log, visible_model as vm
    from core.services.prompt_contract import DYNAMIC_TAIL_SENTINEL, PromptAssembly
    from core.services.visible_runs_sections import detached_run
    from core.services.visible_followup_lean import build_lean_base_messages
    from core.services import cheap_provider_runtime as provider
    from core.services import voice_conversation as voice

    user = user_db.create_user(email="voice@example.test", name="Test", password=uuid4().hex, role="owner")
    token = wc.set_context(workspace_name=user["workspace"], user_id=user["user_id"], role="owner", channel="web")
    original = route.load_settings()

    class Config:
        server_authoritative_runs = True

        def __getattr__(self, key):
            return getattr(original, key)

    monkeypatch.setattr(route, "load_settings", Config)
    monkeypatch.setattr("apps.api.jarvis_api.routes.chat._resolve_visible_target", lambda *a: ("deepseek", "deepseek-v4-flash"))
    assembly = PromptAssembly("chat", "Identitet" + DYNAMIC_TAIL_SENTINEL + "Fakta", [], [], [], [],
                              transcript_messages=[{"role": "user", "content": "Undersøg det"}])
    monkeypatch.setattr(vm, "build_visible_chat_prompt_assembly", lambda **kw: assembly)
    monkeypatch.setattr(vm, "visible_execution_readiness", lambda: {})
    monkeypatch.setattr(vm, "_member_context_user_id", lambda: "")
    calls = []
    workers = []

    def start(**kw):
        workers.append(contextvars.copy_context())
        return kw["run_id"]

    def model(**kw):
        calls.append(kw)
        return {"text": "<think>skjult</think>Mit svar " + str(len(calls)), "output_tokens": 4}

    monkeypatch.setattr(detached_run, "start_user_run_detached", start)
    monkeypatch.setattr(provider, "_execute_openai_compatible_chat", model)
    rid = None
    try:
        sid = chat_sessions.create_chat_session(title="Stemme", kind="chat")["id"]
        other = chat_sessions.create_chat_session(title="Anden", kind="chat")["id"]
        request = route.ChatStreamRequest(session_id=sid, message="Undersøg det", mode="chat", voice_mode=True)
        response = await route.chat_stream_v2(request)
        rid = response.headers["X-Run-Id"]
        log.alias("inner-voice", rid)

        def prompt(session=sid):
            return vm._build_visible_chat_messages_for_github("Undersøg det", session_id=session, provider="deepseek")

        assert "[SAMTALEMODE]" not in str(prompt())
        assert "[SAMTALEMODE]" not in str(workers[0].run(prompt, other))
        messages = workers[0].run(prompt)
        assert "[SAMTALEMODE]" in messages[0]["content"] and "Identitet" in messages[0]["content"]
        assert "[SAMTALEMODE]" in str(build_lean_base_messages(messages)[0])
        assert "[SAMTALEMODE]" not in assembly.text

        def reply(text, session=sid, run="inner-voice"):
            return route.voice_reply(route.VoiceReply(session_id=session, run_id=run, message=text))

        with pytest.raises(HTTPException):
            reply("Hej", other)
        with pytest.raises(HTTPException):
            reply("Hej", run="stale")
        assert not calls
        with monkeypatch.context() as m:
            m.setattr(wc, "current_token_enhed", lambda: ("other", "other"))
            with pytest.raises(HTTPException) as denied:
                reply("Anden enhed")
            assert denied.value.status_code == 403
        assert not calls
        assert reply("Hvad tænker du?")["text"] == "Mit svar 1"
        assert reply("Og hvad så?")["text"] == "Mit svar 2"
        assert len(workers) == 1 and len(calls) == 2 and log.is_open(rid)
        assert all(not call.get("tools") and call["provider"] == "deepseek" for call in calls)
        assert "Mit svar 1" in str(calls[1]["messages"]) and "skjult" not in str(calls[1]["messages"])
        assert "baggrunden" in calls[0]["messages"][0]["content"]
        assert len(chat_sessions.recent_chat_session_messages(sid, limit=10)) == 1
        assert voice.is_reply() is False
        with pytest.raises(HTTPException):
            reply(" ")
        log.mark_done(rid)
        log.mark_done(rid)
        with pytest.raises(HTTPException):
            reply("Efter afslutning")
        rows = chat_sessions.recent_chat_session_messages(sid, limit=10)
        assert [row["content"] for row in rows] == [
            "Undersøg det", "Hvad tænker du?", "Mit svar 1", "Og hvad så?", "Mit svar 2",
        ]
    finally:
        if rid:
            log.mark_done(rid)
        wc.reset_context(token)


def test_side_speech_racing_completion_and_access_change(monkeypatch):
    from types import SimpleNamespace
    from core.services import voice_conversation as voice, visible_model, identity_guard
    from core.identity import kode_adgang, session_access
    from core.tools.tool_scoping import current_tool_scope

    monkeypatch.setattr(voice, "identity", lambda: ("u", "workspace", "owner", ("mobile", "app")))
    monkeypatch.setattr(session_access, "maa_tilgaa_session", lambda s: s == "sid")
    monkeypatch.setattr(kode_adgang, "kode_tilladt", lambda s: False)
    monkeypatch.setattr(identity_guard, "guard_incoming", lambda *a, **k: None)
    job = voice.Conversation("sid", "deepseek", "visible", "think", "code", owner=voice.identity())
    output = []
    monkeypatch.setattr(job, "_persist", lambda turns: output.extend(turns))
    with pytest.raises(PermissionError):
        job.reply("Må ikke nå modellen")
    monkeypatch.setattr(kode_adgang, "kode_tilladt", lambda s: True)
    monkeypatch.setattr(job, "_record_cost", lambda result: None)

    def complete(**kwargs):
        assert current_tool_scope() == "code" and voice.is_reply()
        with pytest.raises(BlockingIOError):
            job.reply("Ingen parallel handling")
        job.finish()
        return SimpleNamespace(text="Talesvar.<thinking>skjult")

    monkeypatch.setattr(visible_model, "execute_visible_model", complete)
    assert job.reply("Et andet emne") == "Talesvar."
    assert output == [{"role": "user", "content": "Et andet emne"}, {"role": "assistant", "content": "Talesvar."}]
    assert not voice.is_reply()
    with pytest.raises(BlockingIOError):
        job.reply("For sent")
