"""Tests for Nexus detail read operations (evidence, workforce, decisions, outbox).

Verifies:
1. Complete contracts, registry/gate alignment, read-only flags, and no duplicate
   `tasks.read` (since `task.read` + `tasks.search` already exist in `nexus_ops_inbox`).
2. Fail-closed authorisation: unknown external principals, revoked principals,
   household roles without capability, missing principal_id, and missing per-op
   capabilities are all refused (`DENIED`), and `act()` refuses with `WRONG_GATE`.
3. Functional behaviour, fail-closed unknown/invalid IDs (`NOT_FOUND` /
   `INVALID_PARAMS`), principal scoping + anti-probing, redaction, and strict
   read-only invariants for `evidence.read`, `workforce.read`, `decisions.read`
   (via `behavioral_decisions`), and `outbox.read`.
"""
from __future__ import annotations

import inspect
import json
import sqlite3
from contextlib import contextmanager
from dataclasses import fields
from pathlib import Path
from typing import Any

import pytest

from core.runtime import db as runtime_db
from core.runtime import db_agent_runtime, db_core, db_decisions, db_inbox, state_store
from core.services import (
    behavioral_decisions,
    mcp_capabilities as gate,
    nexus_collaboration as nx,
    nexus_inbox,
    nexus_operations as ops_registry,
    nexus_ops_reads as ops_reads,
)
from core.services.nexus_events import outbox as nexus_outbox

EXPECTED_OPS = {
    "evidence.read": ("evidence", "nexus.evidence.read"),
    "workforce.read": ("workforce", "nexus.workforce.read"),
    "decisions.read": ("decisions", "decisions.read"),
    "outbox.read": ("inbox", "nexus.inbox.read"),
}


@pytest.fixture
def isolated_env(monkeypatch, tmp_path, ejeren_er_bjorn):
    """Real SQLite DB + isolated state_store + isolated nexus inbox directory."""
    db_path = tmp_path / "jarvis_test.db"

    @contextmanager
    def _connect():
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    monkeypatch.setattr(db_core, "connect", _connect)
    monkeypatch.setattr(runtime_db, "connect", _connect)
    monkeypatch.setattr(db_decisions, "connect", _connect)
    monkeypatch.setattr(db_agent_runtime, "connect", _connect)
    monkeypatch.setattr(db_inbox, "connect", _connect)
    monkeypatch.setattr(db_inbox, "_skema_klar", False)
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(nexus_inbox, "_root", lambda: tmp_path / "nexus" / "inbox")
    monkeypatch.setattr(behavioral_decisions, "_GATE_SPOR", tmp_path / "logs" / "relevans_gate.jsonl")
    monkeypatch.setattr(behavioral_decisions, "_GATE_SPOR_FEJL", tmp_path / "logs" / "relevans_gate_fejl.jsonl")

    # Initialise runtime_state_kv for behavioral_decisions.get_decision_with_reviews
    with _connect() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS runtime_state_kv ("
            "key TEXT PRIMARY KEY, value TEXT, updated_at TEXT)"
        )

    return tmp_path, db_path, _connect


def _chatgpt_mandate() -> dict[str, Any]:
    mandate = nx.resolve_external("external:chatgpt")
    assert mandate is not None
    return mandate


def _custom_mandate(principal_id: str, *caps: str, state: str = "active") -> dict[str, Any]:
    return {
        "principal_id": principal_id,
        "role": "external_peer",
        "state": state,
        "capabilities": frozenset(caps),
    }


def _owner_mandate() -> tuple[dict[str, Any], str, str]:
    return {"principal_id": "bjorn", "capabilities": frozenset({"*"})}, "owner", "bjorn"


def _post_nexus_msg(
    principal_id: str,
    *,
    message_type: str = "evidence",
    summary: str = "Evidence summary",
    body: str = "Verified output line.",
    idempotency_key: str,
    evidence_refs: list[str] | None = None,
    correlation_id: str = "corr-1",
    now: float = 1700000000.0,
) -> dict[str, Any]:
    m = _custom_mandate(principal_id, "message.propose", "collaboration.read")
    out = nexus_inbox.post_to_jarvis(
        m,
        message_type=message_type,
        summary=summary,
        body=body,
        idempotency_key=idempotency_key,
        evidence_refs=evidence_refs,
        correlation_id=correlation_id,
        now=now,
    )
    assert out["status"] == "ok", out
    return out


