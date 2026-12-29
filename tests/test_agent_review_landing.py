"""Small interleaving tests in an entirely synthetic SQLite database and private Git repository."""

import json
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


@pytest.mark.parametrize(
    "event",
    [
        "later_rejection_during_tests",
        "later_approval_before_reconcile",
        "head_replaced_during_reconcile",
        "head_descendant",
        "split_ack_replaced",
        "split_ack_descendant",
        "split_ack_receipt_lost",
        "late_receipt_lost",
        "late_receipt_wrong",
        "late_git_unavailable",
        "head_replaced_before_reconcile",
        "head_replaced_after_reconcile",
    ],
)
def test_agent_review_interleavings(home, request, monkeypatch, tmp_path, event):  # noqa: F811
    for fixture in (integration, policy):
        monkeypatch.setattr(fixture, "O", "owner")
        monkeypatch.setattr(fixture, "S", home[0])
    x = request.getfixturevalue("pe")
    assert Path(db_core.DB_PATH).resolve().is_relative_to(tmp_path.resolve())
    assert Path(x.repo_).resolve().is_relative_to(tmp_path.resolve())
    base = sh("git", "rev-parse", "HEAD", cwd=x.repo_).strip()
    acc, wt = x.finished()
    req = x.ask(acc)
    built = x.c_.get_assignment(
        assignment_id=acc["assignment_id"], owner_user_id="owner"
    )
    update_agent_run(
        acc["run_id"],
        status="completed",
        output_summary="Built",
        finished_at=built["terminal_at"],
    )
    frozen = x.I_._snapshot(x.I_._retained_worktree("owner", acc["assignment_id"]))[
        "diff_sha256"
    ]

    def review(name, verdict):
        reviewer = x.reviewer(name, done=False)
        aid = reviewer["assignment_id"]
        x.appr_.freeze_review_basis(
            reviewer_assignment_id=aid,
            builder_assignment_id=acc["assignment_id"],
            builder_run_id=acc["run_id"],
            diff_sha256=frozen,
            requirements_sha256="b" * 64,
        )
        text = f"DOM: {verdict}"
        update_agent_run(
            reviewer["run_id"],
            status="completed",
            output_summary=text,
            finished_at=db_core._now_iso(),
            output_payload_json=json.dumps({"text": text}),
        )
        x.c_.commit_terminal_outcome(assignment_id=aid, status="completed")
        recorded = policy.pol.record_review(
            owner_user_id="owner",
            builder_assignment_id=acc["assignment_id"],
            reviewer_assignment_id=aid,
            verdict=verdict,
        )
        assert recorded["status"] == "ok"
        return aid

    def visible():
        snapshot = _collect()
        assert snapshot.coverage["agent_results"].complete
        return {r["source_id"]: r["kraever_handling"] for r in snapshot.items}

    first = review("rev1", "approved")
    assert visible()[first]
    if event == "later_rejection_during_tests":
        original = policy.pol._run_tests
        second = []

        def run(*args, **kwargs):
            result = original(*args, **kwargs)
            assert result[0]
            second.append(review("rev2", "rejected"))
            assert not policy.pol._review_ok(acc["assignment_id"], frozen)[0]
            return result

        monkeypatch.setattr(policy.pol, "_run_tests", run)
    out = decide(x, req)
    if event == "later_rejection_during_tests":
        assert len(second) == 1
        assert visible()[first] and visible()[second[0]]
        print(
            event,
            "last_verdict=rejected",
            "decision=",
            out["status"],
            "integration=",
            out.get("integration", {}).get("status"),
            flush=True,
        )
        assert out["status"] == "refused"
        return
    assert out["integration"]["status"] == "integrated"
    sha = out["integration"]["commit"]
    assert integration_authorization.consume_authorization(
        repo=x.repo_, target_ref="refs/heads/main", integrate_commit=sha
    )
    sh("git", "merge", "--ff-only", sha, cwd=x.repo_)
    if event == "later_approval_before_reconcile":
        second = review("rev2", "approved")

    def change_target():
        # Keep the full integrated history reachable, with main on a divergent line.
        sh("git", "branch", "-m", "preserved-main", cwd=x.repo_)
        sh("git", "switch", "-c", "main", base, cwd=x.repo_)
        assert not x.I_.g.is_ancestor(x.repo_, sha, "refs/heads/main")

    if event == "head_replaced_before_reconcile":
        change_target()
    if event == "head_replaced_during_reconcile":
        original_decide = x.I_.wtm.decide

        def decide_during_move(**kwargs):
            change_target()
            return original_decide(**kwargs)

        monkeypatch.setattr(x.I_.wtm, "decide", decide_during_move)
    if event.startswith("split_ack_"):
        from core.runtime import db_agent_feed as feed
        assert feed.acknowledge(owner_user_id="owner", ref_kind="agent", ref_id=first)
        assert visible()[first]
    x.I_.reconcile_integrated()
    if event in {"head_descendant", "split_ack_descendant"}:
        sh("git", "commit", "--allow-empty", "-qm", "Subsequent change", cwd=x.repo_)
    if event in {"head_replaced_after_reconcile", "split_ack_replaced"}:
        change_target()
    assert visible()[first]
    with monkeypatch.context() as patch:
        if event == "late_git_unavailable":
            def missing(*args, **kwargs):
                raise OSError("test only")
            patch.setattr(x.I_.g, "is_ancestor", missing)
        assert agent.acknowledge_agent_result(first)["status"] == "ok"
    if event in {"late_receipt_lost", "late_receipt_wrong", "split_ack_receipt_lost"}:
        assert first not in visible()
        with db_core.connect() as c:
            sql = ("DELETE FROM agent_approval_audit" if event.endswith("receipt_lost") else
                   "UPDATE agent_approval_audit SET detail='different'")
            assert c.execute(sql + " WHERE event='review_confirmed'").rowcount == 1
            c.commit()
    if event.startswith("late_") or event == "split_ack_receipt_lost":
        assert visible()[first] is False
        return
    seen = visible()
    ancestor = x.I_.g.is_ancestor(x.repo_, sha, "refs/heads/main")
    with db_core.connect() as c:
        ack = c.execute(
            "SELECT delivery_status,resolved_at FROM agent_result_outbox WHERE assignment_id=? AND result_type='agent_result'",
            (first,),
        ).fetchone()
        assert tuple(ack) == ("acknowledged", "")
        receipts = c.execute(
            "SELECT count(*) FROM agent_approval_audit WHERE event='review_landed'"
        ).fetchone()[0]
    print(
        event,
        "receipts=",
        receipts,
        "integration_still_in_main=",
        ancestor,
        "first_visible=",
        first in seen,
        flush=True,
    )
    if event == "later_approval_before_reconcile":
        assert not seen[first] and seen[second]
        assert agent.acknowledge_agent_result(second)["status"] == "ok"
        assert not visible()[second]
    elif ancestor:
        assert first not in seen
    else:
        assert first in seen
