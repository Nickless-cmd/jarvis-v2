"""Nexus MCP Events: durable delivery with retry, de-duplication and revocation."""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import pytest

from core.services import nexus_collaboration as nx
from core.services.nexus_events import emit, outbox, subscriptions
sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/ is not a package: share the fixtures by path
from nexus_events_support import (  # noqa: E402,F401  (isolated_state is an autouse fixture)
    INTERNAL, OTHER_SECRET, PUBLIC, SECRET, T0, URL, Receiver, _queued, isolated_state, mandate, params, payload, subscribe)


def test_a_delivery_is_signed_verifiable_and_carries_the_event_id_and_subscription_id():
    rx = _queued()
    assert outbox.dispatch_due(post=rx, resolver=PUBLIC, now=T0) == {"delivered": 1, "retry": 0, "dead": 0, "dropped": 0, "superseded": 0}
    d = rx.deliveries[0]
    assert d["verified"] is True
    body = d["payload"]
    assert set(body) == {"eventId", "name", "timestamp", "data", "cursor"} and body["cursor"] is None
    assert (body["name"], body["data"]["correlation_id"]) == ("nexus.message.created", "cor_1")
    assert d["headers"]["webhook-id"] == body["eventId"]
    assert d["headers"]["X-MCP-Subscription-Id"].startswith("sub_")
    assert next(iter(outbox._load().values()))["state"] == "delivered"
    assert outbox.dispatch_due(post=rx, resolver=PUBLIC, now=T0 + 1) == {"delivered": 0, "retry": 0, "dead": 0, "dropped": 0, "superseded": 0}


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


# --------------------------------------------------------------------- leases, crashes and concurrent dispatchers
# Measured 3/12-2026 on the earlier shape (read a due row, deliver, write): 4 concurrent dispatchers made 148
# deliveries of 37 events. At-least-once is the contract; avoidable duplicates are a defect.

def _events(n):
    subscribe(arguments={})
    for i in range(n):
        emit.emit("nexus.message.created", "external:chatgpt", payload(message_id=f"m{i}"), dedupe_key=f"e{i}", now=T0)


def test_concurrent_dispatchers_in_separate_processes_deliver_each_event_exactly_once(tmp_path, monkeypatch):
    import multiprocessing

    _events(20)
    real_load = outbox._load

    def slow_load():  # widen the claim window so a missing lock always shows (mutation-checked)
        data = real_load()
        time.sleep(0.01)
        return data
    monkeypatch.setattr(outbox, "_load", slow_load)
    log = tmp_path / "delivered.log"

    def counting_post(target, headers, body):
        time.sleep(0.02)  # a real delivery takes time: this is the window the old shape lost in
        with open(log, "a") as handle:
            handle.write(headers["webhook-id"] + "\n")
        return 200, b""

    def dispatcher(i):
        outbox.dispatch_due(post=counting_post, resolver=PUBLIC, limit=100)
    ctx = multiprocessing.get_context("fork")
    procs = [ctx.Process(target=dispatcher, args=(i,)) for i in range(4)]
    [p.start() for p in procs]
    [p.join(timeout=60) for p in procs]
    ids = log.read_text().split()
    assert len(ids) == 20 and len(set(ids)) == 20, f"{len(ids)} deliveries of {len(set(ids))} events"
    assert {r["state"] for r in outbox._load().values()} == {"delivered"}


def test_a_live_lease_hides_the_row_from_every_other_dispatcher_and_an_expired_one_does_not():
    _events(1)
    first = outbox.claim_due(owner="a", now=T0)
    assert len(first) == 1 and first[0]["attempts"] == 1
    assert outbox.claim_due(owner="b", now=T0 + 1) == []                              # still leased
    assert outbox.claim_due(owner="b", now=T0 + outbox.LEASE_SECONDS - 1) == []
    again = outbox.claim_due(owner="b", now=T0 + outbox.LEASE_SECONDS + 1)           # lease over: recoverable
    assert len(again) == 1 and again[0]["attempts"] == 2 and again[0]["event_id"] == first[0]["event_id"]


def test_a_dispatcher_that_dies_mid_delivery_leaves_a_row_another_recovers_with_the_same_event_identity():
    import multiprocessing

    rx = Receiver()
    subscribe(rx, arguments={})
    emit.emit("nexus.message.created", "external:chatgpt", payload(), dedupe_key="crash", now=T0)
    before = next(iter(outbox._load().values()))

    def dies_after_claiming(i):
        outbox.claim_due(owner="doomed", now=T0)
        os._exit(0)  # the process vanishes between the claim and any outcome being recorded
    ctx = multiprocessing.get_context("fork")
    child = ctx.Process(target=dies_after_claiming, args=(0,))
    child.start()
    child.join(timeout=30)

    assert outbox.dispatch_due(post=rx, resolver=PUBLIC, now=T0 + 5)["delivered"] == 0   # the dead one's lease still holds
    assert outbox.dispatch_due(post=rx, resolver=PUBLIC, now=T0 + outbox.LEASE_SECONDS + 1)["delivered"] == 1
    after = next(iter(outbox._load().values()))
    assert (after["event_id"], after["body"], after["state"], after["attempts"]) == (before["event_id"], before["body"], "delivered", 2)
    assert rx.deliveries[-1]["headers"]["webhook-id"] == before["event_id"] and rx.deliveries[-1]["verified"] is True


