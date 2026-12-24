"""F4d: integration af en kodeagents arbejde - approval bundet til diffen, fletning uden at roere nogens working tree."""
from __future__ import annotations

import json
import os
import subprocess

import pytest

from core.services import agent_worktree_git as g

ENV = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
       "GIT_COMMITTER_EMAIL": "t@t", "GIT_CONFIG_GLOBAL": "/dev/null"}
O, S = "bjorn", "s1"


def sh(*a, cwd):
    return subprocess.run(a, cwd=cwd, env=ENV, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def ig(isolated_runtime, monkeypatch, tmp_path):
    import core.runtime.db_agent_approvals as appr
    import core.runtime.db_agent_contract as c
    import core.services.agent_contract_service as svc
    import core.services.agent_integration as I
    import core.services.agent_worktrees as W
    from core.runtime.db_agent_runtime import create_agent_registry_entry

    ws = tmp_path / "ws"
    repo = ws / "proj"
    repo.mkdir(parents=True)
    sh("git", "init", "-q", "-b", "main", cwd=repo)
    (repo / "a.txt").write_text("linje 1\nlinje 2\nlinje 3\n")
    (repo / "b.txt").write_text("b\n")
    sh("git", "add", "-A", cwd=repo)
    sh("git", "commit", "-q", "-m", "init", cwd=repo)
    monkeypatch.setenv("JARVIS_AGENT_WORKSPACE_ROOTS", str(ws))
    monkeypatch.setattr("core.identity.owner_resolver.owner_user_id", lambda: "platform-ejer")
    started = []
    monkeypatch.setattr(svc, "_run_in_background", lambda fn: started.append(fn))
    svc.set_capability(True, role="owner")

    class H:
        appr_, c_, svc_, I_, W_ = appr, c, svc, I, W
        repo_ = str(repo)

        def finished(self, name="a1", edit=True):
            """Et afsluttet kodeassignment med et bevaret worktree og agentens aendringer."""
            create_agent_registry_entry(agent_id=name, role="executor", goal="g")
            c.bind_agent_owner(agent_id=name, owner_user_id=O, owner_session_id=S)
            acc = c.accept_assignment(agent_id=name, owner_user_id=O, origin_session_id=S, goal="skriv",
                                      parent_agent_id="jarvis", parent_run_id="pr")
            wt = W.provision(owner_user_id=O, assignment_id=acc["assignment_id"], repo_path=str(repo))
            if edit:
                open(os.path.join(wt["path"], "a.txt"), "w").write("linje 1\nAGENTENS linje 2\nlinje 3\n")
                open(os.path.join(wt["path"], "ny.py"), "w").write("print('ny')\n")
            c.commit_terminal_outcome(assignment_id=acc["assignment_id"], status="completed")
            W.snapshot_for_assignment(assignment_id=acc["assignment_id"])
            return acc, W.get(worktree_id=wt["worktree_id"])

        def ask(self, acc):
            return I.request_integration(owner_user_id=O, origin_session_id=S, assignment_id=acc["assignment_id"])

        def human(self, r, decision="approve"):
            return svc.decide_approval(approval_id=r["approval_id"], decision=decision, actor_user_id=O,
                                       actor_kind="human", digest=r["args_digest"])

        def host(self):
            return {"head": sh("git", "rev-parse", "HEAD", cwd=repo).strip(),
                    "status": sh("git", "status", "--porcelain", cwd=repo),
                    "a": (repo / "a.txt").read_text(), "index": sh("git", "ls-files", "-s", cwd=repo),
                    "branches": sh("git", "branch", "--format=%(refname:short)", cwd=repo)}

        def messages(self):
            return [json.loads(m["payload_json"]) | {"type": m["result_type"]}
                    for m in c._conn().execute("SELECT * FROM agent_result_outbox WHERE result_type LIKE 'integration:%'")]

    return H()


def test_a_request_binds_the_exact_diff_and_only_jarvis_asked(ig):
    acc, wt = ig.finished()
    r = ig.ask(acc)
    args = json.loads(r["arguments_json"])
    assert (r["kind"], r["tool_name"], r["requested_by"], r["risk_class"], r["status"]) == (
        "integration", "integrate_worktree", "jarvis", "integration", "pending")
    assert (args["worktree_id"], args["branch"], args["base_commit"], args["files"]) == (
        wt["worktree_id"], wt["branch"], wt["base_commit"], 2)
    assert len(args["diff_sha256"]) == 64 and sorted(args["files_preview"]) == ["A ny.py", "M a.txt"]
    assert args["target_ref"] == "refs/heads/main"
    assert args["target_commit"] == ig.host()["head"]
    assert ig.ask(acc)["approval_id"] == r["approval_id"]                      # idempotent for samme diff


@pytest.mark.parametrize("private", [False, True])
def test_vnext_approval_binds_actual_delivery_branch(ig, private):
    # En eksisterende udviklingsgren har historik, som ikke maa medregnes i leverancen.
    sh("git", "checkout", "-b", "development", cwd=ig.repo_)
    open(os.path.join(ig.repo_, "unrelated.txt"), "w").write("tidligere arbejde\n")
    sh("git", "add", "-A", cwd=ig.repo_)
    sh("git", "commit", "-m", "udviklingsgren", cwd=ig.repo_)
    acc, wt = ig.finished()
    branch = wt["branch"] + "-vnext"

    def git(*args):
        options = ["--git-dir", wt["path"] + ".gitdir", "--work-tree", wt["path"]] if private else []
        return sh("git", *options, *args, cwd=wt["path"])

    git("checkout", "-b", branch)
    open(os.path.join(wt["path"], "ny.py"), "w").write("print('ny')\n")
    open(os.path.join(wt["path"], "a.txt"), "w").write("linje 1\nAGENTENS linje 2\nlinje 3\n")
    for name in ("one.txt", "two.txt", "three.txt"):
        open(os.path.join(wt["path"], name), "w").write("leverance\n")
    git("add", "-A")
    git("commit", "-m", "leverance")
    source = git("rev-parse", "HEAD").strip()
    with pytest.raises(ig.c_.ContractError, match="baseline"):
        ig.ask(acc)
    r = ig.I_.request_integration(owner_user_id=O, origin_session_id=S,
                                   assignment_id=acc["assignment_id"], target_ref="refs/heads/development")
    args = json.loads(r["arguments_json"])
    assert args["branch"] == branch
    assert args["source_sha"] == source
    assert args["base_commit"] == wt["base_commit"]
    assert args["files"] == 5
    assert sorted(args["files_preview"]) == ["A ny.py", "A one.txt", "A three.txt", "A two.txt", "M a.txt"]
    result = ig.human(r)["integration"]
    assert result["status"] == "integrated", result
    assert result["agent_branch"] == branch
    assert sh("git", "rev-parse", wt["branch"], cwd=ig.repo_).strip() == wt["base_commit"]
    assert sh("git", "rev-parse", branch, cwd=ig.repo_).strip() == result["agent_commit"]


def test_branch_changed_after_approval_is_rejected(ig):
    acc, wt = ig.finished()
    r = ig.ask(acc)
    sh("git", "checkout", "-b", wt["branch"] + "-vnext", cwd=wt["path"])
    result = ig.human(r)["integration"]
    assert result["error_code"] == "BRANCH_CHANGED"
    assert f"integrate/{acc['assignment_id']}" not in ig.host()["branches"]


def test_the_integration_target_can_be_pointed_at_another_branch(ig):
    """integration_target_ref i runtime.json styrer hvilken gren arbejdet flettes ovenpaa."""
    from core.runtime.config import SETTINGS_FILE

    sh("git", "branch", "kandidat", cwd=ig.repo_)
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps({"integration_target_ref": "refs/heads/kandidat"}), encoding="utf-8")
    acc, _ = ig.finished()
    args = json.loads(ig.ask(acc)["arguments_json"])
    assert args["target_ref"] == "refs/heads/kandidat"
    assert args["target_commit"] == sh("git", "rev-parse", "kandidat", cwd=ig.repo_).strip()