# ── 1. Contracts, registry/gate alignment & no duplicate tasks.read ──────
def test_contracts_complete_and_read_only() -> None:
    assert set(ops_reads.OPERATIONS) == set(EXPECTED_OPS)
    required_fields = {f.name for f in fields(ops_reads.Operation)}
    for op_id, (expected_domain, expected_cap) in EXPECTED_OPS.items():
        op = ops_reads.OPERATIONS[op_id]
        assert op.id == op_id
        assert required_fields <= set(vars(op))
        assert op.domain == expected_domain
        assert op.capability == expected_cap
        assert op.mutation is False
        assert op.approval == "none"
        assert op.status == "implemented"
        assert callable(op.load)
        assert "." in op.service
        assert op_id in ops_registry.OPERATIONS
        assert gate.required_for_operation(op_id) == (expected_cap, False)
        assert "load" not in op.public()


def test_tasks_read_already_covered_by_task_read_and_not_duplicated() -> None:
    assert "task.read" in ops_registry.OPERATIONS
    assert ops_registry.OPERATIONS["task.read"].load is not None
    assert "tasks.search" in ops_registry.OPERATIONS
    assert ops_registry.OPERATIONS["tasks.search"].load is not None
    assert "tasks.read" not in ops_reads.OPERATIONS
    assert "tasks.read" not in ops_registry.OPERATIONS


def test_chatgpt_mandate_can_discover_all_four_reads(isolated_env) -> None:
    mandate = _chatgpt_mandate()
    caps = frozenset(mandate["capabilities"])
    cat = ops_registry.catalogue(caps)
    assert cat["status"] == "ok"
    discovered = {entry["id"] for entry in cat["operations"]}
    assert set(EXPECTED_OPS) <= discovered
    for op_id in EXPECTED_OPS:
        desc = ops_registry.describe(op_id, caps)
        assert desc["status"] == "ok"
        assert desc["operation"]["id"] == op_id


def test_no_dynamic_dispatch_in_module() -> None:
    source = inspect.getsource(ops_reads)
    assert "importlib" not in source
    assert "__import__" not in source
    assert "eval(" not in source
    assert "exec(" not in source


@pytest.mark.parametrize("op_id", sorted(EXPECTED_OPS))
def test_read_operations_refused_through_act(op_id: str) -> None:
    mandate, role, uid = _owner_mandate()
    out = ops_registry.act(mandate, role, uid, op_id, {})
    assert out["status"] == "error"
    assert out["code"] == "WRONG_GATE"


# ── 2. Unknown principal, revocation & principal-scope enforcement ───────
@pytest.mark.parametrize("op_id", sorted(EXPECTED_OPS))
def test_unknown_external_principal_is_refused(isolated_env, op_id: str) -> None:
    """An unregistered external principal is rejected fail-closed even with a forged mandate."""
    assert nx.resolve_external("external:unknown") is None

    # No mandate
    out_none = ops_registry.read(None, "external_peer", "external:unknown", op_id, {})
    assert out_none["status"] == "error"
    assert out_none["code"] == "DENIED"

    # Forged mandate carrying the operation's capability
    cap = EXPECTED_OPS[op_id][1]
    forged = _custom_mandate("external:unknown", cap, "nexus.read")
    out_forged = ops_registry.read(forged, "external_peer", "external:unknown", op_id, {})
    assert out_forged["status"] == "error"
    assert out_forged["code"] == "DENIED"


@pytest.mark.parametrize("op_id", sorted(EXPECTED_OPS))
def test_revoked_external_principal_is_refused(isolated_env, op_id: str) -> None:
    mandate = _chatgpt_mandate()
    rev = nx.revoke_principal("external:chatgpt", reason="test")
    assert rev["status"] == "ok"

    out = ops_registry.read(mandate, "external_peer", "external:chatgpt", op_id, {})
    assert out["status"] == "error"
    assert out["code"] == "DENIED"


