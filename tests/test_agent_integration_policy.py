"""side-4818f75209 point 3: Jarvis approves NORMAL integration under a verified owner mandate.

Isolated git fixture (reuses the F4d `ig` fixture). Each refusal asserts that the
approval stays pending, the host repo is untouched and nothing was integrated.
"""
from __future__ import annotations

import json
import os
import sys

import pytest

from core.services import agent_integration_policy as pol
from core.services import session_mandate as sm
from core.runtime.db_agent_runtime import create_agent_registry_entry
from tests.test_agent_integration import ig, sh, O, S  # noqa: F401  (fixture reuse)

GREEN = [sys.executable, "-c", "import sys; sys.exit(0)"]
RED = [sys.executable, "-c", "import sys; sys.exit(1)"]


@pytest.fixture()
def pe(ig, tmp_path, monkeypatch):  # noqa: F811
    from core.runtime import state_store
    (tmp_path / "state").mkdir(exist_ok=True)
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path / "state")
    ig.mandate = lambda covers=None, ttl=3600: sm.grant(
        "int", scope="time", ttl_seconds=ttl, owner_role="owner", owner_principal="bjorn",
        covers=covers if covers is not None else [pol.capability(ig.repo_)])

    def reviewer(name="rev1", done=True, verdict="approved"):
        create_agent_registry_entry(agent_id=name, role="reviewer", goal="g")
        ig.c_.bind_agent_owner(agent_id=name, owner_user_id=O, owner_session_id=S)
        acc = ig.c_.accept_assignment(agent_id=name, owner_user_id=O, origin_session_id=S, goal="review",
                                      parent_agent_id="jarvis", parent_run_id="pr")
        if done:
            # Krav 38 (14/12-2026): reviewerens afsluttende leverance baerer dommen
            # paa sin egen linje — record_review laeser den og afviser mismatch.
            from core.runtime.db_agent_runtime import update_agent_run
            text = f"Gennemgang faerdig.\nDOM: {verdict}"
            update_agent_run(acc["run_id"], status="completed", output_summary=text,
                             output_payload_json=json.dumps({"text": text}))
            ig.c_.commit_terminal_outcome(assignment_id=acc["assignment_id"], status="completed")
        return acc
    ig.reviewer = reviewer

    def review(builder, verdict="approved", name="rev1"):
        r = reviewer(name, verdict=verdict)
        wt = ig.I_._retained_worktree(O, builder["assignment_id"])
        ig.appr_.freeze_review_basis(
            reviewer_assignment_id=r["assignment_id"], builder_assignment_id=builder["assignment_id"],
            builder_run_id="", diff_sha256=ig.I_._snapshot(wt)["diff_sha256"])
        return pol.record_review(owner_user_id=O, builder_assignment_id=builder["assignment_id"],
                                 reviewer_assignment_id=r["assignment_id"], verdict=verdict)
    ig.review = review
    return ig


def status(pe, r):
    return pe.appr_.get(approval_id=r["approval_id"])["status"]


def decide(pe, r, mandate=None, tests=GREEN):
    m = mandate or pe.mandate()
    return pol.decide_integration(approval_id=r["approval_id"], mandate_id=m["mandate_id"], test_argv=tests)


def test_normal_reviewed_tested_integration_lands_without_owner_click(pe):
    acc, wt = pe.finished()
    r = pe.ask(acc)
    assert pe.review(acc)["status"] == "ok"
    before = pe.host()
    out = decide(pe, r)
    assert out["status"] == "ok" and out["integration"]["status"] == "integrated", out
    row = pe.appr_.get(approval_id=r["approval_id"])
    assert row["decided_by"].startswith("policy:standing-integration:man_") and row["decided_by"] != O
    assert "review=rev-" in row["decision_note"] and "tests[exit=0" in row["decision_note"]
    after = pe.host()
    assert after["head"] == before["head"] and after["status"] == before["status"]   # main/working tree untouched
    assert "integrate/" in after["branches"]