def test_changing_the_work_changes_the_digest_so_an_old_approval_cannot_cover_it(ig):
    acc, wt = ig.finished()
    first = ig.ask(acc)
    open(os.path.join(wt["path"], "ny.py"), "w").write("print('aendret efter anmodningen')\n")
    second = ig.ask(acc)
    assert second["approval_id"] != first["approval_id"] and second["args_digest"] != first["args_digest"]


@pytest.mark.parametrize("case", ["anden-ejer", "ikke-retained", "ingen-aendringer", "intet-worktree"])
def test_a_request_is_refused_for_the_wrong_state_or_owner(ig, case):
    acc, wt = ig.finished(edit=case != "ingen-aendringer")
    owner = "bjorn"
    if case == "anden-ejer":
        owner = "anden"
    elif case == "ikke-retained":
        ig.W_._set(wt["worktree_id"], status="active")
    elif case == "intet-worktree":
        acc = {"assignment_id": "asg-findes-ikke"}
    with pytest.raises(ig.c_.ContractError):
        ig.I_.request_integration(owner_user_id=owner, origin_session_id=S, assignment_id=acc["assignment_id"])
    assert ig.appr_.list_for_owner(owner_user_id=O) == []


def test_approval_merges_onto_a_new_branch_without_touching_anyones_working_tree(ig):
    acc, wt = ig.finished()
    # Bjoerns checkout er beskidt: en aendret fil + en staget fil. Intet af det maa roeres.
    (os.path.join(ig.repo_, "b.txt"))
    open(os.path.join(ig.repo_, "b.txt"), "w").write("b - Bjoerns uafsluttede aendring\n")
    open(os.path.join(ig.repo_, "staget.txt"), "w").write("staget\n")
    sh("git", "add", "staget.txt", cwd=ig.repo_)
    before = ig.host()
    r = ig.ask(acc)
    out = ig.human(r)
    assert out["status"] == "ok" and out["integration"]["status"] == "integrated"
    branch = out["integration"]["integrate_branch"]
    assert branch == f"integrate/{acc['assignment_id']}"
    after = ig.host()
    assert (after["head"], after["status"], after["a"], after["index"]) == (
        before["head"], before["status"], before["a"], before["index"])            # ALT paa vaerten er uroert
    assert after["branches"].split() == sorted(set(before["branches"].split()) | {branch})   # agent/<id> fandtes allerede
    assert sh("git", "show", f"{branch}:a.txt", cwd=ig.repo_) == "linje 1\nAGENTENS linje 2\nlinje 3\n"
    assert sh("git", "show", f"{branch}:ny.py", cwd=ig.repo_) == "print('ny')\n"
    parents = sh("git", "log", "-1", "--format=%P", branch, cwd=ig.repo_).split()
    assert parents[0] == before["head"] and len(parents) == 2
    assert sh("git", "rev-parse", wt["branch"], cwd=ig.repo_).strip() == parents[1]
    assert sh("git", "log", "-1", "--format=%P", wt["branch"], cwd=ig.repo_).strip() == wt["base_commit"]


