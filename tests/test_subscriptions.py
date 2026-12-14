"""Nexus MCP Events: subscribe, refresh, unsubscribe and the callback handshake."""
from __future__ import annotations

import sys
from pathlib import Path

import json
import os
import stat

import pytest

from core.services.nexus_events import subscriptions
from core.services.nexus_events.subscriptions import RpcError
sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/ is not a package: share the fixtures by path
from nexus_events_support import (  # noqa: E402,F401  (isolated_state is an autouse fixture)
    INTERNAL, OTHER_SECRET, PUBLIC, SECRET, T0, URL, Receiver, _queued, isolated_state, mandate, params, payload, subscribe)


def test_subscribe_verifies_the_callback_stores_the_record_and_never_returns_the_secret(tmp_path):
    rx = Receiver()
    result = subscribe(rx)
    assert set(result) == {"id", "refreshBefore", "cursor", "truncated"}
    assert result["id"].startswith("sub_") and result["cursor"] is None and result["truncated"] is False
    assert SECRET not in json.dumps(result)
    handshake = rx.calls[0]
    assert handshake["payload"]["type"] == "verification" and handshake["verified"] is True
    assert handshake["headers"]["webhook-id"].startswith("msg_verification_")
    assert handshake["headers"]["X-MCP-Subscription-Id"] == result["id"]
    record = subscriptions.get(result["id"])
    assert (record["principal_id"], record["name"], record["arguments"], record["url"], record["status"]) == (
        "external:chatgpt", "nexus.message.created", {"thread_id": "thr_1"}, URL, "active")
    assert record["verified_at"]
    assert stat.S_IMODE(os.stat(tmp_path / "nexus_event_subscriptions.json").st_mode) == 0o600


def test_the_same_request_is_a_refresh_of_the_same_record_and_does_not_repeat_the_handshake():
    rx = Receiver()
    first, second = subscribe(rx), subscribe(rx)
    assert first["id"] == second["id"]
    assert len(subscriptions._load()) == 1 and len(rx.calls) == 1


def test_a_new_secret_must_be_proven_again_and_replaces_the_old_one():
    rx = Receiver(OTHER_SECRET)
    subscribe(Receiver())
    subscriptions.subscribe(mandate(), params(delivery={"mode": "webhook", "url": URL, "secret": OTHER_SECRET}), post=rx, resolver=PUBLIC)
    assert len(rx.calls) == 1 and rx.calls[0]["verified"] is True
    assert next(iter(subscriptions._load().values()))["secret"] == OTHER_SECRET


def test_different_filters_or_urls_are_different_subscriptions():
    ids = {subscribe(arguments={"thread_id": "thr_1"})["id"], subscribe(arguments={"thread_id": "thr_2"})["id"],
           subscribe(arguments={})["id"],
           subscriptions.subscribe(mandate(), params(delivery={"mode": "webhook", "url": URL + "2", "secret": SECRET}),
                                   post=Receiver(), resolver=PUBLIC)["id"]}
    assert len(ids) == 4


@pytest.mark.parametrize("ttl, expected_seconds", [(None, 86400), (1, 60), (10**12, 7 * 86400), (3_600_000, 3600)])
def test_the_ttl_is_always_bounded_and_a_null_ttl_never_grants_an_unlimited_subscription(ttl, expected_seconds):
    result = subscribe(ttlMs=ttl)
    granted = (subscriptions._load()[result["id"]]["refresh_before"], subscriptions._load()[result["id"]]["refreshed_at"])
    from datetime import datetime
    delta = datetime.strptime(granted[0], "%Y-%m-%dT%H:%M:%SZ") - datetime.strptime(granted[1], "%Y-%m-%dT%H:%M:%SZ")
    assert abs(delta.total_seconds() - expected_seconds) <= 1


@pytest.mark.parametrize("override, code, key", [
    ({"name": "nexus.nope"}, -32602, "field"),
    ({"name": None}, -32602, "field"),
    ({"arguments": {"thread_id": "x", "extra": "y"}}, -32602, "field"),
    ({"arguments": {"thread_id": 5}}, -32602, "field"),
    ({"delivery": {"mode": "polling", "url": URL, "secret": SECRET}}, -32602, "field"),
    ({"delivery": {"mode": "webhook", "url": URL, "secret": "whsec_short"}}, -32602, "field"),  # pragma: allowlist secret  (deliberately too short)
    ({"delivery": {"mode": "webhook", "url": URL}}, -32602, "field"),
    ({"ttlMs": True}, -32602, "field"),
    ({"ttlMs": "soon"}, -32602, "field"),
])
def test_malformed_subscriptions_are_rejected_with_invalid_params_and_store_nothing(override, code, key):
    with pytest.raises(RpcError) as exc:
        subscribe(**override)
    assert exc.value.code == code and key in exc.value.data
    assert subscriptions._load() == {}
    assert SECRET not in json.dumps(exc.value.as_error())


