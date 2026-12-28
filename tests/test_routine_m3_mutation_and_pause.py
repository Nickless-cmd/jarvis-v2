"""Real SQLite/approval/race tests for M3 native routine pause seam and guarded mutations."""
from __future__ import annotations

import json
import types
from uuid import uuid4

import pytest


def _issue_canonical_token(user_id: str, role: str, *, extra_claims: dict | None = None) -> dict:
    from core.runtime import db_core
    from core.runtime.jarvisx_auth import issue_token, verify_token

    with db_core.connect() as conn:
        gen = int(conn.execute("SELECT id FROM users WHERE user_id=?", (user_id,)).fetchone()["id"])
    return issue_token(
        user_id=user_id, role=role, canonical_generation=gen,
        extra_claims=extra_claims,
    )


def _schedule_args(**kw):
    args = {
        "purpose": "Inspect durable fixture",
        "schedule": {"every": 1, "unit": "hours"},
        "timezone": "Europe/Copenhagen",
        "target": "current_session",
        "delivery": "home_session",
        "wake_allowed": True,
        "booking_key": "m3-" + uuid4().hex[:12],
    }
    args.update(kw)
    return args


@pytest.fixture
def real_world(isolated_runtime, monkeypatch):
    from core.identity import user_db, workspace_context as ctx
    from core.runtime import db_core, db_inbox, db_routines
    from core.services import (
        attachment_authorization,
        chat_sessions,
        keyring_store,
        routine_mutation_generation,
        routine_pause_transaction as pause,
    )
    from core.services.routine_service import RoutineService
    from core.services.routine_types import RoutinePrincipal
    from core.tools import routine_readonly_tool

    monkeypatch.setenv("JARVISX_AUTH_SECRET", "z" * 64)
    monkeypatch.setattr(db_inbox, "_skema_klar", False)
    monkeypatch.setattr(keyring_store, "_keyring", lambda: None)
    monkeypatch.setattr(RoutineService, "_project", staticmethod(lambda view, event: None))

    owner = user_db.create_user(email="m3-owner@example.test", name="Owner", password=uuid4().hex, role="owner")
    admin = user_db.create_user(email="m3-admin@example.test", name="Admin", password=uuid4().hex, role="admin")
    member = user_db.create_user(email="m3-member@example.test", name="Member", password=uuid4().hex, role="member")

    # Ensure routines schema exists before installing generation triggers and pause tables.
    db_routines.list_routines(owner_user_id=owner["user_id"])
    routine_mutation_generation.install()
    pause.install()

    db_core.set_runtime_state_value("routine_card_pilot", True)
    if not routine_readonly_tool.enabled():
        monkeypatch.setattr(routine_readonly_tool, "enabled", lambda: True)

    owner_ctx = ctx.set_context(workspace_name=owner["workspace"], user_id=owner["user_id"], role="owner", channel="desk")
    chat = chat_sessions.create_chat_session(kind="chat")["id"]
    chat2 = chat_sessions.create_chat_session(kind="chat")["id"]
    code = chat_sessions.create_chat_session(kind="code", workspace_kind="container", workspace_root="/fixture/X")["id"]
    ctx.reset_context(owner_ctx)

    admin_ctx = ctx.set_context(workspace_name=admin["workspace"], user_id=admin["user_id"], role="admin", channel="desk")
    admin_chat = chat_sessions.create_chat_session(kind="chat")["id"]
    ctx.reset_context(admin_ctx)

    member_ctx = ctx.set_context(workspace_name=member["workspace"], user_id=member["user_id"], role="member", channel="desk")
    member_chat = chat_sessions.create_chat_session(kind="chat")["id"]
    ctx.reset_context(member_ctx)

    owner_ctx = ctx.set_context(workspace_name=owner["workspace"], user_id=owner["user_id"], role="owner", channel="desk")
    owner_tok = _issue_canonical_token(owner["user_id"], "owner")
    cred_tok = attachment_authorization.bind_verified_principal(owner_tok["token"])
    svc = RoutineService(RoutinePrincipal(owner["user_id"], role="owner"))

    yield types.SimpleNamespace(
        owner=owner, admin=admin, member=member,
        owner_token=owner_tok,
        chat=chat, chat2=chat2, code=code,
        admin_chat=admin_chat, member_chat=member_chat,
        ctx=ctx, svc=svc,
    )
    attachment_authorization.reset_verified_principal(cred_tok)
    ctx.reset_context(owner_ctx)


