"""Tests for Nexus inbox, outbox, thread and side-task gateway operations.

Verifies all four requirements on ``core/services/nexus_ops_inbox.py``:
(a) Every operation declares the complete contract (id, version, domain,
    summary, capability, mutation, approval, object_boundary, service,
    evidence, input_schema, status, load).
(b) Every capability and mutation flag matches ``mcp_capabilities.OPERATION_CAPABILITIES``.
(c) A principal without the exact required capability (or without an active
    verified mandate) is refused fail-closed.
(d) Object boundaries hold across principals: principal A can never read,
    search, acknowledge or probe principal B's messages, outbox rows, threads
    or side tasks — including colliding thread IDs and unverified task_id hints.
"""
from __future__ import annotations

import inspect
import json
import sqlite3
from contextlib import contextmanager
from typing import Any

import pytest

from core.runtime import db_inbox, state_store
from core.services import (
    mcp_capabilities as gate,
    nexus_collaboration as nx,
    nexus_inbox,
    nexus_operations as ops_registry,
    nexus_ops_inbox as ops_inbox,
    side_tasks,
)
from core.services.nexus_events import outbox as nexus_outbox

EXPECTED_IDS = {
    "inbox.list",
    "inbox.read",
    "inbox.ack",
    "outbox.list",
    "thread.list",
    "thread.read",
    "tasks.search",
    "task.read",
    "task.history",
    "task.relations",
}
# 3/12-2026: `task.relations` got a handler backed by a persisted
# `parent_id` in side_tasks, so no shipped operation is `declared` any more.
# The else-branch below still guards the contract for any future one.
IMPLEMENTED_IDS = EXPECTED_IDS


@pytest.fixture
def isolated_stores(monkeypatch, tmp_path, ejeren_er_bjorn):
    """Real SQLite inbox + isolated JSON state_store and nexus body directory."""
    db_path = tmp_path / "inbox.db"

    @contextmanager
    def _connect():
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    import core.runtime.db_core as core_db

    monkeypatch.setattr(core_db, "connect", _connect)
    monkeypatch.setattr(db_inbox, "connect", _connect)
    monkeypatch.setattr(db_inbox, "_skema_klar", False)
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(nexus_inbox, "_root", lambda: tmp_path / "nexus" / "inbox")
    return tmp_path


def _mandate(principal_id: str, *caps: str, state: str = "active") -> dict[str, Any]:
    return {
        "principal_id": principal_id,
        "role": "external_peer",
        "state": state,
        "capabilities": frozenset(caps),
    }


def _post_msg(
    principal_id: str,
    *,
    summary: str,
    body: str = "Message body.",
    idempotency_key: str,
    thread_id: str = "",
    task_id: str = "",
    correlation_id: str = "",
    now: float = 1700000000.0,
) -> dict[str, Any]:
    m = _mandate(principal_id, "message.propose", "collaboration.read")
    out = nexus_inbox.post_to_jarvis(
        m,
        message_type="question",
        summary=summary,
        body=body,
        idempotency_key=idempotency_key,
        thread_id=thread_id,
        task_id=task_id,
        correlation_id=correlation_id,
        now=now,
    )
    assert out["status"] == "ok", out
    return out


def _create_handed_over_task(principal_id: str, *, title: str, prompt: str) -> tuple[str, str]:
    m = _mandate(principal_id, "proposal.submit", "collaboration.read")
    sub = nx.submit_proposal(m, title=title, prompt=prompt, rationale="needed")
    assert sub["status"] == "ok", sub
    prop = sub["proposal"]
    app = nx.approve_proposal(
        prop["proposal_id"], approver="bjorn", expected_hash=prop["payload_hash"]
    )
    assert app["status"] == "ok", app
    ho = nx.hand_over(prop["proposal_id"], actor="bjorn")
    assert ho["status"] == "ok", ho
    return prop["proposal_id"], ho["side_task_id"]


