"""Transport-boundary tests for Ollama, OpenAI-compat, and DeepSeek Messages follow-up fences."""
from __future__ import annotations

import io
import json
from urllib import error as urllib_error, request as urllib_request
from uuid import uuid4
import pytest


def _tool_def(name: str) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": name,
            "parameters": {"type": "object", "properties": {}},
        },
    }


class _FakeStreamResp(io.BytesIO):
    def __init__(self, lines: list[bytes]):
        super().__init__(b"\n".join(lines) + b"\n")
        self.headers = {}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
        return False


class _FakeHttpxPostResp:
    def __init__(self, body: dict):
        self._body = body
        self.status_code = 200
        self.headers = {}
        self.text = json.dumps(body)

    def json(self) -> dict:
        return self._body


class _FakeHttpxStreamResp:
    def __init__(self, lines: list[str]):
        self._lines = list(lines)
        self.status_code = 200
        self.headers = {}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def iter_lines(self):
        yield from self._lines


@pytest.fixture
def adapter_fence_world(isolated_runtime, monkeypatch):
    from core.identity import user_db, workspace_context as ctx
    from core.runtime import db_inbox, db_routines
    from core.services import chat_sessions, inbox_binding, keyring_store
    from core.services.routine_service import RoutineService
    from core.services.routine_types import RoutineCreate, RoutinePrincipal

    monkeypatch.setattr(keyring_store, "_keyring", lambda: None)
    db_inbox._skema_klar = False
    monkeypatch.setattr(inbox_binding, "_resolvers", {})
    owner = user_db.create_user(
        email="adapter-fence@example.test", name="Owner", password=uuid4().hex, role="owner",
    )
    token = ctx.set_context(
        workspace_name=owner["workspace"], user_id=owner["user_id"], role="owner", channel="desk",
    )
    code = chat_sessions.create_chat_session(
        kind="code", workspace_kind="container", workspace_root="/fixture/repo",
    )["id"]
    service = RoutineService(RoutinePrincipal(owner["user_id"], role="owner"))
    monkeypatch.setattr(RoutineService, "_project", staticmethod(lambda view, event: None))
    monkeypatch.setattr(
        "core.tools.autonomous_tool_policy.allowed_tools_for_origin",
        lambda o: frozenset({"read_file", "write_file", "search", "bash", "read_tool_result", "call_loaded_tool"}),
    )

    def admit(*, sid=None, tools=("read_file",), vrun=None):
        from core.runtime import db_inbox_admission as adm, db_inbox_source_lifecycle as lc
        from core.services import routine_dispatch, routine_runner, routine_visible_fence as rvf

        target_sid = sid or code
        vrun_id = vrun or f"vrun-{uuid4().hex[:8]}"
        t = ctx.set_session_id(target_sid)
        try:
            view = service.create_and_activate(RoutineCreate(
                name="Adapter fence", instruction=b"Check", capability_scope="code",
                trigger_kind="interval", trigger_config={"seconds": 600, "timezone": "Europe/Copenhagen"},
                permission_policy={"tools": list(tools)},
                home_choice="CURRENT_SESSION", booking_key=f"bk-{uuid4().hex[:8]}",
                wake_allowed=True, origin_session_id=target_sid,
            ))
        finally:
            ctx.reset_context(t)
        run = db_routines.create_run(
            routine_id=view.id, idempotency_key=f"occ-{uuid4().hex[:8]}", trigger_source="schedule",
        )
        assert routine_dispatch.route_next(routine_runner.RoutineRunner()).path == "session"
        kid = adm.occurrence_key(owner["user_id"], "routine", view.id, run["run_id"])
        post = db_routines.find_inbox_post_readonly(owner["user_id"], kid)
        claim = adm.claim_item(post)["claim"]
        assert adm.start_claim(claim)
        assert adm.prepare_accept_claim(claim, run_id=vrun_id, session_id=claim["session_id"])
        assert lc.deliver(claim, run_id=vrun_id, event="accepted") is True
        assert adm.confirm_accept_claim(claim, run_id=vrun_id) is True
        fence = rvf.build_visible_routine_fence(
            routine_run_id=run["run_id"], visible_run_id=vrun_id,
            session_id=target_sid, owner_user_id=owner["user_id"],
        )
        assert fence is not None
        return view, run["run_id"], target_sid, fence

    yield owner, code, ctx, admit
    ctx.reset_context(token)


