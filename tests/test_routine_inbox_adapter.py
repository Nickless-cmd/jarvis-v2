"""Focused M2 tests for routine inbox adapter, dispatch, and runner isolation."""
from __future__ import annotations

from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
import pytest

from core.services import (
    inbox_binding,
    inbox_source_adapters,
    routine_dispatch,
    routine_inbox_adapter,
    routine_runner,
)
from core.services.routine_authorization import RoutineForbidden
from core.services.routine_types import AccessScope, RoutinePrincipal


class _FakeStore:
    def __init__(self, *, domain="chat", home_choice="CURRENT_SESSION", wake_allowed=True,
                 access_scope="user_private", execution_mode="session", role="owner",
                 scheduled_for="", include_booking=True):
        self.owner = "user-1"
        self.role = role
        self.routine_id = "rt-1"
        self.run_id = "run-1"
        origin_sid = "sess-origin"
        home_sid = origin_sid if home_choice == "CURRENT_SESSION" else "sess-dedicated"
        wk = "server" if domain == "code" else ""
        wr = "/srv/repo" if domain == "code" else ""
        self.scope = inbox_binding.InboxScope(self.owner, domain, home_sid, "ws-1", wk, wr)
        origin = inbox_binding.InboxScope(self.owner, domain, origin_sid, "ws-1", wk, wr)
        self.valid_scopes = {self.scope, inbox_binding.InboxScope(self.owner, "chat", "sess-latest-B", "ws-1")}
        delivery = {"channel": "desk", "classification": {"execution_mode": execution_mode}}
        if include_booking:
            delivery["booking"] = {
                "schema_version": 1, "scope": asdict(self.scope), "origin_scope": asdict(origin),
                "home_choice": home_choice, "authority_ref": f"routine-booking:{self.routine_id}",
                "revision": 1, "wake_allowed": wake_allowed, "booked_role": "owner",
                "lineage": f"authenticated-session:{origin_sid}",
            }
        snap = {
            "name": "Daily", "instruction": b"check", "capability_scope": domain,
            "workspace": {"name": "ws-1", "kind": wk, "root": wr},
            "permission_policy": {"max_tool_calls": 4, "max_seconds": 120},
            "delivery_policy": delivery,
        }
        self.routine = {
            "routine_id": self.routine_id, "owner_user_id": self.owner, "status": "active",
            "access_scope": access_scope, "version": 1, "capability_scope": domain,
            "workspace_name": "ws-1", "workspace_kind": wk, "workspace_root": wr,
            "permission_policy": dict(snap["permission_policy"]),
            "delivery_policy": {**delivery, "booking": dict(delivery["booking"]) if include_booking else None},
            "failure_policy": {"consecutive_failures": 3}, "consecutive_failures": 0,
        }
        if not include_booking:
            self.routine["delivery_policy"].pop("booking", None)
        self.run = {
            "run_id": self.run_id, "routine_id": self.routine_id, "routine_version": 1,
            "owner_user_id": self.owner, "access_scope": access_scope, "status": "queued",
            "lease_generation": 0, "lease_holder": "", "lease_expires_at": "",
            "session_id": "", "visible_run_id": "", "scheduled_for": scheduled_for,
            "definition_snapshot": snap, "execution_context": {},
        }
        self.events, self.activations, self.inbox_reg, self.projected = [], {}, {}, []
        self.fail_bind_visible = False
        self.failure_updates = []

    def install(self, mp):
        mp.setattr(inbox_binding, "canonical_owner", lambda v: str(v or "").strip())
        mp.setattr(inbox_binding, "_validate_scope", lambda s: s in self.valid_scopes)
        mp.setattr(routine_inbox_adapter, "resolve_principal",
                   lambda u: RoutinePrincipal(canonical_user_id=u, role=self.role, actor_kind="user"))
        mp.setattr("core.services.routine_identity.resolve_principal",
                   lambda u: RoutinePrincipal(canonical_user_id=u, role=self.role, actor_kind="user"))
        db = routine_inbox_adapter.db_routines
        mp.setattr(db, "get_routine", lambda rid, decrypt_for=None: self.routine if rid == self.routine_id else None)
        mp.setattr(db, "get_run", lambda rid, decrypt_for=None: self.run if rid == self.run_id else None)
        mp.setattr(db, "read_routine_readonly", lambda rid, decrypt_for=None:
                   self.routine if rid == self.routine_id else None)
        mp.setattr(db, "run_exists_for_routine_readonly", lambda rid, run_id, owner:
                   rid == self.routine_id and run_id == self.run_id and owner == self.owner)
        mp.setattr(db, "read_routine_and_run_readonly", lambda rid, run_id, decrypt_for=None:
                   (self.routine if rid == self.routine_id else None,
                    self.run if run_id == self.run_id else None))
        def _claim(rid, *, holder, lease_seconds=900, now=None):
            if rid != self.run_id or self.run["status"] != "queued":
                return None
            self.run.update(status="running", lease_holder=holder,
                            lease_generation=self.run["lease_generation"] + 1,
                            lease_expires_at=(datetime.now(UTC) + timedelta(seconds=lease_seconds)).isoformat())
            return dict(self.run)
        def _release(rid, *, holder, expected_generation):
            if self.run["lease_holder"] == holder and self.run["lease_generation"] == expected_generation:
                self.run.update(status="queued", lease_holder="", lease_expires_at="")
        def _assert(rid, *, expected_generation, holder=None):
            if (self.run["status"] != "running" or self.run["lease_generation"] != expected_generation
                    or (holder and self.run["lease_holder"] != holder)):
                raise ValueError("stale routine lease")
            return dict(self.run)
        def _bind_vrun(rid, *, visible_run_id):
            if self.fail_bind_visible:
                raise RuntimeError("db write failed")
            self.run["visible_run_id"] = visible_run_id
        def _complete(rid, *, expected_generation, result, delivery_channel, transcript=None):
            _assert(rid, expected_generation=expected_generation)
            self.run.update(status="succeeded", result=result, delivery_channel=delivery_channel)
            return dict(self.run)
        def _transition(rid, *, to_status, expected_generation=None, result=None, diagnostic_code=""):
            if expected_generation is not None and self.run["lease_generation"] != expected_generation:
                raise ValueError("stale routine lease")
            self.run.update(status=to_status, diagnostic_code=diagnostic_code)
            return dict(self.run)
        def _event(*, run_id, kind, payload, terminal=False, event_id=None, expected_generation=None):
            if expected_generation is not None and self.run["lease_generation"] != expected_generation:
                raise ValueError("stale routine lease")
            if not any(e["event_id"] == event_id for e in self.events):
                self.events.append({"run_id": run_id, "kind": kind, "payload": payload, "event_id": event_id})
            return {"event_id": event_id}
        mp.setattr(db, "claim_run", _claim)
        mp.setattr(db, "release_run_claim", _release)
        mp.setattr(db, "assert_current_run_lease", _assert)
        mp.setattr(db, "bind_session", lambda rid, *, session_id: self.run.__setitem__("session_id", session_id))
        mp.setattr(db, "bind_visible_run", _bind_vrun)
        mp.setattr(db, "complete_run_success", _complete)
        mp.setattr(db, "transition_run", _transition)
        mp.setattr(db, "append_run_event", _event)
        mp.setattr(db, "update_execution_failure_count", lambda rid, *, success: self.failure_updates.append(success) or 1)
        def _accept(run_id, *, routine_id, owner_user_id, session_id, visible_run_id, holder,
                    claim_token, claim_epoch, binding_version, expected_binding,
                    receipt_event_id, receipt_payload, validate_snapshot, validate_live, lease_seconds=900):
            if run_id != self.run_id or routine_id != self.routine_id:
                return False
            if not validate_snapshot(self.routine, self.run) or not validate_live(self.routine, self.run):
                return False
            if self.run["status"] == "running":
                return (self.run["lease_holder"] == holder and self.run["session_id"] == session_id
                        and self.run["visible_run_id"] == visible_run_id
                        and any(e["event_id"] == receipt_event_id for e in self.events)
                        and self.activations.get(run_id, {}).get("state") == "activation_claimed")
            if self.run["status"] != "queued":
                return False
            if self.fail_bind_visible:
                raise RuntimeError("db write failed")
            self.run.update(status="running", lease_holder=holder, lease_generation=self.run["lease_generation"] + 1,
                            session_id=session_id, visible_run_id=visible_run_id,
                            lease_expires_at=(datetime.now(UTC) + timedelta(seconds=lease_seconds)).isoformat())
            self.events.append({"run_id": run_id, "kind": "inbox_accepted", "payload": receipt_payload, "event_id": receipt_event_id})
            self.activations[run_id] = {"state": "activation_claimed"}
            return True
        def _settle(run_id, *, routine_id, owner_user_id, session_id, visible_run_id, holder,
                    claim_token, claim_epoch, binding_version, expected_binding, expected_grund,
                    outcome, diagnostic_code, booking_revision, receipt_event_id, delivery_id, now=None):
            if (run_id != self.run_id or self.run["lease_holder"] != holder
                    or self.run["visible_run_id"] != visible_run_id or self.run["session_id"] != session_id):
                return {"ok": False, "status": "", "auto_paused": False, "replayed": False}
            if self.run["status"] in {"succeeded", "failed", "cancelled", "skipped"}:
                ok = (self.run["status"] in {outcome, "cancelled"} and any(e["event_id"] == receipt_event_id for e in self.events))
                return {"ok": ok, "status": self.run["status"], "auto_paused": False, "replayed": True}
            if self.run["status"] != "running":
                return {"ok": False, "status": "", "auto_paused": False, "replayed": False}
            self.run.update(status=outcome, diagnostic_code=diagnostic_code)
            self.events.append({"run_id": run_id, "kind": outcome, "payload": {}, "event_id": receipt_event_id})
            self.activations.pop(run_id, None)
            if outcome == "succeeded":
                self.failure_updates.append(True)
            elif outcome == "failed":
                self.failure_updates.append(False)
            return {"ok": True, "status": outcome, "auto_paused": False, "replayed": False}
        mp.setattr(db, "accept_inbox_run", _accept)
        mp.setattr(db, "settle_inbox_run", _settle)
        mp.setattr(routine_dispatch.db_routine_activation, "record_activation", lambda rid, **kw: self.activations.__setitem__(rid, kw))
        mp.setattr(routine_dispatch.db_routine_activation, "clear_activation", lambda rid: self.activations.pop(rid, None))
        mp.setattr("core.services.routine_inbox.project_event_to_inbox", lambda ev: self.projected.append(ev))
        mp.setattr("core.services.routine_prompt.build_session_routine_prompt", lambda ctx, instruction: "prompt")
        def _reg(**kw):
            key = (kw["owner"], kw["kind"], kw["source_id"], kw["occurrence"])
            if key in self.inbox_reg:
                return {"status": "deduped", "reason": "deduped"}
            self.inbox_reg[key] = kw
            return {"status": "queued", "reason": "registered"}
        mp.setattr("core.runtime.db_inbox_admission.register_occurrence", _reg)

    def runner(self):
        repo = SimpleNamespace(next_queued_run=lambda exclude=None: None if exclude and self.run_id in exclude
                               else (SimpleNamespace(run_id=self.run_id) if self.run["status"] == "queued" else None))
        return SimpleNamespace(repository=repo, run_once=lambda rid: pytest.fail("user routine must not call run_once"))

    def post(self, *, token="tok-1", epoch=1, ver=1, vrun="vrun-1", grund="completed"):
        auth = routine_inbox_adapter.resolve_authority(self.routine_id, self.run_id)
        return {"binding": inbox_binding.authority_dict(auth), "bruger_id": self.owner,
                "session_id": self.scope.session_id, "claim_token": token, "claim_epoch": epoch,
                "binding_version": ver, "admitted_run_id": vrun, "afgjort_grund": grund}


