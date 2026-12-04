"""K1–K3 proposal acceptance and terminal-outcome system notifications.

Verifies the full observable delivery contract in isolated tmp stores:
- K1: Automatic acceptance notification when an external proposal is handed over.
- K2: Explicit opt-in room delivery (hash-bound + membership checked) with fail-closed fallback
  to the requester's direct inbox.
- K3: Exactly one terminal outcome notification per accepted task (completed, dismissed,
  forward-compat cancelled/expired; recoverable failed/blocked keep the obligation open and carry
  their reason into the terminal notice).
- K4/K5/K6: Verified ``system:central`` provenance (HMAC), ``system_notice`` / ``automatic=True``,
  no wakeups / no reply loops, and three separate status axes.
- Crash / restart recovery via ``nexus_response_gate.reconcile()`` with zero loss and zero duplicates.
"""
from __future__ import annotations

import importlib
from typing import Any

import pytest

from core.runtime import state_store
from core.services import (
    nexus_attention,
    nexus_collaboration as nx,
    nexus_inbox,
    nexus_ops_inbox,
    nexus_peer_messaging as peer,
    nexus_peer_rooms as rooms,
    nexus_response_gate as gate,
    nexus_sender_proof,
    side_tasks,
)

TEST_KEK = "11" * 32


@pytest.fixture
def isolated_env(tmp_path, monkeypatch):
    """Fully isolated Nexus + side_tasks + KEK environment — never touches live ~/.jarvis-v2."""
    state_dir = tmp_path / "state"
    nexus_dir = tmp_path / "nexus"
    state_dir.mkdir(mode=0o700)
    nexus_dir.mkdir(mode=0o700)
    monkeypatch.setenv("JARVIS_STATE_DIR", str(state_dir))
    monkeypatch.setenv("JARVIS_NEXUS_DIR", str(nexus_dir))
    monkeypatch.setenv("JARVISX_ENCRYPTION_KEK", TEST_KEK)
    monkeypatch.setattr(state_store, "_STATE_DIR", state_dir)
    monkeypatch.setattr(side_tasks, "_luk_indbakke_poster", lambda *a, **kw: {"lukket": 0})
    monkeypatch.setattr(side_tasks, "_annuller_vaekning_id", lambda *_a, **_kw: None)
    return tmp_path


def _mandate(principal: str) -> dict[str, Any]:
    m = nx.resolve_principal(principal)
    assert m is not None, f"principal {principal!r} must resolve"
    return m


def _submit_approve_handover(
    principal: str = "external:claude",
    *,
    title: str = "Undersøg K1-K3 leverance",
    prompt: str = "Læs og verificér tilstand uden sideeffekter.",
    rationale: str = "Verifikation af bestilling",
    room_id: str = "",
    approver: str = "bjorn",
) -> tuple[dict[str, Any], str, str]:
    m = _mandate(principal)
    sub = nx.submit_proposal(m, title=title, prompt=prompt, rationale=rationale, room_id=room_id)
    assert sub["status"] == "ok", sub
    prop = sub["proposal"]
    pid = prop["proposal_id"]
    app = nx.approve_proposal(pid, approver=approver, expected_hash=prop["payload_hash"])
    assert app["status"] == "ok", app
    ho = nx.hand_over(pid, actor="jarvis")
    assert ho["status"] == "ok", ho
    return ho["proposal"], pid, ho["side_task_id"]