def test_ollama_followup_adapter_filters_tools_blocks_retry_on_revocation_and_allows_human(
    adapter_fence_world, monkeypatch,
):
    _owner, code, ctx, admit = adapter_fence_world
    from core.runtime import db_routines
    from core.services import routine_visible_fence as rvf, visible_followup_adapters as vfa
    from core.services.run_autonomy_context import run_identity_scope
    from core.services.visible_followup_events import FollowupDone

    monkeypatch.setattr("core.runtime.provider_router._provider_base_url", lambda **kw: "http://127.0.0.1:11434")
    monkeypatch.setattr("core.services.ollama_model_names.resolve_model_name", lambda m: m)
    monkeypatch.setattr("core.services.ollama_usage.bogfoer_ollama_kald", lambda **kw: None)
    monkeypatch.setattr(vfa.time, "sleep", lambda _s: None)

    ollama_ok = [
        b'{"message":{"role":"assistant","content":"ok"},"done":false}',
        b'{"message":{"role":"assistant","content":""},"done":true,"prompt_eval_count":5,"eval_count":2}',
    ]
    offered = [_tool_def("read_file"), _tool_def("write_file"), _tool_def("bash")]
    view, _run_id, _sid, fence = admit(sid=code, tools=("read_file",))

    sent_tools = []
    def _urlopen_ok(req, timeout=90):
        body = json.loads(req.data.decode("utf-8"))
        sent_tools.append([d["function"]["name"] for d in (body.get("tools") or [])])
        return _FakeStreamResp(ollama_ok)
    monkeypatch.setattr(vfa.urllib_request, "urlopen", _urlopen_ok)

    # 1. Direct adapter call intersects tools under active routine fence.
    with rvf.activate_visible_routine_fence(fence):
        evs = list(vfa.OllamaFollowupAdapter().stream_followup(
            model="glm-5.2:cloud", base_messages=[{"role": "user", "content": "check"}],
            exchanges=[], tool_definitions=offered,
        ))
    assert any(isinstance(e, FollowupDone) and e.text == "ok" for e in evs)
    assert sent_tools == [["read_file"]]

    # 2. Revoke during attempt 0 (HTTP 503) -> attempt 1 NEVER opens urlopen, raises RoutineFenceDenied.
    retry_calls = []
    def _urlopen_503_and_revoke(req, timeout=90):
        retry_calls.append(req.full_url)
        db_routines.transition_routine(view.id, to_status="paused")
        raise urllib_error.HTTPError(req.full_url, 503, "Service Unavailable", {}, io.BytesIO(b"busy"))
    monkeypatch.setattr(vfa.urllib_request, "urlopen", _urlopen_503_and_revoke)
    with rvf.activate_visible_routine_fence(fence):
        with pytest.raises(rvf.RoutineFenceDenied):
            list(vfa.OllamaFollowupAdapter().stream_followup(
                model="glm-5.2:cloud", base_messages=[{"role": "user", "content": "check"}],
                exchanges=[], tool_definitions=offered,
            ))
        # Already revoked inside context -> 0 additional urlopen calls.
        with pytest.raises(rvf.RoutineFenceDenied):
            list(vfa.OllamaFollowupAdapter().stream_followup(
                model="glm-5.2:cloud", base_messages=[{"role": "user", "content": "check"}],
                exchanges=[], tool_definitions=offered,
            ))
    assert len(retry_calls) == 1

    # 3. Ordinary human turn on the EXACT SAME session gets full unfiltered tools.
    monkeypatch.setattr(vfa.urllib_request, "urlopen", _urlopen_ok)
    t_sid = ctx.set_session_id(code)
    try:
        with run_identity_scope("visible-human-ollama", origin=""):
            evs_h = list(vfa.OllamaFollowupAdapter().stream_followup(
                model="glm-5.2:cloud", base_messages=[{"role": "user", "content": "edit"}],
                exchanges=[], tool_definitions=offered,
            ))
    finally:
        ctx.reset_context(t_sid)
    assert any(isinstance(e, FollowupDone) and e.text == "ok" for e in evs_h)
    assert sent_tools[-1] == ["read_file", "write_file", "bash"]