def _enable_pause_pilots(enabled: bool = True):
    from core.runtime import db_core
    db_core.set_runtime_state_value("routine_pause_approval_pilot", enabled)
    db_core.set_runtime_state_value("tool_client_projection_pilot", enabled)
    db_core.set_runtime_state_value("chat_crypto_v2_write_pilot", enabled)


def _run_in_scope(w, mode: str, sid: str, fn, args: dict, *, tool_name: str = "routine_change",
                  run_id: str | None = None, call_id: str | None = None, capture_pause_scope: bool = False):
    from core.services import routine_pause_run_scope
    from core.services.tool_execution_trace import bind_execution
    from core.tools.tool_scoping import tool_scope

    rid = run_id or ("visible-" + uuid4().hex)
    cid = call_id or ("call-" + uuid4().hex[:12])
    sid_tok = w.ctx.set_session_id(sid)
    scope_tok = None
    try:
        if capture_pause_scope:
            scope_tok = routine_pause_run_scope.current.set(routine_pause_run_scope.capture(sid))
        with tool_scope(mode), bind_execution(cid, None, run_id=rid, session_id=sid, tool_name=tool_name):
            return fn(dict(args)), rid, cid
    finally:
        if scope_tok is not None:
            routine_pause_run_scope.current.reset(scope_tok)
        w.ctx.reset_context(sid_tok)


@pytest.mark.parametrize("mode", ["chat", "code"])
def test_real_routine_change_pause_and_approval_decision_in_chat_and_code(real_world, mode):
    from core.runtime import db_core
    from core.services import routine_pause_run_scope, routine_pause_transaction as pause
    from core.tools import routine_operation_tools as ops

    sid = real_world.code if mode == "code" else real_world.chat
    booked, _, _ = _run_in_scope(real_world, mode, sid, ops.schedule_recurring, _schedule_args(),
                                 tool_name="schedule_recurring")
    assert booked["status"] == "ok" and booked["next_occurrence"] is None
    routine_id = booked["routine_id"]

    # Rollout flags off by default -> typed approval_unavailable, zero intents, routine still active.
    off, _, _ = _run_in_scope(real_world, mode, sid, ops.routine_change,
                              {"action": "pause", "routine_id": routine_id})
    assert off["status"] == "error" and off["code"] == "approval_unavailable"
    assert real_world.svc.get(routine_id).status == "active"

    _enable_pause_pilots(True)
    run_id = "visible-" + uuid4().hex
    call_id = "call-" + uuid4().hex[:12]
    out, _, _ = _run_in_scope(real_world, mode, sid, ops.routine_change,
                              {"action": "pause", "routine_id": routine_id},
                              tool_name="routine_change", run_id=run_id, call_id=call_id,
                              capture_pause_scope=True)
    assert out == {
        "status": "approval_pending", "tool": "routine_change", "action": "pause",
        "routine_id": routine_id, "routine_status": "active", "verified": False,
    }
    assert "rpa-" not in repr(out)
    assert real_world.svc.get(routine_id).status == "active"  # never direct-paused

    # Exact replay of same run_id + call_id + routine_id is idempotent.
    replay, _, _ = _run_in_scope(real_world, mode, sid, ops.routine_change,
                                 {"action": "pause", "routine_id": routine_id},
                                 tool_name="routine_change", run_id=run_id, call_id=call_id,
                                 capture_pause_scope=True)
    assert replay == out

    with db_core.connect() as conn:
        rows = conn.execute(
            "SELECT approval_id, message_id FROM routine_pause_tool_calls WHERE run_id=?", (run_id,)
        ).fetchall()
    assert len(rows) == 1
    approval_id, message_id = rows[0]["approval_id"], rows[0]["message_id"]

    # Surface is readable through message binding and live tool surface check passes.
    run_scope = routine_pause_run_scope.capture(sid)
    tok = routine_pause_run_scope.current.set(run_scope)
    try:
        assert pause.has_live_tool_surface(session_id=sid, run_id=run_id, call_id=call_id) is True
    finally:
        routine_pause_run_scope.current.reset(tok)
    surface = pause.read_surface_for_message(sid, message_id)
    assert surface["approval_id"] == approval_id and surface["routine_id"] == routine_id

    # User clicks Approve -> atomic transition to paused + replay safe.
    assert pause.decide(approval_id, approved=True, revision=1, require_source=True) == "delivered"
    assert pause.decide(approval_id, approved=True, revision=1, require_source=True) == "delivered"
    assert real_world.svc.get(routine_id).status == "paused"