@pytest.mark.parametrize("op_id", sorted(EXPECTED_OPS))
@pytest.mark.parametrize("role", ["guest", "member", "partner"])
def test_household_non_owner_roles_refused(isolated_env, op_id: str, role: str) -> None:
    mandate = {"principal_id": f"user-{role}", "capabilities": list(gate.capabilities_for_role(role))}
    out = ops_registry.read(mandate, role, f"user-{role}", op_id, {})
    assert out["status"] == "error"
    assert out["code"] == "DENIED"


@pytest.mark.parametrize("op_id", sorted(EXPECTED_OPS))
def test_direct_handler_refuses_missing_capability_or_inactive_mandate(op_id: str) -> None:
    handler = ops_reads.OPERATIONS[op_id].load
    assert handler is not None

    with pytest.raises(ops_reads.OperationRefused) as no_mandate:
        handler(None, {})
    assert no_mandate.value.code == "DENIED"

    with pytest.raises(ops_reads.OperationRefused) as no_pid:
        handler({"capabilities": [EXPECTED_OPS[op_id][1]]}, {})
    assert no_pid.value.code == "DENIED"

    with pytest.raises(ops_reads.OperationRefused) as revoked:
        handler(_custom_mandate("external:chatgpt", EXPECTED_OPS[op_id][1], state="revoked"), {})
    assert revoked.value.code == "DENIED"

    with pytest.raises(ops_reads.OperationRefused) as wrong_cap:
        handler(_custom_mandate("external:chatgpt", "nexus.read"), {})
    assert wrong_cap.value.code == "DENIED"


# ── 3. evidence.read ─────────────────────────────────────────────────────
def test_evidence_read_returns_own_redacted_record_without_paths(isolated_env) -> None:
    tmp_path, _, _ = isolated_env
    posted = _post_nexus_msg(
        "external:chatgpt",
        message_type="evidence",
        summary="Check result for https://internal.example/secret",
        body=(
            "Observed 3 green checks.\n"
            "API_KEY=supersecretvalue123\n"
            "token sk-live-abcdef1234567890\n"
            "-----BEGIN RSA PRIVATE KEY-----\n"  # pragma: allowlist secret
            "MIIBOgIBAAJBALeak\n"
            "-----END RSA PRIVATE KEY-----\n"
            "Final line OK."
        ),
        idempotency_key="ev-1",
        evidence_refs=["ref-001", "/home/bs/.jarvis-v2/secret.json"],
        correlation_id="corr-ev-1",
    )
    msg_id = posted["message_id"]

    store_file = tmp_path / "state" / f"{nexus_inbox.STORE}.json"
    before_bytes = store_file.read_bytes()

    mandate = _chatgpt_mandate()
    out = ops_registry.read(
        mandate, "external_peer", "external:chatgpt", "evidence.read", {"evidence_id": msg_id}
    )
    assert out["status"] == "ok", out
    ev = out["result"]["evidence"]
    assert ev["evidence_id"] == msg_id
    assert ev["message_type"] == "evidence"
    assert ev["sender_principal"] == "external:chatgpt"
    assert ev["correlation_id"] == "corr-ev-1"
    assert ev["body_available"] is True
    assert "Observed 3 green checks." in ev["body"]
    assert "Final line OK." in ev["body"]
    assert "supersecretvalue123" not in ev["body"]
    assert "sk-live-abcdef1234567890" not in ev["body"]
    assert "MIIBOgIBAAJBALeak" not in ev["body"]
    assert "https://internal.example" not in ev["summary"]
    assert "/home/bs/" not in json.dumps(ev)
    assert "body_path" not in ev
    assert ev["evidence_refs"][0] == "ref-001"
    assert ev["evidence_refs"][1] == "[redacted]"

    # Strictly read-only: store file byte-identical
    assert store_file.read_bytes() == before_bytes


