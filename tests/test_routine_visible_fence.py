"""Real SQLite tests for visible-run routine fence, tool effects, and bound notify projection."""
from __future__ import annotations

import threading
import time
from datetime import UTC, datetime, timedelta
from uuid import uuid4
import pytest


@pytest.fixture
def fence_world(isolated_runtime, monkeypatch):
    from core.identity import user_db, workspace_context as ctx
    from core.runtime import db_inbox, db_routines
    from core.services import chat_sessions, inbox_binding, keyring_store
    from core.services.routine_service import RoutineService
    from core.services.routine_types import RoutineCreate, RoutinePrincipal

    monkeypatch.setattr(keyring_store, "_keyring", lambda: None)
    # Shadow telemetry invokes a model independently of the authority under test.
    monkeypatch.setattr("core.services.permission_classifier.permission_classifier_mode", lambda: "off")
    db_inbox._skema_klar = False
    monkeypatch.setattr(inbox_binding, "_resolvers", {})
    owner = user_db.create_user(
        email="fence-owner@example.test", name="Owner", password=uuid4().hex, role="owner",
    )
    token = ctx.set_context(
        workspace_name=owner["workspace"], user_id=owner["user_id"], role="owner", channel="desk",
    )
    chat = chat_sessions.create_chat_session(kind="chat")["id"]
    code = chat_sessions.create_chat_session(
        kind="code", workspace_kind="container", workspace_root="/fixture/repo",
    )["id"]
    service = RoutineService(RoutinePrincipal(owner["user_id"], role="owner"))
    monkeypatch.setattr(RoutineService, "_project", staticmethod(lambda view, event: None))

    def admit(*, domain="code", home_choice="NEW_DEDICATED_SESSION", tools=None, vrun="vrun-fence-1"):
        from core.runtime import db_inbox_admission as adm, db_inbox_source_lifecycle as lc
        from core.services import routine_dispatch, routine_runner

        sid = code if domain == "code" else chat
        perm = {"tools": list(tools)} if tools is not None else {}
        t = ctx.set_session_id(sid)
        try:
            view = service.create_and_activate(RoutineCreate(
                name="Fenced routine", instruction=b"Do fenced work", capability_scope=domain,
                trigger_kind="interval", trigger_config={"seconds": 600, "timezone": "Europe/Copenhagen"},
                permission_policy=perm, inbox_policy={"created": True, "succeeded": True, "failed": True},
                home_choice=home_choice, booking_key=f"bk-{uuid4().hex[:8]}",
                wake_allowed=True, origin_session_id=sid,
            ))
        finally:
            ctx.reset_context(t)
        run = db_routines.create_run(
            routine_id=view.id, idempotency_key=f"occ-{uuid4().hex[:8]}", trigger_source="schedule",
        )
        assert routine_dispatch.route_next(routine_runner.RoutineRunner()).path == "session"
        kid = adm.occurrence_key(owner["user_id"], "routine", view.id, run["run_id"])
        post = db_routines.find_inbox_post_readonly(owner["user_id"], kid)
        claimed = adm.claim_item(post)
        assert claimed["status"] == "ok"
        claim = claimed["claim"]
        assert adm.start_claim(claim)
        assert adm.prepare_accept_claim(claim, run_id=vrun, session_id=claim["session_id"])
        assert lc.deliver(claim, run_id=vrun, event="accepted") is True
        assert adm.confirm_accept_claim(claim, run_id=vrun) is True
        home_sid = view.delivery_policy["booking"]["scope"]["session_id"]
        return view, run["run_id"], home_sid, vrun

    yield owner, chat, code, ctx, service, admit
    ctx.reset_context(token)


