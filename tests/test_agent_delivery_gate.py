"""P0: leverancen skal vaere verificeret, accepteret og holdbart overdraget foer den integreres."""
# ruff: noqa: F811  (pytest-fixture genbrugt som parameter)
from __future__ import annotations

import json
import os
import threading
from datetime import UTC, datetime, timedelta

import pytest

from core.services import agent_baseline as bl
from tests.test_agent_baseline import O, commit, ig, p0, sh, write  # noqa: F401  (fixture reuse)


# 6
def test_a_claimed_commit_that_does_not_exist_is_marked_and_blocks(p0):
    acc, wt = p0.prov()
    write(wt, "w.txt")
    p0.finish(acc, reply="Jeg committede 9d7d94aa1 med rettelsen.")
    row = p0.assignment(acc)
    assert "UVERIFICERET COMMIT-PAASTAND: 9d7d94aa1" in json.dumps(row, ensure_ascii=False)
    assert json.loads(row["delivery_check_json"])["commit_claims"][0]["status"] == "missing"
    with pytest.raises(p0.c.ContractError, match="commit-paastand"):
        p0.ask(acc)


# 7
def test_an_existing_commit_with_wrong_ancestry_is_not_verified(p0):
    _, other = p0.side_branch()
    acc, wt = p0.prov()
    mine = commit(wt)
    base = wt["base_commit"]
    check = lambda c: bl.verify_commit(p0.repo, c, base_commit=base,  # noqa: E731
                                       work_tips=[wt["branch"]])["status"]
    assert (check(mine), check(base), check("deadbee1")) == ("verified", "baseline", "missing")
    p0.finish(acc, reply=f"commit {other[:12]} er lavet")
    assert json.loads(p0.assignment(acc)["delivery_check_json"])["unverified_claims"] == [other[:12]]


# 8
def test_a_verified_patch_without_commit_is_a_legitimate_delivery(p0):
    acc, wt = p0.prov()
    write(wt, "w.txt")
    p0.finish(acc)
    assert p0.assignment(acc)["status"] == "completed"
    assert p0.ask(acc)["status"] == "pending"
    assert p0.gate_.stages(acc["assignment_id"]) == {
        "process_ended": True, "artifact_produced": True, "artifact_verified": True,
        "accepted": True, "integrated": False}


# 9
def test_snapshot_preserves_foreign_staged_changes(p0):
    from core.runtime import db_agent_artifacts as art

    acc, wt = p0.prov()
    write(wt, "fremmed.txt", "kun-i-index\n")
    sh("git", "add", "fremmed.txt", cwd=wt["path"])
    os.unlink(os.path.join(wt["path"], "fremmed.txt"))
    summary = p0.W.snapshot_for_assignment(assignment_id=acc["assignment_id"])
    run_id, name = summary["artifacts"]["index.patch"].split("/")
    assert "kun-i-index" in open(art.get_artifact_record(run_id=run_id, name=name)["path"]).read()
    manifest, problem = p0.W._read_handoff(p0.wt(wt))
    assert not problem and "index.patch" in manifest["checksums"]


# 10
def test_a_crash_between_snapshot_and_handover_never_loses_the_work(p0, monkeypatch):
    from core.runtime import db_agent_artifacts as art

    acc, wt = p0.prov()
    commit(wt)
    real = art.write_artifact

    def crash(*, name, **kw):
        if name == "handoff.json":
            raise OSError("crash")
        return real(name=name, **kw)

    monkeypatch.setattr(art, "write_artifact", crash)
    p0.W.snapshot_for_assignment(assignment_id=acc["assignment_id"])
    assert p0.W.verify_handoff(p0.wt(wt))
    later = datetime.now(UTC) + p0.W.ARCHIVE_AFTER + timedelta(days=1)
    assert wt["worktree_id"] in p0.W.sweep(now=later)["blocked"] and os.path.isdir(wt["path"])
    monkeypatch.setattr(art, "write_artifact", real)                 # "genstart"
    assert wt["worktree_id"] in p0.W.sweep(now=later)["archived"]
    manifest, problem = p0.W._read_handoff(p0.wt(wt))
    assert not problem and "worktree.bundle" in manifest["checksums"] and len(manifest["commits"]) == 1
    assert p0.head(p0.W.handoff_ref(acc["assignment_id"])) == manifest["commits"][0]


