"""Tests for nexus_ops_task_shared + nexus_task_comment_store.

What these tests are for: the boundaries, not the happy path alone.
* a comment must never change the task record, its status or its mandate
* the shared queue must not expose a hidden task, nor another principal's body
* identity, timestamp and id come from the server, never from the payload
* a retried submission must land on the first row
* a reply must not point across a task boundary
"""

from __future__ import annotations

import pytest

from core.runtime import db_core
from core.runtime import state_store
from core.services import nexus_task_comment_store as store
from core.services import side_tasks
from core.services.nexus_ops_task_shared import (
    OPERATIONS,
    list_shared_tasks,
    submit_comment,
)

READ = "nexus.task.read"
COMMENT = "nexus.task.comment"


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
     "status": "pending", "created_at": "2026-12-03T10:02:00Z",
     "owner_user_id": "gpt"},
]


# ── the shared queue ─────────────────────────────────────────────────────
def test_shared_queue_lists_open_tasks_and_never_a_hidden_one(task_store):
    out = list_shared_tasks(_mandate("gpt", READ), {})
    assert out["status"] == "ok"
    ids = {t["side_task_id"] for t in out["tasks"]}
    assert "side-open000001" in ids
    assert "side-hidden0001" not in ids, "en skjult opgave må ikke bekræftes i den fælles kø"
    assert "side-done000001" not in ids, "en lukket opgave er historik, ikke kø"


def test_shared_queue_exposes_metadata_only_never_the_prompt(task_store):
    out = list_shared_tasks(_mandate("gpt", READ), {})
    row = next(t for t in out["tasks"] if t["side_task_id"] == "side-open000001")
    assert "prompt" not in row
    assert "bevis" not in row
    assert "HEMMELIG" not in str(row)


def test_shared_queue_marks_ownership_without_leaking_it(task_store):
    out = list_shared_tasks(_mandate("gpt", READ), {})
    owned = {t["side_task_id"]: t["owned_by_caller"] for t in out["tasks"]}
    assert owned["side-owned00001"] is True
    assert owned["side-open000001"] is False


def test_shared_queue_requires_the_read_capability(task_store):
    out = list_shared_tasks(_mandate("gpt"), {})
    assert out["status"] == "error" and out["code"] == "DENIED"


def test_shared_queue_refuses_a_missing_principal(task_store):
    out = list_shared_tasks({"state": "active", "capabilities": frozenset({READ})}, {})
    assert out["status"] == "error" and out["code"] == "DENIED"


# ── the comment ──────────────────────────────────────────────────────────
def test_comment_lands_with_server_identity_timestamp_and_own_id(task_store, db):
    out = submit_comment(_mandate("gpt", COMMENT),
                         {"side_task_id": "side-open000001", "body": "målt: 42 rækker"})
    assert out["status"] == "ok"
    c = out["comment"]
    assert c["comment_id"].startswith("cmt-")
    assert c["principal_id"] == "gpt", "principalen kommer fra mandatet, ikke payloaden"
    assert c["created_at"]
    assert out["deduplicated"] is False


def test_comment_never_changes_the_task_record(task_store, db):
    before = {k: v for k, v in _TASKS[0].items()}
    submit_comment(_mandate("gpt", COMMENT),
                   {"side_task_id": "side-open000001", "body": "observation"})
    after = {k: v for k, v in _TASKS[0].items()}
    assert before == after, "en kommentar må ikke røre opgavens indhold, status eller mandat"


def test_comment_states_that_it_had_no_effect(task_store, db):
    out = submit_comment(_mandate("gpt", COMMENT),
                         {"side_task_id": "side-open000001", "body": "x"})
    assert "no run was started" in out["effect"]


def test_comment_is_idempotent_on_the_same_key(task_store, db):
    args = {"side_task_id": "side-open000001", "body": "samme", "idempotency_key": "k1"}
    first = submit_comment(_mandate("gpt", COMMENT), args)
    second = submit_comment(_mandate("gpt", COMMENT), args)
    assert second["deduplicated"] is True
    assert second["comment"]["comment_id"] == first["comment"]["comment_id"]


def test_comment_without_key_may_legitimately_repeat(task_store, db):
    args = {"side_task_id": "side-open000001", "body": "samme"}
    a = submit_comment(_mandate("gpt", COMMENT), args)
    b = submit_comment(_mandate("gpt", COMMENT), args)
    assert a["comment"]["comment_id"] != b["comment"]["comment_id"]


