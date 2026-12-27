"""Loss of an acceptance ACK is distinct from an interrupted model run."""
from datetime import UTC, datetime, timedelta
import sqlite3

import pytest

from tests.inbox_admission_support import world
from tests.test_routine_inbox_atomic import atomic_world
from tests.test_self_wakeup_m2_decisions_and_prompt import sw_world, _inbox_row, _set_wakeup_times
from core.runtime import db_inbox_admission as adm, db_inbox_source_lifecycle as life
from core.services import inbox_prestart_recovery as recovery, self_wakeup as wake


@pytest.mark.parametrize("fault", ["recover", "crash", "visible", "receipt", "unknown", "expired"])
def test_failed_prestart(sw_world, monkeypatch, fault):
    from core.identity.workspace_context import reset_context, set_context

    _, db, _, sid, *_ = sw_world
    ctx = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=sid)
    try:
        wid = wake.schedule_self_wakeup(delay_seconds=60, prompt="sample wake")["wakeup"]["wakeup_id"]
        _set_wakeup_times(db, "owner", wid, fire_at=datetime.now(UTC) - timedelta(seconds=10))
        claim = adm.claim_item(_inbox_row(db, "owner", wid))["claim"]
        run = "autonomous-no-start"
        assert adm.start_claim(claim)
        assert adm.prepare_accept_claim(claim, run_id=run, session_id=sid)
        def lost(*args):
            raise sqlite3.OperationalError("database is locked")
        with monkeypatch.context() as m:
            m.setattr(life, "_ack", lost)
            assert not life.deliver(claim, run_id=run, event="accepted")
        if fault != "unknown":
            assert adm.park_prestart_claim(claim, run_id=run)
        if fault == "visible":
            with db.connect() as conn:
                conn.execute("INSERT INTO visible_runs(run_id,session_id,lane,provider,model,status,finished_at) "
                             "VALUES (?,?,'visible','test','test','completed','2026-01-01')", (run, sid))
        if fault == "receipt":
            records = wake._load()
            next(r for r in records if r['wakeup_id'] == wid)['m1_accepted']['claim_epoch'] += 1
            wake._save(records)
        if fault == "expired":
            _set_wakeup_times(db, "owner", wid, fire_at=datetime.now(UTC) - timedelta(hours=2),
                              expires_at=datetime.now(UTC) - timedelta(hours=1))
        if fault == "crash":
            save = recovery.state_store.save_json_private
            def interrupted(*args):
                save(*args)
                raise OSError("after source commit")
            with monkeypatch.context() as m:
                m.setattr(recovery.state_store, "save_json_private", interrupted)
                recovery.recover("owner")
                assert _inbox_row(db, "owner", wid)["admission_state"] == "needs_reconcile"
        recovery.recover("owner")
        recovery.recover("owner")
        after = _inbox_row(db, "owner", wid)
        assert after["status"] == "aaben"
        if fault not in {"recover", "crash"}:
            assert after["claim_token"] == claim["claim_token"]
            assert after["admitted_run_id"] == run
            return
        assert after["admission_state"] == "bound"
        assert not life.deliver(claim, run_id=run, event="accepted")
        new = adm.claim_item(after)["claim"]
        assert new["claim_epoch"] == claim["claim_epoch"] + 1
        assert adm.claim_item(after)["status"] == "denied"
        assert adm.start_claim(new)
        assert adm.prepare_accept_claim(new, run_id="new", session_id=sid)
        assert life.deliver(new, run_id="new", event="accepted")
        assert adm.confirm_accept_claim(new, run_id="new")
        rec = next(r for r in wake._load() if r["wakeup_id"] == wid)
        assert rec["m1_rejected_prestart"]["run_id"] == run
        assert rec["m1_accepted"]["run_id"] == "new"
    finally:
        reset_context(ctx)


