"""Durable routine delivery and lease transitions."""
import sqlite3

import pytest

import core.runtime.db_routines  # noqa: F401  (facade must load first)
from core.runtime import db_routine_delivery as delivery
from core.runtime import db_routines as facade


class _Ctx:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self.conn

    def __exit__(self, *a):
        return False


@pytest.fixture()
def db(monkeypatch):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE routine_runs (run_id TEXT PRIMARY KEY, owner_user_id TEXT)")
    conn.execute(
        "CREATE TABLE routine_deliveries (delivery_id TEXT PRIMARY KEY, run_id TEXT,"
        " owner_user_id TEXT, channel TEXT, status TEXT, payload_enc BLOB, receipt_enc BLOB,"
        " retry_count INTEGER DEFAULT 0, next_attempt_at TEXT, lease_holder TEXT,"
        " lease_generation INTEGER DEFAULT 0, created_at TEXT, updated_at TEXT,"
        " UNIQUE(run_id, channel))"
    )
    conn.execute("INSERT INTO routine_runs VALUES ('run-1','owner-1')")
    conn.commit()
    monkeypatch.setattr(facade, "connect", lambda: _Ctx(conn))
    monkeypatch.setattr(facade, "_ensure_tables", lambda c: None)
    monkeypatch.setattr(facade, "_now", lambda: "2026-12-16T08:00:00+00:00")
    counter = {"n": 0}

    def _id(prefix):
        counter["n"] += 1
        return f"{prefix}-{counter['n']}"

    monkeypatch.setattr(facade, "_id", _id)
    monkeypatch.setattr(facade, "seal", lambda owner, payload: b"sealed:" + bytes(payload))
    return conn


def test_create_delivery_seals_the_payload(db):
    row = delivery.create_delivery(run_id="run-1", channel="inbox", payload=b"hi")
    assert row["status"] == "pending"
    assert row["owner_user_id"] == "owner-1"
    assert row["payload_enc"] == b"sealed:hi"


def test_create_delivery_is_idempotent_per_run_and_channel(db):
    first = delivery.create_delivery(run_id="run-1", channel="inbox", payload=b"hi")
    again = delivery.create_delivery(run_id="run-1", channel="inbox", payload=b"other")
    assert again["delivery_id"] == first["delivery_id"]
    assert db.execute("SELECT COUNT(*) FROM routine_deliveries").fetchone()[0] == 1


def test_create_delivery_refuses_an_unknown_run(db):
    with pytest.raises(KeyError):
        delivery.create_delivery(run_id="nope", channel="inbox")


def test_claim_requires_a_holder(db):
    with pytest.raises(ValueError, match="holder is required"):
        delivery.claim_delivery_for_run("run-1", holder="  ")


def test_claim_returns_none_when_nothing_is_queued(db):
    assert delivery.claim_delivery_for_run("run-1", holder="h1") is None


def test_claim_marks_the_row_claimed_and_bumps_the_lease(db):
    delivery.create_delivery(run_id="run-1", channel="inbox")
    claimed = delivery.claim_delivery_for_run("run-1", holder="h1")
    assert claimed["status"] == "claimed"
    assert claimed["lease_holder"] == "h1"
    assert claimed["lease_generation"] == 1


def test_same_holder_reclaims_without_a_new_lease(db):
    delivery.create_delivery(run_id="run-1", channel="inbox")
    first = delivery.claim_delivery_for_run("run-1", holder="h1")
    again = delivery.claim_delivery_for_run("run-1", holder="h1")
    assert again["lease_generation"] == first["lease_generation"]


def test_another_holder_cannot_take_a_claimed_row(db):
    delivery.create_delivery(run_id="run-1", channel="inbox")
    delivery.claim_delivery_for_run("run-1", holder="h1")
    assert delivery.claim_delivery_for_run("run-1", holder="h2") is None


def test_settle_rejects_an_unknown_outcome(db):
    with pytest.raises(ValueError, match="invalid delivery outcome"):
        delivery.settle_delivery("d1", holder="h1", outcome="maybe")


def test_settle_rejects_a_stale_lease(db):
    row = delivery.create_delivery(run_id="run-1", channel="inbox")
    with pytest.raises(ValueError, match="stale delivery lease"):
        delivery.settle_delivery(row["delivery_id"], holder="h1", outcome="delivered")


def test_settle_delivered_clears_the_lease_and_seals_the_receipt(db):
    row = delivery.create_delivery(run_id="run-1", channel="inbox")
    delivery.claim_delivery_for_run("run-1", holder="h1")
    settled = delivery.settle_delivery(row["delivery_id"], holder="h1",
                                       outcome="delivered", receipt=b"ok")
    assert settled["status"] == "delivered"
    assert settled["lease_holder"] is None
    assert settled["next_attempt_at"] is None
    assert settled["receipt_enc"] == b"sealed:ok"


def test_settle_retry_counts_and_schedules_the_next_attempt(db):
    row = delivery.create_delivery(run_id="run-1", channel="inbox")
    delivery.claim_delivery_for_run("run-1", holder="h1")
    settled = delivery.settle_delivery(row["delivery_id"], holder="h1", outcome="retry",
                                       next_attempt_at="2026-12-16T09:00:00+00:00")
    assert settled["status"] == "retry"
    assert settled["retry_count"] == 1
    assert settled["next_attempt_at"] == "2026-12-16T09:00:00+00:00"


def test_settle_refuses_an_unknown_delivery(db):
    with pytest.raises(KeyError):
        delivery.settle_delivery("nope", holder="h1", outcome="delivered")


def test_claim_next_delivery_requires_a_holder(db):
    with pytest.raises(ValueError, match="holder is required"):
        delivery.claim_next_delivery(holder="")


def test_claim_next_delivery_returns_none_when_nothing_is_due(db):
    assert delivery.claim_next_delivery(holder="h1") is None


def test_claim_next_delivery_claims_the_oldest_due_row(db):
    row = delivery.create_delivery(run_id="run-1", channel="inbox")
    claimed = delivery.claim_next_delivery(holder="h1")
    assert claimed["delivery_id"] == row["delivery_id"]
    assert claimed["status"] == "claimed"