def _stub_compat_build(monkeypatch, recorded_tools: list[list[str]]):
    from core.services import visible_followup_adapters as vfa

    def _fake_build(self, *, model, messages, tool_definitions=None, **kw):
        recorded_tools.append([d["function"]["name"] for d in (tool_definitions or [])])
        body = json.dumps({"model": model, "tools": tool_definitions or []}).encode("utf-8")
        return urllib_request.Request("https://mock.local/v1/chat/completions", data=body, method="POST")

    monkeypatch.setattr(vfa.OpenAICompatFollowupAdapter, "_build_request", _fake_build)


def _sse_ok_lines() -> list[bytes]:
    return [
        b'data: {"choices":[{"index":0,"delta":{"content":"ok"},"finish_reason":null}]}',
        b"",
        b'data: {"choices":[{"index":0,"delta":{},"finish_reason":"stop"}],"usage":{"prompt_tokens":5,"completion_tokens":2}}',
        b"",
        b"data: [DONE]",
        b"",
    ]


def _sse_length_lines() -> list[bytes]:
    return [
        b'data: {"choices":[{"index":0,"delta":{"reasoning_content":"still thinking"},"finish_reason":null}]}',
        b"",
        b'data: {"choices":[{"index":0,"delta":{},"finish_reason":"length"}],"usage":{"prompt_tokens":5,"completion_tokens":100}}',
        b"",
        b"data: [DONE]",
        b"",
    ]


def test_openai_compat_followup_adapter_filters_tools_and_allows_human(adapter_fence_world, monkeypatch):
    _owner, code, ctx, admit = adapter_fence_world
    from core.services import routine_visible_fence as rvf, visible_followup_adapters as vfa
    from core.services.run_autonomy_context import run_identity_scope
    from core.services.visible_followup_events import FollowupDone

    built_tools: list[list[str]] = []
    _stub_compat_build(monkeypatch, built_tools)
    monkeypatch.setattr(vfa.urllib_request, "urlopen", lambda req, timeout=180: _FakeStreamResp(_sse_ok_lines()))

    offered = [_tool_def("read_file"), _tool_def("write_file"), _tool_def("bash")]
    _view, _run_id, sid, fence = admit(sid=code, tools=("read_file",))
    adapter = vfa.OpenAICompatFollowupAdapter(provider_id="deepseek")
    with rvf.activate_visible_routine_fence(fence):
        evs = list(adapter.stream_followup(
            model="deepseek-v4-flash", base_messages=[{"role": "user", "content": "check"}],
            exchanges=[], tool_definitions=offered, session_id=sid,
        ))
    assert any(isinstance(e, FollowupDone) and e.text == "ok" for e in evs)
    assert built_tools == [["read_file"]]

    # Ordinary human turn on the same session gets full unfiltered tools.
    t_sid = ctx.set_session_id(code)
    try:
        with run_identity_scope("visible-human-compat", origin=""):
            evs_h = list(adapter.stream_followup(
                model="deepseek-v4-flash", base_messages=[{"role": "user", "content": "edit"}],
                exchanges=[], tool_definitions=offered, session_id=code,
            ))
    finally:
        ctx.reset_context(t_sid)
    assert any(isinstance(e, FollowupDone) and e.text == "ok" for e in evs_h)
    assert built_tools[-1] == ["read_file", "write_file", "bash"]