def _assert_system_notice_contract(
    *,
    principal_mandate: dict[str, Any],
    message_id: str,
    expected_room_id: str,
    expected_recipient: str,
    expected_task_id: str,
    expected_proposal_id: str,
) -> tuple[dict[str, Any], str]:
    """Assert K4/K5/K6 invariants on the stored row, status API, and body text."""
    raw = nexus_inbox._load().get(message_id)
    assert isinstance(raw, dict), f"message {message_id!r} missing from nexus_messages"
    assert raw["sender_principal"] == "system:central"
    assert raw["message_type"] == "system_notice"
    assert raw["automatic"] is True
    assert raw["auto_reply"] is False
    assert raw["room_id"] == expected_room_id
    assert raw["recipient_principal"] == expected_recipient
    assert raw["task_id"] == expected_task_id
    assert raw["correlation_id"] == expected_proposal_id
    assert raw["summary"].startswith("[SYSTEM · AUTO]")
    assert raw["notification_event_ids"] == []
    assert raw["notification_suppressed_reason"] == "system_notification_no_wake"
    assert nexus_sender_proof.verify_record(raw)["state"] == "verified"
    assert nexus_attention.er_opmaerksomhedskraevende(raw) is False

    st = peer.message_status(principal_mandate, message_id)
    assert st["status"] == "ok", st
    assert st["sender_principal"] == "system:central"
    assert st["automatic"] is True
    assert st["auto_reply"] is False
    assert st["delivery_status"] == "stored"
    assert st["read_status"] == "unread"
    assert st["model_activation_status"] == "not_activated"
    assert st["notification_event_ids"] == []
    assert st["notification_suppressed_reason"] == "system_notification_no_wake"
    assert st["sender_proof"]["state"] == "verified"

    read_res = nexus_ops_inbox.read_message(principal_mandate, {"message_id": message_id})
    assert read_res["status"] == "ok", read_res
    body = read_res["message"]["body"]
    assert "sender: system:central" in body
    assert "automatic: true" in body
    assert "Automatic system notification from Centralen (system:central)" in body
    assert f"proposal_id: {expected_proposal_id}" in body
    assert f"side_task_id: {expected_task_id}" in body
    return raw, body


# ── K1 + K2: Accept delivery (direct inbox vs room + isolation + fail-closed) ──

def test_k1_accept_delivers_once_to_direct_inbox_with_isolation(isolated_env) -> None:
    claude = _mandate("external:claude")
    chatgpt = _mandate("external:chatgpt")

    prop, pid, sid = _submit_approve_handover("external:claude")

    listed = nexus_ops_inbox.list_messages(claude, {"limit": 20})
    assert listed["status"] == "ok"
    assert len(listed["messages"]) == 1
    msg = listed["messages"][0]
    assert msg["automatic"] is True
    assert msg["auto_reply"] is False
    mid = msg["message_id"]

    _, body = _assert_system_notice_contract(
        principal_mandate=claude,
        message_id=mid,
        expected_room_id="",
        expected_recipient="external:claude",
        expected_task_id=sid,
        expected_proposal_id=pid,
    )
    assert "status: handed_over" in body
    assert f"approved_hash: {prop['approved_hash']}" in body

    # Isolation boundary: another external principal sees nothing and cannot probe the message.
    other_list = nexus_ops_inbox.list_messages(chatgpt, {"limit": 20})
    assert other_list["status"] == "ok" and other_list["messages"] == []
    other_read = nexus_ops_inbox.read_message(chatgpt, {"message_id": mid})
    assert other_read["status"] == "error" and other_read["code"] == "not_found"

    # Task history carries accept_notified with the exact message_id.
    hist = nexus_ops_inbox.task_history(claude, {"side_task_id": sid})
    assert hist["status"] == "ok", hist
    accept_events = [h for h in hist["proposal_history"] if h["event"] == "accept_notified"]
    assert len(accept_events) == 1
    assert accept_events[0]["by"] == "system:central"
    assert accept_events[0]["message_id"] == mid


