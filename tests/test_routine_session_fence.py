"""A new scheduled occurrence must not settle or replay a parked predecessor."""
from datetime import UTC, datetime, timedelta

import pytest

from tests.test_routine_fence_reconcile import park_world  # noqa: F401 - shared SQLite fixture


def _pair(world, outcome="completed", *, migrated=False, requester=None):
    from core.runtime import db_core, db_inbox_admission as adm, db_routines, db_visible
    from core.runtime.db_routine_park import record_unledgered_effect_unknown
    from core.services import routine_dispatch, routine_runner, routine_scheduler

    owner, _, _, admit = world
    view, rid, sid, vrun, post = admit()
    uid = owner["user_id"]
    now = datetime.now(UTC)
    started = (now - timedelta(minutes=6)).isoformat()
    ended = (now - timedelta(minutes=5)).isoformat()
    if outcome != "interrupted":
        assert record_unledgered_effect_unknown(
            run_id=rid, call_id="prior", tool_name="read_file", owner_user_id=uid,
            lease_generation=db_routines.get_run(rid)["lease_generation"],
        )
    with db_core.connect() as conn:
        db_visible.ensure_visible_tables(conn)
        conn.execute(
            "INSERT INTO visible_runs(run_id,user_id,session_id,lane,provider,model,status,started_at,finished_at) "
            "VALUES (?,?,?,'visible','test','test',?,?,?)", (vrun, uid, sid, outcome, started, ended),
        )
        conn.execute("UPDATE routines SET created_at=? WHERE routine_id=?",
                     ((now - timedelta(minutes=11)).isoformat(), view.id))
        conn.execute("UPDATE routine_runs SET started_at=?,lease_expires_at=? WHERE run_id=?", (started, ended, rid))
        conn.execute("UPDATE routine_run_events SET created_at=? WHERE run_id=? AND kind='inbox_accepted'",
                     (started, rid))
        conn.execute("UPDATE inbox_items SET claim_expires_at=? WHERE kilde_id=?", (ended, post["kilde_id"]))
    assert not adm.settle_claim(post, run_id=vrun, outcome=outcome)
    if migrated:
        from core.services import recurring_tasks

        recurring_tasks._ensure_table()
        recurring_tasks._create(
            task_id="rec-test", source="test", focus="check", interval_minutes=10,
            next_fire_at=(now - timedelta(minutes=1)).isoformat(), now=ended, session_id=sid,
        )
        with db_core.connect() as conn:
            conn.execute("UPDATE recurring_tasks SET verified_owner_user_id=?, user_id=? WHERE task_id='rec-test'",
                         (uid, uid if requester is None else requester))
            conn.execute("INSERT INTO routine_legacy_links VALUES "
                         "('link-test',?,NULL,'recurring','rec-test',x'00',?)", (view.id, ended))
        recurring_tasks._fire_due()
        recurring_tasks._fire_due()
        with db_core.connect() as conn:
            assert conn.execute("SELECT fire_count FROM recurring_tasks WHERE task_id='rec-test'").fetchone()[0] == 1
    else:
        assert routine_scheduler.fire_due(now=now) == [view.id]
    assert routine_scheduler.fire_due(now=now) == []
    routed = routine_dispatch.route_next(routine_runner.RoutineRunner())
    assert routed.path == "session"
    fresh = db_routines.find_inbox_post_readonly(
        uid, adm.occurrence_key(uid, "routine", view.id, routed.run_id),
    )
    old = db_routines.find_inbox_post_readonly(uid, post["kilde_id"])
    assert old["admission_state"] == "needs_reconcile"
    assert fresh["session_id"] == old["session_id"] == sid
    return rid, old, fresh


@pytest.mark.parametrize("outcome", ["completed", "failed", "cancelled", "interrupted"])
def test_new_occurrence_can_start_exactly_once_without_settling_old_one(park_world, outcome):  # noqa: F811
    _check_single_start(_pair(park_world, outcome), outcome)


def _check_single_start(pair, outcome):
    from core.runtime import db_core, db_inbox_admission as adm, db_inbox_source_lifecycle as life, db_routines

    rid, old, fresh = pair
    before = db_routines.get_run(rid)
    assert adm.claim_item(old)["status"] == "denied"
    result = adm.claim_item(fresh)
    assert result["status"] == "ok", result
    assert adm.claim_item(fresh)["status"] == "denied"
    claim = result["claim"]
    assert adm.start_claim(claim)
    assert adm.prepare_accept_claim(claim, run_id="new-turn", session_id=claim["session_id"])
    assert life.deliver(claim, run_id="new-turn", event="accepted")
    assert adm.confirm_accept_claim(claim, run_id="new-turn")
    assert db_routines.get_run(fresh["task_id"])["visible_run_id"] == "new-turn"
    assert db_routines.get_run(rid) == before
    assert db_routines.find_inbox_post_readonly(old["bruger_id"], old["kilde_id"]) == old
    with db_core.connect() as conn:
        assert not conn.execute("SELECT 1 FROM routine_deliveries WHERE run_id=?", (rid,)).fetchone()
        if outcome != "interrupted":
            assert conn.execute("SELECT status FROM routine_tool_effects WHERE run_id=?",
                                (rid,)).fetchone()[0] == "outcome_unknown"