def test_the_merge_keeps_changes_made_on_main_after_the_agent_started(ig):
    acc, wt = ig.finished()
    open(os.path.join(ig.repo_, "b.txt"), "w").write("b - aendret paa main bagefter\n")
    sh("git", "commit", "-qam", "main gik videre", cwd=ig.repo_)
    new_head = sh("git", "rev-parse", "HEAD", cwd=ig.repo_).strip()
    out = ig.human(ig.ask(acc))
    branch = out["integration"]["integrate_branch"]
    assert sh("git", "show", f"{branch}:b.txt", cwd=ig.repo_) == "b - aendret paa main bagefter\n"
    assert sh("git", "show", f"{branch}:a.txt", cwd=ig.repo_).count("AGENTENS") == 1
    assert sh("git", "log", "-1", "--format=%P", branch, cwd=ig.repo_).split()[0] == new_head


def _gate():
    import importlib.util
    import pathlib

    src = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "block_unattributed_ref_rewrite.py"
    spec = importlib.util.spec_from_file_location("_ref_gate", src)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _land(ig, branch):
    """Spoerg den AEGTE ref-gate om opdateringen af main, og fast-forward saa."""
    old = ig.host()["head"]
    new = sh("git", "rev-parse", branch, cwd=ig.repo_).strip()
    assert _gate().main(["prepared"], input_text=f"{old} {new} refs/heads/main\n") == 0
    sh("git", "merge", "-q", "--ff-only", branch, cwd=ig.repo_)
    assert ig.host()["head"] == new


def test_two_approvals_on_the_same_head_can_both_land(ig, monkeypatch):
    """Maalt 10/12-2026: den foerste integration flyttede main, og de oevrige godkendte doede i HEAD_MOVED."""
    first, _ = ig.finished(name="a1")
    second, second_wt = ig.finished(name="a2", edit=False)
    _write(os.path.join(second_wt["path"], "c.txt"), "c\n")
    r1, r2 = ig.ask(first), ig.ask(second)
    approved = json.loads(r2["arguments_json"])["target_commit"]
    assert json.loads(r1["arguments_json"])["target_commit"] == approved
    monkeypatch.chdir(ig.repo_)

    out1 = ig.human(r1)["integration"]
    assert out1["status"] == "integrated", out1
    _land(ig, out1["integrate_branch"])
    head = ig.host()["head"]
    assert head != approved

    out2 = ig.human(r2)["integration"]
    assert out2.get("error_code") != "HEAD_MOVED", out2
    assert out2["status"] == "integrated", out2
    assert sh("git", "log", "-1", "--format=%P", out2["integrate_branch"], cwd=ig.repo_).split()[0] == head
    _land(ig, out2["integrate_branch"])
    assert sh("git", "show", "main:c.txt", cwd=ig.repo_) == "c\n"
    assert sh("git", "show", "main:ny.py", cwd=ig.repo_) == "print('ny')\n"


def test_a_rewritten_target_after_the_request_is_still_head_moved(ig):
    """Den godkendte base er vaek fra main's historik: grundlaget for kortet findes ikke laengere."""
    acc, wt = ig.finished()
    request = ig.ask(acc)
    sh("git", "commit", "-q", "--amend", "-m", "historikken omskrevet", cwd=ig.repo_)

    out = ig.human(request)

    assert out["integration"]["status"] == "failed"
    assert out["integration"]["error_code"] == "HEAD_MOVED"
    assert f"integrate/{acc['assignment_id']}" not in ig.host()["branches"]
    assert ig.W_.get(worktree_id=wt["worktree_id"])["status"] == "retained"


def test_a_real_conflict_arising_after_the_request_creates_no_branch(ig):
    acc, _ = ig.finished()
    request = ig.ask(acc)
    _write(os.path.join(ig.repo_, "a.txt"), "linje 1\nMAINS linje 2\nlinje 3\n")
    sh("git", "commit", "-qam", "main aendrede samme linje", cwd=ig.repo_)

    out = ig.human(request)

    assert out["integration"]["error_code"] == "MERGE_CONFLICT" and out["integration"]["conflicts"] == ["a.txt"]
    assert f"integrate/{acc['assignment_id']}" not in ig.host()["branches"]