def test_k2_valid_room_receives_accept_and_outcome_and_binds_approved_hash(isolated_env) -> None:
    jarvis = _mandate("jarvis")
    claude = _mandate("external:claude")
    chatgpt = _mandate("external:chatgpt")

    created = rooms.create_room(
        jarvis,
        title="Fælles arbejdsrum",
        members=["jarvis", "external:claude", "external:chatgpt"],
    )
    assert created["status"] == "ok", created
    rid = created["room"]["room_id"]

    _, pid, sid = _submit_approve_handover("external:claude", room_id=rid)
    res = side_tasks.resolve(
        sid, decision="completed", lukket_af="jarvis",
        bevis="Verificeret alle tre leverancer i worktree med grønne tests.",
    )
    assert res["status"] == "ok", res

    room_view = rooms.read_room(claude, room_id=rid, include_bodies=True)
    assert room_view["status"] == "ok", room_view
    assert len(room_view["messages"]) == 2
    accept_msg, outcome_msg = room_view["messages"]

    _assert_system_notice_contract(
        principal_mandate=claude,
        message_id=accept_msg["message_id"],
        expected_room_id=rid,
        expected_recipient=f"room:{rid}",
        expected_task_id=sid,
        expected_proposal_id=pid,
    )
    _, out_body = _assert_system_notice_contract(
        principal_mandate=claude,
        message_id=outcome_msg["message_id"],
        expected_room_id=rid,
        expected_recipient=f"room:{rid}",
        expected_task_id=sid,
        expected_proposal_id=pid,
    )
    assert "status: completed" in out_body
    assert "closure_bevis: Verificeret alle tre leverancer" in out_body

    # Room peer (member) can also read the shared room notices.
    peer_view = rooms.read_room(chatgpt, room_id=rid, include_bodies=False)
    assert peer_view["status"] == "ok" and len(peer_view["messages"]) == 2


def test_k2_room_id_validation_and_hash_binding_and_fail_closed_fallback(isolated_env) -> None:
    jarvis = _mandate("jarvis")
    claude = _mandate("external:claude")
    chatgpt = _mandate("external:chatgpt")

    # Non-existent room rejected anti-probing on submit.
    bad = nx.submit_proposal(claude, title="T", prompt="P", room_id="room_does_not_exist")
    assert bad["status"] == "error" and bad["code"] == "not_found"

    # Room where requester is NOT a member is rejected with same not_found.
    private_room = rooms.create_room(jarvis, title="Kun ChatGPT", members=["jarvis", "external:chatgpt"])
    private_rid = private_room["room"]["room_id"]
    unauth = nx.submit_proposal(claude, title="T", prompt="P", room_id=private_rid)
    assert unauth["status"] == "error" and unauth["code"] == "not_found"

    # Hash-binding: tampering room_id after owner approval invalidates hand_over.
    shared = rooms.create_room(jarvis, title="Delt rum", members=["jarvis", "external:claude"])
    rid = shared["room"]["room_id"]
    sub = nx.submit_proposal(claude, title="Hash-bundet", prompt="Kontrollér hash", room_id=rid)
    pid = sub["proposal"]["proposal_id"]
    assert nx.approve_proposal(pid, approver="bjorn", expected_hash=sub["proposal"]["payload_hash"])["status"] == "ok"
    data = nx._load()
    data[pid]["room_id"] = ""
    nx._save(data)
    ho = nx.hand_over(pid, actor="jarvis")
    assert ho["status"] == "error" and ho["code"] == "VERSION_MISMATCH"

    # Fail-closed fallback: room deactivated / member removed before delivery -> direct inbox.
    shared2 = rooms.create_room(jarvis, title="Midlertidigt rum", members=["jarvis", "external:claude", "external:chatgpt"])
    rid2 = shared2["room"]["room_id"]
    sub2 = nx.submit_proposal(claude, title="Fail-closed", prompt="Tjek fallback", room_id=rid2)
    pid2 = sub2["proposal"]["proposal_id"]
    assert nx.approve_proposal(pid2, approver="bjorn", expected_hash=sub2["proposal"]["payload_hash"])["status"] == "ok"
    # Remove requester from room before handover delivery.
    rm = rooms.remove_room_member(jarvis, room_id=rid2, member_principal="external:claude")
    assert rm["status"] == "ok", rm

    ho2 = nx.hand_over(pid2, actor="jarvis")
    assert ho2["status"] == "ok", ho2
    sid2 = ho2["side_task_id"]

    # Nothing leaked into the room; delivered directly to claude's inbox instead.
    room_after = rooms.read_room(chatgpt, room_id=rid2, include_bodies=False)
    assert room_after["status"] == "ok" and room_after["messages"] == []
    inbox = nexus_ops_inbox.list_messages(claude, {"limit": 20})
    assert len(inbox["messages"]) == 1
    _assert_system_notice_contract(
        principal_mandate=claude,
        message_id=inbox["messages"][0]["message_id"],
        expected_room_id="",
        expected_recipient="external:claude",
        expected_task_id=sid2,
        expected_proposal_id=pid2,
    )