def test_missing_review_is_refused(pe):
    acc, _ = pe.finished(); r = pe.ask(acc)
    out = decide(pe, r)
    assert out["code"] == "REVIEW_MISSING_OR_NEGATIVE" and status(pe, r) == "pending"


# --- Krav 38 (14/12-2026): den registrerede dom skal matche reviewerens afsluttende leverance ---

def _freeze_basis(pe, acc, r):
    d1 = pe.I_._snapshot(pe.I_._retained_worktree(O, acc["assignment_id"]))["diff_sha256"]
    pe.appr_.freeze_review_basis(reviewer_assignment_id=r["assignment_id"],
                                 builder_assignment_id=acc["assignment_id"], diff_sha256=d1)
    return d1


def test_the_registered_verdict_must_match_the_reviewers_final_delivery(pe):
    """Krav 38: dommen er reviewerens leverance, ikke kalderens påstand."""
    acc, _ = pe.finished()
    r = pe.reviewer("rev1", verdict="rejected")
    _freeze_basis(pe, acc, r)
    out = pol.record_review(owner_user_id=O, builder_assignment_id=acc["assignment_id"],
                            reviewer_assignment_id=r["assignment_id"], verdict="approved")
    assert out["code"] == "REVIEW_VERDICT_MISMATCH"
    n = pe.appr_._conn().execute(
        "SELECT COUNT(*) FROM agent_integration_reviews WHERE reviewer_assignment_id=?",
        (r["assignment_id"],)).fetchone()[0]
    assert n == 0, "en afvist dom maa ikke efterlade en raekke i agent_integration_reviews"
    ok = pol.record_review(owner_user_id=O, builder_assignment_id=acc["assignment_id"],
                           reviewer_assignment_id=r["assignment_id"], verdict="rejected")
    assert ok["status"] == "ok" and ok["verdict"] == "rejected"


def test_an_ambiguous_delivery_with_two_verdicts_is_refused(pe):
    """Krav 38: to forskellige domme i samme leverance er tvetydige — ingen sidste-linje-vinder."""
    acc, _ = pe.finished()
    r = pe.reviewer("rev1", done=False)
    from core.runtime.db_agent_runtime import update_agent_run
    text = "Foerste vurdering.\nDOM: approved\nEfter ny gennemgang.\nDOM: rejected"
    update_agent_run(r["run_id"], status="completed", output_summary=text,
                     output_payload_json=json.dumps({"text": text}))
    pe.c_.commit_terminal_outcome(assignment_id=r["assignment_id"], status="completed")
    _freeze_basis(pe, acc, r)
    out = pol.record_review(owner_user_id=O, builder_assignment_id=acc["assignment_id"],
                            reviewer_assignment_id=r["assignment_id"], verdict="approved")
    assert out["code"] == "REVIEW_VERDICT_MISMATCH"


def test_a_non_completed_run_cannot_deliver_a_verdict(pe):
    """Krav 38: dommen skal komme fra et afsluttet (completed) run, ikke et koeet eller fejlet."""
    acc, _ = pe.finished()
    r = pe.reviewer("rev1", done=False)
    from core.runtime.db_agent_runtime import update_agent_run
    text = "Gennemgang faerdig.\nDOM: approved"
    update_agent_run(r["run_id"], status="failed", output_summary=text,
                     output_payload_json=json.dumps({"text": text}))
    pe.c_.commit_terminal_outcome(assignment_id=r["assignment_id"], status="completed")
    _freeze_basis(pe, acc, r)
    out = pol.record_review(owner_user_id=O, builder_assignment_id=acc["assignment_id"],
                            reviewer_assignment_id=r["assignment_id"], verdict="approved")
    assert out["code"] == "REVIEW_RUN_MISMATCH"


