"""Nexus MCP Events: redelivery, the delivery pause, the per-attempt log and the subscription lifecycle journal."""
from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from core.services.nexus_events import outbox, subscriptions

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nexus_events_support import PUBLIC, T0, Receiver, _queued, isolated_state, payload, subscribe  # noqa: E402,F401

ZERO = {"delivered": 0, "retry": 0, "dead": 0, "dropped": 0, "superseded": 0}


def _event_id():
    return next(iter(outbox._load().values()))["event_id"]


def test_a_redelivery_sends_the_same_event_id_and_the_same_body_again_and_keeps_the_history():
    rx = _queued()
    assert outbox.dispatch_due(post=rx, resolver=PUBLIC, now=T0)["delivered"] == 1
    eid = _event_id()
    assert outbox.request_redelivery(eid, now=T0 + 10) == {"status": "queued", "event_id": eid, "rows": 1}
    assert outbox.dispatch_due(post=rx, resolver=PUBLIC, now=T0 + 11)["delivered"] == 1
    first, second = rx.deliveries
    assert first["body"] == second["body"] and first["payload"]["eventId"] == second["payload"]["eventId"] == eid
    assert first["headers"]["webhook-id"] == second["headers"]["webhook-id"]
    assert first["headers"]["webhook-signature"] != second["headers"]["webhook-signature"] or first["headers"]["webhook-timestamp"] == second["headers"]["webhook-timestamp"]
    (row,) = outbox.rows_for_event(eid)
    assert (row["state"], row["redeliveries"]) == ("delivered", 1)
    assert [e["note"] if "note" in e else e["state"] for e in row["log"]] == ["delivered", "redelivery_requested", "delivered"]


def test_only_a_delivered_event_can_be_redelivered_and_an_unknown_one_is_reported():
    rx = _queued(Receiver(status=503))
    assert outbox.dispatch_due(post=rx, resolver=PUBLIC, now=T0)["retry"] == 1
    assert outbox.request_redelivery(_event_id(), now=T0 + 1) == {"status": "not_delivered", "event_id": _event_id(), "rows": 0}
    assert outbox.request_redelivery("evt_missing") == {"status": "unknown_event", "event_id": "evt_missing"}


def test_every_attempt_is_logged_with_its_status_and_error():
    rx = _queued(Receiver(status=503))
    outbox.dispatch_due(post=rx, resolver=PUBLIC, now=T0)
    rx.status = 200
    outbox.dispatch_due(post=rx, resolver=PUBLIC, now=T0 + outbox.BACKOFF_SECONDS[0] + 1)
    (row,) = outbox.rows_for_event(_event_id())
    assert [(e["state"], e["attempt"], e["http_status"]) for e in row["log"]] == [("pending", 1, 503), ("delivered", 2, 200)]


def test_the_lifecycle_journal_records_creation_refresh_unsubscribe_and_expiry_without_a_secret():
    from nexus_events_support import SECRET, URL
    sid = subscribe(Receiver())["id"]
    assert subscribe(Receiver())["id"] == sid                                # a refresh keeps the id
    journal = subscriptions.lifecycle(sid)
    assert [e["kind"] for e in journal] == ["created", "refreshed"] and {e["subscription_id"] for e in journal} == {sid}
    later = datetime.now(UTC) + timedelta(hours=2)                           # ttl was one hour
    assert subscriptions.record_expiries(now=later) == 1 and subscriptions.record_expiries(now=later) == 0   # once, not per tick
    assert subscriptions.lifecycle(sid)[-1]["kind"] == "expired"
    text = repr(subscriptions.lifecycle()) + repr(subscriptions.summary()["lifecycle"])
    assert SECRET not in text and URL not in text
    subscriptions.remove(sid)
    assert subscriptions.lifecycle(sid)[-1]["kind"] == "removed"


def test_a_refresh_after_an_expiry_is_journaled_as_a_refresh_with_the_same_id_and_a_later_deadline():
    sid = subscribe(Receiver())["id"]
    first = subscriptions.get(sid)["refresh_before"]
    subscriptions.record_expiries(now=datetime.now(UTC) + timedelta(hours=2))
    assert subscribe(Receiver(), ttlMs=7_200_000)["id"] == sid
    kinds = [e["kind"] for e in subscriptions.lifecycle(sid)]
    assert kinds == ["created", "expired", "refreshed"] and subscriptions.get(sid)["refresh_before"] > first
