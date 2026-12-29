"""Real SQLite tests for uncertain-effect settle_claim parking, post-admission rejection, and system-native open-effect reconciliation."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4
import pytest


@pytest.fixture
def park_world(isolated_runtime, monkeypatch):
    from core.identity import user_db, workspace_context as ctx
    from core.runtime import db_inbox, db_routines
    from core.services import chat_sessions, inbox_binding, keyring_store
    from core.services.routine_service import RoutineService
    from core.services.routine_types import RoutineCreate, RoutinePrincipal

    monkeypatch.setattr(keyring_store, "_keyring", lambda: None)
    db_inbox._skema_klar = False
    monkeypatch.setattr(inbox_binding, "_resolvers", {})
    owner = user_db.create_user(
        email="park-owner@example.test", name="Owner", password=uuid4().hex, role="owner",
    )
    token = ctx.set_context(
        workspace_name=owner["workspace"], user_id=owner["user_id"], role="owner", channel="desk",
    )
    code = chat_sessions.create_chat_session(
        kind="code", workspace_kind="container", workspace_root="/fixture/repo",
    )["id"]
    service = RoutineService(RoutinePrincipal(owner["user_id"], role="owner"))
    monkeypatch.setattr(RoutineService, "_project", staticmethod(lambda view, event: None))
    monkeypatch.setattr("core.services.routine_inbox.project_event_to_inbox", lambda ev: {"status": "ok"})
    monkeypatch.setattr("core.tools.autonomous_tool_policy.allowed_tools_for_origin",
                        lambda o: frozenset({"read_file"}))

    def admit(*, vrun=None):
        from core.runtime import db_inbox_admission as adm, db_inbox_source_lifecycle as lc
        from core.services import routine_dispatch, routine_runner

        vrun_id = vrun or f"vrun-{uuid4().hex[:8]}"
        t = ctx.set_session_id(code)
        try:
            view = service.create_and_activate(RoutineCreate(
                name="Park routine", instruction=b"Check", capability_scope="code",
                trigger_kind="interval", trigger_config={"seconds": 600, "timezone": "Europe/Copenhagen"},
                permission_policy={"tools": ["read_file"]},
                inbox_policy={"created": True, "succeeded": True, "failed": True},
                home_choice="NEW_DEDICATED_SESSION", booking_key=f"bk-{uuid4().hex[:8]}",
                wake_allowed=True, origin_session_id=code,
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
        assert adm.prepare_accept_claim(claim, run_id=vrun_id, session_id=claim["session_id"])
        assert lc.deliver(claim, run_id=vrun_id, event="accepted") is True
        assert adm.confirm_accept_claim(claim, run_id=vrun_id) is True
        accepted_post = db_routines.find_inbox_post_readonly(owner["user_id"], kid)
        home_sid = view.delivery_policy["booking"]["scope"]["session_id"]
        return view, run["run_id"], home_sid, vrun_id, accepted_post

    yield owner, code, ctx, admit
    ctx.reset_context(token)


@pytest.mark.parametrize("outcome", ["completed", "failed", "cancelled"])
def test_canonical_settle_claim_parks_uncertain_effects_without_settlement(park_world, outcome):
    owner, _code, _ctx, admit = park_world
    from core.runtime import db_core, db_inbox_admission as adm, db_inbox_source_lifecycle as lc, db_routines
    from core.services import routine_visible_fence as rvf
    from core.services.tool_execution_trace import bind_execution
    from core.tools import tool_execution_gateway as gw

    view, run_id, home_sid, vrun, post = admit()
    with db_core.connect() as conn:
        conn.execute("UPDATE routines SET consecutive_failures=1 WHERE routine_id=?", (view.id,))
    fence = rvf.build_visible_routine_fence(
        routine_run_id=run_id, visible_run_id=vrun, session_id=home_sid, owner_user_id=owner["user_id"],
    )
    with rvf.activate_visible_routine_fence(fence), bind_execution(
        "tu-open", None, run_id=vrun, session_id=home_sid, tool_name="read_file",
    ):
        gw.execute_tool_call(
            "read_file", {},
            execute=lambda: (gw.mark_dispatched("read_file"), {"status": "error", "error": "timeout"})[1],
            internal=False,
        )
    run_before = db_routines.get_run(run_id)
    assert adm.settle_claim(post, run_id=vrun, outcome=outcome) is False
    parked_post = db_routines.find_inbox_post_readonly(owner["user_id"], post["kilde_id"])
    assert parked_post["admission_state"] == "needs_reconcile"
    assert parked_post["admission_reason"] == "routine_effect_outcome_unknown"
    assert parked_post["status"] == "aaben" and parked_post["claim_token"] == post["claim_token"]
    assert int(parked_post["source_terminal_ack"]) == 0
    assert lc.deliver(post, run_id=vrun, event="terminal") is False
    run_after = db_routines.get_run(run_id)
    assert run_after["status"] == "running" and run_after["diagnostic_code"] == "tool_outcome_unknown"
    assert run_after["lease_holder"] == run_before["lease_holder"]
    assert run_after["lease_generation"] == run_before["lease_generation"]
    assert db_routines.get_execution_failure_count(view.id) == 1
    with db_core.connect() as conn:
        assert conn.execute("SELECT status FROM routine_tool_effects WHERE run_id=? AND call_id='tu-open'",
                            (run_id,)).fetchone()[0] == "outcome_unknown"
        assert conn.execute("SELECT count(*) FROM routine_deliveries WHERE run_id=?", (run_id,)).fetchone()[0] == 0


def test_canonical_settle_claim_completed_succeeds_when_no_uncertain_effects(park_world):
    owner, _code, _ctx, admit = park_world
    from core.runtime import db_core, db_inbox_admission as adm, db_inbox_source_lifecycle as lc, db_routines
    from core.services import routine_visible_fence as rvf
    from core.services.tool_execution_trace import bind_execution
    from core.tools import tool_execution_gateway as gw

    view, run_id, home_sid, vrun, post = admit()
    with db_core.connect() as conn:
        conn.execute("UPDATE routines SET consecutive_failures=1 WHERE routine_id=?", (view.id,))
    fence = rvf.build_visible_routine_fence(
        routine_run_id=run_id, visible_run_id=vrun, session_id=home_sid, owner_user_id=owner["user_id"],
    )
    with rvf.activate_visible_routine_fence(fence), bind_execution(
        "tu-clean", None, run_id=vrun, session_id=home_sid, tool_name="read_file",
    ):
        assert gw.execute_tool_call(
            "read_file", {},
            execute=lambda: (gw.mark_dispatched("read_file"), {"status": "ok"})[1], internal=False,
        )["status"] == "ok"
    assert adm.settle_claim(post, run_id=vrun, outcome="completed") is True
    assert lc.deliver(post, run_id=vrun, event="terminal") is True
    assert db_routines.get_run(run_id)["status"] == "succeeded"
    assert db_routines.get_execution_failure_count(view.id) == 0
    done_post = db_routines.find_inbox_post_readonly(owner["user_id"], post["kilde_id"])
    assert int(done_post["source_terminal_ack"]) == 1
    with db_core.connect() as conn:
        assert conn.execute("SELECT count(*) FROM routine_deliveries WHERE run_id=?", (run_id,)).fetchone()[0] == 1


def test_resolve_start_fence_post_admission_rejection_parks_claim_source_and_visible_run(park_world, monkeypatch):
    owner, _code, _ctx, admit = park_world
    from core.runtime import db_core, db_inbox_admission as adm, db_routines
    from core.services import routine_visible_fence as rvf

    view, run_id, home_sid, vrun, post = admit()
    with db_core.connect() as conn:
        from core.runtime.db_visible import ensure_visible_tables
        ensure_visible_tables(conn)
        conn.execute("INSERT INTO visible_runs (run_id,lane,provider,model,status,finished_at) "
                     "VALUES (?,'visible','fixture','fixture','running','')", (vrun,))
    # Pause routine right after admission so resolve_start_fence rejects.
    db_routines.transition_routine(view.id, to_status="paused")
    run_before = db_routines.get_run(run_id)
    fence, reject = rvf.resolve_start_fence(
        visible_run_id=vrun, session_id=home_sid, owner_user_id=owner["user_id"],
        task_id=run_id, origin="routine",
    )
    assert fence is None and reject is True
    parked_post = db_routines.find_inbox_post_readonly(owner["user_id"], post["kilde_id"])
    assert parked_post["admission_state"] == "needs_reconcile"
    assert parked_post["afgjort_grund"] == "interrupted" and int(parked_post["source_terminal_ack"]) == 0
    assert adm.release_claim(post, start_rejected=True) is False
    run_after = db_routines.get_run(run_id)
    assert run_after["status"] == "running" and run_after["diagnostic_code"] == "routine_fence_unavailable"
    assert run_after["lease_holder"] == run_before["lease_holder"]
    assert run_after["lease_generation"] == run_before["lease_generation"]
    assert db_routines._visible_run_status(vrun) == "interrupted"
    with db_core.connect() as conn:
        assert conn.execute("SELECT finished_at FROM visible_runs WHERE run_id=?", (vrun,)).fetchone()[0]
    # Reconciliation never auto-renews lease or requeues parked post-admission rejection.
    future = datetime.now(UTC) + timedelta(hours=2)
    outcomes = {o["run_id"]: o for o in db_routines.reconcile_expired_runs(now=future)}
    assert outcomes[run_id]["status"] == "running" and outcomes[run_id]["diagnostic_code"] != "lease_renewed"
    assert db_routines.get_run(run_id)["lease_expires_at"] == run_before["lease_expires_at"]


def test_system_native_open_effect_reconciliation_parks_unknown_without_rerun(park_world):
    owner, _code, _ctx, _admit = park_world
    from core.runtime import db_core, db_routines
    from core.services import routine_crypto

    sys_rid = f"routine_{uuid4().hex}"
    now_s = datetime.now(UTC).isoformat()
    own = owner["user_id"]
    snap = db_routines._definition_snapshot({
        "name": "Sys", "instruction": b"ping", "capability_scope": "system",
        "trigger_kind": "system", "delivery_policy": {"classification": {"execution_mode": "background"}},
    })
    with db_core.connect() as conn:
        db_routines._ensure_tables(conn)
        conn.execute(
            "INSERT INTO routines (routine_id,owner_user_id,access_scope,created_by,name_enc,"
            "instruction_enc,capability_scope,workspace_enc,trigger_kind,trigger_config_enc,"
            "permission_policy_enc,delivery_policy_enc,inbox_policy_enc,retention_policy_enc,"
            "failure_policy_enc,jarvis_restart_allowed,status,version,created_at,updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (sys_rid, own, "system_owner", "system", routine_crypto.seal(own, b"Sys"),
             routine_crypto.seal(own, b"ping"), "system", routine_crypto.seal(own, b"{}"),
             "system", routine_crypto.seal(own, b"{}"), routine_crypto.seal(own, b"{}"),
             routine_crypto.seal(own, b'{"classification":{"execution_mode":"background"}}'),
             routine_crypto.seal(own, b"{}"), routine_crypto.seal(own, b"{}"),
             routine_crypto.seal(own, b"{}"), 0, "active", 1, now_s, now_s),
        )
        conn.execute(
            "INSERT INTO routine_versions (routine_id,version,definition_snapshot_enc,created_at) VALUES (?,1,?,?)",
            (sys_rid, routine_crypto.seal(own, db_routines._json_bytes(snap)), now_s),
        )
    # 1. System-native run with open 'dispatching' effect parks unknown across repeated ticks (no failed, no rerun).
    r_open = db_routines.create_run(routine_id=sys_rid, idempotency_key="sys-open", trigger_source="system")
    c_open = db_routines.claim_run(r_open["run_id"], holder="sys-w-1", lease_seconds=60)
    db_routines.record_tool_effect_started(
        run_id=r_open["run_id"], call_id="sys-call-1", tool_name="home_assistant",
        expected_generation=c_open["lease_generation"], holder="sys-w-1",
    )
    # 2. Clean system-native run with no open effects still requeues on expiry.
    r_clean = db_routines.create_run(routine_id=sys_rid, idempotency_key="sys-clean", trigger_source="system")
    db_routines.claim_run(r_clean["run_id"], holder="sys-w-2", lease_seconds=60)
    future = datetime.now(UTC) + timedelta(hours=1)
    out1 = {o["run_id"]: o for o in db_routines.reconcile_expired_runs(now=future)}
    assert out1[r_open["run_id"]] == {"run_id": r_open["run_id"], "status": "running", "diagnostic_code": "tool_outcome_unknown"}
    assert out1[r_clean["run_id"]] == {"run_id": r_clean["run_id"], "status": "queued", "diagnostic_code": "lease_expired"}
    first_parked = db_routines.get_run(r_open["run_id"])
    # Second reconciliation tick MUST still keep r_open parked (never requeue after status became outcome_unknown).
    out2 = {o["run_id"]: o for o in db_routines.reconcile_expired_runs(now=future + timedelta(hours=1))}
    assert out2[r_open["run_id"]] == {"run_id": r_open["run_id"], "status": "running", "diagnostic_code": "tool_outcome_unknown"}
    cur_open = db_routines.get_run(r_open["run_id"])
    assert cur_open["status"] == "running" and cur_open["lease_holder"] == "sys-w-1"
    assert cur_open["lease_generation"] == c_open["lease_generation"]
    with db_core.connect() as conn:
        assert conn.execute("SELECT status FROM routine_tool_effects WHERE run_id=? AND call_id='sys-call-1'",
                            (r_open["run_id"],)).fetchone()[0] == "outcome_unknown"
        assert conn.execute("SELECT count(*) FROM routine_run_events WHERE run_id=? AND terminal=1",
                            (r_open["run_id"],)).fetchone()[0] == 0
    assert cur_open["updated_at"] == first_parked["updated_at"]
    from core.runtime.db_routine_park import park_uncertain_effects
    with db_core.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        before = conn.total_changes
        assert park_uncertain_effects(conn, r_open["run_id"], now=(future + timedelta(hours=2)).isoformat())
        assert conn.total_changes == before
    old = db_routines.create_run(routine_id=sys_rid, idempotency_key="sys-open", trigger_source="system")
    assert old["run_id"] == r_open["run_id"] and old["status"] == "running"
    assert old["finished_at"] is None
    other = db_routines.create_run(routine_id=sys_rid, idempotency_key="sys-next", trigger_source="system")
    assert other["run_id"] != old["run_id"] and other["status"] == "queued"
    claim = db_routines.claim_run(other["run_id"], holder="sys-w-3", lease_seconds=60)
    assert claim["status"] == "running"
    assert db_routines.get_run(old["run_id"])["status"] == "running"

    # A new open effect still counts as a change with an existing diagnostic.
    db_routines.record_tool_effect_started(
        run_id=other["run_id"], call_id="sys-call-2", tool_name="read_file",
        expected_generation=claim["lease_generation"], holder="sys-w-3",
    )
    with db_core.connect() as conn:
        conn.execute("UPDATE routine_runs SET diagnostic_code='tool_outcome_unknown' WHERE run_id=?",
                     (other["run_id"],))
        stamp = (future + timedelta(hours=3)).isoformat()
        assert park_uncertain_effects(conn, other["run_id"], now=stamp)
        assert conn.execute("SELECT updated_at FROM routine_runs WHERE run_id=?",
                            (other["run_id"],)).fetchone()[0] == stamp
        assert conn.execute("SELECT status FROM routine_tool_effects WHERE run_id=?",
                            (other["run_id"],)).fetchone()[0] == "outcome_unknown"


@pytest.mark.parametrize("case", ["success", "uncertain", "denied"])
def test_force_dispatch_crosses_routine_boundary_once(park_world, monkeypatch, case):
    from core.runtime import db_core, db_inbox_admission as adm, db_inbox_source_lifecycle as lc, db_routines
    from core.services import routine_visible_fence as rvf
    from core.services.tool_execution_trace import bind_execution
    from core.tools import simple_tools as registry, tool_execution_gateway as gw

    owner, _, _, admit = park_world
    _, run_id, home_sid, vrun, post = admit()
    fence = rvf.build_visible_routine_fence(
        routine_run_id=run_id, visible_run_id=vrun, session_id=home_sid, owner_user_id=owner["user_id"],
    )
    name = "write_file" if case == "denied" else "read_file"
    observed = []

    def effects():
        with db_core.connect() as conn:
            return [tuple(row) for row in conn.execute(
                "SELECT call_id,status FROM routine_tool_effects WHERE run_id=?", (run_id,),
            )]

    def handler(arguments):
        observed.append(effects())
        if case == "uncertain":
            raise TimeoutError("synthetic")
        return {"status": "ok"}

    monkeypatch.setitem(registry._FORCE_HANDLERS, name, handler)
    with rvf.activate_visible_routine_fence(fence), bind_execution(
        "tu-force", None, run_id=vrun, session_id=home_sid, tool_name=name,
    ), gw.track_dispatch() as started:
        result = registry.execute_tool_force(name, {})

    if case == "denied":
        assert result["routine_fence_denied"] is True
        assert started == observed == effects() == []
        return
    ok = case == "success"
    assert result["status"] == ("ok" if ok else "error")
    assert effects() == [("tu-force", "succeeded" if ok else "dispatching")]
    assert started == [name]
    assert observed == [[("tu-force", "dispatching")]]
    assert adm.settle_claim(post, run_id=vrun, outcome="completed") is ok
    assert lc.deliver(post, run_id=vrun, event="terminal") is ok
    assert effects() == [("tu-force", "succeeded" if ok else "outcome_unknown")]
    run = db_routines.get_run(run_id)
    assert run["status"] == ("succeeded" if ok else "running")
    assert (run["diagnostic_code"] == "tool_outcome_unknown") is (not ok)
    inbox = db_routines.find_inbox_post_readonly(owner["user_id"], post["kilde_id"])
    assert int(inbox["source_terminal_ack"]) == int(ok)
    if not ok:
        assert inbox["admission_state"] == "needs_reconcile"
