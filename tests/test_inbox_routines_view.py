"""Focused M4 tests for read-only canonical routines in the unified inbox view."""
from __future__ import annotations

import json
from uuid import uuid4

import pytest


@pytest.fixture
def routine_inbox_world(isolated_runtime, monkeypatch):
    from core.runtime import db_inbox

    monkeypatch.setattr(db_inbox, "_skema_klar", False)
    from core.identity import user_db, workspace_context as ctx
    from core.services import chat_sessions, keyring_store
    from core.services.routine_service import RoutineService
    from core.services.routine_types import RoutineCreate, RoutinePrincipal

    monkeypatch.setattr(keyring_store, "_keyring", lambda: None)
    owner = user_db.create_user(
        email="inbox-rt-owner@example.test",
        name="Owner",
        password=uuid4().hex,
        role="owner",
    )
    other = user_db.create_user(
        email="inbox-rt-other@example.test",
        name="Other",
        password=uuid4().hex,
        role="member",
    )
    token = ctx.set_context(
        workspace_name=owner["workspace"],
        user_id=owner["user_id"],
        role="owner",
        channel="desk",
    )
    chat_a = chat_sessions.create_chat_session(kind="chat")["id"]
    chat_b = chat_sessions.create_chat_session(kind="chat")["id"]
    code_a = chat_sessions.create_chat_session(
        kind="code", workspace_kind="container", workspace_root="/fixture/repo-a",
    )["id"]
    ctx.reset_context(ctx.set_session_id(chat_a))

    def make_cmd(**kw):
        values = dict(
            name="Daily Fixture Routine",
            instruction=b"Inspect fixture state",
            capability_scope="chat",
            trigger_kind="interval",
            trigger_config={"seconds": 600, "timezone": "Europe/Copenhagen"},
            home_choice="CURRENT_SESSION",
            booking_key=f"book-{uuid4().hex[:8]}",
            wake_allowed=True,
            origin_session_id=chat_a,
        )
        values.update(kw)
        return RoutineCreate(**values)

    service = RoutineService(RoutinePrincipal(owner["user_id"], role="owner"))
    original_project = RoutineService._project
    monkeypatch.setattr(RoutineService, "_project", staticmethod(lambda view, event: None))
    yield owner, other, chat_a, chat_b, code_a, ctx, service, make_cmd, original_project
    ctx.reset_context(token)


def _routine_def_items(snapshot):
    return [
        item
        for item in snapshot.items
        if item.get("source_kind") == "routine"
        and str(item.get("occurrence_id") or "").startswith("definition:")
    ]


def _db_snapshot():
    from core.runtime.db_core import connect

    with connect() as conn:
        tables = sorted(
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        )
        out = {"tables": tables}
        for tbl in ("routines", "routine_runs", "inbox_items"):
            if tbl in tables:
                out[tbl] = [
                    dict(r) for r in conn.execute(f"SELECT * FROM {tbl}").fetchall()
                ]
        return out


@pytest.mark.parametrize("mode", ["chat", "code"])
def test_booked_routine_visible_only_in_exact_chat_or_code_home(
    routine_inbox_world, mode
):
    owner, other, chat_a, chat_b, code_a, ctx, service, make_cmd, _ = routine_inbox_world
    from core.services.inbox_view_scope import byg_scoped_indbakke, collect_scoped_inbox

    target_sid = code_a if mode == "code" else chat_a
    other_sid = chat_a if mode == "code" else chat_b

    tok = ctx.set_session_id(target_sid)
    try:
        booked = service.create_and_activate(
            make_cmd(
                name=f"Scoped {mode} routine",
                capability_scope=mode,
                origin_session_id=target_sid,
            )
        )
        snap = collect_scoped_inbox(owner["user_id"])
        view = byg_scoped_indbakke(owner["user_id"])
        cov = snap.coverage["gentagende"]
        assert cov.status == "complete" and cov.complete and cov.count_exact
        assert cov.authorized_count == 1 and cov.known_total == 1
        defs = _routine_def_items(snap)
        assert len(defs) == 1
        item = defs[0]
        assert item["source_id"] == booked.id
        assert item["id"] == booked.id
        assert item["occurrence_id"] == "definition:1"
        assert not bool(item.get("kraever_handling"))
        assert view["coverage"]["gentagende"]["authorized_count"] == 1
        assert view["scope"]["session_id"] == target_sid
        assert view["scope"]["domain"] == mode
    finally:
        ctx.reset_context(tok)

    # Wrong home for same owner: zero items, complete coverage, no foreign leak
    tok_wrong = ctx.set_session_id(other_sid)
    try:
        wrong_snap = collect_scoped_inbox(owner["user_id"])
        wrong_cov = wrong_snap.coverage["gentagende"]
        assert wrong_cov.status == "complete" and wrong_cov.count_exact
        assert wrong_cov.authorized_count == 0 and wrong_cov.known_total == 0
        assert _routine_def_items(wrong_snap) == []
    finally:
        ctx.reset_context(tok_wrong)

    # Other user in own chat home: zero cross-owner leak
    other_tok = ctx.set_context(
        workspace_name=other["workspace"],
        user_id=other["user_id"],
        role="member",
        channel="desk",
    )
    try:
        from core.services import chat_sessions

        other_chat = chat_sessions.create_chat_session(kind="chat")["id"]
        ot2 = ctx.set_session_id(other_chat)
        try:
            other_snap = collect_scoped_inbox(other["user_id"])
            ocov = other_snap.coverage["gentagende"]
            assert ocov.status == "complete" and ocov.authorized_count == 0
            assert _routine_def_items(other_snap) == []
        finally:
            ctx.reset_context(ot2)
    finally:
        ctx.reset_context(other_tok)


