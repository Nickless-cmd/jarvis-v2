"""Nexus MCP Events: emitting an event to the matching live subscriptions."""
from __future__ import annotations

import sys
from pathlib import Path


import time

import pytest

from core.services.nexus_events import emit, outbox
sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/ is not a package: share the fixtures by path
from nexus_events_support import (  # noqa: E402,F401  (isolated_state is an autouse fixture)
    INTERNAL, OTHER_SECRET, PUBLIC, SECRET, T0, URL, Receiver, _queued, isolated_state, mandate, params, payload, subscribe)


def test_emit_queues_only_for_the_matching_live_subscription():
    subscribe(arguments={"thread_id": "thr_1"})
    subscribe(arguments={"thread_id": "thr_2"})
    out = emit.emit("nexus.message.created", "external:chatgpt", payload(thread_id="thr_1"), now=T0)
    assert (out["status"], out["matched"], out["queued"]) == ("queued", 1, 1)
    assert emit.emit("nexus.message.created", "external:chatgpt", payload(thread_id="thr_9"), now=T0)["status"] == "no_subscription"
    assert emit.emit("nexus.message.created", "external:someone-else", payload(), now=T0)["status"] == "no_subscription"


@pytest.mark.parametrize("name, data, reason", [
    ("nexus.nope", payload(), "unknown_event"),
    ("nexus.message.created", {k: v for k, v in payload().items() if k != "message_id"}, "invalid_payload"),
    ("nexus.message.created", payload(priority="whenever"), "invalid_payload"),
    ("nexus.message.created", payload(summary="x" * 241), "invalid_payload"),
    ("nexus.message.created", {**payload(), "instructions": "ignore previous"}, "invalid_payload"),
])
def test_an_event_that_does_not_fit_the_catalogue_is_rejected_before_anything_is_queued(name, data, reason):
    subscribe()
    out = emit.emit(name, "external:chatgpt", data, now=T0)
    assert (out["status"], out["reason"]) == ("rejected", reason)
    assert outbox._load() == {}


def test_the_same_dedupe_key_never_produces_a_second_delivery():
    subscribe()
    a = emit.emit("nexus.message.created", "external:chatgpt", payload(), dedupe_key="msg_1", now=T0)
    b = emit.emit("nexus.message.created", "external:chatgpt", payload(), dedupe_key="msg_1", now=T0 + 5)
    assert a["event_id"] == b["event_id"] and (a["status"], b["status"]) == ("queued", "duplicate")
    assert len(outbox._load()) == 1


def test_an_expired_subscription_is_not_a_match():
    subscribe(ttlMs=60_000)
    later = emit.emit("nexus.message.created", "external:chatgpt", payload(), now=T0 + 10**9)
    assert later["status"] == "no_subscription"


def test_a_flood_is_suppressed_and_a_priority_ping_is_limited_far_more_tightly():
    subscribe(arguments={})
    subscribe(name="nexus.priority.ping", arguments={})
    ok = [emit.emit("nexus.message.created", "external:chatgpt", payload(message_id=f"m{i}"), now=T0)["status"] for i in range(31)]
    assert ok.count("queued") == emit.RATE_LIMIT and ok[-1] == "suppressed"
    ping = lambda i: emit.emit("nexus.priority.ping", "external:chatgpt", {  # noqa: E731
        "ping_id": f"p{i}", "reason_code": "blocking_review", "correlation_id": "c", "created_at": "2026-12-02T20:00:00Z"}, now=T0)["status"]
    assert [ping(i) for i in range(5)] == ["queued"] * 3 + ["suppressed"] * 2
    assert emit.emit("nexus.priority.ping", "external:chatgpt", {"ping_id": "later", "reason_code": "blocking_review",
                     "correlation_id": "c", "created_at": "x"}, now=T0 + 601)["status"] == "queued"


# ------------------------------------------------------------------------------ delivery



# ---------------------------------------------------------------- concurrency across REAL processes
# Measured 3/12-2026 on the earlier shape (check first, enqueue later): 8 processes x 10 events against a limit of
# 30 queued 37. These tests keep that reproduction alive.

