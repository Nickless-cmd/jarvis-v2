"""Tests for ``task.comments`` — the read half of the comment channel.

WHY THESE TESTS EXIST (3/12-2026)
``task.comment`` gated on VISIBILITY, but the only reader was ``task.history``,
which gates on OWNERSHIP. Measured live: an external principal wrote a comment
to a shared task and then had no way back to it — nor to any reply from Jarvis
or another collaborator. The channel was one-way.

The tests below pin the three things that make it two-way WITHOUT widening
anything:

* a principal may read the thread on exactly the tasks it may comment on
  (same visibility rule, not a new one);
* the answer is the discussion only — the task's prompt, mandate and internal
  evidence are never in the payload;
* reading changes nothing: the task record is byte-for-byte the same after.
"""

from __future__ import annotations

import copy

import pytest

from core.runtime import db_core
from core.runtime import state_store
from core.services import nexus_task_comment_store as store
from core.services import side_tasks
from core.services.nexus_ops_task_shared import (
    OPERATIONS,
    read_comments,
    submit_comment,
)

READ = "nexus.task.read"
COMMENT = "nexus.task.comment"
OP = "task.comments"


def _mandate(pid: str, *caps: str) -> dict:
    return {"principal_id": pid, "state": "active", "capabilities": frozenset(caps)}


@pytest.fixture()
def task_store(tmp_path, monkeypatch):
    """A throwaway side-task store so no real task is touched."""
    monkeypatch.setattr(side_tasks, "lager_sti", lambda: str(tmp_path / "side_tasks.json"))
    monkeypatch.setattr(side_tasks, "_load_all", lambda: list(_TASKS))
    monkeypatch.setattr(state_store, "er_ulaesbar", lambda key: False)
    return _TASKS


@pytest.fixture()
def db(tmp_path, monkeypatch):
    """Point db_core at a throwaway database and drop the pooled connection."""
    db_core.close_pooled_connection()
    monkeypatch.setattr(db_core, "DB_PATH", tmp_path / "jarvis.db")
    yield
    db_core.close_pooled_connection()


_TASKS = [
    {"side_task_id": "side-open000001", "title": "Åben fælles opgave", "tldr": "t1",
     "status": "pending", "created_at": "2026-12-03T10:00:00Z",
     "prompt": "HEMMELIG PROMPT", "bevis": "privat"},
    {"side_task_id": "side-hidden0001", "title": "Skjult opgave", "tldr": "t2",
     "status": "pending", "created_at": "2026-12-03T10:01:00Z", "skjult_i_chat": True},
    {"side_task_id": "side-done000001", "title": "Lukket opgave", "tldr": "t3",
     "status": "completed", "created_at": "2026-12-03T09:00:00Z"},
    {"side_task_id": "side-owned00001", "title": "Egen opgave", "tldr": "t4",
     "status": "completed", "created_at": "2026-12-03T10:02:00Z",
     "owner_user_id": "gpt"},
]


# ── the operation's own contract ─────────────────────────────────────────
def test_operation_is_a_read_on_the_existing_task_capability():
    op = OPERATIONS[OP]
    assert op.status == "tested"
    assert op.mutation is False
    assert op.capability == READ
    assert op.load is read_comments
    assert op.approval == "none"


def test_gate_does_not_require_a_new_capability():
    """Reading the thread must be reachable for anyone who may see the queue."""
    from core.services import mcp_capabilities as caps

    assert caps.OPERATION_CAPABILITIES[OP] == (READ, False)


# ── two-way, not a delivery channel ──────────────────────────────────────
def test_principal_reads_its_own_comment_on_a_task_it_does_not_own(task_store, db):
    store.add_comment(side_task_id="side-open000001", principal_id="external:gpt",
                      body="min egen kommentar", kind="comment")
    out = read_comments(_mandate("external:gpt", READ), {"side_task_id": "side-open000001"})
    assert out["status"] == "ok"
    assert [c["body"] for c in out["comments"]] == ["min egen kommentar"]
    assert out["comments"][0]["principal_id"] == "external:gpt"


def test_principal_reads_replies_from_jarvis_and_other_collaborators(task_store, db):
    """The whole point: the discussion is shared, not per-principal."""
    store.add_comment(side_task_id="side-open000001", principal_id="external:gpt",
                      body="spørgsmål fra GPT", kind="question")
    store.add_comment(side_task_id="side-open000001", principal_id="jarvis",
                      body="svar fra Jarvis", kind="comment")
    store.add_comment(side_task_id="side-open000001", principal_id="external:other",
                      body="bemærkning fra en anden samarbejdspartner", kind="observation")

    out = read_comments(_mandate("external:gpt", READ), {"side_task_id": "side-open000001"})
    assert out["status"] == "ok"
    assert [c["principal_id"] for c in out["comments"]] == [
        "external:gpt", "jarvis", "external:other"]
    assert out["total"] == 3