def test_tool_effects_server_call_id_outcomes_and_nested_run_code(fence_world, monkeypatch):
    owner, _chat, _code, _ctx, _svc, admit = fence_world
    from core.runtime import db_core, db_routines
    from core.services import routine_visible_fence as rvf
    from core.services.tool_execution_trace import bind_execution
    from core.tools import tool_execution_gateway as gw

    monkeypatch.setattr("core.tools.autonomous_tool_policy.allowed_tools_for_origin",
                        lambda o: frozenset({"read_file", "write_file", "run_code"}))
    view, run_id, home_sid, vrun = admit(tools=["read_file", "run_code"])
    fence = rvf.build_visible_routine_fence(
        routine_run_id=run_id, visible_run_id=vrun, session_id=home_sid, owner_user_id=owner["user_id"],
    )
    assert fence is not None
    with rvf.activate_visible_routine_fence(fence):
        # Missing server-bound call identity fails closed even if model supplies __call_id.
        no_trace = gw.execute_tool_call(
            "read_file", {"__call_id": "model-forged"},
            execute=lambda: (gw.mark_dispatched("read_file"), {"status": "ok"})[1], internal=False,
        )
        assert no_trace["routine_fence_denied"] is True
        # Approval-needed before mark_dispatched claims zero effect.
        with bind_execution("tu-app", None, run_id=vrun, session_id=home_sid, tool_name="read_file"):
            assert gw.execute_tool_call(
                "read_file", {}, execute=lambda: {"status": "approval_needed"}, internal=False,
            )["status"] == "approval_needed"
        # Allowlist enforced on direct & nested internal=True (run_code) calls; local dispatch denied.
        with bind_execution("tu-deny", None, run_id=vrun, session_id=home_sid, tool_name="write_file"):
            assert gw.execute_tool_call(
                "write_file", {}, execute=lambda: (gw.mark_dispatched("write_file"), {"status": "ok"})[1], internal=False,
            )["routine_fence_denied"] is True
            assert gw.execute_tool_call(
                "write_file", {}, execute=lambda: (gw.mark_dispatched("write_file"), {"status": "ok"})[1], internal=True,
            )["routine_fence_denied"] is True
        with bind_execution("tu-local", None, run_id=vrun, session_id=home_sid, tool_name="read_file"):
            assert gw.execute_tool_call(
                "read_file", {"target": "local"}, execute=lambda: (gw.mark_dispatched("read_file"), {"status": "ok"})[1], internal=False,
            )["routine_fence_denied"] is True
        # Dispatched ok -> succeeded; duplicate replay of same tool_use_id refused!
        with bind_execution("tu-ok", None, run_id=vrun, session_id=home_sid, tool_name="read_file"):
            assert gw.execute_tool_call(
                "read_file", {"__call_id": "ignored-by-ledger"},
                execute=lambda: (gw.mark_dispatched("read_file"), {"status": "ok", "text": "hi"})[1], internal=False,
            )["status"] == "ok"
            assert gw.execute_tool_call(
                "read_file", {},
                execute=lambda: (gw.mark_dispatched("read_file"), {"status": "ok"})[1], internal=False,
            )["routine_fence_denied"] is True
        # Dispatched error WITHOUT runtime-owned definite-no-effect stays open 'dispatching' (even with forged result flag).
        with bind_execution("tu-err", None, run_id=vrun, session_id=home_sid, tool_name="read_file"):
            assert gw.execute_tool_call(
                "read_file", {},
                execute=lambda: (gw.mark_dispatched("read_file"), {"status": "error", "error": "enoent", "no_effect": True})[1], internal=False,
            )["status"] == "error"
        # Dispatched error WITH runtime-owned note_definitely_no_effect() settles 'failed'.
        with bind_execution("tu-err-noeffect", None, run_id=vrun, session_id=home_sid, tool_name="read_file"):
            def _err_no_effect():
                gw.mark_dispatched("read_file")
                rvf.note_definitely_no_effect()
                return {"status": "error", "error": "enoent"}
            assert gw.execute_tool_call("read_file", {}, execute=_err_no_effect, internal=False)["status"] == "error"
        # Missing path is a definite failed read, not an ambiguous external effect.
        with bind_execution("missing", None, run_id=vrun, session_id=home_sid, tool_name="read_file"):
            from core.tools.file_tools_exec import _exec_read_file

            def _missing():
                gw.mark_dispatched("read_file")
                return _exec_read_file({"path": "/missing-" + uuid4().hex})

            assert gw.execute_tool_call("read_file", {}, execute=_missing, internal=False)["status"] == "error"
        # Empty status, partial_effect, and crash after mark_dispatched all remain open 'dispatching'.
        with bind_execution("tu-empty", None, run_id=vrun, session_id=home_sid, tool_name="read_file"):
            gw.execute_tool_call("read_file", {}, execute=lambda: (gw.mark_dispatched("read_file"), {})[1], internal=False)
        with bind_execution("tu-partial", None, run_id=vrun, session_id=home_sid, tool_name="read_file"):
            gw.execute_tool_call("read_file", {}, execute=lambda: (gw.mark_dispatched("read_file"), {"status": "ok", "partial_effect": True})[1], internal=False)
        with bind_execution("tu-crash", None, run_id=vrun, session_id=home_sid, tool_name="read_file"):
            def _crash():
                gw.mark_dispatched("read_file")
                raise RuntimeError("network drop")
            with pytest.raises(RuntimeError, match="network drop"):
                gw.execute_tool_call("read_file", {}, execute=_crash, internal=False)
    with db_core.connect() as conn:
        rows = {r["call_id"]: r["status"] for r in conn.execute(
            "SELECT call_id, status FROM routine_tool_effects WHERE run_id=?", (run_id,),
        ).fetchall()}
    assert rows == {
        "tu-ok": "succeeded", "tu-err-noeffect": "failed", "missing": "failed",
        "tu-err": "dispatching", "tu-empty": "dispatching", "tu-partial": "dispatching", "tu-crash": "dispatching",
    }
    assert {e["call_id"] for e in db_routines.list_open_tool_effects(run_id)} == {"tu-err", "tu-empty", "tu-partial", "tu-crash"}


