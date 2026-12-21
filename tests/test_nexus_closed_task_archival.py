"""Targeted tests for honest archival of Nexus posts addressed to closed side tasks (side-5e0c082210)."""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager

import pytest

from core.runtime import db_inbox, state_store
from core.services import (
    nexus_attention,
    nexus_closed_task_policy as policy,
    nexus_collaboration as nx,
    nexus_inbox,
    nexus_response_gate as gate,
    side_tasks,
)
from core.tools import nexus_post_tool

NOW = 1_800_000_000.0
OWNER = "bjorn"
OWNER_S = "chat-owner-a"


@pytest.fixture
def env(monkeypatch, tmp_path, ejeren_er_bjorn):
    path = tmp_path / "inbox.db"

    @contextmanager
    def _connect():
        conn = sqlite3.connect(path)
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


def _mandate(principal: str = "external:chatgpt") -> dict:
    m = nx.resolve_external(principal)
    assert m is not None
    return m


def _create_side_task(title: str = "Secret internal task title") -> str:
    res = side_tasks.flag(
        title=title,
        prompt="Internal prompt that must not leak",
        tldr="Internal tldr",
        finding_key=f"test-{title}",
        autonomy_mode="none",
    )
    assert res["status"] == "ok", res
    return str(res["side_task_id"])


def _close_side_task(tid: str, decision: str = "completed") -> None:
    if decision == "completed":
        res = side_tasks.resolve(tid, decision="completed", bevis="Verified fix and full test pass")
    else:
        res = side_tasks.resolve(tid, decision="dismissed", reason="Superseded by newer task")
    assert res["status"] == "ok", res


def _post(key: str = "k1", **over) -> dict:
    args = {
        "message_type": "finding",
        "summary": "Observed behavior on task",
        "body": "Detailed evidence body.",
        "idempotency_key": key,
        "correlation_id": "cor-closed",
        "now": NOW,
    }
    args.update(over)
    return nexus_inbox.post_to_jarvis(_mandate(), **args)


@pytest.mark.parametrize("raw,expected", [
    ("side-948e90d9c0", "side-948e90d9c0"),
    ("task: side-948e90d9c0", "side-948e90d9c0"),
    ("task:side-948e90d9c0", "side-948e90d9c0"),
    ("  TASK:   side-01fdd8758a  ", "side-01fdd8758a"),
    ("nxm_1234567890", ""),
    ("task-1", ""),
    ("see side-948e90d9c0 for details", ""),
    ("", ""),
    (None, ""),
])
def test_extract_side_task_ref_formats(raw, expected):
    assert policy.extract_side_task_ref(raw) == expected


@pytest.mark.parametrize("decision", ["completed", "dismissed"])
@pytest.mark.parametrize("addressing", ["task_id", "reply_to_bare", "reply_to_prefixed"])
def test_finding_arriving_after_side_task_closed_is_archived_honestly(env, decision, addressing):
    tid = _create_side_task(title="Private title MUST NOT LEAK")
    _close_side_task(tid, decision=decision)

    extra = (
        {"task_id": tid}
        if addressing == "task_id"
        else {"reply_to": tid}
        if addressing == "reply_to_bare"
        else {"reply_to": f"task: {tid}"}
    )
    out = _post(key=f"k-{decision}-{addressing}", **extra)
    mid = out["message_id"]

    # Caller receives an honest archival outcome without leaking internal task details.
    assert out["status"] == "ok" and out["duplicate"] is False
    assert out["processing_status"] == "processed"
    assert out["read_status"] == "unread"
    assert out["archived"] is True
    assert out["archived_reason"] == policy.ARCHIVED_REASON_CLOSED_TASK
    assert set(out["closed_task"]) == {"side_task_id", "status", "resolved_at"}
    assert out["closed_task"]["side_task_id"] == tid
    assert out["closed_task"]["status"] == decision
    assert out["closed_task"]["resolved_at"]
    assert "Private title" not in str(out)

    # Message and 0600 body file are preserved; read axis is not faked.
    stored = nexus_inbox._load()[mid]
    assert os.path.isfile(stored["body_path"])
    assert stored["processing_status"] == "processed"
    assert stored["read_status"] == "unread"
    assert stored["archived_reason"] == policy.ARCHIVED_REASON_CLOSED_TASK
    assert tid in stored["processed_evidence"]

    # Gate record is archived, NOT awaiting_assessment.
    grec = gate._load()[mid]
    assert grec["gate_state"] == "archived_closed_task"
    assert grec["target_task_id"] == tid
    assert grec["obligation_open"] is False
    assert any(a["event"] == "archived_closed_task" and a["stage"] == "intake" for a in grec["audit"])
    assert gate.open_assessments(now=NOW)["count"] == 0

    # Inbox row is closed honestly, never wakes Jarvis, and drops out of unread/undecided counts.
    inbox_row = db_inbox.hent(bruger_id=OWNER, kilde_id=mid)
    assert inbox_row is not None and inbox_row["status"] == db_inbox.STATUS_DROP
    assert tid in str(inbox_row["afgjort_grund"])
    assert nexus_attention.er_opmaerksomhedskraevende(stored) is False
    assert nexus_attention.ulaeste_til_jarvis(nexus_inbox._load()) == []

    # nexus_post(handling="nye") stays clean; Mission Control counts archived_closed_task.
    nye = nexus_post_tool._exec_nexus_post({"handling": "nye"})
    assert nye["antal"] == 0 and nye.get("ubesluttede", 0) == 0
    surface = gate.mission_control_surface()
    assert surface["counts"]["archived_closed_task"] == 1
    assert surface["counts"]["awaiting_assessment"] == 0
    assert surface["items"][0]["target_task_id"] == tid
    assert surface["items"][0]["closed_task"]["side_task_id"] == tid

    # Sender's status query reports the same honest archival state.
    st = nexus_inbox.status(_mandate(), mid)
    assert st["status"] == "ok" and st["processing_status"] == "processed"
    assert st["archived"] is True and st["closed_task"]["side_task_id"] == tid

    # Attempting to decide an archived item fails closed.
    dec = gate.decide(mid, "accept", reason="try anyway", acting_session=OWNER_S, now=NOW)
    assert dec["status"] == "error" and dec["code"] == "archived_closed_task"

    # Idempotent retry preserves processed/archived state (does NOT flip back to pending).
    retry = _post(key=f"k-{decision}-{addressing}", **extra)
    assert retry["duplicate"] is True
    assert retry["message_id"] == mid
    assert retry["processing_status"] == "processed"
    assert retry["archived"] is True
    assert nexus_inbox._load()[mid]["processing_status"] == "processed"


