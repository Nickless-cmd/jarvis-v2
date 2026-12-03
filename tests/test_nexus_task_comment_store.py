"""Tests for nexus_task_comment_store — the comment table on its own.

The handler tests in `test_nexus_ops_task_shared.py` cover the gateway. This
file covers the store as a store: what it refuses, what it guarantees about
identity and order, and the one property the whole design rests on — that it
cannot reach `side_tasks` at all.
"""

from __future__ import annotations

import ast
import inspect

import pytest

from core.runtime import db_core
from core.services import nexus_task_comment_store as store


@pytest.fixture()
def db(tmp_path, monkeypatch):
    """Point db_core at a throwaway database AND drop the pooled connection.

    Without the close the pool hands back a connection to a PREVIOUS database
    (db_core.connect() only re-opens when conn_path differs), so a test would
    read rows it never wrote — measured as five false failures.
    """
    db_core.close_pooled_connection()
    monkeypatch.setattr(db_core, "DB_PATH", tmp_path / "jarvis.db")
    yield
    db_core.close_pooled_connection()


def test_a_comment_gets_its_own_id_and_a_server_timestamp(db):
    row = store.add_comment(side_task_id="side-a", principal_id="p1", body="hej")
    assert row["comment_id"].startswith("cmt-")
    assert row["created_at"].endswith("Z")
    assert row["principal_id"] == "p1"
    assert row["deduplicated"] is False


def test_the_caller_cannot_choose_the_id(db):
    a = store.add_comment(side_task_id="side-a", principal_id="p1", body="a")
    b = store.add_comment(side_task_id="side-a", principal_id="p1", body="b")
    assert a["comment_id"] != b["comment_id"]


def test_same_idempotency_key_returns_the_first_row(db):
    a = store.add_comment(side_task_id="side-a", principal_id="p1", body="x",
                          idempotency_key="k")
    b = store.add_comment(side_task_id="side-a", principal_id="p1", body="x",
                          idempotency_key="k")
    assert b["comment_id"] == a["comment_id"]
    assert b["deduplicated"] is True


def test_idempotency_is_per_principal_not_global(db):
    a = store.add_comment(side_task_id="side-a", principal_id="p1", body="x",
                          idempotency_key="same")
    b = store.add_comment(side_task_id="side-a", principal_id="p2", body="y",
                          idempotency_key="same")
    assert b["comment_id"] != a["comment_id"]
    assert b["deduplicated"] is False


def test_empty_key_is_not_deduplicated(db):
    a = store.add_comment(side_task_id="side-a", principal_id="p1", body="x")
    b = store.add_comment(side_task_id="side-a", principal_id="p1", body="x")
    assert a["comment_id"] != b["comment_id"]


def test_a_reply_must_name_a_comment_in_the_same_task(db):
    root = store.add_comment(side_task_id="side-a", principal_id="p1", body="rod")
    with pytest.raises(store.CommentStoreError):
        store.add_comment(side_task_id="side-b", principal_id="p1", body="svar",
                          reply_to=root["comment_id"])


def test_a_reply_may_cross_principals_but_not_tasks(db):
    """The thread is a shared discussion: Jarvis must be able to answer a peer.

    Until 3/12-2026 a reply had to come from the same principal, which made the
    channel one-way — an external collaborator could write, and Jarvis could not
    answer in-thread. Only the boundary that still matters is kept: the parent
    must live in the SAME task.
    """
    root = store.add_comment(side_task_id="side-a", principal_id="p1", body="rod")
    reply = store.add_comment(side_task_id="side-a", principal_id="p2", body="svar",
                              reply_to=root["comment_id"])
    assert reply["reply_to"] == root["comment_id"]
    assert reply["principal_id"] == "p2"


def test_unknown_kind_is_refused(db):
    with pytest.raises(store.CommentStoreError):
        store.add_comment(side_task_id="side-a", principal_id="p1", body="x",
                          kind="instruks")


def test_empty_body_is_refused(db):
    with pytest.raises(store.CommentStoreError):
        store.add_comment(side_task_id="side-a", principal_id="p1", body="   ")


def test_too_many_evidence_refs_is_refused(db):
    with pytest.raises(store.CommentStoreError):
        store.add_comment(side_task_id="side-a", principal_id="p1", body="x",
                          evidence_refs=[f"ref-{i}" for i in range(store.MAX_EVIDENCE_REFS + 1)])


def test_evidence_refs_round_trip_as_a_list(db):
    row = store.add_comment(side_task_id="side-a", principal_id="p1", body="x",
                            evidence_refs=["commit:abc", "test:ok"])
    assert row["evidence_refs"] == ["commit:abc", "test:ok"]


def test_list_is_ordered_oldest_first(db):
    first = store.add_comment(side_task_id="side-a", principal_id="p1", body="1")
    second = store.add_comment(side_task_id="side-a", principal_id="p1", body="2")
    ids = [c["comment_id"] for c in store.list_comments("side-a")]
    assert ids == [first["comment_id"], second["comment_id"]]


def test_list_covers_every_principal_on_that_task(db):
    store.add_comment(side_task_id="side-a", principal_id="p1", body="a")
    store.add_comment(side_task_id="side-a", principal_id="p2", body="b")
    assert len(store.list_comments("side-a")) == 2


def test_list_never_crosses_the_task_boundary(db):
    store.add_comment(side_task_id="side-a", principal_id="p1", body="a")
    store.add_comment(side_task_id="side-b", principal_id="p1", body="b")
    assert len(store.list_comments("side-a")) == 1


def test_get_comment_is_principal_scoped(db):
    row = store.add_comment(side_task_id="side-a", principal_id="p1", body="x")
    assert store.get_comment("p1", row["comment_id"]) is not None
    assert store.get_comment("p2", row["comment_id"]) is None


def test_count_matches_the_rows(db):
    store.add_comment(side_task_id="side-a", principal_id="p1", body="1")
    store.add_comment(side_task_id="side-a", principal_id="p1", body="2")
    assert store.count_comments("side-a") == 2


def test_the_store_cannot_reach_side_tasks():
    """The structural guarantee: no import of the task module in the store.

    Checked on the IMPORT NODES of the AST, not on the source text — the module
    docstring legitimately mentions the task module when explaining why it is
    not imported, and a text match would fail on that explanation rather than
    on the thing it is meant to guard.
    """
    tree = ast.parse(inspect.getsource(store))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module or "")
            imported.update(f"{node.module}.{a.name}" for a in node.names)
    offenders = {m for m in imported if m.split(".")[-1] == "side_tasks"}
    assert not offenders, (
        "kommentar-lageret må ikke kunne nå opgave-recorden — så er grænsen en regel, ikke en struktur"
    )