def test_human_turn_in_shared_current_session_never_inherits_routine_fence_and_pause_denies_effect(fence_world, monkeypatch):
    owner, _chat, code, ctx, _svc, admit = fence_world
    from core.runtime import db_core, db_routines
    from core.services import routine_visible_fence as rvf, visible_autonomous_run as var, visible_model
    from core.services.run_autonomy_context import run_identity_scope
    from core.services.tool_execution_trace import bind_execution
    from core.tools import tool_execution_gateway as gw

    monkeypatch.setattr("core.tools.autonomous_tool_policy.allowed_tools_for_origin",
                        lambda o: frozenset({"read_file", "write_file"}))
    view, run_id, home_sid, vrun = admit(domain="code", home_choice="CURRENT_SESSION", tools=["read_file"])
    assert home_sid == code
    # Ordinary human turn in the SAME CURRENT_SESSION with its own visible run_id is NEVER restricted!
    t = ctx.set_session_id(code)
    try:
        with run_identity_scope("visible-human-1", origin=""), bind_execution(
            "tu-human", None, run_id="visible-human-1", session_id=code, tool_name="write_file",
        ):
            assert gw.execute_tool_call(
                "write_file", {}, execute=lambda: (gw.mark_dispatched("write_file"), {"status": "ok"})[1], internal=False,
            ) == {"status": "ok"}
    finally:
        ctx.reset_context(t)
    # Direct start_autonomous_run(origin='routine') without canonical accepted claim fails closed.
    from types import SimpleNamespace
    monkeypatch.setattr(var._vr, "load_settings", lambda: SimpleNamespace(
        primary_model_lane="visible", autonomous_model_provider="ollama", autonomous_model_name="fixture-model",
    ))
    monkeypatch.setattr("core.services.central_router_adapt.resolve_autonomous_model",
                        lambda **kw: ("ollama", "fixture-model"))
    monkeypatch.setattr(var, "_samtalens_model", lambda sid, provider, model: (provider, model))
    monkeypatch.setattr("core.services.model_pair_resolver.resolve_safe",
                        lambda provider, model: (provider, model, ""))
    monkeypatch.setattr("core.services.run_guard.blokeringsgrund", lambda *a, **kw: "")
    monkeypatch.setattr("core.services.gut_engine.preflight_allows", lambda *a, **kw: True)
    assert var.start_autonomous_run(
        "hello", session_id=home_sid, origin="routine", task_id=run_id, force_user_id=owner["user_id"],
    ) is False
    # Routine paused right before effect -> atomic ledger TX denies before handler runs!
    fence = rvf.build_visible_routine_fence(
        routine_run_id=run_id, visible_run_id=vrun, session_id=home_sid, owner_user_id=owner["user_id"],
    )
    with rvf.activate_visible_routine_fence(fence):
        db_routines.transition_routine(view.id, to_status="paused")
        with pytest.raises(rvf.RoutineFenceDenied):
            list(visible_model.stream_visible_model(message="hi", provider="ollama", model="m", session_id=home_sid))
        ran = []
        with bind_execution("tu-paused", None, run_id=vrun, session_id=home_sid, tool_name="read_file"):
            denied = gw.execute_tool_call(
                "read_file", {}, execute=lambda: (gw.mark_dispatched("read_file"), ran.append(1), {"status": "ok"})[2], internal=False,
            )
        assert denied["routine_fence_denied"] is True and ran == []
    assert db_routines.list_open_tool_effects(run_id) == []