def test_confirmed_interruption_fences_only_that_wake(sw_world):
    from core.identity.workspace_context import reset_context, set_context
    from core.services import inbox_state

    _, db, _, sid, *_ = sw_world
    ctx = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=sid)
    try:
        def book(prompt):
            wid = wake.schedule_self_wakeup(delay_seconds=60, prompt=prompt)["wakeup"]["wakeup_id"]
            _set_wakeup_times(db, "owner", wid, fire_at=datetime.now(UTC) - timedelta(seconds=10))
            return _inbox_row(db, "owner", wid)
        first, second = book("first wake"), book("second wake")
        claim = adm.claim_item(first)["claim"]
        run = "autonomous-interrupted"
        assert adm.start_claim(claim)
        assert adm.prepare_accept_claim(claim, run_id=run, session_id=sid)
        assert life.deliver(claim, run_id=run, event="accepted")
        assert adm.confirm_accept_claim(claim, run_id=run)
        with db.connect() as conn:
            conn.execute("INSERT INTO visible_runs(run_id,user_id,session_id,lane,provider,model,status,finished_at) "
                         "VALUES (?,'other',?,'visible','test','test','interrupted','now')", (run, sid))
        assert inbox_state.afregn_terminale_claims("owner")["afregnet"] == 0
        assert adm.claim_item(second)["reason"] == "session_claimed"
        assert _inbox_row(db, "owner", first["binding"]["source_id"])["admission_state"] == "accepted"
        with db.connect() as conn:
            conn.execute("UPDATE visible_runs SET user_id='owner' WHERE run_id=?", (run,))
        assert inbox_state.afregn_terminale_claims("owner")["afregnet"] == 0
        assert adm.claim_item(second)["status"] == "ok"
        old = _inbox_row(db, "owner", first["binding"]["source_id"])
        assert old["status"] == "aaben" and old["admission_state"] == "needs_reconcile"
        assert adm.claim_item(old)["status"] == "denied"
    finally:
        reset_context(ctx)


def _age_claim(claim):
    now = datetime.now(UTC)
    with adm._authority_connection() as c:
        c.execute("""UPDATE inbox_items SET sidste_vaekning_at=?, claim_expires_at=?
                    WHERE claim_token=?""", ((now-timedelta(seconds=150)).isoformat(),
                                               (now-timedelta(seconds=30)).isoformat(), claim["claim_token"]))


@pytest.mark.parametrize("case", ["recover", "fresh", "visible", "reserved", "ack", "accepted", "consumed"])
def test_expired_unadmitted_self_wake(sw_world, case):
    from core.identity.workspace_context import reset_context, set_context
    from core.services.background_start_reservation import reserve_background_start
    from contextlib import nullcontext

    _, db, _, sid, *_ = sw_world
    ctx = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=sid)
    try:
        wid = wake.schedule_self_wakeup(delay_seconds=60, prompt="sample wake")["wakeup"]["wakeup_id"]
        _set_wakeup_times(db, "owner", wid, fire_at=datetime.now(UTC) - timedelta(minutes=5))
        claim = adm.claim_item(_inbox_row(db, "owner", wid))["claim"]
        assert adm.start_claim(claim)
        records = wake._load()
        next(r for r in records if r["wakeup_id"] == wid)["status"] = "fired"
        wake._save(records)
        if case == "accepted":
            assert adm.prepare_accept_claim(claim, run_id="autonomous-known", session_id=sid)
        if case != "fresh":
            _age_claim(claim)
        if case == "visible":
            with db.connect() as c:
                c.execute("""INSERT INTO visible_runs(run_id,session_id,lane,provider,model,status,finished_at)
                             VALUES ('unrelated',?,'visible','test','test','completed',?)""",
                          (sid, datetime.now(UTC).isoformat()))
        if case == "ack":
            with db.connect() as c:
                c.execute("UPDATE inbox_items SET source_accepted_ack=1")
        if case == "consumed":
            records = wake._load()
            next(r for r in records if r["wakeup_id"] == wid)["consumed_at"] = datetime.now(UTC).isoformat()
            wake._save(records)
        with reserve_background_start(sid) if case == "reserved" else nullcontext():
            recovery.recover("owner")
        row = _inbox_row(db, "owner", wid)
        assert row["status"] == "aaben"
        if case == "recover":
            assert row["admission_state"] == "bound" and not row["claim_token"]
            fresh = adm.claim_item(row)["claim"]
            assert fresh["claim_epoch"] > claim["claim_epoch"]
            assert not adm.prepare_accept_claim(claim, run_id="late", session_id=sid)
        else:
            assert row["claim_token"] == claim["claim_token"]
    finally:
        reset_context(ctx)


@pytest.mark.parametrize("case", ["recover", "leased", "visible", "finished"])
def test_only_unused_routine_released(atomic_world, case):
    from core.runtime import db_routines
    from core.services import routine_dispatch, routine_runner

    owner, _, _, _, _, book, new_run = atomic_world
    uid = owner["user_id"]
    routine = book()
    run = new_run(routine.id)["run_id"]
    out = routine_dispatch.route_next(routine_runner.RoutineRunner())
    assert out.path == "session" and out.run_id == run
    kid = adm.occurrence_key(uid, "routine", routine.id, run)
    claim = adm.claim_item(db_routines.find_inbox_post_readonly(uid, kid))["claim"]
    assert adm.start_claim(claim)
    _age_claim(claim)
    with adm._authority_connection() as c:
        if case == "leased":
            c.execute("UPDATE routine_runs SET lease_generation=1,lease_holder='other'")
        elif case == "visible":
            c.execute("UPDATE routine_runs SET visible_run_id='known'")
        elif case == "finished":
            c.execute("UPDATE routine_runs SET status='succeeded'")
    recovery.recover(uid)
    post = db_routines.find_inbox_post_readonly(uid, kid)
    assert post["admission_state"] == ("bound" if case == "recover" else "starting")
    assert post["status"] == "aaben"