def test_reply_relation_and_evidence_survive_the_read(task_store, db):
    first = store.add_comment(side_task_id="side-open000001", principal_id="external:gpt",
                              body="oprindeligt", kind="question")
    store.add_comment(side_task_id="side-open000001", principal_id="jarvis",
                      body="svar", kind="comment", reply_to=first["comment_id"],
                      evidence_refs=["git:8250067be"])

    out = read_comments(_mandate("external:gpt", READ), {"side_task_id": "side-open000001"})
    reply = out["comments"][1]
    assert reply["reply_to"] == first["comment_id"]
    assert reply["evidence_refs"] == ["git:8250067be"]
    assert reply["created_at"]


def test_a_comment_written_through_the_gateway_is_readable_back(task_store, db):
    """End-to-end on the two operations: write, then read the same row."""
    wrote = submit_comment(_mandate("external:gpt", READ, COMMENT),
                           {"side_task_id": "side-open000001", "body": "gennem gaten"})
    assert wrote["status"] == "ok"

    out = read_comments(_mandate("external:gpt", READ), {"side_task_id": "side-open000001"})
    assert out["comments"][0]["comment_id"] == wrote["comment"]["comment_id"]


# ── the visibility boundary, not a new one ───────────────────────────────
def test_hidden_task_is_refused_exactly_like_an_unknown_one(task_store, db):
    out = read_comments(_mandate("external:gpt", READ), {"side_task_id": "side-hidden0001"})
    assert out["status"] == "error"
    assert out["code"] == "not_found"
    assert "comments" not in out


def test_closed_task_is_refused_when_the_caller_does_not_own_it(task_store, db):
    out = read_comments(_mandate("external:gpt", READ), {"side_task_id": "side-done000001"})
    assert out["status"] == "error"
    assert out["code"] == "not_found"


def test_closed_task_is_readable_by_its_owner(task_store, db):
    store.add_comment(side_task_id="side-owned00001", principal_id="gpt", body="min note")
    out = read_comments(_mandate("gpt", READ), {"side_task_id": "side-owned00001"})
    assert out["status"] == "ok"
    assert out["count"] == 1


# ── separation: discussion is not the mandate ────────────────────────────
def test_payload_never_carries_the_private_mandate_or_evidence(task_store, db):
    """The task record holds 'HEMMELIG PROMPT' — it must not appear anywhere."""
    store.add_comment(side_task_id="side-open000001", principal_id="external:gpt",
                      body="kun diskussion", kind="comment")
    out = read_comments(_mandate("external:gpt", READ), {"side_task_id": "side-open000001"})
    assert "HEMMELIG PROMPT" not in str(out)
    assert "privat" not in str(out)
    assert set(out["comments"][0]) == {
        "comment_id", "side_task_id", "principal_id", "kind", "body",
        "evidence_refs", "reply_to", "created_at",
    }
    assert "prompt" not in out["comments"][0]
    assert "mandate" not in out["comments"][0]


def test_reading_does_not_change_the_task_record(task_store, db):
    before = copy.deepcopy(task_store)
    store.add_comment(side_task_id="side-open000001", principal_id="external:gpt", body="x")
    read_comments(_mandate("external:gpt", READ), {"side_task_id": "side-open000001"})
    assert task_store == before


# ── authorisation and input ──────────────────────────────────────────────
def test_read_without_the_task_capability_is_refused(task_store, db):
    out = read_comments(_mandate("external:gpt"), {"side_task_id": "side-open000001"})
    assert out.get("status") == "error"
    assert "comments" not in out


def test_limit_must_be_an_integer_within_bounds(task_store, db):
    bad_type = read_comments(_mandate("external:gpt", READ),
                             {"side_task_id": "side-open000001", "limit": "10"})
    assert bad_type["code"] == "INVALID_PARAMS"

    too_big = read_comments(_mandate("external:gpt", READ),
                            {"side_task_id": "side-open000001", "limit": 100000})
    assert too_big["code"] == "INVALID_PARAMS"


def test_limit_bounds_the_page_while_total_reports_the_thread(task_store, db):
    for i in range(5):
        store.add_comment(side_task_id="side-open000001", principal_id="external:gpt",
                          body=f"indlæg {i}", idempotency_key=f"k{i}")
    out = read_comments(_mandate("external:gpt", READ),
                        {"side_task_id": "side-open000001", "limit": 2})
    assert out["count"] == 2
    assert out["total"] == 5