def test_dedicated_home_routine_only_visible_in_dedicated_home(routine_inbox_world):
    owner, _, chat_a, _, _, ctx, service, make_cmd, _ = routine_inbox_world
    from core.services.inbox_view_scope import collect_scoped_inbox

    tok = ctx.set_session_id(chat_a)
    try:
        booked = service.create_and_activate(
            make_cmd(home_choice="NEW_DEDICATED_SESSION", origin_session_id=chat_a)
        )
        ded_sid = booked.delivery_policy["booking"]["scope"]["session_id"]
        assert ded_sid != chat_a

        origin_snap = collect_scoped_inbox(owner["user_id"])
        assert _routine_def_items(origin_snap) == []
        assert origin_snap.coverage["gentagende"].status == "complete"
    finally:
        ctx.reset_context(tok)

    ded_tok = ctx.set_session_id(ded_sid)
    try:
        ded_snap = collect_scoped_inbox(owner["user_id"])
        defs = _routine_def_items(ded_snap)
        assert len(defs) == 1 and defs[0]["source_id"] == booked.id
    finally:
        ctx.reset_context(ded_tok)


def test_definition_occurrence_cannot_wake_and_tracks_exact_version(
    routine_inbox_world,
):
    owner, _, chat_a, _, _, ctx, service, make_cmd, _ = routine_inbox_world
    from core.services import inbox_binding, routine_inbox_adapter

    tok = ctx.set_session_id(chat_a)
    try:
        booked = service.create_and_activate(make_cmd(wake_allowed=True))
        read_dec = inbox_binding.evaluate_authority(
            "routine", booked.id, "definition:1", action="read",
        )
        assert read_dec.allowed and read_dec.authority is not None
        assert read_dec.authority.wake_allowed is False
        assert read_dec.authority.scope.session_id == chat_a

        wake_dec = inbox_binding.evaluate_authority(
            "routine", booked.id, "definition:1", action="wake",
        )
        assert not wake_dec.allowed and wake_dec.reason == "notify_only"

        gate_ok, gate_reason = routine_inbox_adapter.wake_gate(read_dec.authority)
        assert not gate_ok and gate_reason == "definition_not_wakeable"

        fake_post = {
            "bruger_id": owner["user_id"],
            "session_id": chat_a,
            "binding": inbox_binding.authority_dict(read_dec.authority),
            "claim_token": "tok-1",
            "claim_epoch": 1,
            "binding_version": 1,
            "admitted_run_id": "run-fake",
        }
        assert routine_inbox_adapter.prepare_execution(fake_post) is None
        assert routine_inbox_adapter.source_event(fake_post, "accepted") is False

        # Updating routine advances version -> stale definition:1 rejected
        updated = service.update(
            booked.id,
            expected_version=1,
            patch={"trigger_config": {"seconds": 1200, "timezone": "Europe/Copenhagen"}},
        )
        assert updated.version == 2
        stale = inbox_binding.evaluate_authority(
            "routine", booked.id, "definition:1", action="read",
        )
        assert not stale.allowed
        live = inbox_binding.evaluate_authority(
            "routine", booked.id, "definition:2", action="read",
        )
        assert live.allowed and live.authority is not None
        assert live.authority.revision == read_dec.authority.revision + 1
    finally:
        ctx.reset_context(tok)


