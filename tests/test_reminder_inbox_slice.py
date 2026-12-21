"""Focused M2/M3 reminder slice tests against real SQLite + isolated_runtime.

No mocks replace source authority. External notification transport and optional
Google Tasks mirror are faked strictly at their outbound boundaries.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
import sqlite3
from typing import Any
import pytest

from core.identity.workspace_context import reset_context, set_context
from core.runtime import db as runtime_db
from core.runtime import db_inbox, db_inbox_admission, db_inbox_decisions, db_inbox_source_lifecycle
from core.runtime.db_core import ClosingConnection, _make_connection
from core.services import inbox_binding, inbox_source_adapters, reminder_inbox_adapter
from core.services import scheduled_tasks
from core.tools import scheduled_task_tools


def _seed_user_and_sessions(
    owner_id: str = "bjorn",
    workspace: str = "bjorn",
    role: str = "owner",
) -> dict[str, str]:
    now = datetime.now(UTC).isoformat()
    chat_1 = f"sess-chat-1-{owner_id}"
    chat_2 = f"sess-chat-2-{owner_id}"
    code_1 = f"sess-code-1-{owner_id}"
    with _make_connection(ClosingConnection) as conn:
        from core.services.chat_sessions import _sikr_flag_kolonner
        _sikr_flag_kolonner(conn)
        conn.execute(
            "INSERT OR REPLACE INTO users (user_id, name, role, workspace, created_at, updated_at, email_hash, email_enc, deleted_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, x'', NULL)",
            (owner_id, owner_id.title(), role, workspace, now, now, owner_id + "-fixture"),
        )
        conn.execute(
            "INSERT OR REPLACE INTO chat_sessions "
            "(session_id, owner_user_id, kind, archived, workspace_kind, workspace_root, created_at, updated_at, title) "
            "VALUES (?, ?, 'chat', 0, '', '', ?, ?, 'Fixture')",
            (chat_1, owner_id, now, now),
        )
        later = (datetime.now(UTC) + timedelta(seconds=5)).isoformat()
        conn.execute(
            "INSERT OR REPLACE INTO chat_sessions "
            "(session_id, owner_user_id, kind, archived, workspace_kind, workspace_root, created_at, updated_at, title) "
            "VALUES (?, ?, 'chat', 0, '', '', ?, ?, 'Fixture')",
            (chat_2, owner_id, later, later),
        )
        conn.execute(
            "INSERT OR REPLACE INTO chat_sessions "
            "(session_id, owner_user_id, kind, archived, workspace_kind, workspace_root, created_at, updated_at, title) "
            "VALUES (?, ?, 'code', 0, 'repo', '/tmp/workspace-repo', ?, ?, 'Fixture')",
            (code_1, owner_id, later, later),
        )
        conn.commit()
    return {"chat_1": chat_1, "chat_2": chat_2, "code_1": code_1}


@contextmanager
def _auth_ctx(*, user_id: str, workspace: str, session_id: str, role: str = "owner"):
    token = set_context(
        workspace_name=workspace,
        user_id=user_id,
        user_display_name=user_id.title(),
        session_id=session_id,
        role=role,
    )
    try:
        yield
    finally:
        reset_context(token)


def _backdate_task_due(task_id: str, minutes_ago: int = 2) -> str:
    due = (datetime.now(UTC) - timedelta(minutes=minutes_ago)).isoformat()
    with _make_connection(ClosingConnection) as conn:
        conn.execute(
            "UPDATE scheduled_tasks SET run_at = ?, updated_at = ? WHERE task_id = ?",
            (due, datetime.now(UTC).isoformat(), task_id),
        )
        conn.commit()
    return due


def _fetch_task(task_id: str) -> dict[str, Any]:
    with _make_connection(ClosingConnection) as conn:
        row = conn.execute("SELECT * FROM scheduled_tasks WHERE task_id = ?", (task_id,)).fetchone()
        assert row is not None
        return dict(row)


def _fetch_inbox_rows(owner_id: str) -> list[dict[str, Any]]:
    with _make_connection(ClosingConnection) as conn:
        db_inbox._ensure_skema(conn)
        rows = conn.execute("SELECT * FROM inbox_items WHERE bruger_id = ? ORDER BY id", (owner_id,)).fetchall()
        return [db_inbox._post_fra_raekke(r) for r in rows]


@pytest.fixture
def reminder_env(isolated_runtime, monkeypatch):
    monkeypatch.setattr(db_inbox, "_skema_klar", False)
    monkeypatch.setitem(
        inbox_source_adapters.BUILTINS,
        "reminder",
        "core.services.reminder_inbox_adapter",
    )
    bjorn = _seed_user_and_sessions("bjorn", "bjorn", "owner")
    mikkel = _seed_user_and_sessions("mikkel", "mikkel", "member")
    return {"bjorn": bjorn, "mikkel": mikkel}


def test_missing_delivery_mode_rejects_without_persisting(reminder_env):
    sess = reminder_env["bjorn"]["chat_1"]
    with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=sess, role="owner"):
        res = scheduled_task_tools._exec_schedule_task({"focus": "Check build", "delay_minutes": 10})
    assert res.get("status") == "error"
    assert runtime_db.count_scheduled_tasks() == 0


def test_chat_and_code_exact_scope_and_latest_other_home_negative(reminder_env, monkeypatch):
    mirror_calls: list[tuple[str, Any]] = []
    monkeypatch.setattr(
        "core.services.google_tasks_mirror.create_task_mirror",
        lambda *a, **kw: mirror_calls.append(("create", a)) or {"status": "mirrored"},
    )
    chat_1 = reminder_env["bjorn"]["chat_1"]
    chat_2 = reminder_env["bjorn"]["chat_2"]
    code_1 = reminder_env["bjorn"]["code_1"]

    with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=chat_1, role="owner"):
        res = scheduled_task_tools._exec_schedule_task({
            "focus": "Review deploy notes",
            "delay_minutes": 5,
            "delivery": "wake_current_session",
        })
    assert res["status"] == "ok"
    assert res["delivery"] == "wake_current_session"
    assert res["google_tasks"]["status"] == "disabled"
    task_id = str(res["task_id"])
    assert mirror_calls == []

    task = _fetch_task(task_id)
    occ = str(task["occurrence_id"])
    auth = reminder_inbox_adapter.resolve_authority(task_id, occ)
    assert auth is not None
    assert auth.scope.session_id == chat_1
    assert auth.scope.domain == "chat"
    assert auth.due_at == task["run_at"]
    assert auth.wake_allowed is True

    _backdate_task_due(task_id)
    scheduled_tasks._fire_due_tasks()

    # Registration is NOT execution completion; item belongs strictly to chat_1, never latest chat_2.
    post_reg = _fetch_task(task_id)
    assert post_reg["status"] == "registered"
    assert post_reg["dispatch_state"] == "registered"

    with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=chat_1, role="owner"):
        scope_1 = inbox_binding.capture_authenticated_scope()
        s1 = inbox_binding.scoped_items(scope_1)
        v1 = reminder_inbox_adapter.view_reader(scope_1)
    with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=chat_2, role="owner"):
        scope_2 = inbox_binding.capture_authenticated_scope()
        s2 = inbox_binding.scoped_items(scope_2)
        v2 = reminder_inbox_adapter.view_reader(scope_2)
    assert s1["status"] == "ok" and len(s1["items"]) == 1
    assert v1["status"] == "ok" and v1["total"] == 1 and v1["items"][0]["task_id"] == task_id
    assert s2["status"] == "ok" and len(s2["items"]) == 0
    assert v2["status"] == "ok" and v2["total"] == 0

    # Code home positive + fresh prompt built after exact authority check.
    with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=code_1, role="owner"):
        code_res = scheduled_task_tools._exec_schedule_task({
            "focus": "Run unit suite",
            "delay_minutes": 5,
            "delivery": "wake_current_session",
        })
    assert code_res["status"] == "ok"
    code_tid = str(code_res["task_id"])
    _backdate_task_due(code_tid)
    scheduled_tasks._fire_due_tasks()
    code_rows = [r for r in _fetch_inbox_rows("bjorn") if r.get("session_id") == code_1]
    assert len(code_rows) == 1
    prompt = reminder_inbox_adapter.build_execution_prompt(code_rows[0])
    assert prompt is not None and "Run unit suite" in prompt and "home=code" in prompt


def test_notify_only_zero_model_zero_external_mirror_and_failed_transport(reminder_env, monkeypatch):
    mirror_calls: list[str] = []
    monkeypatch.setattr(
        "core.services.google_tasks_mirror.create_task_mirror",
        lambda *a, **kw: mirror_calls.append("create") or {"status": "mirrored"},
    )
    monkeypatch.setattr(
        "core.services.google_tasks_mirror.cancel_task_mirror",
        lambda *a, **kw: mirror_calls.append("cancel") or {"status": "cancelled"},
    )

    chat_1 = reminder_env["bjorn"]["chat_1"]
    with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=chat_1, role="owner"):
        res = scheduled_task_tools._exec_schedule_task({
            "focus": "Standup in 5 min",
            "delay_minutes": 5,
            "delivery": "notify_only",
        })
        opt_in_res = scheduled_task_tools._exec_schedule_task({
            "focus": "Opt-in mirror check",
            "delay_minutes": 15,
            "delivery": "notify_only",
            "mirror_google_tasks": True,
        })
    assert res["status"] == "ok"
    assert opt_in_res["status"] == "ok"
    assert opt_in_res["google_tasks"]["status"] == "unavailable"
    task_id = str(res["task_id"])
    assert mirror_calls == []

    task = _fetch_task(task_id)
    occ = str(task["occurrence_id"])
    wake_dec = inbox_binding.evaluate_authority("reminder", task_id, occ, action="wake")
    assert wake_dec.allowed is False
    assert wake_dec.reason in {"notify_only", "not_due"}

    _backdate_task_due(task_id)
    wake_dec_due = inbox_binding.evaluate_authority("reminder", task_id, occ, action="wake")
    assert wake_dec_due.allowed is False and wake_dec_due.reason == "notify_only"

    # Proven no-effect client failure retries within bound and never claims delivered.
    scheduled_tasks._fire_due_tasks(
        notification_transport=lambda *_a, **_kw: {"delivered": False, "definite_no_effect": True, "error": "client_offline"},
    )
    after_fail = _fetch_task(task_id)
    assert after_fail["status"] == "pending"
    assert after_fail["dispatch_state"] == "notify_failed"
    assert _fetch_inbox_rows("bjorn") == []

    # Succeeding client transport delivers notify-only with zero wake/admission.
    delivered: list[str] = []
    scheduled_tasks._fire_due_tasks(
        notification_transport=lambda msg, **_kw: delivered.append(msg) or {"delivered": True, "via": "client"},
    )
    after_ok = _fetch_task(task_id)
    assert len(delivered) == 1
    assert after_ok["status"] == "notified"
    assert after_ok["dispatch_state"] == "notified"
    assert _fetch_inbox_rows("bjorn") == []
    assert mirror_calls == []


def test_legacy_unbound_row_parks_never_infers_binding(reminder_env):
    now = datetime.now(UTC).isoformat()
    past = (datetime.now(UTC) - timedelta(minutes=3)).isoformat()
    with _make_connection(ClosingConnection) as conn:
        runtime_db._ensure_scheduled_tasks_table(conn)
        conn.execute(
            "INSERT INTO scheduled_tasks (task_id, focus, source, status, run_at, created_at, updated_at, session_id) "
            "VALUES ('sched-legacy1', 'Legacy task', 'jarvis-tool', 'pending', ?, ?, ?, '')",
            (past, now, now),
        )
        conn.commit()

    assert reminder_inbox_adapter.resolve_authority("sched-legacy1", "rem:sched-legacy1:r1") is None
    scheduled_tasks._fire_due_tasks()
    row = _fetch_task("sched-legacy1")
    assert row["session_id"] == ""
    assert row["status"] == "parked"
    with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=reminder_env["bjorn"]["chat_1"], role="owner"):
        view = reminder_inbox_adapter.view_reader(inbox_binding.capture_authenticated_scope())
    assert view["status"] == "ok" and view["items"] == []


def test_wrong_user_wrong_role_cancel_and_revoke_fail_closed(reminder_env):
    bjorn_chat = reminder_env["bjorn"]["chat_1"]
    mikkel_chat = reminder_env["mikkel"]["chat_1"]
    with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=bjorn_chat, role="owner"):
        res = scheduled_task_tools._exec_schedule_task({
            "focus": "Private check",
            "delay_minutes": 5,
            "delivery": "wake_current_session",
        })
    task_id = str(res["task_id"])
    occ = str(_fetch_task(task_id)["occurrence_id"])

    # Non-owner member is denied across all owner-only native handlers.
    with _auth_ctx(user_id="mikkel", workspace="mikkel", session_id=mikkel_chat, role="member"):
        assert scheduled_task_tools._exec_schedule_task({"focus": "X", "delay_minutes": 5, "delivery": "notify_only"})["status"] == "denied"
        assert scheduled_task_tools._exec_list_scheduled_tasks({})["status"] == "denied"
        assert scheduled_task_tools._exec_cancel_task({"task_id": task_id})["status"] == "denied"
        assert scheduled_task_tools._exec_edit_task({"task_id": task_id, "focus": "Y"})["status"] == "denied"

    # Spoofed owner role in context when durable role is member fails closed.
    with _auth_ctx(user_id="mikkel", workspace="mikkel", session_id=mikkel_chat, role="owner"):
        assert scheduled_task_tools._exec_schedule_task({"focus": "X", "delay_minutes": 5, "delivery": "notify_only"})["status"] == "denied"

    # Durable role demotion fails authority and cancel closed.
    with _make_connection(ClosingConnection) as conn:
        conn.execute("UPDATE users SET role = 'member' WHERE user_id = 'bjorn'")
        conn.commit()
    assert reminder_inbox_adapter.resolve_authority(task_id, occ) is None
    with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=bjorn_chat, role="owner"):
        assert scheduled_task_tools._exec_cancel_task({"task_id": task_id})["status"] == "denied"
    with _make_connection(ClosingConnection) as conn:
        conn.execute("UPDATE users SET role = 'owner' WHERE user_id = 'bjorn'")
        conn.commit()
    assert reminder_inbox_adapter.resolve_authority(task_id, occ) is not None

    # Archived home session revokes authority closed.
    with _make_connection(ClosingConnection) as conn:
        conn.execute("UPDATE chat_sessions SET archived = 1 WHERE session_id = ?", (bjorn_chat,))
        conn.commit()
    assert reminder_inbox_adapter.resolve_authority(task_id, occ) is None


def test_duplicates_restart_replay_unknown_receipt_and_running_claim_cancel_deny(reminder_env):
    chat_1 = reminder_env["bjorn"]["chat_1"]
    with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=chat_1, role="owner"):
        res = scheduled_task_tools._exec_schedule_task({
            "focus": "Send weekly summary",
            "delay_minutes": 5,
            "delivery": "wake_current_session",
        })
        task_id = str(res["task_id"])
        # Pending edit increments revision & blocks rebind; post-registration edit refuses.
        bad_rebind = scheduled_task_tools._exec_edit_task({"task_id": task_id, "session_id": reminder_env["bjorn"]["chat_2"]})
        assert bad_rebind["status"] == "error" and bad_rebind["reason"] == "unsupported_rebind_requires_explicit_repair"
        edited = scheduled_task_tools._exec_edit_task({"task_id": task_id, "focus": "Send weekly summary v2", "delivery": "wake_current_session"})
        assert edited["status"] == "ok" and edited["revision"] == 2
    _backdate_task_due(task_id)

    # Restart/duplicate poller ticks create exactly ONE canonical inbox occurrence.
    scheduled_tasks._fire_due_tasks()
    scheduled_tasks._fire_due_tasks()
    rows = _fetch_inbox_rows("bjorn")
    assert len(rows) == 1
    post = rows[0]
    with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=chat_1, role="owner"):
        post_reg_edit = scheduled_task_tools._exec_edit_task({"task_id": task_id, "focus": "Late edit"})
    assert post_reg_edit["status"] == "error" and post_reg_edit["reason"] == "unsupported_edit_after_registration"

    # Admit via real canonical M1 handshake: claim -> start -> prepare_accept -> accepted ACK during accepting -> confirm_accept.
    claimed = db_inbox_admission.claim_item(post)
    assert claimed["status"] == "ok"
    claim = claimed["claim"]
    assert db_inbox_admission.start_claim(claim) is True
    run_id = "run-reminder-001"
    assert db_inbox_admission.prepare_accept_claim(claim, run_id=run_id, session_id=chat_1) is True
    assert db_inbox_source_lifecycle.deliver(claim, run_id=run_id, event="accepted") is True
    assert db_inbox_admission.confirm_accept_claim(claim, run_id=run_id) is True

    # Replay of accepted receipt is idempotent.
    assert db_inbox_source_lifecycle.deliver(claim, run_id=run_id, event="accepted") is True
    acc_task = _fetch_task(task_id)
    assert acc_task["status"] == "accepted"
    assert acc_task["dispatch_state"] == "accepted"
    assert acc_task["accepted_run_id"] == run_id
    assert acc_task["accepted_claim_token"] == claim["claim_token"]

    # Unknown/forged/stale claim receipt fails closed against live inbox_items row under TX.
    forged = dict(claim, claim_token="forged-token", claim_epoch=99, admitted_run_id="run-forged", admission_state="accepted")
    assert reminder_inbox_adapter.source_event(forged, "accepted") is False

    # Cannot cancel or edit active running claim by metadata!
    with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=chat_1, role="owner"):
        cancel_running = scheduled_task_tools._exec_cancel_task({"task_id": task_id})
    assert cancel_running["status"] == "denied" and cancel_running["reason"] == "active_run_claim"
    assert _fetch_task(task_id)["status"] == "accepted"

    # Terminal settlement with definite completed outcome completes task cleanly.
    assert db_inbox_admission.settle_claim(claim, run_id=run_id, outcome="completed") is True
    assert db_inbox_source_lifecycle.deliver(claim, run_id=run_id, event="terminal") is True
    done_task = _fetch_task(task_id)
    assert done_task["status"] == "completed"
    assert done_task["dispatch_state"] == "completed"
    assert done_task["terminal_outcome"] == "completed"


def test_terminal_failed_vs_uncertain_semantics(reminder_env):
    chat_1 = reminder_env["bjorn"]["chat_1"]
    with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=chat_1, role="owner"):
        r1 = scheduled_task_tools._exec_schedule_task({"focus": "Fail test", "delay_minutes": 5, "delivery": "wake_current_session"})
        r2 = scheduled_task_tools._exec_schedule_task({"focus": "Uncertain test", "delay_minutes": 5, "delivery": "wake_current_session"})
    tid_fail, tid_unc = str(r1["task_id"]), str(r2["task_id"])
    _backdate_task_due(tid_fail)
    _backdate_task_due(tid_unc)
    scheduled_tasks._fire_due_tasks()

    by_tid = {r["binding"]["source_id"]: r for r in _fetch_inbox_rows("bjorn")}

    # Definite failed run -> never marked completed/fired.
    c1 = db_inbox_admission.claim_item(by_tid[tid_fail])["claim"]
    assert db_inbox_admission.start_claim(c1) is True
    assert db_inbox_admission.prepare_accept_claim(c1, run_id="run-fail-1", session_id=chat_1) is True
    assert db_inbox_source_lifecycle.deliver(c1, run_id="run-fail-1", event="accepted") is True
    assert db_inbox_admission.confirm_accept_claim(c1, run_id="run-fail-1") is True
    assert db_inbox_admission.settle_claim(c1, run_id="run-fail-1", outcome="failed") is True
    assert db_inbox_source_lifecycle.deliver(c1, run_id="run-fail-1", event="terminal") is True
    t_fail = _fetch_task(tid_fail)
    assert t_fail["status"] == "failed"
    assert t_fail["dispatch_state"] == "failed"
    assert t_fail["terminal_outcome"] == "failed"

    # Canonical terminal row with unknown outcome -> retains accepted + needs_reconcile, NO fake completed, blocks cancel.
    c2 = db_inbox_admission.claim_item(by_tid[tid_unc])["claim"]
    assert db_inbox_admission.start_claim(c2) is True
    assert db_inbox_admission.prepare_accept_claim(c2, run_id="run-unc-1", session_id=chat_1) is True
    assert db_inbox_source_lifecycle.deliver(c2, run_id="run-unc-1", event="accepted") is True
    assert db_inbox_admission.confirm_accept_claim(c2, run_id="run-unc-1") is True
    with _make_connection(ClosingConnection) as conn:
        conn.execute(
            "UPDATE inbox_items SET admission_state='terminal', status='aaben', afgjort_grund='ambiguous' WHERE kilde_id=?",
            (c2["kilde_id"],),
        )
        conn.commit()
    assert db_inbox_source_lifecycle.deliver(c2, run_id="run-unc-1", event="terminal") is False
    t_unc = _fetch_task(tid_unc)
    assert t_unc["status"] == "accepted"
    assert t_unc["dispatch_state"] == "needs_reconcile"
    assert t_unc["terminal_outcome"] == ""
    with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=chat_1, role="owner"):
        assert scheduled_task_tools._exec_cancel_task({"task_id": tid_unc})["status"] == "denied"


def test_source_decision_done_and_drop_contract(reminder_env):
    chat_1 = reminder_env["bjorn"]["chat_1"]
    with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=chat_1, role="owner"):
        r_done = scheduled_task_tools._exec_schedule_task({"focus": "Manual done item", "delay_minutes": 5, "delivery": "wake_current_session"})
        r_drop = scheduled_task_tools._exec_schedule_task({"focus": "Manual drop item", "delay_minutes": 5, "delivery": "wake_current_session"})
    tid_done, tid_drop = str(r_done["task_id"]), str(r_drop["task_id"])
    _backdate_task_due(tid_done)
    _backdate_task_due(tid_drop)
    scheduled_tasks._fire_due_tasks()
    by_tid = {r["binding"]["source_id"]: r for r in _fetch_inbox_rows("bjorn")}

    with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=chat_1, role="owner"):
        res_done = db_inbox_decisions.reserve_or_settle_decision(
            bruger_id="bjorn",
            post_id=by_tid[tid_done]["kilde_id"],
            action="done",
            target_status="done",
            grund="handled",
            plan_source_effect=lambda *_a: ("effect", "", ""),
        )
        assert res_done["status"] == "reserved"
        out_done = reminder_inbox_adapter.source_decision(res_done["post"], "done", bevis="done")
        assert out_done == {"status": "ok"}
        assert reminder_inbox_adapter.source_decision(res_done["post"], "done", bevis="done") == {"status": "ok"}
        assert db_inbox_decisions.commit_decision_fence(res_done["post"], target_status="done", action="done", grund="handled")["status"] == "ok"
        assert _fetch_task(tid_done)["status"] == "completed"

        res_drop = db_inbox_decisions.reserve_or_settle_decision(
            bruger_id="bjorn",
            post_id=by_tid[tid_drop]["kilde_id"],
            action="drop",
            target_status="drop",
            grund="obsolete",
            plan_source_effect=lambda *_a: ("effect", "", ""),
        )
        assert res_drop["status"] == "reserved"
        bad_drop = reminder_inbox_adapter.source_decision(res_drop["post"], "drop", reason="")
        assert bad_drop["status"] == "rejected" and bad_drop["definite_no_effect"] is True
        ok_drop = reminder_inbox_adapter.source_decision(res_drop["post"], "drop", reason="obsolete")
        assert ok_drop == {"status": "ok"}
        assert db_inbox_decisions.commit_decision_fence(res_drop["post"], target_status="drop", action="drop", grund="obsolete")["status"] == "ok"
        assert _fetch_task(tid_drop)["status"] == "cancelled"


def test_malformed_or_unreadable_inbox_fence_denies_cancel_and_edit(reminder_env):
    chat_1 = reminder_env["bjorn"]["chat_1"]
    with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=chat_1, role="owner"):
        res = scheduled_task_tools._exec_schedule_task({
            "focus": "Fence guard item",
            "delay_minutes": 5,
            "delivery": "wake_current_session",
        })
    tid = str(res["task_id"])
    _backdate_task_due(tid)
    scheduled_tasks._fire_due_tasks()

    # Unrelated malformed row in the SAME session must NOT block cancel/edit of this reminder.
    now_iso = datetime.now(UTC).isoformat()
    with _make_connection(ClosingConnection) as conn:
        conn.execute(
            "INSERT INTO inbox_items (bruger_id, kildetype, kilde_id, created_at, beskrivelse, session_id, status, binding_json, admission_state) "
            "VALUES ('bjorn', 'vaekning', 'unrelated-bad-1', ?, 'Unrelated', ?, 'aaben', '{not-json', 'bound')",
            (now_iso, chat_1),
        )
        conn.commit()
    with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=chat_1, role="owner"):
        other = scheduled_task_tools._exec_schedule_task({"focus": "Unblocked item", "delay_minutes": 10, "delivery": "wake_current_session"})
        assert scheduled_task_tools._exec_edit_task({"task_id": other["task_id"], "focus": "Edited ok"})["status"] == "ok"
        assert scheduled_task_tools._exec_cancel_task({"task_id": other["task_id"]})["status"] == "ok"

    # Corrupt admission_state (or blank admission_state) on THIS reminder's matched row -> cancel must deny.
    with _make_connection(ClosingConnection) as conn:
        conn.execute("UPDATE inbox_items SET admission_state = '' WHERE bruger_id = 'bjorn' AND task_id = ?", (tid,))
        conn.commit()
    with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=chat_1, role="owner"):
        c_res = scheduled_task_tools._exec_cancel_task({"task_id": tid})
    assert c_res["status"] == "denied" and c_res["reason"] == "uncertain_inbox_claim"
    assert _fetch_task(tid)["status"] == "registered"


def test_notify_inflight_timeout_ack_lost_concurrent_and_revoke_single_attempt(reminder_env, monkeypatch):
    from core.runtime import db_scheduled_tasks as db_st

    chat_1 = reminder_env["bjorn"]["chat_1"]
    with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=chat_1, role="owner"):
        t_to = str(scheduled_task_tools._exec_schedule_task({"focus": "Timeout notify", "delay_minutes": 5, "delivery": "notify_only"})["task_id"])
        t_ack = str(scheduled_task_tools._exec_schedule_task({"focus": "Ack lost notify", "delay_minutes": 6, "delivery": "notify_only"})["task_id"])
        t_rev = str(scheduled_task_tools._exec_schedule_task({"focus": "Revoke mid-send", "delay_minutes": 7, "delivery": "notify_only"})["task_id"])
        t_conc = str(scheduled_task_tools._exec_schedule_task({"focus": "Concurrent notify", "delay_minutes": 8, "delivery": "notify_only"})["task_id"])

    # 1) Timeout/exception after send -> parks needs_reconcile; next poll does NOT auto-redeliver.
    _backdate_task_due(t_to)
    to_calls = 0
    def _timeout_transport(*_a, **_kw):
        nonlocal to_calls
        to_calls += 1
        raise TimeoutError("transport timed out after send")
    scheduled_tasks._fire_due_tasks(notification_transport=_timeout_transport)
    scheduled_tasks._fire_due_tasks(notification_transport=_timeout_transport)
    assert to_calls == 1
    assert _fetch_task(t_to)["status"] == "needs_reconcile"

    # 2) Lost ACK (finalize raises after send) -> stays notify_inflight; next poll does NOT auto-redeliver.
    _backdate_task_due(t_ack)
    ack_calls = 0
    real_finalize = db_st.finalize_notify_inflight
    monkeypatch.setattr(db_st, "finalize_notify_inflight", lambda *_a, **_kw: (_ for _ in ()).throw(RuntimeError("ack_lost")))
    def _ok_transport(*_a, **_kw):
        nonlocal ack_calls
        ack_calls += 1
        return {"delivered": True, "via": "client"}
    scheduled_tasks._fire_due_tasks(notification_transport=_ok_transport)
    monkeypatch.setattr(db_st, "finalize_notify_inflight", real_finalize)
    scheduled_tasks._fire_due_tasks(notification_transport=_ok_transport)
    assert ack_calls == 1
    assert _fetch_task(t_ack)["status"] == "notify_inflight"

    # 3) Concurrent pollers -> only ONE wins reserve_notify_inflight.
    _backdate_task_due(t_conc)
    occ_c = str(_fetch_task(t_conc)["occurrence_id"])
    now_iso = datetime.now(UTC).isoformat()
    r1 = db_st.reserve_notify_inflight(t_conc, occurrence_id=occ_c, revision=1, now_iso=now_iso)
    r2 = db_st.reserve_notify_inflight(t_conc, occurrence_id=occ_c, revision=1, now_iso=now_iso)
    assert r1["reserved"] is True and r2["reserved"] is False

    # 4) Role revoked during notify send -> refuses 'notified', records needs_reconcile.
    _backdate_task_due(t_rev)
    def _revoke_mid_send(*_a, **_kw):
        with _make_connection(ClosingConnection) as conn:
            conn.execute("UPDATE users SET role = 'member' WHERE user_id = 'bjorn'")
            conn.commit()
        return {"delivered": True, "via": "client"}
    scheduled_tasks._fire_due_tasks(notification_transport=_revoke_mid_send)
    rev_row = _fetch_task(t_rev)
    assert rev_row["status"] == "needs_reconcile"
    assert rev_row["last_error"] == "notify_delivered_after_revoke"


def test_terminal_after_revoke_preserves_evidence_and_legacy_writers_fenced(reminder_env, monkeypatch):
    from core.runtime import db_scheduled_tasks as db_st

    chat_1 = reminder_env["bjorn"]["chat_1"]
    with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=chat_1, role="owner"):
        tid = str(scheduled_task_tools._exec_schedule_task({"focus": "Revoke after accept", "delay_minutes": 5, "delivery": "wake_current_session"})["task_id"])
        # Invalid naive run_at rejected by edit_bound_scheduled_task.
        scope = inbox_binding.capture_authenticated_scope()
        bad_edit = db_st.edit_bound_scheduled_task(tid, scope=scope, durable_role="owner", run_at="2026-12-21T10:00:00", updated_at=datetime.now(UTC).isoformat())
        assert bad_edit["status"] == "error" and bad_edit["reason"] == "invalid_run_at"

    # Legacy unscoped writers cannot overwrite bound M2/M3 reminders.
    now_iso = datetime.now(UTC).isoformat()
    assert db_st.mark_scheduled_task_fired(tid, now_iso, now_iso) is False
    assert db_st.mark_scheduled_task_cancelled(tid, now_iso, now_iso) is False
    assert _fetch_task(tid)["status"] == "pending"

    # Empty kilde_id gateway receipt must NOT mark registered -> needs_reconcile.
    _backdate_task_due(tid)
    from core.services import wake_gateway
    original_gateway = wake_gateway.anmod_om_vaekning
    monkeypatch.setattr("core.services.wake_gateway.anmod_om_vaekning", lambda **_kw: {"status": "deduped", "reason": "authorized", "kilde_id": ""})
    scheduled_tasks._fire_due_tasks()
    assert _fetch_task(tid)["status"] == "needs_reconcile"
    with _make_connection(ClosingConnection) as conn:
        conn.execute("UPDATE scheduled_tasks SET status = 'pending', dispatch_state = 'pending', last_error = '' WHERE task_id = ?", (tid,))
        conn.commit()
    monkeypatch.setattr(wake_gateway, "anmod_om_vaekning", original_gateway)
    monkeypatch.setitem(inbox_source_adapters.BUILTINS, "reminder", "core.services.reminder_inbox_adapter")

    scheduled_tasks._fire_due_tasks()
    post = _fetch_inbox_rows("bjorn")[0]
    claim = db_inbox_admission.claim_item(post)["claim"]
    assert db_inbox_admission.start_claim(claim) is True
    assert db_inbox_admission.prepare_accept_claim(claim, run_id="run-rev-1", session_id=chat_1) is True
    assert db_inbox_source_lifecycle.deliver(claim, run_id="run-rev-1", event="accepted") is True
    assert db_inbox_admission.confirm_accept_claim(claim, run_id="run-rev-1") is True
    assert db_inbox_admission.settle_claim(claim, run_id="run-rev-1", outcome="completed") is True

    # Revoke role after accept: terminal preserves diagnostic needs_reconcile with observed outcome, no fake completed.
    with _make_connection(ClosingConnection) as conn:
        conn.execute("UPDATE users SET role = 'member' WHERE user_id = 'bjorn'")
        conn.commit()
    assert db_inbox_source_lifecycle.deliver(claim, run_id="run-rev-1", event="terminal") is False
    row = _fetch_task(tid)
    assert row["status"] == "accepted"
    assert row["dispatch_state"] == "needs_reconcile"
    assert row["last_error"] == "terminal_after_revoke:completed"


@pytest.mark.parametrize("home", ["chat_1", "code_1"])
def test_actual_query_scopes_reminders_and_keeps_uncertain_delivery_visible(reminder_env, monkeypatch, home):
    from core.services import inbox_query
    from core.runtime import db_core
    own = reminder_env["bjorn"][home]
    other = reminder_env["bjorn"]["chat_2"]
    for sid, focus in [(own, "Visible reminder"), (other, "Other home secret")]:
        with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=sid):
            res = scheduled_task_tools._exec_schedule_task({
                "focus": focus, "delay_minutes": 10, "delivery": "notify_only",
            })
            assert res["status"] == "ok"
            if sid == own:
                task_id = res["task_id"]
    _backdate_task_due(task_id)
    def uncertain(*a, **kw):
        raise TimeoutError("receipt lost")
    scheduled_tasks._fire_due_tasks(notification_transport=uncertain)
    assert _fetch_task(task_id)["status"] == "needs_reconcile"
    statements = []
    original = db_core._make_connection
    def traced(*a, **kw):
        conn = original(*a, **kw)
        conn.set_trace_callback(statements.append)
        return conn
    monkeypatch.setattr(db_core, "_make_connection", traced)
    with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=own):
        result = inbox_query.query_inbox("bjorn", {"view": "items", "kind": "reminder"})
    assert result["status"] == "ok"
    assert len(result["items"]) == 1
    assert result["items"][0]["source_id"] == task_id
    assert result["items"][0]["attention"] == "waiting"
    assert "Other home secret" not in str(result)
    assert not [q for q in statements if q.lstrip().split()[0].upper() in {
        "CREATE", "ALTER", "INSERT", "UPDATE", "DELETE", "REPLACE", "DROP",
    }]


def test_queued_notification_is_not_confirmed_delivery(reminder_env, monkeypatch):
    from core.services import notification_bridge
    sid = reminder_env["bjorn"]["chat_1"]
    with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=sid):
        task_id = scheduled_task_tools._exec_schedule_task({
            "focus": "Queue receipt", "delay_minutes": 10, "delivery": "notify_only",
        })["task_id"]
    _backdate_task_due(task_id)
    calls = []
    def queued(content, *, session_id=None, user_id=None, workspace_name=None, source="", dedupe_key=""):
        calls.append((session_id, user_id, workspace_name, dedupe_key))
        return {"status": "queued", "session_id": session_id}
    monkeypatch.setattr(notification_bridge, "send_session_notification", queued)
    scheduled_tasks._fire_due_tasks()
    scheduled_tasks._fire_due_tasks()
    assert len(calls) == 1
    assert calls[0][:3] == (sid, "bjorn", "bjorn")
    assert calls[0][3].startswith(f"reminder:{task_id}:")
    assert _fetch_task(task_id)["status"] == "needs_reconcile"
    assert not _fetch_task(task_id)["fired_at"]


def _review_reminder(reminder_env, delivery="notify_only"):
    sid = reminder_env["bjorn"]["chat_1"]
    with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=sid):
        task_id = scheduled_task_tools._exec_schedule_task({
            "focus": "Review regression", "delay_minutes": 1, "delivery": delivery,
        })["task_id"]
    return sid, task_id


def test_expired_unknown_delivery_keeps_coverage_partial(reminder_env):
    from core.services import inbox_query
    sid, task_id = _review_reminder(reminder_env)
    with _make_connection(ClosingConnection) as conn:
        conn.execute("UPDATE scheduled_tasks SET status='needs_reconcile', dispatch_state='needs_reconcile', expires_at=? WHERE task_id=?",
                     ((datetime.now(UTC) - timedelta(minutes=1)).isoformat(), task_id))
        conn.commit()
    with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=sid):
        result = inbox_query.query_inbox("bjorn", {"view": "items", "kind": "reminder"})
    assert result["status"] == "ok"
    assert result["source_coverage"]["planlagte"]["status"] == "partial"
    assert result["source_coverage"]["planlagte"]["count_exact"] is False
    assert result["counts"]["total"] is None


def test_exact_accepted_and_terminal_receipts_survive_booking_expiry(reminder_env, monkeypatch):
    sid, task_id = _review_reminder(reminder_env, "wake_current_session")
    expiry = datetime.now(UTC) + timedelta(minutes=5)
    with _make_connection(ClosingConnection) as conn:
        conn.execute("UPDATE scheduled_tasks SET expires_at=? WHERE task_id=?", (expiry.isoformat(), task_id))
        conn.commit()
    _backdate_task_due(task_id)
    scheduled_tasks._fire_due_tasks()
    claim = db_inbox_admission.claim_item(_fetch_inbox_rows("bjorn")[0])["claim"]
    assert db_inbox_admission.start_claim(claim)
    run_id = "run-expiry-receipt"
    assert db_inbox_admission.prepare_accept_claim(claim, run_id=run_id, session_id=sid)
    assert db_inbox_source_lifecycle.deliver(claim, run_id=run_id, event="accepted")
    assert db_inbox_admission.confirm_accept_claim(claim, run_id=run_id)
    class Later(datetime):
        @classmethod
        def now(cls, tz=None):
            return expiry + timedelta(minutes=5)
    monkeypatch.setattr(reminder_inbox_adapter, "datetime", Later)
    assert db_inbox_source_lifecycle.deliver(claim, run_id=run_id, event="accepted")
    assert db_inbox_admission.settle_claim(claim, run_id=run_id, outcome="completed")
    assert db_inbox_source_lifecycle.deliver(claim, run_id=run_id, event="terminal")
    assert _fetch_task(task_id)["terminal_outcome"] == "completed"


@pytest.mark.parametrize("writer", ["parked", "needs_reconcile", "expired", "dispatch_error"])
def test_stale_dispatch_writers_cannot_mutate_an_edited_occurrence(reminder_env, writer):
    from core.runtime import db_scheduled_tasks as db_st
    sid, task_id = _review_reminder(reminder_env)
    before = _fetch_task(task_id)
    with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=sid):
        assert scheduled_task_tools._exec_edit_task({"task_id": task_id, "focus": "Edited", "delay_minutes": 20})["status"] == "ok"
    args = dict(occurrence_id=before["occurrence_id"], revision=before["revision"], updated_at=datetime.now(UTC).isoformat())
    if writer == "dispatch_error":
        result = db_st.record_scheduled_task_dispatch_error(task_id, **args, dispatch_state="deferred", error="stale")
    elif writer == "expired":
        result = db_st.mark_scheduled_task_expired(task_id, **args, expired_at=(datetime.now(UTC)+timedelta(days=7)).isoformat())
    else:
        result = getattr(db_st, "mark_scheduled_task_" + writer)(task_id, **args, reason="stale")
    assert result is False
    after = _fetch_task(task_id)
    assert after["status"] == after["dispatch_state"] == "pending"
    assert after["focus"] == "Edited" and after["revision"] == 2
    assert after["last_error"] == ""


def test_runner_reports_concurrent_edit_without_parking_new_revision(reminder_env, monkeypatch):
    from core.services import scheduled_task_runner
    sid, task_id = _review_reminder(reminder_env)
    _backdate_task_due(task_id)
    original_evaluate = inbox_binding.evaluate_authority
    def edit_during_evaluation(*a, **kw):
        with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=sid):
            assert scheduled_task_tools._exec_edit_task({"task_id": task_id, "focus": "Edited concurrently"})["status"] == "ok"
        return original_evaluate(*a, **kw)
    monkeypatch.setattr(inbox_binding, "evaluate_authority", edit_during_evaluation)
    result = scheduled_task_runner.dispatch_due_reminder(_fetch_task(task_id))
    assert result["reason"] == "concurrent_state_change"
    assert _fetch_task(task_id)["status"] == "pending"
    assert _fetch_task(task_id)["focus"] == "Edited concurrently"


def test_cancel_closes_parked_open_canonical_item(reminder_env):
    sid, task_id = _review_reminder(reminder_env, "wake_current_session")
    _backdate_task_due(task_id)
    scheduled_tasks._fire_due_tasks()
    post = _fetch_inbox_rows("bjorn")[0]
    with _make_connection(ClosingConnection) as conn:
        conn.execute("UPDATE inbox_items SET admission_state='parked' WHERE kilde_id=?", (post["kilde_id"],))
        conn.commit()
    with _auth_ctx(user_id="bjorn", workspace="bjorn", session_id=sid):
        result = scheduled_task_tools._exec_cancel_task({"task_id": task_id})
    assert result["status"] == "ok"
    after = _fetch_inbox_rows("bjorn")[0]
    assert after["status"] == "drop" and after["admission_state"] == "terminal"
    assert after["binding_version"] == post["binding_version"] + 1