def test_subscribing_requires_the_events_capability_not_just_read():
    reader = {**mandate(), "capabilities": tuple(c for c in mandate()["capabilities"] if c != "events.subscribe")}
    for who in (None, reader, {**mandate(), "capabilities": ()}):
        with pytest.raises(RpcError) as exc:
            subscriptions.subscribe(who, params(), post=Receiver(), resolver=PUBLIC)
        assert exc.value.code == -32003 and exc.value.data["reason"] == "capability_missing"
    assert subscriptions._load() == {}


@pytest.mark.parametrize("url, resolver, reason", [
    ("http://hooks.example.com/cb", PUBLIC, "https_required"),
    ("https://hooks.example.com/cb", INTERNAL, "address_not_public"),
    ("https://user:pw@hooks.example.com/cb", PUBLIC, "userinfo_not_allowed"),  # pragma: allowlist secret  (userinfo: must be refused)
])
def test_a_callback_that_is_not_a_public_https_endpoint_is_refused_with_the_specified_error_code(url, resolver, reason):
    with pytest.raises(RpcError) as exc:
        subscriptions.subscribe(mandate(), params(delivery={"mode": "webhook", "url": url, "secret": SECRET}),
                                post=Receiver(), resolver=resolver)
    assert (exc.value.code, exc.value.data["reason"]) == (-32015, reason)
    assert subscriptions._load() == {}


@pytest.mark.parametrize("rx, reason", [
    (Receiver(status=200, answer_challenge=False), "challenge_failed"),
    (Receiver(raises=TimeoutError()), "timeout"),
    (Receiver(raises=ConnectionRefusedError()), "unreachable"),
])
def test_a_callback_that_fails_the_handshake_is_not_stored(rx, reason):
    with pytest.raises(RpcError) as exc:
        subscribe(rx)
    assert (exc.value.code, exc.value.data["reason"]) == (-32015, reason)
    assert subscriptions._load() == {}


def test_a_handshake_answered_with_a_non_2xx_status_or_non_json_is_refused():
    def non_2xx(target, headers, body):
        return 500, b'{"challenge":"x"}'

    def not_json(target, headers, body):
        return 200, b"<html>"
    for post, reason in ((non_2xx, "bad_status"), (not_json, "challenge_failed")):
        with pytest.raises(RpcError) as exc:
            subscriptions.subscribe(mandate(), params(), post=post, resolver=PUBLIC)
        assert exc.value.data["reason"] == reason


def test_the_number_of_subscriptions_per_principal_is_bounded(monkeypatch):
    monkeypatch.setattr(subscriptions, "MAX_SUBSCRIPTIONS_PER_PRINCIPAL", 2)
    subscribe(arguments={"thread_id": "a"}), subscribe(arguments={"thread_id": "b"})
    with pytest.raises(RpcError) as exc:
        subscribe(arguments={"thread_id": "c"})
    assert exc.value.code == -32004
    assert subscribe(arguments={"thread_id": "a"})["id"]  # refreshing an existing one is not "another"


# ------------------------------------------------------------------------- unsubscribe

def test_unsubscribe_removes_the_record_and_is_idempotent():
    subscribe()
    body = {"name": "nexus.message.created", "arguments": {"thread_id": "thr_1"}, "delivery": {"mode": "webhook", "url": URL}}
    assert subscriptions.unsubscribe(mandate(), body) == {}
    assert subscriptions._load() == {}
    assert subscriptions.unsubscribe(mandate(), body) == {}


def test_unsubscribe_can_only_touch_the_callers_own_record():
    subscribe()
    stranger = {**mandate(), "principal_id": "external:someone-else"}
    body = {"name": "nexus.message.created", "arguments": {"thread_id": "thr_1"}, "delivery": {"mode": "webhook", "url": URL}}
    subscriptions.unsubscribe(stranger, body)
    assert len(subscriptions._load()) == 1
    with pytest.raises(RpcError):
        subscriptions.unsubscribe(None, body)