def test_active_paused_stopped_truthful_and_inactive_deleted_excluded(
    routine_inbox_world,
):
    owner, _, chat_a, _, _, ctx, service, make_cmd, _ = routine_inbox_world
    from core.runtime.db_core import connect
    from core.services import inbox_binding
    from core.services.inbox_routines_view import read_scoped_routines
    from core.services.inbox_view_scope import collect_scoped_inbox

    tok = ctx.set_session_id(chat_a)
    try:
        r_active = service.create_and_activate(make_cmd(name="Active R"))
        r_paused = service.create_and_activate(make_cmd(name="Paused R"))
        r_stopped = service.create_and_activate(make_cmd(name="Stopped R"))
        r_deleted = service.create_and_activate(make_cmd(name="Deleted R"))
        service.pause(r_paused.id)
        service.stop(r_stopped.id)
        with connect() as conn:
            conn.execute(
                "UPDATE routines SET status='deleted' WHERE routine_id=?",
                (r_deleted.id,),
            )

        scope = inbox_binding.current_inbox_scope()
        assert scope is not None
        res = read_scoped_routines(scope)
        assert res.coverage is not None and res.coverage.status == "complete"
        by_id = {row["routine_id"]: row for row, _ in res.authorized}
        assert set(by_id) == {r_active.id, r_paused.id, r_stopped.id}
        assert by_id[r_active.id]["status"] == "active"
        assert by_id[r_paused.id]["status"] == "paused"
        assert by_id[r_stopped.id]["status"] == "stopped"
        assert by_id[r_active.id]["next_occurrence"] == "unknown"
        assert by_id[r_active.id]["due_at"] == ""
        assert by_id[r_active.id]["action"] == "routine_change"
        for row in by_id.values():
            assert row["kraever_handling"] is False
            assert row["bloker"] is False
            assert row["wake_allowed"] is False

        snap = collect_scoped_inbox(owner["user_id"])
        defs = _routine_def_items(snap)
        assert {d["source_id"] for d in defs} == {r_active.id, r_paused.id, r_stopped.id}
        assert all(not bool(d.get("kraever_handling")) for d in defs)
        assert not inbox_binding.evaluate_authority(
            "routine", r_deleted.id, "definition:1", action="read",
        ).allowed
    finally:
        ctx.reset_context(tok)


def test_definition_vs_projected_occurrence_separated_no_double_count(
    routine_inbox_world, monkeypatch
):
    owner, _, chat_a, _, _, ctx, service, make_cmd, original_project = routine_inbox_world
    from core.services.inbox_view_scope import collect_scoped_inbox

    monkeypatch.setattr(type(service), "_project", staticmethod(original_project))
    tok = ctx.set_session_id(chat_a)
    try:
        booked = service.create_and_activate(make_cmd(name="Projected Routine"))
        snap = collect_scoped_inbox(owner["user_id"])
        routine_items = [i for i in snap.items if i.get("source_kind") == "routine"]
        occ_ids = [i.get("occurrence_id") for i in routine_items]
        assert "definition:1" in occ_ids
        assert len(occ_ids) == len(set(occ_ids))
        assert all(i.get("source_id") == booked.id for i in routine_items)
        assert snap.scope is not None and snap.scope.session_id == chat_a
    finally:
        ctx.reset_context(tok)


def test_unbound_legacy_routine_parked_and_partial_without_leaking_metadata(
    routine_inbox_world,
):
    owner, _, chat_a, _, _, ctx, service, make_cmd, _ = routine_inbox_world
    from core.runtime.db_core import connect
    from core.services.inbox_view_scope import collect_scoped_inbox
    from core.services.routine_crypto import seal

    tok = ctx.set_session_id(chat_a)
    try:
        booked = service.create_and_activate(make_cmd(name="Booked Routine"))
        with connect() as conn:
            template = dict(
                conn.execute(
                    "SELECT * FROM routines WHERE routine_id=?", (booked.id,)
                ).fetchone()
            )
            legacy_id = f"routine_legacy_{uuid4().hex[:8]}"
            template["routine_id"] = legacy_id
            template["booking_key"] = ""
            template["name_enc"] = seal(owner["user_id"], b"SECRET_UNBOUND_LEGACY")
            template["delivery_policy_enc"] = seal(owner["user_id"], b"{}")
            cols = list(template.keys())
            placeholders = ",".join("?" for _ in cols)
            conn.execute(
                f"INSERT INTO routines ({','.join(cols)}) VALUES ({placeholders})",
                [template[c] for c in cols],
            )

        snap = collect_scoped_inbox(owner["user_id"])
        cov = snap.coverage["gentagende"]
        assert cov.status == "partial" and not cov.complete and not cov.count_exact
        assert cov.has_unresolved is True
        assert cov.authorized_count == 1 and cov.known_total is None
        defs = _routine_def_items(snap)
        assert len(defs) == 1 and defs[0]["source_id"] == booked.id
        serialized = json.dumps([dict(i) for i in snap.items], ensure_ascii=False)
        assert "SECRET_UNBOUND_LEGACY" not in serialized
        assert legacy_id not in serialized
    finally:
        ctx.reset_context(tok)


