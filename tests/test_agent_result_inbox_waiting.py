"""Projected follow-ups stay visible without becoming overdue reminders."""
from datetime import datetime, timedelta, timezone

import pytest

from core.runtime import db_core
from core.services import agent_result_inbox_adapter as agent, inbox_query, inbox_view
from core.tools import inbox_tools
from tests.inbox_admission_support import world  # noqa: F401
from tests import test_inbox_attention
from tests.test_m4_agent_result_inbox_ack import _make_assignment

home = test_inbox_attention.home


def query(**args):
    def empty(*args):
        return []

    sources = inbox_view.Kilder(poster=empty, vaekninger=empty, jobs=empty, godkendelser=empty,
                                side_opgaver=empty, planlagte=empty, gentagende=empty)
    return inbox_query.query_inbox("owner", {"kind": "agent_result", **args},
                                   nu_ts=(datetime.now(timezone.utc) + timedelta(days=8)).timestamp(),
                                   kilder=sources)


def snapshot_db():
    with db_core.connect() as c:
        return [list(map(tuple, c.execute("SELECT * FROM " + table + " ORDER BY rowid")))
                for table in ("agent_assignments", "agent_feed_refs", "agent_result_outbox", "agent_worktrees")]


def test_ninety_three_results_and_one_new_blocker(home):
    pairs = set()
    for i in range(93):
        aid, mid = _make_assignment("owner", home[0], terminal_status="failed" if i % 3 == 0 else "completed")
        assert agent.acknowledge_agent_result(aid)["status"] == "ok"
        pairs.add((aid, mid))
    active, current = _make_assignment("owner", home[0])
    before = snapshot_db()
    overview = query()
    assert overview["counts"]["by_attention"] == {"waiting": 93, "blocked": 1}
    assert overview["counts"]["matched_known"] == 94
    assert overview["source_coverage"]["agent_results"]["authorized_count"] == 94
    assert query(attention="due")["counts"]["matched_known"] == 0
    blocked = query(view="items", attention="blocked")["items"]
    assert [(r["source_id"], r["occurrence_id"], r["blocker"]) for r in blocked] == [(active, current, True)]
    seen = []
    args = {"view": "items", "attention": "waiting", "limit": 16}
    while True:
        page = query(**args)
        assert page["counts"]["matched_known"] == 93
        for item in page["items"]:
            assert not item["blocker"] and item["status"] == "venter"
            assert "bevis" in item["line"] and "forfalden" not in item["line"]
            seen.append((item["source_id"], item["occurrence_id"]))
        if not page["has_more"]:
            break
        args["cursor"] = page["next_cursor"]
    assert len(seen) == len(set(seen)) == 93 and set(seen) == pairs
    assert snapshot_db() == before


@pytest.mark.parametrize(("status", "decision"), [
    ("completed", "discarded"), ("failed", "discarded"), ("failed", "integrated"),
    ("completed", None), ("completed", "kept"),
])
def test_waiting_keeps_assignment_occurrence_and_denies_unsupported_closure(home, status, decision):
    aid, mid = _make_assignment("owner", home[0], terminal_status=status)
    if decision:
        with db_core.connect() as c:
            c.execute("""INSERT INTO agent_worktrees(worktree_id,assignment_id,status,decision,
                decided_at,owner_user_id,agent_id,repo_path,base_commit,branch,path,created_at,updated_at)
                SELECT 'tree', assignment_id, 'decided', ?, terminal_at, owner_user_id,agent_id,
                       'repo','base','branch','worktree',created_at,updated_at FROM agent_assignments
                WHERE assignment_id=?""", (decision, aid))
    assert agent.acknowledge_agent_result(aid)["status"] == "ok"
    before = snapshot_db()
    detail = query(view="detail", id=aid)
    if status == "failed" and decision == "discarded":
        # A recorded discard after failure settles the follow-up without delivery.
        assert detail["status"] == "error" and detail["error_code"] == "not_found"
        assert not agent.pending_agent_results(with_followups=True)["followups"]
        assert snapshot_db() == before
        return
    row = detail["item"]
    assert (row["status"], row["attention"], row["section"]) == ("venter", "waiting", "orientering")
    assert row["source_id"] == aid and row["occurrence_id"] == mid and not row["blocker"]
    assert status in row["title"] and "bevis" in row["title"] and "inbox_done" in row["title"]
    assert inbox_tools._exec_inbox_done({"id": aid, "bevis": "kun fritekst"})["status"] == "error"
    assert inbox_tools._exec_inbox_drop({"id": aid, "reason": "kun fritekst"})["status"] == "error"
    assert query(view="detail", id=row["namespaced_id"])["item"] == row
    assert snapshot_db() == before
