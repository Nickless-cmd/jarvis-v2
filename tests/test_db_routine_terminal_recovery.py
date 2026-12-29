"""Settlement must prove the exact occurrence and both receipts under one writer lock."""
from datetime import UTC, datetime

import pytest

from tests.test_routine_fence_reconcile import park_world  # noqa: F401


def _snapshot():
    from core.runtime import db_core

    with db_core.connect() as conn:
        post = conn.execute(
            "SELECT admission_state,status,source_terminal_ack,admission_reason,source_callback_error,"
            "afgjort_grund,afgjort_at FROM inbox_items WHERE origin='routine'",
        ).fetchone()
        effects = tuple(r[0] for r in conn.execute("SELECT status FROM routine_tool_effects"))
        events = tuple((r[0], bool(r[1])) for r in conn.execute(
            "SELECT kind,event_id LIKE '%:inbox-terminal:%' FROM routine_run_events WHERE terminal=1",
        ))
        durable = tuple(tuple(tuple(r) for r in conn.execute(f"SELECT * FROM {table} ORDER BY rowid"))
                        for table in ("routine_runs", "routine_run_events", "routine_tool_effects",
                                      "routine_deliveries", "routine_run_activations"))
        return tuple(post), effects, events, durable


def _check_preserved():
    from core.services.routine_reconciler import RoutineReconciler

    before = _snapshot()
    count = RoutineReconciler().reconcile_once()
    after = _snapshot()
    print("before", before[0][:5], "after", after[0][:5], "effects", after[1],
          "terminal (kind, inbox receipt)", after[2], "count", count)
    assert before[0][:3] == ("needs_reconcile", "aaben", 0)
    assert after[0] == before[0]
    assert after == before
    assert count == 0


@pytest.mark.parametrize("effect", ["outcome_unknown", "dispatching"])
def test_generic_success_never_resolves_unknown_write(park_world, effect):  # noqa: F811
    from core.runtime import db_inbox_admission as adm, db_routines

    _, rid, _, vrun, post = park_world[-1]()
    generation = db_routines.get_run(rid)["lease_generation"]
    db_routines.record_tool_effect_started(
        run_id=rid, call_id="write", tool_name="write_file", expected_generation=generation,
    )
    assert not adm.settle_claim(post, run_id=vrun, outcome="completed" if effect == "outcome_unknown" else "interrupted")
    assert _snapshot()[1] == (effect,)
    db_routines.complete_run_success(rid, expected_generation=generation, result=b"generic", delivery_channel=None)
    assert _snapshot()[2] == (("succeeded", False),)
    _check_preserved()


def _canonical(world, outcome):
    from core.runtime import db_core, db_inbox_admission as adm, db_inbox_source_lifecycle as life, db_visible

    _, rid, sid, vrun, post = world[-1]()
    with db_core.connect() as conn:
        db_visible.ensure_visible_tables(conn)
        stamp = datetime.now(UTC).isoformat()
        conn.execute(
            "INSERT INTO visible_runs(run_id,user_id,session_id,lane,provider,model,status,started_at,finished_at) "
            "VALUES (?,?,?,'visible','test','test',?,?,?)", (vrun, post["bruger_id"], sid, outcome, stamp, stamp),
        )
    assert adm.settle_claim(post, run_id=vrun, outcome=outcome)
    assert life.deliver(post, run_id=vrun, event="terminal")
    # Simulate divergence of the inbox projection only, keeping both canonical source receipts.
    with db_core.connect() as conn:
        assert conn.execute(
            "UPDATE inbox_items SET admission_state='needs_reconcile',status='aaben',source_terminal_ack=0,"
            "admission_reason='terminal_outcome_unknown',source_callback_error='terminal:missing',"
            "afgjort_grund='missing',afgjort_at='' WHERE task_id=?", (rid,),
        ).rowcount == 1
    return rid