def test_revoked_role_and_deleted_user_denied_without_leak(routine_inbox_world):
    owner, _, chat_a, _, _, ctx, service, make_cmd, _ = routine_inbox_world
    from core.runtime.db_core import connect
    from core.services import inbox_binding
    from core.services.inbox_routines_view import read_scoped_routines
    from core.services.inbox_view_scope import collect_scoped_inbox

    tok = ctx.set_session_id(chat_a)
    try:
        booked = service.create_and_activate(make_cmd(name="Role Guarded"))
        scope = inbox_binding.current_inbox_scope()
        assert scope is not None

        # Role downgrade (owner -> member) breaks booked_role match
        with connect() as conn:
            conn.execute(
                "UPDATE users SET role='member' WHERE user_id=?", (owner["user_id"],)
            )
        res_member = read_scoped_routines(scope)
        assert res_member.authorized == []
        assert not inbox_binding.evaluate_authority(
            "routine", booked.id, "definition:1", action="read",
        ).allowed

        # Revoked role (guest) denied before reading/decrypting routines
        with connect() as conn:
            conn.execute(
                "UPDATE users SET role='guest' WHERE user_id=?", (owner["user_id"],)
            )
        res_guest = read_scoped_routines(scope)
        assert res_guest.authorized == []
        assert res_guest.coverage is not None and res_guest.coverage.authorized_count == 0

        # Deleted user -> scope invalid -> unknown, zero items
        with connect() as conn:
            conn.execute(
                "UPDATE users SET role='owner', deleted_at='2026-12-20T00:00:00+00:00' "
                "WHERE user_id=?",
                (owner["user_id"],),
            )
        snap_deleted = collect_scoped_inbox(owner["user_id"])
        assert snap_deleted.status == "unknown" and snap_deleted.items == ()
        res_deleted = read_scoped_routines(scope)
        assert res_deleted.coverage is not None and res_deleted.coverage.status == "unknown"
    finally:
        ctx.reset_context(tok)