def test_pause_respects_kill_switch_revocation_and_concurrent_mutation(real_world):
    from core.identity.user_db import _REVOKED_KEY
    from core.runtime import db_core
    from core.services import flade_ui_kill_switch, routine_pause_transaction as pause
    from core.tools import routine_operation_tools as ops

    _enable_pause_pilots(True)
    booked, _, _ = _run_in_scope(real_world, "chat", real_world.chat, ops.schedule_recurring,
                                 _schedule_args(), tool_name="schedule_recurring")
    routine_id = booked["routine_id"]

    # Kill switch blocks prepare_from_tool via routine_change(action='pause').
    kill_val = next(
        v for v in (True, {"active": True})
        if flade_ui_kill_switch.parse_row((json.dumps(v),))
    )
    db_core.set_runtime_state_value(flade_ui_kill_switch.KEY, kill_val)
    killed, _, _ = _run_in_scope(real_world, "chat", real_world.chat, ops.routine_change,
                                 {"action": "pause", "routine_id": routine_id},
                                 capture_pause_scope=False)
    assert killed["status"] == "error" and killed["code"] == "unavailable"
    db_core.set_runtime_state_value(flade_ui_kill_switch.KEY, False)

    # Create real pending approval intent, then edit routine -> decide must see stale and not pause.
    out, run_id, _ = _run_in_scope(real_world, "chat", real_world.chat, ops.routine_change,
                                   {"action": "pause", "routine_id": routine_id},
                                   capture_pause_scope=True)
    assert out["status"] == "approval_pending"
    with db_core.connect() as conn:
        approval_id = conn.execute(
            "SELECT approval_id FROM routine_pause_tool_calls WHERE run_id=?", (run_id,)
        ).fetchone()["approval_id"]
    renamed, _, _ = _run_in_scope(real_world, "chat", real_world.chat, ops.routine_change,
                                  {"action": "rename", "routine_id": routine_id, "name": "Edited"})
    assert renamed["status"] == "ok"
    assert pause.decide(approval_id, approved=True, revision=1, require_source=True) == "stale"
    assert real_world.svc.get(routine_id).status == "active"

    # Create second pending intent, then revoke token JTI -> decide denied.
    out2, run_id2, _ = _run_in_scope(real_world, "chat", real_world.chat, ops.routine_change,
                                     {"action": "pause", "routine_id": routine_id},
                                     capture_pause_scope=True)
    assert out2["status"] == "approval_pending"
    with db_core.connect() as conn:
        aid2 = conn.execute(
            "SELECT approval_id FROM routine_pause_tool_calls WHERE run_id=?", (run_id2,)
        ).fetchone()["approval_id"]
    from core.runtime.jarvisx_auth import verify_token
    jti = verify_token(real_world.owner_token["token"])["jti"]
    db_core.set_runtime_state_value(_REVOKED_KEY, [jti])
    with pytest.raises(PermissionError):
        pause.decide(aid2, approved=True, revision=1, require_source=True)
    assert real_world.svc.get(routine_id).status == "active"