def test_comment_carries_evidence_refs(task_store, db):
    out = submit_comment(_mandate("gpt", COMMENT), {
        "side_task_id": "side-open000001", "body": "bevis",
        "kind": "evidence", "evidence_refs": ["commit:abc123", "test:411 passed"]})
    assert out["comment"]["evidence_refs"] == ["commit:abc123", "test:411 passed"]
    assert out["comment"]["kind"] == "evidence"


def test_reply_must_stay_inside_the_task(task_store, db):
    first = submit_comment(_mandate("gpt", COMMENT),
                           {"side_task_id": "side-open000001", "body": "rod"})
    cid = first["comment"]["comment_id"]
    reply = submit_comment(_mandate("gpt", COMMENT), {
        "side_task_id": "side-open000001", "body": "svar", "reply_to": cid})
    assert reply["status"] == "ok"
    assert reply["comment"]["reply_to"] == cid

    other = submit_comment(_mandate("gpt", COMMENT), {
        "side_task_id": "side-owned00001", "body": "svar", "reply_to": cid})
    assert other["status"] == "error", "en svarrelation må ikke pege på tværs af opgaver"


def test_unknown_kind_is_refused(task_store, db):
    out = submit_comment(_mandate("gpt", COMMENT),
                         {"side_task_id": "side-open000001", "body": "x", "kind": "instruks"})
    assert out["status"] == "error" and out["code"] == "INVALID_PARAMS"


def test_empty_body_is_refused(task_store, db):
    out = submit_comment(_mandate("gpt", COMMENT),
                         {"side_task_id": "side-open000001", "body": "   "})
    assert out["status"] == "error"


def test_comment_needs_its_own_capability(task_store, db):
    out = submit_comment(_mandate("gpt", READ),
                         {"side_task_id": "side-open000001", "body": "x"})
    assert out["status"] == "error" and out["code"] == "DENIED"


def test_comment_on_a_hidden_task_is_refused_as_unknown(task_store, db):
    out = submit_comment(_mandate("gpt", COMMENT),
                         {"side_task_id": "side-hidden0001", "body": "x"})
    assert out["status"] == "error" and out["code"] == "not_found"


def test_comment_on_a_closed_task_is_refused_as_unknown(task_store, db):
    out = submit_comment(_mandate("gpt", COMMENT),
                         {"side_task_id": "side-done000001", "body": "x"})
    assert out["status"] == "error" and out["code"] == "not_found"


# ── the store's own isolation ────────────────────────────────────────────
def test_store_returns_none_for_a_foreign_comment(db):
    row = store.add_comment(side_task_id="side-x", principal_id="gpt", body="hemmelig")
    assert store.get_comment("gpt", row["comment_id"]) is not None
    assert store.get_comment("anden", row["comment_id"]) is None


def test_store_lists_the_task_history_across_principals(db):
    store.add_comment(side_task_id="side-y", principal_id="gpt", body="a")
    store.add_comment(side_task_id="side-y", principal_id="anden", body="b")
    assert len(store.list_comments("side-y")) == 2


# ── the contract ─────────────────────────────────────────────────────────
def test_both_operations_are_built_with_a_handler():
    for op_id in ("tasks.list", "task.comment"):
        op = OPERATIONS[op_id]
        assert op.status == "tested", f"{op_id} må ikke melde sig bygget uden at være det"
        assert op.load is not None
        assert op.version.isdigit()


def test_comment_is_a_mutation_and_the_list_is_not():
    assert OPERATIONS["task.comment"].mutation is True
    assert OPERATIONS["tasks.list"].mutation is False


def test_comment_reaches_nexus_act_because_approval_is_none():
    # `nexus_operations.act()` refuses approval="owner" unconditionally, so an
    # owner-gated comment could never be reached through the gateway at all.
    assert OPERATIONS["task.comment"].approval == "none"


def test_every_operation_declares_its_own_boundary_and_service():
    for op in OPERATIONS.values():
        assert op.object_boundary
        assert op.service.startswith("nexus_ops_task_shared.")
        assert op.evidence


