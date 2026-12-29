"""Focused transport-boundary tests for lower request/retry and follow-up routine fences."""
from __future__ import annotations

import json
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


class _FakeUrllibResp:
    def __init__(self, body: dict):
        self._raw = json.dumps(body).encode("utf-8")
        self.headers = {}

    def read(self) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


@pytest.fixture
def lower_fence_world(isolated_runtime, monkeypatch):
    from core.identity import user_db, workspace_context as ctx
    from core.runtime import db_inbox, db_routines
    from core.services import chat_sessions, inbox_binding, keyring_store
    from core.services.routine_service import RoutineService
    from core.services.routine_types import RoutineCreate, RoutinePrincipal

    monkeypatch.setattr(keyring_store, "_keyring", lambda: None)
    db_inbox._skema_klar = False
    monkeypatch.setattr(inbox_binding, "_resolvers", {})
    owner = user_db.create_user(
        email="lower-fence@example.test", name="Owner", password=uuid4().hex, role="owner",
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
                name="Lower fence", instruction=b"Check", capability_scope="code",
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


def _stub_compat_egress(monkeypatch):
    from core.services import cheap_provider_runtime, cheap_provider_runtime_adapters, egress_routing

    monkeypatch.setattr(cheap_provider_runtime, "_require_credentials", lambda **kw: {"api_key": "test-key"})  # pragma: allowlist secret
    monkeypatch.setattr(cheap_provider_runtime_adapters, "_resolve_egress_proxy", lambda **kw: None)
    monkeypatch.setattr(egress_routing, "resolve_v6bind_source", lambda *a, **kw: None)
    monkeypatch.setattr(egress_routing, "resolve_nat64", lambda *a, **kw: False)


def _reasoning_exhausted_payload() -> dict:
    return {
        "choices": [{
            "index": 0,
            "finish_reason": "length",
            "message": {
                "role": "assistant",
                "content": "",
                "reasoning_content": "thinking used entire budget",
                "reasoning": "thinking used entire budget",
            },
        }],
        "usage": {"prompt_tokens": 10, "completion_tokens": 256},
    }


def test_openai_compat_reasoning_exhausted_retry_positive_control(lower_fence_world, monkeypatch):
    _owner, _code, _ctx, admit = lower_fence_world
    from core.services import cheap_provider_runtime_adapters as cpa, routine_visible_fence as rvf

    _stub_compat_egress(monkeypatch)
    exhausted = _reasoning_exhausted_payload()
    ok_body = {
        "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "done"}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 4},
    }
    _view_ok, _r_ok, _sid_ok, fence_ok = admit()
    ok_calls = []
    def _urlopen_ok(req, timeout=30):
        ok_calls.append(req.full_url)
        return _FakeUrllibResp(exhausted if len(ok_calls) == 1 else ok_body)
    monkeypatch.setattr(cpa.urllib_request, "urlopen", _urlopen_ok)
    with rvf.activate_visible_routine_fence(fence_ok):
        res = cpa._execute_openai_compatible_chat(
            provider="deepseek", model="deepseek-v4-flash", auth_profile="default",
            base_url="https://mock.local/v1", message="ping", extra_body={"max_tokens": 256},
        )
    assert res["text"] == "done" and len(ok_calls) == 2


def test_openai_compat_reasoning_exhausted_retry_revoked_blocks_second_request(lower_fence_world, monkeypatch):
    _owner, _code, _ctx, admit = lower_fence_world
    from core.runtime import db_routines
    from core.services import cheap_provider_runtime_adapters as cpa, routine_visible_fence as rvf

    _stub_compat_egress(monkeypatch)
    exhausted = _reasoning_exhausted_payload()
    # Revoke between attempt 1 and internal retry attempt 2 -> second HTTP call NEVER fires.
    view, _run_id, _sid, fence = admit()
    calls = []
    def _urlopen_revoke(req, timeout=30):
        calls.append(req.full_url)
        db_routines.transition_routine(view.id, to_status="paused")
        return _FakeUrllibResp(exhausted)
    monkeypatch.setattr(cpa.urllib_request, "urlopen", _urlopen_revoke)
    with rvf.activate_visible_routine_fence(fence):
        with pytest.raises(rvf.RoutineFenceDenied):
            cpa._execute_openai_compatible_chat(
                provider="deepseek", model="deepseek-v4-flash", auth_profile="default",
                base_url="https://mock.local/v1", message="ping", extra_body={"max_tokens": 256},
            )
    assert len(calls) == 1


def test_lower_transport_helpers_deny_revoked_routine_without_swallowing(lower_fence_world, monkeypatch):
    _owner, _code, _ctx, admit = lower_fence_world
    from core.runtime import db_routines
    from core.services import (
        cheap_provider_runtime_adapters as cpa,
        cheap_provider_runtime_streaming as cps,
        non_visible_lane_execution as nvle,
        routine_visible_fence as rvf,
    )

    _stub_compat_egress(monkeypatch)
    view, _run_id, _sid, fence = admit()

    transport_calls = []
    monkeypatch.setattr(cps.httpx, "stream", lambda *a, **kw: transport_calls.append("stream"))
    monkeypatch.setattr(cps.httpx, "post", lambda *a, **kw: transport_calls.append("post"))
    monkeypatch.setattr(cpa.httpx, "Client", lambda *a, **kw: transport_calls.append("client"))
    monkeypatch.setattr(cpa.urllib_request, "urlopen", lambda *a, **kw: transport_calls.append("urllib"))
    monkeypatch.setattr(nvle.urllib_request, "urlopen", lambda *a, **kw: transport_calls.append("copilot"))
    monkeypatch.setattr(nvle, "get_copilot_session_token", lambda **kw: transport_calls.append("copilot_tok") or "tok")

    with rvf.activate_visible_routine_fence(fence):
        # Activate while authorized, then revoke inside context to exercise each transport guard.
        db_routines.transition_routine(view.id, to_status="paused")
        with pytest.raises(rvf.RoutineFenceDenied):
            list(cps._iter_openai_compatible_chat_events(
                provider="deepseek", model="deepseek-v4-flash", auth_profile="default",
                base_url="https://mock.local/v1", messages=[{"role": "user", "content": "hi"}],
            ))
        with pytest.raises(rvf.RoutineFenceDenied):
            cps._execute_openai_codex_chat(
                model="gpt-5.4", auth_profile="codex", base_url="https://mock.local", message="hi",
            )
        with pytest.raises(rvf.RoutineFenceDenied):
            list(cps._iter_openai_codex_chat_events(
                model="gpt-5.4", auth_profile="codex", base_url="https://mock.local", message="hi",
            ))
        with pytest.raises(rvf.RoutineFenceDenied):
            cpa._execute_local_ollama_chat(model="glm-5.2:cloud", base_url="http://127.0.0.1:11434", message="hi")
        with pytest.raises(rvf.RoutineFenceDenied):
            cpa._http_json("https://mock.local/v1/chat/completions", provider="deepseek", payload={})
        with pytest.raises(rvf.RoutineFenceDenied):
            cpa._http_json_httpx("https://mock.local/v1/chat/completions", provider="groq", payload={})
        with pytest.raises(rvf.RoutineFenceDenied):
            nvle._post_github_copilot_chat_completion(payload={}, profile="default")

    assert transport_calls == []


def test_followup_dispatcher_filters_tools_preserves_pins_and_propagates_denial(lower_fence_world, monkeypatch):
    _owner, code, _ctx, admit = lower_fence_world
    from core.runtime import db_routines
    from core.services import (
        cheap_provider_runtime,
        routine_visible_fence as rvf,
        session_tool_pin,
        visible_followup,
        visible_model,
    )
    from core.services.run_autonomy_context import run_identity_scope
    from core.services.visible_followup_codex_adapter import CodexFollowupAdapter
    from core.services.visible_followup_events import FollowupDone

    # Pre-pin shared session for ordinary human turns.
    with run_identity_scope("visible-human-pin", origin=""):
        session_tool_pin.resolve(
            code, ["read_file", "write_file", "search"],
            allowed_names={"read_file", "write_file", "search", "bash"},
        )
    pin_before = list(session_tool_pin.get_pinned(code))
    assert "write_file" in pin_before

    monkeypatch.setattr(
        visible_model, "_provider_router_config",
        lambda provider="": {"auth_profile": "codex", "base_url": "https://mock.local"},
    )
    seen_tools = []
    def _fake_codex_stream(**kw):
        seen_tools.append([d["function"]["name"] for d in (kw.get("tools") or [])])
        yield {"kind": "delta", "text": "ok"}
        yield {"kind": "done", "full_text": "ok", "input_tokens": 2, "output_tokens": 1, "model_used": "gpt-5.4"}
    monkeypatch.setattr(cheap_provider_runtime, "_iter_openai_codex_chat_events", _fake_codex_stream)

    offered = [_tool_def("read_file"), _tool_def("write_file"), _tool_def("bash")]
    view, _run_id, sid, fence = admit(sid=code, tools=("read_file",))
    with rvf.activate_visible_routine_fence(fence):
        events = list(visible_followup.stream_visible_followup(
            provider="openai-codex", model="gpt-5.4",
            base_messages=[{"role": "user", "content": "check"}],
            exchanges=[], tool_definitions=offered, session_id=sid,
        ))
    assert any(isinstance(e, FollowupDone) and e.text == "ok" for e in events)
    assert seen_tools == [["read_file"]]
    assert [d["function"]["name"] for d in offered] == ["read_file", "write_file", "bash"]
    assert list(session_tool_pin.get_pinned(code)) == pin_before

    # Mid-flight RoutineFenceDenied from lower transport must NOT be swallowed into FollowupFailed.
    def _raise_midflight(**kw):
        raise rvf.RoutineFenceDenied("revoked_midflight")
        yield  # pragma: no cover
    monkeypatch.setattr(cheap_provider_runtime, "_iter_openai_codex_chat_events", _raise_midflight)
    with rvf.activate_visible_routine_fence(fence):
        with pytest.raises(rvf.RoutineFenceDenied, match="revoked_midflight"):
            list(CodexFollowupAdapter().stream_followup(
                model="gpt-5.4", base_messages=[{"role": "user", "content": "check"}],
                exchanges=[], tool_definitions=offered,
            ))

    # Revoked routine denies at dispatcher and direct adapter with 0 transport calls.
    monkeypatch.setattr(cheap_provider_runtime, "_iter_openai_codex_chat_events", _fake_codex_stream)
    with rvf.activate_visible_routine_fence(fence):
        db_routines.transition_routine(view.id, to_status="paused")
        with pytest.raises(rvf.RoutineFenceDenied):
            list(visible_followup.stream_visible_followup(
                provider="openai-codex", model="gpt-5.4",
                base_messages=[{"role": "user", "content": "check"}],
                exchanges=[], tool_definitions=offered, session_id=sid,
            ))
        with pytest.raises(rvf.RoutineFenceDenied):
            list(CodexFollowupAdapter().stream_followup(
                model="gpt-5.4", base_messages=[{"role": "user", "content": "check"}],
                exchanges=[], tool_definitions=offered,
            ))
    assert len(seen_tools) == 1


def test_ordinary_human_and_system_heartbeat_bypass_guards(lower_fence_world, monkeypatch):
    _owner, code, ctx, admit = lower_fence_world
    from core.services import (
        cheap_provider_runtime,
        cheap_provider_runtime_adapters as cpa,
        visible_followup,
        visible_model,
    )
    from core.services.run_autonomy_context import run_identity_scope
    from core.services.visible_followup_events import FollowupDone

    _stub_compat_egress(monkeypatch)
    monkeypatch.setattr("core.services.ollama_usage.bogfoer_ollama_kald_status", lambda **kw: (0.0, True))
    # Admit a routine on the same CURRENT_SESSION so a routine exists for `code`.
    admit(sid=code, tools=("read_file",))

    # 1. Ordinary human turn on the exact same CURRENT_SESSION sees full unfiltered tools.
    monkeypatch.setattr(
        visible_model, "_provider_router_config",
        lambda provider="": {"auth_profile": "codex", "base_url": "https://mock.local"},
    )
    human_tools = []
    def _fake_codex(**kw):
        human_tools.append([d["function"]["name"] for d in (kw.get("tools") or [])])
        yield {"kind": "done", "full_text": "human-ok", "input_tokens": 1, "output_tokens": 1, "model_used": "gpt-5.4"}
    monkeypatch.setattr(cheap_provider_runtime, "_iter_openai_codex_chat_events", _fake_codex)
    offered = [_tool_def("read_file"), _tool_def("write_file"), _tool_def("bash")]
    t_sid = ctx.set_session_id(code)
    try:
        with run_identity_scope("visible-human-turn", origin=""):
            evs = list(visible_followup.stream_visible_followup(
                provider="openai-codex", model="gpt-5.4",
                base_messages=[{"role": "user", "content": "edit"}],
                exchanges=[], tool_definitions=offered, session_id=code,
            ))
    finally:
        ctx.reset_context(t_sid)
    assert any(isinstance(e, FollowupDone) and e.text == "human-ok" for e in evs)
    assert human_tools == [["read_file", "write_file", "bash"]]

    # 2. System heartbeat / cheap-lane call with NO user home succeeds cleanly.
    def _fake_urlopen(req, timeout=30):
        if req.full_url.endswith("/api/chat"):
            return _FakeUrllibResp({"message": {"content": "hb-ollama"}, "prompt_eval_count": 3, "eval_count": 2})
        return _FakeUrllibResp({
            "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "hb-compat"}}],
            "usage": {"prompt_tokens": 3, "completion_tokens": 2},
        })
    monkeypatch.setattr(cpa.urllib_request, "urlopen", _fake_urlopen)
    t_sys = ctx.set_context(workspace_name="", user_id="", role="", channel="")
    try:
        with run_identity_scope("heartbeat-1", origin="heartbeat"):
            r_compat = cpa._execute_openai_compatible_chat(
                provider="deepseek", model="deepseek-v4-flash", auth_profile="default",
                base_url="https://mock.local/v1", message="heartbeat",
            )
            r_ollama = cpa._execute_local_ollama_chat(
                model="glm-5.2:cloud", base_url="http://127.0.0.1:11434", message="heartbeat",
            )
    finally:
        ctx.reset_context(t_sys)
    assert r_compat["text"] == "hb-compat"
    assert r_ollama["text"] == "hb-ollama"
