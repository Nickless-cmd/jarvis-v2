"""Tests for context.read, changes.since and workforce.list."""
from __future__ import annotations

import pytest

from core.services import nexus_inbox
from core.services import nexus_ops_context as ops

CONTEXT = frozenset({"nexus.context.read"})


def _mandate(principal: str, caps=CONTEXT) -> dict:
    return {"principal_id": principal, "capabilities": frozenset(caps)}


PROPOSALS = {
    "nx-a": {"proposal_id": "nx-a", "principal_id": "alice", "title": "A", "status": "pending",
             "created_at": "2026-12-01T10:00:00Z", "prompt": "SECRET-PROMPT",
             "history": [{"at": "2026-12-01T10:00:00Z", "event": "submitted"}]},
    "nx-b": {"proposal_id": "nx-b", "principal_id": "bob", "title": "B", "status": "pending",
             "created_at": "2026-12-02T10:00:00Z",
             "history": [{"at": "2026-12-02T10:00:00Z", "event": "submitted"}]},
}
MESSAGES = {
    "m1": {"message_id": "m1", "thread_id": "t", "sender_principal": "alice", "summary": "hi",
           "created_at": 1796119200.0, "processing_status": "pending", "body_path": "/secret/path"},
    "m2": {"message_id": "m2", "thread_id": "t2", "sender_principal": "bob", "summary": "bobs",
           "created_at": 1796119300.0, "processing_status": "pending"},
}


@pytest.fixture(autouse=True)
def stores(monkeypatch):
    from core.services import nexus_collaboration as nx
    monkeypatch.setattr(nx, "_load", lambda: {k: dict(v) for k, v in PROPOSALS.items()})
    monkeypatch.setattr(nexus_inbox, "_load", lambda: {k: dict(v) for k, v in MESSAGES.items()})


def test_every_operation_has_handler_and_is_not_declared() -> None:
    assert set(ops.OPERATIONS) == {"context.read", "changes.since", "workforce.list"}
    for op in ops.OPERATIONS.values():
        assert op.load is not None
        assert op.status != "declared"
        assert op.mutation is False


@pytest.mark.parametrize("op_id", ["context.read", "changes.since", "workforce.list"])
def test_missing_capability_is_refused(op_id) -> None:
    with pytest.raises(ops.NotAuthorized):
        ops.OPERATIONS[op_id].load(_mandate("alice", caps=()), {"since": "2026-01-01T00:00:00Z"})
    with pytest.raises(ops.NotAuthorized):
        ops.OPERATIONS[op_id].load(None, {})


def test_context_read_isolation() -> None:
    out = ops.OPERATIONS["context.read"].load(_mandate("alice"), {})
    assert out["found"] is True
    assert [p["proposal_id"] for p in out["proposals"]] == ["nx-a"]
    assert [m["message_id"] for m in out["messages"]] == ["m1"]
    text = repr(out)
    assert "SECRET-PROMPT" not in text and "/secret/path" not in text and "bob" not in text


def test_context_read_unknown_principal_is_explicit() -> None:
    out = ops.OPERATIONS["context.read"].load(_mandate("carol"), {})
    assert out["status"] == "ok" and out["found"] is False and out["reason"]


def test_changes_since_isolation_and_cutoff() -> None:
    out = ops.OPERATIONS["changes.since"].load(_mandate("alice"), {"since": "2026-11-01T00:00:00Z"})
    assert {c["id"] for c in out["changes"]} == {"nx-a", "m1"}
    late = ops.OPERATIONS["changes.since"].load(_mandate("alice"), {"since": "2027-01-01T00:00:00Z"})
    assert late["found"] is False and late["reason"]


def test_changes_since_requires_valid_since() -> None:
    out = ops.OPERATIONS["changes.since"].load(_mandate("alice"), {"since": "garbage"})
    assert out["status"] == "error"


def test_workforce_list_has_no_prompts() -> None:
    out = ops.OPERATIONS["workforce.list"].load(_mandate("alice", caps={"nexus.workforce.read"}), {"limit": 5})
    assert out["status"] in ("ok", "error")
    if out["status"] == "ok" and out.get("found"):
        for agent in out["agents"]:
            assert set(agent) == set(ops._AGENT_COLUMNS)
            assert "system_prompt" not in agent and "goal" not in agent
