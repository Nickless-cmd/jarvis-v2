"""Use an actual isolated Git integration and scoped SQLite outbox."""
import json
import sys
from pathlib import Path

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


@pytest.mark.parametrize("case", (
    "manual", "audit_time", "missing_request", "duplicate_other_actor",
    "conflicting_terminal", "short_prefix", "later_negative", "malformed_commit",
    "restore", "long_unicode", "old_without_pin", "failure", "counts", "boundary", "builder_run", "missing_grant", "historical_counts",
    "only_parent", "missing_receipt", "altered_receipt", "altered_actor", "receipt_time",
    "duplicate_receipt", "other_oid", "read_path", "change_then_restore",
))
def test_proof_boundaries(home, request, monkeypatch, case):  # noqa: F811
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
    tail = "🌿" * 120 if case == "long_unicode" else "green"
    out = decide(x, r, tests=[sys.executable, "-c", f"print({tail!r})"])
    assert out["integration"]["status"] == "integrated"
    assert visible() == [ack["message_id"]]
    sha = out["integration"]["commit"]
    assert integration_authorization.consume_authorization(
        repo=x.repo_, target_ref="refs/heads/main", integrate_commit=sha)
    assert visible() == [ack["message_id"]]
    if case == "manual":
        # The prepared hook has consumed an authorization. The ref has not moved.
        assert not x.I_.g.is_ancestor(x.repo_, sha, "refs/heads/main")
        x.I_.wtm.decide(owner_user_id="owner", worktree_id=wt["worktree_id"], decision="integrated")
        assert not x.I_.g.is_ancestor(x.repo_, sha, "refs/heads/main")
        assert visible() == [ack["message_id"]]
        return
    if case == "only_parent":
        parent = sh("git", "rev-parse", sha + "^2", cwd=x.repo_).strip()
        sh("git", "merge", "--ff-only", parent, cwd=x.repo_)
        assert x.I_.reconcile_integrated() == [wt["worktree_id"]]
        assert not x.I_.g.is_ancestor(x.repo_, sha, "refs/heads/main")
        assert visible() == [ack["message_id"]]
        return
    sh("git", "merge", "--ff-only", sha, cwd=x.repo_)
    assert x.I_.reconcile_integrated() == [wt["worktree_id"]]
    assert x.I_.reconcile_integrated() == []
    approval = r["approval_id"]
    with db_core.connect() as c:
        receipt = c.execute("SELECT actor,detail FROM agent_approval_audit WHERE approval_id=? "
                            "AND event='review_landed'", (approval,)).fetchall()
        assert len(receipt) == 1 and receipt[0]["actor"] == "runtime:reconcile"
        assert receipt[0]["detail"].startswith(f"review-landed-v1 {sha} ")
    if case == "read_path":
        from core.services.agent_result_review_proof import _ROWS

        def no_git(*args, **kwargs):
            pytest.fail("inbox called Git")

        monkeypatch.setattr(x.I_.g, "is_ancestor", no_git)
        monkeypatch.setattr(x.I_.g, "resolve_commit", no_git)
        with agent._read_conn() as db:
            plan = db.execute("EXPLAIN QUERY PLAN " + _ROWS, (home[0], "owner")).fetchall()
            assert any("idx_approval_audit_by_approval" in row[3] for row in plan)
        assert visible() == []
        assert visible() == []
        return
    assert visible() == []
    with db_core.connect() as c:
        audit = c.execute("SELECT actor,detail,at FROM agent_approval_audit "
                          "WHERE approval_id=? AND event='approved'", (approval,)).fetchone()
        note = c.execute("SELECT decision_note FROM agent_approvals WHERE approval_id=?",
                         (approval,)).fetchone()[0]
        assert audit["detail"] == note and len(note) <= 300
        if case == "long_unicode":
            assert len(note) == 300 and len(note.encode()) > 300
            assert f"tests[exit=0 {tail}] repo=" in note, (len(note), note.count("🌿"))
            assert note.endswith(" repo=" + x.repo_[:15])
            assert len(note[note.index("source="):note.index("tests[")]) == 72
            return
        if case == "boundary":
            # The common journal writer truncates characters, not UTF-8 bytes.
            for length in (299, 300, 301):
                raw = "🌿" * length
                x.appr_._audit(c, approval, "test_length", "test", raw)
                saved = c.execute("SELECT detail FROM agent_approval_audit WHERE event='test_length' "
                                  "ORDER BY audit_id DESC LIMIT 1").fetchone()[0]
                assert saved == raw[:300]
            return
        if case in ("counts", "historical_counts"):
            if case == "historical_counts":
                # A word in test output must never count as a source pin.
                old = note.split("source=")[0] + "tests[exit=0 source=fake] repo=" + x.repo_
                c.execute("UPDATE agent_approvals SET decision_note=?", (old,))
                c.execute("UPDATE agent_approval_audit SET detail=? WHERE event='approved'", (old,))
            c.execute("INSERT INTO agent_integration_reviews "
                      "SELECT 'rev-aaaaaaaaaaaaaa',builder_assignment_id,reviewer_assignment_id,"
                      "diff_sha256,'approved','',created_at FROM agent_integration_reviews")
            query = Path(__file__).with_name("fixtures").joinpath("side23_review_counts.sql").read_text()
            pairs = [[aid, ack["message_id"]], [aid, ack["message_id"]], [aid, "wrong-id"]]
            args = dict(pairs_json=json.dumps(pairs), owner_id="owner", session_id=home[0])
            c.execute("PRAGMA query_only=ON")
            before = c.total_changes
            assert tuple(c.execute(query, args).fetchone()) == (2, 1, 1, 1, 1, int(case == "counts"))
            for column in ("owner_id", "session_id"):
                assert tuple(c.execute(query, {**args, column: "other"}).fetchone()) == (2, 0, 0, 0, 0, 0)
            assert tuple(c.execute(query, {**args, "pairs_json": "[]"}).fetchone()) == (0,) * 6
            assert c.total_changes == before
            return
        if case == "missing_receipt":
            c.execute("DELETE FROM agent_approval_audit WHERE event='review_landed'")
        elif case == "altered_receipt":
            c.execute("UPDATE agent_approval_audit SET detail=detail || 'x' WHERE event='review_landed'")
        elif case == "altered_actor":
            c.execute("UPDATE agent_approval_audit SET actor='manual' WHERE event='review_landed'")
        elif case == "receipt_time":
            c.execute("UPDATE agent_approval_audit SET at='2000-01-01T00:00:00Z' WHERE event='review_landed'")
        elif case == "duplicate_receipt":
            c.execute("INSERT INTO agent_approval_audit (approval_id,event,actor,detail,at) "
                      "SELECT approval_id,event,actor,detail,at FROM agent_approval_audit "
                      "WHERE event='review_landed'")
        elif case == "other_oid":
            other = "a" * 40
            c.execute("UPDATE agent_integration_authorizations SET integrate_commit=? "
                      "WHERE integrate_commit=?", (other, sha))
            c.execute("UPDATE agent_approval_audit SET detail=? WHERE event='integrated'", (other,))
        elif case == "change_then_restore":
            for value in ("kept", "integrated"):
                x.I_.wtm.redecide(owner_user_id="owner", worktree_id=wt["worktree_id"], decision=value)
        elif case == "builder_run":
            c.execute("UPDATE agent_review_basis SET builder_run_id='unrelated-run'")
        elif case == "missing_grant":
            c.execute("DELETE FROM agent_integration_authorizations WHERE integrate_commit=?", (sha,))
        elif case == "audit_time":
            c.execute("UPDATE agent_approval_audit SET at='2000-01-01T00:00:00+00:00' WHERE event='consumed'")
        elif case == "missing_request":
            c.execute("DELETE FROM agent_approval_audit WHERE event='requested'")
        elif case in ("duplicate_other_actor", "conflicting_terminal"):
            k = "approved" if case == "duplicate_other_actor" else "integrated"
            c.execute("INSERT INTO agent_approval_audit (approval_id,event,actor,detail,at) "
                      "SELECT approval_id,event,'other','conflicting',at FROM agent_approval_audit "
                      "WHERE event=?", (k,))
        elif case in ("short_prefix", "old_without_pin"):
            changed = note.split("exit=0 ")[0] + "exit=0 " if case == "short_prefix" else (
                note.split("source=")[0] + "tests[exit=0 green] repo=" + x.repo_)
            c.execute("UPDATE agent_approvals SET decision_note=?", (changed,))
            c.execute("UPDATE agent_approval_audit SET detail=? WHERE event='approved'", (changed,))
            if case == "old_without_pin":
                c.execute("DELETE FROM agent_approval_audit WHERE event='review_source'")
        elif case == "later_negative":
            c.execute("INSERT INTO agent_integration_reviews "
                      "SELECT 'rev-aaaaaaaaaaaaaa',builder_assignment_id,reviewer_assignment_id,"
                      "diff_sha256,'rejected','',created_at FROM agent_integration_reviews")
        elif case == "malformed_commit":
            c.execute("UPDATE agent_integration_authorizations SET integrate_commit='bad' "
                      "WHERE integrate_commit=?", (sha,))
            c.execute("UPDATE agent_approval_audit SET detail='bad' WHERE event='integrated'")
        elif case == "restore":
            c.execute("UPDATE agent_approval_audit SET detail='other' WHERE event='approved'")
        elif case == "failure":
            c.execute("UPDATE agent_approval_audit SET event='failed' WHERE event='integrated'")
    assert visible() == [ack["message_id"]], case
    assert visible() == [ack["message_id"]], case
    with db_core.connect() as c:
        outbox = c.execute("SELECT delivery_status,resolved_at FROM agent_result_outbox "
                           "WHERE message_id=?", (ack["message_id"],)).fetchone()
        assert tuple(outbox) == ("acknowledged", "")
        if case == "restore":
            c.execute("UPDATE agent_approval_audit SET detail=? WHERE event='approved'", (note,))
    if case == "restore":
        assert visible() == []