def test_paused_side_task_stays_open_and_archives_immediately_when_completed(env):
    tid = _create_side_task(title="Paused task like side-cfdb2a0b95")
    assert side_tasks.resolve(tid, decision="paused", reason="Waiting on external input")["status"] == "ok"

    out = _post(key="k-paused", task_id=tid)
    mid = out["message_id"]
    assert out["processing_status"] == "pending"
    assert "archived" not in out
    assert gate._load()[mid]["gate_state"] == "awaiting_assessment"
    assert gate._load()[mid]["target_task_id"] == tid
    assert gate.open_assessments(now=NOW)["count"] == 1
    assert len(nexus_attention.ulaeste_til_jarvis(nexus_inbox._load())) == 1
    assert db_inbox.hent(bruger_id=OWNER, kilde_id=mid)["status"] == db_inbox.STATUS_AABEN

    # Reconcile does not archive an open/paused task.
    rec_before = gate.reconcile(now=NOW + 10)
    assert rec_before["archived_closed_task"] == 0
    assert gate.open_assessments(now=NOW + 10)["count"] == 1

    # Closing the task immediately archives the undecided gate item, message, and inbox row.
    _close_side_task(tid, decision="completed")
    assert gate._load()[mid]["gate_state"] == "archived_closed_task"
    assert gate.open_assessments(now=NOW + 20)["count"] == 0
    assert nexus_inbox._load()[mid]["processing_status"] == "processed"
    assert nexus_inbox._load()[mid]["read_status"] == "unread"
    assert nexus_attention.ulaeste_til_jarvis(nexus_inbox._load()) == []
    assert db_inbox.hent(bruger_id=OWNER, kilde_id=mid)["status"] == db_inbox.STATUS_DROP


def test_reconcile_archives_legacy_backlog_and_preserves_open_paused_task(env):
    # Reproduce the measured 21/12 shape: 5 completed side tasks + 1 paused side task,
    # with legacy gate records that predated the target_task_id field.
    closed_ids = [_create_side_task(title=f"Closed-{i}") for i in range(5)]
    paused_id = _create_side_task(title="Paused-open")
    assert side_tasks.resolve(paused_id, decision="paused", reason="Paused intentionally")["status"] == "ok"

    # Post 2 findings per task while all tasks are still open, then strip target_task_id
    # to simulate legacy records written before this fix.
    closed_mids = []
    for idx, tid in enumerate(closed_ids):
        m1 = _post(key=f"legacy-a-{idx}", task_id=tid)["message_id"]
        m2 = _post(key=f"legacy-b-{idx}", reply_to=f"task: {tid}")["message_id"]
        closed_mids.extend([m1, m2])
    paused_mid = _post(key="legacy-paused", task_id=paused_id)["message_id"]

    # Simulate legacy gate records lacking target_task_id + tasks already marked completed in store.
    gate_data = gate._load()
    for mid in closed_mids + [paused_mid]:
        gate_data[mid].pop("target_task_id", None)
        gate_data[mid].pop("closed_task", None)
    gate._save(gate_data)

    raw_tasks = side_tasks._load_all()
    for t in raw_tasks:
        if t["side_task_id"] in closed_ids:
            t["status"] = "completed"
            t["resolved_at"] = "2026-12-09T21:43:00+00:00"
    side_tasks._save_all(raw_tasks)

    assert gate.open_assessments(now=NOW)["count"] == 11

    res = gate.reconcile(now=NOW + 60)
    assert res["archived_closed_task"] == 10
    assert res["archived_closed_task_messages"] == 10
    assert gate.open_assessments(now=NOW + 60)["count"] == 1
    assert gate.open_assessments(now=NOW + 60)["items"][0]["message_id"] == paused_mid

    # Second reconcile is a strict no-op.
    again = gate.reconcile(now=NOW + 120)
    assert again["archived_closed_task"] == 0
    assert again["archived_closed_task_messages"] == 0