@pytest.mark.parametrize('order', ['asc', 'desc'])
def test_comment_pages_cover_equal_timestamps_without_cross_task_leak(db, task_store, monkeypatch, order):
    from core.services.nexus_ops_task_shared import read_comments
    monkeypatch.setattr(store, '_now', lambda: '2026-12-09T10:00:00Z')
    expected = [store.add_comment(side_task_id='side-open000001', principal_id='peer', body=f'Comment {i}')['comment_id'] for i in range(105)]
    store.add_comment(side_task_id='side-hidden0001', principal_id='peer', body='FOREIGN PRIVATE')
    p = {'side_task_id': 'side-open000001', 'limit': 30, 'order': order}
    seen = []
    while True:
        page = read_comments(_mandate('gpt', READ), p)
        assert page['total'] == 105 and 'FOREIGN PRIVATE' not in str(page)
        seen.extend(r['comment_id'] for r in page['comments'])
        if not page['has_more']: break
        p['cursor'] = page['next_cursor']
    assert seen == sorted(expected, reverse=order == 'desc')
    assert read_comments(_mandate('gpt', READ), {**p, 'side_task_id': 'side-hidden0001'})['status'] == 'error'
    assert read_comments(_mandate('gpt'), p)['code'] == 'DENIED'


def test_new_comment_does_not_shift_paging_and_default_order_stays(db, task_store, monkeypatch):
    from core.services.nexus_ops_task_shared import read_comments
    monkeypatch.setattr(store, '_now', lambda: '2026-12-09T10:00:00Z')
    ids = sorted(store.add_comment(side_task_id='side-open000001', principal_id='peer', body=str(i))['comment_id'] for i in range(4))
    m = _mandate('gpt', READ); p = {'side_task_id': 'side-open000001', 'limit': 2}
    assert [r['comment_id'] for r in read_comments(m, p)['comments']] == ids[:2]
    first = read_comments(m, {**p, 'order': 'desc'})
    monkeypatch.setattr(store, '_now', lambda: '2026-12-09T11:00:00Z')
    store.add_comment(side_task_id='side-open000001', principal_id='peer', body='New arrival')
    second = read_comments(m, {**p, 'order': 'desc', 'cursor': first['next_cursor']})
    assert [r['comment_id'] for r in second['comments']] == list(reversed(ids[:2]))


@pytest.mark.parametrize('extra', [{'cursor': 1}, {'cursor': 'invalid'}, {'cursor': 'x'*161}, {'order': 'SQL DESC'}])
def test_comment_page_rejects_bad_bounds(extra):
    from core.services.nexus_ops_task_shared import read_comments
    assert read_comments(_mandate('gpt', READ), {'side_task_id': 'side-open000001', **extra})['code'] == 'INVALID_PARAMS'


def test_shared_task_pages_filter_before_cursor_and_recheck_visibility(monkeypatch, task_store):
    tasks = [{'side_task_id': f'side-{i:03}', 'title': f'Task{i}', 'status': 'pending',
              'created_at': '2026-12-09T10:00:00Z', 'skjult_i_chat': i == 70} for i in range(120)]
    monkeypatch.setattr(side_tasks, '_load_all', lambda: tasks)
    m = _mandate('gpt', READ)
    first = list_shared_tasks(m, {'limit': 30})
    assert first['total'] == 119
    tasks.append({'side_task_id': 'side-new', 'title': 'New', 'status': 'pending', 'created_at': '2026-12-09T11:00:00Z'})
    tasks[89]['skjult_i_chat'] = True
    p = {'limit': 30, 'cursor': first['next_cursor']}; seen = [r['side_task_id'] for r in first['tasks']]
    while True:
        page = list_shared_tasks(m, p)
        seen.extend(r['side_task_id'] for r in page['tasks'])
        if not page['has_more']: break
        p['cursor'] = page['next_cursor']
    assert len(seen) == len(set(seen)) == 118
    assert 'side-070' not in seen and 'side-089' not in seen and 'side-new' not in seen
    assert list_shared_tasks(_mandate('gpt'), p)['code'] == 'DENIED'


@pytest.mark.parametrize('cursor', [True, '', 'null', '[1,2]', '{}', 'x'*257])
def test_shared_task_page_rejects_bad_cursor(cursor):
    assert list_shared_tasks(_mandate('gpt', READ), {'cursor': cursor})['code'] == 'INVALID_PARAMS'
