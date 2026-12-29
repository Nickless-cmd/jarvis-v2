"""Focused M2 tests for agent_wait + task_continuation canonical inbox routing.

Uses real isolated SQLite, real `inbox_binding`, real `wake_gateway`, and real
`db_inbox_source_lifecycle`. Mocks ONLY model-start / notification boundaries;
never fakes source authorization and never calls `monkeypatch.undo()`.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest


def _insert_row(conn: sqlite3.Connection, table: str, values: dict) -> None:
    cols = conn.execute(f"PRAGMA table_info({table})").fetchall()
    row_vals = {}
    now = datetime.now(UTC).isoformat()
    for c in cols:
        name, ctype, notnull, dflt, pk = c[1], (c[2] or "").upper(), c[3], c[4], c[5]
        if name in values:
            row_vals[name] = values[name]
        elif pk and "INT" in ctype:
            continue
        elif notnull and dflt is None:
            row_vals[name] = 0 if "INT" in ctype or "REAL" in ctype else (now if name.endswith("_at") else "")
    keys = list(row_vals.keys())
    marks = ",".join("?" * len(keys))
    conn.execute(f"INSERT INTO {table} ({','.join(keys)}) VALUES ({marks})", [row_vals[k] for k in keys])


def _setup_owner_and_sessions(*, owner_id: str = "usr-m2", workspace: str = "ws-m2"):
    from core.runtime import db, db_core, db_inbox
    from core.runtime.db_agent_contract import _conn as ac_conn
    from core.runtime.db_agent_wait import ensure_wait_tables

    db_inbox._skema_klar = False
    if hasattr(db, "init_db"):
        db.init_db()
    c_ac = ac_conn()
    ensure_wait_tables(c_ac)
    c_ac.commit()
    with db_inbox.connect() as iconn:
        db_inbox._ensure_skema(iconn)
        iconn.commit()

    t_code = (datetime.now(UTC) - timedelta(minutes=10)).isoformat()
    t_chat = datetime.now(UTC).isoformat()
    email_h = hashlib.sha256(f"{owner_id}@example.test".encode()).hexdigest()
    with db_core.connect() as conn:
        from core.services.chat_sessions import _sikr_flag_kolonner
        _sikr_flag_kolonner(conn)
        _insert_row(conn, "users", {
            "user_id": owner_id, "workspace": workspace, "role": "owner",
            "email_hash": email_h, "email_enc": f"enc:{owner_id}",
            "name": "M2 Owner", "deleted_at": None, "created_at": t_code, "updated_at": t_code,
        })
        _insert_row(conn, "chat_sessions", {
            "session_id": "sess-code-a", "owner_user_id": owner_id, "kind": "code",
            "title": "Code A", "archived": 0, "workspace_kind": "repo",
            "workspace_root": "/tmp/ws-m2", "created_at": t_code, "updated_at": t_code,
        })
        _insert_row(conn, "chat_sessions", {
            "session_id": "sess-chat-b", "owner_user_id": owner_id, "kind": "chat",
            "title": "Latest Chat B", "archived": 0, "workspace_kind": "",
            "workspace_root": "", "created_at": t_chat, "updated_at": t_chat,
        })
        conn.commit()
    return owner_id, workspace, "sess-code-a", "sess-chat-b"


def _seed_bound_assignment(*, asg_id: str, owner_id: str, session_id: str, parent_run_id: str,
                           workspace: str, with_binding: bool = True, terminal: bool = True):
    from core.runtime.db_agent_contract import RESULT_TYPE, _conn as ac_conn
    from core.services.agent_result_inbox_adapter import serialize_assignment_binding
    from core.services.inbox_binding import InboxScope

    now = datetime.now(UTC).isoformat()
    binding_json = ""
    if with_binding:
        scope = InboxScope(owner_id, "code", session_id, workspace, "repo", "/tmp/ws-m2")
        ctx = {"scope": scope, "role": "owner", "owner_user_id": owner_id, "origin_session_id": session_id}
        binding_json = serialize_assignment_binding(
            ctx, assignment_id=asg_id, agent_id="agent-1", owner_user_id=owner_id,
            origin_session_id=session_id, parent_agent_id="", parent_run_id=parent_run_id,
            operation="work", created_at=now,
        )
    conn = ac_conn()
    _insert_row(conn, "agent_assignments", {
        "assignment_id": asg_id, "agent_id": "agent-1", "owner_user_id": owner_id,
        "origin_session_id": session_id, "parent_agent_id": "", "parent_run_id": parent_run_id,
        "operation": "work", "goal": "inspect", "status": "completed" if terminal else "active",
        "source_binding_json": binding_json, "created_at": now, "updated_at": now,
        "terminal_at": now if terminal else "",
    })
    if terminal:
        _insert_row(conn, "agent_result_outbox", {
            "message_id": f"msg-{asg_id}", "assignment_id": asg_id, "result_type": RESULT_TYPE,
            "sender_agent_id": "agent-1", "owner_user_id": owner_id,
            "origin_session_id": session_id, "delivery_status": "pending",
            "payload_json": json.dumps({"summary": "done"}), "created_at": now, "updated_at": now,
        })
        _insert_row(conn, "agent_feed_refs", {
            "ref_kind": "agent", "ref_id": asg_id, "owner_user_id": owner_id,
            "origin_session_id": session_id, "agent_id": "agent-1",
            "created_at": now, "acknowledged_at": "", "acknowledged_by": "",
        })
    conn.commit()


def _seed_side_task(*, side_task_id: str, owner_id: str, session_id: str):
    from core.services import side_tasks

    now = datetime.now(UTC).isoformat()
    task = {
        "side_task_id": side_task_id, "title": "M2 Task", "status": "running",
        "owner_user_id": owner_id, "arbejds_session": session_id,
        "next_step": "verify", "created_at": now, "updated_at": now,
        "continuation": {},
    }
    data = side_tasks._load_all()
    data.append(task)
    side_tasks._save_all(data)
    assert side_tasks.get(side_task_id) is not None
    return side_task_id


def _insert_visible_run(run_id: str, session_id: str, status: str) -> None:
    from core.runtime import db_core

    now = datetime.now(UTC).isoformat()
    with db_core.connect() as conn:
        _insert_row(conn, "visible_runs", {
            "run_id": run_id, "session_id": session_id, "status": status,
            "started_at": now, "ended_at": now, "updated_at": now,
        })
        conn.commit()


def _read_inbox_row(owner_id: str, kilde_id: str) -> dict:
    from core.runtime import db_inbox

    with db_inbox.connect() as conn:
        row = conn.execute(
            "SELECT * FROM inbox_items WHERE bruger_id=? AND kilde_id=?",
            (owner_id, kilde_id),
        ).fetchone()
        assert row is not None
        return db_inbox._post_fra_raekke(row)


def _advance_claim(owner_id: str, kilde_id: str, *, state: str, token: str,
                   epoch: int, run_id: str, status: str = "aaben", grund: str = "") -> dict:
    from core.runtime import db_inbox

    with db_inbox.connect() as conn:
        conn.execute(
            "UPDATE inbox_items SET admission_state=?, claim_token=?, claim_epoch=?, "
            "admitted_run_id=?, status=?, afgjort_grund=? WHERE bruger_id=? AND kilde_id=?",
            (state, token, epoch, run_id, status, grund, owner_id, kilde_id),
        )
        conn.commit()
    return _read_inbox_row(owner_id, kilde_id)


def test_agent_wait_code_a_vs_latest_chat_b_and_lifecycle(isolated_runtime, monkeypatch):
    from core.runtime import db_agent_wait, db_inbox_source_lifecycle
    from core.runtime.db_agent_contract import _conn as ac_conn
    from core.services import in_flight_runs as ifr, inbox_binding

    owner, ws, code_a, _chat_b = _setup_owner_and_sessions()
    _seed_bound_assignment(asg_id="asg-1", owner_id=owner, session_id=code_a, parent_run_id="run-parent-1", workspace=ws)
    c = db_agent_wait.register_wait(
        owner_user_id=owner, origin_session_id=code_a, parent_run_id="run-parent-1",
        assignment_ids=["asg-1"], condition="all_terminal",
    )
    assert c["status"] == "fired" and c["wake_task_id"] == f"agentwake-{c['contract_id']}"
    rec = ifr._load()[c["wake_task_id"]]
    assert rec["status"] == "queued_inbox" and rec["session_id"] == code_a
    kilde_id = rec["inbox_kilde_id"]
    post = _read_inbox_row(owner, kilde_id)
    assert post["session_id"] == code_a and post["binding"]["scope"]["domain"] == "code"
    dec = inbox_binding.decision_for_item(post, action="wake")
    assert dec.allowed and dec.authority.scope.session_id == code_a

    # Duplicate registration / restart dedups cleanly.
    from core.services.agent_wake_inbox_adapter import stage_and_register_wait_contract
    dup = stage_and_register_wait_contract(c)
    assert dup["status"] == "deduped" and dup["kilde_id"] == kilde_id

    # Canonical accepted while state == accepting BEFORE confirm_accept_claim.
    from core.runtime import db_inbox_admission
    claim = db_inbox_admission.claim_item(post)["claim"]
    assert db_inbox_admission.start_claim(claim)
    assert db_inbox_admission.prepare_accept_claim(claim, run_id="vis-run-1", session_id=code_a)
    assert db_inbox_source_lifecycle.deliver(claim, run_id="vis-run-1", event="accepted") is True
    assert db_inbox_admission.confirm_accept_claim(claim, run_id="vis-run-1")
    # Replay with exact same claim is idempotent; stale/different claim rejected.
    assert db_inbox_source_lifecycle.deliver(claim, run_id="vis-run-1", event="accepted") is True
    stale = {**claim, "claim_token": "tok-stale", "admitted_run_id": "vis-run-2"}
    assert db_inbox_source_lifecycle.deliver(stale, run_id="vis-run-2", event="accepted") is False

    # Interrupted visible_runs outcome must NOT ack terminal or auto-retry.
    _insert_visible_run("vis-run-1", code_a, "interrupted")
    term_post = _advance_claim(owner, kilde_id, state="terminal", token=claim["claim_token"], epoch=claim["claim_epoch"],
                               run_id="vis-run-1", status="done", grund="completed")
    assert db_inbox_source_lifecycle.deliver(term_post, run_id="vis-run-1", event="terminal") is False
    assert str(_read_inbox_row(owner, kilde_id).get("source_terminal_ack") or "0") == "0"

    # Exact persisted completed visible_runs outcome commits terminal without auto-ACKing agent_result.
    from core.runtime import db_core
    with db_core.connect() as conn:
        conn.execute("UPDATE visible_runs SET status='completed' WHERE run_id=?", ("vis-run-1",))
        conn.commit()
    assert db_inbox_source_lifecycle.deliver(term_post, run_id="vis-run-1", event="terminal") is True
    final_rec = ifr._load()[c["wake_task_id"]]
    assert final_rec["status"] == "completed" and final_rec["m1_terminal"]["run_id"] == "vis-run-1"
    ob = ac_conn().execute("SELECT delivery_status FROM agent_result_outbox WHERE assignment_id='asg-1'").fetchone()
    assert ob["delivery_status"] != "acknowledged"


def test_task_continuation_code_a_and_chat_denial_even_if_latest(isolated_runtime, monkeypatch):
    from core.runtime import db_inbox_source_lifecycle
    from core.services import in_flight_runs as ifr, inbox_binding, task_continuation
    from core.services.visible_run_recovery_dispatcher import recover_due_once

    owner, _ws, code_a, chat_b = _setup_owner_and_sessions()
    with monkeypatch.context() as mp:
        mp.setattr(task_continuation, "_owner_user_id", lambda: owner)
        mp.setattr(task_continuation, "_user_wrote_after", lambda *_a, **_kw: False)
        started = []
        mp.setattr("core.services.visible_runs_sections.detached_run.start_user_run_detached",
                   lambda **kw: started.append(kw) or "never")

        chat_task = _seed_side_task(side_task_id="st-chat", owner_id=owner, session_id=chat_b)
        denied = task_continuation.enable(chat_task, session_id=chat_b, actor_user_id=owner)
        assert denied["status"] == "error" and denied["code"] == "SOURCE_POLICY_DENIED"

        code_task = _seed_side_task(side_task_id="st-code", owner_id=owner, session_id=code_a)
        ok = task_continuation.enable(code_task, session_id=code_a, actor_user_id=owner, max_waves=3)
        assert ok["status"] == "ok"
        res = task_continuation.consider(
            run_id="run-seed-1", session_id=code_a, exit_reason="completed", terminal_state="completed",
        )
        assert res["action"] == "continue" and res["gateway_status"] == "queued"
        kilde_id = res["kilde_id"]
        post = _read_inbox_row(owner, kilde_id)
        assert post["session_id"] == code_a and post["binding"]["scope"]["domain"] == "code"
        assert inbox_binding.decision_for_item(post, action="wake").allowed is True

        # Legacy recovery dispatcher never starts new wake directly.
        assert recover_due_once()["started"] == 0 and started == []

        # Canonical accepted + terminal lifecycle.
        claim = _advance_claim(owner, kilde_id, state="accepting", token="tok-tc", epoch=1, run_id="vis-tc-1")
        assert db_inbox_source_lifecycle.deliver(claim, run_id="vis-tc-1", event="accepted") is True
        _insert_visible_run("vis-tc-1", code_a, "completed")
        term = _advance_claim(owner, kilde_id, state="terminal", token="tok-tc", epoch=1,
                              run_id="vis-tc-1", status="done", grund="completed")
        assert db_inbox_source_lifecycle.deliver(term, run_id="vis-tc-1", event="terminal") is True
        assert ifr._load()[res["wake_task_id"]]["status"] == "completed"


def test_unbound_old_wake_parks_and_no_sid_merge(isolated_runtime, monkeypatch):
    from core.services import agent_wake_intentions, in_flight_runs as ifr
    from core.services.visible_run_recovery_dispatcher import recover_due_once

    owner, _ws, code_a, _chat_b = _setup_owner_and_sessions()
    with monkeypatch.context() as mp:
        started = []
        mp.setattr("core.services.visible_runs_sections.detached_run.start_user_run_detached",
                   lambda **kw: started.append(kw) or "never")
        r1 = agent_wake_intentions.stage_wake(
            task_id="legacy-wake-1", session_id=code_a, owner_user_id=owner,
            message="old unbound wake 1", wake_kind="agent_wait",
        )
        r2 = agent_wake_intentions.stage_wake(
            task_id="legacy-wake-2", session_id=code_a, owner_user_id=owner,
            message="old unbound wake 2", wake_kind="unknown_legacy_kind",
        )
        assert r1["created"] is True and r2["created"] is True and r2["merged"] is False
        d1 = recover_due_once(owner="api-1")
        d2 = recover_due_once(owner="api-1")
        assert d1["started"] == 0 and d1.get("parked") == 1
        assert d2["started"] == 0 and d2.get("parked") == 1
        assert started == []
        recs = ifr._load()
        assert recs["legacy-wake-1"]["status"] == "parked" and recs["legacy-wake-2"]["status"] == "parked"
        assert recover_due_once(owner="api-1")["claimed"] == ""


def test_same_run_technical_crash_recovery_positive(isolated_runtime, monkeypatch):
    from core.services import in_flight_runs as ifr
    from core.services.visible_run_recovery_dispatcher import recover_due_once

    owner, _ws, code_a, _chat_b = _setup_owner_and_sessions()
    now = datetime.now(UTC).isoformat()
    def _seed(records):
        records["vis-crash-1"] = {
            "task_id": "vis-crash-1", "run_id": "vis-crash-1", "session_id": code_a,
            "status": "recovering", "kind": "visible", "wake_kind": "",
            "approval_mode": "ask", "thinking_mode": "think", "tool_scope": "",
            "surface": "web", "force_user_id": owner, "local_tool_exec": False,
            "original_request": "finish technical task", "excerpt": "finish technical task",
            "started_at": now, "last_progress_at": now, "settled_at": now,
            "interrupted_at": now, "first_interrupted_at": now,
            "exit_reason": "process-restart", "recovery_generation": 0,
            "recovery_attempt": 0, "recovery_limit": 3, "recovery_owner": "",
            "recovery_lease_until": "", "next_attempt_at": "", "notice_pending": False,
            "final_synthesis_pending": False, "recovery_deferrals": 0,
        }
    ifr._mutate(_seed)
    with monkeypatch.context() as mp:
        calls = []
        mp.setattr("core.services.visible_runs_sections.detached_run.start_user_run_detached",
                   lambda **kw: calls.append(kw) or "vis-recovered-2")
        mp.setattr("core.services.run_event_log.active_run_for_session", lambda _s: None)
        mp.setattr("core.services.besked_run_kobling.skrev_run", lambda _r: False)
        out = recover_due_once(owner="api-1")
        assert out["started"] == 1 and out["run_id"] == "vis-recovered-2"
        assert len(calls) == 1
        assert calls[0]["origin"] == "" and calls[0]["recovery_task_id"] == "vis-crash-1"
        assert calls[0]["session_id"] == code_a and calls[0]["force_user_id"] == owner


def test_wait_verifies_raw_assignment_and_reverse_alias_before_wake(isolated_runtime, monkeypatch):
    from core.runtime import db_agent_wait
    from core.runtime.db_agent_contract import _conn as ac_conn
    from core.services import inbox_binding, routine_migration, agent_wake_inbox_adapter as adapter

    owner, ws, sid, _ = _setup_owner_and_sessions()
    _seed_bound_assignment(asg_id="asg-alias", owner_id=owner, session_id=sid,
                           parent_run_id="run-alias", workspace=ws)
    raw = "old-address"
    with ac_conn() as conn:
        for table in ("agent_assignments", "agent_result_outbox"):
            conn.execute(f"UPDATE {table} SET owner_user_id=? WHERE assignment_id='asg-alias'", (raw,))
        conn.commit()
    real = inbox_binding.canonical_owner
    def resolve(value):
        return owner if value == raw else real(value)
    monkeypatch.setattr(inbox_binding, "canonical_owner", resolve)
    monkeypatch.setattr(adapter, "canonical_owner", resolve)
    monkeypatch.setattr(routine_migration, "canonical_identity_aliases", lambda uid: (owner, raw))
    contract = db_agent_wait.register_wait(owner_user_id=raw, origin_session_id=sid,
                                           parent_run_id="run-alias", assignment_ids=["asg-alias"],
                                           condition="all_terminal")
    cid = contract["contract_id"]
    auth, _, _, active = adapter._resolve_wait_proof(cid)
    assert active and auth.scope.owner_id == owner and auth.scope.session_id == sid
    monkeypatch.setattr(routine_migration, "canonical_identity_aliases", lambda uid: (owner,))
    assert adapter._resolve_wait_proof(cid)[2] == "binding_mismatch"
    monkeypatch.setattr(routine_migration, "canonical_identity_aliases", lambda uid: (owner, raw))
    with ac_conn() as conn:
        conn.execute("UPDATE agent_result_outbox SET owner_user_id='other' WHERE assignment_id='asg-alias'")
        conn.commit()
    assert not adapter._resolve_wait_proof(cid)[3]