def test_a_slow_dispatcher_whose_lease_was_taken_over_cannot_overwrite_the_recovered_outcome():
    rx = Receiver()
    subscribe(rx, arguments={})
    emit.emit("nexus.message.created", "external:chatgpt", payload(), dedupe_key="slow", now=T0)
    slow = outbox.claim_due(owner="slow", now=T0)[0]
    later = T0 + outbox.LEASE_SECONDS + 1
    assert outbox.dispatch_due(post=rx, resolver=PUBLIC, now=later, owner="fast")["delivered"] == 1
    failing = Receiver(status=500)
    # The late result was NOT recorded, so it is reported as superseded and never as the "retry" it computed.
    assert outbox.deliver_claimed(slow, "slow", post=failing, resolver=PUBLIC, now=later + 1) == "superseded"
    row = next(iter(outbox._load().values()))
    assert (row["state"], row["last_status"], row["claimed_by"]) == ("delivered", 200, "")   # the late "500" was discarded


def test_a_row_that_keeps_killing_its_dispatchers_ends_dead_instead_of_looping_for_ever():
    _events(1)
    clock = T0
    for _ in range(outbox.MAX_ATTEMPTS):
        assert len(outbox.claim_due(owner="doomed", now=clock)) == 1
        clock += outbox.LEASE_SECONDS + 1
    assert outbox.claim_due(owner="doomed", now=clock) == []
    row = next(iter(outbox._load().values()))
    assert (row["state"], row["last_error"], row["attempts"]) == ("dead", "attempts_exhausted", outbox.MAX_ATTEMPTS)


def test_the_snapshot_counts_live_leases():
    _events(2)
    outbox.claim_due(owner="a", now=time.time(), limit=1)
    assert outbox.snapshot()["leased"] == 1


# ----------------------------------------------- measured 3/12-2026 (GPT's static observations, reproduced first)

def test_slow_callbacks_never_let_a_row_expire_before_it_is_delivered_because_rows_are_claimed_one_at_a_time():
    """20 rows, 10 s per delivery = 200 s, longer than the 120 s lease. Claiming all 20 up front let a second dispatcher
    take 8 of them before the first reached them. Claimed just-in-time, a row's lease starts when its delivery does."""
    _events(20)
    clock = [T0]
    delivered: list[str] = []

    def post_b(target, headers, body):
        delivered.append(headers["webhook-id"])
        clock[0] += 10.0
        return 200, b""

    def post_a(target, headers, body):
        delivered.append(headers["webhook-id"])
        clock[0] += 10.0
        # While A is busy with THIS row, the other dispatcher looks for work at the current (virtual) time.
        outbox.dispatch_due(post=post_b, resolver=PUBLIC, clock=lambda: clock[0], limit=1, owner="B")
        return 200, b""
    tally = outbox.dispatch_due(post=post_a, resolver=PUBLIC, clock=lambda: clock[0], limit=20, owner="A")
    assert clock[0] - T0 > outbox.LEASE_SECONDS                          # the run really outlasted one lease (200 s against 120 s)
    assert len(delivered) == len(set(delivered)), "an event was delivered twice"
    assert {r["state"] for r in outbox._load().values()} <= {"delivered", "pending"}
    assert tally["superseded"] == 0 and tally["delivered"] >= 1


def test_a_claim_covers_exactly_one_row_so_its_lease_cannot_be_used_up_by_the_rows_before_it():
    _events(5)
    seen = []

    def recording_post(target, headers, body):
        leased = [r for r in outbox._load().values() if r["state"] == "pending" and r["lease_until"] > 0]
        seen.append(len(leased))
        return 200, b""
    outbox.dispatch_due(post=recording_post, resolver=PUBLIC, now=T0, limit=5)
    assert seen == [1, 1, 1, 1, 1]                                       # never more than the row being delivered right now


def test_a_result_that_was_taken_over_is_superseded_and_is_not_counted_as_delivered():
    rx = Receiver()
    subscribe(rx, arguments={})
    emit.emit("nexus.message.created", "external:chatgpt", payload(), dedupe_key="taken", now=T0)
    clock = [T0]

    def slow_post_that_lets_another_dispatcher_recover_the_row(target, headers, body):
        clock[0] += outbox.LEASE_SECONDS + 1                              # A takes longer than its lease
        other = outbox.dispatch_due(post=rx, resolver=PUBLIC, clock=lambda: clock[0], owner="B")
        assert other["delivered"] == 1                                    # B recovered and delivered it
        return 200, b""
    tally = outbox.dispatch_due(post=slow_post_that_lets_another_dispatcher_recover_the_row, resolver=PUBLIC,
                                clock=lambda: clock[0], owner="A")
    assert tally == {"delivered": 0, "retry": 0, "dead": 0, "dropped": 0, "superseded": 1}
    assert next(iter(outbox._load().values()))["state"] == "delivered"   # exactly one authoritative outcome