# ── K3: Every outcome path + non-terminal failed/blocked handling ────────────

@pytest.mark.parametrize("terminal_case", ["completed", "dismissed", "failed_then_completed", "failed_then_dismissed", "blocked_then_dismissed"])
def test_k3_outcome_matrix_produces_exactly_one_outcome_notice(isolated_env, terminal_case: str) -> None:
    claude = _mandate("external:claude")
    _, pid, sid = _submit_approve_handover("external:claude", title=f"Case {terminal_case}")

    # Before terminal closure: only the 1 accept notice exists.
    assert len(nexus_ops_inbox.list_messages(claude, {"limit": 20})["messages"]) == 1

    if terminal_case == "completed":
        assert side_tasks.resolve(sid, decision="running", lukket_af="jarvis")["status"] == "ok"
        assert side_tasks.resolve(
            sid, decision="completed", lukket_af="jarvis",
            bevis="Målt commit og 12 grønne tests i arbejdsgrenen.",
        )["status"] == "ok"
        expected_snippets = [
            "status: completed",
            "lukket_af: jarvis",
            "closure_bevis: Målt commit og 12 grønne tests i arbejdsgrenen.",
        ]
    elif terminal_case == "dismissed":
        assert side_tasks.resolve(
            sid, decision="dismissed", lukket_af="bjorn",
            reason="Overhalet af nyere opgave",
        )["status"] == "ok"
        expected_snippets = [
            "status: dismissed",
            "lukket_af: bjorn",
            "dismiss_reason: Overhalet af nyere opgave",
        ]
    elif terminal_case == "failed_then_completed":
        # Reproduction of side-2743cd54b8: recoverable AGENT_NO_WRITE -> running -> completed.
        assert side_tasks.resolve(sid, decision="running", lukket_af="agent")["status"] == "ok"
        assert side_tasks.resolve(sid, decision="failed", lukket_af="agent", reason="AGENT_NO_WRITE på read-only agent")["status"] == "ok"
        # Non-terminal failed MUST NOT consume the single outcome notice slot.
        assert gate.reconcile()["outcome_sent"] == 0
        assert len(nexus_ops_inbox.list_messages(claude, {"limit": 20})["messages"]) == 1

        assert side_tasks.resolve(sid, decision="running", lukket_af="jarvis")["status"] == "ok"
        assert side_tasks.resolve(
            sid, decision="completed", lukket_af="jarvis",
            bevis="Rapporten var komplet og verificeret uden filskrivning.",
        )["status"] == "ok"
        expected_snippets = [
            "status: completed",
            "closure_bevis: Rapporten var komplet og verificeret",
            "last_failure_reason: AGENT_NO_WRITE på read-only agent",
        ]
    elif terminal_case == "failed_then_dismissed":
        assert side_tasks.resolve(sid, decision="running", lukket_af="agent")["status"] == "ok"
        assert side_tasks.resolve(sid, decision="failed", lukket_af="agent", reason="3 autonome forsøg udmattet")["status"] == "ok"
        assert len(nexus_ops_inbox.list_messages(claude, {"limit": 20})["messages"]) == 1
        assert side_tasks.resolve(
            sid, decision="dismissed", lukket_af="jarvis",
            reason="Lukket efter fejl — kræver manuel afklaring",
        )["status"] == "ok"
        expected_snippets = [
            "status: dismissed",
            "dismiss_reason: Lukket efter fejl",
            "last_failure_reason: 3 autonome forsøg udmattet",
        ]
    else:  # blocked_then_dismissed
        assert side_tasks.resolve(sid, decision="running", lukket_af="jarvis")["status"] == "ok"
        assert side_tasks.resolve(sid, decision="blocked", lukket_af="jarvis", reason="Afventer adgang til ekstern nøgle")["status"] == "ok"
        assert gate.reconcile()["outcome_sent"] == 0
        assert len(nexus_ops_inbox.list_messages(claude, {"limit": 20})["messages"]) == 1
        assert side_tasks.resolve(
            sid, decision="dismissed", lukket_af="bjorn",
            reason="Blokering kan ikke løses i denne runde",
        )["status"] == "ok"
        expected_snippets = [
            "status: dismissed",
            "dismiss_reason: Blokering kan ikke løses",
            "last_blocked_reason: Afventer adgang til ekstern nøgle",
        ]

    # Exactly 2 total messages: 1 accept + 1 outcome.
    msgs = nexus_ops_inbox.list_messages(claude, {"limit": 20})["messages"]
    assert len(msgs) == 2
    outcome_msgs = [m for m in msgs if "Afsluttet (" in m["summary"]]
    assert len(outcome_msgs) == 1
    out_mid = outcome_msgs[0]["message_id"]

    _, body = _assert_system_notice_contract(
        principal_mandate=claude,
        message_id=out_mid,
        expected_room_id="",
        expected_recipient="external:claude",
        expected_task_id=sid,
        expected_proposal_id=pid,
    )
    for snippet in expected_snippets:
        assert snippet in body, f"missing {snippet!r} in:\n{body}"

    # Reconciling again must not send duplicates.
    again = gate.reconcile()
    assert again["accept_sent"] == 0 and again["outcome_sent"] == 0
    assert len(nexus_ops_inbox.list_messages(claude, {"limit": 20})["messages"]) == 2

    # History contains exactly 1 accept_notified and 1 outcome_notified with message_ids.
    hist = nexus_ops_inbox.task_history(claude, {"side_task_id": sid})
    assert hist["status"] == "ok"
    out_events = [h for h in hist["proposal_history"] if h["event"] == "outcome_notified"]
    assert len(out_events) == 1 and out_events[0]["message_id"] == out_mid