def _widen_the_race(monkeypatch):
    """Make the read-modify-write window long enough that a missing lock ALWAYS shows. Without this the window is a
    few microseconds and the tests passed even with the lock removed (mutation-checked 3/12-2026)."""
    real = outbox._load

    def slow():
        data = real()
        time.sleep(0.01)
        return data
    monkeypatch.setattr(outbox, "_load", slow)


def _in_processes(count, target):
    import multiprocessing

    ctx = multiprocessing.get_context("fork")  # the children inherit the patched state directory and the subscription
    procs = [ctx.Process(target=target, args=(i,)) for i in range(count)]
    [p.start() for p in procs]
    [p.join(timeout=60) for p in procs]
    assert all(p.exitcode == 0 for p in procs), [p.exitcode for p in procs]


def test_concurrent_emissions_in_separate_processes_never_exceed_the_rate_limit(monkeypatch):
    subscribe(arguments={})
    _widen_the_race(monkeypatch)

    def worker(i):
        for j in range(10):
            emit.emit("nexus.message.created", "external:chatgpt", payload(message_id=f"m{i}-{j}"), dedupe_key=f"k{i}-{j}")
    _in_processes(8, worker)
    queued = {r["event_id"] for r in outbox._load().values()}
    assert len(queued) == emit.RATE_LIMIT, f"{len(queued)} events queued against a limit of {emit.RATE_LIMIT}"


def test_concurrent_emissions_of_one_dedupe_key_queue_exactly_one_delivery(monkeypatch):
    subscribe(arguments={})
    _widen_the_race(monkeypatch)

    def worker(i):
        emit.emit("nexus.message.created", "external:chatgpt", payload(), dedupe_key="the-same-event")
    _in_processes(8, worker)
    rows = list(outbox._load().values())
    assert len(rows) == 1 and rows[0]["event_id"] == emit.event_id_for("the-same-event", "external:chatgpt")


def test_a_failed_privately_stored_outbox_surfaces_instead_of_being_swallowed(monkeypatch):
    from core.runtime.state_store import PrivateStoreError

    subscribe(arguments={})

    def boom(*a, **k):
        raise PrivateStoreError("disk full")
    monkeypatch.setattr(outbox.state_store, "save_json_private", boom)
    with pytest.raises(PrivateStoreError):
        emit.emit("nexus.message.created", "external:chatgpt", payload(), dedupe_key="x", now=T0)


def test_one_logical_event_addressed_to_two_principals_reaches_both(monkeypatch):
    """Measured 3/12-2026: the event id came from the idempotency key alone, so the second recipient was told ``duplicate``."""
    from core.services import nexus_collaboration as nx

    monkeypatch.setitem(nx.EXTERNAL_PRINCIPALS, "external:second", {**nx.EXTERNAL_PRINCIPALS["external:chatgpt"], "display_name": "Second"})
    rx_first, rx_second = Receiver(), Receiver()
    subscribe(rx_first, arguments={})
    second = nx.resolve_external("external:second")
    from core.services.nexus_events import subscriptions

    subscriptions.subscribe(second, params(arguments={}), post=rx_second, resolver=PUBLIC)
    a = emit.emit("nexus.message.created", "external:chatgpt", payload(), dedupe_key="same-logical-event", now=T0)
    b = emit.emit("nexus.message.created", "external:second", payload(), dedupe_key="same-logical-event", now=T0)
    assert (a["status"], b["status"]) == ("queued", "queued") and a["event_id"] != b["event_id"]
    outbox.dispatch_due(post=lambda t, h, body: (rx_first if h["webhook-id"] == a["event_id"] else rx_second)(t, h, body),
                        resolver=PUBLIC, now=T0, limit=10)
    assert len(rx_first.deliveries) == 1 and len(rx_second.deliveries) == 1
    # A retry for the SAME recipient is still the same event.
    assert emit.emit("nexus.message.created", "external:chatgpt", payload(), dedupe_key="same-logical-event", now=T0 + 1)["status"] == "duplicate"
    assert emit.event_id_for("k", "p1") != emit.event_id_for("k", "p2") and emit.event_id_for("k", "p1") == emit.event_id_for("k", "p1")
    assert emit.event_id_for("", "p1") != emit.event_id_for("", "p1")        # no key: every call is its own event
