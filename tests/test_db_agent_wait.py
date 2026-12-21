"""B2: ventekontrakt, vaekning gennem den eksisterende dispatch-sti og brugerstop-spaerre."""
from __future__ import annotations

import json
import threading

import pytest

OWNER, WS, SESS, RUN = "bjorn", "ws-wait", "sess-1", "visible-parent"


def _seed_wait_home(*, owner_id: str = OWNER, workspace: str = WS, session_id: str = SESS) -> None:
    import hashlib
    from datetime import UTC, datetime
    from core.runtime import db, db_core, db_inbox
    from core.services.chat_sessions import _sikr_flag_kolonner

    db_inbox._skema_klar = False
    if hasattr(db, "init_db"):
        db.init_db()
    with db_inbox.connect() as iconn:
        db_inbox._ensure_skema(iconn)
        iconn.commit()
    now = datetime.now(UTC).isoformat()
    email_h = hashlib.sha256(f"{owner_id}@wait.test".encode()).hexdigest()
    with db_core.connect() as conn:
        _sikr_flag_kolonner(conn)
        if conn.execute("SELECT 1 FROM users WHERE user_id=?", (owner_id,)).fetchone():
            conn.execute(
                "UPDATE users SET workspace=?, role='owner', deleted_at=NULL WHERE user_id=?",
                (workspace, owner_id),
            )
        else:
            cols = conn.execute("PRAGMA table_info(users)").fetchall()
            vals = {"user_id": owner_id, "workspace": workspace, "role": "owner",
                    "email_hash": email_h, "email_enc": f"enc:{owner_id}",
                    "name": "Wait Owner", "deleted_at": None, "created_at": now, "updated_at": now}
            row = {}
            for col in cols:
                n, ct, nn, df, pk = col[1], (col[2] or "").upper(), col[3], col[4], col[5]
                if n in vals:
                    row[n] = vals[n]
                elif pk and "INT" in ct:
                    continue
                elif nn and df is None:
                    row[n] = 0 if "INT" in ct or "REAL" in ct else (now if n.endswith("_at") else "")
            ks = list(row.keys())
            conn.execute(f"INSERT INTO users ({','.join(ks)}) VALUES ({','.join('?' * len(ks))})",
                         [row[k] for k in ks])
        if not conn.execute("SELECT 1 FROM chat_sessions WHERE session_id=?", (session_id,)).fetchone():
            cols = conn.execute("PRAGMA table_info(chat_sessions)").fetchall()
            vals = {"session_id": session_id, "owner_user_id": owner_id, "kind": "code",
                    "title": "Wait Code Home", "archived": 0, "workspace_kind": "repo",
                    "workspace_root": "/tmp/ws-wait", "created_at": now, "updated_at": now}
            row = {}
            for col in cols:
                n, ct, nn, df, pk = col[1], (col[2] or "").upper(), col[3], col[4], col[5]
                if n in vals:
                    row[n] = vals[n]
                elif pk and "INT" in ct:
                    continue
                elif nn and df is None:
                    row[n] = 0 if "INT" in ct or "REAL" in ct else (now if n.endswith("_at") else "")
            ks = list(row.keys())
            conn.execute(f"INSERT INTO chat_sessions ({','.join(ks)}) VALUES ({','.join('?' * len(ks))})",
                         [row[k] for k in ks])
        conn.commit()


