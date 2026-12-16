"""P0: autoritativ baseline og verificerbar agent-leverance (13 regressionsscenarier)."""
from __future__ import annotations

import json
import os

import pytest

from core.services import agent_baseline as bl
from core.services.agent_cli_backend import CliBackendError, _guarded_worktree
from tests.test_agent_integration import O, S, ig, sh  # noqa: F401  (fixture reuse)


@pytest.fixture
def p0(ig):  # noqa: F811
    from core.runtime.db_agent_runtime import create_agent_registry_entry
    from core.services import agent_delivery_gate as gate

    class H:
        c, W, integ, svc, repo, gate_ = ig.c_, ig.W_, ig.I_, ig.svc_, ig.repo_, gate
        base = ig

        def head(self, ref="HEAD"):
            return sh("git", "rev-parse", ref, cwd=self.repo).strip()

        def side_branch(self, name="codex/vnext"):
            """En gren forskellig fra main, uden at flytte hovedrepoets HEAD."""
            sh("git", "checkout", "-q", "-b", name, cwd=self.repo)
            open(os.path.join(self.repo, "side.txt"), "w").write("side\n")
            sh("git", "add", "-A", cwd=self.repo)
            sh("git", "commit", "-q", "-m", "side", cwd=self.repo)
            sha = self.head()
            sh("git", "checkout", "-q", "main", cwd=self.repo)
            return name, sha

        def task(self, name="a1", owner=O):
            create_agent_registry_entry(agent_id=name, role="executor", goal="g")
            self.c.bind_agent_owner(agent_id=name, owner_user_id=owner, owner_session_id=S)
            return self.c.accept_assignment(agent_id=name, owner_user_id=owner, origin_session_id=S,
                                            goal="skriv", parent_agent_id="jarvis", parent_run_id="pr")

        def prov(self, acc=None, **kw):
            acc = acc or self.task()
            wt = self.W.provision(owner_user_id=O, assignment_id=acc["assignment_id"],
                                  repo_path=self.repo, **kw)
            return acc, wt

        def finish(self, acc, reply="faerdig", verdict="solved", provider=""):
            """Terminal settlement gennem den FAELLES vej."""
            from core.runtime.db_agent_runtime import create_agent_message

            aid = acc["assignment_id"]
            a = self.c._conn().execute("SELECT agent_id FROM agent_assignments WHERE assignment_id=?",
                                       (aid,)).fetchone()
            run = self.c._conn().execute("SELECT run_id FROM agent_runs WHERE assignment_id=?",
                                         (aid,)).fetchone()["run_id"]
            payload = {"delivery_verdict": verdict} if verdict else {}
            if provider:
                payload["execution_mode"] = "task-cli-backend"
            conn = self.c._conn()
            conn.execute(
                "UPDATE agent_runs SET status='completed', provider=?, output_payload_json=? WHERE run_id=?",
                (provider, json.dumps(payload), run))
            conn.commit()
            create_agent_message(message_id=f"m-{aid}", thread_id="t", run_id=run, agent_id=a["agent_id"],
                                 direction="agent->jarvis", role="assistant", kind="result", content=reply)
            self.c.settle_agent_status(agent_id=a["agent_id"], registry_status="completed")

        def assignment(self, acc):
            return dict(self.c._conn().execute("SELECT * FROM agent_assignments WHERE assignment_id=?",
                                               (acc["assignment_id"],)).fetchone())

        def wt(self, w):
            return self.W.get(worktree_id=w["worktree_id"])

        def ask(self, acc):
            return self.integ.request_integration(owner_user_id=O, origin_session_id=S,
                                              assignment_id=acc["assignment_id"])

    return H()


def write(wt, name, text="x\n"):
    open(os.path.join(wt["path"], name), "w").write(text)


def commit(wt, name="c.txt"):
    write(wt, name)
    sh("git", "add", "-A", cwd=wt["path"])
    sh("git", "commit", "-q", "-m", name, cwd=wt["path"])
    return sh("git", "rev-parse", "HEAD", cwd=wt["path"]).strip()


# 1
def test_explicit_branch_other_than_main_is_the_baseline(p0):
    name, sha = p0.side_branch()
    out = p0.svc.dispatch_agent(owner_user_id=O, origin_session_id=S, goal="skriv", parent_run_id="pr",
                                writes=True, workspace=p0.repo, base_commit=name)
    assert out["status"] == "accepted", out
    assert out["worktree"]["base_commit"] == sha != p0.head()
    row = p0.assignment(out)
    assert (row["base_commit"], row["base_ref"], row["base_repo"], row["base_branch"]) == (
        sha, name, os.path.realpath(p0.repo), f"agent/{out['assignment_id']}")


# 2
def test_branch_moving_after_resolution_does_not_move_the_baseline(p0, monkeypatch):
    from core.services import agent_contract_service as svc

    name, sha = p0.side_branch()
    resolve = svc._resolve_worktree_base

    def resolve_then_move(*a, **k):
        out = resolve(*a, **k)
        sh("git", "branch", "-f", name, "main", cwd=p0.repo)
        return out

    monkeypatch.setattr(svc, "_resolve_worktree_base", resolve_then_move)
    out = p0.svc.dispatch_agent(owner_user_id=O, origin_session_id=S, goal="skriv", parent_run_id="pr",
                                writes=True, workspace=p0.repo, base_commit=name)
    assert out["worktree"]["base_commit"] == sha and p0.head(name) != sha


