"""Nexus MCP Events: the three methods as pure functions (no transport)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

from core.services.nexus_events import catalog, rpc
from core.services.nexus_events.subscriptions import RpcError

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/ is not a package: share the fixtures by path
from nexus_events_support import PUBLIC, URL, Receiver, isolated_state, mandate, params  # noqa: E402,F401


def test_a_principal_without_a_mandate_gets_nothing_from_any_method():
    for method in sorted(rpc.METHODS):
        with pytest.raises(RpcError) as exc:
            rpc.handle(method, params(), None, post=Receiver(), resolver=PUBLIC)
        assert (exc.value.code, exc.value.data["reason"]) == (-32003, "no_mandate")


def test_listing_events_needs_the_events_capability_and_returns_the_whole_catalogue():
    reader = {**mandate(), "capabilities": ("collaboration.read",)}
    with pytest.raises(RpcError) as exc:
        rpc.handle("events/list", {}, reader)
    assert exc.value.data == {"reason": "capability_missing", "capability": "events.subscribe"}
    listed = rpc.handle("events/list", {}, mandate())
    assert [e["name"] for e in listed["events"]] == [e["name"] for e in catalog.list_events(mandate())] and len(listed["events"]) == 6


def test_an_unknown_method_is_method_not_found():
    with pytest.raises(RpcError) as exc:
        rpc.handle("events/replay", {}, mandate())
    assert (exc.value.code, exc.value.data) == (-32601, {"method": "events/replay"})


def test_subscribe_and_unsubscribe_are_delegated_with_the_callers_own_mandate():
    rx = Receiver()
    subscribed = rpc.handle("events/subscribe", params(), mandate(), post=rx, resolver=PUBLIC)
    assert subscribed["id"].startswith("sub_") and len(rx.calls) == 1
    body = {"name": "nexus.message.created", "arguments": {"thread_id": "thr_1"}, "delivery": {"mode": "webhook", "url": URL}}
    assert rpc.handle("events/unsubscribe", body, mandate()) == {}


@pytest.mark.parametrize("who, advertised", [
    (None, False), ({"capabilities": ()}, False), ({"capabilities": ("collaboration.read",)}, False),
    ({"capabilities": ("events.subscribe",)}, True)])
def test_only_a_principal_holding_the_events_capability_is_told_the_server_speaks_events(who, advertised):
    assert rpc.advertises_events(who) is advertised