# ── (a) Contract completeness & hygiene ──────────────────────────────────
def test_exports_exact_ten_operations_with_all_required_fields():
    assert set(ops_inbox.OPERATIONS) == EXPECTED_IDS
    for op_id, op in ops_inbox.OPERATIONS.items():
        assert isinstance(op, ops_registry.Operation)
        assert op.id == op_id
        assert op.version and op.version.isdigit()
        assert op.domain
        assert op.summary
        assert op.capability
        assert isinstance(op.mutation, bool)
        assert op.approval in ("none", "owner")
        assert op.object_boundary
        assert op.service
        assert op.evidence
        assert isinstance(op.input_schema, dict)
        assert op.status in ops_registry.STATUS_LEVELS

        if op_id in IMPLEMENTED_IDS:
            assert op.status in ("implemented", "tested", "observed")
            assert callable(op.load), f"{op_id} must have a callable load handler"
            assert "." in op.service, f"{op_id} service must name module.function"
        else:
            # A declared operation must NOT carry a handler: an unreachable
            # contract is honest, a handler-less success is not.
            assert op.status == "declared"
            assert op.load is None


def test_module_has_no_dynamic_import_eval_or_raw_sql():
    source = inspect.getsource(ops_inbox)
    for forbidden in ("importlib", "__import__", "eval(", "exec(", "sqlite3", "SELECT ", "DELETE FROM ", "INSERT INTO "):
        assert forbidden not in source, f"forbidden construct found in nexus_ops_inbox: {forbidden}"


# ── (b) Gate binding ─────────────────────────────────────────────────────
def test_capabilities_and_mutation_match_mcp_capabilities_exactly():
    for op_id, op in ops_inbox.OPERATIONS.items():
        assert op_id in gate.OPERATION_CAPABILITIES, f"{op_id} missing from OPERATION_CAPABILITIES"
        expected_cap, expected_mutation = gate.OPERATION_CAPABILITIES[op_id]
        assert op.capability == expected_cap, f"{op_id}: {op.capability} != {expected_cap}"
        assert op.mutation is expected_mutation, f"{op_id}: mutation {op.mutation} != {expected_mutation}"

    mutating = {op_id for op_id, op in ops_inbox.OPERATIONS.items() if op.mutation}
    assert mutating == {"inbox.ack"}


def test_no_operation_capability_is_held_by_household_roles():
    house_caps = set()
    for role, caps in gate.ROLE_CAPABILITIES.items():
        if role != "owner":
            house_caps |= set(caps)
    leaked = {op.capability for op in ops_inbox.OPERATIONS.values()} & house_caps
    assert not leaked, f"leaked to house roles: {leaked}"


# ── (c) Capability refusal (handler-level and gate-level) ────────────────
@pytest.mark.parametrize("op_id", sorted(IMPLEMENTED_IDS))
def test_principal_without_required_capability_is_refused(isolated_stores, op_id):
    op = ops_inbox.OPERATIONS[op_id]
    assert op.load is not None
    # Pick a capability that is NOT the required one.
    wrong_cap = "nexus.thread.read" if op.capability != "nexus.thread.read" else "nexus.inbox.read"
    params = {"message_id": "nxm_x", "thread_id": "thr_x", "side_task_id": "side-x"}

    for bad_mandate in (
        None,
        {},
        {"principal_id": "", "capabilities": [op.capability]},
        {"principal_id": "   ", "capabilities": ["*"]},
        _mandate("external:alpha", wrong_cap),
        _mandate("external:alpha", "nexus.read", "collaboration.read"),
        _mandate("external:alpha", op.capability, state="revoked"),
        _mandate("external:alpha", op.capability, state="suspended"),
    ):
        res = op.load(bad_mandate, params)
        assert res["status"] == "error", (op_id, bad_mandate, res)
        assert res["code"] == "DENIED", (op_id, bad_mandate, res)