def test_a_removal_on_main_after_the_request_is_never_silently_reverted(ig):
    """Retry-vejen overskriver hele filen og maa derfor kun se den historik kortet blev bundet til."""
    acc, _ = ig.finished()
    _write(os.path.join(ig.repo_, "b.txt"), "main gik videre foer anmodningen\n")
    sh("git", "commit", "-qam", "main foer", cwd=ig.repo_)
    request = ig.ask(acc)
    _write(os.path.join(ig.repo_, "a.txt"), "linje 1\nlinje 3\n")      # kun en SLETNING, ingen nye linjer
    sh("git", "commit", "-qam", "main fjernede linjen", cwd=ig.repo_)

    out = ig.human(request)

    assert out["integration"]["error_code"] == "MERGE_CONFLICT", out["integration"]
    assert f"integrate/{acc['assignment_id']}" not in ig.host()["branches"]


def test_success_persists_the_exact_authorized_ref_update(ig):
    from core.services.integration_authorization import find_authorization

    acc, _ = ig.finished()
    request = ig.ask(acc)
    args = json.loads(request["arguments_json"])
    out = ig.human(request)
    merged = out["integration"]["commit"]

    authorization = find_authorization(
        repo=ig.repo_, target_ref="refs/heads/main", integrate_commit=merged
    )
    assert authorization is not None
    assert authorization["approval_id"] == request["approval_id"]
    assert authorization["diff_sha256"] == args["diff_sha256"]
    assert authorization["integrate_commit"] == merged


def test_the_approval_is_used_exactly_once_and_the_worktree_is_marked_integrated(ig):
    acc, wt = ig.finished()
    r = ig.ask(acc)
    ig.human(r)
    assert ig.appr_.get(approval_id=r["approval_id"])["status"] == "consumed"
    assert ig.I_.execute_approved(ig.appr_.get(approval_id=r["approval_id"])) == {"status": "not_consumed"}
    w = ig.W_.get(worktree_id=wt["worktree_id"])
    assert w["status"] == "retained" and w["decision"] == ""      # branch oprettet != main flyttet
    assert len(ig.messages()) == 1


def _refuse_main_updates(repo):
    """En ægte afvisning: reference-transaction-hook der nægter enhver opdatering af refs/heads/main."""
    hook = os.path.join(repo, ".git", "hooks", "reference-transaction")
    open(hook, "w").write('#!/bin/sh\n[ "$1" = prepared ] || exit 0\n'
                          'while read old new ref; do [ "$ref" = refs/heads/main ] && exit 1; done\nexit 0\n')
    os.chmod(hook, 0o755)


def test_accepted_ref_update_marks_integrated(ig):
    acc, wt = ig.finished()
    r = ig.ask(acc)
    out = ig.human(r)
    branch = out["integration"]["integrate_branch"]
    assert ig.I_.reconcile_integrated() == []                     # foer fast-forward: intet at stemple
    sh("git", "merge", "--ff-only", branch, cwd=ig.repo_)
    assert ig.I_.reconcile_integrated() == [wt["worktree_id"]]
    w = ig.W_.get(worktree_id=wt["worktree_id"])
    assert (w["status"], w["decision"]) == ("decided", "integrated")
    assert ig.I_.reconcile_integrated() == []                     # idempotent


def test_refused_ref_update_leaves_the_worktree_retained_and_requestable(ig):
    acc, wt = ig.finished()
    r = ig.ask(acc)
    out = ig.human(r)
    branch = out["integration"]["integrate_branch"]
    head = ig.host()["head"]
    _refuse_main_updates(ig.repo_)
    with pytest.raises(subprocess.CalledProcessError):
        sh("git", "merge", "--ff-only", branch, cwd=ig.repo_)
    assert ig.host()["head"] == head                              # main uroert: arbejdet er IKKE i main
    ig.svc_.supervise()
    ig.I_.reconcile_integrated()
    w = ig.W_.get(worktree_id=wt["worktree_id"])
    assert (w["status"], w["decision"]) == ("retained", "")       # ikke integrated; kan stadig besluttes
    assert ig.W_.decide(owner_user_id=O, worktree_id=wt["worktree_id"], decision="kept")["decision"] == "kept"


def test_jarvis_is_told_the_outcome_through_the_normal_inbox(ig):
    from core.services.agent_result_inbox import claim_for_model_step

    acc, _ = ig.finished()
    ig.c_.claim_pending_results(owner_user_id=O, origin_session_id=S)                    # det terminale resultat er set
    ig.human(ig.ask(acc))
    text = claim_for_model_step(owner_user_id=O, session_id=S)
    assert "status=integrated" in text and "integrate/" in text and "git merge --ff-only" in text