def test_already_accepted_obligation_is_not_archived_when_referenced_task_closes(env):
    tid = _create_side_task(title="Original task")
    mid = _post(key="k-accepted", task_id=tid)["message_id"]

    dec = gate.decide(
        mid,
        "accept",
        reason="Spawning follow-up task",
        consequences="1 task created",
        acting_session=OWNER_S,
        now=NOW + 10,
        activity=lambda: [{"session_id": OWNER_S, "last_owner_activity": NOW}],
        task_creator=lambda rec: {"status": "ok", "side_task_id": "side-followup01"},
        notifier=lambda rec, notice: True,
    )
    assert dec["status"] == "ok"

    _close_side_task(tid, decision="completed")
    gate.reconcile(now=NOW + 20)

    grec = gate._load()[mid]
    assert grec["gate_state"] == "decided"
    assert grec["obligation_open"] is True
    assert grec["task_id"] == "side-followup01"
    assert nexus_inbox._load()[mid]["processing_status"] == "pending"


def test_non_gated_message_and_reply_chain_targeting_closed_task_are_archived(env):
    tid = _create_side_task(title="Closed for chain test")
    # Earlier external message carried task_id while task was open.
    first = _post(key="k-chain-1", message_type="evidence", task_id=tid)["message_id"]
    assert nexus_inbox._load()[first]["processing_status"] == "pending"

    _close_side_task(tid, decision="completed")
    # Reconcile/close archived the pending non-gated evidence message too.
    assert nexus_inbox._load()[first]["processing_status"] == "processed"
    assert nexus_inbox._load()[first]["archived_reason"] == policy.ARCHIVED_REASON_CLOSED_TASK

    # A new finding replying to that earlier external message inherits the closed task via reply chain.
    second = _post(key="k-chain-2", message_type="finding", reply_to=first)
    assert second["archived"] is True
    assert second["closed_task"]["side_task_id"] == tid
    assert gate._load()[second["message_id"]]["gate_state"] == "archived_closed_task"
    assert gate.open_assessments(now=NOW)["count"] == 0


def test_unknown_side_task_and_unreadable_store_fail_closed(env, monkeypatch):
    # Unknown side-task ID is never auto-archived.
    unknown = _post(key="k-unknown", task_id="side-deadbeef00")
    assert unknown["processing_status"] == "pending"
    assert "archived" not in unknown
    assert gate._load()[unknown["message_id"]]["gate_state"] == "awaiting_assessment"

    # Closed task with an unreadable side_tasks store fails closed (not archived).
    tid = _create_side_task(title="Closed but unreadable")
    _close_side_task(tid, decision="completed")
    monkeypatch.setattr(state_store, "er_ulaesbar", lambda key: key == side_tasks._STATE_KEY)

    unreadable = _post(key="k-unreadable", task_id=tid)
    assert unreadable["processing_status"] == "pending"
    assert "archived" not in unreadable
    assert gate._load()[unreadable["message_id"]]["gate_state"] == "awaiting_assessment"
    assert gate.reconcile(now=NOW + 5)["archived_closed_task"] == 0


def test_direct_only_invariant_does_not_mutate_room_messages(env):
    tid = _create_side_task(title="Closed room ref")
    _close_side_task(tid, decision="completed")
    data = nexus_inbox._load()
    data["nxm_room_msg"] = {
        "message_id": "nxm_room_msg",
        "sender_principal": "external:chatgpt",
        "recipient_principal": "room:r1",
        "recipient_principals": ["jarvis", "external:claude"],
        "room_id": "r1",
        "task_id": tid,
        "reply_to": "",
        "processing_status": "pending",
        "read_status": "unread",
        "created_at": NOW,
    }
    nexus_inbox._save(data)

    res = gate.archive_for_closed_task(side_task_id=tid, now=NOW)
    assert res["messages"] == 0
    assert nexus_inbox._load()["nxm_room_msg"]["processing_status"] == "pending"
    assert "archived_reason" not in nexus_inbox._load()["nxm_room_msg"]
