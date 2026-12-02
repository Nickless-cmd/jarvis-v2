"""Nexus MCP Events: the catalogue, its listing and its schema validation."""
from __future__ import annotations

import sys
from pathlib import Path



import pytest

from core.services.nexus_events import catalog
sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/ is not a package: share the fixtures by path
from nexus_events_support import (  # noqa: E402,F401  (isolated_state is an autouse fixture)
    INTERNAL, OTHER_SECRET, PUBLIC, SECRET, T0, URL, Receiver, _queued, isolated_state, mandate, params, payload, subscribe)


def test_events_list_shows_only_what_the_principal_may_know():
    assert {e["name"] for e in catalog.list_events(mandate())} == set(catalog.CATALOG)
    assert catalog.list_events({"capabilities": ("tasks.read",)}) == []
    one = catalog.list_events(mandate())[0]
    assert set(one) == {"name", "description", "delivery", "inputSchema", "payloadSchema"} and one["delivery"] == ["webhook"]


# --------------------------------------------------------------------------------- emit



def test_the_catalogue_holds_exactly_the_six_requested_event_types():
    assert sorted(catalog.CATALOG) == [
        "nexus.mention.created", "nexus.message.created", "nexus.priority.ping",
        "nexus.review.completed", "nexus.review.requested", "nexus.task.updated"]
    for definition in catalog.CATALOG.values():
        assert definition.capability == "collaboration.read"
        assert definition.payload_schema["additionalProperties"] is False and "correlation_id" in definition.payload_schema["properties"]


@pytest.mark.parametrize("name, args, ok", [
    ("nexus.message.created", None, True),
    ("nexus.message.created", {}, True),
    ("nexus.message.created", {"thread_id": "thr_1"}, True),
    ("nexus.message.created", {"thread_id": 1}, False),
    ("nexus.message.created", {"unknown": "x"}, False),
    ("nexus.message.created", {"thread_id": "x" * 81}, False),
    ("nexus.message.created", ["thread_id"], False),
    ("nexus.priority.ping", {"thread_id": "thr_1"}, False),     # this event takes no filter at all
])
def test_filter_arguments_must_fit_the_event_input_schema(name, args, ok):
    defn = catalog.CATALOG[name]
    if ok:
        assert catalog.validate_arguments(defn, args) == (args or {})
    else:
        with pytest.raises(catalog.SchemaError):
            catalog.validate_arguments(defn, args)


@pytest.mark.parametrize("verdict, ok", [("accepted", True), ("changes_requested", True), ("rejected", True),
                                          ("insufficient_evidence", True), ("blocked", True), ("approved", False), ("", False)])
def test_a_review_verdict_is_one_of_the_five_the_specification_names(verdict, ok):
    defn = catalog.CATALOG["nexus.review.completed"]
    data = {"review_id": "r1", "task_id": "t1", "revision": "abc123", "verdict": verdict, "correlation_id": "c", "created_at": "x"}
    if ok:
        catalog.validate_payload(defn, data)
    else:
        with pytest.raises(catalog.SchemaError):
            catalog.validate_payload(defn, data)


def test_a_payload_can_never_approach_the_webhook_size_limit(monkeypatch):
    defn = catalog.CATALOG["nexus.message.created"]
    ok = {"message_id": "m", "thread_id": "t", "message_type": "q", "priority": "low", "sender_principal": "jarvis",
          "correlation_id": "c", "created_at": "x", "summary": "y" * 240}
    catalog.validate_payload(defn, ok)
    monkeypatch.setattr(catalog, "MAX_DATA_BYTES", 100)
    with pytest.raises(catalog.SchemaError, match="too large"):
        catalog.validate_payload(defn, ok)


def test_a_schema_kind_nobody_wrote_fails_instead_of_passing_everything():
    with pytest.raises(catalog.SchemaError, match="unsupported schema type"):
        catalog._check({"type": "array"}, [], "x")


def test_canonical_arguments_ignore_key_order_so_the_subscription_id_is_stable():
    assert catalog.canonical({"b": 1, "a": 2}) == catalog.canonical({"a": 2, "b": 1}) == '{"a":2,"b":1}'