def test_approval_retry_by_exact_visible_run_id_and_lease_keeper_renewal(fence_world, monkeypatch):
    owner, _chat, _code, ctx, _svc, admit = fence_world
    from core.runtime import db_core, db_routines
    from core.services import routine_runner, routine_visible_fence as rvf
    from core.tools import tool_execution_gateway as gw

    monkeypatch.setattr("core.tools.autonomous_tool_policy.allowed_tools_for_origin",
                        lambda o: frozenset({"read_file", "write_file"}))
    monkeypatch.setattr(routine_runner._LeaseKeeper, "INTERVAL_S", 0.02)
    view, run_id, home_sid, vrun = admit(tools=["read_file"])
    fence = rvf.build_visible_routine_fence(
        routine_run_id=run_id, visible_run_id=vrun, session_id=home_sid, owner_user_id=owner["user_id"],
    )
    past_soon = (datetime.now(UTC) + timedelta(seconds=5)).isoformat()
    with db_core.connect() as conn:
        conn.execute("UPDATE routine_runs SET lease_expires_at=? WHERE run_id=?", (past_soon, run_id))
    with rvf.activate_visible_routine_fence(fence):
        time.sleep(0.08)
    assert db_routines.get_run(run_id)["lease_expires_at"] > past_soon
    # Negative: missing persisted tool_use_id on a routine approval retry raises ApprovalIdentityDenied.
    with pytest.raises(rvf.ApprovalIdentityDenied, match="approval_identity_missing"):
        with rvf.approval_retry_scope({"run_id": vrun, "session_id": home_sid, "tool_name": "read_file"}, approval_id="ap-missing"):
            pass
    # Owner approval retry in a fresh thread carries exact pending run_id + tool_use_id via approval_retry_scope.
    results = []
    def _retry():
        t = ctx.set_context(workspace_name=owner["workspace"], user_id=owner["user_id"], role="owner", session_id=home_sid)
        try:
            with rvf.approval_retry_scope({"run_id": vrun, "session_id": home_sid, "tool_name": "write_file", "tool_use_id": "tu-ap-1"}, approval_id="ap-1"):
                results.append(gw.execute_force_tool_call(
                    "write_file", {}, execute=lambda: (gw.mark_dispatched("write_file"), {"status": "ok"})[1], internal=False,
                ))
            with rvf.approval_retry_scope({"run_id": vrun, "session_id": home_sid, "tool_name": "read_file", "tool_use_id": "tu-ap-2"}, approval_id="ap-2"):
                results.append(gw.execute_force_tool_call(
                    "read_file", {}, execute=lambda: (gw.mark_dispatched("read_file"), {"status": "ok"})[1], internal=False,
                ))
        finally:
            ctx.reset_context(t)
    th = threading.Thread(target=_retry)
    th.start(); th.join(timeout=5)
    assert results[0]["routine_fence_denied"] is True and results[1]["status"] == "ok"
    # Cancelled routine denies routine approval retry while leaving human approvals on home_sid unaffected.
    db_routines.cancel_run(run_id)
    with rvf.approval_retry_scope({"run_id": vrun, "session_id": home_sid, "tool_name": "read_file", "tool_use_id": "tu-ap-3"}, approval_id="ap-3"):
        assert gw.execute_force_tool_call("read_file", {}, execute=lambda: {"status": "ok"}, internal=False)["routine_fence_denied"] is True
    with rvf.approval_retry_scope({"run_id": "visible-human-2", "session_id": home_sid, "tool_name": "write_file"}, approval_id="ap-4"):
        assert gw.execute_force_tool_call("write_file", {}, execute=lambda: {"status": "ok"}, internal=False) == {"status": "ok"}