def test_prepare_routine_pause_alias_enforces_exact_bound_home(real_world):
    from core.runtime import db_core, db_routines
    from core.tools import routine_operation_tools as ops, routine_pause_producer as producer

    _enable_pause_pilots(True)
    # 1) Unbound legacy routine -> rejected (no bypass!).
    unbound = db_routines.create_routine(
        owner_user_id=real_world.owner["user_id"], access_scope="user_private", name="Legacy",
        instruction=b"x", capability_scope="chat", trigger_kind="manual", trigger_config={},
        permission_policy={}, delivery_policy={}, inbox_policy={}, retention_policy={},
        failure_policy={}, workspace_name=real_world.owner["workspace"],
    )["routine_id"]
    res_unbound, _, _ = _run_in_scope(real_world, "chat", real_world.chat, producer.prepare_pause,
                                      {"routine_id": unbound}, tool_name="prepare_routine_pause",
                                      capture_pause_scope=True)
    assert res_unbound["status"] == "error"

    # 2) Booked routine in chat1 -> rejected from chat2 (other home), allowed in chat1.
    booked, _, _ = _run_in_scope(real_world, "chat", real_world.chat, ops.schedule_recurring,
                                 _schedule_args(), tool_name="schedule_recurring")
    rid = booked["routine_id"]
    res_other, _, _ = _run_in_scope(real_world, "chat", real_world.chat2, producer.prepare_pause,
                                    {"routine_id": rid}, tool_name="prepare_routine_pause",
                                    capture_pause_scope=True)
    assert res_other["status"] == "error"

    res_ok, _, _ = _run_in_scope(real_world, "chat", real_world.chat, producer.prepare_pause,
                                 {"routine_id": rid}, tool_name="prepare_routine_pause",
                                 capture_pause_scope=True)
    assert res_ok == {"status": "approval_pending"}
    with db_core.connect() as conn:
        assert conn.execute("SELECT count(*) FROM routine_pause_intents").fetchone()[0] == 1


@pytest.mark.parametrize("who", ["admin", "member"])
def test_native_tools_are_strictly_owner_only(real_world, who):
    from core.runtime import db_core
    from core.services import attachment_authorization
    from core.tools import routine_operation_tools as ops, routine_pause_producer as producer

    _enable_pause_pilots(True)
    user = real_world.admin if who == "admin" else real_world.member
    sid = real_world.admin_chat if who == "admin" else real_world.member_chat
    owner_booked, _, _ = _run_in_scope(real_world, "chat", real_world.chat, ops.schedule_recurring,
                                       _schedule_args(), tool_name="schedule_recurring")
    owner_rid = owner_booked["routine_id"]

    u_ctx = real_world.ctx.set_context(workspace_name=user["workspace"], user_id=user["user_id"],
                                       role=who, channel="desk")
    u_cred = attachment_authorization.bind_verified_principal(
        _issue_canonical_token(user["user_id"], "member")["token"]
    )
    try:
        r1, _, _ = _run_in_scope(real_world, "chat", sid, ops.schedule_recurring,
                                 _schedule_args(), tool_name="schedule_recurring")
        r2, _, _ = _run_in_scope(real_world, "chat", sid, ops.list_recurring, {})
        r3, _, _ = _run_in_scope(real_world, "chat", sid, ops.routine_change,
                                 {"action": "cancel", "routine_id": owner_rid})
        r4, _, _ = _run_in_scope(real_world, "chat", sid, producer.prepare_pause,
                                 {"routine_id": owner_rid}, tool_name="prepare_routine_pause",
                                 capture_pause_scope=False)
        assert r1["status"] == "error" and r1["code"] == "denied"
        assert r2["status"] == "error" and r2["code"] == "denied"
        assert r3["status"] == "error" and r3["code"] == "denied"
        assert r4["status"] == "error"
    finally:
        attachment_authorization.reset_verified_principal(u_cred)
        real_world.ctx.reset_context(u_ctx)

    with db_core.connect() as conn:
        assert conn.execute("SELECT count(*) FROM routines").fetchone()[0] == 1
    assert real_world.svc.get(owner_rid).status == "active"