@pytest.mark.parametrize("domain,choice", [
    ("chat", "CURRENT_SESSION"), ("chat", "NEW_DEDICATED_SESSION"),
    ("code", "CURRENT_SESSION"), ("code", "NEW_DEDICATED_SESSION"),
])
def test_booked_chat_code_homes_dispatch_accept_settle(monkeypatch, domain, choice):
    st = _FakeStore(domain=domain, home_choice=choice)
    st.install(monkeypatch)
    assert inbox_source_adapters.resolver("routine") is routine_inbox_adapter.resolve_authority
    out = routine_dispatch.route_next(st.runner())
    assert out.path == "session" and len(st.inbox_reg) == 1
    reg = next(iter(st.inbox_reg.values()))
    assert reg["authority"].scope == st.scope and reg["payload"]["task_id"] == st.run_id
    assert reg["payload"]["tekst"].startswith(f"routine-occurrence:{st.routine_id}:{st.run_id}:")
    assert "check" not in reg["payload"]["tekst"]
    post = st.post()
    assert routine_inbox_adapter.build_execution_prompt(post) == "prompt"
    assert inbox_source_adapters.source_event(post, "accepted") is True
    assert inbox_source_adapters.source_event({**post, "afgjort_grund": "interrupted"}, "terminal") is False
    assert st.run["status"] == "running" and st.failure_updates == []
    assert st.run["status"] == "running" and st.run["session_id"] == st.scope.session_id
    assert st.run["visible_run_id"] == "vrun-1"
    assert inbox_source_adapters.source_event(post, "terminal") is True
    assert st.run["status"] == "succeeded" and st.failure_updates == [True]


