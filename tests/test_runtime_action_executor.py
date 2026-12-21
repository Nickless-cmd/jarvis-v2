"""Tests for runtime_action_executor — leverings-kontrakten.

23/9-2026: `delivery_succeeded` afløste `delivery.get("status") == "ok"` i
denne fil. `send_session_notification` har tre udfald (ok / queued / fejl),
og "queued" er en succes: sessionen var aktiv, så beskeden ligger i
session_inbox og leveres efter turen. Uden denne skelnen meldte de to
funktioner her "blocked" om en levering der gik igennem.
"""
from __future__ import annotations


def _stub_delivery(monkeypatch, result: dict):
    monkeypatch.setattr(
        "core.services.runtime_action_executor.send_session_notification",
        lambda content, source="runtime-proposal": dict(result),
    )


# ── execute_propose_next_user_step ────────────────────────────────────────


def test_propose_next_user_step_queued_er_succes(monkeypatch):
    _stub_delivery(monkeypatch, {"status": "queued", "session_id": "chat-1"})

    from core.services.runtime_action_executor import execute_propose_next_user_step
    result = execute_propose_next_user_step({"current_mode": "respond"})

    assert result.status == "proposed"
    assert result.error == ""
    assert "visible-proposal" in result.side_effects


def test_propose_next_user_step_blocked_forbliver_blocked(monkeypatch):
    _stub_delivery(monkeypatch, {"status": "blocked", "error": "no active session"})

    from core.services.runtime_action_executor import execute_propose_next_user_step
    result = execute_propose_next_user_step({"current_mode": "respond"})

    assert result.status == "blocked"
    assert "no active session" in result.error


# ── execute_promote_initiative_to_visible_lane ────────────────────────────


def test_promote_initiative_queued_er_succes(monkeypatch):
    _stub_delivery(monkeypatch, {"status": "queued", "session_id": "chat-1"})
    marked: list[str] = []
    monkeypatch.setattr(
        "core.services.runtime_action_executor.mark_acted",
        lambda initiative_id, **kw: marked.append(initiative_id),
    )

    from core.services.runtime_action_executor import (
        execute_promote_initiative_to_visible_lane,
    )
    result = execute_promote_initiative_to_visible_lane(
        {"initiative_id": "init-1", "focus": "Følg op på X"}
    )

    assert result.status == "proposed"
    assert marked == ["init-1"]


def test_promote_initiative_blocked_markerer_ikke_som_acted(monkeypatch):
    _stub_delivery(monkeypatch, {"status": "blocked", "error": "no active session"})
    marked: list[str] = []
    attempted: list[str] = []
    monkeypatch.setattr(
        "core.services.runtime_action_executor.mark_acted",
        lambda initiative_id, **kw: marked.append(initiative_id),
    )
    monkeypatch.setattr(
        "core.services.runtime_action_executor.mark_attempted",
        lambda initiative_id, **kw: attempted.append(initiative_id),
    )

    from core.services.runtime_action_executor import (
        execute_promote_initiative_to_visible_lane,
    )
    result = execute_promote_initiative_to_visible_lane(
        {"initiative_id": "init-1", "focus": "Følg op på X"}
    )

    assert result.status == "blocked"
    assert marked == []
    assert attempted == ["init-1"]


# ── emotional-gaten skriver til veto_events (side-3e59d5dbe2) ─────────────


def _stub_snapshot():
    from types import SimpleNamespace
    return SimpleNamespace(
        frustration=0.0, confidence=0.5, fatigue=0.95,
        primary_mood="neutral", intensity=0.0,
    )


def _stub_gate(monkeypatch, gated_action: str, reason: str):
    from core.services import runtime_action_executor as ex
    monkeypatch.setattr(ex, "read_emotional_snapshot", _stub_snapshot)
    monkeypatch.setattr(
        ex, "apply_emotional_controls",
        lambda *, kernel_action, snapshot, risk=None: (gated_action, reason),
    )


