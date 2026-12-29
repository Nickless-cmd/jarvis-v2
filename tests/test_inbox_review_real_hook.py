"""Use an actual isolated Git integration and scoped SQLite outbox."""

import hashlib
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from core.runtime import db_core
from core.runtime.db_agent_runtime import update_agent_run
from core.services import agent_council
from core.services import agent_result_inbox_adapter as agent
from core.tools import agent_contract_tools as tools
from tests import test_agent_integration as integration
from tests import test_agent_integration_policy as policy
from tests.inbox_admission_support import world  # noqa: F401
from tests.test_agent_integration import ig, sh  # noqa: F401
from tests.test_agent_integration_policy import pe  # noqa: F401
from tests.test_agent_result_inbox_view import _collect
from tests.test_inbox_attention import home  # noqa: F401


_CASES = (
    "landed", "aborted", "unknown", "late_ack", "missing_run", "missing_requirements",
    "wrong_builder_outcome", "builder_after_review", "unrelated",
)


@pytest.mark.parametrize(("committed", "case"), [
    *((committed, case) for case in _CASES for committed in (False, True)),
    (True, "changed_projection"), (True, "before_freeze"), (True, "late_builder"),
])
def test_inbox_review_real_hook(home, tmp_path, request, monkeypatch, case, committed):  # noqa: F811
    """Approval, both OIDs, real ref hook, supervisor tick and actual inbox collection."""
    for fixture in (integration, policy):
        monkeypatch.setattr(fixture, "O", "owner")
        monkeypatch.setattr(fixture, "S", home[0])
    x = request.getfixturevalue("pe")
    assert Path(db_core.DB_PATH).resolve().is_relative_to(tmp_path.resolve())
    env = {
        **integration.ENV,
        "HOME": os.environ["HOME"],
        "JARVIS_DB_PATH": str(db_core.DB_PATH),
        "GIT_CONFIG_NOSYSTEM": "1",
    }
    env.pop("JARVIS_ATTRIBUTED_REWRITE", None)
    root = Path(__file__).resolve().parents[1]
    hook = Path(x.repo_) / ".git/hooks/reference-transaction"
    script = root / "scripts/block_unattributed_ref_rewrite.py"
    hook.write_text(
        "#!/bin/sh\n" + f"updates={shlex.quote(str(tmp_path / 'refs'))}\n"
        'cat > "$updates" || exit 1\n'
        + shlex.join(
            ["env", f"HOME={env['HOME']}", f"JARVIS_DB_PATH={db_core.DB_PATH}", sys.executable, str(script)]
        )
        + ' "$@" < "$updates" || exit $?\n'
        'if [ "$1" = prepared ] && [ "$TEST_STOP_AFTER_GATE" = yes ] && '
        'grep -q " refs/heads/main$" "$updates"; then exit 1; fi\n'
        "exit 0\n"
    )
    hook.chmod(0o700)
    before = sh("git", "rev-parse", "refs/heads/main", cwd=x.repo_).strip()
    acc, wt = x.finished()
    built = x.c_.get_assignment(assignment_id=acc["assignment_id"], owner_user_id="owner")
    update_agent_run(acc["run_id"], status="completed", output_summary="Built", finished_at=built["terminal_at"])
    reviewer = x.reviewer("rev1", done=False)
    aid = reviewer["assignment_id"]
    if committed:
        sh("git", "add", "-A", cwd=wt["path"])
        sh("git", "commit", "-qm", "Synthetic delivery", cwd=wt["path"])
        transfer = agent_council.review_transfer(worktree=wt, requirements="test change")
        assert transfer["status"] == "ok", transfer
        frozen = transfer["diff_sha256"]
    else:
        frozen = x.I_._snapshot(x.I_._retained_worktree("owner", acc["assignment_id"]))["diff_sha256"]
    x.appr_.freeze_review_basis(
        reviewer_assignment_id=aid,
        builder_assignment_id=acc["assignment_id"],
        builder_run_id="" if case == "missing_run" else acc["run_id"],
        diff_sha256=frozen,
        requirements_sha256="" if case == "missing_requirements" else hashlib.sha256(b"test change").hexdigest(),
    )
    if committed and case not in {"missing_run", "missing_requirements"}:
        artifacts = agent_council._store_review_transfer(
            owner_user_id="owner", assignment_id=acc["assignment_id"], agent_id="a1",
            run_id=acc["run_id"], transfer=transfer,
        )
        assert artifacts
        projection = agent_council._build_source_projection(
            worktree=wt, source_sha=transfer["source_sha"], tree_sha=transfer["tree_sha"],
            assignment_id=acc["assignment_id"], gitdir=transfer["gitdir"],
        )
        assert projection["status"] == "ok", projection
        if case == "changed_projection":
            (Path(projection["path"]) / "ny.py").write_text("print('different')\n")
        child = Path(__file__).with_name("inbox_reviewer_probe.py")
        review_process = subprocess.run(
            [sys.executable, "-I", "-B", str(child), str(db_core.DB_PATH), aid, projection["path"], "test change"],
            cwd=tmp_path, text=True, capture_output=True, timeout=15,
            env={key: env[key] for key in ("HOME", "PATH", "GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM")},
        )
        assert review_process.returncode == 0, review_process.stderr
        result = json.loads(review_process.stdout)
        assert result["pid"] != os.getpid()
        print("PROBE", case, "independent=True", "verified=", result["verified"], flush=True)
        if case == "changed_projection":
            assert not result["verified"] and result["text"] == "DOM: changes_requested"
        else:
            assert result["verified"] and result["files"] == 2 and result["sha256"] == frozen
        text = result["text"]
    else:
        text = "DOM: approved"
    update_agent_run(
        reviewer["run_id"],
        status="completed",
        finished_at=db_core._now_iso(),
        output_summary=text,
        output_payload_json=json.dumps({"text": text}),
    )
    x.c_.commit_terminal_outcome(assignment_id=aid, status="completed")

    def visible():
        snapshot = _collect()
        assert snapshot.coverage["agent_results"].complete
        return [
            (r["occurrence_id"], r["kraever_handling"]) for r in snapshot.items if r.get("source_id") == aid
        ]

    [(message_id, blocks)] = visible()
    assert blocks
    if case != "late_ack":
        assert agent.acknowledge_agent_result(aid)["message_id"] == message_id
        assert visible() == [(message_id, False)]
    if case == "changed_projection":
        assert x.I_.run_pending() == []
        assert visible() == [(message_id, False)]
        assert sh("git", "rev-parse", "refs/heads/main", cwd=x.repo_).strip() == before
        return
    if case == "unrelated":
        extra = x.reviewer("other_review", done=True)
        other = agent.acknowledge_agent_result(extra["assignment_id"])
        assert other["status"] == "ok"
    args = {"_runtime_session_id": home[0], "_runtime_turn_id": "pr"}
    rev = tools._exec_review_agent_work(
        {
            **args,
            "builder_assignment_id": acc["assignment_id"],
            "reviewer_assignment_id": aid,
            "verdict": "approved",
        }
    )
    assert rev["status"] == "ok", rev
    out = tools._exec_integrate_agent_work(
        {
            **args,
            "assignment_id": acc["assignment_id"],
            "mandate_id": x.mandate()["mandate_id"],
            "test_argv": [sys.executable, "-c", "import pathlib; assert pathlib.Path('ny.py').exists()"],
        }
    )
    assert out["status"] == "approval_requested", out
    approval = out["approval"]
    result = out["policy"]
    assert result["status"] == "ok", result
    assert result["integration"]["status"] == "integrated", result
    sha = result["integration"]["commit"]
    approval_id = approval["approval_id"]

    def journal():
        with db_core.connect() as c:
            records = c.execute(
                "SELECT event,detail FROM agent_approval_audit WHERE approval_id=? ORDER BY audit_id",
                (approval_id,),
            ).fetchall()
            commits = c.execute(
                "SELECT integrate_commit, consumed_at FROM agent_integration_authorizations "
                "WHERE approval_id=?",
                (approval_id,),
            ).fetchall()
        return dict(records), dict(commits)

    events, commits = journal()
    assert len(commits) == 2 and sha in commits and not any(commits.values())
    assert events["integrated"] == sha
    assert "review_landed" not in events
    assert x.I_.run_pending() == []
    assert visible() == [(message_id, case == "late_ack")]
    if case == "aborted":
        env["TEST_STOP_AFTER_GATE"] = "yes"
    ff = subprocess.run(
        ["git", "merge", "--ff-only", result["integration"]["integrate_branch"]],
        cwd=x.repo_,
        env=env,
        text=True,
        capture_output=True,
        timeout=30,
    )
    assert (ff.returncode == 0) == (case != "aborted"), ff.stderr
    assert sh("git", "rev-parse", "refs/heads/main", cwd=x.repo_).strip() == (
        before if case == "aborted" else sha
    )
    events, commits = journal()
    assert len(commits) == 2 and all(commits.values()), ff.stderr
    assert "review_landed" not in events
    assert visible() == [(message_id, case == "late_ack")]
    if case == "unknown":
        with db_core.connect() as c:
            c.execute(
                "CREATE TRIGGER stop_receipt BEFORE INSERT ON agent_approval_audit "
                "WHEN NEW.event='review_landed' BEGIN SELECT RAISE(ABORT,'test fault'); END"
            )
    assert x.I_.run_pending() == []
    assert x.I_.run_pending() == []
    events, commits = journal()
    if case in ("aborted", "unknown"):
        assert "review_landed" not in events
        assert visible() == [(message_id, False)]
    else:
        assert events["review_landed"].startswith("review-landed-v1 " + sha + " ")
        if case == "late_ack":
            assert visible() == [(message_id, True)]
            assert agent.acknowledge_agent_result(aid)["message_id"] == message_id
        if case in {"missing_run", "missing_requirements"}:
            assert visible() == [(message_id, False)]
        else:
            assert visible() == []
        if case == "unrelated":
            extra_rows = [item for item in _collect().items if item.get("source_id") == extra["assignment_id"]]
            assert [(item["occurrence_id"], item["kraever_handling"]) for item in extra_rows] == [
                (other["message_id"], False)
            ]
        if case in {"before_freeze", "late_builder"}:
            with db_core.connect() as c:
                rid = reviewer["run_id"] if case == "before_freeze" else acc["run_id"]
                changed = "1999-01-01T00:00:00Z" if case == "before_freeze" else "2099-01-01T00:00:00Z"
                c.execute("UPDATE agent_runs SET finished_at=? WHERE run_id=?", (changed, rid))
            assert visible() == [(message_id, False)]
        if case in {"wrong_builder_outcome", "builder_after_review"}:
            with db_core.connect() as c:
                if case == "wrong_builder_outcome":
                    c.execute("UPDATE agent_assignments SET outcome_json=json_set("
                              "outcome_json,'$.last_run_id','different') WHERE assignment_id=?",
                              (acc["assignment_id"],))
                else:
                    c.execute("UPDATE agent_assignments SET terminal_at='2099-01-01T00:00:00Z' "
                              "WHERE assignment_id=?", (acc["assignment_id"],))
            assert visible() == [(message_id, False)]
    with db_core.connect() as c:
        row = c.execute(
            "SELECT delivery_status,resolved_at FROM agent_result_outbox WHERE message_id=?", (message_id,)
        ).fetchone()
        assert tuple(row) == ("acknowledged", "")
        state = c.execute(
            "SELECT status,decision FROM agent_worktrees WHERE worktree_id=?", (wt["worktree_id"],)
        ).fetchone()
        assert state["status"] == ("retained" if case == "aborted" else "decided")