def test_latest_unrelated_session_b_ignored_and_deleted_home_parks(monkeypatch):
    st = _FakeStore(domain="chat", home_choice="CURRENT_SESSION")
    st.install(monkeypatch)
    out = routine_dispatch.route_next(st.runner())
    assert next(iter(st.inbox_reg.values()))["authority"].scope.session_id == "sess-origin"
    assert out.path == "session"
    st.inbox_reg.clear()
    st.valid_scopes.remove(st.scope)  # home deleted while sess-latest-B remains valid
    parked = routine_dispatch.route_next(st.runner())
    assert parked.path == "pending" and parked.reason == "invalid_scope" and not st.inbox_reg


def test_notify_only_and_future_read(monkeypatch):
    future = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    st = _FakeStore(wake_allowed=False, scheduled_for=future)
    st.install(monkeypatch)
    assert inbox_binding.evaluate_authority("routine", st.routine_id, st.run_id, action="read").allowed
    assert inbox_binding.evaluate_authority("routine", st.routine_id, st.run_id, action="wake").reason == "not_due"
    st.run["scheduled_for"] = ""
    assert inbox_binding.evaluate_authority("routine", st.routine_id, st.run_id, action="wake").reason == "notify_only"
    assert routine_dispatch.route_next(st.runner()).path == "notify_only"
    assert inbox_source_adapters.source_event(st.post(), "accepted") is False
    assert st.run["status"] == "queued"