def test_if_the_work_changed_after_the_approval_nothing_is_integrated(ig):
    acc, wt = ig.finished()
    r = ig.ask(acc)
    open(os.path.join(wt["path"], "ny.py"), "w").write("print('SMUGLET IND EFTER GODKENDELSEN')\n")
    before = ig.host()
    out = ig.human(r)
    assert out["integration"]["status"] == "failed" and out["integration"]["error_code"] == "DIFF_CHANGED"
    assert ig.host() == before and ig.appr_.get(approval_id=r["approval_id"])["status"] == "consumed"
    assert [m["error_code"] for m in ig.messages()] == ["DIFF_CHANGED"]
    assert ig.W_.get(worktree_id=wt["worktree_id"])["status"] == "retained"             # intet afgjort
    again = ig.ask(acc)                                                                  # en ny anmodning er mulig
    assert again["approval_id"] != r["approval_id"]


def test_grenen_kan_vaere_flyttet_siden_anmodningen(ig):
    """Maalt 9/11-2026: en agent (eller en operatoer) der committer i worktree'et EFTER
    anmodningen flyttede grenen vaek fra den frosne base. ``set_ref`` er en compare-and-swap,
    saa integrationen fejlede med "is at X but expected Y" — og godkendelsen stod ``consumed``,
    saa der var intet at proeve igen, selv om indholdet var praecis det godkendte.
    """
    acc, wt = ig.finished()
    r = ig.ask(acc)
    sh("git", "add", "-A", cwd=wt["path"])
    sh("git", "commit", "-q", "-m", "agenten committer selv", cwd=wt["path"])
    assert sh("git", "rev-parse", wt["branch"], cwd=ig.repo_).strip() != wt["base_commit"]

    out = ig.human(r)
    assert out["status"] == "ok" and out["integration"]["status"] == "integrated"
    branch = out["integration"]["integrate_branch"]
    assert sh("git", "show", f"{branch}:a.txt", cwd=ig.repo_) == "linje 1\nAGENTENS linje 2\nlinje 3\n"
    assert sh("git", "show", f"{branch}:ny.py", cwd=ig.repo_) == "print('ny')\n"
    # arbejdet skrives fortsat som ÉT commit ovenpaa basen: agentens egen commit squashes vaek,
    # saa attributionen bliver i rangen og pre-push-vagten har intet at indvende
    assert sh("git", "log", "-1", "--format=%P", wt["branch"], cwd=ig.repo_).strip() == wt["base_commit"]


def test_a_conflict_creates_no_branch_and_reports_the_files(ig):
    acc, wt = ig.finished()
    open(os.path.join(ig.repo_, "a.txt"), "w").write("linje 1\nMAINS linje 2\nlinje 3\n")
    sh("git", "commit", "-qam", "main aendrede samme linje", cwd=ig.repo_)
    before = ig.host()
    out = ig.human(ig.ask(acc))
    assert out["integration"]["status"] == "conflict" and out["integration"]["error_code"] == "MERGE_CONFLICT"
    assert out["integration"]["conflicts"] == ["a.txt"]
    assert ig.host() == before and f"integrate/{acc['assignment_id']}" not in ig.host()["branches"]
    assert ig.W_.get(worktree_id=wt["worktree_id"])["status"] == "retained"


def test_an_existing_branch_is_never_overwritten(ig):
    acc, _ = ig.finished()
    sh("git", "branch", f"integrate/{acc['assignment_id']}", cwd=ig.repo_)
    old = sh("git", "rev-parse", f"integrate/{acc['assignment_id']}", cwd=ig.repo_).strip()
    out = ig.human(ig.ask(acc))
    assert out["integration"]["error_code"] == "BRANCH_EXISTS"
    assert sh("git", "rev-parse", f"integrate/{acc['assignment_id']}", cwd=ig.repo_).strip() == old


def test_a_denied_integration_changes_nothing(ig):
    acc, wt = ig.finished()
    before = ig.host()
    out = ig.human(ig.ask(acc), "deny")
    assert out["approval"]["status"] == "denied" and "integration" not in out
    assert ig.host() == before and ig.messages() == []
    assert ig.W_.get(worktree_id=wt["worktree_id"])["status"] == "retained"
    with pytest.raises(ig.c_.ContractError) as e:                                        # samme diff kan ikke anmodes igen
        ig.ask(acc)
    assert e.value.code == "POLICY_DENIED"


@pytest.mark.parametrize("kind", ["agent", "model", "jarvis"])
def test_jarvis_cannot_approve_his_own_integration_request(ig, kind):
    acc, _ = ig.finished()
    r = ig.ask(acc)
    before = ig.host()
    out = ig.svc_.decide_approval(approval_id=r["approval_id"], decision="approve", actor_user_id=O,
                                  actor_kind=kind, digest=r["args_digest"])
    assert (out["status"], out["code"]) == ("error", "POLICY_DENIED")
    assert ig.host() == before and ig.appr_.get(approval_id=r["approval_id"])["status"] == "pending"


def test_the_supervisor_finishes_an_integration_approved_just_before_a_restart(ig):
    acc, _ = ig.finished()
    r = ig.ask(acc)
    ig.appr_.decide(approval_id=r["approval_id"], decision="approve", actor_user_id=O, actor_kind="human",
                    digest=r["args_digest"])                         # besluttet, men execute_approved blev ikke kaldt
    assert f"integrate/{acc['assignment_id']}" not in ig.host()["branches"]
    ig.svc_.supervise()
    assert f"integrate/{acc['assignment_id']}" in ig.host()["branches"]
    ig.svc_.supervise()                                              # ikke to gange
    assert len(ig.messages()) == 1