@pytest.fixture
def w(isolated_runtime, monkeypatch):
    import core.identity.workspace_context as wc
    import core.runtime.db_agent_contract as c
    import core.runtime.db_agent_wait as wait
    from core.runtime import db_inbox
    from core.runtime.db_agent_runtime import create_agent_registry_entry
    from core.services import in_flight_runs as ifr

    _seed_wait_home()
    ifr._mutate(lambda r: r.clear())

    class H:
        k, wait_, ifr_ = c, wait, ifr

        def child(self, name, owner=OWNER, session=SESS, *, bound=True):
            create_agent_registry_entry(agent_id=name, role="r", goal="g")
            c.bind_agent_owner(agent_id=name, owner_user_id=owner, owner_session_id=session)
            if bound and owner == OWNER and session == SESS:
                with monkeypatch.context() as mp:
                    mp.setattr(wc, "current_user_id", lambda: owner)
                    mp.setattr(wc, "current_session_id", lambda: session)
                    mp.setattr(wc, "current_workspace_name", lambda: WS)
                    mp.setattr(wc, "current_role", lambda: "owner")
                    aid = c.accept_assignment(agent_id=name, owner_user_id=owner,
                                              origin_session_id=session, goal="g",
                                              parent_agent_id="jarvis", parent_run_id=RUN)["assignment_id"]
                assert c._conn().execute(
                    "SELECT source_binding_json FROM agent_assignments WHERE assignment_id=?", (aid,)
                ).fetchone()[0]
                return aid
            return c.accept_assignment(agent_id=name, owner_user_id=owner,
                                       origin_session_id=session, goal="g",
                                       parent_agent_id="jarvis", parent_run_id=RUN)["assignment_id"]

        def inbox_row(self, kilde_id):
            with db_inbox.connect() as conn:
                row = conn.execute(
                    "SELECT * FROM inbox_items WHERE bruger_id=? AND kilde_id=?", (OWNER, kilde_id)
                ).fetchone()
                return db_inbox._post_fra_raekke(row) if row is not None else None

        def done(self, aid, status="completed"):
            return c.commit_terminal_outcome(assignment_id=aid, status=status)

        def reg(self, ids, cond="all_terminal", run=RUN, owner=OWNER, session=SESS):
            return wait.register_wait(owner_user_id=owner, origin_session_id=session,
                                      parent_run_id=run, assignment_ids=ids, condition=cond)

        def wakes(self):
            return {k: v for k, v in ifr._load().items() if v.get("wake_kind")}

    yield H()
    ifr._mutate(lambda r: r.clear())


def test_wait_registered_then_child_finishes_writes_exactly_one_system_marked_wake(w):
    from core.services import inbox_binding

    a = w.child("a1")
    ct = w.reg([a])
    assert ct["status"] == "registered" and w.wakes() == {}
    w.done(a)
    assert w.wait_.get_contract(ct["contract_id"])["status"] == "fired"
    (task, rec), = w.wakes().items()
    assert task == f"agentwake-{ct['contract_id']}"
    assert (rec["status"], rec["session_id"], rec["force_user_id"], rec["kind"],
            rec["wake_kind"], rec["notice_pending"], rec["recovery_limit"]) == (
        "queued_inbox", SESS, OWNER, "visible", "agent_wait", False, 3)
    assert rec["original_request"].startswith("[SYSTEM — agentvækning, ikke en besked fra brugeren]")
    assert a in rec["original_request"]
    assert w.wait_.get_contract(ct["contract_id"])["wake_task_id"] == task
    post = w.inbox_row(rec["inbox_kilde_id"])
    assert post is not None and post["session_id"] == SESS
    assert inbox_binding.decision_for_item(post, action="wake").allowed is True


def test_all_terminal_waits_for_both_and_fires_once(w):
    a, b = w.child("a1"), w.child("a2")
    ct = w.reg([a, b])
    w.done(a)
    assert w.wakes() == {} and w.wait_.get_contract(ct["contract_id"])["status"] == "registered"
    w.done(b, "failed")  # et fejlet barn er terminalt
    assert len(w.wakes()) == 1


def test_first_terminal_fires_on_first_and_second_adds_nothing(w):
    a, b = w.child("a1"), w.child("a2")
    w.reg([a, b], "first_terminal")
    w.done(a)
    w.done(b)
    assert len(w.wakes()) == 1