def test_a_delivery_without_a_verdict_cannot_be_registered(pe):
    """Krav 38: en completed reviewer uden faglig dom i leverancen kan ikke registrere en dom."""
    acc, _ = pe.finished()
    r = pe.reviewer("rev1", done=False)
    from core.runtime.db_agent_runtime import update_agent_run
    update_agent_run(r["run_id"], status="completed", output_summary="jeg kiggede på diffen",
                     output_payload_json=json.dumps({"text": "jeg kiggede på diffen"}))
    pe.c_.commit_terminal_outcome(assignment_id=r["assignment_id"], status="completed")
    _freeze_basis(pe, acc, r)
    out = pol.record_review(owner_user_id=O, builder_assignment_id=acc["assignment_id"],
                            reviewer_assignment_id=r["assignment_id"], verdict="approved")
    assert out["code"] == "REVIEW_VERDICT_MISMATCH"


def test_only_the_final_runs_delivery_counts_not_an_earlier_attempt(pe):
    """Krav 38: det er det AFSLUTTENDE runs leverance der baerer dommen."""
    acc, _ = pe.finished()
    r = pe.reviewer("rev1", verdict="approved")
    conn = pe.c_._conn()
    now = "2026-12-14T12:00:00+00:00"
    conn.execute(
        "INSERT INTO agent_runs (run_id, agent_id, status, assignment_id, owner_user_id, attempt_no, "
        "created_at, updated_at, output_summary, output_payload_json) "
        "VALUES (?,?,?,?,?,?,?,?,?,?)",
        ("run-attempt-2", r["agent_id"], "completed", r["assignment_id"], O, 2, now, now,
         "Gennemgang faerdig.\nDOM: rejected", json.dumps({"text": "Gennemgang faerdig.\nDOM: rejected"})))
    conn.commit()
    _freeze_basis(pe, acc, r)
    out = pol.record_review(owner_user_id=O, builder_assignment_id=acc["assignment_id"],
                            reviewer_assignment_id=r["assignment_id"], verdict="approved")
    assert out["code"] == "REVIEW_VERDICT_MISMATCH"


# --- Krav 36-39 (14/12-2026): dommen og integrationen ---

def test_a_failed_reviewer_cannot_record_a_positive_verdict(pe):
    """Krav 36: en reviewer der fejlede kan ikke afgive en positiv integrationsdom."""
    acc, _ = pe.finished()
    r = pe.reviewer("revfail", done=False)
    pe.c_.commit_terminal_outcome(assignment_id=r["assignment_id"], status="failed")
    out = pol.record_review(owner_user_id=O, builder_assignment_id=acc["assignment_id"],
                            reviewer_assignment_id=r["assignment_id"], verdict="approved")
    assert out["code"] == "REVIEW_NOT_DONE"


def test_a_negative_verdict_does_not_trigger_an_automatic_retry(pe):
    """Krav 39: en negativ dom er en faglig leverance — ingen auto-retry/ny approval."""
    acc, _ = pe.finished(); r = pe.ask(acc)
    pe.review(acc, "rejected")
    conn = pe.c_._conn()
    n_assign = conn.execute("SELECT COUNT(*) FROM agent_assignments").fetchone()[0]
    n_appr = conn.execute("SELECT COUNT(*) FROM agent_approvals").fetchone()[0]
    out = decide(pe, r)
    assert out["code"] == "REVIEW_MISSING_OR_NEGATIVE" and status(pe, r) == "pending"
    assert conn.execute("SELECT COUNT(*) FROM agent_assignments").fetchone()[0] == n_assign
    assert conn.execute("SELECT COUNT(*) FROM agent_approvals").fetchone()[0] == n_appr


@pytest.mark.parametrize("verdict", ["blocked", "insufficient_evidence", "changes_requested", "rejected"])
def test_non_positive_review_is_refused(pe, verdict):
    acc, _ = pe.finished(); r = pe.ask(acc)
    pe.review(acc, verdict)
    assert decide(pe, r)["code"] == "REVIEW_MISSING_OR_NEGATIVE" and status(pe, r) == "pending"