def test_a_kept_worktree_with_corrupt_artifacts_is_rearchived_before_removal(p0):
    acc, wt = p0.prov()
    write(wt, "w.txt")
    p0.W.snapshot_for_assignment(assignment_id=acc["assignment_id"])
    row = p0.c._conn().execute("SELECT path FROM agent_artifacts WHERE name='diff.patch'").fetchone()
    open(row["path"], "w").write("korrupt")
    assert p0.W.verify_handoff(p0.wt(wt))
    p0.W.decide(owner_user_id=O, worktree_id=wt["worktree_id"], decision="kept")
    p0.W.sweep(now=datetime.now(UTC) + p0.W.REMOVE_AFTER_KEPT + timedelta(days=1))
    assert not os.path.isdir(wt["path"]) and not p0.W.verify_handoff(p0.wt(wt))


# 11
def test_cleanup_waits_while_an_integration_holds_the_worktree(p0):
    acc, wt = p0.prov()
    write(wt, "w.txt")
    p0.W.snapshot_for_assignment(assignment_id=acc["assignment_id"])
    later = datetime.now(UTC) + p0.W.ARCHIVE_AFTER + timedelta(days=1)
    held, release = threading.Event(), threading.Event()

    def integration():
        with p0.W.worktree_lock(wt["worktree_id"]):
            held.set()
            release.wait(10)

    thread = threading.Thread(target=integration)
    thread.start()
    try:
        assert held.wait(10)
        assert wt["worktree_id"] in p0.W.sweep(now=later)["blocked"] and os.path.isdir(wt["path"])
    finally:
        release.set()
        thread.join()
    assert wt["worktree_id"] in p0.W.sweep(now=later)["archived"]


# 12
@pytest.mark.parametrize("verdict,provider", [("unverifiable", "claude-cli"), ("unverifiable", "agy-cli"),
                                              ("partial", "codex-cli"), ("", "codex-cli"), ("", "")])
def test_a_terminal_agent_without_a_positive_verdict_is_never_accepted(p0, monkeypatch, verdict, provider):
    from core.services import delivery_verdict as dv

    monkeypatch.setattr(dv, "judge_delivery",
                        lambda *a, **k: {"verdict": dv.UNVERIFIABLE, "action": "investigate"})
    acc, wt = p0.prov()
    write(wt, "w.txt")
    p0.finish(acc, verdict=verdict, provider=provider)
    assert p0.assignment(acc)["status"] == "completed"              # processen ER terminal
    with pytest.raises(p0.c.ContractError, match="leverance-dommen"):
        p0.ask(acc)
    assert p0.gate_.stages(acc["assignment_id"])["accepted"] is False


# 13
def test_the_same_handover_repeated_after_restart_is_identical(p0):
    acc, wt = p0.prov()
    commit(wt)
    write(wt, "w.txt")

    def records():
        return {r["name"]: r["sha256"] for r in p0.c._conn().execute(
            "SELECT name, sha256 FROM agent_artifacts WHERE assignment_id=?", (acc["assignment_id"],))}

    p0.W.snapshot_for_assignment(assignment_id=acc["assignment_id"])
    first = records()
    p0.W.snapshot_for_assignment(assignment_id=acc["assignment_id"])
    assert records() == first and not p0.W.verify_handoff(p0.wt(wt))


def test_work_retained_before_the_manifest_existed_can_still_be_requested(p0):
    acc, wt = p0.prov()
    write(wt, "w.txt")
    p0.finish(acc)
    conn = p0.c._conn()
    conn.execute("DELETE FROM agent_artifacts WHERE name='handoff.json'")
    conn.commit()
    assert p0.ask(acc)["status"] == "pending"