def test_runtime_executor_passes_existing_risk_to_emotional_controls(monkeypatch):
    from core.services import runtime_action_executor as ex

    received: dict[str, str | None] = {}
    monkeypatch.setattr(ex, "read_emotional_snapshot", _stub_snapshot)
    monkeypatch.setattr(
        ex,
        "apply_emotional_controls",
        lambda *, kernel_action, snapshot, risk=None: (
            received.update(risk=risk) or ("escalate_user", "test_gate")
        ),
    )
    monkeypatch.setattr(ex, "_gate_overstyret", lambda action, feeling: False)
    monkeypatch.setattr(ex, "_log_gate_block", lambda **kwargs: None)

    result = ex.execute_runtime_action(action_id="inspect_repo_context", payload={})

    assert result.status == "blocked"
    assert received == {"risk": "high"}


def test_en_emotional_blokering_skriver_til_veto_events(monkeypatch):
    """Uden en række i veto_events findes intet event_id at armere imod."""
    _stub_gate(monkeypatch, "escalate_user", "frustration_threshold_exceeded")
    skrevet: dict = {}
    monkeypatch.setattr(
        "core.services.veto_gate.log_veto_event",
        lambda **kw: skrevet.update(kw) or "veto-test",
    )
    monkeypatch.setattr(
        "core.services.gate_override.consume_override", lambda t, f: None,
    )

    from core.services.runtime_action_executor import execute_runtime_action
    r = execute_runtime_action(action_id="bounded_self_check", payload={})

    assert r.status == "blocked"
    assert skrevet["tool_name"] == "bounded_self_check"
    assert skrevet["feeling"] == "frustration"
    assert skrevet["veto_result"] == "blocked"


def test_en_armeret_overstyring_slipper_emotional_gaten_igennem(monkeypatch):
    _stub_gate(monkeypatch, "escalate_user", "frustration_threshold_exceeded")
    logget: list = []
    monkeypatch.setattr(
        "core.services.veto_gate.log_veto_event", lambda **kw: logget.append(kw),
    )
    monkeypatch.setattr(
        "core.services.gate_override.consume_override",
        lambda t, f: "set efter" if (t, f) == ("bounded_self_check", "frustration") else None,
    )

    from core.services.runtime_action_executor import execute_runtime_action
    r = execute_runtime_action(action_id="bounded_self_check", payload={})

    assert r.status == "executed"
    assert logget == []  # en overstyring logger ingen ny blokering


def test_uden_armering_blokeres_den_stadig(monkeypatch):
    _stub_gate(monkeypatch, "escalate_user", "frustration_threshold_exceeded")
    monkeypatch.setattr(
        "core.services.gate_override.consume_override", lambda t, f: None,
    )

    from core.services.runtime_action_executor import execute_runtime_action
    r = execute_runtime_action(action_id="bounded_self_check", payload={})

    assert r.status == "blocked"
    assert "emotional-gate-blocked" in r.side_effects
    assert r.details["gate"] == "emotional_controls"


# ── registry-politik-gaten før dispatch (side-f9d0d424cd) ─────────────────


def test_registry_gate_blokerer_naar_visible_active_i_runtime_state(
    isolated_runtime,
    monkeypatch,
):
    """En handling med allowed_when_visible_active=False må ikke dispatche når
    synlig lane er aktiv i runtime_state, og skal skrive til veto_events."""
    from core.services import runtime_action_executor as ex
    from core.services.autonomous_lease import acquire_visible
    from core.services.veto_gate import veto_event_stats

    acquire_visible()
    dispatched: list[dict] = []
    monkeypatch.setattr(
        ex,
        "execute_write_internal_work_note",
        lambda payload: dispatched.append(dict(payload)) or ex.RuntimeExecutionResult(
            status="executed",
            action_id="write_internal_work_note",
            summary="should-not-run",
            details={},
            side_effects=[],
        ),
    )

    result = ex.execute_runtime_action(
        action_id="write_internal_work_note",
        payload={"current_mode": "watch"},
    )

    assert result.status == "blocked"
    assert result.error == "blocked_when_visible_active"
    assert result.details["gate"] == "registry_policy"
    assert result.details["policy_field"] == "allowed_when_visible_active"
    assert "registry-policy-gate-blocked" in result.side_effects
    assert dispatched == []

    veto_rows = veto_event_stats(tool_name="write_internal_work_note", limit=5)
    assert len(veto_rows) >= 1
    assert veto_rows[0]["veto_result"] == "blocked"
    assert veto_rows[0]["feeling"] == "registry_policy"


