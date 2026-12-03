"""Tests for nexus_ops_review + nexus_review_store: isolation, gate, persistence."""
from __future__ import annotations

import pytest

from core.runtime import db_core
from core.services import nexus_review_store as store
from core.services.nexus_ops_review import OPERATIONS, OperationRefused

READ, SUBMIT = "nexus.review.read", "nexus.review.submit"


def _m(pid, *caps):
    return {"principal_id": pid, "state": "active", "capabilities": frozenset(caps)}


@pytest.fixture()
def db(monkeypatch, tmp_path):
    db_core.close_pooled_connection()
    monkeypatch.setattr(db_core, "DB_PATH", tmp_path / "t.db")
    yield
    db_core.close_pooled_connection()


def _mk(pid="alice"):
    return store.create_review(principal_id=pid, requested_by="jarvis",
                               target_kind="commit", target_ref="abc123", base_commit="def456")


def test_operations_have_handlers_and_service_names():
    assert set(OPERATIONS) == {"review.list", "review.read", "review.submit"}
    for op in OPERATIONS.values():
        assert op.load is not None and op.status == "implemented"
        assert op.service.startswith("nexus_ops_review.")


def test_principal_isolation(db):
    mine, theirs = _mk("alice"), _mk("bob")
    out = OPERATIONS["review.list"].load(_m("alice", READ), {})
    assert [r["review_id"] for r in out["reviews"]] == [mine["review_id"]]
    foreign = OPERATIONS["review.read"].load(_m("alice", READ), {"review_id": theirs["review_id"]})
    assert foreign["found"] is False
    assert OPERATIONS["review.read"].load(_m("alice", READ), {"review_id": mine["review_id"]})["found"]
    with pytest.raises(OperationRefused):
        OPERATIONS["review.submit"].load(
            _m("alice", SUBMIT), {"review_id": theirs["review_id"], "verdict": "accepted", "rationale": "x"})
    assert store.get_review("bob", theirs["review_id"])["status"] == "requested"


@pytest.mark.parametrize("op_id,cap", [("review.list", SUBMIT), ("review.read", SUBMIT),
                                       ("review.submit", READ)])
def test_capability_gate(db, op_id, cap):
    r = _mk()
    with pytest.raises(OperationRefused):
        OPERATIONS[op_id].load(_m("alice", cap), {"review_id": r["review_id"], "verdict": "accepted", "rationale": "x"})
    with pytest.raises(OperationRefused):
        OPERATIONS[op_id].load(None, {})


def test_submit_persists(db):
    r = _mk()
    out = OPERATIONS["review.submit"].load(
        _m("alice", SUBMIT), {"review_id": r["review_id"], "verdict": "accepted", "rationale": "looks right"})
    assert out["review"]["status"] == "decided"
    stored = store.get_review("alice", r["review_id"])
    assert (stored["decision"], stored["rationale"]) == ("accepted", "looks right")
    assert stored["decided_at"]
    with pytest.raises(OperationRefused):  # no second verdict
        OPERATIONS["review.submit"].load(
            _m("alice", SUBMIT), {"review_id": r["review_id"], "verdict": "rejected", "rationale": "y"})


def test_submit_validation(db):
    r = _mk()
    for params in ({"review_id": r["review_id"], "verdict": "maybe", "rationale": "x"},
                   {"review_id": r["review_id"], "verdict": "accepted", "rationale": " "},
                   {"verdict": "accepted", "rationale": "x"}):
        with pytest.raises(OperationRefused):
            OPERATIONS["review.submit"].load(_m("alice", SUBMIT), params)
    assert store.get_review("alice", r["review_id"])["status"] == "requested"


def test_lifecycle_claim(db):
    r = _mk()
    assert store.claim_review("alice", r["review_id"])["status"] == "claimed"
    assert store.decide_review("alice", r["review_id"], "rejected", "no")["status"] == "decided"
    with pytest.raises(store.ReviewStoreError):
        store.claim_review("alice", r["review_id"])
    with pytest.raises(store.ReviewStoreError):
        store.claim_review("bob", r["review_id"])