def test_later_negative_review_overrides_earlier_positive(pe):
    acc, _ = pe.finished(); r = pe.ask(acc)
    pe.review(acc, "approved", "rev1"); pe.review(acc, "rejected", "rev2")
    assert decide(pe, r)["code"] == "REVIEW_MISSING_OR_NEGATIVE"


def test_self_review_is_refused(pe):
    acc, _ = pe.finished(name="a1")
    out = pol.record_review(owner_user_id=O, builder_assignment_id=acc["assignment_id"],
                            reviewer_assignment_id=acc["assignment_id"], verdict="approved")
    assert out["code"] == "SELF_REVIEW"
    # a non-reviewer agent (role executor) cannot act as independent reviewer either
    create_agent_registry_entry(agent_id="x2", role="executor", goal="g")
    pe.c_.bind_agent_owner(agent_id="x2", owner_user_id=O, owner_session_id=S)
    other = pe.c_.accept_assignment(agent_id="x2", owner_user_id=O, origin_session_id=S, goal="g",
                                    parent_agent_id="jarvis", parent_run_id="pr")
    pe.c_.commit_terminal_outcome(assignment_id=other["assignment_id"], status="completed")
    out = pol.record_review(owner_user_id=O, builder_assignment_id=acc["assignment_id"],
                            reviewer_assignment_id=other["assignment_id"], verdict="approved")
    assert out["code"] == "NOT_INDEPENDENT_REVIEWER"


def test_unfinished_reviewer_cannot_record_verdict(pe):
    acc, _ = pe.finished()
    r = pe.reviewer("rev9", done=False)
    out = pol.record_review(owner_user_id=O, builder_assignment_id=acc["assignment_id"],
                            reviewer_assignment_id=r["assignment_id"], verdict="approved")
    assert out["code"] == "REVIEW_NOT_DONE"


def test_review_of_wrong_revision_does_not_count_and_changed_diff_is_refused(pe):
    acc, wt = pe.finished(); pe.review(acc)                    # review on diff D1
    r = pe.ask(acc)                                            # approval on the same D1
    open(os.path.join(wt["path"], "ny.py"), "w").write("print('changed after review')\n")   # D2
    out = decide(pe, r)
    assert out["code"] == "DIFF_CHANGED" and status(pe, r) == "pending"
    # re-request on D2: the old review (bound to D1) must not carry over
    r2 = pe.ask(acc)
    assert decide(pe, r2)["code"] == "REVIEW_MISSING_OR_NEGATIVE"


def test_red_tests_are_refused(pe):
    acc, _ = pe.finished(); r = pe.ask(acc); pe.review(acc)
    out = decide(pe, r, tests=RED)
    assert out["code"] == "TESTS_NOT_GREEN" and status(pe, r) == "pending"
    assert decide(pe, r, tests=[])["code"] == "TESTS_NOT_GREEN"


def test_missing_expired_revoked_or_wrong_scope_mandate_is_refused(pe):
    acc, _ = pe.finished(); r = pe.ask(acc); pe.review(acc)
    assert decide(pe, r, mandate={"mandate_id": "man_nope"})["code"] == "MANDATE_INVALID"
    assert decide(pe, r, mandate=pe.mandate(covers=["agent_integration:/other/repo"]))["code"] == "MANDATE_INVALID"
    assert decide(pe, r, mandate=pe.mandate(covers=["side_task.run"]))["code"] == "MANDATE_INVALID"
    m = pe.mandate(); sm.revoke(m["mandate_id"], reason="owner")
    assert decide(pe, r, mandate=m)["code"] == "MANDATE_INVALID"
    assert not sm.verify_coverage(pe.mandate(ttl=60)["mandate_id"], pol.capability(pe.repo_),
                                  now=1e12)[0]
    assert status(pe, r) == "pending"


