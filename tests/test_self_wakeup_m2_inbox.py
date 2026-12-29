"""Focused M2 self-wakeup integration tests on real statefile + SQLite."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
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


def _all_inbox_rows(db_inbox, owner: str) -> list[dict]:
    with db_inbox.connect() as conn:
        db_inbox._ensure_skema(conn)
        rows = conn.execute(
            "SELECT * FROM inbox_items WHERE bruger_id=? ORDER BY id",
            (owner,),
        ).fetchall()
    return [db_inbox._post_fra_raekke(r) for r in rows]


def _set_wakeup_times(wakeup_id: str, *, fire_at: datetime, expires_at: datetime | None = None) -> None:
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


def _sync_inbox_binding_times(db_inbox, owner: str, wakeup_id: str, *, fire_at: datetime, expires_at: datetime | None = None) -> None:
    import hashlib
    import json
    from core.runtime import db_inbox_admission as adm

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


def test_chat_and_code_booking_immutable_binding_and_single_projection(sw_world):
    from core.identity.workspace_context import reset_context, set_context
    from core.services import self_wakeup as sw

    _db, db_inbox, binding, code_sid, chat_sid, _state, _add = sw_world

    # Code home booking
    t_code = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=code_sid)
    try:
        res_code = sw.schedule_self_wakeup(delay_seconds=300, prompt="check code tests", reason="ci")
        assert res_code["status"] == "ok"
        w_code = res_code["wakeup"]
        assert w_code["source_kind"] == "self_wakeup"
        assert w_code["domain"] == "code"
        assert w_code["workspace_kind"] == "container"
        assert w_code["workspace_root"] == "/fixture/code"
        assert w_code["booking_role"] == "owner"
        assert w_code["revision"] == 1
        assert w_code["authority_ref"].startswith("self_wakeup:")
        assert w_code["lineage"]
        assert w_code["m1_binding"]["scope"]["session_id"] == code_sid

        # Conflicting supplied SID / owner / role / workspace must deny
        assert sw.schedule_self_wakeup(delay_seconds=120, prompt="x", session_id=chat_sid)["status"] == "error"
        assert sw.schedule_self_wakeup(delay_seconds=120, prompt="x", user_id="other")["status"] == "error"
        assert sw.schedule_self_wakeup(delay_seconds=120, prompt="x", role="member")["status"] == "error"
        assert sw.schedule_self_wakeup(delay_seconds=120, prompt="x", workspace_name="other")["status"] == "error"
    finally:
        reset_context(t_code)

    # Chat home booking
    t_chat = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=chat_sid)
    try:
        res_chat = sw.schedule_self_wakeup(delay_seconds=300, prompt="follow up in chat", reason="chat")
        assert res_chat["status"] == "ok"
        w_chat = res_chat["wakeup"]
        assert w_chat["domain"] == "chat"
        assert w_chat["m1_binding"]["scope"]["session_id"] == chat_sid
    finally:
        reset_context(t_chat)

    # Missing session must deny (no automatic new session / latest owner fallback)
    t_nosid = set_context(workspace_name="owner", user_id="owner", role="owner", session_id="")
    try:
        denied = sw.schedule_self_wakeup(delay_seconds=120, prompt="orphan")
        assert denied["status"] == "error"
    finally:
        reset_context(t_nosid)

    # Exactly one first-class inbox projection per occurrence (no legacy wakeup double-write)
    rows = _all_inbox_rows(db_inbox, "owner")
    assert len(rows) == 2
    assert all(r.get("kildetype") != "wakeup" for r in rows)

    # Read vs wake before due_at
    scope_code = binding._session_scope("owner", code_sid)
    scoped = binding.scoped_items(scope_code)
    assert scoped["status"] == "ok"
    assert len(scoped["items"]) == 1
    post_code = scoped["items"][0]
    assert binding.decision_for_item(post_code, action="read").allowed is True
    wake_dec = binding.decision_for_item(post_code, action="wake")
    assert wake_dec.allowed is False
    assert wake_dec.reason == "not_due"


def test_tab_a_to_b_isolation_and_foreign_id_denial(sw_world):
    from core.identity.workspace_context import reset_context, set_context
    from core.services import chat_sessions, self_wakeup as sw

    _db, _db_inbox, _binding, tab_a, tab_b, _state, _add = sw_world

    t_a = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=tab_a)
    try:
        wid = sw.schedule_self_wakeup(delay_seconds=60, prompt="tab a work")["wakeup"]["wakeup_id"]
    finally:
        reset_context(t_a)

    _set_wakeup_times(wid, fire_at=datetime.now(UTC) - timedelta(seconds=10))

    # Tab B of same owner cannot read, list, add_extra, cancel, or consume Tab A's wakeup
    t_b = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=tab_b)
    try:
        assert sw.list_wakeups() == []
        assert sw.self_wakeup_section() is None
        assert sw.add_wakeup_extra(wid, "leak")["status"] == "error"
        assert sw.cancel_wakeup(wid)["status"] == "error"
        assert sw.mark_wakeup_consumed(wid)["status"] == "error"
    finally:
        reset_context(t_b)

    # Foreign user with their own valid session cannot access by raw wakeup_id
    t_other_init = set_context(workspace_name="other", user_id="other", role="member")
    try:
        other_sid = chat_sessions.create_chat_session(kind="chat")["id"]
    finally:
        reset_context(t_other_init)

    t_other = set_context(workspace_name="other", user_id="other", role="member", session_id=other_sid)
    try:
        assert sw.list_wakeups() == []
        assert sw.self_wakeup_section() is None
        assert sw.add_wakeup_extra(wid, "foreign")["status"] == "error"
        assert sw.cancel_wakeup(wid)["status"] == "error"
        assert sw.mark_wakeup_consumed(wid)["status"] == "error"
    finally:
        reset_context(t_other)

    # Unauthenticated context is denied
    t_none = set_context(workspace_name="", user_id="", role="", session_id="")
    try:
        assert sw.list_wakeups() == []
        assert sw._exec_list_self_wakeups({})["status"] == "error"
        assert sw.self_wakeup_section() is None
        assert sw.mark_wakeup_consumed(wid)["status"] == "error"
    finally:
        reset_context(t_none)

    # Tab A still owns and sees its wakeup intact
    t_a2 = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=tab_a)
    try:
        section = sw.self_wakeup_section()
        assert section is not None and wid in section
        assert sw.add_wakeup_extra(wid, "own extra")["status"] == "ok"
        assert sw.mark_wakeup_consumed(wid)["status"] == "ok"
    finally:
        reset_context(t_a2)


def test_missing_legacy_deleted_home_and_revoked_role(sw_world, monkeypatch):
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime.db_core import connect
    from core.runtime.state_store import med_laas
    from core.services import self_wakeup as sw, wakeup_dispatcher as wd

    _db, db_inbox, binding, code_sid, chat_sid, _state, _add = sw_world
    notified = []
    monkeypatch.setattr(
        wd,
        "_deliver_due_notification",
        lambda **kw: (notified.append(kw) or {"status": "delivered", "target": {"session_id": kw["scope"].session_id}}),
    )
    monkeypatch.setattr(
        wd,
        "_udloes_heartbeat_tick",
        lambda: pytest.fail("user wakeup must never trigger system heartbeat tick"),
    )

    # 1. Missing ID -> unbound
    assert binding.evaluate_authority("self_wakeup", "wake-missing", "wake-missing").reason == "unbound"

    # 2. Legacy unbound record in statefile (no m1_binding) -> never guessed, parks cleanly
    past = (datetime.now(UTC) - timedelta(seconds=30)).isoformat()
    legacy_id = "wake-legacy0001"
    with med_laas(sw._STATE_KEY):
        records = sw._load()
        records.append({
            "wakeup_id": legacy_id,
            "scheduled_at": past,
            "fire_at": past,
            "prompt": "legacy task",
            "reason": "old",
            "status": "pending",
            "user_id": "owner",
            "session_id": code_sid,
            "workspace_name": "owner",
        })
        sw._save(records)

    assert binding.evaluate_authority("self_wakeup", legacy_id, legacy_id).reason == "unbound"
    res_legacy = wd.dispatch_due_wakeups()
    assert legacy_id in res_legacy["parked_ids"]
    assert res_legacy["dispatched"] == 0
    assert notified == []
    legacy_rec = next(r for r in sw._load() if r["wakeup_id"] == legacy_id)
    assert not legacy_rec.get("dispatched")
    assert legacy_rec.get("gateway_parked") is True

    # 3. Deleted / archived Chat home -> invalid_scope, parked without due-notify
    t_chat = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=chat_sid)
    try:
        wid_del = sw.schedule_self_wakeup(delay_seconds=60, prompt="home will archive")["wakeup"]["wakeup_id"]
    finally:
        reset_context(t_chat)
    _set_wakeup_times(wid_del, fire_at=datetime.now(UTC) - timedelta(seconds=20))
    with connect() as conn:
        conn.execute("UPDATE chat_sessions SET archived=1 WHERE session_id=?", (chat_sid,))
    assert binding.evaluate_authority("self_wakeup", wid_del, wid_del, action="wake").reason == "invalid_scope"
    res_del = wd.dispatch_due_wakeups()
    assert wid_del in res_del["parked_ids"]
    assert notified == []

    # 4. Revoked durable role -> inactive_authority & all tool paths deny
    t_code = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=code_sid)
    try:
        wid_rev = sw.schedule_self_wakeup(delay_seconds=60, prompt="role will revoke")["wakeup"]["wakeup_id"]
    finally:
        reset_context(t_code)
    _set_wakeup_times(wid_rev, fire_at=datetime.now(UTC) - timedelta(seconds=20))
    with connect() as conn:
        conn.execute("UPDATE users SET role='revoked' WHERE user_id='owner'")
    assert binding.evaluate_authority("self_wakeup", wid_rev, wid_rev, action="wake").reason == "inactive_authority"
    t_code2 = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=code_sid)
    try:
        assert sw.schedule_self_wakeup(delay_seconds=60, prompt="denied")["status"] == "error"
        assert sw.list_wakeups() == []
        assert sw.cancel_wakeup(wid_rev)["status"] == "error"
    finally:
        reset_context(t_code2)
    res_rev = wd.dispatch_due_wakeups()
    assert wid_rev in res_rev["parked_ids"]
    assert notified == []
    assert _all_inbox_rows(db_inbox, "owner")


def test_restart_replay_cancel_due_notify_and_external_delivery_only(sw_world, monkeypatch):
    from types import SimpleNamespace
    from core.identity.workspace_context import (
        current_session_id,
        current_user_id,
        current_workspace_name,
        reset_context,
        set_context,
    )
    from core.runtime import settings as rt_settings
    from core.services import outbound_nudges, self_wakeup as sw, wakeup_dispatcher as wd

    _db, db_inbox, binding, code_sid, chat_sid, _state, _add = sw_world
    monkeypatch.setattr(
        wd,
        "_udloes_heartbeat_tick",
        lambda: pytest.fail("user wakeup must never trigger system heartbeat tick"),
    )
    monkeypatch.setattr(rt_settings, "load_settings", lambda: SimpleNamespace(nudge_system_enabled=True))

    nudges = []

    def _fake_push_nudge(**kw):
        nudges.append({
            **kw,
            "ctx_user": current_user_id(),
            "ctx_session": current_session_id(),
            "ctx_workspace": current_workspace_name(),
        })
        return {"status": "ok"}

    monkeypatch.setattr(outbound_nudges, "push_nudge", _fake_push_nudge)

    t_code = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=code_sid)
    try:
        wid_ok = sw.schedule_self_wakeup(delay_seconds=60, prompt="due task")["wakeup"]["wakeup_id"]
        wid_cancel = sw.schedule_self_wakeup(delay_seconds=120, prompt="cancel me")["wakeup"]["wakeup_id"]
        assert sw.cancel_wakeup(wid_cancel)["status"] == "ok"
    finally:
        reset_context(t_code)

    t_chat = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=chat_sid)
    try:
        wid_disc = sw.schedule_self_wakeup(
            delay_seconds=60,
            prompt="discord notify only",
            channel="discord",
        )["wakeup"]["wakeup_id"]
        wid_tg = sw.schedule_self_wakeup(
            delay_seconds=60,
            prompt="telegram notify only",
            channel="telegram",
        )["wakeup"]["wakeup_id"]
    finally:
        reset_context(t_chat)

    # Explicit external channels are delivery-only opt-in (read allowed, wake notify_only)
    assert binding.evaluate_authority("self_wakeup", wid_disc, wid_disc, action="read").allowed is True
    past = datetime.now(UTC) - timedelta(seconds=10)
    for wid in (wid_ok, wid_disc, wid_tg):
        _set_wakeup_times(wid, fire_at=past)
        _sync_inbox_binding_times(db_inbox, "owner", wid, fire_at=past)

    ext_wake = binding.evaluate_authority("self_wakeup", wid_disc, wid_disc, action="wake")
    assert ext_wake.allowed is False and ext_wake.reason == "notify_only"
    assert wd.pick_wakeup_run_target(
        channel="discord",
        record_session=chat_sid,
        app_resolver=lambda: chat_sid,
        owner_resolver=lambda: "discord:123",
        is_external=lambda s: s.startswith("discord:"),
        allow_guess=True,
    ) is None

    # Unverified external routes (Telegram + unverified per-principal Discord) must park
    # without falling through to Desk or global get_owner_discord_id().
    monkeypatch.setattr(wd, "_resolve_bound_discord_recipient", lambda _owner: "")

    r1 = wd.dispatch_due_wakeups()
    assert r1["queued_ids"] == [wid_ok]
    assert set(r1["parked_ids"]) == {wid_disc, wid_tg}
    assert r1["dispatched"] == 0

    # In-app notification targeted exact bound principal/session/workspace via fake transport
    assert len(nudges) == 1
    assert nudges[0]["parent_session_id"] == code_sid
    assert nudges[0]["ctx_user"] == "owner"
    assert nudges[0]["ctx_session"] == code_sid
    assert nudges[0]["ctx_workspace"] == "owner"

    rec_ok = next(r for r in sw._load() if r["wakeup_id"] == wid_ok)
    assert rec_ok["status"] == "fired"
    assert rec_ok["gateway_registered"] is True
    assert rec_ok["due_notify_status"] == "delivered"
    assert rec_ok["due_notified_at"]
    assert not rec_ok.get("dispatched")
    assert rec_ok.get("m1_accepted") is None

    for ext_wid in (wid_disc, wid_tg):
        rec_ext = next(r for r in sw._load() if r["wakeup_id"] == ext_wid)
        assert rec_ext["due_notify_status"] == "unsupported"
        assert rec_ext["due_notified_at"] is None
        assert rec_ext["gateway_parked"] is True

    # Second dispatch tick (restart/replay): zero duplicate notifications or rows
    r2 = wd.dispatch_due_wakeups()
    assert r2["queued"] == 0
    assert len(nudges) == 1
    assert len(_all_inbox_rows(db_inbox, "owner")) == 4

    # Cancelled wakeup is inactive and never queued
    assert binding.evaluate_authority("self_wakeup", wid_cancel, wid_cancel, action="wake").reason == "inactive_authority"


def test_failed_due_notification_and_failed_gateway_handoff_are_truthful(sw_world, monkeypatch):
    from types import SimpleNamespace
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime import settings as rt_settings
    from core.services import outbound_nudges, self_wakeup as sw, wake_gateway, wakeup_dispatcher as wd

    _db, db_inbox, _binding, code_sid, chat_sid, _state, _add = sw_world
    monkeypatch.setattr(
        wd,
        "_udloes_heartbeat_tick",
        lambda: pytest.fail("user wakeup must never trigger system heartbeat tick"),
    )
    monkeypatch.setattr(rt_settings, "load_settings", lambda: SimpleNamespace(nudge_system_enabled=True))

    t_code = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=code_sid)
    try:
        wid_fail = sw.schedule_self_wakeup(delay_seconds=60, prompt="transport fails")["wakeup"]["wakeup_id"]
    finally:
        reset_context(t_code)

    t_chat = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=chat_sid)
    try:
        wid_gw_fail = sw.schedule_self_wakeup(delay_seconds=60, prompt="gateway fails")["wakeup"]["wakeup_id"]
    finally:
        reset_context(t_chat)

    past = datetime.now(UTC) - timedelta(seconds=10)
    for wid in (wid_fail, wid_gw_fail):
        _set_wakeup_times(wid, fire_at=past)
        _sync_inbox_binding_times(db_inbox, "owner", wid, fire_at=past)

    # 1. Transport failure must leave truthful due_notify_status='failed' and due_notified_at=None
    calls = []
    monkeypatch.setattr(
        outbound_nudges,
        "push_nudge",
        lambda **kw: (calls.append(kw), (_ for _ in ()).throw(RuntimeError("transport down")))[1],
    )
    orig_gateway = wake_gateway.anmod_om_vaekning

    def _selective_gateway(**kw):
        if kw.get("source_id") == wid_gw_fail:
            return {"status": "rejected", "grund": "authority_unavailable"}
        return orig_gateway(**kw)

    monkeypatch.setattr(wake_gateway, "anmod_om_vaekning", _selective_gateway)

    res = wd.dispatch_due_wakeups()
    assert wid_fail in res["queued_ids"]
    assert wid_gw_fail in res["skipped_ids"]
    assert wid_gw_fail not in res["queued_ids"]
    # Only wid_fail attempted notification; failed gateway handoff never delivered
    assert len(calls) == 1
    assert calls[0]["parent_session_id"] == code_sid

    rec_fail = next(r for r in sw._load() if r["wakeup_id"] == wid_fail)
    assert rec_fail["due_notify_status"] == "failed"
    assert rec_fail["due_notified_at"] is None
    assert "RuntimeError" in rec_fail["due_notify_error"]

    rec_gw = next(r for r in sw._load() if r["wakeup_id"] == wid_gw_fail)
    assert not rec_gw.get("dispatched")
    assert rec_gw.get("due_notified_at") is None
    assert rec_gw.get("due_notify_status") is None


def test_m1_lifecycle_accepted_terminal_reconcile_and_save_failure(sw_world, monkeypatch):
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime import db_inbox_admission as adm, db_inbox_source_lifecycle as lifecycle
    from core.runtime.db_core import connect
    from core.runtime.state_store import med_laas
    from core.services import self_wakeup as sw, self_wakeup_inbox_adapter as sw_adapter

    _db, db_inbox, _binding, code_sid, chat_sid, _state, _add = sw_world

    def _book_due(sid: str, prompt: str) -> tuple[str, dict]:
        tok = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=sid)
        try:
            wid = sw.schedule_self_wakeup(delay_seconds=60, prompt=prompt)["wakeup"]["wakeup_id"]
        finally:
            reset_context(tok)
        past = datetime.now(UTC) - timedelta(seconds=15)
        _set_wakeup_times(wid, fire_at=past)
        _sync_inbox_binding_times(db_inbox, "owner", wid, fire_at=past)
        post = next(r for r in _all_inbox_rows(db_inbox, "owner") if (r.get("binding") or {}).get("source_id") == wid)
        return wid, post

    def _admit(post: dict, *, run_id: str, sid: str) -> dict:
        claimed = adm.claim_item(post)
        assert claimed["status"] == "ok", claimed
        claim = claimed["claim"]
        assert adm.start_claim(claim) is True
        assert adm.prepare_accept_claim(claim, run_id=run_id, session_id=sid) is True
        return claim

    # 1. Failed save cannot ack; confirm_accept_claim blocked; replay after lost ack revalidates live authority
    wid1, post1 = _book_due(code_sid, "m1 success path")
    claim1 = _admit(post1, run_id="run-1", sid=code_sid)

    orig_save = sw._save
    monkeypatch.setattr(sw, "_save", lambda _recs: (_ for _ in ()).throw(OSError("disk full")))
    assert lifecycle.deliver(claim1, run_id="run-1", event="accepted") is False
    assert adm.confirm_accept_claim(claim1, run_id="run-1") is False
    monkeypatch.setattr(sw, "_save", orig_save)
    row_after_fail = next(r for r in _all_inbox_rows(db_inbox, "owner") if r["kilde_id"] == post1["kilde_id"])
    assert str(row_after_fail.get("source_accepted_ack") or "0") == "0"

    assert lifecycle.deliver(claim1, run_id="run-1", event="accepted") is True
    assert adm.confirm_accept_claim(claim1, run_id="run-1") is True
    rec1 = next(r for r in sw._load() if r["wakeup_id"] == wid1)
    assert rec1["dispatched"] is True
    assert rec1["m1_accepted"]["run_id"] == "run-1"
    assert rec1["m1_accepted"]["claim_epoch"] == claim1["claim_epoch"]

    # Tampered post binding is never authority over fresh claim
    tampered = {**claim1, "admitted_run_id": "run-1", "binding": {**claim1["binding"], "lineage": "forged"}}
    assert sw_adapter.source_event(tampered, "accepted") is False

    # Accepted replay must revalidate live role/authority first
    with db_inbox.connect() as conn:
        conn.execute(
            "UPDATE inbox_items SET source_accepted_ack=0 WHERE bruger_id='owner' AND kilde_id=?",
            (post1["kilde_id"],),
        )
    with connect() as conn:
        conn.execute("UPDATE users SET role='revoked' WHERE user_id='owner'")
    lifecycle.reconcile("owner")
    row_revoked = next(r for r in _all_inbox_rows(db_inbox, "owner") if r["kilde_id"] == post1["kilde_id"])
    assert str(row_revoked.get("source_accepted_ack") or "0") == "0"

    with connect() as conn:
        conn.execute("UPDATE users SET role='owner' WHERE user_id='owner'")
    lifecycle.reconcile("owner")
    row_reconciled = next(r for r in _all_inbox_rows(db_inbox, "owner") if r["kilde_id"] == post1["kilde_id"])
    assert str(row_reconciled.get("source_accepted_ack") or "0") == "1"

    # Terminal completed -> consumed
    assert adm.settle_claim(claim1, run_id="run-1", outcome="completed") is True
    assert lifecycle.deliver(claim1, run_id="run-1", event="terminal") is True
    rec1 = next(r for r in sw._load() if r["wakeup_id"] == wid1)
    assert rec1["status"] == "consumed"
    assert rec1["m1_terminal"]["outcome"] == "success"

    # 2. Terminal failed -> failed (distinct from consumed/cancelled)
    wid2, post2 = _book_due(chat_sid, "m1 failed path")
    claim2 = _admit(post2, run_id="run-2", sid=chat_sid)
    assert lifecycle.deliver(claim2, run_id="run-2", event="accepted") is True
    assert adm.confirm_accept_claim(claim2, run_id="run-2") is True
    assert adm.settle_claim(claim2, run_id="run-2", outcome="failed") is True
    assert lifecycle.deliver(claim2, run_id="run-2", event="terminal") is True
    rec2 = next(r for r in sw._load() if r["wakeup_id"] == wid2)
    assert rec2["status"] == "failed"
    assert rec2["m1_terminal"]["outcome"] == "failed"

    # 3. Terminal cancelled -> cancelled
    wid3, post3 = _book_due(code_sid, "m1 cancelled path")
    claim3 = _admit(post3, run_id="run-3", sid=code_sid)
    assert lifecycle.deliver(claim3, run_id="run-3", event="accepted") is True
    assert adm.confirm_accept_claim(claim3, run_id="run-3") is True
    assert adm.settle_claim(claim3, run_id="run-3", outcome="cancelled") is True
    assert lifecycle.deliver(claim3, run_id="run-3", event="terminal") is True
    rec3 = next(r for r in sw._load() if r["wakeup_id"] == wid3)
    assert rec3["status"] == "cancelled"
    assert rec3["m1_terminal"]["outcome"] == "cancelled"

    # 4. Interrupted via actual adm.settle_claim leaves needs_reconcile WITHOUT source callback
    wid4, post4 = _book_due(chat_sid, "m1 interrupted path")
    claim4 = _admit(post4, run_id="run-4", sid=chat_sid)
    assert lifecycle.deliver(claim4, run_id="run-4", event="accepted") is True
    assert adm.confirm_accept_claim(claim4, run_id="run-4") is True
    assert adm.settle_claim(claim4, run_id="run-4", outcome="interrupted") is False
    row4 = next(r for r in _all_inbox_rows(db_inbox, "owner") if r["kilde_id"] == post4["kilde_id"])
    assert row4["admission_state"] == "needs_reconcile"
    assert row4["admission_reason"] == "visible_interrupted"
    assert lifecycle.deliver(claim4, run_id="run-4", event="terminal") is False
    rec4 = next(r for r in sw._load() if r["wakeup_id"] == wid4)
    assert rec4["status"] == "fired"
    assert rec4.get("m1_terminal") is None
    assert wid4 not in sw.forfaldne_ider()

    # 5. Terminal completed must NOT overwrite a cancelled source wakeup as consumed
    wid5, post5 = _book_due(code_sid, "m1 cancel fence")
    claim5 = _admit(post5, run_id="run-5", sid=code_sid)
    assert lifecycle.deliver(claim5, run_id="run-5", event="accepted") is True
    assert adm.confirm_accept_claim(claim5, run_id="run-5") is True
    assert adm.settle_claim(claim5, run_id="run-5", outcome="completed") is True
    with med_laas(sw._STATE_KEY):
        recs = sw._load()
        for r in recs:
            if r["wakeup_id"] == wid5:
                r["status"] = "cancelled"
        sw._save(recs)
    assert lifecycle.deliver(claim5, run_id="run-5", event="terminal") is False
    rec5 = next(r for r in sw._load() if r["wakeup_id"] == wid5)
    assert rec5["status"] == "cancelled"
    assert rec5.get("m1_terminal") is None


def test_operator_wakeup_fired_verifies_auth_scope_and_no_direct_start(sw_world, monkeypatch):
    from core.identity.workspace_context import reset_context, set_context
    from core.services import self_wakeup as sw, self_wakeup_inbox_adapter as sw_adapter

    _db, db_inbox, _binding, code_sid, chat_sid, _state, _add = sw_world
    try:
        from core.services import visible_runs
        monkeypatch.setattr(
            visible_runs,
            "start_autonomous_run",
            lambda *a, **kw: pytest.fail("operator_wakeup_fired must never direct-start runs"),
        )
    except Exception:
        pass

    t_code = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=code_sid)
    try:
        wid = sw.schedule_self_wakeup(delay_seconds=120, prompt="operator timer")["wakeup"]["wakeup_id"]
    finally:
        reset_context(t_code)

    # Unauthenticated callback denied
    t_anon = set_context(workspace_name="", user_id="", role="", session_id="")
    try:
        r_unauth = sw_adapter.handle_operator_wakeup_fired({"wakeup_id": wid, "session_id": code_sid})
        assert r_unauth["registered"] is False
        assert r_unauth["re_engaged"] is False
        assert r_unauth["reason"] == "callback_unauthenticated"
    finally:
        reset_context(t_anon)

    # Authenticated callback with nonexistent wakeup_id or conflicting payload session denied
    t_auth = set_context(workspace_name="owner", user_id="owner", role="owner", session_id="")
    try:
        assert sw_adapter.handle_operator_wakeup_fired({"wakeup_id": "wake-unknown"})["reason"] == "wakeup_not_found"
        r_bad_sid = sw_adapter.handle_operator_wakeup_fired({"wakeup_id": wid, "session_id": chat_sid})
        assert r_bad_sid["registered"] is False
        assert r_bad_sid["reason"] == "payload_scope_mismatch"

        # Valid authenticated callback (even not_due and after add_wakeup_extra)
        # deduplicates cleanly via immutable payload/origin and never direct-starts
        t_extra = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=code_sid)
        try:
            assert sw.add_wakeup_extra(wid, "extra note")["status"] == "ok"
        finally:
            reset_context(t_extra)
        r_ok = sw_adapter.handle_operator_wakeup_fired(
            {"wakeup_id": wid, "session_id": code_sid},
            callback_authenticated=True,
        )
        assert r_ok["received"] is True
        assert r_ok["registered"] is True
        assert r_ok["gateway_status"] == "deduped"
        assert r_ok["re_engaged"] is False
        assert len(_all_inbox_rows(db_inbox, "owner")) == 1
    finally:
        reset_context(t_auth)


def test_expiry_and_cost_budget_preserved(sw_world, monkeypatch):
    from core.identity.workspace_context import reset_context, set_context
    from core.services import self_wakeup as sw

    _db, db_inbox, binding, code_sid, _chat_sid, _state, _add = sw_world
    t_code = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=code_sid)
    try:
        wid = sw.schedule_self_wakeup(delay_seconds=60, prompt="will expire")["wakeup"]["wakeup_id"]
        past_due = datetime.now(UTC) - timedelta(hours=30)
        past_exp = datetime.now(UTC) - timedelta(hours=6)
        _set_wakeup_times(wid, fire_at=past_due, expires_at=past_exp)
        _sync_inbox_binding_times(db_inbox, "owner", wid, fire_at=past_due, expires_at=past_exp)
        assert binding.evaluate_authority("self_wakeup", wid, wid, action="read").reason == "expired"
        assert binding.evaluate_authority("self_wakeup", wid, wid, action="wake").reason == "expired"

        monkeypatch.setattr(
            sw,
            "_vaeknings_forbrug_sidste_doegn",
            lambda _u: {"usd": sw._BLOK_USD_PR_DOEGN + 0.1, "runs": 5, "usd_kendt": True},
        )
        blocked = sw.schedule_self_wakeup(delay_seconds=60, prompt="over budget")
        assert blocked["status"] == "error"
        assert "vaeknings_forbrug_usd" in blocked
    finally:
        reset_context(t_code)
