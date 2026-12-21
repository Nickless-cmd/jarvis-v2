"""Focused M2 self-wakeup source_decision and build_execution_prompt tests."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
import hashlib
import json
import pytest

from tests.inbox_admission_support import world  # noqa: F401


@pytest.fixture
def sw_world(world, monkeypatch):  # noqa: F811
    from core.services import inbox_source_adapters, self_wakeup_inbox_adapter as sw_adapter

    orig_resolver = getattr(inbox_source_adapters, "resolver", None)
    orig_adapter = getattr(inbox_source_adapters, "adapter", None)

    def _resolver(kind):
        if kind == sw_adapter.SOURCE_KIND:
            return sw_adapter.resolve
        return orig_resolver(kind) if callable(orig_resolver) else None

    def _adapter(kind):
        if kind == sw_adapter.SOURCE_KIND:
            return sw_adapter
        return orig_adapter(kind) if callable(orig_adapter) else None

    def _source_event(post, event):
        binding = (post or {}).get("binding") or {}
        if binding.get("source_kind") == sw_adapter.SOURCE_KIND:
            return sw_adapter.source_event(post, event)
        return True

    monkeypatch.setattr(inbox_source_adapters, "resolver", _resolver)
    monkeypatch.setattr(inbox_source_adapters, "adapter", _adapter)
    monkeypatch.setattr(inbox_source_adapters, "source_event", _source_event)
    return world


def _inbox_row(db_inbox, owner: str, wakeup_id: str) -> dict:
    with db_inbox.connect() as conn:
        db_inbox._ensure_skema(conn)
        rows = conn.execute(
            "SELECT * FROM inbox_items WHERE bruger_id=? ORDER BY id",
            (owner,),
        ).fetchall()
    for r in rows:
        post = db_inbox._post_fra_raekke(r)
        if (post.get("binding") or {}).get("source_id") == wakeup_id:
            return post
    raise AssertionError(f"inbox row not found for {wakeup_id}")


def _raw_inbox_row(db_inbox, owner: str, kilde_id: str) -> dict:
    with db_inbox.connect() as conn:
        db_inbox._ensure_skema(conn)
        row = conn.execute(
            "SELECT * FROM inbox_items WHERE bruger_id=? AND kilde_id=?",
            (owner, kilde_id),
        ).fetchone()
    assert row is not None
    return dict(row)


def _set_wakeup_times(
    db_inbox,
    owner: str,
    wakeup_id: str,
    *,
    fire_at: datetime,
    expires_at: datetime | None = None,
) -> None:
    from core.runtime import db_inbox_admission as adm
    from core.runtime.state_store import med_laas
    from core.services import self_wakeup as sw

    with med_laas(sw._STATE_KEY):
        records = sw._load()
        for r in records:
            if r.get("wakeup_id") == wakeup_id:
                fire_iso = fire_at.isoformat()
                r["fire_at"] = fire_iso
                if isinstance(r.get("m1_binding"), dict):
                    r["m1_binding"]["due_at"] = fire_iso
                if expires_at is not None:
                    exp_iso = expires_at.isoformat()
                    r["expires_at"] = exp_iso
                    if isinstance(r.get("m1_binding"), dict):
                        r["m1_binding"]["expires_at"] = exp_iso
        sw._save(records)

    with db_inbox.connect() as conn:
        db_inbox._ensure_skema(conn)
        rows = conn.execute(
            "SELECT * FROM inbox_items WHERE bruger_id=?",
            (owner,),
        ).fetchall()
        for row in rows:
            raw = row["binding_json"]
            if not raw:
                continue
            b = json.loads(raw)
            if b.get("source_id") == wakeup_id:
                b["due_at"] = fire_at.isoformat()
                if expires_at is not None:
                    b["expires_at"] = expires_at.isoformat()
                payload = {
                    "tekst": row["beskrivelse"],
                    "origin": row["origin"],
                    "task_id": row["task_id"],
                    "importance": row["importance"],
                    "max_tool_calls": row["max_tool_calls"],
                    "max_seconds": row["max_seconds"],
                }
                fp = hashlib.sha256(adm._json([payload, b]).encode()).hexdigest()
                conn.execute(
                    "UPDATE inbox_items SET binding_json=?, payload_hash=?, expires_at=? WHERE id=?",
                    (adm._json(b), fp, b.get("expires_at", ""), row["id"]),
                )


def test_inbox_done_and_drop_code_chat_same_home_and_idempotency(sw_world):
    from core.identity.workspace_context import reset_context, set_context
    from core.services import inbox_state, self_wakeup as sw, self_wakeup_inbox_adapter as sw_adapter

    _db, db_inbox, _binding, code_sid, chat_sid, _state, _add = sw_world

    # Code home: inbox_state.done
    t_code = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=code_sid)
    try:
        wid_code = sw.schedule_self_wakeup(delay_seconds=120, prompt="verify code done")["wakeup"]["wakeup_id"]
        post_code = _inbox_row(db_inbox, "owner", wid_code)

        res_done = inbox_state.done("owner", post_code["kilde_id"], bevis="checked manually")
        assert res_done["status"] == "ok"
        assert res_done["type"] == "self_wakeup"

        row_code = _raw_inbox_row(db_inbox, "owner", post_code["kilde_id"])
        assert row_code["status"] == db_inbox.STATUS_DONE
        assert row_code["admission_state"] == "terminal"
        assert row_code["source_terminal_ack"] == 1
        assert row_code["claim_token"] == ""

        rec_code = next(r for r in sw._load() if r["wakeup_id"] == wid_code)
        assert rec_code["status"] == "consumed"
        assert rec_code["consumed_at"]
        assert rec_code["m1_decision"]["action"] == "done"
        assert len(rec_code["inbox_receipts"]) == 1
        assert rec_code["inbox_receipts"][0].startswith("decision:decision:done:")

        # Idempotent same-decision retry succeeds; conflicting terminal state denied
        retry_done = inbox_state.done("owner", post_code["kilde_id"])
        assert retry_done["status"] == "ok"
        assert retry_done.get("allerede") == db_inbox.STATUS_DONE

        conflict_drop = inbox_state.drop("owner", post_code["kilde_id"], reason="too late")
        assert conflict_drop["status"] == "fejl"
        assert conflict_drop["reason"] == "conflicting_terminal_state"
    finally:
        reset_context(t_code)

    # Chat home: inbox_state.drop requires non-empty reason
    t_chat = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=chat_sid)
    try:
        wid_chat = sw.schedule_self_wakeup(delay_seconds=120, prompt="verify chat drop")["wakeup"]["wakeup_id"]
        post_chat = _inbox_row(db_inbox, "owner", wid_chat)

        no_reason = inbox_state.drop("owner", post_chat["kilde_id"], reason="")
        assert no_reason["status"] == "fejl"
        assert no_reason["reason"] == "reason_required"

        res_drop = inbox_state.drop("owner", post_chat["kilde_id"], reason="no longer needed")
        assert res_drop["status"] == "ok"
        assert res_drop["type"] == "self_wakeup"

        row_chat = _raw_inbox_row(db_inbox, "owner", post_chat["kilde_id"])
        assert row_chat["status"] == db_inbox.STATUS_DROP
        assert row_chat["admission_state"] == "terminal"
        assert row_chat["source_terminal_ack"] == 1

        rec_chat = next(r for r in sw._load() if r["wakeup_id"] == wid_chat)
        assert rec_chat["status"] == "cancelled"
        assert rec_chat["cancelled_at"]
        assert rec_chat["cancel_reason"] == "no longer needed"
        assert rec_chat["m1_decision"]["action"] == "drop"
        assert len(rec_chat["inbox_receipts"]) == 1
        assert rec_chat["inbox_receipts"][0].startswith("decision:decision:drop:")

        retry_drop = inbox_state.drop("owner", post_chat["kilde_id"], reason="still dropped")
        assert retry_drop["status"] == "ok"
        assert retry_drop.get("allerede") == db_inbox.STATUS_DROP

        conflict_done = inbox_state.done("owner", post_chat["kilde_id"])
        assert conflict_done["status"] == "fejl"
        assert conflict_done["reason"] == "conflicting_terminal_state"

        # Direct forged source_decision without durable fence is rejected pre-effect
        forged = sw_adapter.source_decision(post_chat, "done")
        assert forged["status"] == "rejected"
        assert forged["definite_no_effect"] is True
    finally:
        reset_context(t_chat)


def test_inbox_done_drop_tab_b_foreign_revoked_role_and_tools_whitelist(sw_world):
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime.db_core import connect
    from core.services import chat_sessions, inbox_state, self_wakeup as sw

    _db, db_inbox, _binding, tab_a, tab_b, _state, _add = sw_world

    t_a = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=tab_a)
    try:
        wid = sw.schedule_self_wakeup(delay_seconds=120, prompt="tab a bound")["wakeup"]["wakeup_id"]
        post = _inbox_row(db_inbox, "owner", wid)
    finally:
        reset_context(t_a)

    # Tab B of same owner cannot decide Tab A's wakeup
    t_b = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=tab_b)
    try:
        r_done_b = inbox_state.done("owner", post["kilde_id"])
        r_drop_b = inbox_state.drop("owner", post["kilde_id"], reason="wrong tab")
        assert r_done_b["status"] == "denied"
        assert r_drop_b["status"] == "denied"
    finally:
        reset_context(t_b)

    # Foreign user with valid session cannot decide by raw kilde_id
    t_other_init = set_context(workspace_name="other", user_id="other", role="member")
    try:
        other_sid = chat_sessions.create_chat_session(kind="chat")["id"]
    finally:
        reset_context(t_other_init)

    t_other = set_context(workspace_name="other", user_id="other", role="member", session_id=other_sid)
    try:
        assert inbox_state.done("owner", post["kilde_id"])["status"] == "denied"
        assert inbox_state.drop("owner", post["kilde_id"], reason="foreign")["status"] == "denied"
        assert inbox_state.done("other", post["kilde_id"])["status"] == "denied"
    finally:
        reset_context(t_other)

    # Revoked durable role denies both inbox_state and inbox_tools paths
    with connect() as conn:
        conn.execute("UPDATE users SET role='revoked' WHERE user_id='owner'")
    t_a_rev = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=tab_a)
    try:
        r_rev_done = inbox_state.done("owner", post["kilde_id"])
        r_rev_drop = inbox_state.drop("owner", post["kilde_id"], reason="revoked")
        assert r_rev_done["status"] == "denied"
        assert r_rev_drop["status"] == "denied"
        # Exercise inbox_tools error whitelist if module exposes tool executors
        try:
            from core.services import inbox_tools
        except Exception:
            inbox_tools = None
        if inbox_tools is not None:
            exec_done = getattr(inbox_tools, "_exec_inbox_done", None)
            exec_drop = getattr(inbox_tools, "_exec_inbox_drop", None)
            allowed_error_statuses = {"denied", "fejl", "error"}
            if callable(exec_done):
                t_res = exec_done({"id": post["kilde_id"], "kilde_id": post["kilde_id"]})
                assert t_res.get("status") in allowed_error_statuses
            if callable(exec_drop):
                t_res = exec_drop({"id": post["kilde_id"], "kilde_id": post["kilde_id"], "reason": "revoked"})
                assert t_res.get("status") in allowed_error_statuses
    finally:
        reset_context(t_a_rev)
        with connect() as conn:
            conn.execute("UPDATE users SET role='owner' WHERE user_id='owner'")

    # Wakeup and inbox item remain completely untouched
    rec = next(r for r in sw._load() if r["wakeup_id"] == wid)
    assert rec["status"] == "pending"
    raw_row = _raw_inbox_row(db_inbox, "owner", post["kilde_id"])
    assert raw_row["status"] == db_inbox.STATUS_AABEN
    assert raw_row["admission_state"] == "bound"


def test_active_claim_concurrent_cancel_lost_commit_save_failure_and_interrupted(sw_world, monkeypatch):
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime import (
        db_inbox_admission as adm,
        db_inbox_decisions,
        db_inbox_source_lifecycle as lifecycle,
    )
    from core.runtime.state_store import med_laas
    from core.services import inbox_state, self_wakeup as sw, self_wakeup_inbox_adapter as sw_adapter

    _db, db_inbox, _binding, code_sid, chat_sid, _state, _add = sw_world

    # 1. Active accepted automatic claim denies manual done/drop and public cancel/consume
    t_code = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=code_sid)
    try:
        wid_auto = sw.schedule_self_wakeup(delay_seconds=60, prompt="auto run")["wakeup"]["wakeup_id"]
        _set_wakeup_times(db_inbox, "owner", wid_auto, fire_at=datetime.now(UTC) - timedelta(seconds=15))
        post_auto = _inbox_row(db_inbox, "owner", wid_auto)

        claimed = adm.claim_item(post_auto)
        assert claimed["status"] == "ok"
        claim = claimed["claim"]
        assert adm.start_claim(claim) is True
        assert adm.prepare_accept_claim(claim, run_id="run-auto-1", session_id=code_sid) is True
        assert lifecycle.deliver(claim, run_id="run-auto-1", event="accepted") is True
        assert adm.confirm_accept_claim(claim, run_id="run-auto-1") is True

        assert inbox_state.done("owner", post_auto["kilde_id"])["reason"] == "item_in_flight"
        assert inbox_state.drop("owner", post_auto["kilde_id"], reason="stop")["reason"] == "item_in_flight"

        c_res = sw.cancel_wakeup(wid_auto)
        assert c_res["status"] == "error"
        assert c_res["reason"] == "active_run_cancel_unsupported"

        m_res = sw.mark_wakeup_consumed(wid_auto)
        assert m_res["status"] == "error"
        assert m_res["reason"] == "active_automatic_claim"

        # Interrupted automatic run parks in needs_reconcile; never consumed
        assert adm.settle_claim(claim, run_id="run-auto-1", outcome="interrupted") is False
        assert inbox_state.done("owner", post_auto["kilde_id"])["reason"] == "needs_reconcile"
        assert sw.mark_wakeup_consumed(wid_auto)["status"] == "error"
        rec_auto = next(r for r in sw._load() if r["wakeup_id"] == wid_auto)
        assert rec_auto["status"] != "consumed"
    finally:
        reset_context(t_code)

    # 2. Concurrent source cancellation after fence reservation refuses pre-effect and releases fence
    t_code2 = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=code_sid)
    try:
        wid_conc = sw.schedule_self_wakeup(delay_seconds=120, prompt="concurrent cancel")["wakeup"]["wakeup_id"]
        post_conc = _inbox_row(db_inbox, "owner", wid_conc)

        orig_decision = sw_adapter.source_decision

        def _cancel_before_decision(reserved_post, act, *, reason="", bevis=""):
            with med_laas(sw._STATE_KEY):
                recs = sw._load()
                for r in recs:
                    if r["wakeup_id"] == wid_conc:
                        r["status"] = "cancelled"
                        r["cancelled_at"] = datetime.now(UTC).isoformat()
                sw._save(recs)
            return orig_decision(reserved_post, act, reason=reason, bevis=bevis)

        monkeypatch.setattr(sw_adapter, "source_decision", _cancel_before_decision)
        res_conc = inbox_state.done("owner", post_conc["kilde_id"])
        monkeypatch.setattr(sw_adapter, "source_decision", orig_decision)

        assert res_conc["status"] == "denied"
        assert res_conc["reason"] == "authority_changed"
        row_conc = _raw_inbox_row(db_inbox, "owner", post_conc["kilde_id"])
        assert row_conc["status"] == db_inbox.STATUS_AABEN
        assert row_conc["admission_state"] == "bound"
        rec_conc = next(r for r in sw._load() if r["wakeup_id"] == wid_conc)
        assert rec_conc["status"] == "cancelled"
    finally:
        reset_context(t_code2)

    # 3. Source save failure during source_decision parks inbox row in needs_reconcile (no false done)
    t_chat = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=chat_sid)
    try:
        wid_sf = sw.schedule_self_wakeup(delay_seconds=120, prompt="save fails")["wakeup"]["wakeup_id"]
        post_sf = _inbox_row(db_inbox, "owner", wid_sf)

        orig_save = sw._save
        monkeypatch.setattr(sw, "_save", lambda _recs: (_ for _ in ()).throw(OSError("disk full")))
        res_sf = inbox_state.done("owner", post_sf["kilde_id"])
        monkeypatch.setattr(sw, "_save", orig_save)

        assert res_sf["status"] == "fejl"
        assert res_sf["reason"] == "needs_reconcile"
        row_sf = _raw_inbox_row(db_inbox, "owner", post_sf["kilde_id"])
        assert row_sf["status"] == db_inbox.STATUS_AABEN
        assert row_sf["admission_state"] == "needs_reconcile"
        assert inbox_state.done("owner", post_sf["kilde_id"])["reason"] == "needs_reconcile"
        rec_sf = next(r for r in sw._load() if r["wakeup_id"] == wid_sf)
        assert rec_sf["status"] == "pending"
    finally:
        reset_context(t_chat)

    # 4. Lost SQLite commit after durable source save parks in needs_reconcile; receipt persists
    t_chat2 = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=chat_sid)
    try:
        wid_lost = sw.schedule_self_wakeup(delay_seconds=120, prompt="lost commit")["wakeup"]["wakeup_id"]
        post_lost = _inbox_row(db_inbox, "owner", wid_lost)

        orig_commit = db_inbox_decisions.commit_decision_fence
        monkeypatch.setattr(
            db_inbox_decisions,
            "commit_decision_fence",
            lambda *_a, **_kw: (_ for _ in ()).throw(RuntimeError("sqlite commit lost")),
        )
        res_lost = inbox_state.done("owner", post_lost["kilde_id"])
        monkeypatch.setattr(db_inbox_decisions, "commit_decision_fence", orig_commit)

        assert res_lost["status"] == "fejl"
        assert res_lost["reason"] == "needs_reconcile"
        row_lost = _raw_inbox_row(db_inbox, "owner", post_lost["kilde_id"])
        assert row_lost["status"] == db_inbox.STATUS_AABEN
        assert row_lost["admission_state"] == "needs_reconcile"
        rec_lost = next(r for r in sw._load() if r["wakeup_id"] == wid_lost)
        assert rec_lost["status"] == "consumed"
        assert len(rec_lost["inbox_receipts"]) == 1
    finally:
        reset_context(t_chat2)


def test_build_execution_prompt_and_dispatch_tekst_fresh_extra_and_fences(sw_world):
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime.db_core import connect
    from core.services import (
        inbox_idle_waker,
        self_wakeup as sw,
        self_wakeup_inbox_adapter as sw_adapter,
    )

    _db, db_inbox, _binding, code_sid, chat_sid, _state, _add = sw_world

    t_code = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=code_sid)
    try:
        wid = sw.schedule_self_wakeup(delay_seconds=120, prompt="check worker logs")["wakeup"]["wakeup_id"]
        post_before = _inbox_row(db_inbox, "owner", wid)
        raw_before = _raw_inbox_row(db_inbox, "owner", post_before["kilde_id"])

        # Authorized extra added after booking
        add_ok = sw.add_wakeup_extra(wid, "focus on worker-2 latency")
        assert add_ok["status"] == "ok"
    finally:
        reset_context(t_code)

    # Wrong-home extra from Tab B must be rejected and never alter prompt
    t_tab_b = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=chat_sid)
    try:
        add_bad = sw.add_wakeup_extra(wid, "INJECTED_FROM_TAB_B")
        assert add_bad["status"] == "error"
        assert add_bad["reason"] == "scope_mismatch"
    finally:
        reset_context(t_tab_b)

    # Inbox stored payload_hash and immutable beskrivelse are untouched; replay dedups
    raw_after = _raw_inbox_row(db_inbox, "owner", post_before["kilde_id"])
    assert raw_after["payload_hash"] == raw_before["payload_hash"]
    assert raw_after["beskrivelse"] == raw_before["beskrivelse"]
    assert "focus on worker-2 latency" not in raw_after["beskrivelse"]

    rec = next(r for r in sw._load() if r["wakeup_id"] == wid)
    replay = sw_adapter.register_self_wakeup_occurrence(rec)
    assert replay["status"] == "deduped"

    # Actual waker _dispatch_tekst + adapter build_execution_prompt include fresh extra
    built = sw_adapter.build_execution_prompt(post_before)
    assert "check worker logs" in built
    assert "focus on worker-2 latency" in built
    assert "INJECTED_FROM_TAB_B" not in built

    dispatched_text = inbox_idle_waker._dispatch_tekst(post_before)
    assert "focus on worker-2 latency" in dispatched_text
    assert "INJECTED_FROM_TAB_B" not in dispatched_text

    # Tampered binding cannot build execution prompt
    tampered_post = {
        **post_before,
        "binding": {**post_before["binding"], "lineage": "forged"},
    }
    assert sw_adapter.build_execution_prompt(tampered_post) == ""

    # Revoked role blocks both add_wakeup_extra and build_execution_prompt
    with connect() as conn:
        conn.execute("UPDATE users SET role='revoked' WHERE user_id='owner'")
    try:
        t_rev = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=code_sid)
        try:
            assert sw.add_wakeup_extra(wid, "REVOKED_EXTRA")["status"] == "error"
        finally:
            reset_context(t_rev)
        assert sw_adapter.build_execution_prompt(post_before) == ""
    finally:
        with connect() as conn:
            conn.execute("UPDATE users SET role='owner' WHERE user_id='owner'")

    # Expired source blocks both add_wakeup_extra and build_execution_prompt
    past_due = datetime.now(UTC) - timedelta(hours=30)
    past_exp = datetime.now(UTC) - timedelta(hours=6)
    _set_wakeup_times(db_inbox, "owner", wid, fire_at=past_due, expires_at=past_exp)
    post_exp = _inbox_row(db_inbox, "owner", wid)
    t_exp = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=code_sid)
    try:
        res_exp = sw.add_wakeup_extra(wid, "EXPIRED_EXTRA")
        assert res_exp["status"] == "error"
        assert res_exp["reason"] == "expired"
    finally:
        reset_context(t_exp)
    assert sw_adapter.build_execution_prompt(post_exp) == ""


def test_manual_cancellation_denies_unknown_canonical_claim_state(sw_world, monkeypatch):
    import sqlite3
    from core.identity.workspace_context import reset_context, set_context
    from core.services import self_wakeup as sw

    _, db_inbox, _, code_sid, _, _, _ = sw_world
    token = set_context(workspace_name='owner', user_id='owner', role='owner', session_id=code_sid)
    try:
        wid = sw.schedule_self_wakeup(delay_seconds=120, prompt='claim lookup fails')['wakeup']['wakeup_id']
        def unavailable():
            raise sqlite3.OperationalError('claim store unavailable')
        monkeypatch.setattr(db_inbox, 'connect', unavailable)
        assert sw.cancel_wakeup(wid)['status'] == 'error'
        assert sw.mark_wakeup_consumed(wid)['reason'] == 'needs_reconcile'
        record = next(r for r in sw._load() if r['wakeup_id'] == wid)
        assert record['status'] == 'pending'
        assert not record.get('cancelled_at') and not record.get('consumed_at')
    finally:
        reset_context(token)
