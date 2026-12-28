"""Use an actual isolated Git integration and scoped SQLite outbox."""
import json

import pytest

from core.runtime import db_core
from core.runtime.db_agent_runtime import update_agent_run
from core.services import agent_result_inbox_adapter as agent, integration_authorization
from tests.test_agent_result_inbox_view import _collect
from tests.test_agent_integration import ig, sh  # noqa: F401
from tests.test_agent_integration_policy import pe, decide  # noqa: F401
from tests.inbox_admission_support import world  # noqa: F401
from tests.test_inbox_attention import home  # noqa: F401
from tests import test_agent_integration as integration
from tests import test_agent_integration_policy as policy


@pytest.mark.parametrize("sql", (
        "UPDATE agent_runs SET finished_at='' WHERE agent_id='a1'",
        "UPDATE agent_runs SET finished_at='' WHERE agent_id='rev1'",
        "UPDATE agent_runs SET finished_at='2099-01-01T00:00:00Z' WHERE agent_id='rev1'",
        "UPDATE agent_runs SET finished_at='2001-01-01T00:00:00' WHERE agent_id='a1'",
        "UPDATE agent_runs SET finished_at='2001-01-01T00:00:00Z' WHERE agent_id='a1'",
        "UPDATE agent_runs SET output_payload_json='{}', output_summary='Forandret' || char(10) || 'DOM: approved'",
        "UPDATE agent_result_outbox SET payload_json=payload_json || ' '",
        "UPDATE agent_approvals SET decision_note=replace(decision_note,'source=','former=')",
        "UPDATE agent_integration_reviews SET verdict='rejected'",
        "UPDATE agent_integration_reviews SET review_id='other'",
        "UPDATE agent_review_basis SET diff_sha256='different'",
        "UPDATE agent_worktrees SET decision='discarded'",
        "UPDATE agent_worktrees SET decided_at='2050-01-01'",
        "UPDATE agent_approvals SET origin_session_id='other'",
        "UPDATE agent_approvals SET owner_user_id='other'",
        "UPDATE agent_approvals SET arguments_json='{}'",
        "UPDATE agent_approvals SET decided_by='manual'",
        "UPDATE agent_result_outbox SET last_run_id='other'",
        "UPDATE agent_result_outbox SET payload_json='{}'",
        "UPDATE agent_feed_refs SET acknowledged_at=''",
        "UPDATE agent_runs SET output_payload_json='{}', output_summary='DOM: rejected'",
        "UPDATE agent_approval_audit SET detail='' WHERE event='integrated'",
        "INSERT INTO agent_approval_audit (approval_id,event,actor,detail,at) "
        "SELECT approval_id,event,actor,detail,at FROM agent_approval_audit WHERE event='approved'",
        "DELETE FROM agent_approval_audit WHERE event='consumed'",
        "UPDATE agent_integration_authorizations SET consumed_at=NULL",
))
def test_review(home, request, monkeypatch, sql):  # noqa: F811
    for fixture in (integration, policy):
        monkeypatch.setattr(fixture, "O", "owner")
        monkeypatch.setattr(fixture, "S", home[0])
    x = request.getfixturevalue("pe")
    acc, wt = x.finished()
    r = x.ask(acc)
    reviewer = x.reviewer("rev1", done=False)
    aid = reviewer["assignment_id"]
    built = x.c_.get_assignment(assignment_id=acc["assignment_id"], owner_user_id="owner")
    update_agent_run(acc["run_id"], status="completed", output_summary="Built", finished_at=built["terminal_at"])
    frozen = x.I_._snapshot(x.I_._retained_worktree("owner", acc["assignment_id"]))["diff_sha256"]
    x.appr_.freeze_review_basis(reviewer_assignment_id=aid, builder_assignment_id=acc["assignment_id"],
                                builder_run_id=acc["run_id"], diff_sha256=frozen, requirements_sha256="b" * 64)
    text = "DOM: approved"
    update_agent_run(reviewer["run_id"], status="completed", output_summary=text, finished_at=db_core._now_iso(),
                     output_payload_json=json.dumps({"text": text}))
    x.c_.commit_terminal_outcome(assignment_id=aid, status="completed")
    ack = agent.acknowledge_agent_result(aid)
    assert ack["status"] == "ok"
    auth = agent.resolve_authority(aid, ack["message_id"])
    assert auth and not auth.active

    def visible():
        snapshot = _collect()
        assert snapshot.coverage["agent_results"].complete
        return [r["occurrence_id"] for r in snapshot.items if r.get("source_id") == aid]

    assert visible() == [ack["message_id"]]
    rev = policy.pol.record_review(owner_user_id="owner", builder_assignment_id=acc["assignment_id"],
                                   reviewer_assignment_id=aid, verdict="approved")
    assert rev["status"] == "ok"
    out = decide(x, r)
    assert out["integration"]["status"] == "integrated"
    assert visible() == [ack["message_id"]]
    sha = out["integration"]["commit"]
    assert integration_authorization.consume_authorization(
        repo=x.repo_, target_ref="refs/heads/main", integrate_commit=sha)
    assert visible() == [ack["message_id"]]
    sh("git", "merge", "--ff-only", sha, cwd=x.repo_)
    assert x.I_.reconcile_integrated() == [wt["worktree_id"]]
    assert visible() == []
    assert visible() == []
    assert agent.acknowledge_agent_result(aid)["replayed"]
    with db_core.connect() as c:
        c.execute("UPDATE agent_result_outbox SET message_id='other-message' WHERE message_id=?",
                  (ack["message_id"],))
    assert visible() == ["other-message"]
    with db_core.connect() as c:
        c.execute("UPDATE agent_result_outbox SET message_id=? WHERE message_id='other-message'",
                  (ack["message_id"],))
    assert visible() == []
    with db_core.connect() as c:
        assert c.execute(sql).rowcount
        if "former=" in sql:
            # Even a matching journal with no pin must leave old results open.
            c.execute("UPDATE agent_approval_audit SET detail=replace(detail,'source=','former=') WHERE event='approved'")
    assert visible() == [ack["message_id"]], sql
    # Projection must never write an outbox decision.
    with db_core.connect() as c:
        outbox = c.execute("SELECT delivery_status,resolved_at FROM agent_result_outbox "
                           "WHERE message_id=?", (ack["message_id"],)).fetchone()
        assert tuple(outbox) == ("acknowledged", "")