def test_openai_compat_followup_adapter_length_retry_positive_control(adapter_fence_world, monkeypatch):
    _owner, code, _ctx, admit = adapter_fence_world
    from core.services import routine_visible_fence as rvf, visible_followup_adapters as vfa
    from core.services.visible_followup_events import FollowupDone

    built_tools: list[list[str]] = []
    _stub_compat_build(monkeypatch, built_tools)
    calls = []
    def _urlopen(req, timeout=180):
        calls.append(req.full_url)
        return _FakeStreamResp(_sse_length_lines() if len(calls) == 1 else _sse_ok_lines())
    monkeypatch.setattr(vfa.urllib_request, "urlopen", _urlopen)

    _view, _run_id, sid, fence = admit(sid=code, tools=("read_file",))
    adapter = vfa.OpenAICompatFollowupAdapter(provider_id="deepseek")
    with rvf.activate_visible_routine_fence(fence):
        evs = list(adapter.stream_followup(
            model="deepseek-v4-flash", base_messages=[{"role": "user", "content": "check"}],
            exchanges=[], tool_definitions=[_tool_def("read_file")], session_id=sid,
        ))
    assert any(isinstance(e, FollowupDone) and e.text == "ok" for e in evs)
    assert len(calls) == 2


def test_openai_compat_followup_adapter_length_retry_revoked_blocks_second_request(
    adapter_fence_world, monkeypatch,
):
    _owner, code, _ctx, admit = adapter_fence_world
    from core.runtime import db_routines
    from core.services import routine_visible_fence as rvf, visible_followup_adapters as vfa

    built_tools: list[list[str]] = []
    _stub_compat_build(monkeypatch, built_tools)
    calls = []
    view, _run_id, sid, fence = admit(sid=code, tools=("read_file",))
    def _urlopen_revoke(req, timeout=180):
        calls.append(req.full_url)
        db_routines.transition_routine(view.id, to_status="paused")
        return _FakeStreamResp(_sse_length_lines())
    monkeypatch.setattr(vfa.urllib_request, "urlopen", _urlopen_revoke)

    adapter = vfa.OpenAICompatFollowupAdapter(provider_id="deepseek")
    with rvf.activate_visible_routine_fence(fence):
        with pytest.raises(rvf.RoutineFenceDenied):
            list(adapter.stream_followup(
                model="deepseek-v4-flash", base_messages=[{"role": "user", "content": "check"}],
                exchanges=[], tool_definitions=[_tool_def("read_file")], session_id=sid,
            ))
        # Direct call while already revoked never reaches urlopen.
        with pytest.raises(rvf.RoutineFenceDenied):
            list(adapter.stream_followup(
                model="deepseek-v4-flash", base_messages=[{"role": "user", "content": "check"}],
                exchanges=[], tool_definitions=[_tool_def("read_file")], session_id=sid,
            ))
    assert len(calls) == 1