@pytest.mark.parametrize("damage", [
    "UPDATE visible_runs SET status='running'",
    "UPDATE routine_runs SET idempotency_key=replace(idempotency_key,'schedule:','recurring:') WHERE status='queued'",
    "UPDATE routine_runs SET lease_expires_at=updated_at WHERE status='queued'",
    "UPDATE routine_runs SET finished_at=updated_at WHERE status='queued'",
    "UPDATE routine_runs SET lease_generation=0 WHERE status='running'",
    "INSERT INTO routine_run_events SELECT 'extra-old',run_id,98,'finished',x'00',1,updated_at "
    "FROM routine_runs WHERE status='running'",
    "INSERT INTO routine_run_events SELECT 'extra-new',run_id,99,'inbox_accepted',x'00',0,updated_at "
    "FROM routine_runs WHERE status='queued'",
    "UPDATE visible_runs SET started_at=NULL",
    "UPDATE routine_runs SET started_at=NULL WHERE status='running'",
    "UPDATE routine_run_events SET created_at='2099-01-01T00:00:00+00:00' WHERE kind='inbox_accepted'",
    "UPDATE routine_runs SET created_at='2020-01-01T00:00:00+00:00' WHERE status='queued'",
    "UPDATE routine_tool_effects SET lease_generation=99",
    "INSERT INTO inbox_items(bruger_id,kildetype,kilde_id,created_at,session_id,admission_state) "
    "SELECT bruger_id,kildetype,'busy',created_at,session_id,'starting' FROM inbox_items "
    "WHERE admission_state='needs_reconcile'",
    "UPDATE visible_runs SET started_at='2099-01-01T00:00:00+00:00'",
    "UPDATE routine_runs SET finished_at=updated_at WHERE status='running'",
    "UPDATE routine_run_events SET terminal=1 WHERE kind='inbox_accepted'",
    "UPDATE routine_runs SET lease_generation=1 WHERE status='queued'",
    "UPDATE routine_runs SET started_at=updated_at WHERE status='queued'",
    "DELETE FROM routine_tool_effects WHERE status='outcome_unknown'",
    "UPDATE routine_runs SET idempotency_key=upper(idempotency_key) WHERE status='queued'",
    "UPDATE visible_runs SET user_id='other'",
    "UPDATE visible_runs SET session_id='other'",
    "UPDATE visible_runs SET finished_at=''",
    "UPDATE visible_runs SET finished_at='2099-01-01T00:00:00+00:00'",
    "DELETE FROM visible_runs",
    "DELETE FROM routine_run_events WHERE kind='inbox_accepted'",
    "UPDATE routine_runs SET lease_holder='wrong' WHERE status='running'",
    "UPDATE routine_runs SET lease_expires_at='2099-01-01T00:00:00+00:00' WHERE status='running'",
    "UPDATE inbox_items SET claim_expires_at='2099-01-01T00:00:00+00:00' WHERE admission_state='needs_reconcile'",
    "UPDATE inbox_items SET source_accepted_ack=0 WHERE admission_state='needs_reconcile'",
    "UPDATE inbox_items SET admission_reason='prestart_source_rejected' WHERE admission_state='needs_reconcile'",
    "UPDATE inbox_items SET binding_json='{}' WHERE admission_state='needs_reconcile'",
    "UPDATE routine_runs SET trigger_source='manual' WHERE status='queued'",
    "UPDATE routine_runs SET idempotency_key='schedule:2020-01-01T00:00:00+00:00' WHERE status='queued'",
    "UPDATE routine_runs SET idempotency_key='schedule:not-an-instant' WHERE status='queued'",
    "UPDATE routine_tool_effects SET status='dispatching'",
])
def test_unproven_or_live_predecessor_keeps_session_claimed(park_world, damage):  # noqa: F811
    from core.runtime import db_core, db_inbox_admission as adm, db_routines

    _, old, fresh = _pair(park_world)
    with db_core.connect() as conn:
        assert conn.execute(damage).rowcount > 0
    assert adm.claim_item(fresh) == {"status": "denied", "reason": "session_claimed"}
    assert db_routines.find_inbox_post_readonly(fresh["bruger_id"], fresh["kilde_id"]) == fresh
    assert db_routines.find_inbox_post_readonly(old["bruger_id"], old["kilde_id"])["admission_state"] == "needs_reconcile"


def test_competing_claims_have_exactly_one_winner(park_world):  # noqa: F811
    _check_competing_claims(_pair(park_world))