@pytest.mark.parametrize("op_id", sorted(EXPECTED_IDS))
@pytest.mark.parametrize("role", ["guest", "member", "partner", "external_peer"])
def test_gate_refuses_unauthorized_roles_for_every_operation(op_id, role):
    ok, reason = gate.authorize_operation(role, op_id, f"user-{role}")
    assert not ok, f"{role} should not reach {op_id}: {reason}"


# ── (d) Object boundaries: inbox.list, inbox.read, inbox.ack ─────────────
def test_inbox_list_and_read_enforce_principal_boundary_and_hide_internal_fields(isolated_stores):
    a_msg = _post_msg("external:alpha", summary="Alpha question", body="Alpha secret body", idempotency_key="a-1", now=100.0)
    b_msg = _post_msg("external:beta", summary="Beta private", body="Beta secret body", idempotency_key="b-1", now=200.0)

    # Also store a message addressed TO alpha (recipient_principal == external:alpha)
    with state_store.med_laas(nexus_inbox.STORE):
        data = nexus_inbox._load()
        data["nxm_reply_to_alpha"] = {
            "message_id": "nxm_reply_to_alpha",
            "thread_id": a_msg["thread_id"],
            "sender_principal": "jarvis",
            "recipient_principal": "external:alpha",
            "message_type": "answer",
            "priority": "normal",
            "summary": "Jarvis reply to alpha",
            "created_at": 150.0,
            "processing_status": "pending",
            "response_refs": [],
            "body_bytes": 0,
        }
        nexus_inbox._save(data)

    m_alpha = _mandate("external:alpha", "nexus.inbox.read")
    m_beta = _mandate("external:beta", "nexus.inbox.read")

    listed_a = ops_inbox.OPERATIONS["inbox.list"].load(m_alpha, {"limit": 10})
    assert listed_a["status"] == "ok"
    ids_a = [m["message_id"] for m in listed_a["messages"]]
    assert ids_a == ["nxm_reply_to_alpha", a_msg["message_id"]]
    assert b_msg["message_id"] not in ids_a
    # No bodies, no filesystem paths, no idempotency keys in list output
    for row in listed_a["messages"]:
        assert "body" not in row
        assert "body_path" not in row
        assert "idempotency_key" not in row
        assert "idem" not in row
        assert "content_hash" not in row

    # inbox.read returns own message with body, no body_path
    read_a = ops_inbox.OPERATIONS["inbox.read"].load(m_alpha, {"message_id": a_msg["message_id"]})
    assert read_a["status"] == "ok"
    assert read_a["message"]["body_available"] is True
    assert "Alpha secret body" in read_a["message"]["body"]
    assert "body_path" not in read_a["message"]

    # Principal A cannot read Principal B's message — identical to nonexistent
    foreign = ops_inbox.OPERATIONS["inbox.read"].load(m_alpha, {"message_id": b_msg["message_id"]})
    missing = ops_inbox.OPERATIONS["inbox.read"].load(m_alpha, {"message_id": "nxm_does_not_exist"})
    assert foreign == missing == {"status": "error", "code": "not_found", "error": "no such message"}

    # Path traversal is rejected before store lookup
    trav = ops_inbox.OPERATIONS["inbox.read"].load(m_beta, {"message_id": "../secret"})
    assert trav["status"] == "error" and trav["code"] == "INVALID_PARAMS"

    json.dumps(listed_a, allow_nan=False)
    json.dumps(read_a, allow_nan=False)