def test_evidence_read_fail_closed_unknown_invalid_non_evidence_and_foreign(isolated_env) -> None:
    foreign = _post_nexus_msg(
        "external:other",
        message_type="evidence",
        summary="Other principal's evidence",
        body="Private foreign body",
        idempotency_key="ev-foreign",
    )
    question = _post_nexus_msg(
        "external:chatgpt",
        message_type="question",
        summary="Not an evidence record",
        body="Just a question",
        idempotency_key="q-own",
    )
    mandate = _chatgpt_mandate()

    missing = ops_registry.read(
        mandate, "external_peer", "external:chatgpt", "evidence.read", {"evidence_id": "nxm_doesnotexist"}
    )
    assert missing["status"] == "error" and missing["code"] == "NOT_FOUND"

    # Anti-probing: foreign evidence returns identical error to nonexistent
    foreign_resp = ops_registry.read(
        mandate, "external_peer", "external:chatgpt", "evidence.read", {"evidence_id": foreign["message_id"]}
    )
    assert foreign_resp == missing

    # Non-evidence message cannot be read via evidence.read
    wrong_type = ops_registry.read(
        mandate, "external_peer", "external:chatgpt", "evidence.read", {"evidence_id": question["message_id"]}
    )
    assert wrong_type == missing

    # Invalid / traversal / missing params
    for bad in ({}, {"evidence_id": ""}, {"evidence_id": "../secret"}, {"evidence_id": 123}):
        resp = ops_registry.read(mandate, "external_peer", "external:chatgpt", "evidence.read", bad)
        assert resp["status"] == "error" and resp["code"] == "INVALID_PARAMS"


def test_evidence_read_refuses_symlink_body(isolated_env) -> None:
    tmp_path, _, _ = isolated_env
    posted = _post_nexus_msg(
        "external:chatgpt",
        message_type="evidence",
        summary="Symlink test",
        body="Original",
        idempotency_key="ev-sym",
    )
    msg_id = posted["message_id"]
    body_path = Path(nexus_inbox._root()) / f"{msg_id}.md"
    outside = tmp_path / "outside_secret.txt"
    outside.write_text("TOP SECRET OUTSIDE", encoding="utf-8")
    body_path.unlink()
    body_path.symlink_to(outside)

    mandate = _chatgpt_mandate()
    out = ops_registry.read(
        mandate, "external_peer", "external:chatgpt", "evidence.read", {"evidence_id": msg_id}
    )
    assert out["status"] == "ok"
    ev = out["result"]["evidence"]
    assert ev["body"] is None
    assert ev["body_available"] is False


# ── 4. workforce.read ────────────────────────────────────────────────────
def test_workforce_read_returns_reduced_agent_detail_and_no_prompts(isolated_env) -> None:
    _, _, _connect = isolated_env
    db_agent_runtime.create_agent_registry_entry(
        agent_id="agent-alpha",
        role="executor",
        goal="Inspect metrics without leaking /home/bs/private.txt",
        status="active",
        lane="cheap",
        provider="openai",
        model="gpt-5-mini",
        system_prompt="SECRET SYSTEM PROMPT",
        tool_policy="read_only",
        allowed_tools_json=json.dumps(["read_file", "search"]),
        budget_tokens=10_000,
        max_turns=8,
        context_json=json.dumps({"secret_ctx": "NEVER LEAK"}),
    )
    db_agent_runtime.create_agent_run(
        run_id="run-alpha-1",
        agent_id="agent-alpha",
        status="completed",
        execution_mode="solo-task",
        provider="openai",
        model="gpt-5-mini",
        input_tokens=500,
        output_tokens=120,
        cost_usd=0.001234,
        failure_reason="ok without /var/secret.log",
    )
    db_agent_runtime.create_agent_message(
        message_id="msg-alpha-1",
        thread_id="thr-alpha",
        agent_id="agent-alpha",
        direction="agent->runtime",
        role="assistant",
        kind="message",
        content="RAW INTERNAL MESSAGE CONTENT",
    )
    db_agent_runtime.create_agent_schedule(
        schedule_id="sched-alpha-1",
        agent_id="agent-alpha",
        schedule_kind="interval",
        next_fire_at="2026-12-03T15:00:00Z",
        active=True,
    )

    with _connect() as conn:
        before_updated = conn.execute(
            "SELECT updated_at FROM agent_registry WHERE agent_id = ?", ("agent-alpha",)
        ).fetchone()["updated_at"]

    mandate = _chatgpt_mandate()
    out = ops_registry.read(
        mandate, "external_peer", "external:chatgpt", "workforce.read", {"agent_id": "agent-alpha"}
    )
    assert out["status"] == "ok", out
    agent = out["result"]["agent"]
    assert agent["agent_id"] == "agent-alpha"
    assert agent["role"] == "executor"
    assert agent["status"] == "active"
    assert agent["allowed_tools"] == ["read_file", "search"]
    assert agent["run_count"] == 1
    assert agent["runs"][0]["run_id"] == "run-alpha-1"
    assert agent["runs"][0]["input_tokens"] == 500
    assert len(agent["schedules"]) == 1
    assert agent["schedules"][0]["schedule_id"] == "sched-alpha-1"
    assert agent["message_count"] == 1

    # No prompts, messages, tool_calls, policy dicts, or host paths leaked
    dumped = json.dumps(agent)
    assert "SECRET SYSTEM PROMPT" not in dumped
    assert "RAW INTERNAL MESSAGE CONTENT" not in dumped
    assert "NEVER LEAK" not in dumped
    assert "/home/bs/private.txt" not in dumped
    assert "messages" not in agent
    assert "tool_calls" not in agent
    assert "context" not in agent
    assert "effective_policy" not in agent

    # Strictly read-only
    with _connect() as conn:
        after_updated = conn.execute(
            "SELECT updated_at FROM agent_registry WHERE agent_id = ?", ("agent-alpha",)
        ).fetchone()["updated_at"]
    assert after_updated == before_updated