@pytest.mark.parametrize("race", ["role_downgrade", "session_archived", "home_changed", "status_flipped", "version_bumped"])
def test_mutation_races_between_preflight_and_effect_write_nothing(real_world, monkeypatch, race):
    from core.runtime import db_core, db_routines
    from core.tools import routine_operation_tools as ops

    booked, _, _ = _run_in_scope(real_world, "chat", real_world.chat, ops.schedule_recurring,
                                 _schedule_args(), tool_name="schedule_recurring")
    rid = booked["routine_id"]
    before = real_world.svc.get(rid)

    original_update = db_routines.update_routine_definition
    fired = []

    def raced_update(*a, **kw):
        if not fired:
            fired.append(True)
            with db_core.connect() as conn:
                if race == "role_downgrade":
                    conn.execute("UPDATE users SET role='member' WHERE user_id=?", (real_world.owner["user_id"],))
                elif race == "session_archived":
                    conn.execute("UPDATE chat_sessions SET archived=1 WHERE session_id=?", (real_world.chat,))
                elif race == "home_changed":
                    conn.execute("UPDATE chat_sessions SET kind='code' WHERE session_id=?", (real_world.chat,))
                elif race == "status_flipped":
                    conn.execute("UPDATE routines SET status='paused' WHERE routine_id=?", (rid,))
                elif race == "version_bumped":
                    conn.execute("UPDATE routines SET version=version+1 WHERE routine_id=?", (rid,))
        return original_update(*a, **kw)

    monkeypatch.setattr(db_routines, "update_routine_definition", raced_update)
    res, _, _ = _run_in_scope(real_world, "chat", real_world.chat, ops.routine_change,
                              {"action": "rename", "routine_id": rid, "name": "Should Not Persist"})
    assert res["status"] == "error" and fired == [True]
    after = real_world.svc.get(rid)
    assert after.name == before.name
    assert after.delivery_policy["booking"]["revision"] == before.delivery_policy["booking"]["revision"]


@pytest.mark.parametrize("action,race", [
    ("resume", "status_flipped"),
    ("resume", "version_bumped"),
    ("resume", "role_downgrade"),
    ("cancel", "status_flipped"),
    ("cancel", "session_archived"),
])
def test_status_transition_races_between_preflight_and_effect_write_nothing(real_world, monkeypatch, action, race):
    from core.runtime import db_core, db_routines
    from core.tools import routine_operation_tools as ops

    booked, _, _ = _run_in_scope(real_world, "chat", real_world.chat, ops.schedule_recurring,
                                 _schedule_args(), tool_name="schedule_recurring")
    rid = booked["routine_id"]
    if action == "resume":
        real_world.svc.pause(rid)

    original_transition = db_routines.transition_routine
    fired = []

    def raced_transition(*a, **kw):
        if not fired:
            fired.append(True)
            with db_core.connect() as conn:
                if race == "status_flipped":
                    target = "stopped" if action == "resume" else "paused"
                    conn.execute("UPDATE routines SET status=? WHERE routine_id=?", (target, rid))
                elif race == "version_bumped":
                    conn.execute("UPDATE routines SET version=version+1 WHERE routine_id=?", (rid,))
                elif race == "role_downgrade":
                    conn.execute("UPDATE users SET role='guest' WHERE user_id=?", (real_world.owner["user_id"],))
                elif race == "session_archived":
                    conn.execute("UPDATE chat_sessions SET archived=1 WHERE session_id=?", (real_world.chat,))
        return original_transition(*a, **kw)

    monkeypatch.setattr(db_routines, "transition_routine", raced_transition)
    res, _, _ = _run_in_scope(real_world, "chat", real_world.chat, ops.routine_change,
                              {"action": action, "routine_id": rid})
    assert res["status"] == "error" and fired == [True]
    expected_after = (
        "stopped" if (action == "resume" and race == "status_flipped") else
        "paused" if (action == "cancel" and race == "status_flipped") else
        "paused" if action == "resume" else "active"
    )
    assert real_world.svc.get(rid).status == expected_after


