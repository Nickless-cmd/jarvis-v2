"""Nexus MCP Events: durable delivery with retry, de-duplication and revocation."""
from __future__ import annotations

import sys
from pathlib import Path

import json

import pytest

from core.services import nexus_collaboration as nx
from core.services.nexus_events import outbox, subscriptions
sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/ is not a package: share the fixtures by path
from nexus_events_support import (  # noqa: E402,F401  (isolated_state is an autouse fixture)
    INTERNAL, OTHER_SECRET, PUBLIC, SECRET, T0, URL, Receiver, _queued, isolated_state, mandate, params, payload, subscribe)


def test_a_delivery_is_signed_verifiable_and_carries_the_event_id_and_subscription_id():
    rx = _queued()
    assert outbox.dispatch_due(post=rx, resolver=PUBLIC, now=T0) == {"delivered": 1, "retry": 0, "dead": 0, "dropped": 0}
    d = rx.deliveries[0]
    assert d["verified"] is True
    body = d["payload"]
    assert set(body) == {"eventId", "name", "timestamp", "data", "cursor"} and body["cursor"] is None
    assert (body["name"], body["data"]["correlation_id"]) == ("nexus.message.created", "cor_1")
    assert d["headers"]["webhook-id"] == body["eventId"]
    assert d["headers"]["X-MCP-Subscription-Id"].startswith("sub_")
    assert next(iter(outbox._load().values()))["state"] == "delivered"
    assert outbox.dispatch_due(post=rx, resolver=PUBLIC, now=T0 + 1) == {"delivered": 0, "retry": 0, "dead": 0, "dropped": 0}


def test_a_transient_failure_is_retried_with_backoff_the_same_event_id_identical_bytes_and_a_fresh_signature():
    rx = _queued(Receiver(status=503))
    times = [T0]
    for attempt in range(3):
        assert outbox.dispatch_due(post=rx, resolver=PUBLIC, now=times[-1])["retry"] == 1
        times.append(times[-1] + outbox.BACKOFF_SECONDS[attempt])
    assert outbox.dispatch_due(post=rx, resolver=PUBLIC, now=times[0] + 1)["retry"] == 0  # not due yet: backoff holds
    rx.status = 200
    assert outbox.dispatch_due(post=rx, resolver=PUBLIC, now=times[-1])["delivered"] == 1
    sent = rx.deliveries
    assert len(sent) == 4 and all(c["verified"] for c in sent)
    assert len({c["headers"]["webhook-id"] for c in sent}) == 1 and len({c["body"] for c in sent}) == 1
    assert len({c["headers"]["webhook-signature"] for c in sent}) == 4
    row = next(iter(outbox._load().values()))
    assert (row["state"], row["attempts"]) == ("delivered", 4)


def test_after_the_bounded_number_of_attempts_a_record_is_dead_and_kept_for_inspection():
    rx = _queued(Receiver(status=500), ttlMs=subscriptions.MAX_TTL_MS)
    clock = T0
    for attempt in range(outbox.MAX_ATTEMPTS):
        outbox.dispatch_due(post=rx, resolver=PUBLIC, now=clock)
        clock += outbox.BACKOFF_SECONDS[attempt] + 1  # exactly what the schedule asks for, inside the subscription's life
    row = next(iter(outbox._load().values()))
    assert (row["state"], row["attempts"], row["last_status"], row["last_error"]) == ("dead", 6, 500, "http_500")
    assert len(rx.deliveries) == 6 and outbox.dispatch_due(post=rx, resolver=PUBLIC, now=clock)["delivered"] == 0


@pytest.mark.parametrize("status, state, subscription_survives", [(410, "dead", False), (413, "dead", True)])
def test_permanent_responses_are_never_retried(status, state, subscription_survives):
    rx = _queued(Receiver(status=status))
    assert outbox.dispatch_due(post=rx, resolver=PUBLIC, now=T0)["dead"] == 1
    assert outbox.dispatch_due(post=rx, resolver=PUBLIC, now=T0 + 10**6)["dead"] == 0 and len(rx.deliveries) == 1
    assert next(iter(outbox._load().values()))["state"] == state
    assert bool(subscriptions._load()) is subscription_survives


@pytest.mark.parametrize("status, raises", [(302, None), (301, None), (404, None), (None, ConnectionResetError())])
def test_redirects_client_errors_and_network_failures_are_retried_not_followed_and_not_final(status, raises):
    rx = _queued(Receiver(status=status or 200))
    if raises:
        rx.raises = None
        rx.calls.clear()
        original = rx.__call__

        def flaky(target, headers, body, _o=original):
            if json.loads(body).get("type") == "verification":
                return _o(target, headers, body)
            raise raises
        assert outbox.dispatch_due(post=flaky, resolver=PUBLIC, now=T0)["retry"] == 1
    else:
        assert outbox.dispatch_due(post=rx, resolver=PUBLIC, now=T0)["retry"] == 1
    assert next(iter(outbox._load().values()))["state"] == "pending"


def test_a_principal_revoked_after_subscribing_gets_nothing_and_loses_the_subscription(monkeypatch):
    rx = _queued()
    nx.revoke_principal("external:chatgpt", reason="test")
    before = len(rx.calls)
    assert outbox.dispatch_due(post=rx, resolver=PUBLIC, now=T0)["dropped"] == 1
    assert len(rx.calls) == before and subscriptions._load() == {}
    assert next(iter(outbox._load().values()))["last_error"] == "principal_revoked"


def test_the_callback_is_revalidated_at_delivery_so_a_name_that_now_resolves_internally_is_not_trusted():
    rx = _queued()
    before = len(rx.calls)
    assert outbox.dispatch_due(post=rx, resolver=INTERNAL, now=T0)["retry"] == 1
    assert len(rx.calls) == before
    assert next(iter(outbox._load().values()))["last_error"] == "callback_refused:address_not_public"


def test_a_subscription_that_expired_before_delivery_is_dropped():
    rx = _queued(ttlMs=60_000)
    assert outbox.dispatch_due(post=rx, resolver=PUBLIC, now=T0 + 10**9)["dropped"] == 1
    assert len(rx.deliveries) == 0


def test_snapshot_counts_states_without_exposing_bodies_or_secrets():
    rx = _queued()
    outbox.dispatch_due(post=rx, resolver=PUBLIC, now=T0)
    snap = outbox.snapshot()
    assert snap["total"] == 1 and snap["by_state"] == {"delivered": 1} and snap["oldest_pending_at"] is None
    assert SECRET not in json.dumps(snap) and "cor_1" not in json.dumps(snap)