def test_registry_gate_blokerer_naar_active_visible_run_er_sat(
    isolated_runtime,
    monkeypatch,
):
    """Active visible run i runtime_state blokerer også allowed_when_visible_active=False."""
    from core.services import runtime_action_executor as ex
    from core.services.visible_runs_sections.run_control_state import (
        _set_active_visible_run,
    )

    _set_active_visible_run({"active": True, "run_id": "vis-run-123"})
    dispatched: list[dict] = []
    monkeypatch.setattr(
        ex,
        "execute_refresh_memory_context",
        lambda payload: dispatched.append(dict(payload)),
    )

    result = ex.execute_runtime_action(action_id="refresh_memory_context", payload={})

    assert result.status == "blocked"
    assert result.error == "blocked_when_visible_active"
    assert result.details["policy_field"] == "allowed_when_visible_active"
    assert dispatched == []


def test_registry_gate_blokerer_allowed_when_idle_false_og_tillader_naar_visible_active(
    isolated_runtime,
    monkeypatch,
):
    """propose_next_user_step har allowed_when_idle=False: blokeres i idle, tillades når visible_active."""
    from core.services import runtime_action_executor as ex
    from core.services.autonomous_lease import acquire_visible
    from core.services.veto_gate import veto_event_stats

    _stub_delivery(monkeypatch, {"status": "ok", "session_id": "chat-1"})
    dispatched: list[dict] = []
    real_handler = ex.execute_propose_next_user_step

    def _spy(payload):
        dispatched.append(dict(payload))
        return real_handler(payload)

    monkeypatch.setattr(ex, "execute_propose_next_user_step", _spy)

    # Idle (ingen aktiv visible lease eller visible run) → blokeret før dispatch
    blocked = ex.execute_runtime_action(
        action_id="propose_next_user_step",
        payload={"current_mode": "respond"},
    )
    assert blocked.status == "blocked"
    assert blocked.error == "blocked_when_idle"
    assert blocked.details["policy_field"] == "allowed_when_idle"
    assert dispatched == []

    veto_rows = veto_event_stats(tool_name="propose_next_user_step", limit=5)
    assert len(veto_rows) >= 1
    assert veto_rows[0]["veto_result"] == "blocked"

    # Når synlig lane bliver aktiv → tilladt og dispatcher
    acquire_visible()
    allowed = ex.execute_runtime_action(
        action_id="propose_next_user_step",
        payload={"current_mode": "respond"},
    )
    assert allowed.status == "proposed"
    assert len(dispatched) == 1