def test_bound_notify_projection_lost_response_bind_failure_and_durable_evidence(fence_world, monkeypatch):
    owner, _chat, _code, _ctx, _svc, admit = fence_world
    from core.runtime import db_core, db_routines
    from core.services import inbox_binding, inbox_state, routine_inbox

    view, run_id, home_sid, _vrun = admit()
    routine_row = db_routines.get_routine(view.id)
    created_ev = f"{view.id}:created:{routine_row['created_at']}"
    # 1. If bind_notify_inbox_item fails, projection MUST NOT return success.
    real_bind = db_routines.bind_notify_inbox_item
    monkeypatch.setattr(db_routines, "bind_notify_inbox_item", lambda **kw: False)
    failed = routine_inbox.project_event_to_inbox({
        "owner_user_id": owner["user_id"], "routine_id": view.id,
        "event_id": created_ev, "event_type": "created",
    })
    assert failed["status"] == "error"
    # 2. Lost-response retry with fresh authority dedupes to ONE canonically bound notify row.
    monkeypatch.setattr(db_routines, "bind_notify_inbox_item", real_bind)
    orig_reg = inbox_state.registrer_kilde
    calls = []
    def _lose_once(**kw):
        calls.append(kw["kilde_id"])
        r = orig_reg(**kw)
        if len(calls) == 1:
            raise RuntimeError("lost response")
        return r
    monkeypatch.setattr(inbox_state, "registrer_kilde", _lose_once)
    assert routine_inbox.project_event_to_inbox({
        "owner_user_id": owner["user_id"], "routine_id": view.id,
        "event_id": created_ev, "event_type": "created",
    })["status"] == "error"
    ok = routine_inbox.project_event_to_inbox({
        "owner_user_id": owner["user_id"], "routine_id": view.id,
        "event_id": created_ev, "event_type": "created",
    })
    assert ok.get("status") not in {"error", "invalid", "failed", "denied"}
    scope = inbox_binding.InboxScope(**view.delivery_policy["booking"]["scope"])
    scoped = inbox_binding.scoped_items(scope)
    assert scoped["unresolved"] == 0 and any(p["kilde_id"] == created_ev for p in scoped["items"])
    assert inbox_binding.evaluate_authority("routine", view.id, created_ev, action="wake").reason == "notify_only"
    with db_core.connect() as conn:
        assert conn.execute("SELECT count(*) FROM inbox_items WHERE bruger_id=? AND kilde_id=?",
                            (owner["user_id"], created_ev)).fetchone()[0] == 1
    # 3. Arbitrary/forged event strings or unachieved outcomes are refused.
    assert routine_inbox.project_event_to_inbox({
        "owner_user_id": owner["user_id"], "routine_id": view.id,
        "event_id": f"{view.id}:created:1999-01-01", "event_type": "created",
    })["status"] == "denied"
    assert inbox_binding.evaluate_authority("routine", view.id, f"{run_id}:succeeded", action="register").reason == "unbound"
    assert inbox_binding.evaluate_authority("routine", view.id, f"{view.id}:arbitrary", action="register").reason == "unbound"