# 3
@pytest.mark.parametrize("ref", ["findes-ikke", "--upload-pack=x", "agent/asg-en-andens"])
def test_invalid_or_unauthorised_base_ref_is_refused_without_fallback(p0, ref):
    sh("git", "branch", "agent/asg-en-andens", cwd=p0.repo)
    out = p0.svc.dispatch_agent(owner_user_id=O, origin_session_id=S, goal="skriv", parent_run_id="pr",
                                writes=True, workspace=p0.repo, base_commit=ref)
    assert out["status"] == "error", out
    assert p0.c._conn().execute("SELECT COUNT(*) FROM agent_worktrees").fetchone()[0] == 0


# 4
def test_a_retry_reuses_the_agreed_sha_and_refuses_another(p0, monkeypatch):
    name, sha = p0.side_branch()
    out = p0.svc.dispatch_agent(owner_user_id=O, origin_session_id=S, goal="skriv", parent_run_id="pr",
                                writes=True, workspace=p0.repo, base_commit=name)
    assert p0.W.base_for_agent(owner_user_id=O, agent_id=out["agent_id"]) == sha
    assert not p0.c.set_base_commit(assignment_id=out["assignment_id"], base_commit=p0.head("main"))
    acc = p0.task("a9")
    assert p0.c.set_base_commit(assignment_id=acc["assignment_id"], base_commit=sha)
    with pytest.raises(p0.c.ContractError, match="aftalt"):
        p0.W.reserve(owner_user_id=O, assignment_id=acc["assignment_id"], repo_path=p0.repo, base_ref="main")
    _, wt = p0.prov(acc)                                     # uden ref: den aftalte, ikke HEAD
    assert wt["base_commit"] == sha


# 5
@pytest.mark.parametrize("how", ["switch", "reset"])
def test_a_cli_that_moves_head_is_detected_and_not_completed(p0, how):
    name, _ = p0.side_branch()
    base_arg = {} if how == "switch" else {"base_ref": name}
    acc, wt = p0.prov(**base_arg)
    assert bl.head_problem(wt) == ""
    if how == "switch":
        sh("git", "checkout", "-q", name, cwd=wt["path"])
    else:
        sh("git", "reset", "-q", "--hard", "main", cwd=wt["path"])
    assert bl.head_problem(wt)
    with pytest.raises(CliBackendError, match="baseline"):          # foer CLI'en spawnes
        _guarded_worktree(p0.assignment(acc))
    write(wt, "w.txt")
    p0.finish(acc, provider="codex-cli")
    row = p0.assignment(acc)
    assert row["status"] == "failed" and "AGENT_BASELINE_VIOLATION" in json.dumps(row)
    kinds = [e["kind"] for e in bl.classify_reflog(wt)]
    assert kinds[0] == bl.NORMAL_INIT and bl.HEAD_CHANGE in kinds


def test_reflog_tells_initialisation_from_index_and_worktree_reset(p0):
    _, wt = p0.prov()
    assert {e["kind"] for e in bl.classify_reflog(wt)} == {bl.NORMAL_INIT}
    write(wt, "w.txt")
    sh("git", "add", "-A", cwd=wt["path"])
    sh("git", "reset", "-q", "HEAD", cwd=wt["path"])
    assert bl.classify_reflog(wt, bl.measure_state(wt))[-1]["kind"] == bl.INDEX_RESET
    os.unlink(os.path.join(wt["path"], "w.txt"))
    sh("git", "reset", "-q", "--hard", "HEAD", cwd=wt["path"])
    assert bl.classify_reflog(wt, bl.measure_state(wt))[-1]["kind"] == bl.WORKTREE_RESET


def test_native_mutation_is_refused_once_head_has_left_the_branch(p0):
    from core.tools.agent_worktree_tools import _worktree_for

    acc, wt = p0.prov()
    agent_id = p0.assignment(acc)["agent_id"]
    assert _worktree_for({"_runtime_agent_id": agent_id})[1] is None
    sh("git", "checkout", "-q", "--detach", cwd=wt["path"])
    assert _worktree_for({"_runtime_agent_id": agent_id})[1]["code"] == "BASELINE_VIOLATION"


def test_task_base_ref_reaches_dispatch_and_only_for_writers(p0, monkeypatch):
    from core.services import agent_task_facade as f

    monkeypatch.setattr(f, "_session_scope", lambda o, s: ("repo", p0.repo))
    args = dict(owner_user_id=O, origin_session_id=S, parent_run_id="pr", parent_agent_id="jarvis",
                description="d", prompt="ret a.txt", model="", run_in_background=True)
    assert f.derive(subagent_type="executor", base_ref="codex/x", **args)["base_commit"] == "codex/x"
    assert "base_commit" not in f.derive(subagent_type="executor", **args)
    with pytest.raises(ValueError, match="base_ref"):
        f.derive(subagent_type="researcher", base_ref="codex/x", **args)
