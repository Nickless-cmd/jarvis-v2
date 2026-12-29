"""Focused tests for model-request and tool-array routine fences (transport-only mocks)."""
from __future__ import annotations

import io
import json
from types import SimpleNamespace
from uuid import uuid4
import pytest


def _tool_def(name: str) -> dict:
    return {"type": "function", "function": {"name": name, "description": name, "parameters": {"type": "object", "properties": {}}}}


@pytest.fixture
def model_fence_world(isolated_runtime, monkeypatch):
    from core.identity import user_db, workspace_context as ctx
    from core.runtime import db_inbox, db_routines
    from core.services import chat_sessions, inbox_binding, keyring_store
    from core.services.routine_service import RoutineService
    from core.services.routine_types import RoutineCreate, RoutinePrincipal

    monkeypatch.setattr(keyring_store, "_keyring", lambda: None)
    db_inbox._skema_klar = False
    monkeypatch.setattr(inbox_binding, "_resolvers", {})
    owner = user_db.create_user(
        email="vm-fence@example.test", name="Owner", password=uuid4().hex, role="owner",
    )
    token = ctx.set_context(
        workspace_name=owner["workspace"], user_id=owner["user_id"], role="owner", channel="desk",
    )
    code = chat_sessions.create_chat_session(
        kind="code", workspace_kind="container", workspace_root="/fixture/repo",
    )["id"]
    code2 = chat_sessions.create_chat_session(
        kind="code", workspace_kind="container", workspace_root="/fixture/repo",
    )["id"]
    service = RoutineService(RoutinePrincipal(owner["user_id"], role="owner"))
    monkeypatch.setattr(RoutineService, "_project", staticmethod(lambda view, event: None))
    monkeypatch.setattr("core.tools.autonomous_tool_policy.allowed_tools_for_origin",
                        lambda o: frozenset({"read_file", "write_file", "search", "bash", "read_tool_result", "call_loaded_tool"}))

    def admit(*, sid=None, tools=("read_file",), vrun=None):
        from core.runtime import db_inbox_admission as adm, db_inbox_source_lifecycle as lc
        from core.services import routine_dispatch, routine_runner, routine_visible_fence as rvf

        target_sid = sid or code
        vrun_id = vrun or f"vrun-{uuid4().hex[:8]}"
        t = ctx.set_session_id(target_sid)
        try:
            view = service.create_and_activate(RoutineCreate(
                name="Model fence", instruction=b"Check", capability_scope="code",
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

    yield owner, code, code2, ctx, admit
    ctx.reset_context(token)


def test_openai_compat_retry_revokes_between_attempts_blocks_second_request(model_fence_world, monkeypatch):
    _owner, code, _code2, _ctx, admit = model_fence_world
    from core.runtime import db_routines
    from core.services import cheap_provider_runtime, routine_visible_fence as rvf, visible_model, visible_model_adapters
    from core.tools import copilot_tool_pruning, simple_tools

    view, _run_id, sid, fence = admit(tools=("read_file",))
    req_names = list(copilot_tool_pruning.required_native_tool_names())
    catalog = [_tool_def(n) for n in dict.fromkeys([*req_names, "read_file", "write_file", "search"])]
    monkeypatch.setattr(simple_tools, "get_tool_definitions", lambda: catalog)
    monkeypatch.setattr(visible_model_adapters, "_build_visible_chat_messages_for_github",
                        lambda **kw: [{"role": "user", "content": kw["message"]}])
    monkeypatch.setattr("core.services.visible_run_firstpass.genforsoeg_ventetid_s",
                        lambda **kw: 0.0 if kw["forsoeg"] == 0 else None)

    attempts = []
    def _fake_transport(**kw):
        attempts.append([d["function"]["name"] for d in (kw.get("tools") or [])])
        # Revoke routine between attempt 1 failure and retry attempt 2.
        db_routines.transition_routine(view.id, to_status="paused")
        err = RuntimeError("transient 503")
        err.status_code = 503
        raise err
        yield  # pragma: no cover

    monkeypatch.setattr(cheap_provider_runtime, "_iter_openai_compatible_chat_events", _fake_transport)
    with rvf.activate_visible_routine_fence(fence):
        with pytest.raises(rvf.RoutineFenceDenied):
            list(visible_model.stream_visible_model(
                message="hi", provider="deepseek", model="deepseek-chat", session_id=sid,
            ))
    # Attempt 1 saw ONLY restricted tools; attempt 2 NEVER fired after revocation.
    assert attempts == [["read_file"]]


def test_direct_execute_visible_model_ollama_codex_revoked_vs_human_same_sid(model_fence_world, monkeypatch):
    _owner, code, _code2, ctx, admit = model_fence_world
    from core.runtime import db_routines
    from core.services import cheap_provider_runtime, routine_visible_fence as rvf, visible_model, visible_model_adapters, visible_model_ollama
    from core.services.run_autonomy_context import run_identity_scope
    from core.tools import copilot_tool_pruning, simple_tools

    view, _run_id, sid, fence = admit(tools=("read_file",))
    req_names = list(copilot_tool_pruning.required_native_tool_names())
    catalog = [_tool_def(n) for n in dict.fromkeys([*req_names, "read_file", "write_file", "search"])]
    monkeypatch.setattr(simple_tools, "get_tool_definitions", lambda: catalog)
    monkeypatch.setattr(visible_model, "_build_visible_input", lambda msg, session_id=None: {"message": msg})
    monkeypatch.setattr("core.services.ollama_visible_prompt.serialize_ollama_chat_messages",
                        lambda vi: [{"role": "user", "content": vi["message"]}])

    sent_ollama = []
    def _fake_urlopen(req, timeout=120):
        body = json.loads(req.data.decode("utf-8"))
        sent_ollama.append([d["function"]["name"] for d in (body.get("tools") or [])])
        resp = json.dumps({"message": {"content": "ok"}, "prompt_eval_count": 5, "eval_count": 2}).encode()
        return io.BytesIO(resp)

    monkeypatch.setattr(visible_model_ollama.urllib_request, "urlopen", _fake_urlopen)
    codex_calls = []
    monkeypatch.setattr(cheap_provider_runtime, "_execute_openai_codex_chat", lambda **kw: codex_calls.append(kw) or {"text": "ok"})
    compat_calls = []
    monkeypatch.setattr(cheap_provider_runtime, "_execute_openai_compatible_chat", lambda **kw: compat_calls.append(kw) or {"text": "ok"})

    # Active routine: direct execute_visible_model passes restricted tools; revoked blocks before transport.
    with rvf.activate_visible_routine_fence(fence):
        res = visible_model.execute_visible_model(message="hi", provider="ollama", model="glm-5.2:cloud", session_id=sid)
        assert res.text == "ok" and sent_ollama == [["read_file"]]
        db_routines.transition_routine(view.id, to_status="paused")
        with pytest.raises(rvf.RoutineFenceDenied):
            visible_model.execute_visible_model(message="hi", provider="ollama", model="glm-5.2:cloud", session_id=sid)
        with pytest.raises(rvf.RoutineFenceDenied):
            visible_model.execute_visible_model(message="hi", provider="deepseek", model="deepseek-chat", session_id=sid)
        with pytest.raises(rvf.RoutineFenceDenied):
            visible_model.execute_visible_model(message="hi", provider="openai-codex", model="gpt-5.3-codex", session_id=sid)
    assert len(sent_ollama) == 1 and codex_calls == [] and compat_calls == []

    # Ordinary human turn on the EXACT SAME CURRENT_SESSION sid is unaffected.
    t = ctx.set_session_id(sid)
    try:
        with run_identity_scope("visible-human-same-sid", origin=""):
            h_res = visible_model.execute_visible_model(message="hi", provider="ollama", model="glm-5.2:cloud", session_id=sid)
        assert h_res.text == "ok" and len(sent_ollama) == 2
        assert "write_file" in sent_ollama[1] or len(sent_ollama[1]) > 1
    finally:
        ctx.reset_context(t)


def test_turens_vaerktoejer_restricts_pinned_unified_fallback_and_preserves_human_pins(model_fence_world, monkeypatch):
    _owner, code, code2, _ctx, admit = model_fence_world
    from core.runtime import db_routines, settings as settings_mod
    from core.services import routine_visible_fence as rvf, session_tool_pin, tool_router, turens_vaerktoejer as tv
    from core.services.run_autonomy_context import run_identity_scope
    from core.tools import copilot_tool_pruning

    req_names = list(copilot_tool_pruning.required_native_tool_names())
    all_names = list(dict.fromkeys([*req_names, "read_file", "write_file", "search"]))
    catalog = [_tool_def(n) for n in all_names]
    monkeypatch.setattr(tool_router, "select_tools",
                        lambda **kw: SimpleNamespace(fallback_used=False, selected_names=["read_file", "write_file", "search"]))
    monkeypatch.setattr(copilot_tool_pruning, "select_tools_for_visible", lambda alle, **kw: list(alle))

    # Human pre-pins shared session `code` with write_file + search + read_file.
    with run_identity_scope("visible-human-pin", origin=""):
        session_tool_pin.resolve(code, ["read_file", "write_file", "search"], allowed_names=set(all_names))
    human_pin_before = list(session_tool_pin.get_pinned(code))
    assert "write_file" in human_pin_before

    view, _run_id, sid, fence = admit(sid=code, tools=("read_file",))
    with rvf.activate_visible_routine_fence(fence):
        # 1. Pinned path restricted after required-core materialization.
        pinned_out = tv.vaerktoejer_for_session(catalog, session_id=sid)
        assert [d["function"]["name"] for d in pinned_out] == ["read_file"]
        # 2. Unified path restricted after required-core materialization.
        monkeypatch.setattr(settings_mod, "load_settings", lambda: SimpleNamespace(visible_tools_unified=True))
        unified_out = tv.vaerktoejer_for_turen(catalog, user_message="check", session_id=sid)
        assert [d["function"]["name"] for d in unified_out] == ["read_file"]
        # 3. Fallback path (visible_tools_unified=False) restricted after required-core materialization.
        monkeypatch.setattr(settings_mod, "load_settings", lambda: SimpleNamespace(visible_tools_unified=False))
        fallback_out = tv.vaerktoejer_for_turen(catalog, user_message="check", session_id=sid)
        assert [d["function"]["name"] for d in fallback_out] == ["read_file"]

    # Persisted shared session pin is NOT contaminated; ordinary human sees full tools.
    assert list(session_tool_pin.get_pinned(code)) == human_pin_before
    with run_identity_scope("visible-human-after", origin=""):
        monkeypatch.setattr(settings_mod, "load_settings", lambda: SimpleNamespace(visible_tools_unified=True))
        human_pinned = tv.vaerktoejer_for_session(catalog, session_id=code)
        human_unified = tv.vaerktoejer_for_turen(catalog, user_message="edit", session_id=code)
        assert "write_file" in {d["function"]["name"] for d in human_pinned}
        assert "write_file" in {d["function"]["name"] for d in human_unified}

    # Unpinned session `code2` is NOT pinned by a routine turn.
    assert not session_tool_pin.get_pinned(code2)
    view2, _run2, sid2, fence2 = admit(sid=code2, tools=("read_file",))
    with rvf.activate_visible_routine_fence(fence2):
        monkeypatch.setattr(settings_mod, "load_settings", lambda: SimpleNamespace(visible_tools_unified=True))
        assert [d["function"]["name"] for d in tv.vaerktoejer_for_turen(catalog, user_message="check", session_id=sid2)] == ["read_file"]
    assert not session_tool_pin.get_pinned(code2)

    # Revoked/invalid fence raises typed RoutineFenceDenied (never silently returns []).
    with rvf.activate_visible_routine_fence(fence2):
        db_routines.transition_routine(view2.id, to_status="paused")
        with pytest.raises(rvf.RoutineFenceDenied):
            tv.vaerktoejer_for_session(catalog, session_id=sid2)
        with pytest.raises(rvf.RoutineFenceDenied):
            tv.vaerktoejer_for_turen(catalog, user_message="check", session_id=sid2)
        monkeypatch.setattr(settings_mod, "load_settings", lambda: SimpleNamespace(visible_tools_unified=False))
        with pytest.raises(rvf.RoutineFenceDenied):
            tv.vaerktoejer_for_turen(catalog, user_message="check", session_id=sid2)


def test_session_vaekning_baerer_rutinens_vaerktoejspayload(model_fence_world, monkeypatch):
    """Session-vækningen skal have rutinens eget værktøjssæt — ikke chat-kataloget.

    Natrutinen kørte som in_session-vækning og fik chat-kataloget uden
    sanseværktøjer. Rutinens egen payload (kerne-sættet ∩ tilladte) skal derfor
    bæres af session-vækningen når en aktiv rutine-fence ejer sessionen.
    """
    _owner, _code, _code2, _ctx, admit = model_fence_world
    from core.runtime import settings as settings_mod
    from core.services import routine_visible_fence as rvf, turens_vaerktoejer as tv

    monkeypatch.setattr("core.tools.autonomous_tool_policy.allowed_tools_for_origin",
                        lambda o: frozenset({"read_file", "look_around", "write_file", "search",
                                             "read_tool_result", "call_loaded_tool"}))
    view, _run_id, sid, fence = admit(tools=("read_file", "look_around"))
    # Chat-kataloget indeholder IKKE sanseværktøjet look_around.
    chat_catalog = [_tool_def(n) for n in ("read_file", "write_file", "search")]
    monkeypatch.setattr(settings_mod, "load_settings", lambda: SimpleNamespace(visible_tools_unified=True))

    with rvf.activate_visible_routine_fence(fence):
        out = tv.vaerktoejer_for_turen(chat_catalog, user_message="sans", session_id=sid)

    names = {d["function"]["name"] for d in out}
    assert names == {"read_file", "look_around"}, names
    assert "write_file" not in names
    assert "search" not in names