def test_inbox_ack_mutates_only_own_message_never_deletes_and_emits_event(isolated_stores, monkeypatch):
    a_msg = _post_msg("external:alpha", summary="Alpha item", idempotency_key="ack-a", now=100.0)
    b_msg = _post_msg("external:beta", summary="Beta item", idempotency_key="ack-b", now=200.0)

    published: list[tuple[str, dict[str, Any]]] = []
    from core.eventbus import bus as eventbus_mod

    monkeypatch.setattr(
        eventbus_mod.event_bus,
        "publish",
        lambda kind, payload=None, **kw: published.append((kind, dict(payload or {}))),
    )

    m_alpha_ack = _mandate("external:alpha", "nexus.inbox.ack")

    # Alpha acks own message
    ack1 = ops_inbox.OPERATIONS["inbox.ack"].load(
        m_alpha_ack, {"message_id": a_msg["message_id"], "note": "handled"}
    )
    assert ack1["status"] == "ok"
    assert ack1["acknowledged"] is True
    assert ack1["already_acknowledged"] is False
    assert any(k == "nexus.message_acknowledged" and p["message_id"] == a_msg["message_id"] for k, p in published)

    # Message still exists, processing_status untouched, ack fields set
    stored = nexus_inbox._load()
    assert a_msg["message_id"] in stored
    assert stored[a_msg["message_id"]]["processing_status"] == "pending"
    assert stored[a_msg["message_id"]]["acknowledged"] is True
    assert stored[a_msg["message_id"]]["acknowledged_by"] == "external:alpha"
    assert stored[a_msg["message_id"]]["ack_note"] == "handled"

    # Idempotent retry preserves original timestamp
    ack2 = ops_inbox.OPERATIONS["inbox.ack"].load(m_alpha_ack, {"message_id": a_msg["message_id"]})
    assert ack2["status"] == "ok"
    assert ack2["already_acknowledged"] is True
    assert ack2["acknowledged_at"] == ack1["acknowledged_at"]

    # Alpha cannot ack Beta's message — identical to nonexistent, and Beta's row stays untouched
    foreign = ops_inbox.OPERATIONS["inbox.ack"].load(m_alpha_ack, {"message_id": b_msg["message_id"]})
    missing = ops_inbox.OPERATIONS["inbox.ack"].load(m_alpha_ack, {"message_id": "nxm_missing"})
    assert foreign == missing == {"status": "error", "code": "not_found", "error": "no such message"}
    assert "acknowledged" not in nexus_inbox._load()[b_msg["message_id"]]

    json.dumps(ack1, allow_nan=False)


# ── (d) Object boundaries: outbox.list ───────────────────────────────────
def test_outbox_list_returns_only_own_rows_with_attempt_logs(isolated_stores):
    body_a = json.dumps({"eventId": "evt_a1", "name": "nexus.probe", "data": {"correlation_id": "cor-a1"}})
    body_b = json.dumps({"eventId": "evt_b1", "name": "nexus.probe", "data": {"correlation_id": "cor-b1"}})

    assert nexus_outbox.enqueue_event(
        event_id="evt_a1",
        event_name="nexus.probe",
        principal_id="external:alpha",
        subscription_ids=["sub_a"],
        body=body_a,
        rate_limit=30,
        rate_window=60,
        now=1000.0,
    )["status"] == "queued"
    assert nexus_outbox.enqueue_event(
        event_id="evt_b1",
        event_name="nexus.probe",
        principal_id="external:beta",
        subscription_ids=["sub_b"],
        body=body_b,
        rate_limit=30,
        rate_window=60,
        now=1005.0,
    )["status"] == "queued"

    # Simulate one delivered attempt on alpha's row so per-attempt log is populated
    claimed = nexus_outbox.claim_due(owner="worker-1", now=1001.0, limit=1)
    assert len(claimed) == 1 and claimed[0]["event_id"] == "evt_a1"
    assert nexus_outbox._finish(claimed[0], "worker-1", state="delivered", finished_at=1002.0, last_status=200)

    m_alpha = _mandate("external:alpha", "nexus.inbox.read")
    out_a = ops_inbox.OPERATIONS["outbox.list"].load(m_alpha, {})
    assert out_a["status"] == "ok"
    assert out_a["total"] == 1
    assert len(out_a["outbox"]) == 1
    row = out_a["outbox"][0]
    assert row["event_id"] == "evt_a1"
    assert row["state"] == "delivered"
    assert row["correlation_id"] == "cor-a1"
    assert row["last_status"] == 200
    assert len(row["log"]) == 1 and row["log"][0]["http_status"] == 200
    # Internal fields / raw body must not leak
    assert "body" not in row
    assert "claimed_by" not in row
    assert "lease_until" not in row

    # State filter works; invalid state refused
    assert ops_inbox.OPERATIONS["outbox.list"].load(m_alpha, {"state": "pending"})["outbox"] == []
    assert ops_inbox.OPERATIONS["outbox.list"].load(m_alpha, {"state": "bogus"})["code"] == "INVALID_PARAMS"

    json.dumps(out_a, allow_nan=False)


