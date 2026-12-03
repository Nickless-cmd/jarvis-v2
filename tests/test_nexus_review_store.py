"""Tests for ``nexus_review_store``: the authoritative review store.

The store is the reason `review.list`/`review.read`/`review.submit` could be
built at all: measured 3/12-2026, the house had capabilities and a message type
but no authoritative place a review could live, so the three operations were
`declared` rather than backed by a constructed projection. These tests pin the
store's own contract — persistence, lifecycle, and principal isolation — rather
than the handlers that sit on top of it.
"""
from __future__ import annotations

import pytest

from core.runtime import db_core
from core.services import nexus_review_store as store


@pytest.fixture()
def db(monkeypatch, tmp_path):
    db_core.close_pooled_connection()
    monkeypatch.setattr(db_core, "DB_PATH", tmp_path / "review_store.db")
    yield
    db_core.close_pooled_connection()


def _create(principal="alice", **over):
    kwargs = {"principal_id": principal, "requested_by": "jarvis",
              "target_kind": "commit", "target_ref": "abc123", "base_commit": "def456"}
    kwargs.update(over)
    return store.create_review(**kwargs)


def test_create_persists_a_requested_review(db):
    review = _create()
    assert review["status"] == "requested"
    assert review["decision"] == ""
    assert review["decided_at"] == ""
    assert review["base_commit"] == "def456"
    assert store.get_review("alice", review["review_id"]) == review


def test_a_foreign_review_answers_like_an_unknown_one(db):
    mine, theirs = _create("alice"), _create("bob")
    assert store.get_review("alice", theirs["review_id"]) is None
    assert store.get_review("alice", mine["review_id"]) is not None
    assert store.get_review("alice", "rev-does-not-exist") is None


def test_list_is_scoped_to_the_principal(db):
    mine = _create("alice")
    _create("bob")
    listed = store.list_reviews("alice")
    assert [r["review_id"] for r in listed] == [mine["review_id"]]


def test_list_filters_on_status(db):
    requested = _create("alice")
    claimed = _create("alice")
    store.claim_review("alice", claimed["review_id"])

    assert [r["review_id"] for r in store.list_reviews("alice", status="requested")] == [
        requested["review_id"]]
    assert [r["review_id"] for r in store.list_reviews("alice", status="claimed")] == [
        claimed["review_id"]]


def test_lifecycle_requested_claimed_decided(db):
    review = _create()
    assert store.claim_review("alice", review["review_id"])["status"] == "claimed"
    decided = store.decide_review("alice", review["review_id"], "accepted", "looks right")
    assert decided["status"] == "decided"
    assert decided["decision"] == "accepted"
    assert decided["rationale"] == "looks right"
    assert decided["decided_at"]


def test_a_decided_review_cannot_be_decided_twice(db):
    review = _create()
    store.decide_review("alice", review["review_id"], "rejected", "no")
    with pytest.raises(store.ReviewStoreError):
        store.decide_review("alice", review["review_id"], "accepted", "yes")
    assert store.get_review("alice", review["review_id"])["decision"] == "rejected"


def test_a_decided_review_cannot_be_claimed(db):
    review = _create()
    store.decide_review("alice", review["review_id"], "accepted", "ok")
    with pytest.raises(store.ReviewStoreError):
        store.claim_review("alice", review["review_id"])


def test_claiming_and_deciding_a_foreign_review_is_refused(db):
    review = _create("bob")
    with pytest.raises(store.ReviewStoreError):
        store.claim_review("alice", review["review_id"])
    with pytest.raises(store.ReviewStoreError):
        store.decide_review("alice", review["review_id"], "accepted", "x")
    assert store.get_review("bob", review["review_id"])["status"] == "requested"


@pytest.mark.parametrize("over", [
    {"principal_id": ""},
    {"requested_by": ""},
    {"target_ref": ""},
    {"target_kind": "bogus"},
])
def test_invalid_input_is_refused(db, over):
    with pytest.raises(store.ReviewStoreError):
        _create(**over)


@pytest.mark.parametrize("decision", ["maybe", "", "APPROVE", "approve", "reject"])
def test_only_known_decisions_are_accepted(db, decision):
    review = _create()
    with pytest.raises(store.ReviewStoreError):
        store.decide_review("alice", review["review_id"], decision, "x")


def test_a_decision_needs_a_rationale(db):
    review = _create()
    with pytest.raises(store.ReviewStoreError):
        store.decide_review("alice", review["review_id"], "accepted", "   ")
    with pytest.raises(store.ReviewStoreError):
        store.decide_review("alice", review["review_id"], "accepted", "x" * (store.MAX_RATIONALE + 1))
    assert store.get_review("alice", review["review_id"])["status"] == "requested"


@pytest.mark.parametrize("decision", list(store.DECISIONS))
def test_all_five_section19_outcomes_are_accepted(db, decision):
    review = store.create_review(principal_id="alice", requested_by="jarvis",
                                 target_kind="commit", target_ref="abc")
    assert store.decide_review("alice", review["review_id"], decision, "why")["decision"] == decision


def test_domain_is_exactly_section19():
    assert set(store.DECISIONS) == {"accepted", "changes_requested", "rejected",
                                    "insufficient_evidence", "blocked"}


@pytest.mark.parametrize("decision", ["insufficient_evidence", "blocked"])
def test_undecided_outcomes_are_never_positive(db, decision):
    assert decision not in store.POSITIVE_DECISIONS
    assert store.POSITIVE_DECISIONS == {"accepted"}
    review = store.create_review(principal_id="alice", requested_by="jarvis",
                                 target_kind="commit", target_ref="abc")
    row = store.decide_review("alice", review["review_id"], decision, "cannot decide")
    assert row["status"] == "decided" and row["decision"] not in store.POSITIVE_DECISIONS