def test_real_deleted_headless_key_returns_unknown_without_creating_key_or_ddl(
    routine_inbox_world, monkeypatch,
):
    owner, _, chat_a, _, _, ctx, service, make_cmd, _ = routine_inbox_world
    from core.runtime import db_routines
    from core.runtime.config import SETTINGS_FILE
    from core.runtime.db_core import connect
    from core.services import inbox_binding, keyring_store
    from core.services.inbox_query import query_inbox
    from core.services.inbox_routines_view import read_scoped_routines
    from core.services.inbox_view_scope import collect_scoped_inbox
    from core.services.routine_crypto import RoutineKeyUnavailableError

    tok = ctx.set_session_id(chat_a)
    try:
        booked = service.create_and_activate(make_cmd(name="Real Key Guarded"))
        dek_key = f"user_dek:{owner['user_id']}"
        with connect() as conn:
            existing = conn.execute(
                "SELECT value_json FROM runtime_state_kv WHERE key=?", (dek_key,),
            ).fetchone()
            assert existing is not None and json.loads(existing[0])
            # Delete the actual persisted DEK row.
            conn.execute("DELETE FROM runtime_state_kv WHERE key=?", (dek_key,))
            kv_before = conn.execute(
                "SELECT key, value_json FROM runtime_state_kv ORDER BY key"
            ).fetchall()
            tables_before = sorted(
                r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            )
        settings_before = SETTINGS_FILE.read_bytes() if SETTINGS_FILE.is_file() else None

        scope = inbox_binding.current_inbox_scope()
        assert scope is not None
        res = read_scoped_routines(scope)
        assert res.authorized == []
        assert res.coverage is not None
        assert res.coverage.status == "unknown" and res.coverage.known_total is None
        assert not res.coverage.complete and not res.coverage.count_exact
        assert res.coverage.reason == "encryption_key_unavailable"

        snap = collect_scoped_inbox(owner["user_id"])
        assert snap.coverage["gentagende"].status == "unknown"
        assert snap.coverage["gentagende"].known_total is None
        assert "gentagende" in snap.missing_sources

        q_over = query_inbox(owner["user_id"], {"view": "overview", "kind": "routine"})
        assert q_over["source_coverage"]["gentagende"]["status"] == "unknown"
        assert "gentagende" in q_over["missing_sources"]
        assert q_over["complete"] is False and q_over["count_exact"] is False

        # Resolvers (definition + notify + run) must reject without creating a key.
        dec_def = inbox_binding.evaluate_authority(
            "routine", booked.id, "definition:1", action="read",
        )
        assert not dec_def.allowed and dec_def.reason == "authority_unavailable"
        dec_notify = inbox_binding.evaluate_authority(
            "routine", booked.id, f"{booked.id}:created", action="read",
        )
        assert not dec_notify.allowed and dec_notify.reason == "authority_unavailable"
        with pytest.raises(RoutineKeyUnavailableError):
            db_routines.read_routine_readonly(booked.id, decrypt_for=owner["user_id"])
        with pytest.raises(RoutineKeyUnavailableError):
            db_routines.read_routine_and_run_readonly(
                booked.id, "run_missing", decrypt_for=owner["user_id"],
            )

        with connect() as conn:
            kv_after = conn.execute(
                "SELECT key, value_json FROM runtime_state_kv ORDER BY key"
            ).fetchall()
            tables_after = sorted(
                r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            )
        settings_after = SETTINGS_FILE.read_bytes() if SETTINGS_FILE.is_file() else None
        assert kv_after == kv_before
        assert tables_after == tables_before
        assert settings_after == settings_before

        # Missing KEK file must also return typed unknown and never recreate runtime.json.
        if SETTINGS_FILE.is_file():
            SETTINGS_FILE.unlink()
        monkeypatch.delenv("JARVISX_ENCRYPTION_KEK", raising=False)
        # Restore the original wrapped DEK so this reaches the missing-KEK path,
        # independently of the already-proven missing-DEK path above.
        with connect() as conn:
            conn.execute("INSERT OR REPLACE INTO runtime_state_kv(key,value_json,updated_at) VALUES (?,?,?)",
                         (dek_key, existing[0], "fixture"))
        res_no_kek = read_scoped_routines(scope)
        assert res_no_kek.coverage is not None and res_no_kek.coverage.status == "unknown"
        assert not SETTINGS_FILE.exists()
    finally:
        ctx.reset_context(tok)


def test_native_keyring_readonly_missing_key_never_calls_set_password(
    routine_inbox_world, monkeypatch
):
    owner, _, chat_a, _, _, ctx, service, make_cmd, _ = routine_inbox_world
    from core.services import inbox_binding, keyring_store
    from core.services.inbox_routines_view import read_scoped_routines

    tok = ctx.set_session_id(chat_a)
    try:
        booked = service.create_and_activate(make_cmd(name="Native Keyring Routine"))

        class _ReadOnlyMissingKeyring:
            def get_password(self, _service, _user):
                return None

            def set_password(self, *_a, **_kw):
                raise AssertionError("read-only path must never call set_password")

        monkeypatch.setattr(keyring_store, "_keyring", lambda: _ReadOnlyMissingKeyring())
        scope = inbox_binding.current_inbox_scope()
        assert scope is not None
        res = read_scoped_routines(scope)
        assert res.authorized == []
        assert res.coverage is not None and res.coverage.status == "unknown"
        dec = inbox_binding.evaluate_authority(
            "routine", booked.id, "definition:1", action="read",
        )
        assert not dec.allowed and dec.reason == "authority_unavailable"
    finally:
        ctx.reset_context(tok)


def test_source_error_returns_typed_unknown(routine_inbox_world, monkeypatch):
    owner, _, chat_a, _, _, ctx, service, make_cmd, _ = routine_inbox_world
    from core.services import inbox_routines_view
    from core.services.inbox_view_scope import collect_scoped_inbox

    tok = ctx.set_session_id(chat_a)
    try:
        service.create_and_activate(make_cmd(name="Error Guarded"))

        def _db_fail(*_a, **_kw):
            raise RuntimeError("sqlite unavailable")

        monkeypatch.setattr(
            inbox_routines_view, "_read_owner_routine_rows_readonly", _db_fail,
        )
        snap_err = collect_scoped_inbox(owner["user_id"])
        cov_err = snap_err.coverage["gentagende"]
        assert cov_err.status == "unknown" and cov_err.reason == "source_error"
        assert "gentagende" in snap_err.missing_sources
    finally:
        ctx.reset_context(tok)