@pytest.mark.parametrize(("outcome", "status"), [
    ("completed", "done"), ("failed", "fejlet"), ("cancelled", "drop"),
])
def test_restore_one_proven_receipt_once(park_world, outcome, status):  # noqa: F811
    from core.services.routine_reconciler import RoutineReconciler

    _canonical(park_world, outcome)
    before = _snapshot()
    assert before[0][:3] == ("needs_reconcile", "aaben", 0)
    assert RoutineReconciler().reconcile_once() == 1
    after = _snapshot()
    assert after[0][:6] == ("terminal", status, 1, "reconciled_terminal_run", "", outcome)
    assert after[0][6] and after[1:] == before[1:]
    assert RoutineReconciler().reconcile_once() == 0
    assert _snapshot() == after


@pytest.mark.parametrize("damage", [
    "UPDATE inbox_items SET task_id='different-run'",
    "UPDATE inbox_items SET kilde_id='different-occurrence'",
    "UPDATE inbox_items SET binding_json='{}'",
    "UPDATE inbox_items SET claim_epoch=claim_epoch+1",
    "UPDATE routine_runs SET lease_generation=lease_generation+1",
    "UPDATE routine_runs SET result_enc=x'00'",
    "UPDATE routine_run_events SET payload_enc=x'00' WHERE terminal=1",
    "UPDATE routine_run_events SET payload_enc=x'00' WHERE kind='inbox_accepted'",
    "UPDATE inbox_items SET binding_json=json_set(binding_json,'$.revision',99)",
    "UPDATE inbox_items SET binding_json=json_set(binding_json,'$.scope.workspace','other')",
    "UPDATE inbox_items SET binding_json=json_set(binding_json,'$.lineage','other')",
    "UPDATE inbox_items SET permission_session='other'",
    "UPDATE visible_runs SET status='running'",
    "UPDATE visible_runs SET user_id='other'",
    "UPDATE routine_run_events SET event_id='other' WHERE kind='inbox_accepted'",
    "UPDATE routine_run_events SET event_id='other' WHERE terminal=1",
    "INSERT INTO routine_tool_effects SELECT 'extra',run_id,'c',x'00',lease_generation,"
    "'outcome_unknown',updated_at,NULL FROM routine_runs",
    "INSERT INTO routine_tool_effects SELECT 'extra',run_id,'c',x'00',lease_generation,"
    "'dispatching',updated_at,NULL FROM routine_runs",
])
def test_doubt_blocks_even_with_other_valid_evidence(park_world, damage):  # noqa: F811
    from core.runtime import db_core

    _canonical(park_world, "completed")
    with db_core.connect() as conn:
        assert conn.execute(damage).rowcount == 1
    _check_preserved()


def test_no_inbox_on_first_run(isolated_runtime):
    from core.runtime import db_core
    from core.services.routine_reconciler import RoutineReconciler

    with db_core.connect() as conn:
        assert not conn.execute("SELECT 1 FROM sqlite_master WHERE name='inbox_items'").fetchone()
    assert RoutineReconciler().reconcile_once() == 0


def test_other_terminal_run_cannot_close_a_running_predecessor(park_world):  # noqa: F811
    from core.runtime import db_core, db_routines
    from core.services.routine_reconciler import RoutineReconciler
    from tests.test_routine_session_fence import _pair

    rid, old, fresh = _pair(park_world)
    with db_core.connect() as conn:
        assert conn.execute(
            "UPDATE routine_runs SET visible_run_id=?,session_id=? WHERE run_id=?",
            (old["admitted_run_id"], old["session_id"], fresh["task_id"]),
        ).rowcount == 1
    db_routines.transition_run(fresh["task_id"], to_status="succeeded")
    RoutineReconciler().reconcile_once()
    actual = db_routines.find_inbox_post_readonly(old["bruger_id"], old["kilde_id"])
    assert db_routines.get_run(rid)["status"] == "running"
    assert db_routines.get_run(fresh["task_id"])["status"] == "succeeded"
    print("different occurrence, original run running, post", actual["admission_state"],
          actual["status"], actual["source_terminal_ack"])
    assert actual["admission_state"] == "needs_reconcile"
    assert actual == old