def test_unauthorised_change_deletion_and_protected_paths_need_owner(pe):
    for path, content, expect in (("deploy.sh", "x", "deploy.sh"), (".github/workflows/ci.yml", "x", "ci.yml"),
                                  (".env", "K=1", ".env")):
        acc, wt = pe.finished(name=f"p{abs(hash(path)) % 9999}", edit=False)
        os.makedirs(os.path.dirname(os.path.join(wt["path"], path)) or wt["path"], exist_ok=True)
        open(os.path.join(wt["path"], path), "w").write(content)
        r = pe.ask(acc); pe.review(acc, name=f"r{abs(hash(path)) % 9999}")
        out = decide(pe, r)
        assert out["code"] == "PROTECTED_OR_DESTRUCTIVE" and out["needs_owner"], path
        assert status(pe, r) == "pending"


def test_deletion_needs_owner(pe):
    acc, wt = pe.finished(edit=False)
    os.remove(os.path.join(wt["path"], "b.txt"))
    r = pe.ask(acc); pe.review(acc)
    assert decide(pe, r)["code"] == "PROTECTED_OR_DESTRUCTIVE"


def test_conflict_is_refused_and_creates_no_branch(pe):
    acc, wt = pe.finished()
    r = pe.ask(acc); pe.review(acc)
    # main moves on the same lines after the request -> HEAD_MOVED (stale approval), nothing integrated
    open(os.path.join(pe.repo_, "a.txt"), "w").write("linje 1\nMAINS linje 2\nlinje 3\n")
    sh("git", "commit", "-qam", "main moved", cwd=pe.repo_)
    out = decide(pe, r)
    assert out["code"] == "HEAD_MOVED" and "integrate/" not in pe.host()["branches"]
    # re-request on the new head: a genuine merge conflict is reported by the existing gate, no branch created
    r2 = pe.ask(acc); pe.review(acc, name="rev7")
    out2 = decide(pe, r2)
    assert out2["status"] == "ok" and out2["integration"]["status"] != "integrated"
    assert "integrate/" not in pe.host()["branches"]


def test_parallel_integration_is_refused(pe):
    a1, _ = pe.finished(name="a1"); a2, _ = pe.finished(name="a2", edit=False)
    # second agent: independent change on another file
    wt2 = pe.W_.get_for_assignment(owner_user_id=O, assignment_id=a2["assignment_id"])
    open(os.path.join(wt2["path"], "c.txt"), "w").write("c\n")
    r1 = pe.ask(a1); r2 = pe.ask(a2)
    pe.review(a1, name="rv1"); pe.review(a2, name="rv2")
    # r1 is approved by a human but NOT yet executed -> it is in flight for this repo
    pe.appr_.decide(approval_id=r1["approval_id"], decision="approve", actor_user_id=O, actor_kind="human",
                    digest=r1["args_digest"])                      # approved, not executed
    assert status(pe, r1) == "approved"
    out = decide(pe, r2)
    assert out["code"] == "POLICY_DENIED" and status(pe, r2) == "pending"


def test_replay_of_consumed_approval_is_refused(pe):
    acc, _ = pe.finished(); r = pe.ask(acc); pe.review(acc)
    assert decide(pe, r)["status"] == "ok"
    again = decide(pe, r)
    assert again["status"] == "refused"


def test_emergency_stop_returns_integration_to_the_human(pe):
    from core.services import governance_policy as gp
    acc, _ = pe.finished(); r = pe.ask(acc); pe.review(acc)
    gp.emergency_stop("test")
    assert decide(pe, r)["code"] == "POLICY_OFF" and status(pe, r) == "pending"