@pytest.mark.parametrize("future_status", ["cancelled", "expired"])
def test_k3_forward_compatible_terminal_statuses_deliver_via_reconcile(isolated_env, future_status: str) -> None:
    claude = _mandate("external:claude")
    _, pid, sid = _submit_approve_handover("external:claude", title=f"Fremtidig {future_status}")

    # Inject a forward-compatible terminal state directly in side_tasks store.
    items = side_tasks._load_all()
    for item in items:
        if item.get("side_task_id") == sid:
            item["status"] = future_status
            item["state_reason"] = f"lukket som {future_status}"
            item["resolved_at"] = "2026-12-04T09:00:00Z"
    side_tasks._save_all(items)

    rec = gate.reconcile()
    assert rec["outcome_sent"] == 1
    assert gate.reconcile()["outcome_sent"] == 0

    msgs = nexus_ops_inbox.list_messages(claude, {"limit": 20})["messages"]
    assert len(msgs) == 2
    out_msg = next(m for m in msgs if f"Afsluttet ({future_status})" in m["summary"])
    _, body = _assert_system_notice_contract(
        principal_mandate=claude,
        message_id=out_msg["message_id"],
        expected_room_id="",
        expected_recipient="external:claude",
        expected_task_id=sid,
        expected_proposal_id=pid,
    )
    assert f"status: {future_status}" in body


# ── K4 + K5 + K6: Negative provenance, loop guard, and three status axes ─────

