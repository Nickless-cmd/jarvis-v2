import pytest

from core.services import inbox_decisions
from core.services.inbox_agent_results_view import read_agent_results
from tests.inbox_admission_support import world  # noqa: F401
from tests.test_inbox_attention import home  # noqa: F401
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


@pytest.mark.parametrize(("role", "pending"), [
    ("researcher", False), ("reviewer", True), ("builder", True),
])
def test_ack_without_worktree_requires_independent_review_proof(home, role, pending):
    aid, mid = _make_assignment("owner", home[0], terminal_status="completed")
    with db_core.connect() as c:
        c.execute(
            "UPDATE agent_registry SET role=? WHERE agent_id="
            "(SELECT agent_id FROM agent_assignments WHERE assignment_id=?)", (role, aid),
        )
    scope = inbox_binding.capture_authenticated_scope()
    assert agent.acknowledge_agent_result(aid)["status"] == "ok"
    snapshot = agent.pending_agent_results(scope, with_followups=True)
    assert snapshot["status"] == "ok" and not snapshot["items"]
    expected = [(aid, mid)] if pending else []
    assert [(r["assignment_id"], r["message_id"]) for r in snapshot["followups"]] == expected


@pytest.mark.parametrize("outcome", ["completed", "failed", "cancelled", "declined", "timed_out"])
@pytest.mark.parametrize("tree_status", ["decided", "removed"])
@pytest.mark.parametrize("decision", ["kept", "discarded", "integrated"])
def test_followup_requires_independent_source_evidence(home, outcome, tree_status, decision):
    aid, message = _make_assignment("owner", home[0], terminal_status=outcome)
    scope = inbox_binding.capture_authenticated_scope()
    assert agent.acknowledge_agent_result(aid)["status"] == "ok"
    with db_core.connect() as c:
        c.execute("""INSERT INTO agent_worktrees(worktree_id,assignment_id,status,decision,
            decided_at,owner_user_id,agent_id,repo_path,base_commit,branch,path,created_at,updated_at)
            SELECT 'tree', assignment_id, ?, ?,terminal_at,owner_user_id,agent_id,
                   'repo','base','branch','worktree',created_at,updated_at FROM agent_assignments
            WHERE assignment_id=?""", (tree_status, decision, aid))
    result = read_agent_results(scope)
    assert result.coverage.complete
    after = result.authorized
    settled = (outcome == "completed" and decision == "integrated") or (
        outcome != "completed" and decision == "discarded")
    if settled:
        assert not after
    else:
        [(row, auth)] = after
        assert (row["id"], auth.occurrence_id) == (aid, message)
        assert not auth.active and not row["bloker"] and not row["kraever_handling"]


@pytest.mark.parametrize("acked", [False, True])
@pytest.mark.parametrize("action", ["done", "drop"])
def test_projected_result_has_no_unverified_settlement_path(home, acked, action):
    aid, message = _make_assignment("owner", home[0], terminal_status="completed")
    scope = inbox_binding.capture_authenticated_scope()
    if acked:
        assert agent.acknowledge_agent_result(aid)["status"] == "ok"
    if action == "done":
        answer = inbox_decisions.done("owner", aid, bevis="laest og vurderet")
    else:
        answer = inbox_decisions.drop("owner", aid, reason="ikke relevant")
    assert answer["status"] == "denied" and answer["error"] == "decision denied"
    with db_core.connect() as c:
        resolved = c.execute(
            "SELECT resolved_at FROM agent_result_outbox WHERE message_id=?", (message,)
        ).fetchone()
    assert resolved and not resolved[0]
    [(row, auth)] = read_agent_results(scope).authorized
    assert (row["id"], auth.occurrence_id) == (aid, message)
    assert auth.active == (not acked)


def test_legacy_marker_alone_is_not_source_evidence(home):
    aid, message = _make_assignment("owner", home[0], terminal_status="completed")
    scope = inbox_binding.capture_authenticated_scope()
    assert agent.acknowledge_agent_result(aid)["status"] == "ok"
    with db_core.connect() as c:
        c.execute("UPDATE agent_result_outbox SET resolved_at=updated_at WHERE message_id=?", (message,))
    [(row, auth)] = read_agent_results(scope).authorized
    assert (row["id"], auth.occurrence_id) == (aid, message)
    assert not auth.active and not row["bloker"] and not row["kraever_handling"]
    with db_core.connect() as c:
        assert c.execute(
            "SELECT resolved_at FROM agent_result_outbox WHERE message_id=?", (message,)
        ).fetchone()[0]


def test_failed_assignment_is_settled_by_discarded_worktree(home):
    aid, _ = _make_assignment("owner", home[0], terminal_status="failed")
    scope = inbox_binding.capture_authenticated_scope()
    assert agent.acknowledge_agent_result(aid)["status"] == "ok"
    with db_core.connect() as c:
        c.execute("""INSERT INTO agent_worktrees(worktree_id,assignment_id,status,decision,
            decided_at,owner_user_id,agent_id,repo_path,base_commit,branch,path,created_at,updated_at)
            SELECT 'tree', assignment_id, 'decided', 'discarded', terminal_at, owner_user_id, agent_id,
                   'repo','base','branch','worktree',created_at,updated_at FROM agent_assignments
            WHERE assignment_id=?""", (aid,))
    assert not agent.pending_agent_results(scope, with_followups=True)["followups"]


@pytest.mark.parametrize(("role", "outcome", "pending"), [
    ("testdæknings-dommer", "completed", False),
    ("release-verifikator", "completed", False),
    ("executor", "failed", False),
    ("executor", "completed", True),
])
def test_advisory_role_and_unfinished_executor_without_worktree_are_settled(
        home, role, outcome, pending):
    aid, mid = _make_assignment("owner", home[0], terminal_status=outcome)
    with db_core.connect() as c:
        c.execute(
            "UPDATE agent_registry SET role=? WHERE agent_id="
            "(SELECT agent_id FROM agent_assignments WHERE assignment_id=?)", (role, aid),
        )
    scope = inbox_binding.capture_authenticated_scope()
    assert agent.acknowledge_agent_result(aid)["status"] == "ok"
    snapshot = agent.pending_agent_results(scope, with_followups=True)
    assert snapshot["status"] == "ok" and not snapshot["items"]
    expected = [(aid, mid)] if pending else []
    assert [(r["assignment_id"], r["message_id"]) for r in snapshot["followups"]] == expected


def test_ghost_released_worktree_can_receive_the_owners_decision(home):
    from core.services import agent_worktrees as wtm

    aid, _ = _make_assignment("owner", home[0], terminal_status="completed")
    scope = inbox_binding.capture_authenticated_scope()
    assert agent.acknowledge_agent_result(aid)["status"] == "ok"
    with db_core.connect() as c:
        c.execute("""INSERT INTO agent_worktrees(worktree_id,assignment_id,status,decision,
            owner_user_id,agent_id,repo_path,base_commit,branch,path,created_at,updated_at)
            SELECT 'tree', assignment_id, 'removed', '', owner_user_id, agent_id,
                   'repo','base','branch','worktree',created_at,updated_at FROM agent_assignments
            WHERE assignment_id=?""", (aid,))
    assert agent.pending_agent_results(scope, with_followups=True)["followups"]
    decided = wtm.decide(owner_user_id="owner", worktree_id="tree", decision="integrated")
    assert decided["decision"] == "integrated"
    assert not agent.pending_agent_results(scope, with_followups=True)["followups"]