def test_jarvis_still_cannot_decide_integration_as_parent_and_foreign_parent_refused(pe):
    from core.runtime.db_agent_contract import ContractError
    acc, _ = pe.finished(); r = pe.ask(acc)
    with pytest.raises(ContractError):
        pe.appr_.decide_as_parent(approval_id=r["approval_id"], decision="approve", digest=r["args_digest"])
    # an agent started by another agent (not Jarvis) is outside the policy
    create_agent_registry_entry(agent_id="kid", role="executor", goal="g")
    pe.c_.bind_agent_owner(agent_id="kid", owner_user_id=O, owner_session_id=S)
    kid = pe.c_.accept_assignment(agent_id="kid", owner_user_id=O, origin_session_id=S, goal="g",
                                  parent_agent_id="some-other-agent", parent_run_id="pr")
    wt = pe.W_.provision(owner_user_id=O, assignment_id=kid["assignment_id"], repo_path=pe.repo_)
    open(os.path.join(wt["path"], "k.txt"), "w").write("k\n")
    pe.c_.commit_terminal_outcome(assignment_id=kid["assignment_id"], status="completed")
    pe.W_.snapshot_for_assignment(assignment_id=kid["assignment_id"])
    rk = pe.ask(kid); pe.review(kid)
    o = decide(pe, rk)
    assert o.get("code") == "NOT_JARVIS_AGENT", o
    with pytest.raises(ContractError):
        pe.appr_.decide_by_policy(approval_id=rk["approval_id"], digest=rk["args_digest"], policy="x", evidence="e")
    assert status(pe, rk) == "pending"


def test_policy_does_not_touch_deployment_gate_files():
    """The protected-path list is what keeps deploy/release/hooks/policy with the owner."""
    for p in ("deploy/prod.sh", ".github/workflows/x.yml", "core/services/session_mandate.py",
              "core/runtime/db_agent_approvals.py", "core/runtime/db_agent_integration_alias.py",
              ".githooks/pre-push", "scripts/release.py", "x/.env.local"):
        assert pol.PROTECTED.search(p), p
    assert not pol.PROTECTED.search("core/services/some_feature.py")


def _wide_branch(pe, extra=()):
    """a.txt aendret + 33 nye ``a_NN.txt``: 34 filer der alle sorterer foer ``b.txt``."""
    acc, wt = pe.finished(edit=False)
    open(os.path.join(wt["path"], "a.txt"), "w").write("linje 1\nAGENTENS linje 2\nlinje 3\n")
    for name in [f"a_{i:02d}.txt" for i in range(33)] + list(extra):
        open(os.path.join(wt["path"], name), "w").write(f"{name}\n")
    return acc, wt


def _changed(pe, wt):
    return pol.ai.g.changed_files(wt["gitdir"], wt["path"], wt["base_commit"])


def test_more_files_than_the_preview_can_be_decided_without_owner_click(pe):
    acc, wt = _wide_branch(pe)
    r = pe.ask(acc); pe.review(acc)
    assert len(_changed(pe, wt)) > pol.ai.PREVIEW_FILES
    out = decide(pe, r)
    assert out["status"] == "ok" and out["integration"]["status"] == "integrated", out


def test_deletion_at_position_35_still_needs_owner(pe):
    acc, wt = _wide_branch(pe)
    os.remove(os.path.join(wt["path"], "b.txt"))
    r = pe.ask(acc); pe.review(acc)
    assert _changed(pe, wt)[34] == {"status": "D", "path": "b.txt"}
    out = decide(pe, r)
    assert out["code"] == "PROTECTED_OR_DESTRUCTIVE" and out["paths"] == ["D b.txt"], out
    assert status(pe, r) == "pending" and "integrate/" not in pe.host()["branches"]


def test_protected_path_beyond_the_preview_still_needs_owner(pe):
    acc, wt = _wide_branch(pe, extra=["deploy.sh"])
    r = pe.ask(acc); pe.review(acc)
    assert [f["path"] for f in _changed(pe, wt)].index("deploy.sh") >= pol.ai.PREVIEW_FILES
    out = decide(pe, r)
    assert out["code"] == "PROTECTED_OR_DESTRUCTIVE" and out["paths"] == ["A deploy.sh"], out
    assert status(pe, r) == "pending"


def test_wide_branch_changed_after_the_request_is_refused(pe):
    acc, wt = _wide_branch(pe)
    r = pe.ask(acc); pe.review(acc)
    os.remove(os.path.join(wt["path"], "b.txt"))               # sletning efter anmodningen
    out = decide(pe, r)
    assert out["code"] == "DIFF_CHANGED" and status(pe, r) == "pending"