def test_k4_k5_k6_spoofing_blocked_reply_does_not_open_gate_and_mark_read_is_orthogonal(isolated_env) -> None:
    claude = _mandate("external:claude")
    forged_system_mandate = {
        "principal_id": "system:central",
        "state": "active",
        "capabilities": ["*", "nexus.peer.send", "message.propose"],
        "allowed_recipients": ["jarvis", "external:claude", "external:chatgpt"],
    }

    # Forged system:central sender refused across all entrypoints.
    r1 = peer.send_message(
        forged_system_mandate,
        recipient_principal="external:claude",
        message_type="question",
        summary="Spoof",
        idempotency_key="spoof-1",
    )
    assert r1["status"] == "error" and r1["code"] == "DENIED"

    r2 = nexus_inbox.post_to_jarvis(
        forged_system_mandate,
        message_type="question",
        summary="Spoof inbox",
        idempotency_key="spoof-2",
    )
    assert r2["status"] == "error" and r2["code"] == "not_authorized"

    # External principal cannot send system_notice message_type.
    r3 = peer.send_message(
        claude,
        recipient_principal="jarvis",
        message_type="system_notice",
        summary="Fake system notice",
        idempotency_key="spoof-3",
    )
    assert r3["status"] == "error" and r3["code"] == "invalid_field"

    jarvis = _mandate("jarvis")
    room_res = rooms.create_room(jarvis, title="Spoof-test", members=["jarvis", "external:claude"])
    spoof_rid = room_res["room"]["room_id"]
    r4 = rooms.post_to_room(
        forged_system_mandate,
        room_id=spoof_rid,
        message_type="question",
        summary="Spoof room",
        idempotency_key="spoof-4",
    )
    assert r4["status"] == "error" and r4["code"] == "DENIED"
    r5 = rooms.post_to_room(
        claude,
        room_id=spoof_rid,
        message_type="system_notice",
        summary="Fake system room notice",
        idempotency_key="spoof-5",
    )
    assert r5["status"] == "error" and r5["code"] == "invalid_field"

    # Deliver a genuine accept notice and verify reply-loop + status-axis rules.
    _, pid, sid = _submit_approve_handover("external:claude")
    mid = nexus_ops_inbox.list_messages(claude, {"limit": 5})["messages"][0]["message_id"]

    # mark_read moves ONLY read_status; delivery_status and model_activation_status stay unchanged.
    mr = peer.mark_read(claude, mid)
    assert mr["status"] == "ok", mr
    st = peer.message_status(claude, mid)
    assert st["read_status"] == "read"
    assert st["delivery_status"] == "stored"
    assert st["model_activation_status"] == "not_activated"

    # An external reply referencing the system notice never opens a new response-gate obligation.
    fake_reply = {
        "sender_principal": "external:claude",
        "recipient_principal": "jarvis",
        "message_type": "task_request",
        "reply_to": mid,
    }
    cls = gate.classify_inbound(fake_reply)
    assert cls["class"] == "ordinary"
    assert cls["wake"] is False


# ── Restart / crash safety (R1, R2, R3) ─────────────────────────────────────

def test_r1_crash_after_handover_save_recovers_once_after_reload(isolated_env, monkeypatch) -> None:
    claude = _mandate("external:claude")
    sub = nx.submit_proposal(claude, title="R1 crash", prompt="Verificér genstart efter handover")
    pid = sub["proposal"]["proposal_id"]
    assert nx.approve_proposal(pid, approver="bjorn", expected_hash=sub["proposal"]["payload_hash"])["status"] == "ok"

    def _boom(**_kw):
        raise RuntimeError("simulated crash after hand_over save")

    monkeypatch.setattr(gate, "dispatch_proposal_notifications", _boom)
    ho = nx.hand_over(pid, actor="jarvis")
    assert ho["status"] == "ok"
    sid = ho["side_task_id"]

    # Immediately after crash: 0 messages delivered, but durable notification_state is pending.
    assert nexus_ops_inbox.list_messages(claude, {"limit": 20})["messages"] == []
    assert nx._load()[pid]["notification_state"]["accept"] == "pending"

    # Simulate process restart via module reload.
    importlib.reload(gate)
    importlib.reload(nx)

    rec1 = gate.reconcile()
    assert rec1["accept_sent"] == 1
    msgs = nexus_ops_inbox.list_messages(claude, {"limit": 20})["messages"]
    assert len(msgs) == 1
    _assert_system_notice_contract(
        principal_mandate=claude,
        message_id=msgs[0]["message_id"],
        expected_room_id="",
        expected_recipient="external:claude",
        expected_task_id=sid,
        expected_proposal_id=pid,
    )

    # Second reconcile after recovery: zero duplicates in messages or history.
    rec2 = gate.reconcile()
    assert rec2["accept_sent"] == 0
    assert len(nexus_ops_inbox.list_messages(claude, {"limit": 20})["messages"]) == 1
    hist = nexus_ops_inbox.task_history(claude, {"side_task_id": sid})
    assert len([h for h in hist["proposal_history"] if h["event"] == "accept_notified"]) == 1