def test_workforce_read_fail_closed_on_unknown_and_invalid_agent_id(isolated_env) -> None:
    mandate = _chatgpt_mandate()
    missing = ops_registry.read(
        mandate, "external_peer", "external:chatgpt", "workforce.read", {"agent_id": "agent-missing"}
    )
    assert missing["status"] == "error" and missing["code"] == "NOT_FOUND"

    for bad in ({}, {"agent_id": ""}, {"agent_id": "../etc"}, {"agent_id": 42}):
        resp = ops_registry.read(mandate, "external_peer", "external:chatgpt", "workforce.read", bad)
        assert resp["status"] == "error" and resp["code"] == "INVALID_PARAMS"


# ── 5. decisions.read ────────────────────────────────────────────────────
def test_decisions_read_single_and_list_uses_behavioral_decisions(isolated_env, monkeypatch) -> None:
    tmp_path, _, _connect = isolated_env
    d1 = behavioral_decisions.create_decision(
        directive="Always verify paths before asserting.",
        rationale="Prevents hallucinated paths.",
        trigger_cue="before claiming a file exists",
        priority=80,
        created_by="jarvis",
    )
    d2 = behavioral_decisions.create_decision(
        directive="Never expose sk-live-secret999 in summaries.",
        rationale="Keep /home/bs/secrets safe.",
        priority=60,
        created_by="jarvis",
    )
    behavioral_decisions.revoke_decision(d2["decision_id"], reason="Superseded by central redaction")
    behavioral_decisions.review_decision(
        decision_id=d1["decision_id"],
        verdict="kept",
        note="Verified on /home/bs/test.py",
        evidence="All paths checked first.",
    )
    with _connect() as conn:
        conn.execute(
            "INSERT INTO runtime_state_kv (key, value, updated_at) VALUES (?, ?, ?)",
            (f"decision_signal_last_fired:{d1['decision_id']}", "2026-12-03T12:00:00Z", "2026-12-03T12:00:00Z"),
        )
        before_count = conn.execute("SELECT COUNT(*) AS c FROM behavioral_decisions").fetchone()["c"]

    # Spy to prove we reuse behavioral_decisions functions (no parallel reader)
    calls: list[str] = []
    orig_get = behavioral_decisions.get_decision_with_reviews
    orig_active = behavioral_decisions.list_active_decisions
    orig_all = behavioral_decisions.list_all_decisions

    def _wrap_get(*a, **kw):
        calls.append("get_decision_with_reviews")
        return orig_get(*a, **kw)

    def _wrap_active(*a, **kw):
        calls.append("list_active_decisions")
        return orig_active(*a, **kw)

    def _wrap_all(*a, **kw):
        calls.append("list_all_decisions")
        return orig_all(*a, **kw)

    monkeypatch.setattr(behavioral_decisions, "get_decision_with_reviews", _wrap_get)
    monkeypatch.setattr(behavioral_decisions, "list_active_decisions", _wrap_active)
    monkeypatch.setattr(behavioral_decisions, "list_all_decisions", _wrap_all)

    mandate = _chatgpt_mandate()

    # Single read with reviews
    one = ops_registry.read(
        mandate,
        "external_peer",
        "external:chatgpt",
        "decisions.read",
        {"decision_id": d1["decision_id"], "review_limit": 5},
    )
    assert one["status"] == "ok", one
    dec = one["result"]["decision"]
    assert dec["decision_id"] == d1["decision_id"]
    assert dec["directive"] == "Always verify paths before asserting."
    assert dec["last_fired_at"] == "2026-12-03T12:00:00Z"
    assert len(dec["recent_reviews"]) == 1
    assert dec["recent_reviews"][0]["verdict"] == "kept"
    assert "/home/bs/test.py" not in (dec["recent_reviews"][0]["note"] or "")

    # Default list (active only)
    active_list = ops_registry.read(
        mandate, "external_peer", "external:chatgpt", "decisions.read", {}
    )
    assert active_list["status"] == "ok"
    assert active_list["result"]["status_filter"] == "active"
    assert [d["decision_id"] for d in active_list["result"]["decisions"]] == [d1["decision_id"]]

    # Revoked filter + redaction of secret/path
    revoked_list = ops_registry.read(
        mandate, "external_peer", "external:chatgpt", "decisions.read", {"status": "revoked"}
    )
    assert revoked_list["status"] == "ok"
    assert revoked_list["result"]["count"] == 1
    rev_dec = revoked_list["result"]["decisions"][0]
    assert rev_dec["decision_id"] == d2["decision_id"]
    assert rev_dec["revoked_reason"] == "Superseded by central redaction"
    assert "sk-live-secret999" not in rev_dec["directive"]
    assert "/home/bs/secrets" not in (rev_dec["rationale"] or "")

    # All filter
    all_list = ops_registry.read(
        mandate, "external_peer", "external:chatgpt", "decisions.read", {"status": "all", "limit": 10}
    )
    assert all_list["status"] == "ok"
    assert all_list["result"]["count"] == 2

    assert calls == [
        "get_decision_with_reviews",
        "list_active_decisions",
        "list_all_decisions",
        "list_all_decisions",
    ]

    # Strictly read-only: DB row count unchanged and no relevans_gate telemetry written
    with _connect() as conn:
        after_count = conn.execute("SELECT COUNT(*) AS c FROM behavioral_decisions").fetchone()["c"]
    assert after_count == before_count
    assert not (tmp_path / "logs" / "relevans_gate.jsonl").exists()