def test_already_terminal_children_fire_at_registration(w):
    a = w.child("a1")
    w.done(a, "cancelled")
    ct = w.reg([a])
    assert ct["status"] == "fired" and len(w.wakes()) == 1


def test_concurrent_terminal_commits_give_one_wake(w):
    ids = [w.child(f"c{i}") for i in range(4)]
    w.reg(ids, "first_terminal")
    ts = [threading.Thread(target=w.done, args=(i,)) for i in ids]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(w.wakes()) == 1


@pytest.mark.parametrize("owner,session", [("anden", SESS), (OWNER, "andensession")])
def test_foreign_assignment_cannot_be_waited_on(w, owner, session):
    a = w.child("a1")
    with pytest.raises(w.k.ContractError) as e:
        w.reg([a], owner=owner, session=session)
    assert e.value.code == "INVALID_SCOPE"
    assert w.k._conn().execute("SELECT COUNT(*) FROM agent_wait_contracts").fetchone()[0] == 0


def test_user_stop_before_child_finishes_blocks_the_wake_but_keeps_the_result(w):
    a = w.child("a1")
    ct = w.reg([a])
    assert w.wait_.block_wakes_for_run(run_id=RUN) == {"blocked": 1, "cancelled": 0}
    w.done(a)
    assert w.wakes() == {}
    assert w.wait_.get_contract(ct["contract_id"])["status"] == "stopped"
    (m,) = w.k.list_pending_results(owner_user_id=OWNER, origin_session_id=SESS)
    assert m["delivery_status"] == "accepted"  # ligger klar til brugerens naeste tur


def test_user_stop_after_the_wake_was_planned_cancels_it_before_it_starts(w, monkeypatch):
    from core.services import inbox_binding

    a = w.child("a1")
    w.reg([a])
    w.done(a)
    (task, rec), = w.wakes().items()
    assert rec["status"] == "queued_inbox"
    assert w.wait_.block_wakes_for_run(run_id=RUN) == {"blocked": 0, "cancelled": 1}
    assert w.wakes()[task]["status"] == "cancelled"
    post = w.inbox_row(rec["inbox_kilde_id"])
    dec = inbox_binding.decision_for_item(post, action="wake")
    assert dec.allowed is False and dec.reason == "inactive_authority"
    from core.services import visible_run_recovery_dispatcher as d
    monkeypatch.setattr("core.services.visible_runs_sections.detached_run.start_user_run_detached",
                        lambda **kw: pytest.fail("vækningen må ikke starte efter brugerstop"))
    assert d.recover_due_once(owner="api")["started"] == 0


def test_stop_marker_written_before_registration_makes_the_contract_stopped(w):
    a = w.child("a1")
    w.wait_.block_wakes_for_run(run_id=RUN)
    ct = w.reg([a])
    assert ct["status"] == "stopped"
    w.done(a)
    assert w.wakes() == {}


def test_stop_of_another_run_does_not_block(w):
    a = w.child("a1")
    w.reg([a])
    w.wait_.block_wakes_for_run(run_id="visible-andet")
    w.done(a)
    assert len(w.wakes()) == 1


def test_dispatcher_starts_the_wake_through_claim_due_recovery(w, monkeypatch):
    """M2 canonical admission: legacy recovery dispatcher never starts new wakes
    directly; canonical inbox claim/prepare/accept-ACK/confirm admits once."""
    from core.runtime import db_inbox_admission, db_inbox_source_lifecycle
    from core.services import agent_result_inbox_adapter, visible_run_recovery_dispatcher as d

    a = w.child("a1")
    w.reg([a])
    w.done(a)
    monkeypatch.setattr("core.services.visible_runs_sections.detached_run.start_user_run_detached",
                        lambda **kw: pytest.fail("legacy dispatcher must never start new wakes"))
    assert d.recover_due_once(owner="api")["started"] == 0

    (task, rec), = w.wakes().items()
    post = w.inbox_row(rec["inbox_kilde_id"])
    assert agent_result_inbox_adapter.build_execution_prompt(post).startswith("[SYSTEM — agentvækning")
    claim = db_inbox_admission.claim_item(post)["claim"]
    assert db_inbox_admission.start_claim(claim)
    assert db_inbox_admission.prepare_accept_claim(claim, run_id="visible-wake-1", session_id=SESS)
    assert db_inbox_source_lifecycle.deliver(claim, run_id="visible-wake-1", event="accepted") is True
    assert db_inbox_admission.confirm_accept_claim(claim, run_id="visible-wake-1")
    assert w.wakes()[task]["admitted_run_id"] == "visible-wake-1"
    assert d.recover_due_once(owner="api")["started"] == 0