def test_stale_edit_cancel_role_and_workspace_reject(monkeypatch):
    for mutate in [
        lambda s: s.routine["delivery_policy"]["booking"].__setitem__("revision", 2),
        lambda s: s.routine.__setitem__("version", 2),
        lambda s: s.run.__setitem__("status", "cancelled"),
        lambda s: setattr(s, "role", "member"),
        lambda s: s.valid_scopes.clear(),
    ]:
        st = _FakeStore(domain="code", home_choice="NEW_DEDICATED_SESSION")
        st.install(monkeypatch)
        post = st.post()
        mutate(st)
        assert inbox_source_adapters.source_event(post, "accepted") is False
        assert st.run["status"] in {"queued", "cancelled"}


def test_restart_same_occurrence_replay_and_db_failure(monkeypatch):
    st = _FakeStore()
    st.install(monkeypatch)
    assert routine_dispatch.route_next(st.runner()).path == "session"
    assert routine_dispatch.route_next(st.runner()).reason == "awaiting_inbox_admission"
    assert len(st.inbox_reg) == 1
    post = st.post()
    st.fail_bind_visible = True
    with pytest.raises(RuntimeError):
        inbox_source_adapters.source_event(post, "accepted")
    assert st.run["status"] == "queued"  # claim released, pending marker preserved
    st.fail_bind_visible = False
    assert inbox_source_adapters.source_event(post, "accepted") is True
    assert inbox_source_adapters.source_event(post, "accepted") is True  # idempotent replay
    assert inbox_source_adapters.source_event(post, "terminal") is True
    assert inbox_source_adapters.source_event(post, "terminal") is True  # idempotent replay


def test_lease_receipt_mismatch_rejected(monkeypatch):
    st = _FakeStore()
    st.install(monkeypatch)
    post = st.post()
    assert inbox_source_adapters.source_event(post, "accepted") is True
    for bad in [{**post, "claim_token": "tok-2"}, {**post, "claim_epoch": 2},
                {**post, "binding_version": 2}, {**post, "admitted_run_id": "vrun-2"}]:
        assert inbox_source_adapters.source_event(bad, "accepted") is False
        assert inbox_source_adapters.source_event(bad, "terminal") is False
    assert st.run["status"] == "running"


def test_only_authorized_background_dispatch_can_run_user_routine(monkeypatch):
    for mode in ("background", "adaptive"):
        st = _FakeStore(execution_mode=mode, include_booking=False)
        st.install(monkeypatch)
        runner = st.runner()
        if mode == "background":
            called = []
            runner.run_once = lambda rid, *, allow_user_private: called.append((rid, allow_user_private)) or "ran"
            assert routine_dispatch.route_next(runner) == "ran"
            assert called == [(st.run_id, True)]
        else:
            assert routine_dispatch.route_next(runner).path == "pending"
        assert not st.inbox_reg
        with pytest.raises(RoutineForbidden):
            routine_runner.RoutineRunner().run_once(st.run_id)


def test_system_owner_preserved(monkeypatch):
    sys_st = _FakeStore(access_scope=AccessScope.SYSTEM_OWNER.value, execution_mode="background", include_booking=False)
    sys_st.install(monkeypatch)
    called = []
    repo = sys_st.runner().repository
    runner = SimpleNamespace(repository=repo, run_once=lambda rid: called.append(rid) or "ran")
    assert routine_dispatch.route_next(runner) == "ran" and called == [sys_st.run_id]
