"""Tests for nexus_ops_evidence_review: handlers, capability gate, principal isolation."""
from __future__ import annotations

import pytest

from core.services import nexus_collaboration, nexus_inbox, nexus_ops_evidence_review as mod
from core.services.nexus_ops_evidence_review import OPERATIONS, OperationRefused

BUILT = ("evidence.list", "evidence.submit", "proposal.submit")
NOT_BUILT = ("review.list", "review.read", "review.submit")


def _mandate(pid: str, caps: tuple[str, ...]) -> dict:
    return {"principal_id": pid, "state": "active", "capabilities": frozenset(caps)}


ALL = ("nexus.evidence.read", "nexus.evidence.submit", "proposal.submit", "message.propose")


@pytest.fixture()
def stores(monkeypatch, tmp_path):
    """Redirect inbox index and proposal store to memory/tmp; no real state touched."""
    inbox: dict = {}
    monkeypatch.setattr(nexus_inbox, "_load", lambda: inbox)
    monkeypatch.setattr(nexus_collaboration, "_lager", lambda: tmp_path / "proposals.json")
    monkeypatch.setattr(nexus_collaboration, "_publish", lambda kind, forslag: True)
    return inbox


@pytest.mark.parametrize("op_id", BUILT)
def test_built_operations_have_handler(op_id):
    op = OPERATIONS[op_id]
    assert op.load is not None
    assert op.status != "declared"


def test_contracts_match_the_registry():
    """The built operation must be the one the registry serves, with the same contract.

    The declared placeholder is gone once a handler exists, so the comparison is
    against the registry's own entry — that is the contract an external principal
    actually meets.
    """
    from core.services import nexus_operations

    for op_id in BUILT:
        r, o = nexus_operations.OPERATIONS[op_id], OPERATIONS[op_id]
        for f in ("id", "domain", "summary", "capability", "mutation", "approval",
                  "object_boundary", "evidence"):
            assert getattr(o, f) == getattr(r, f), (op_id, f)
        assert r.load is not None, f"{op_id}: registry har ingen handler"


def test_review_operations_are_not_faked():
    # No review store exists; they must stay unbuilt rather than invent a data source.
    for op_id in NOT_BUILT:
        assert op_id not in OPERATIONS


@pytest.mark.parametrize("op_id,params", [
    ("evidence.list", {}),
    ("evidence.submit", {"summary": "s", "idempotency_key": "k"}),
    ("proposal.submit", {"title": "t", "prompt": "p"}),
])
def test_principal_without_capability_is_refused(stores, op_id, params):
    with pytest.raises(OperationRefused):
        OPERATIONS[op_id].load(_mandate("external:a", ()), params)
    with pytest.raises(OperationRefused):
        OPERATIONS[op_id].load(None, params)


def test_inactive_mandate_refused():
    m = _mandate("external:a", ALL) | {"state": "revoked"}
    with pytest.raises(OperationRefused):
        mod._require(m, "nexus.evidence.read")


def test_evidence_isolation_between_principals(stores):
    inbox = stores
    inbox["m1"] = {"message_id": "m1", "sender_principal": "external:a", "message_type": "evidence",
                   "summary": "A's", "created_at": 1.0, "correlation_id": "c"}
    inbox["m2"] = {"message_id": "m2", "sender_principal": "external:b", "message_type": "evidence",
                   "summary": "B's", "created_at": 2.0, "correlation_id": "c"}
    inbox["m3"] = {"message_id": "m3", "sender_principal": "external:a", "message_type": "question",
                   "summary": "not evidence", "created_at": 3.0}
    out = OPERATIONS["evidence.list"].load(_mandate("external:a", ALL), {})
    assert [e["message_id"] for e in out["evidence"]] == ["m1"]
    out_b = OPERATIONS["evidence.list"].load(_mandate("external:b", ALL), {})
    assert [e["message_id"] for e in out_b["evidence"]] == ["m2"]


def test_evidence_list_missing_is_explicit(stores):
    out = OPERATIONS["evidence.list"].load(_mandate("external:c", ALL), {"correlation_id": "zzz"})
    assert out["status"] == "ok" and out["found"] is False and out["reason"]


def test_proposal_submit_and_ownership(stores):
    a = _mandate("external:a", ALL)
    out = OPERATIONS["proposal.submit"].load(a, {"title": "t", "prompt": "p"})
    assert out["status"] == "ok"
    pid = out["proposal"]["proposal_id"]
    assert nexus_collaboration.read_proposal(a, pid)["status"] == "ok"
    b = _mandate("external:b", ALL)
    assert nexus_collaboration.read_proposal(b, pid)["code"] == "NOT_FOUND"
    assert nexus_collaboration.list_proposals(b)["proposals"] == []


