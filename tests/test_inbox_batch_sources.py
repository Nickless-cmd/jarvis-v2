"""Source-level safeguards exercised in an isolated runtime."""
import json

import pytest

from tests.inbox_admission_support import world
from tests.test_inbox_idle_review import batch, items
from core.services import inbox_idle_review as job


@pytest.mark.parametrize("verdict,expected", [
    ("unverifiable", "unverified_delivery"), ("solved", "parent_receipt_required"),
])
def test_finished_agent_cannot_settle_its_own_wake(batch, verdict, expected):
    from core.runtime import db_agent_contract, db_agent_wait
    db, _, session = batch
    tid = "agentwake-wait-1"
    key = job.admission.occurrence_key("owner", "agent_result", "wait:wait-1", tid)
    db.opret_eller_hent(bruger_id="owner", kildetype="vaekning", kilde_id=key, task_id=tid,
                       origin="agent-wake")
    with db.connect() as c:
        db_agent_contract.ensure_agent_contract_tables(c)
        db_agent_wait.ensure_wait_tables(c)
        c.execute("""INSERT INTO agent_assignments(assignment_id,owner_user_id,agent_id,
            origin_session_id,parent_run_id,status,terminal_at,outcome_json,goal,created_at,updated_at)
            VALUES('assignment','owner','agent',?,'parent','completed','now',?,'read','now','now')""",
                  (session, json.dumps({"delivery_verdict": verdict})))
        c.execute("""INSERT INTO agent_wait_contracts(contract_id,owner_user_id,origin_session_id,
            parent_run_id,condition,assignment_ids_json,status,wake_task_id,created_at,updated_at)
            VALUES('wait-1','owner',?,'parent','all_terminal','["assignment"]','fired',?,'now','now')""",
                  (session, tid))
    assert job.run_once() == {expected: 1}
    assert items(db)[0]["status"] == "aaben"


def test_invalid_proof_does_not_block_next_record(batch):
    db, add, _ = batch
    add()
    add(2, text="[wakeup:no-update]")
    with db.connect() as c:
        c.execute("UPDATE visible_runs SET verification_basis='bad' WHERE run_id='autonomous-1'")
    assert job.run_once() == {"report_unconfirmed": 1, "reviewed_now": 1}
    assert [r["status"] for r in items(db)] == ["aaben", "done"]
