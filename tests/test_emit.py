"""Nexus MCP Events: emitting an event to the matching live subscriptions."""
from __future__ import annotations

import sys
from pathlib import Path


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