def test_decisions_read_fail_closed_unknown_and_invalid_params(isolated_env) -> None:
    mandate = _chatgpt_mandate()
    missing = ops_registry.read(
        mandate, "external_peer", "external:chatgpt", "decisions.read", {"decision_id": "dec_missing"}
    )
    assert missing["status"] == "error" and missing["code"] == "NOT_FOUND"

    for bad in (
        {"decision_id": ""},
        {"decision_id": "../bad"},
        {"status": "bogus"},
        {"status": 123},
        {"limit": 0},
        {"limit": True},
        {"decision_id": "dec_x", "review_limit": -1},
    ):
        resp = ops_registry.read(mandate, "external_peer", "external:chatgpt", "decisions.read", bad)
        assert resp["status"] == "error" and resp["code"] == "INVALID_PARAMS"


# ── 6. outbox.read ───────────────────────────────────────────────────────
def test_outbox_read_own_event_redacts_secrets_and_filters_subscription(isolated_env) -> None:
    tmp_path, _, _ = isolated_env
    body_json = json.dumps({
        "type": "nexus.message.created",
        "data": {
            "correlation_id": "corr-outbox-1",
            "summary": "Probe delivered",
            "secret": "whsec_MUST_BE_STRIPPED",  # pragma: allowlist secret
            "callback_url": "https://secret.callback.example/hook",
        },
    })
    enq = nexus_outbox.enqueue_event(
        event_id="evt_own_001",
        event_name="nexus.message.created",
        principal_id="external:chatgpt",
        subscription_ids=["sub_1", "sub_2"],
        body=body_json,
        rate_limit=30,
        rate_window=600,
        now=1700000100.0,
    )
    assert enq["status"] == "queued"

    # Simulate an attempt log entry with a sensitive URL in last_error
    data = nexus_outbox._load()
    row_key = nexus_outbox.record_key("evt_own_001", "sub_1")
    data[row_key]["state"] = "delivered"
    data[row_key]["attempts"] = 1
    data[row_key]["last_status"] = 200
    data[row_key]["last_error"] = "transient error at https://callback.internal/path"
    data[row_key]["claimed_by"] = "worker-pid-123"
    data[row_key]["log"] = [
        {"at": 1700000105.0, "state": "delivered", "attempt": 1, "http_status": 200, "error": "", "redelivery": 0}
    ]
    nexus_outbox._save(data)

    store_file = tmp_path / "state" / f"{nexus_outbox.STORE}.json"
    before_bytes = store_file.read_bytes()

    mandate = _chatgpt_mandate()
    out = ops_registry.read(
        mandate, "external_peer", "external:chatgpt", "outbox.read", {"event_id": "evt_own_001"}
    )
    assert out["status"] == "ok", out
    res = out["result"]
    assert res["event_id"] == "evt_own_001"
    assert res["count"] == 2
    sub1 = next(d for d in res["deliveries"] if d["subscription_id"] == "sub_1")
    assert sub1["state"] == "delivered"
    assert sub1["last_status"] == 200
    assert sub1["correlation_id"] == "corr-outbox-1"
    assert len(sub1["log"]) == 1
    # `summary` bærer fritekst og redakteres af gateway-filteret (main 782aa6a50:
    # external:claude fandt værktøjsindhold i netop dette felt). `correlation_id`
    # er en strukturel nøgle og slipper igennem — den skal stadig være der.
    assert sub1["payload"]["data"]["correlation_id"] == "corr-outbox-1"
    assert "summary" not in sub1["payload"]["data"]
    # Secrets, callback URLs, internal lease metadata stripped/redacted
    dumped = json.dumps(res)
    assert "whsec_MUST_BE_STRIPPED" not in dumped
    assert "secret.callback.example" not in dumped
    assert "callback.internal" not in dumped
    assert "claimed_by" not in sub1
    assert "lease_until" not in sub1

    # Filter by subscription_id
    filtered = ops_registry.read(
        mandate,
        "external_peer",
        "external:chatgpt",
        "outbox.read",
        {"event_id": "evt_own_001", "subscription_id": "sub_2"},
    )
    assert filtered["status"] == "ok"
    assert filtered["result"]["count"] == 1
    assert filtered["result"]["deliveries"][0]["subscription_id"] == "sub_2"

    # Strictly read-only
    assert store_file.read_bytes() == before_bytes


