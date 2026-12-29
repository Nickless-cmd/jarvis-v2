"""Real SQLite integration tests for atomic routine inbox accept/settle/reconcile."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
import threading
from uuid import uuid4
import pytest


@pytest.fixture
def atomic_world(isolated_runtime, monkeypatch):
    from core.identity import user_db, workspace_context as ctx
    from core.runtime import db_inbox, db_routines
    from core.services import chat_sessions, inbox_binding, keyring_store
    from core.services.routine_service import RoutineService
    from core.services.routine_types import RoutineCreate, RoutinePrincipal

    monkeypatch.setattr(keyring_store, "_keyring", lambda: None)
    db_inbox._skema_klar = False
    monkeypatch.setattr(inbox_binding, "_resolvers", {})
    owner = user_db.create_user(
        email="atomic-owner@example.test", name="Owner", password=uuid4().hex, role="owner",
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

    def book(*, domain="chat", choice="CURRENT_SESSION", wake_allowed=True, key=None, failures=3):
        sid = code if domain == "code" else chat
        t = ctx.set_session_id(sid)
        try:
            return service.create_and_activate(RoutineCreate(
                name="Atomic routine", instruction=b"Check status", capability_scope=domain,
                trigger_kind="interval", trigger_config={"seconds": 600, "timezone": "Europe/Copenhagen"},
                failure_policy={"consecutive_failures": failures},
                home_choice=choice, booking_key=key or f"bk-{uuid4().hex[:8]}",
                wake_allowed=wake_allowed, origin_session_id=sid,
            ))
        finally:
            ctx.reset_context(t)

    def new_run(routine_id, key=None):
        return db_routines.create_run(
            routine_id=routine_id, idempotency_key=key or f"occ-{uuid4().hex[:8]}",
            trigger_source="schedule",
        )

    yield owner, chat, code, ctx, service, book, new_run
    ctx.reset_context(token)


def _prepare_accept(owner_id, routine_id, run_id, vrun="vrun-1"):
    from core.runtime import db_inbox_admission as adm, db_routines
    from core.services import routine_dispatch, routine_runner

    out = routine_dispatch.route_next(routine_runner.RoutineRunner())
    assert out.path == "session" and out.run_id == run_id
    kid = adm.occurrence_key(owner_id, "routine", routine_id, run_id)
    post = db_routines.find_inbox_post_readonly(owner_id, kid)
    assert post is not None and "Check status" not in str(post.get("beskrivelse") or "")
    claimed = adm.claim_item(post)
    assert claimed["status"] == "ok", claimed
    claim = claimed["claim"]
    assert adm.start_claim(claim)
    assert adm.prepare_accept_claim(claim, run_id=vrun, session_id=claim["session_id"])
    return db_routines.find_inbox_post_readonly(owner_id, kid)


def _admit_complete(owner_id, routine_id, run_id, vrun="vrun-1"):
    from core.runtime import db_inbox_admission as adm, db_inbox_source_lifecycle as lc, db_routines

    post = _prepare_accept(owner_id, routine_id, run_id, vrun=vrun)
    assert lc.deliver(post, run_id=vrun, event="accepted") is True
    assert adm.confirm_accept_claim(post, run_id=vrun) is True
    return db_routines.find_inbox_post_readonly(owner_id, post["kilde_id"])


@pytest.mark.parametrize("domain,choice", [
    ("chat", "CURRENT_SESSION"), ("code", "NEW_DEDICATED_SESSION"),
])
def test_sqlite_end_to_end_dispatch_claim_accept_and_settle(atomic_world, monkeypatch, domain, choice):
    owner, _chat, _code, _ctx, _svc, book, new_run = atomic_world
    from core.runtime import db_core, db_inbox_admission as adm, db_inbox_source_lifecycle as lc, db_routine_activation, db_routines
    from core.services import routine_inbox_adapter

    projected = []
    monkeypatch.setattr("core.services.routine_inbox.project_event_to_inbox", lambda ev: projected.append(ev) or {"status": "ok"})
    view = book(domain=domain, choice=choice)
    home_sid = view.delivery_policy["booking"]["scope"]["session_id"]
    run = new_run(view.id)
    post = _admit_complete(owner["user_id"], view.id, run["run_id"], vrun="vrun-e2e")
    prompt = routine_inbox_adapter.build_execution_prompt(post)
    assert prompt and "Check status" in prompt
    cur = db_routines.get_run(run["run_id"])
    assert cur["status"] == "running" and cur["session_id"] == home_sid and cur["visible_run_id"] == "vrun-e2e"
    assert db_routine_activation.get_activation(run["run_id"])["state"] == "activation_claimed"
    assert adm.settle_claim(post, run_id="vrun-e2e", outcome="completed") is True
    assert lc.deliver(post, run_id="vrun-e2e", event="terminal") is True
    done = db_routines.get_run(run["run_id"])
    assert done["status"] == "succeeded" and db_routine_activation.get_activation(run["run_id"]) is None
    assert any(e["event_type"] == "succeeded" for e in projected)
    settled_post = db_routines.find_inbox_post_readonly(owner["user_id"], post["kilde_id"])
    assert int(settled_post["source_accepted_ack"]) == 1 and int(settled_post["source_terminal_ack"]) == 1
    with db_core.connect() as conn:
        assert conn.execute("SELECT count(*) FROM routine_deliveries WHERE run_id=?", (run["run_id"],)).fetchone()[0] == 1
        assert conn.execute("SELECT count(*) FROM routine_run_events WHERE run_id=? AND terminal=1", (run["run_id"],)).fetchone()[0] == 1


def test_sqlite_concurrent_competing_stale_claim_single_winner(atomic_world):
    owner, _chat, _code, _ctx, _svc, book, new_run = atomic_world
    from core.runtime import db_core, db_inbox_admission as adm, db_routines
    from core.services import inbox_source_adapters

    view = book(domain="code", choice="NEW_DEDICATED_SESSION")
    run = new_run(view.id)
    real_post = _prepare_accept(owner["user_id"], view.id, run["run_id"], vrun="vrun-real")
    stale_post = {**real_post, "claim_token": "tok-stale", "admitted_run_id": "vrun-stale"}
    barrier = threading.Barrier(2)

    def race(post):
        barrier.wait(timeout=5)
        return inbox_source_adapters.source_event(post, "accepted")

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(race, [real_post, stale_post]))
    assert results == [True, False]
    cur = db_routines.get_run(run["run_id"])
    assert cur["status"] == "running" and cur["lease_generation"] == 1 and cur["visible_run_id"] == "vrun-real"
    with db_core.connect() as conn:
        assert conn.execute("SELECT count(*) FROM routine_run_events WHERE run_id=? AND kind='inbox_accepted'",
                            (run["run_id"],)).fetchone()[0] == 1
    assert adm.park_prestart_claim(real_post, run_id="vrun-real") is True
    assert inbox_source_adapters.source_event(real_post, "accepted") is False  # needs_reconcile refused


def test_sqlite_injected_failure_rolls_back_and_partial_replay_rejected(atomic_world, monkeypatch):
    owner, _chat, _code, _ctx, _svc, book, new_run = atomic_world
    from core.runtime import db_core, db_routine_inbox, db_routines
    from core.services import inbox_source_adapters

    view = book()
    run = new_run(view.id)
    post = _prepare_accept(owner["user_id"], view.id, run["run_id"], vrun="vrun-rb")
    real_act = db_routine_inbox._write_accept_activation
    monkeypatch.setattr(db_routine_inbox, "_write_accept_activation",
                        lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("injected activation failure")))
    with pytest.raises(RuntimeError, match="injected activation failure"):
        inbox_source_adapters.source_event(post, "accepted")
    rolled = db_routines.get_run(run["run_id"])
    assert (rolled["status"], rolled["lease_holder"], rolled["lease_generation"],
            rolled["session_id"], rolled["visible_run_id"]) == ("queued", None, 0, "", "")
    with db_core.connect() as conn:
        assert conn.execute("SELECT count(*) FROM routine_run_events WHERE run_id=? AND kind='inbox_accepted'",
                            (run["run_id"],)).fetchone()[0] == 0
        assert conn.execute("SELECT count(*) FROM routine_run_events WHERE run_id=? AND kind='inbox_registered'",
                            (run["run_id"],)).fetchone()[0] == 1
        assert conn.execute("SELECT count(*) FROM routine_run_activations WHERE run_id=? AND state='activation_claimed'",
                            (run["run_id"],)).fetchone()[0] == 0
    monkeypatch.setattr(db_routine_inbox, "_write_accept_activation", real_act)
    assert inbox_source_adapters.source_event(post, "accepted") is True
    assert inbox_source_adapters.source_event(post, "accepted") is True  # complete replay
    with db_core.connect() as conn:
        conn.execute("DELETE FROM routine_run_activations WHERE run_id=?", (run["run_id"],))
    assert inbox_source_adapters.source_event(post, "accepted") is False  # partial binding refused


def test_sqlite_terminal_replay_never_clobbers_newer_failures_and_status_error_stays_pending(atomic_world, monkeypatch):
    owner, _chat, _code, _ctx, _svc, book, new_run = atomic_world
    from core.runtime import db_core, db_inbox_admission as adm, db_inbox_source_lifecycle as lc, db_routines
    from core.services import inbox_source_adapters

    view = book(failures=2)
    r1 = new_run(view.id, key="occ-1")
    p1 = _admit_complete(owner["user_id"], view.id, r1["run_id"], vrun="vrun-1")
    monkeypatch.setattr("core.services.routine_inbox.project_event_to_inbox", lambda ev: {"status": "ok"})
    assert adm.settle_claim(p1, run_id="vrun-1", outcome="completed") is True
    assert lc.deliver(p1, run_id="vrun-1", event="terminal") is True
    r2 = new_run(view.id, key="occ-2")
    p2 = _admit_complete(owner["user_id"], view.id, r2["run_id"], vrun="vrun-2")
    assert adm.settle_claim(p2, run_id="vrun-2", outcome="failed") is True
    monkeypatch.setattr("core.services.routine_inbox.project_event_to_inbox", lambda ev: {"status": "error"})
    assert lc.deliver(p2, run_id="vrun-2", event="terminal") is False
    assert db_routines.get_execution_failure_count(view.id) == 1
    p2_pending = db_routines.find_inbox_post_readonly(owner["user_id"], p2["kilde_id"])
    assert int(p2_pending["source_terminal_ack"]) == 0
    monkeypatch.setattr("core.services.routine_inbox.project_event_to_inbox", lambda ev: {"status": "ok"})
    # Replay r1 success MUST NOT clobber r2's newer consecutive_failures=1.
    p1_term = db_routines.find_inbox_post_readonly(owner["user_id"], p1["kilde_id"])
    assert inbox_source_adapters.source_event(p1_term, "terminal") is True
    assert db_routines.get_execution_failure_count(view.id) == 1
    # Replay r2 failure via lifecycle finishes ack without double-incrementing failure count.
    assert lc.deliver(p2, run_id="vrun-2", event="terminal") is True
    assert db_routines.get_execution_failure_count(view.id) == 1
    # Interrupted parks needs_reconcile with NO source callback and NO failure counter.
    r3 = new_run(view.id, key="occ-3")
    p3 = _admit_complete(owner["user_id"], view.id, r3["run_id"], vrun="vrun-3")
    assert adm.settle_claim(p3, run_id="vrun-3", outcome="interrupted") is False
    assert db_routines.get_run(r3["run_id"])["status"] == "running"
    assert db_routines.get_execution_failure_count(view.id) == 1
    with db_core.connect() as conn:
        assert conn.execute("SELECT count(*) FROM routine_deliveries WHERE run_id=?", (r1["run_id"],)).fetchone()[0] == 1


def test_sqlite_reconciliation_parks_ambiguous_reconciles_terminal_and_preserves_system_runner(atomic_world, monkeypatch):
    owner, _chat, _code, _ctx, _svc, book, new_run = atomic_world
    from core.runtime import db_core, db_inbox_admission as adm, db_routines
    from core.services import inbox_source_adapters, routine_crypto, routine_runner
    from core.services.agentic_execution import AgenticTurn

    monkeypatch.setattr("core.services.routine_inbox.project_event_to_inbox", lambda ev: {"status": "ok"})
    view_amb = book(choice="NEW_DEDICATED_SESSION", key="bk-amb")
    view_done = book(choice="NEW_DEDICATED_SESSION", key="bk-done")
    view_miss = book(choice="NEW_DEDICATED_SESSION", key="bk-miss")
    r_amb = new_run(view_amb.id, key="occ-amb")
    _admit_complete(owner["user_id"], view_amb.id, r_amb["run_id"], vrun="vrun-amb")
    r_done = new_run(view_done.id, key="occ-done")
    p_done = _admit_complete(owner["user_id"], view_done.id, r_done["run_id"], vrun="vrun-done")
    r_miss = new_run(view_miss.id, key="occ-miss")
    p_miss = _admit_complete(owner["user_id"], view_miss.id, r_miss["run_id"], vrun="vrun-miss")
    with db_core.connect() as conn:
        conn.execute("DELETE FROM inbox_items WHERE bruger_id=? AND kilde_id=?",
                     (owner["user_id"], p_miss["kilde_id"]))
    # Create an explicitly authorized system_owner background routine run.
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
    sys_run = db_routines.create_run(routine_id=sys_rid, idempotency_key="sys-1", trigger_source="system")
    db_routines.claim_run(sys_run["run_id"], holder="sys-worker-1", lease_seconds=60)
    amb_before = db_routines.get_run(r_amb["run_id"])
    visible_states = {"vrun-amb": "interrupted", "vrun-done": "completed", "vrun-miss": "completed"}
    def _pooled_visible(vrun_id):
        with db_core.connect() as c:
            c.execute("SELECT 1 FROM routines LIMIT 1").fetchone()
        return visible_states.get(vrun_id, "")
    monkeypatch.setattr(db_routines, "_visible_run_status", _pooled_visible)
    future = datetime.now(UTC) + timedelta(hours=1)
    outcomes = {o["run_id"]: o for o in db_routines.reconcile_expired_runs(now=future)}
    amb_after = db_routines.get_run(r_amb["run_id"])
    assert amb_after["status"] == "running" and amb_after["lease_holder"] == amb_before["lease_holder"]
    assert amb_after["lease_generation"] == amb_before["lease_generation"]
    assert outcomes[r_amb["run_id"]]["diagnostic_code"] == "ambiguous_visible_run"
    assert db_routines.get_run(r_done["run_id"])["status"] == "succeeded"
    done_post = db_routines.find_inbox_post_readonly(owner["user_id"], p_done["kilde_id"])
    assert done_post["admission_state"] == "terminal" and int(done_post["source_terminal_ack"]) == 1
    assert db_routines.get_run(r_miss["run_id"])["status"] == "running"
    assert outcomes[r_miss["run_id"]]["diagnostic_code"] == "inbox_row_missing"
    assert db_routines.get_run(sys_run["run_id"])["status"] == "queued"
    assert outcomes[sys_run["run_id"]]["diagnostic_code"] == "lease_expired"
    # Regression: system-owner run_once succeeds & fails cleanly with no NameError.
    from types import SimpleNamespace
    ok_driver = SimpleNamespace(complete=lambda request: AgenticTurn(text="ok", tool_calls=()))
    assert routine_runner.RoutineRunner(driver=ok_driver).run_once(sys_run["run_id"]).status == "succeeded"
    sys_fail = db_routines.create_run(routine_id=sys_rid, idempotency_key="sys-2", trigger_source="system")
    fail_driver = SimpleNamespace(complete=lambda request: (_ for _ in ()).throw(RuntimeError("boom")))
    assert routine_runner.RoutineRunner(driver=fail_driver).run_once(sys_fail["run_id"]).status == "failed"


def test_sqlite_expiry_blind_ack_refused_and_booking_notify_authority(atomic_world, monkeypatch):
    owner, _chat, _code, _ctx, _svc, book, new_run = atomic_world
    from core.runtime import db_core, db_inbox_admission as adm, db_inbox_source_lifecycle as lc, db_routines
    from core.services import inbox_binding

    view = book()
    # Durable booking creation notification resolves as read-only notify authority, never wakes.
    reg = inbox_binding.evaluate_authority("routine", view.id, f"{view.id}:created", action="register")
    assert reg.allowed and reg.authority.wake_allowed is False
    assert inbox_binding.evaluate_authority("routine", view.id, f"{view.id}:created", action="wake").reason == "notify_only"
    assert inbox_binding.evaluate_authority("routine", view.id, "run_missing", action="register").reason == "unbound"
    # Expiry-blind late terminal ACK without durable visible_runs evidence is refused.
    run = new_run(view.id)
    post = _admit_complete(owner["user_id"], view.id, run["run_id"], vrun="vrun-late")
    past = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    with db_core.connect() as conn:
        conn.execute("UPDATE routine_runs SET lease_expires_at=? WHERE run_id=?", (past, run["run_id"]))
    monkeypatch.setattr(db_routines, "_visible_run_status", lambda _: "")
    assert adm.settle_claim(post, run_id="vrun-late", outcome="completed") is True
    assert lc.deliver(post, run_id="vrun-late", event="terminal") is False
    assert db_routines.get_run(run["run_id"])["status"] == "running"