def _check_competing_claims(pair):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from core.runtime import db_inbox_admission as adm, db_routines

    rid, old, fresh = pair
    before = db_routines.get_run(rid)
    barrier = Barrier(2)

    def race(post):
        barrier.wait(timeout=5)
        return adm.claim_item(post)["status"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(race, [fresh, fresh])) == ["denied", "ok"]
    assert db_routines.get_run(rid) == before
    assert db_routines.find_inbox_post_readonly(old["bruger_id"], old["kilde_id"]) == old


@pytest.mark.parametrize("outcome", ["completed", "interrupted"])
def test_idle_poll_admits_once_and_keeps_old_receipt_unchanged(park_world, monkeypatch, outcome):  # noqa: F811
    _check_idle_poll(_pair(park_world, outcome), monkeypatch)


def _check_idle_poll(pair, monkeypatch):
    from core.runtime import db_routines
    from core.services import inbox_idle_waker as waker, visible_autonomous_run

    rid, old, fresh = pair
    before = db_routines.get_run(rid)
    for _ in range(2):
        expired = db_routines.reconcile_expired_runs(now=datetime.now(UTC))
        assert [(item["run_id"], item["status"]) for item in expired] == [(rid, "running")]
    calls = []

    def synthetic_start(text, *, session_id, task_id, required_admission, started_callback, **kwargs):
        calls.append((session_id, task_id))
        assert required_admission(visible_run_id="new-turn", session_id=session_id)
        started_callback(visible_run_id="new-turn", session_id=session_id)
        return True

    monkeypatch.setattr(visible_autonomous_run, "start_autonomous_run", synthetic_start)
    uid = old["bruger_id"]
    result = waker.vaek_paa_aabne_poster(bruger_id=uid, _nexus_checked=True)
    assert result == {"status": "ok", "vaekket": 1, "denials": []}
    assert waker.vaek_paa_aabne_poster(bruger_id=uid, _nexus_checked=True)["vaekket"] == 0
    assert calls == [(old["session_id"], fresh["task_id"])]
    assert db_routines.get_run(fresh["task_id"])["visible_run_id"] == "new-turn"
    assert db_routines.get_run(rid) == before
    assert db_routines.find_inbox_post_readonly(uid, old["kilde_id"]) == old


@pytest.mark.parametrize("damage", [
    None,
    "UPDATE recurring_tasks SET verified_owner_user_id='other'",
    "UPDATE recurring_tasks SET status='cancelled'",
    "UPDATE recurring_tasks SET last_fired_at=''",
    "UPDATE recurring_tasks SET user_id='other'",
    "UPDATE recurring_tasks SET next_fire_at=last_fired_at",
    "DROP TABLE recurring_tasks",
    "DELETE FROM routine_legacy_links",
    "INSERT INTO routine_legacy_links SELECT 'extra',routine_id,NULL,'recurring','ambiguous',x'00',created_at "
    "FROM routine_legacy_links",
])
def test_migrated_source_requires_single_active_verified_recurring_link(park_world, monkeypatch, damage):  # noqa: F811
    from core.runtime import db_core, db_inbox_admission as adm, db_routines

    monkeypatch.setenv("JARVIS_ROUTINES_CUTOVER", "recurring:rec-test")
    rid, old, fresh = _pair(park_world, migrated=True)
    before = db_routines.get_run(rid)
    assert db_routines.get_run(fresh["task_id"])["idempotency_key"].startswith("recurring:")
    if damage:
        with db_core.connect() as conn:
            changed = conn.execute(damage)
            assert changed.rowcount > 0 or damage.startswith("DROP TABLE")
        assert adm.claim_item(fresh) == {"status": "denied", "reason": "session_claimed"}
        assert db_routines.find_inbox_post_readonly(fresh["bruger_id"], fresh["kilde_id"]) == fresh
    else:
        assert adm.claim_item(fresh)["status"] == "ok"
        assert adm.claim_item(fresh)["status"] == "denied"
    assert db_routines.get_run(rid) == before
    assert db_routines.find_inbox_post_readonly(old["bruger_id"], old["kilde_id"]) == old


def test_changed_target_is_rejected_by_existing_authority_before_the_session_check(park_world):  # noqa: F811
    from core.runtime import db_core, db_inbox_admission as adm, db_routines

    _, old, fresh = _pair(park_world)
    with db_core.connect() as conn:
        assert conn.execute("UPDATE routine_runs SET session_id='other' WHERE status='queued'").rowcount == 1
    assert adm.claim_item(fresh) == {"status": "denied", "reason": "unbound"}
    assert db_routines.find_inbox_post_readonly(old["bruger_id"], old["kilde_id"]) == old
    blocked = db_routines.find_inbox_post_readonly(fresh["bruger_id"], fresh["kilde_id"])
    assert blocked["admission_reason"] == "unbound" and not blocked["claim_token"]
