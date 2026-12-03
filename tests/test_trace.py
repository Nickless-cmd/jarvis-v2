"""Nexus MCP Events: following one correlation id across the chain, and being honest about what is observable.

The chain: produced -> queued -> delivered (callback accepted, 2xx) -> woken (NOT observable) -> answered (a correlated reply
arrives through Nexus). An HTTP 200 must never be reported as a wake.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from apps.api.jarvis_api import mcp_server
from core.services import inbox_state, mcp_capabilities as caps, nexus_collaboration as nx, nexus_inbox
from core.services.nexus_events import outbox, subscriptions
from core.services.nexus_events.trace import trace

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/ is not a package: share the fixtures by path
from nexus_events_support import PUBLIC, SECRET, URL, Receiver, isolated_state, mandate, subscribe  # noqa: E402,F401


@pytest.fixture(autouse=True)
def _inbox(monkeypatch, tmp_path):
    monkeypatch.setattr(nexus_inbox, "_root", lambda: tmp_path / "nexus_inbox")
    monkeypatch.setattr(inbox_state, "_ejer_id", lambda: "bjorn")
    monkeypatch.setattr(inbox_state, "registrer_kilde", lambda **kw: {"status": "ok"})


def probe(**kw):
    return json.loads(mcp_server.nexus_events_emit_probe(**kw))


def status(cid=""):
    return json.loads(mcp_server.nexus_events_status(cid))


def chatgpt_replies(cid, key="reply-1"):
    return nexus_inbox.post_to_jarvis(mandate(), message_type="answer", summary="Probe received", idempotency_key=key, correlation_id=cid)


def test_nothing_is_reached_for_an_unknown_correlation_id_and_a_wake_is_never_claimed():
    out = trace("nope")
    assert [s["reached"] for s in out["stages"].values()] == [False, False, False, None, False]
    assert out["deliveries"] == [] and out["latency_s"] == {"produced_to_delivered": None, "delivered_to_answered": None, "produced_to_answered": None}
    assert trace("")["stages"]["produced"]["reached"] is False


def test_the_whole_chain_is_followed_stage_by_stage_and_only_the_correlated_reply_proves_a_wake():
    rx = Receiver()
    subscribe(rx, arguments={})
    sent = probe(correlation_id="probe-chain-1")
    assert (sent["status"], sent["correlation_id"], sent["queued"]) == ("queued", "probe-chain-1", 1)
    queued = trace("probe-chain-1")["stages"]
    assert (queued["produced"]["reached"], queued["queued"]["states"], queued["delivered"]["reached"]) == (True, ["pending"], False)

    assert outbox.dispatch_due(post=rx, resolver=PUBLIC, limit=5)["delivered"] == 1
    got = trace("probe-chain-1")
    assert got["stages"]["delivered"]["reached"] is True and got["stages"]["delivered"]["http_status"] == 200
    assert "NOT proof that a conversation woke" in got["stages"]["delivered"]["meaning"]
    assert got["stages"]["woken"]["reached"] is None, "an HTTP 200 must never be reported as a wake"
    assert got["stages"]["answered"]["reached"] is False
    assert rx.deliveries[0]["payload"]["data"]["correlation_id"] == "probe-chain-1"

    reply = chatgpt_replies("probe-chain-1")
    assert reply["status"] == "ok"
    done = trace("probe-chain-1")
    assert done["stages"]["answered"]["reached"] is True and done["stages"]["answered"]["message_ids"] == [reply["message_id"]]
    assert done["stages"]["answered"]["senders"] == ["external:chatgpt"] and done["stages"]["woken"]["reached"] is None
    lat = done["latency_s"]
    assert lat["produced_to_delivered"] >= 0 and lat["delivered_to_answered"] >= 0 and lat["produced_to_answered"] >= lat["produced_to_delivered"]


def test_a_reply_with_a_different_correlation_id_is_not_attributed_to_the_probe():
    subscribe(Receiver(), arguments={})
    probe(correlation_id="probe-a")
    chatgpt_replies("some-other-conversation")
    assert trace("probe-a")["stages"]["answered"]["reached"] is False


def test_a_failed_delivery_is_not_delivered_and_shows_the_reason():
    rx = Receiver(status=500)
    subscribe(rx, arguments={})
    probe(correlation_id="probe-fail")
    outbox.dispatch_due(post=rx, resolver=PUBLIC, limit=5)
    out = trace("probe-fail")
    assert out["stages"]["delivered"]["reached"] is False
    assert [(d["state"], d["last_status"], d["last_error"], d["attempts"]) for d in out["deliveries"]] == [("pending", 500, "http_500", 1)]


def test_a_probe_with_the_same_correlation_id_is_the_same_event_and_one_without_a_subscription_says_so():
    subscribe(Receiver(), arguments={})
    first, again = probe(correlation_id="probe-same"), probe(correlation_id="probe-same")
    assert (first["status"], again["status"], first["event_id"] == again["event_id"]) == ("queued", "duplicate", True)
    assert probe(principal_id="external:nobody", correlation_id="probe-none")["status"] == "no_subscription"
    assert probe()["correlation_id"].startswith("probe-")


def test_a_corrupt_outbox_row_is_ignored_by_the_trace_instead_of_breaking_it():
    subscribe(Receiver(), arguments={})
    probe(correlation_id="probe-ok")
    data = outbox._load()
    data["broken"] = {"key": "broken", "event_id": "e", "subscription_id": "s", "body": "{not json", "state": "pending", "attempts": 0, "created_at": 1.0}
    outbox._save(data)
    assert trace("probe-ok")["stages"]["produced"]["reached"] is True


# ---------------------------------------------------------------------------------------- observability

def test_the_status_view_never_exposes_a_secret_or_a_callback_path_and_separates_active_expired_and_revoked(monkeypatch):
    subscribe(Receiver(), arguments={})
    view = status()
    blob = json.dumps(view)
    assert SECRET not in blob and "/mcp-events/cb_1" not in blob and URL not in blob
    assert view["counts"] == {"active": 1, "expired": 0, "principal_revoked": 0}
    assert view["subscriptions"][0]["callback_host"] == "hooks.example.com" and view["subscriptions"][0]["state"] == "active"
    later = subscriptions.summary(now=subscriptions._now().replace(year=2099))
    assert later["counts"] == {"active": 0, "expired": 1, "principal_revoked": 0}
    nx.revoke_principal("external:chatgpt", reason="test")
    assert subscriptions.summary()["counts"] == {"active": 0, "expired": 0, "principal_revoked": 1}


def test_the_outbox_snapshot_breaks_down_by_principal_and_lists_dead_letters():
    rx = Receiver(status=410)
    subscribe(rx, arguments={})
    probe(correlation_id="probe-dead")
    outbox.dispatch_due(post=rx, resolver=PUBLIC, limit=5)
    snap = status()["outbox"]
    assert snap["by_principal"] == {"external:chatgpt": {"dead": 1}} and snap["by_state"] == {"dead": 1}
    assert snap["dead_letters"] == [{"event_id": snap["dead_letters"][0]["event_id"], "subscription_id": snap["dead_letters"][0]["subscription_id"],
                                     "attempts": 1, "last_status": 410, "last_error": "subscriber_gone"}]


def test_the_owner_tools_are_reachable_by_the_owner_alone_no_matter_which_other_role_or_principal_asks():
    for name in ("nexus_events_emit_probe", "nexus_events_status", "nexus_events_redeliver", "nexus_events_control"):
        assert caps.authorize_tool("owner", name, "bjorn")[0] is True
        for role in ("member", "partner", "guest", "external_peer", "unknown-role", None):
            assert caps.authorize_tool(role, name, "someone")[0] is False, f"{role!r} may call {name}"
        assert caps.authorize_tool("external_peer", name, "external:chatgpt")[0] is False
    for capability in {caps.TOOL_CAPABILITIES[n][0] for n in ("nexus_events_emit_probe", "nexus_events_status", "nexus_events_redeliver", "nexus_events_control")}:
        holders = [role for role, held in caps.ROLE_CAPABILITIES.items() if capability in held or "*" in held]
        assert holders == ["owner"], f"{capability} is held by {holders}"          # a name another role already holds is a leak
        assert capability not in nx.EXTERNAL_CAPABILITIES