@pytest.mark.parametrize("decision,kwargs", [
    ("completed", {"bevis": "Færdiggjort før simuleret genstart med verificeret resultat."}),
    ("dismissed", {"reason": "Afvist før simuleret genstart"}),
])
def test_r2_crash_after_resolve_save_recovers_once_after_reload(isolated_env, monkeypatch, decision: str, kwargs: dict[str, Any]) -> None:
    claude = _mandate("external:claude")
    _, pid, sid = _submit_approve_handover("external:claude", title=f"R2 {decision}")
    assert len(nexus_ops_inbox.list_messages(claude, {"limit": 20})["messages"]) == 1

    def _boom(**_kw):
        raise RuntimeError("simulated crash after resolve save")

    monkeypatch.setattr(gate, "dispatch_proposal_notifications", _boom)
    res = side_tasks.resolve(sid, decision=decision, lukket_af="jarvis", **kwargs)
    assert res["status"] == "ok"

    # Outcome not yet sent because dispatch crashed.
    assert len(nexus_ops_inbox.list_messages(claude, {"limit": 20})["messages"]) == 1

    # Restart + reconcile delivers exactly 1 outcome notice.
    importlib.reload(gate)
    importlib.reload(side_tasks)
    monkeypatch.setattr(side_tasks, "_luk_indbakke_poster", lambda *a, **kw: {"lukket": 0})
    monkeypatch.setattr(side_tasks, "_annuller_vaekning_id", lambda *_a, **_kw: None)

    rec1 = gate.reconcile()
    assert rec1["outcome_sent"] == 1
    msgs = nexus_ops_inbox.list_messages(claude, {"limit": 20})["messages"]
    assert len(msgs) == 2
    out_msg = next(m for m in msgs if f"Afsluttet ({decision})" in m["summary"])
    _assert_system_notice_contract(
        principal_mandate=claude,
        message_id=out_msg["message_id"],
        expected_room_id="",
        expected_recipient="external:claude",
        expected_task_id=sid,
        expected_proposal_id=pid,
    )

    assert gate.reconcile()["outcome_sent"] == 0
    assert len(nexus_ops_inbox.list_messages(claude, {"limit": 20})["messages"]) == 2


def test_r3_crash_after_message_write_before_state_update_deduplicates_cleanly(isolated_env, monkeypatch) -> None:
    claude = _mandate("external:claude")
    sub = nx.submit_proposal(claude, title="R3 partial crash", prompt="Test idempotens mellem lagre")
    pid = sub["proposal"]["proposal_id"]
    assert nx.approve_proposal(pid, approver="bjorn", expected_hash=sub["proposal"]["payload_hash"])["status"] == "ok"

    # Prevent hand_over from dispatching so we can simulate the exact mid-flight crash state:
    # message already written to nexus_messages, proposal notification_state still pending.
    monkeypatch.setattr(gate, "dispatch_proposal_notifications", lambda **_kw: {"accept_sent": 0, "outcome_sent": 0, "failed": 0})
    ho = nx.hand_over(pid, actor="jarvis")
    assert ho["status"] == "ok"
    prop = nx._load()[pid]
    sid = ho["side_task_id"]

    summary, body = gate._compose_accept_notice(prop)
    direct = peer.post_system_message(
        recipient_principal="external:claude",
        room_id="",
        thread_id=f"thr_prop_{pid}",
        task_id=sid,
        correlation_id=pid,
        summary=summary,
        body=body,
        idempotency_key=f"sys:prop:{pid}:accepted",
    )
    assert direct["status"] == "ok" and direct["duplicate"] is False
    mid = direct["message_id"]

    # Restore real dispatch and run reconcile -> must hit idempotent duplicate, keep same message_id, 1 total message.
    importlib.reload(gate)
    rec = gate.reconcile()
    assert rec["accept_sent"] == 1
    msgs = nexus_ops_inbox.list_messages(claude, {"limit": 20})["messages"]
    assert len(msgs) == 1
    assert msgs[0]["message_id"] == mid
    assert nx._load()[pid]["notification_state"]["accept"] == "sent"
    assert nx._load()[pid]["notification_state"]["accept_message_id"] == mid