# ── (d) Object boundaries: thread.list & thread.read ─────────────────────
def test_thread_list_and_read_isolate_principals_even_on_colliding_thread_id(isolated_stores):
    a1 = _post_msg("external:alpha", summary="Alpha first", body="A-body-1", idempotency_key="t-a1", thread_id="thr_shared", now=100.0)
    a2 = _post_msg("external:alpha", summary="Alpha second", body="A-body-2", idempotency_key="t-a2", thread_id="thr_shared", now=300.0)
    # Beta maliciously/accidentally uses the SAME caller-supplied thread_id AND has its own private thread
    b_col = _post_msg("external:beta", summary="Beta colliding", body="B-SECRET-COLLIDE", idempotency_key="t-b1", thread_id="thr_shared", now=200.0)
    b_priv = _post_msg("external:beta", summary="Beta private", body="B-SECRET-PRIVATE", idempotency_key="t-b2", thread_id="thr_beta_only", now=400.0)

    m_alpha = _mandate("external:alpha", "nexus.thread.read")

    tlist = ops_inbox.OPERATIONS["thread.list"].load(m_alpha, {})
    assert tlist["status"] == "ok"
    assert [t["thread_id"] for t in tlist["threads"]] == ["thr_shared"]
    assert tlist["threads"][0]["message_count"] == 2  # only Alpha's 2 messages, never Beta's

    tread = ops_inbox.OPERATIONS["thread.read"].load(m_alpha, {"thread_id": "thr_shared"})
    assert tread["status"] == "ok"
    assert [m["message_id"] for m in tread["messages"]] == [a1["message_id"], a2["message_id"]]
    assert b_col["message_id"] not in [m["message_id"] for m in tread["messages"]]
    assert all("B-SECRET" not in (m.get("body") or "") for m in tread["messages"])
    assert "A-body-1" in tread["messages"][0]["body"]

    # include_bodies=False omits body cleanly
    compact = ops_inbox.OPERATIONS["thread.read"].load(m_alpha, {"thread_id": "thr_shared", "include_bodies": False})
    assert compact["status"] == "ok"
    assert all("body" not in m for m in compact["messages"])

    # Beta's private thread answers identical not_found as unknown thread
    foreign = ops_inbox.OPERATIONS["thread.read"].load(m_alpha, {"thread_id": b_priv["thread_id"]})
    missing = ops_inbox.OPERATIONS["thread.read"].load(m_alpha, {"thread_id": "thr_no_such"})
    assert foreign == missing == {"status": "error", "code": "not_found", "error": "no such thread"}

    json.dumps(tlist, allow_nan=False)
    json.dumps(tread, allow_nan=False)