def test_busy_session_defers_the_wake_instead_of_starting_a_second_run(w, monkeypatch):
    """Queued wake never starts via legacy dispatcher; true same-run technical
    recovery still defers cleanly on a busy session."""
    from core.services import visible_run_recovery_dispatcher as d

    a = w.child("a1")
    w.reg([a])
    w.done(a)
    monkeypatch.setattr("core.services.run_event_log.active_run_for_session", lambda s: "visible-x")
    monkeypatch.setattr("core.services.visible_runs_sections.detached_run.start_user_run_detached",
                        lambda **kw: pytest.fail("single-flight brudt"))
    assert d.recover_due_once(owner="api")["started"] == 0
    w.ifr_.mark_started(run_id="vis-tech-busy", session_id=SESS, user_message="fortsaet")
    w.ifr_.settle_recovering("vis-tech-busy", reason="shutdown")
    out = d.recover_due_once(owner="api")
    assert (out["started"], out["error"]) == (0, "session-optaget")


def test_an_existing_pending_recovery_in_the_session_absorbs_the_wake(w):
    """M2 retires SID-only merging: distinct occurrences/tasks stay separate
    while identical `task_id` stays idempotent."""
    from core.services.agent_wake_intentions import stage_wake

    w.ifr_.mark_started(run_id="visible-old", session_id=SESS, user_message="gammelt arbejde")
    w.ifr_.settle_recovering("visible-old", reason="shutdown")
    a = w.child("a1")
    ct = w.reg([a])
    w.done(a)
    expected_tid = f"agentwake-{ct['contract_id']}"
    assert w.wait_.get_contract(ct["contract_id"])["wake_task_id"] == expected_tid
    assert w.wakes()[expected_tid]["status"] == "queued_inbox"
    assert w.ifr_.get_record("visible-old")["status"] == "recovering"
    s1 = stage_wake(task_id="x", session_id=SESS, owner_user_id=OWNER, message="m")
    s2 = stage_wake(task_id="x", session_id=SESS, owner_user_id=OWNER, message="m")
    assert s1["created"] is True and s1["merged"] is False
    assert s2["created"] is False and s2["merged"] is False


def test_a_wake_is_not_shown_as_an_interrupted_task(w):
    a = w.child("a1")
    w.reg([a])
    w.done(a)
    assert w.ifr_.recovery_snapshot(SESS) is None


def test_a_wake_lost_between_commit_and_file_is_picked_up_later(w, monkeypatch):
    import core.services.agent_wake_intentions as aw

    real = aw.stage_wake
    monkeypatch.setattr(aw, "stage_wake", lambda **kw: (_ for _ in ()).throw(OSError("disk")))
    a = w.child("a1")
    ct = w.reg([a])
    w.done(a)
    assert w.wakes() == {} and w.wait_.get_contract(ct["contract_id"])["wake_task_id"] == ""
    monkeypatch.setattr(aw, "stage_wake", real)
    assert w.wait_.materialize_pending_wakes() == [ct["contract_id"]]
    assert len(w.wakes()) == 1
    assert w.wait_.materialize_pending_wakes() == []