def test_canonical_inbox_query_overview_items_detail_for_routines(routine_inbox_world):
    owner, _, chat_a, chat_b, _, ctx, service, make_cmd, _ = routine_inbox_world
    from core.services.inbox_query import query_inbox
    from core.services.inbox_view_scope import collect_scoped_inbox

    # Book a routine in another chat home first to verify zero foreign-home leak.
    tok_b = ctx.set_session_id(chat_b)
    try:
        service.create_and_activate(
            make_cmd(name="Foreign Chat Routine", origin_session_id=chat_b)
        )
    finally:
        ctx.reset_context(tok_b)

    tok_a = ctx.set_session_id(chat_a)
    try:
        booked = service.create_and_activate(
            make_cmd(name="Home Chat Routine", origin_session_id=chat_a)
        )
        before = _db_snapshot()
        snap = collect_scoped_inbox(owner["user_id"])
        overview = query_inbox(owner["user_id"], {"view": "overview", "kind": "routine"})
        items_res = query_inbox(owner["user_id"], {"view": "items", "kind": "routine"})
        ns_id = f"routine:{booked.id}:definition:1"
        detail = query_inbox(owner["user_id"], {"view": "detail", "id": ns_id})
        after = _db_snapshot()
        assert after == before

        assert overview["status"] == "ok"
        assert overview["counts"]["matched_known"] == 1
        assert overview["counts"]["by_kind"] == {"routine": 1}
        assert overview["counts"]["matched_blockers"] == 0
        assert overview["source_coverage"]["gentagende"]["status"] == "complete"
        assert overview["source_coverage"]["gentagende"]["authorized_count"] == 1
        assert len(overview["highlights"]) == 1
        hi = overview["highlights"][0]
        assert hi["id"] == booked.id and hi["source_id"] == booked.id
        assert hi["occurrence_id"] == "definition:1" and hi["namespaced_id"] == ns_id
        assert hi["kind"] == "routine" and hi["blocker"] is False
        assert items_res["items"] == overview["highlights"]
        assert len(_routine_def_items(snap)) == 1

        assert detail["status"] == "ok"
        det = detail["item"]
        assert det["id"] == booked.id and det["source_id"] == booked.id
        assert det["occurrence_id"] == "definition:1" and det["kind"] == "routine"
        assert det["blocker"] is False
        assert det["status"] == "active"
        assert det["home"]["session_id"] == chat_a
        assert det["action"] == "routine_change"
        assert det["next_occurrence"] == "unknown"
        assert "næste: ukendt" in det["title"]
        assert f"chat:{chat_a}" in det["title"]
    finally:
        ctx.reset_context(tok_a)


def test_reads_perform_no_ddl_no_visibility_and_no_ack_writes(
    routine_inbox_world, monkeypatch
):
    owner, _, chat_a, _, _, ctx, service, make_cmd, original_project = routine_inbox_world
    from core.runtime.db_core import connect
    from core.services import inbox_binding
    from core.services.inbox_routines_view import read_scoped_routines
    from core.services.inbox_view_scope import byg_scoped_indbakke, collect_scoped_inbox

    tok = ctx.set_session_id(chat_a)
    try:
        # Before any routine is booked, read-only scan must NOT create routines table
        scope = inbox_binding.current_inbox_scope()
        assert scope is not None
        with connect() as conn:
            assert (
                conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE name='routines'"
                ).fetchone()
                is None
            )
        empty_res = read_scoped_routines(scope)
        assert empty_res.coverage is not None
        assert empty_res.coverage.status == "complete"
        assert empty_res.coverage.authorized_count == 0
        with connect() as conn:
            assert (
                conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE name='routines'"
                ).fetchone()
                is None
            )

        # After real booking + projection, reading inbox writes nothing to DB
        monkeypatch.setattr(type(service), "_project", staticmethod(original_project))
        service.create_and_activate(make_cmd(name="No Write Routine"))
        before = _db_snapshot()
        snap = collect_scoped_inbox(owner["user_id"])
        view = byg_scoped_indbakke(owner["user_id"])
        assert snap.coverage["gentagende"].authorized_count == 1
        assert view["coverage"]["gentagende"]["authorized_count"] == 1
        after = _db_snapshot()
        assert after == before
    finally:
        ctx.reset_context(tok)