def test_forged_mutation_guard_rejected_and_legitimate_service_preserved(real_world):
    from core.services.routine_authorization import RoutineForbidden
    from core.tools import routine_operation_tools as ops

    booked, _, _ = _run_in_scope(real_world, "chat", real_world.chat, ops.schedule_recurring,
                                 _schedule_args(), tool_name="schedule_recurring")
    rid = booked["routine_id"]
    with pytest.raises(RoutineForbidden):
        real_world.svc.update(rid, expected_version=1, mutation_guard={"fake": True}, name="Forged")
    with pytest.raises(RoutineForbidden):
        real_world.svc.stop(rid, expected_version=1, mutation_guard="forged")
    assert real_world.svc.get(rid).name != "Forged" and real_world.svc.get(rid).status == "active"

    # Direct non-native service callers without mutation_guard remain intact.
    updated = real_world.svc.update(rid, expected_version=1, name="Service OK")
    assert updated.name == "Service OK"
    assert real_world.svc.pause(rid).status == "paused"
    assert real_world.svc.resume(rid).status == "active"
    assert real_world.svc.stop(rid).status == "stopped"


def test_next_occurrence_truthful_and_cleared_on_reschedule(real_world):
    from core.tools import routine_operation_tools as ops

    booked, _, _ = _run_in_scope(real_world, "chat", real_world.chat, ops.schedule_recurring,
                                 _schedule_args(), tool_name="schedule_recurring")
    rid = booked["routine_id"]
    assert booked["next_occurrence"] is None

    # Persist a real scheduler timestamp in trigger_config -> surfaced truthfully when active.
    real_world.svc.update(
        rid, expected_version=1,
        trigger_config={"seconds": 3600, "timezone": "Europe/Copenhagen", "next_run_at": "2026-12-21T08:00:00+01:00"},
    )
    listed, _, _ = _run_in_scope(real_world, "chat", real_world.chat, ops.list_recurring, {})
    assert listed["routines"][0]["next_occurrence"] == "2026-12-21T08:00:00+01:00"

    # Rescheduling clears stale next_run_at rather than reporting an obsolete due date.
    resched, _, _ = _run_in_scope(
        real_world, "chat", real_world.chat, ops.routine_change,
        {"action": "reschedule", "routine_id": rid, "schedule": {"every": 2, "unit": "hours"}, "timezone": "Europe/Copenhagen"},
    )
    assert resched["status"] == "ok" and resched["next_occurrence"] is None


@pytest.mark.parametrize('mode', ['chat', 'code'])
def test_real_native_booking_and_cancel_through_public_tool_gateway(real_world, monkeypatch, mode):
    from core.tools.simple_tools import execute_tool
    from core.services import permission_classifier
    monkeypatch.setattr(permission_classifier, 'permission_classifier_mode', lambda: 'off')
    sid = real_world.code if mode == 'code' else real_world.chat
    booked, _, _ = _run_in_scope(
        real_world, mode, sid, lambda args: execute_tool('schedule_recurring', args),
        _schedule_args(), tool_name='schedule_recurring')
    assert booked['status'] == 'ok', booked
    rid = booked['routine_id']
    assert real_world.svc.get(rid).delivery_policy['booking']['scope']['session_id'] == sid
    cancelled, _, _ = _run_in_scope(
        real_world, mode, sid, lambda args: execute_tool('routine_change', args),
        {'action': 'cancel', 'routine_id': rid}, tool_name='routine_change')
    assert cancelled['status'] == 'ok', cancelled
    assert real_world.svc.get(rid).status == 'stopped'
