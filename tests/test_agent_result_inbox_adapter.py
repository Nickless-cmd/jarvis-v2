from tests.inbox_admission_support import world
from tests.test_inbox_attention import home
from tests.test_m4_agent_result_inbox_ack import _make_assignment
from core.services import agent_result_inbox_adapter as agent, inbox_binding
from core.runtime import db_core


def test_acknowledged_is_separate_from_integrated(home):
    aid, _ = _make_assignment("owner", home[0], terminal_status="completed")
    scope = inbox_binding.capture_authenticated_scope()
    assert agent.acknowledge_agent_result(aid)["status"] == "ok"
    snapshot = agent.pending_agent_results(scope, with_followups=True)
    assert not snapshot["items"] and snapshot["followups"][0]["assignment_id"] == aid
    with db_core.connect() as c:
        c.execute("""INSERT INTO agent_worktrees(worktree_id,assignment_id,status,decision,
            decided_at,owner_user_id,agent_id,repo_path,base_commit,branch,path,created_at,updated_at)
            SELECT 'tree', assignment_id, 'decided', 'kept',terminal_at,owner_user_id,agent_id,
                   'repo','base','branch','worktree',created_at,updated_at FROM agent_assignments""")
    assert agent.pending_agent_results(scope, with_followups=True)["followups"]
    with db_core.connect() as c:
        c.execute("UPDATE agent_worktrees SET decision='integrated',decided_at='unverifiable'")
    assert agent.pending_agent_results(scope, with_followups=True)["followups"]
    with db_core.connect() as c:
        c.execute("UPDATE agent_worktrees SET decided_at=(SELECT terminal_at FROM agent_assignments)")
    assert not agent.pending_agent_results(scope, with_followups=True)["followups"]


def test_discarded_worktree_decision_settles_followup(home):
    aid, _ = _make_assignment("owner", home[0], terminal_status="completed")
    scope = inbox_binding.capture_authenticated_scope()
    assert agent.acknowledge_agent_result(aid)["status"] == "ok"
    with db_core.connect() as c:
        c.execute("""INSERT INTO agent_worktrees(worktree_id,assignment_id,status,decision,
            decided_at,owner_user_id,agent_id,repo_path,base_commit,branch,path,created_at,updated_at)
            SELECT 'tree-d', assignment_id, 'decided', 'discarded',terminal_at,owner_user_id,agent_id,
                   'repo','base','branch','worktree',created_at,updated_at FROM agent_assignments""")
    assert not agent.pending_agent_results(scope, with_followups=True)["followups"]


def test_inbox_done_marks_projected_agent_result_handled(home):
    from core.services import inbox_decisions
    aid, _ = _make_assignment("owner", home[0], terminal_status="completed")
    scope = inbox_binding.capture_authenticated_scope()
    assert agent.acknowledge_agent_result(aid)["status"] == "ok"
    assert agent.pending_agent_results(scope, with_followups=True)["followups"]
    result = inbox_decisions.done("owner", aid, bevis="laest og vurderet")
    assert result["status"] == "ok", result
    assert not agent.pending_agent_results(scope, with_followups=True)["followups"]
    with db_core.connect() as c:
        row = c.execute(
            "SELECT resolved_at FROM agent_result_outbox WHERE assignment_id=?", (aid,)
        ).fetchone()
    assert row and str(row[0] or "").strip()