# --- F05 (14/12-2026): dommen bindes til den revision revieweren FAKTISK fik udleveret ---

def test_review_without_frozen_basis_is_refused(pe):
    acc, _ = pe.finished()
    r = pe.reviewer("rev1")
    out = pol.record_review(owner_user_id=O, builder_assignment_id=acc["assignment_id"],
                            reviewer_assignment_id=r["assignment_id"], verdict="approved")
    assert out["code"] == "REVIEW_NOT_VERIFIED"


def test_review_of_a_revision_the_worktree_no_longer_holds_is_stale(pe):
    acc, wt = pe.finished()
    r = pe.reviewer("rev1")
    d1 = pe.I_._snapshot(pe.I_._retained_worktree(O, acc["assignment_id"]))["diff_sha256"]
    pe.appr_.freeze_review_basis(reviewer_assignment_id=r["assignment_id"],
                                 builder_assignment_id=acc["assignment_id"], diff_sha256=d1)
    open(os.path.join(wt["path"], "ny.py"), "w").write("print('aendret efter udleveringen')\n")   # D2
    out = pol.record_review(owner_user_id=O, builder_assignment_id=acc["assignment_id"],
                            reviewer_assignment_id=r["assignment_id"], verdict="approved")
    assert out["code"] == "STALE_REVIEW"


def test_review_basis_pointing_at_another_builder_is_refused(pe):
    acc, _ = pe.finished()
    r = pe.reviewer("rev1")
    d1 = pe.I_._snapshot(pe.I_._retained_worktree(O, acc["assignment_id"]))["diff_sha256"]
    pe.appr_.freeze_review_basis(reviewer_assignment_id=r["assignment_id"],
                                 builder_assignment_id="asg-en-anden", diff_sha256=d1)
    out = pol.record_review(owner_user_id=O, builder_assignment_id=acc["assignment_id"],
                            reviewer_assignment_id=r["assignment_id"], verdict="approved")
    assert out["code"] == "REVIEW_TARGET_MISMATCH"


def test_legacy_review_without_basis_does_not_authorize_integration(pe):
    acc, _ = pe.finished()
    r = pe.ask(acc)
    rev = pe.reviewer("rev1")
    d1 = pe.I_._snapshot(pe.I_._retained_worktree(O, acc["assignment_id"]))["diff_sha256"]
    # en legacy-række: skrevet direkte i tabellen uden en frosset basis
    pe.appr_._conn().execute(
        "INSERT INTO agent_integration_reviews VALUES (?,?,?,?,?,?,?)",
        ("rev-legacy", acc["assignment_id"], rev["assignment_id"], d1, "approved", "", "2026-12-14T00:00:00Z"))
    pe.appr_._conn().commit()
    out = decide(pe, r)
    assert out["code"] == "REVIEW_MISSING_OR_NEGATIVE" and status(pe, r) == "pending"


@pytest.mark.parametrize("verdict", ["rejected", "approved"])
def test_review_superseded_at_decision_requires_fresh_attempt(pe, monkeypatch, verdict):
    acc, _ = pe.finished()
    req = pe.ask(acc)
    assert pe.review(acc)["status"] == "ok"
    original = pe.appr_.decide_by_policy

    def supersede(**kwargs):
        assert pe.review(acc, verdict, "rev2")["status"] == "ok"
        return original(**kwargs)

    before = pe.host()
    with monkeypatch.context() as patch:
        patch.setattr(pe.appr_, "decide_by_policy", supersede)
        out = decide(pe, req)
    assert out["status"] == "refused" and out["code"] == "REVIEW_CHANGED"
    assert status(pe, req) == "pending" and pe.host() == before
    if verdict == "approved":
        assert decide(pe, req)["integration"]["status"] == "integrated"
    else:
        assert decide(pe, req)["code"] == "REVIEW_MISSING_OR_NEGATIVE"