def _expired_routines(atomic_world, count, exclude=()):
    from core.runtime import db_routines
    from core.services import routine_dispatch, routine_runner

    owner, _, _, _, _, book, new_run = atomic_world
    uid = owner["user_id"]
    claims = {}
    for _ in range(count):
        routine = book(choice="NEW_DEDICATED_SESSION")
        run = new_run(routine.id)["run_id"]
        out = routine_dispatch.route_next(routine_runner.RoutineRunner(), exclude=set(exclude) | set(claims))
        assert out.path == "session" and out.run_id == run
        kid = adm.occurrence_key(uid, "routine", routine.id, run)
        claim = adm.claim_item(db_routines.find_inbox_post_readonly(uid, kid))["claim"]
        assert adm.start_claim(claim)
        _age_claim(claim)
        claims[run] = claim
    return uid, claims


def _starting_states():
    with adm._authority_connection() as conn:
        return {r["task_id"]: (r["admission_state"], r["claim_token"], r["status"])
                for r in conn.execute("SELECT * FROM inbox_items WHERE origin='routine'")}


def test_sweep_rotates_past_protected_starts_per_owner(atomic_world, monkeypatch):
    uid, claims = _expired_routines(atomic_world, 10)
    *held, ninth, foreign = claims
    with adm._authority_connection() as conn:
        # Even a completed visible run in a different session protects its task.
        conn.execute("""INSERT INTO visible_runs(run_id,session_id,lane,provider,model,status,finished_at)
                        VALUES (?,'other','visible','test','test','completed',?)""",
                     (held[0], datetime.now(UTC).isoformat()))
        conn.executemany("UPDATE routine_runs SET lease_generation=1,lease_holder='other' WHERE run_id=?",
                         [(run,) for run in held[1:]])
        # Mismatched source ownership must never allow release.
        conn.execute("UPDATE inbox_items SET bruger_id='other-owner' WHERE task_id=?", (foreign,))
    expected = {run: ("starting", claim["claim_token"], "aaben") for run, claim in claims.items()}
    checked = []
    release = recovery._release_unstarted

    def observe(row):
        checked.append(row["task_id"])
        return release(row)

    monkeypatch.setattr(recovery, "_release_unstarted", observe)
    recovery.recover(uid)
    assert checked == held
    assert _starting_states() == expected
    checked.clear()
    recovery.recover("other-owner")
    assert checked == [foreign]
    assert _starting_states() == expected

    # New arrivals must not extend the current pass indefinitely.
    _, arrivals = _expired_routines(atomic_world, 1, exclude=claims)
    newest, = arrivals
    expected[newest] = ("starting", arrivals[newest]["claim_token"], "aaben")
    checked.clear()
    recovery.recover(uid)
    expected[ninth] = ("bound", "", "aaben")
    assert _starting_states() == expected
    assert checked == [ninth]
    checked.clear()
    recovery.recover(uid)
    assert checked == held
    assert _starting_states() == expected
    checked.clear()
    recovery.recover(uid)
    expected[newest] = ("bound", "", "aaben")
    assert checked == [newest]
    assert _starting_states() == expected
    late = claims[ninth]
    assert not adm.prepare_accept_claim(late, run_id="late", session_id=late["session_id"])


def test_sweep_limits_work_even_when_all_starts_can_be_released(atomic_world):
    uid, claims = _expired_routines(atomic_world, 9)
    *first, last = claims
    recovery.recover(uid)
    released = {run: ("bound", "", "aaben") for run in first}
    assert _starting_states() == {**released, last: ("starting", claims[last]["claim_token"], "aaben")}
    recovery.recover(uid)
    assert _starting_states() == {**released, last: ("bound", "", "aaben")}


def test_sweep_wraps_immediately_when_tail_was_handled_elsewhere(atomic_world):
    from core.services.background_start_reservation import reserve_background_start

    uid, claims = _expired_routines(atomic_world, 9)
    *first, last = claims
    with reserve_background_start(claims[first[0]]["session_id"]) as active:
        assert active.acquired  # The OS reservation covers all background starts.
        recovery.recover(uid)
        assert _starting_states() == {run: ("starting", claim["claim_token"], "aaben")
                                      for run, claim in claims.items()}
    assert adm.release_claim(claims[last], start_rejected=True)
    recovery.recover(uid)
    assert _starting_states() == {run: ("bound", "", "aaben") for run in claims}