def test_outbox_read_fail_closed_unknown_foreign_and_invalid(isolated_env) -> None:
    enq = nexus_outbox.enqueue_event(
        event_id="evt_foreign_001",
        event_name="nexus.message.created",
        principal_id="external:other",
        subscription_ids=["sub_other"],
        body=json.dumps({"data": {"correlation_id": "corr-other"}}),
        rate_limit=30,
        rate_window=600,
        now=1700000200.0,
    )
    assert enq["status"] == "queued"

    mandate = _chatgpt_mandate()
    missing = ops_registry.read(
        mandate, "external_peer", "external:chatgpt", "outbox.read", {"event_id": "evt_nonexistent"}
    )
    assert missing["status"] == "error" and missing["code"] == "NOT_FOUND"

    # Anti-probing: foreign principal's event returns identical error to nonexistent
    foreign = ops_registry.read(
        mandate, "external_peer", "external:chatgpt", "outbox.read", {"event_id": "evt_foreign_001"}
    )
    assert foreign == missing

    # Invalid params
    for bad in ({}, {"event_id": ""}, {"event_id": "../x"}, {"event_id": "evt_x", "subscription_id": ""}):
        resp = ops_registry.read(mandate, "external_peer", "external:chatgpt", "outbox.read", bad)
        assert resp["status"] == "error" and resp["code"] == "INVALID_PARAMS"