def test_proposal_submit_schema_declares_the_fields_the_handler_reads(monkeypatch):
    """3/12-2026 (målt af external:claude gennem nexus_discover, bekræftet i kilden).

    Kontrakten erklærede et TOMT skema — `{"properties": {}, "additionalProperties":
    false}` — mens handleren læste fire felter. En principal der byggede kaldet efter
    kontrakten fik altså afvist et kald som handleren kunne have båret, og den eneste
    vej der virkede var værktøjet `nexus_proposal_submit`, som discovery ikke pegede
    på. Vagten binder de to sider sammen i BEGGE retninger: hvert erklæret felt skal
    nå handleren, og handleren må ikke læse felter kontrakten ikke nævner.
    """
    schema = OPERATIONS["proposal.submit"].input_schema
    assert schema.get("additionalProperties") is False
    assert set(schema.get("required") or ()) == {"title", "prompt"}
    declared = set(schema.get("properties") or {})
    assert declared == {"title", "prompt", "rationale", "kind", "room_id"}

    seen: dict = {}

    def fake_submit(mandate, **kwargs):
        seen.update(kwargs)
        return {"status": "ok", "proposal": {"proposal_id": "p1"}}

    monkeypatch.setattr(nexus_collaboration, "submit_proposal", fake_submit)
    out = OPERATIONS["proposal.submit"].load(
        _mandate("external:a", ALL),
        {"title": "t", "prompt": "p", "rationale": "r", "kind": "read_only_task", "room_id": ""})
    assert out["status"] == "ok"
    assert set(seen) == declared


def test_evidence_submit_delegates_to_inbox(stores, monkeypatch):
    seen = {}

    def fake_post(mandate, **kw):
        seen.update(kw)
        return {"status": "ok", "message_id": "nxm_x"}

    monkeypatch.setattr(nexus_inbox, "post_to_jarvis", fake_post)
    out = OPERATIONS["evidence.submit"].load(_mandate("external:a", ALL),
                                             {"summary": "s", "idempotency_key": "k"})
    assert out["status"] == "ok" and seen["message_type"] == "evidence"


def test_evidence_list_isolates_principals_through_public_list_for(monkeypatch, tmp_path):
    """Principal isolation proved through the real public nexus_inbox.list_for (no _load mock)."""
    from core.runtime import state_store

    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(nexus_inbox, "_root", lambda: tmp_path / "nexus" / "inbox")
    monkeypatch.setattr(nexus_inbox, "_register_in_inbox", lambda record, fields: {"status": "ok"})
    monkeypatch.setattr(nexus_inbox, "_publish", lambda kind, payload: None)

    mandate_a = _mandate("external:a", ALL)
    mandate_b = _mandate("external:b", ALL)
    mandate_c = _mandate("external:c", ALL)

    ev_a = OPERATIONS["evidence.submit"].load(
        mandate_a, {"summary": "A evidence", "idempotency_key": "ev-a-1", "correlation_id": "cor-shared"})
    ev_b = OPERATIONS["evidence.submit"].load(
        mandate_b, {"summary": "B evidence", "idempotency_key": "ev-b-1", "correlation_id": "cor-shared"})
    q_a = nexus_inbox.post_to_jarvis(
        mandate_a, message_type="question", summary="A question",
        idempotency_key="q-a-1", correlation_id="cor-shared")
    assert ev_a["status"] == "ok" and ev_b["status"] == "ok" and q_a["status"] == "ok"

    calls: list[tuple[str, str]] = []
    real_list_for = nexus_inbox.list_for

    def spy_list_for(principal: str, *, message_type: str = "") -> list[dict]:
        calls.append((principal, message_type))
        return real_list_for(principal, message_type=message_type)

    monkeypatch.setattr(nexus_inbox, "list_for", spy_list_for)

    out_a = OPERATIONS["evidence.list"].load(mandate_a, {"correlation_id": "cor-shared"})
    out_b = OPERATIONS["evidence.list"].load(mandate_b, {"correlation_id": "cor-shared"})
    out_c = OPERATIONS["evidence.list"].load(mandate_c, {"correlation_id": "cor-shared"})

    assert calls == [
        ("external:a", "evidence"),
        ("external:b", "evidence"),
        ("external:c", "evidence"),
    ]
    assert out_a["status"] == "ok" and out_a["found"] is True and out_a["count"] == 1
    assert [e["message_id"] for e in out_a["evidence"]] == [ev_a["message_id"]]
    assert out_b["status"] == "ok" and out_b["found"] is True and out_b["count"] == 1
    assert [e["message_id"] for e in out_b["evidence"]] == [ev_b["message_id"]]
    assert out_c["status"] == "ok" and out_c["found"] is False and out_c["count"] == 0
    assert out_c["evidence"] == [] and "cor-shared" in out_c["reason"]