def test_an_agent_that_rewrites_its_dot_git_file_cannot_steer_the_servers_commit(ig, tmp_path):
    acc, wt = ig.finished()
    other = tmp_path / "andet"
    other.mkdir()
    sh("git", "init", "-q", cwd=other)
    (other / "hemmelig.txt").write_text("HEMMELIGT")
    sh("git", "add", "-A", cwd=other)
    sh("git", "commit", "-q", "-m", "x", cwd=other)
    open(os.path.join(wt["path"], ".git"), "w").write(f"gitdir: {other}/.git\n")
    out = ig.human(ig.ask(acc))
    assert out["integration"]["status"] == "integrated"
    tree = sh("git", "ls-tree", "-r", "--name-only", out["integration"]["integrate_branch"], cwd=ig.repo_).split()
    assert "hemmelig.txt" not in tree and ".git" not in tree and "ny.py" in tree


def test_the_service_entry_needs_the_engine_and_returns_an_approval_request_view(ig):
    acc, _ = ig.finished()
    out = ig.svc_.request_integration(owner_user_id=O, origin_session_id=S, assignment_id=acc["assignment_id"])
    assert out["status"] == "approval_requested" and "kan ikke godkende" in out["note"]
    assert "arguments_json" not in out["approval"] and out["approval"]["tool_name"] == "integrate_worktree"
    ig.svc_.set_capability(False)
    off = ig.svc_.request_integration(owner_user_id=O, origin_session_id=S, assignment_id=acc["assignment_id"])
    assert (off["status"], off["code"]) == ("error", "POLICY_DENIED")


def test_the_tool_is_pinned_hidden_when_off_and_uses_the_authenticated_owner(ig):
    from core.identity import workspace_context as w
    from core.tools import agent_contract_tools as T

    acc, _ = ig.finished()
    tok = w.set_context(workspace_name="bjorn", user_id=O)
    try:
        out = T._exec_integrate_agent_work({"_runtime_session_id": S, "assignment_id": acc["assignment_id"],
                                            "owner_user_id": "anden", "_runtime_user_id": "anden"})
        assert out["status"] == "approval_requested"
        w.set_context(workspace_name="bjorn", user_id="")
        bad = T._exec_integrate_agent_work({"_runtime_session_id": S, "assignment_id": acc["assignment_id"]})
        assert (bad["status"], bad["code"]) == ("error", "INVALID_SCOPE")
    finally:
        w.reset_context(tok)
    assert "integrate_agent_work" in T.CONTRACT_TOOL_NAMES and "integrate_agent_work" in T._NEW_ONLY


def test_begge_commits_baerer_de_seks_attribution_trailere(ig):
    """Maalt 8/11-2026: en godkendt integration kunne strukturelt ikke pushes.

    Agent-committene blev skrevet med en raa besked, saa pre-push-vagten
    ``validate_commit_attribution.py`` afviste HELE rangen — arbejdet laaste sig
    paa en lokal gren. Testen laeser beskeden fra GIT, ikke fra funktionen: det
    er commit-objektet der skal baere trailerne, ikke returvaerdien.
    """
    from core.services.commit_attribution import MANAGED_TRAILERS, validate_commit_message

    acc, _ = ig.finished()
    out = ig.human(ig.ask(acc))
    assert out["status"] == "ok" and out["integration"]["status"] == "integrated"

    # Agent-committen er merge-committens ANDEN foraelder. Viewet udelader den,
    # saa den laeses fra grafen — det er praecis de to commits vagten ser.
    merge_sha = out["integration"]["commit"]
    agent_sha = sh("git", "rev-parse", f"{merge_sha}^2", cwd=ig.repo_).strip()
    for label, sha in (("agent", agent_sha), ("integrate", merge_sha)):
        message = sh("git", "log", "-1", "--format=%B", sha, cwd=ig.repo_)
        assert validate_commit_message(message) == (), f"{label}-commit {sha[:12]} mangler trailere"
        for trailer in MANAGED_TRAILERS:
            assert f"{trailer}: " in message, f"{label}-commit mangler {trailer}"
        assert "Actor: jarvis" in message and "Actor-Type: agent" in message


def _terminal(ig, approval_id):
    return [t for t in ig.appr_.audit_trail(approval_id=approval_id) if t["event"] in ("integrated", "failed")]


def test_a_completed_integration_leaves_an_integrated_terminal_post(ig):
    acc, _ = ig.finished()
    r = ig.ask(acc)
    out = ig.human(r)
    term = _terminal(ig, r["approval_id"])
    assert [t["event"] for t in term] == ["integrated"]
    assert term[0]["detail"] == out["integration"]["commit"]
    assert ig.appr_.consumed_without_terminal() == []