def test_user_stop_settlement_writes_the_barrier_first(w, monkeypatch):
    from core.services import visible_run_segment_settlement as s

    order = []
    real = w.wait_.block_wakes_for_run
    monkeypatch.setattr(w.wait_, "block_wakes_for_run",
                        lambda **kw: order.append("blokeret") or real(**kw))
    monkeypatch.setattr(s, "settle_segment_exit",
                        lambda **kw: order.append("journal") or "udfald")
    a = w.child("a1")
    ct = w.reg([a])
    assert s.settle_user_stop(run_id=RUN, session_id=SESS) == "udfald"
    assert order == ["blokeret", "journal"]
    assert w.wait_.get_contract(ct["contract_id"])["status"] == "stopped"


def test_dispatcher_tick_recovers_a_wake_lost_between_commit_and_file(w, monkeypatch):
    import core.services.agent_wake_intentions as aw
    from core.services import inbox_binding, visible_run_recovery_dispatcher as d

    real = aw.stage_wake
    monkeypatch.setattr(aw, "stage_wake", lambda **kw: (_ for _ in ()).throw(OSError("disk")))
    a = w.child("a1")
    w.reg([a])
    w.done(a)
    assert w.wakes() == {}
    monkeypatch.setattr(aw, "stage_wake", real)
    monkeypatch.setattr("core.services.visible_runs_sections.detached_run.start_user_run_detached",
                        lambda **kw: pytest.fail("legacy dispatcher must not start wakes"))
    out = d.recover_due_once(owner="api")
    assert out["started"] == 0
    (_tid, rec), = w.wakes().items()
    assert rec["status"] == "queued_inbox" and rec["session_id"] == SESS
    post = w.inbox_row(rec["inbox_kilde_id"])
    assert post is not None and post["session_id"] == SESS
    assert inbox_binding.decision_for_item(post, action="wake").allowed is True


def test_unbound_assignment_wait_parks_and_never_authorizes_wake(w, monkeypatch):
    from core.services import inbox_binding, visible_run_recovery_dispatcher as d

    a = w.child("a-unbound", bound=False)
    ct = w.reg([a])
    w.done(a)
    (task, rec), = w.wakes().items()
    assert task == f"agentwake-{ct['contract_id']}" and rec["status"] == "parked"
    if rec.get("inbox_kilde_id"):
        post = w.inbox_row(rec["inbox_kilde_id"])
        assert inbox_binding.decision_for_item(post, action="wake").allowed is False
    monkeypatch.setattr("core.services.visible_runs_sections.detached_run.start_user_run_detached",
                        lambda **kw: pytest.fail("unbound wake must never start"))
    assert d.recover_due_once(owner="api")["started"] == 0


def test_to_registreringer_af_samme_ventepunkt_giver_én_kontrakt(w):
    """Samme (parent_run, condition, assignments) er SAMME ventepunkt.

    Maalt 10/11-2026: hvert supervisor-sweep registrerede en ny kontrakt for det samme
    raad, saa parenten blev vaekket igen og igen om en tilstand der ikke aendrede sig.
    Idempotensen haandhaeves i DB'en (unik index), ikke kun i Python.
    """
    a = w.child("a")
    first = w.reg([a])
    second = w.reg([a])
    assert first["contract_id"] == second["contract_id"]
    n = w.k._conn().execute("SELECT COUNT(*) FROM agent_wait_contracts").fetchone()[0]
    assert n == 1, f"der blev oprettet {n} kontrakter for ét ventepunkt"


def test_forskellige_ventepunkter_er_stadig_forskellige(w):
    """Idempotensen maa ikke smelte to RIGTIGE ventepunkter sammen."""
    a, b = w.child("a"), w.child("b")
    one = w.reg([a])
    two = w.reg([b])
    three = w.reg([a], cond="first_terminal")
    assert len({one["contract_id"], two["contract_id"], three["contract_id"]}) == 3