def test_code_rutine_i_workstation_workspace_afvises(fence_world):
    """Fence'en må kun give code-rutiner adgang i serverens container — ikke på brugerens workstation."""
    owner, _chat, _code, ctx, service, _admit = fence_world
    from core.runtime import db_inbox_admission as adm, db_inbox_source_lifecycle as lc, db_routines
    from core.services import chat_sessions, routine_dispatch, routine_runner, routine_visible_fence as rvf
    from core.services.routine_types import RoutineCreate

    ws_code = chat_sessions.create_chat_session(
        kind="code", workspace_kind="workstation", workspace_root="/fixture/workstation",
    )["id"]
    t = ctx.set_session_id(ws_code)
    try:
        view = service.create_and_activate(RoutineCreate(
            name="Workstation routine", instruction=b"Do fenced work", capability_scope="code",
            trigger_kind="interval", trigger_config={"seconds": 600, "timezone": "Europe/Copenhagen"},
            permission_policy={}, inbox_policy={"created": True, "succeeded": True, "failed": True},
            home_choice="NEW_DEDICATED_SESSION", booking_key=f"bk-{uuid4().hex[:8]}",
            wake_allowed=True, origin_session_id=ws_code,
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
    assert adm.prepare_accept_claim(claim, run_id="vrun-ws-1", session_id=claim["session_id"])
    assert lc.deliver(claim, run_id="vrun-ws-1", event="accepted") is True
    assert adm.confirm_accept_claim(claim, run_id="vrun-ws-1") is True
    home_sid = view.delivery_policy["booking"]["scope"]["session_id"]
    fence, reject = rvf.resolve_start_fence(
        visible_run_id="vrun-ws-1", session_id=home_sid,
        owner_user_id=owner["user_id"], task_id=run["run_id"], origin="routine",
    )
    assert fence is None and reject is True
    assert db_routines.get_run(run["run_id"])["diagnostic_code"] == "routine_fence_unavailable"


def test_night_routine_chat_catalog_and_dispatch_respect_owner_locks(fence_world, monkeypatch):
    """Compare actual Chat and routine selection without touching any devices."""
    from types import SimpleNamespace
    from core.services import routine_visible_fence as rvf, turens_vaerktoejer as tv
    from core.services.routine_runner import _rutine_tools_payload
    from core.services.tool_execution_trace import bind_execution
    from core.tools import native_tool_gate, tool_execution_gateway as gw
    from core.tools.tool_definition_listing import get_tool_definitions
    from core.tools.tool_scoping import tool_scope

    owner, _, _, _, _, admit = fence_world
    _, rid, sid, vid = admit(domain="chat")
    fence = rvf.build_visible_routine_fence(
        routine_run_id=rid, visible_run_id=vid, session_id=sid, owner_user_id=owner["user_id"],
    )
    assert fence is not None
    sensors = {"look_around", "mic_listen", "record_sensory_memory", "recall_sensory_memories"}
    from core.tools.chat_scope_gate import chat_scope_afvisning
    booking = dict(routine_id=fence.routine_id, owner_user_id=fence.owner_user_id, version=fence.routine_version)
    config = {}
    monkeypatch.setattr("core.runtime.runtime_json_io.read_runtime_raw", lambda: config)
    locked = set()
    monkeypatch.setattr(native_tool_gate, "disabled_tools", lambda: locked.copy())

    def names(defs):
        return {d["function"]["name"] for d in defs}

    def catalog():
        return names(tv.vaerktoejer_for_turen(chat, user_message="Aftenens indtryk", session_id=sid))

    direct = _rutine_tools_payload(SimpleNamespace(permission_policy={}, capability_scope="chat"))
    assert sensors <= names(direct)
    ordinary = {"look_around", "mic_listen"}
    with tool_scope("chat"):
        chat = get_tool_definitions()
        assert names(chat) & sensors == ordinary
        with rvf.activate_visible_routine_fence(fence):
            for wrong in (None, {}, {**booking, "owner_user_id": "other"},
                          {**booking, "routine_id": "other"}, {**booking, "version": fence.routine_version + 1}):
                config["chat_sensory_routine"] = wrong
                assert sensors.isdisjoint(catalog())
                assert rvf.precheck_tool("look_around", {})[1]["routine_fence_denied"]
                assert chat_scope_afvisning("record_sensory_memory", {}) is not None
            config["chat_sensory_routine"] = booking
            assert chat_scope_afvisning("bash", {}) is not None
            assert sensors | {"get_news", "list_side_tasks", "read_visual_memory", "memory_upsert_section"} <= catalog()
            assert not {"write_file", "edit_file", "bash"} & catalog()
            assert sensors <= names(tv.vaerktoejer_for_session(chat, session_id=sid))
            for name in ("goal_list", "read_visual_memory", "list_side_tasks", "get_news", "read_memory_topic"):
                assert name in catalog()
                assert chat_scope_afvisning(name, {}) is None
            for tool in sorted(sensors):
                with bind_execution("id-" + tool, None, run_id=vid, session_id=sid, tool_name=tool):
                    def simulated():
                        gw.mark_dispatched(tool)
                        return {"status": "ok"}
                    result = gw.execute_tool_call(tool, {}, execute=simulated, internal=False)
                    assert result["status"] == "ok", (tool, result)

            locked.add("mic_listen")
            assert catalog() & sensors == sensors - locked
            assert "mic_listen" not in names(tv.vaerktoejer_for_session(chat, session_id=sid))
            with bind_execution("locked", None, run_id=vid, session_id=sid, tool_name="mic_listen"):
                result = gw.execute_tool_call(
                    "mic_listen", {}, execute=lambda: pytest.fail("disabled tool ran"), internal=False,
                )
                assert result["routine_fence_denied"] is True
        chat = get_tool_definitions()
        assert catalog() & sensors == {"look_around"}
        assert chat_scope_afvisning("mic_listen", {}) is not None
        assert chat_scope_afvisning("look_around", {}) is None
        assert chat_scope_afvisning("record_sensory_memory", {}) is not None


@pytest.mark.parametrize("role", ["member", "partner"])
def test_routine_chat_core_intersects_booked_role(fence_world, monkeypatch, role):
    from core.services import routine_visible_fence as rvf
    from core.services.routine_types import RoutinePrincipal
    from core.services.permission_engine import allowed_tools

    owner, _, _, _, _, admit = fence_world
    _, rid, sid, vid = admit(domain="chat")
    fence = rvf.build_visible_routine_fence(
        routine_run_id=rid, visible_run_id=vid, session_id=sid, owner_user_id=owner["user_id"],
    )
    assert fence is not None
    monkeypatch.setattr("core.services.routine_identity.resolve_principal",
                        lambda uid: RoutinePrincipal(uid, role=role))
    names = {d["function"]["name"] for d in rvf.routine_tools_payload_for_fence(fence)}
    assert {"get_weather", "madopskrift", "web_search", "web_fetch", "get_news"} <= names
    assert names <= allowed_tools(role=role, mode="chat")
    assert not names & {"mic_listen", "look_around", "read_visual_memory", "list_side_tasks", "bash"}