def test_registry_gate_haandhaever_max_per_hour_mod_outcomes(
    isolated_runtime,
    monkeypatch,
):
    """max_per_hour tæller udførte outcomes inden for 60 min (ikke blocked/gamle) og blokerer ved loftet."""
    from datetime import UTC, datetime, timedelta

    from core.runtime.db_runtime_signals import record_runtime_action_outcome
    from core.services import runtime_action_executor as ex
    from core.services.veto_gate import veto_event_stats

    now = datetime.now(UTC)
    old_ts = (now - timedelta(minutes=75)).isoformat()
    recent_ts = (now - timedelta(minutes=10)).isoformat()

    # review_recent_conversations har max_per_hour=3.
    # 1 gammel (75m) + 2 blocked (10m) + 2 executed (10m) => tæller er 2 (< 3) → tilladt.
    for status, ts in [
        ("executed", old_ts),
        ("blocked", recent_ts),
        ("blocked", recent_ts),
        ("executed", recent_ts),
        ("executed", recent_ts),
    ]:
        record_runtime_action_outcome(
            action_id="review_recent_conversations",
            decision_mode="execute",
            decision_reason="seed",
            decision_score=0.5,
            payload_json={},
            result_status=status,
            result_summary="seed",
            result_json={},
            recorded_at=ts,
        )

    first = ex.execute_runtime_action(
        action_id="review_recent_conversations",
        payload={},
    )
    assert first.status == "executed"

    # Registrér den 3. udførelse inden for 60 min → nu rammer næste kald max_per_hour=3.
    record_runtime_action_outcome(
        action_id="review_recent_conversations",
        decision_mode="execute",
        decision_reason="seed",
        decision_score=0.5,
        payload_json={},
        result_status="executed",
        result_summary="seed",
        result_json={},
        recorded_at=now.isoformat(),
    )

    dispatched: list[dict] = []
    monkeypatch.setattr(
        ex,
        "execute_review_recent_conversations",
        lambda payload: dispatched.append(dict(payload)),
    )

    blocked = ex.execute_runtime_action(
        action_id="review_recent_conversations",
        payload={},
    )

    assert blocked.status == "blocked"
    assert blocked.error == "max_per_hour_exceeded"
    assert blocked.details["policy_field"] == "max_per_hour"
    assert blocked.details["registry_policy_gate"]["recent_count_60m"] == 3
    assert blocked.details["registry_policy_gate"]["max_per_hour"] == 3
    assert dispatched == []

    veto_rows = veto_event_stats(tool_name="review_recent_conversations", limit=5)
    assert len(veto_rows) >= 1
    assert veto_rows[0]["veto_result"] == "blocked"


def test_registry_gate_blokerer_manglende_requires_capability(
    isolated_runtime,
    monkeypatch,
):
    """inspect_repo_context kræver tool:run-non-destructive-command; mangler den, blokeres før dispatch."""
    from core.services import runtime_action_executor as ex

    monkeypatch.setattr(
        ex,
        "load_workspace_capabilities",
        lambda name="default": {"callable_capability_ids": []},
    )
    dispatched: list[dict] = []
    monkeypatch.setattr(
        ex,
        "execute_inspect_repo_context",
        lambda payload: dispatched.append(dict(payload)),
    )

    result = ex.execute_runtime_action(
        action_id="inspect_repo_context",
        payload={"focus": "git status"},
    )

    assert result.status == "blocked"
    assert result.error == "missing_required_capability"
    assert result.details["policy_field"] == "requires_capability"
    assert dispatched == []


def test_registry_gate_soem_giver_outcome_blocked_og_veto_event_uden_dispatch(
    isolated_runtime,
):
    """Usmocket søm-test gennem heartbeat_runtime._execute_executive_decision + outcome tracking:
    en blokeret handling giver både outcome med status='blocked' og en veto_events-post, uden sideeffekt."""
    from core.runtime.db import recent_visible_work_notes
    from core.services.autonomous_lease import acquire_visible
    from core.services.heartbeat_runtime import _execute_executive_decision
    from core.services.runtime_action_outcome_tracking import (
        recent_runtime_action_outcomes,
        record_runtime_action_outcome,
    )
    from core.services.veto_gate import veto_event_stats

    acquire_visible()
    decision = {
        "mode": "execute",
        "action_id": "write_internal_work_note",
        "reason": "quiet internal pressure",
        "score": 0.35,
        "payload": {"current_mode": "watch", "reason": "should be gated"},
    }
    exec_result = _execute_executive_decision(decision)
    stored = record_runtime_action_outcome(
        action_id=decision["action_id"],
        mode=decision["mode"],
        reason=decision["reason"],
        score=decision["score"],
        payload=decision["payload"],
        result=exec_result,
    )

    assert exec_result["status"] == "blocked"
    assert stored["result_status"] == "blocked"

    outcomes = recent_runtime_action_outcomes(limit=5)
    assert outcomes[0]["action_id"] == "write_internal_work_note"
    assert outcomes[0]["result_status"] == "blocked"

    veto_rows = veto_event_stats(tool_name="write_internal_work_note", limit=5)
    assert len(veto_rows) >= 1
    assert veto_rows[0]["veto_result"] == "blocked"

    # Handleren kørte ikke → ingen work note persisteret
    assert recent_visible_work_notes(limit=5) == []