# ── (d) Object boundaries: tasks.search, task.read, task.history ─────────
def test_task_operations_enforce_authorisation_boundary_and_return_real_history(isolated_stores):
    prop_a, task_a1 = _create_handed_over_task(
        "external:alpha",
        title="Audit inbox latency",
        prompt="Full mandate for Alpha: inspect inbox latency and report numbers.",
    )
    _prop_b, task_b1 = _create_handed_over_task(
        "external:beta",
        title="Beta confidential task",
        prompt="Beta secret mandate.",
    )
    # Direct owned task for alpha + internal/owner tasks that neither external principal may see
    owned_a2 = side_tasks.flag(
        title="Alpha owned directly",
        prompt="Directly owned by external:alpha",
        owner_user_id="external:alpha",
    )["side_task_id"]
    internal_task = side_tasks.flag(
        title="Internal Jarvis task",
        prompt="Internal secret",
        owner_user_id="",
    )["side_task_id"]
    owner_task = side_tasks.flag(
        title="Owner private task",
        prompt="Bjorn private",
        owner_user_id="bjorn",
    )["side_task_id"]

    # Even if Alpha posts a message mentioning Beta's task_id, that MUST NOT authorise Alpha to read Beta's task
    _post_msg(
        "external:alpha",
        summary="Trying to reference Beta task",
        idempotency_key="hint-b1",
        task_id=task_b1,
        now=500.0,
    )

    # Apply real edit + lifecycle transitions on task_a1
    upd = side_tasks.opdater(task_a1, tldr="Updated summary for latency audit")
    assert upd["status"] == "ok", upd
    p1 = side_tasks.resolve(task_a1, decision="paused", reason="waiting for telemetry", lukket_af="jarvis")
    assert p1["status"] == "ok", p1
    c1 = side_tasks.resolve(
        task_a1,
        decision="completed",
        bevis="Measured p95 latency 42ms across 200 samples",
        lukket_af="jarvis",
    )
    assert c1["status"] == "ok", c1

    m_alpha = _mandate("external:alpha", "nexus.task.read")

    # tasks.search returns ONLY Alpha's authorised tasks
    found = ops_inbox.OPERATIONS["tasks.search"].load(m_alpha, {})
    assert found["status"] == "ok"
    found_ids = {t["side_task_id"] for t in found["tasks"]}
    assert found_ids == {task_a1, owned_a2}
    assert task_b1 not in found_ids
    assert internal_task not in found_ids
    assert owner_task not in found_ids

    # Query and status filtering work
    filtered = ops_inbox.OPERATIONS["tasks.search"].load(m_alpha, {"query": "latency", "status": "completed"})
    assert [t["side_task_id"] for t in filtered["tasks"]] == [task_a1]

    # task.read returns full mandate and strips local storage path (`original`)
    read_a1 = ops_inbox.OPERATIONS["task.read"].load(m_alpha, {"side_task_id": task_a1})
    assert read_a1["status"] == "ok"
    assert "Full mandate for Alpha" in read_a1["task"]["prompt"]
    assert read_a1["task"]["lineage"]["proposal_id"] == prop_a
    assert "original" not in read_a1["task"]["mandat"]
    assert "lager" not in read_a1["task"]

    # task.read refuses Beta's, internal and owner tasks identically to unknown
    unknown_read = ops_inbox.OPERATIONS["task.read"].load(m_alpha, {"side_task_id": "side-doesnotexist"})
    for forbidden_id in (task_b1, internal_task, owner_task):
        res = ops_inbox.OPERATIONS["task.read"].load(m_alpha, {"side_task_id": forbidden_id})
        assert res == unknown_read == {"status": "error", "code": "not_found", "error": "no such task"}

    # task.history returns real transitions, edits, proposal_history and closure bevis
    hist = ops_inbox.OPERATIONS["task.history"].load(m_alpha, {"side_task_id": task_a1})
    assert hist["status"] == "ok"
    assert hist["current_status"] == "completed"
    assert [t["to"] for t in hist["transitions"]] == ["paused", "completed"]
    assert len(hist["edits"]) == 1 and "tldr" in hist["edits"][0]["fields"]
    assert [h["event"] for h in hist["proposal_history"]] == ["submitted", "approved", "handed_over"]
    assert "p95 latency 42ms" in hist["evidence"]["closure_bevis"]

    # task.history refuses Beta's task identically to unknown
    foreign_hist = ops_inbox.OPERATIONS["task.history"].load(m_alpha, {"side_task_id": task_b1})
    unknown_hist = ops_inbox.OPERATIONS["task.history"].load(m_alpha, {"side_task_id": "side-doesnotexist"})
    assert foreign_hist == unknown_hist == {"status": "error", "code": "not_found", "error": "no such task"}

    json.dumps(found, allow_nan=False)
    json.dumps(read_a1, allow_nan=False)
    json.dumps(hist, allow_nan=False)