def test_a_refused_integration_leaves_a_failed_terminal_post_with_reason(ig):
    acc, _ = ig.finished()
    sh("git", "branch", f"integrate/{acc['assignment_id']}", cwd=ig.repo_)
    r = ig.ask(acc)
    ig.human(r)
    term = _terminal(ig, r["approval_id"])
    assert [t["event"] for t in term] == ["failed"]
    assert "BRANCH_EXISTS" in term[0]["detail"]
    assert ig.appr_.consumed_without_terminal() == []


def test_an_exception_during_execution_still_leaves_a_failed_post(ig, monkeypatch):
    acc, _ = ig.finished()
    r = ig.ask(acc)
    monkeypatch.setattr(ig.I_, "_merge", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    ig.human(r)
    term = _terminal(ig, r["approval_id"])
    assert [t["event"] for t in term] == ["failed"] and "boom" in term[0]["detail"]


def test_a_failing_result_message_cannot_hide_the_terminal_post(ig, monkeypatch):
    acc, _ = ig.finished()
    r = ig.ask(acc)
    monkeypatch.setattr(ig.I_, "_result_message", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("outbox")))
    ig.human(r)
    assert [t["event"] for t in _terminal(ig, r["approval_id"])] == ["integrated"]


def test_a_consumed_approval_without_terminal_is_detected_and_reconciled(ig):
    acc, _ = ig.finished()
    r = ig.ask(acc)
    ig.appr_.decide(approval_id=r["approval_id"], decision="approve", actor_user_id=O, actor_kind="human",
                    digest=r["args_digest"])
    assert ig.appr_.consume(approval_id=r["approval_id"], digest=r["args_digest"])   # forbrugt, processen doede
    assert [x["approval_id"] for x in ig.appr_.consumed_without_terminal()] == [r["approval_id"]]
    assert ig.I_.reconcile_unterminated() == []                                      # for ung: stadig i gang
    assert [x["approval_id"] for x in ig.appr_.consumed_without_terminal()] == [r["approval_id"]]
    assert ig.I_.reconcile_unterminated(min_age_s=0) == [r["approval_id"]]
    term = _terminal(ig, r["approval_id"])
    assert [t["event"] for t in term] == ["failed"] and "INTERRUPTED" in term[0]["detail"]
    assert ig.appr_.get(approval_id=r["approval_id"])["status"] == "consumed"        # autorisationen uroert


# --- genererede docs hoerer ikke i agent-diffen (maalt 3/12-2026) ---------------------------------------

_COVERAGE = "docs/reference/DOCSTRING_COVERAGE.md"


def _seed_generated(repo, content="11031/20020\n"):
    """Laeg en genereret reference-fil i basen, saa baade main og agenten kan aendre den."""
    _write(os.path.join(repo, _COVERAGE), content)
    sh("git", "add", "-A", cwd=repo)
    sh("git", "commit", "-qm", "genereret reference", cwd=repo)


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(text)


def test_generated_docs_on_both_sides_no_longer_conflict(ig):
    """Kernen i fejlen: begge sider aendrede DOCSTRING_COVERAGE.md, og hver integration doede i den."""
    _seed_generated(ig.repo_)
    acc, wt = ig.finished()                                        # worktree fra basen MED filen
    _write(os.path.join(wt["path"], _COVERAGE), "11032/20021\n")   # agenten regenererede den
    _write(os.path.join(ig.repo_, _COVERAGE), "11040/20030\n")     # main regenererede den senere
    sh("git", "commit", "-qam", "main regenererede docs", cwd=ig.repo_)
    out = ig.human(ig.ask(acc))
    assert out["integration"]["status"] == "integrated", out["integration"]
    branch = out["integration"]["integrate_branch"]
    # main's generering vinder: den er nyest, og agentens kopi var fra basen
    assert sh("git", "show", f"{branch}:{_COVERAGE}", cwd=ig.repo_) == "11040/20030\n"
    # og agentens RIGTIGE arbejde er med
    assert sh("git", "show", f"{branch}:a.txt", cwd=ig.repo_) == "linje 1\nAGENTENS linje 2\nlinje 3\n"
    assert sh("git", "show", f"{branch}:ny.py", cwd=ig.repo_) == "print('ny')\n"


def test_a_generated_file_the_agent_created_never_enters_the_commit(ig):
    """En genereret fil agenten selv oprettede hoerer ikke i agent-committen — den er ikke i basen."""
    acc, wt = ig.finished()
    _write(os.path.join(wt["path"], "docs/reference/api/ny.md"), "# ny\n")
    out = ig.human(ig.ask(acc))
    assert out["integration"]["status"] == "integrated", out["integration"]
    branch = out["integration"]["integrate_branch"]
    tracked = sh("git", "ls-tree", "-r", "--name-only", branch, cwd=ig.repo_).split()
    assert "docs/reference/api/ny.md" not in tracked
    assert sh("git", "show", f"{branch}:ny.py", cwd=ig.repo_) == "print('ny')\n"


def test_a_handwritten_doc_is_still_the_agents_to_change(ig):
    """Kun de deterministiske outputs udelades. Haandskrevne docs skal stadig kunne aendres."""
    acc, wt = ig.finished()
    _write(os.path.join(wt["path"], "docs/reference/HANDBOG.md"), "# haandskrevet\n")
    out = ig.human(ig.ask(acc))
    assert out["integration"]["status"] == "integrated", out["integration"]
    branch = out["integration"]["integrate_branch"]
    assert sh("git", "show", f"{branch}:docs/reference/HANDBOG.md", cwd=ig.repo_) == "# haandskrevet\n"