def test_k1_k2_k3_chatgpt_via_proposal_submit_operation_and_room_delivery(isolated_env) -> None:
    """End-to-end through the Nexus gateway operation `proposal.submit` for external:chatgpt."""
    from core.services.nexus_ops_evidence_review import OPERATIONS

    jarvis = _mandate("jarvis")
    chatgpt = _mandate("external:chatgpt")
    claude = _mandate("external:claude")

    room_res = rooms.create_room(
        jarvis, title="ChatGPT + Jarvis rum", members=["jarvis", "external:chatgpt"],
    )
    assert room_res["status"] == "ok"
    rid = room_res["room"]["room_id"]

    sub = OPERATIONS["proposal.submit"].load(
        chatgpt,
        {
            "title": "ChatGPT status-tjek",
            "prompt": "Verificér leverance for external:chatgpt",
            "rationale": "K2 rum-levering",
            "kind": "read_only_task",
            "room_id": rid,
        },
    )
    assert sub["status"] == "ok", sub
    pid = sub["proposal"]["proposal_id"]
    assert sub["proposal"]["room_id"] == rid

    assert nx.approve_proposal(pid, approver="bjorn", expected_hash=sub["proposal"]["payload_hash"])["status"] == "ok"
    ho = nx.hand_over(pid, actor="jarvis")
    assert ho["status"] == "ok"
    sid = ho["side_task_id"]

    assert side_tasks.resolve(
        sid, decision="completed", lukket_af="jarvis",
        bevis="Leveret og verificeret i fælles rum for external:chatgpt.",
    )["status"] == "ok"

    rv = rooms.read_room(chatgpt, room_id=rid, include_bodies=True)
    assert rv["status"] == "ok" and len(rv["messages"]) == 2
    for m in rv["messages"]:
        _assert_system_notice_contract(
            principal_mandate=chatgpt,
            message_id=m["message_id"],
            expected_room_id=rid,
            expected_recipient=f"room:{rid}",
            expected_task_id=sid,
            expected_proposal_id=pid,
        )
    # Non-member external:claude cannot see the room or messages.
    assert rooms.read_room(claude, room_id=rid)["code"] == "not_found"
    assert nexus_ops_inbox.list_messages(claude, {"limit": 20})["messages"] == []


def test_r4_repeated_dispatch_and_reconcile_never_duplicates_messages_or_history(isolated_env) -> None:
    claude = _mandate("external:claude")
    _, pid, sid = _submit_approve_handover("external:claude", title="R4 idempotens")
    assert side_tasks.resolve(
        sid, decision="completed", lukket_af="jarvis",
        bevis="Idempotens verificeret på tværs af gentagne kald.",
    )["status"] == "ok"

    for _ in range(3):
        d = gate.dispatch_proposal_notifications(proposal_id=pid)
        assert d == {"accept_sent": 0, "outcome_sent": 0, "failed": 0}
        r = gate.reconcile()
        assert r["accept_sent"] == 0 and r["outcome_sent"] == 0

    msgs = nexus_ops_inbox.list_messages(claude, {"limit": 20})["messages"]
    assert len(msgs) == 2
    hist = nexus_ops_inbox.task_history(claude, {"side_task_id": sid})["proposal_history"]
    assert len([h for h in hist if h["event"] == "accept_notified"]) == 1
    assert len([h for h in hist if h["event"] == "outcome_notified"]) == 1