def test_corrupt_side_task_store_reports_unreadable_not_empty(isolated_stores):
    store_file = state_store._path(side_tasks._STATE_KEY)
    store_file.parent.mkdir(parents=True, exist_ok=True)
    store_file.write_text("{corrupt json", encoding="utf-8")

    m_alpha = _mandate("external:alpha", "nexus.task.read")
    assert ops_inbox.OPERATIONS["tasks.search"].load(m_alpha, {})["code"] == "TASK_UNREADABLE"
    assert ops_inbox.OPERATIONS["task.read"].load(m_alpha, {"side_task_id": "side-123"})["code"] == "TASK_UNREADABLE"
    assert ops_inbox.OPERATIONS["task.history"].load(m_alpha, {"side_task_id": "side-123"})["code"] == "TASK_UNREADABLE"


# ── resumption after interruption: cursor + unacknowledged filter ────────
def test_inbox_list_resumes_from_cursor_without_gaps_or_foreign_rows(isolated_stores):
    ids = [_post_msg("external:alpha", summary=f"A{i}", idempotency_key=f"r-{i}", now=100.0 + i)["message_id"]
           for i in range(5)]
    _post_msg("external:beta", summary="B", idempotency_key="rb", now=102.5)
    m = _mandate("external:alpha", "nexus.inbox.read", "nexus.inbox.ack")
    from core.services import nexus_ops_inbox as ops

    seen: list[str] = []
    cursor = "0|"
    for _ in range(5):
        out = ops.list_messages(m, {"after": cursor, "limit": 2})
        assert out["status"] == "ok", out
        seen += [r["message_id"] for r in out["messages"]]
        cursor = out["next_cursor"]
        if not out["has_more"]:
            break
    assert seen == ids  # oldest first, complete, no beta row

    # Interrupted after 2 messages: resuming from the stored cursor yields exactly the rest.
    first = ops.list_messages(m, {"after": "0|", "limit": 2})
    rest = ops.list_messages(m, {"after": first["next_cursor"], "limit": 10})
    assert [r["message_id"] for r in rest["messages"]] == ids[2:]
    assert rest["has_more"] is False
    # Nothing new: cursor is stable.
    again = ops.list_messages(m, {"after": rest["next_cursor"]})
    assert again["messages"] == [] and again["next_cursor"] == rest["next_cursor"]


def test_inbox_list_unacknowledged_filter_and_bad_cursor(isolated_stores):
    from core.services import nexus_ops_inbox as ops

    a = _post_msg("external:alpha", summary="one", idempotency_key="u-1", now=10.0)["message_id"]
    b = _post_msg("external:alpha", summary="two", idempotency_key="u-2", now=11.0)["message_id"]
    m = _mandate("external:alpha", "nexus.inbox.read", "nexus.inbox.ack")
    assert ops.acknowledge(m, {"message_id": a})["status"] == "ok"
    out = ops.list_messages(m, {"unacknowledged": True})
    assert [r["message_id"] for r in out["messages"]] == [b]
    assert "next_cursor" not in out  # default mode unchanged
    for bad in ({"after": "garbage"}, {"after": "x|y"}, {"unacknowledged": "yes"}):
        assert ops.list_messages(m, bad)["code"] == "INVALID_PARAMS"


