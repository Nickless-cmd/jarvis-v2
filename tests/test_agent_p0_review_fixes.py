"""P0: tre blokerende huller fra det uafhaengige review af 7bd18d9bb."""
# ruff: noqa: F811  (pytest-fixture genbrugt som parameter)
from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from tests.test_agent_baseline import O, commit, ig, p0, sh, write  # noqa: F401  (fixture reuse)


# Fund 1
def test_integration_refuses_a_base_outside_the_target_history(p0):
    name, _sha = p0.side_branch()
    acc, wt = p0.prov(base_ref=name)
    write(wt, "w.txt")
    p0.finish(acc)
    assert p0.integ._base_in_target(p0.wt(wt), "main") is False
    with pytest.raises(p0.c.ContractError, match="grundlag"):
        p0.ask(acc)


# Fund 2
def test_acceptance_refuses_an_assignment_that_is_not_completed(p0):
    acc, wt = p0.prov()
    write(wt, "w.txt")
    p0.finish(acc)
    assert p0.gate_.acceptance(p0.wt(wt), judge=False) == []
    conn = p0.c._conn()
    conn.execute("UPDATE agent_assignments SET status='failed' WHERE assignment_id=?",
                 (acc["assignment_id"],))
    conn.commit()
    reasons = p0.gate_.acceptance(p0.wt(wt), judge=False)
    assert any("ikke completed" in r for r in reasons), reasons


# Fund 3
def test_a_verified_delivery_is_never_overwritten_by_an_empty_archive(p0):
    from core.runtime import db_agent_artifacts as art

    acc, wt = p0.prov()
    write(wt, "w.txt")
    summary = p0.W.snapshot_for_assignment(assignment_id=acc["assignment_id"])
    run_id, name = summary["artifacts"]["diff.patch"].split("/")
    path = Path(art.get_artifact_record(run_id=run_id, name=name)["path"])
    before = path.read_bytes()
    assert before and not p0.W.verify_handoff(p0.wt(wt))
    sh("git", "reset", "-q", "--hard", wt["base_commit"], cwd=wt["path"])
    assert p0.W.verify_handoff(p0.wt(wt))
    later = datetime.now(UTC) + p0.W.ARCHIVE_AFTER + timedelta(days=1)
    out = p0.W.sweep(now=later)
    assert wt["worktree_id"] in out["blocked"] and os.path.isdir(wt["path"])
    assert path.read_bytes() == before