def test_deepseek_messages_post_stream_and_followup_adapter_fence_and_human_bypass(
    adapter_fence_world, monkeypatch,
):
    _owner, code, ctx, admit = adapter_fence_world
    from core.runtime import db_routines
    from core.services import deepseek_messages_adapter as dma, routine_visible_fence as rvf
    from core.services.run_autonomy_context import run_identity_scope
    from core.services.visible_followup_events import FollowupDone

    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")  # pragma: allowlist secret
    post_tools: list[list[str]] = []
    stream_tools: list[list[str]] = []
    post_body = {
        "id": "msg_1", "type": "message", "role": "assistant", "model": "deepseek-chat",
        "content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn",
        "usage": {"input_tokens": 5, "output_tokens": 2},
    }
    stream_lines = [
        'data: {"type":"message_start","message":{"model":"deepseek-chat","usage":{"input_tokens":5}}}',
        'data: {"type":"content_block_start","index":0,"content_block":{"type":"text","text":""}}',
        'data: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"ok"}}',
        'data: {"type":"message_delta","delta":{"stop_reason":"end_turn"},"usage":{"output_tokens":2}}',
        "data: [DONE]",
    ]

    def _fake_post(url, headers=None, json=None, timeout=None):
        post_tools.append([t["name"] for t in ((json or {}).get("tools") or [])])
        return _FakeHttpxPostResp(post_body)

    def _fake_stream(method, url, headers=None, json=None, timeout=None):
        stream_tools.append([t["name"] for t in ((json or {}).get("tools") or [])])
        return _FakeHttpxStreamResp(stream_lines)

    monkeypatch.setattr(dma.httpx, "post", _fake_post)
    monkeypatch.setattr(dma.httpx, "stream", _fake_stream)

    offered = [_tool_def("read_file"), _tool_def("write_file"), _tool_def("bash")]
    view, _run_id, sid, fence = admit(sid=code, tools=("read_file",))
    adapter = dma.DeepSeekMessagesFollowupAdapter()

    with rvf.activate_visible_routine_fence(fence):
        # 1. Active routine intersects tools across post, stream, and direct followup adapter.
        r_post = dma.send_messages_request(
            messages=[{"role": "user", "content": "check"}], tools=offered,
            api_key="test-key", record_budget=False,  # pragma: allowlist secret
        )
        assert r_post.text == "ok"
        s_evs = list(dma.iter_messages_stream_events(
            messages=[{"role": "user", "content": "check"}], tools=offered,
            api_key="test-key", record_budget=False,  # pragma: allowlist secret
        ))
        assert any(e.get("kind") == "done" and e.get("full_text") == "ok" for e in s_evs)
        f_evs = list(adapter.stream_followup(
            model="deepseek-chat", base_messages=[{"role": "user", "content": "check"}],
            exchanges=[], tool_definitions=offered, session_id=sid,
        ))
        assert any(isinstance(e, FollowupDone) and e.text == "ok" for e in f_evs)
        assert post_tools == [["read_file"]]
        assert stream_tools == [["read_file"], ["read_file"]]

        # 2. Revoke inside active context -> all 3 entrypoints raise RoutineFenceDenied with 0 new calls.
        db_routines.transition_routine(view.id, to_status="paused")
        with pytest.raises(rvf.RoutineFenceDenied):
            dma.send_messages_request(
                messages=[{"role": "user", "content": "check"}], tools=offered,
                api_key="test-key", record_budget=False,  # pragma: allowlist secret
            )
        with pytest.raises(rvf.RoutineFenceDenied):
            list(dma.iter_messages_stream_events(
                messages=[{"role": "user", "content": "check"}], tools=offered,
                api_key="test-key", record_budget=False,  # pragma: allowlist secret
            ))
        with pytest.raises(rvf.RoutineFenceDenied):
            list(adapter.stream_followup(
                model="deepseek-chat", base_messages=[{"role": "user", "content": "check"}],
                exchanges=[], tool_definitions=offered, session_id=sid,
            ))
    assert len(post_tools) == 1 and len(stream_tools) == 2

    # 3. Ordinary human turn on the EXACT SAME session passes full unfiltered tools.
    t_sid = ctx.set_session_id(code)
    try:
        with run_identity_scope("visible-human-ds", origin=""):
            r_h = dma.send_messages_request(
                messages=[{"role": "user", "content": "edit"}], tools=offered,
                api_key="test-key", record_budget=False,  # pragma: allowlist secret
            )
            f_h = list(adapter.stream_followup(
                model="deepseek-chat", base_messages=[{"role": "user", "content": "edit"}],
                exchanges=[], tool_definitions=offered, session_id=code,
            ))
    finally:
        ctx.reset_context(t_sid)
    assert r_h.text == "ok"
    assert any(isinstance(e, FollowupDone) and e.text == "ok" for e in f_h)
    assert post_tools[-1] == ["read_file", "write_file", "bash"]
    assert stream_tools[-1] == ["read_file", "write_file", "bash"]


@pytest.mark.parametrize("name", [
    "synthesize_nonthinking_rescue", "synthesize_final_answer", "synthesize_continuation",
])
def test_synthesis_preserves_typed_authority_denial(isolated_runtime, monkeypatch, name):
    from core.services import visible_followup
    from core.services.routine_visible_fence import RoutineFenceDenied
    def denied(**kw):
        raise RoutineFenceDenied("revoked")
    monkeypatch.setattr(visible_followup, "stream_visible_followup", denied)
    if name == "synthesize_nonthinking_rescue":
        from types import SimpleNamespace
        monkeypatch.setattr("core.services.provider_adapter.resolve_profile", lambda *a: SimpleNamespace(
            api_family="chat-completions", requires_reasoning_replay="required"))
    kwargs = dict(provider="deepseek", model="test-model", base_messages=[], exchanges=[])
    if name == "synthesize_continuation":
        kwargs["partial_text"] = "Already streamed"
    with pytest.raises(RoutineFenceDenied):
        getattr(visible_followup, name)(**kwargs)