def test_newest_first_pages_are_stable_across_new_arrivals_and_foreign_rows(isolated_stores):
    ids = [_post_msg("external:alpha", summary=f"page{i}", idempotency_key=f"page-{i}", now=100.0)["message_id"]
           for i in range(5)]
    _post_msg("external:beta", summary="foreign", idempotency_key="page-foreign", now=99.0)
    mandate = _mandate("external:alpha", "nexus.inbox.read")
    first = ops_inbox.list_messages(mandate, {"limit": 2})
    assert first["has_more"]
    assert "next_cursor" not in first  # existing ascending resume contract stays separate
    newer = _post_msg("external:alpha", summary="new", idempotency_key="page-new", now=101.0)["message_id"]
    seen = [r["message_id"] for r in first["messages"]]
    page = first
    while page["has_more"]:
        page = ops_inbox.list_messages(mandate, {"limit": 2, "before": page["next_before"]})
        seen += [r["message_id"] for r in page["messages"]]
    assert seen == sorted(ids, reverse=True)
    assert newer not in seen
    assert ops_inbox.list_messages(mandate, {})["messages"][0]["message_id"] == newer
    for bad in [{"before": "broken"}, {"before": "nan|"}, {"before": "inf|"}, {"before": "100|", "after": "0|"}]:
        assert ops_inbox.list_messages(mandate, bad)["code"] == "INVALID_PARAMS"


@pytest.mark.parametrize('order', ['asc', 'desc'])
def test_thread_keyset_pages_equal_timestamps_and_current_acl(monkeypatch, order):
    records = {f'm{i:03}': {'message_id': f'm{i:03}', 'thread_id': 'thr_page',
        'created_at': 123.0, 'sender_principal': 'external:alpha'} for i in range(125)}
    records['foreign'] = {'message_id': 'foreign', 'thread_id': 'thr_page', 'created_at': 123.0,
                          'sender_principal': 'external:beta'}
    monkeypatch.setattr(nexus_inbox, '_load', lambda: records)
    mandate = _mandate('external:alpha', 'nexus.thread.read')
    params = {'thread_id': 'thr_page', 'limit': 30, 'order': order, 'include_bodies': False}
    seen = []
    while True:
        page = ops_inbox.read_thread(mandate, params)
        seen.extend(r['message_id'] for r in page['messages'])
        assert page['message_count'] == 125
        if not page['has_more']: break
        params['cursor'] = page['next_cursor']
    assert seen == sorted((k for k in records if k != 'foreign'), reverse=order == 'desc')
    assert len(set(seen)) == 125
    records.clear()
    assert ops_inbox.read_thread(mandate, params)['code'] == 'not_found'


def test_thread_new_arrival_does_not_shift_older_page(monkeypatch):
    records = {f'm{i}': {'message_id': f'm{i}', 'thread_id': 'thr_page', 'created_at': i,
                        'sender_principal': 'external:alpha'} for i in range(5)}
    monkeypatch.setattr(nexus_inbox, '_load', lambda: records)
    m = _mandate('external:alpha', 'nexus.thread.read')
    p = {'thread_id': 'thr_page', 'limit': 2, 'order': 'desc', 'include_bodies': False}
    first = ops_inbox.read_thread(m, p)
    records['new'] = {'message_id': 'new', 'thread_id': 'thr_page', 'created_at': 10,
                      'sender_principal': 'external:alpha'}
    second = ops_inbox.read_thread(m, {**p, 'cursor': first['next_cursor']})
    assert [r['message_id'] for r in second['messages']] == ['m2', 'm1']


@pytest.mark.parametrize('extra', [{'cursor': 'nan|x'}, {'cursor': True}, {'cursor': 'x'*161},
                                  {'order': 'random'}, {'limit': True}, {'limit': 0}])
def test_thread_rejects_bad_page_bounds(extra):
    out = ops_inbox.read_thread(_mandate('external:alpha', 'nexus.thread.read'), {'thread_id': 'thr_a', **extra})
    assert out['code'] == 'INVALID_PARAMS'