def test_generated_docs_do_not_conflict_on_the_commit_range_path(ig):
    """Commit-range-vejen (_merge_verified) skal ekskludere genererede docs ligesom _merge.

    Maalt 24/12-2026: radar-fix a11ca7754 blev godkendt i review, men integrationen stoppede
    med MERGE_CONFLICT i DOCSTRING_COVERAGE.md og docs/reference/api/README.md, fordi
    _merge_verified byggede agent-committen direkte fra leverancens trae uden exclude_paths.
    """
    _seed_generated(ig.repo_)
    acc, wt = ig.finished()
    _write(os.path.join(wt["path"], _COVERAGE), "11032/20021\n")   # agenten regenererede den
    sh("git", "add", "-A", cwd=wt["path"])
    sh("git", "commit", "-qm", "agentens leverance", cwd=wt["path"])
    _write(os.path.join(ig.repo_, _COVERAGE), "11040/20030\n")     # main regenererede den senere
    sh("git", "commit", "-qam", "main regenererede docs", cwd=ig.repo_)
    r = ig.ask(acc)
    assert json.loads(r["arguments_json"])["evidence"] == "commit-range"
    out = ig.human(r)
    assert out["integration"]["status"] == "integrated", out["integration"]
    branch = out["integration"]["integrate_branch"]
    # target's generering vinder, og agentens rigtige arbejde er med
    assert sh("git", "show", f"{branch}:{_COVERAGE}", cwd=ig.repo_) == "11040/20030\n"
    assert sh("git", "show", f"{branch}:ny.py", cwd=ig.repo_) == "print('ny')\n"
    assert sh("git", "show", f"{branch}:a.txt", cwd=ig.repo_) == "linje 1\nAGENTENS linje 2\nlinje 3\n"


def test_the_generated_list_has_parity_with_the_commit_hygiene_gate():
    """Listen maa ikke drive fra den gate der allerede undtager de samme artefakter."""
    import importlib.util
    import pathlib

    import core.services.agent_integration as I

    src = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "enforce_commit_hygiene.py"
    spec = importlib.util.spec_from_file_location("_hygiene_parity", src)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert set(I.GENERATED_DOC_FILES) == set(mod._GENERATED_DOC_FILES)
    assert tuple(I.GENERATED_DOC_PREFIXES) == tuple(mod._GENERATED_DOC_PREFIXES)
    for path in mod._GENERATED_DOC_FILES:
        assert I._is_generated_doc(path)
    assert I._is_generated_doc("docs/reference/api/foo.md")
    assert not I._is_generated_doc("docs/reference/HANDBOG.md")
    assert not I._is_generated_doc("core/services/agent_integration.py")



def test_a_rewritten_file_on_main_integrates_when_the_agent_worked_on_top_of_main(ig):
    """Main omskrev samme omraade siden basen; agentens arbejdstilstand er main + agentens tilfoejelse.

    Base-baseret fletning ser to sider aendre de samme linjer -> konflikt (maalt 3/12-2026). Skal nu
    integreres, uden at miste main's omskrivning eller agentens tilfoejelse.
    """
    base = "".join(f"def _declared_{i}():\n    return {i}\n\n" for i in range(9))
    _write(os.path.join(ig.repo_, "ops.py"), base)
    sh("git", "add", "-A", cwd=ig.repo_)
    sh("git", "commit", "-qm", "ops base", cwd=ig.repo_)
    acc, wt = ig.finished(edit=False)                               # worktree fra basen
    main_version = "def domain_a():\n    return 'a'\n\ndef domain_b():\n    return 'b'\n"
    _write(os.path.join(ig.repo_, "ops.py"), main_version)         # main omskrev hele omraadet
    sh("git", "commit", "-qam", "main omskrev ops", cwd=ig.repo_)
    new_head = sh("git", "rev-parse", "HEAD", cwd=ig.repo_).strip()
    # agentens slutresultat = main's version + agentens egen tilfoejelse
    _write(os.path.join(wt["path"], "ops.py"), main_version + "\ndef read_ops():\n    return 'r'\n")
    out = ig.human(ig.ask(acc))
    assert out["integration"]["status"] == "integrated", out["integration"]
    branch = out["integration"]["integrate_branch"]
    assert sh("git", "show", f"{branch}:ops.py", cwd=ig.repo_) == main_version + "\ndef read_ops():\n    return 'r'\n"
    assert sh("git", "log", "-1", "--format=%P", branch, cwd=ig.repo_).split()[0] == new_head
    # gate-posten for agent-committen er bundet til dens faktiske foerste foraelder (target)
    agent_commit = sh("git", "rev-parse", wt["branch"], cwd=ig.repo_).strip()
    assert sh("git", "log", "-1", "--format=%P", agent_commit, cwd=ig.repo_).strip() == new_head
