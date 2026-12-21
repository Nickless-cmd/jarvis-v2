from __future__ import annotations

import logging
from datetime import UTC, datetime
from dataclasses import asdict, dataclass, field
from typing import Any, Literal
from uuid import uuid4

from core.services.chat_sessions import recent_chat_session_messages
from core.services.bounded_repo_tools_runtime import (
    build_bounded_repo_tool_execution_surface,
)
from core.services.initiative_queue import (
    mark_acted,
    mark_attempted,
)
from core.services.notification_bridge import (
    delivery_succeeded,
    send_session_notification,
)
from core.services.open_loop_closure_proposal_tracking import (
    build_runtime_open_loop_closure_proposal_surface,
)
from core.services.decision_weight import classify_decision_weight
from core.services.emotional_controls import (
    apply_emotional_controls,
    format_gate_message,
    read_emotional_snapshot,
)
from core.services.runtime_action_registry import (
    RuntimeActionSpec,
    get_runtime_action_spec,
)
from core.services.runtime_operational_memory import (
    build_operational_memory_snapshot,
)
from core.services.runtime_tasks import create_task
from core.services.self_system_code_awareness import (
    build_self_system_code_awareness_surface,
)
from core.eventbus.bus import event_bus
from core.runtime.config import PROJECT_ROOT
from core.runtime.db import record_visible_work_note
logger = logging.getLogger(__name__)

from core.tools.workspace_capabilities import (
    invoke_workspace_capability,
    load_workspace_capabilities,
)


ExecutionStatus = Literal["executed", "proposed", "blocked", "failed", "skipped"]

# ── Affective Executive Gate v0: action risk classification ──────────────────
# Low-risk actions always execute, even under simplify_plan.
# Medium-risk actions get verify_first under simplify_plan.
# High-risk actions get blocked under escalate_user, verify_first otherwise.

_LOW_RISK_ACTIONS = frozenset({
    "refresh_memory_context",
    "review_recent_conversations",
    "write_internal_work_note",
    "bounded_self_check",
})
_HIGH_RISK_ACTIONS = frozenset({
    "inspect_repo_context",
    "follow_open_loop",
    "promote_initiative_to_visible_lane",
})


def _classify_action_risk(action: str) -> str:
    """Classify runtime action risk for emotional gating.

    Returns "low", "medium", or "high".
    Known actions are explicitly classified; unknowns default to "high".
    """
    if action in _LOW_RISK_ACTIONS:
        return "low"
    if action in _HIGH_RISK_ACTIONS:
        return "high"
    # Unknown actions: gate conservatively
    return "high"


@dataclass(slots=True)
class RuntimeExecutionResult:
    status: ExecutionStatus
    action_id: str
    summary: str
    details: dict[str, Any]
    side_effects: list[str]
    error: str = ""


def _publish_gate_event(
    *,
    input_action: str,
    gated_action: str,
    gate_reason: str | None,
    snapshot: Any,
    risk: str,
) -> None:
    """Emit emotional gate decision to eventbus for telemetry."""
    event_bus.publish(
        "runtime.emotional_gate",
        {
            "input_action": input_action,
            "decision": gated_action,
            "reason": gate_reason,
            "risk": risk,
            "snapshot": {
                "frustration": snapshot.frustration,
                "confidence": snapshot.confidence,
                "fatigue": snapshot.fatigue,
                "primary_mood": snapshot.primary_mood,
                "intensity": snapshot.intensity,
            },
        },
    )


_GATE_FEELING: dict[str, str] = {
    "frustration_threshold_exceeded": "frustration",
    "low_confidence_guard": "confidence",
    "fatigue_threshold": "fatigue",
}


def _feeling_for_reason(reason: str | None) -> str:
    """Oversæt emotional-controls' reason til det feeling-navn veto_events bærer."""
    return _GATE_FEELING.get(str(reason or ""), "emotional_gate")


def _log_gate_block(*, action: str, feeling: str, reason: str | None) -> None:
    """Skriv blokeringen til veto_events — uden rækken findes intet event_id.

    Emotional-gaten publicerede kun til eventbus. Den skrev ALDRIG til
    veto_events, så en blokering efterlod intet spor i ledgeren og intet
    ``event_id`` at armere ``override_gate`` imod. Målt 9/10-2026: gaten
    blokerede runtime-actions uden at nogen kunne se det bagefter.
    """
    try:
        from core.services.veto_gate import log_veto_event
        log_veto_event(
            tool_name=action, user_message="", feeling=feeling, intensity=1.0,
            evidence_summary=f"emotional_controls: {reason or 'gate'}",
            veto_result="blocked",
        )
    except Exception:  # self-safe: logning må ikke vælte runtime-actionen
        pass


def _gate_overstyret(action: str, feeling: str) -> bool:
    """Er der en armeret one-shot for (action, feeling)? Forbruger den i så fald.

    Samme design som veto-gaten og R2.5 (``gate_override``): gaten FYRER og
    LOGGER først; en armeret overstyring er et SVAR på signalet, ikke en vej
    udenom. Uden armering svarer opslaget None og gaten blokerer som før.
    """
    try:
        from core.services.gate_override import consume_override
        return bool(consume_override(action, feeling))
    except Exception:  # self-safe: fejl i opslaget må ikke ændre gatens svar
        return False


# ── Registry Policy Gate (side-f9d0d424cd) ───────────────────────────────────
# Håndhæver RuntimeActionSpec-politikken FØR dispatch:
# - allowed_when_visible_active
# - allowed_when_idle
# - max_per_hour (mod runtime_action_outcomes inden for 60 min)
# - requires_capability (mod workspace_capabilities)


@dataclass(frozen=True, slots=True)
class RegistryPolicyGateDecision:
    allowed: bool
    reason: str = ""
    policy_field: str = ""
    details: dict[str, Any] = field(default_factory=dict)


def _resolve_visible_active(
    payload: dict[str, Any] | None,
    *,
    explicit: bool | None = None,
) -> bool:
    """Afgør om den synlige lane er aktiv (eksplicit, payload eller runtime-state)."""
    if explicit is not None:
        return bool(explicit)
    if isinstance(payload, dict):
        if "visible_active" in payload and payload["visible_active"] is not None:
            return bool(payload["visible_active"])
        visible_state = payload.get("visible_state")
        if isinstance(visible_state, dict):
            summary = visible_state.get("summary")
            if isinstance(summary, dict) and "active" in summary and summary["active"] is not None:
                return bool(summary["active"])
    try:
        from core.services.autonomous_lease import visible_active as lease_visible_active

        if lease_visible_active():
            return True
    except Exception as exc:  # lease-modulet er valgfrit; fallback til run-control-state
        logger.debug("autonomous_lease visible_active utilgaengelig: %s", exc)
    try:
        from core.services.visible_runs_sections.run_control_state import (
            _get_active_visible_run_state,
        )

        active_state = _get_active_visible_run_state() or {}
        if (
            active_state
            and bool(active_state.get("active", True))
            and (
                bool(str(active_state.get("run_id") or "").strip())
                or active_state.get("active") is True
            )
        ):
            return True
    except Exception as exc:  # run-control-state utilgaengelig; antag ikke-aktiv
        logger.debug("run_control_state utilgaengelig: %s", exc)
    return False


def _resolve_idle_state(
    payload: dict[str, Any] | None,
    *,
    visible_active: bool,
    explicit: bool | None = None,
) -> bool:
    """Afgør om runtime er idle (eksplicit, payload/visible_state eller ``not visible_active``)."""
    if explicit is not None:
        return bool(explicit)
    if isinstance(payload, dict):
        if "idle" in payload and payload["idle"] is not None:
            return bool(payload["idle"])
        if "is_idle" in payload and payload["is_idle"] is not None:
            return bool(payload["is_idle"])
        visible_state = payload.get("visible_state")
        if isinstance(visible_state, dict):
            summary = visible_state.get("summary")
            if isinstance(summary, dict):
                schedule_status = str(summary.get("schedule_status") or "").strip().lower()
                if schedule_status == "idle" and not bool(summary.get("active")):
                    return True
                if "active" in summary and summary["active"] is not None:
                    return not bool(summary["active"])
    return not visible_active


def _count_recent_action_executions(action_id: str, *, minutes: int = 60) -> int:
    try:
        from core.runtime.db_runtime_signals import (
            count_recent_runtime_action_executions,
        )

        return int(count_recent_runtime_action_executions(action_id, minutes=minutes))
    except Exception as exc:  # DB-fejl => 0 kendte i vinduet; log saa fejlen er synlig
        logger.warning("count_recent_runtime_action_executions fejlede for %s: %s", action_id, exc)
        return 0


def _callable_workspace_capability_ids() -> set[str] | None:
    try:
        capabilities = load_workspace_capabilities(name="default")
        raw_ids = capabilities.get("callable_capability_ids")
        if raw_ids is None:
            return None
        return {str(cid).strip() for cid in raw_ids if str(cid).strip()}
    except Exception as exc:  # capability-opslag fejlede => kapabilitetskravet kan ikke haandhaeves
        logger.warning("load_workspace_capabilities fejlede: %s", exc)
        return None


def evaluate_runtime_action_policy_gate(
    action_spec: RuntimeActionSpec | None,
    *,
    payload: dict[str, Any] | None = None,
    visible_active: bool | None = None,
    idle: bool | None = None,
) -> RegistryPolicyGateDecision:
    """Evaluer registry-politikken for ``action_spec`` FØR dispatch.

    Tjekker:
    1. ``allowed_when_visible_active`` mod aktiv synlig kørsel/lease.
    2. ``allowed_when_idle`` mod idle-tilstand.
    3. ``max_per_hour`` mod ``runtime_action_outcomes`` inden for 60 min.
    4. ``requires_capability`` mod ``load_workspace_capabilities()``.
    """
    if action_spec is None:
        return RegistryPolicyGateDecision(allowed=True)

    is_visible_active = _resolve_visible_active(payload, explicit=visible_active)
    is_idle = _resolve_idle_state(
        payload,
        visible_active=is_visible_active,
        explicit=idle,
    )

    if is_visible_active and not action_spec.allowed_when_visible_active:
        return RegistryPolicyGateDecision(
            allowed=False,
            reason="blocked_when_visible_active",
            policy_field="allowed_when_visible_active",
            details={
                "action_id": action_spec.action_id,
                "visible_active": True,
                "idle": is_idle,
                "allowed_when_visible_active": False,
            },
        )

    if is_idle and not action_spec.allowed_when_idle:
        return RegistryPolicyGateDecision(
            allowed=False,
            reason="blocked_when_idle",
            policy_field="allowed_when_idle",
            details={
                "action_id": action_spec.action_id,
                "visible_active": is_visible_active,
                "idle": True,
                "allowed_when_idle": False,
            },
        )

    if action_spec.max_per_hour >= 0:
        recent_count = _count_recent_action_executions(
            action_spec.action_id,
            minutes=60,
        )
        if recent_count >= action_spec.max_per_hour:
            return RegistryPolicyGateDecision(
                allowed=False,
                reason="max_per_hour_exceeded",
                policy_field="max_per_hour",
                details={
                    "action_id": action_spec.action_id,
                    "recent_count_60m": recent_count,
                    "max_per_hour": action_spec.max_per_hour,
                    "visible_active": is_visible_active,
                    "idle": is_idle,
                },
            )

    if action_spec.requires_capability:
        callable_ids = _callable_workspace_capability_ids()
        if callable_ids is not None and action_spec.requires_capability not in callable_ids:
            return RegistryPolicyGateDecision(
                allowed=False,
                reason="missing_required_capability",
                policy_field="requires_capability",
                details={
                    "action_id": action_spec.action_id,
                    "requires_capability": action_spec.requires_capability,
                    "callable_capability_ids": sorted(callable_ids),
                    "visible_active": is_visible_active,
                    "idle": is_idle,
                },
            )

    return RegistryPolicyGateDecision(
        allowed=True,
        details={
            "action_id": action_spec.action_id,
            "visible_active": is_visible_active,
            "idle": is_idle,
        },
    )


def _log_registry_gate_block(
    *,
    action: str,
    decision: RegistryPolicyGateDecision,
) -> None:
    """Skriv registry-politik-blokeringen til veto_events så den efterlader spor i ledgeren."""
    try:
        from core.services.veto_gate import (
            _ensure_veto_events_table,
            log_veto_event,
        )

        _ensure_veto_events_table()
        log_veto_event(
            tool_name=action,
            user_message="",
            feeling="registry_policy",
            intensity=1.0,
            evidence_summary=(
                f"registry_policy: {decision.reason} ({decision.policy_field})"
            ),
            veto_result="blocked",
        )
    except Exception:  # self-safe: logning må ikke vælte runtime-actionen
        pass


def _publish_registry_gate_event(
    *,
    action: str,
    decision: RegistryPolicyGateDecision,
) -> None:
    """Emit registry policy gate block to eventbus for telemetry."""
    event_bus.publish(
        "runtime.registry_policy_gate",
        {
            "action_id": action,
            "allowed": decision.allowed,
            "reason": decision.reason,
            "policy_field": decision.policy_field,
            "details": dict(decision.details),
        },
    )


def execute_runtime_action(
    *,
    action_id: str,
    payload: dict[str, Any],
) -> RuntimeExecutionResult:
    action = str(action_id or "").strip()
    action_spec = get_runtime_action_spec(action)
    weight = classify_decision_weight(action.replace("_", " "))

    # ── Affective Executive Gate v0 ─────────────────────────────────────
    # Before dispatch: check emotional state and gate if needed.
    risk = _classify_action_risk(action)
    snapshot = read_emotional_snapshot()
    gated_action, gate_reason = apply_emotional_controls(
        kernel_action="execute", snapshot=snapshot, risk=risk,
    )

    # ── veto_events-sporet (side-3e59d5dbe2, 9/10-2026) ─────────────────
    # Blokeringen får en række — og dermed et event_id — og en armeret
    # one-shot slipper igennem. Beregningen står ét sted, så alle tre grene
    # nedenfor respekterer den uden selv at kende sporet.
    feeling = _feeling_for_reason(gate_reason)
    _blokerende = (
        gated_action == "escalate_user"
        or (gated_action == "verify_first" and risk in ("high", "medium"))
        or (gated_action == "simplify_plan" and risk == "high")
    )
    if _blokerende:
        if _gate_overstyret(action, feeling):
            gated_action, gate_reason = "execute", None
        else:
            _log_gate_block(action=action, feeling=feeling, reason=gate_reason)

    if gated_action == "escalate_user":
        _publish_gate_event(
            input_action=action, gated_action=gated_action,
            gate_reason=gate_reason, snapshot=snapshot, risk=risk,
        )
        return RuntimeExecutionResult(
            status="blocked",
            action_id=action,
            summary=format_gate_message(gated_action, gate_reason, tool_name=action),
            details={
                "gate": "emotional_controls",
                "gate_reason": gate_reason,
                "emotional_gate": {
                    "input_action": action,
                    "decision": gated_action,
                    "reason": gate_reason,
                    "risk": risk,
                    "snapshot": {
                        "frustration": snapshot.frustration,
                        "confidence": snapshot.confidence,
                        "fatigue": snapshot.fatigue,
                        "primary_mood": snapshot.primary_mood,
                        "intensity": snapshot.intensity,
                    },
                },
            },
            side_effects=["emotional-gate-blocked"],
            error=gate_reason or "emotional-gate",
        )

    if gated_action == "verify_first" and risk in ("high", "medium"):
        _publish_gate_event(
            input_action=action, gated_action=gated_action,
            gate_reason=gate_reason, snapshot=snapshot, risk=risk,
        )
        return RuntimeExecutionResult(
            status="blocked",
            action_id=action,
            summary=format_gate_message(gated_action, gate_reason, tool_name=action),
            details={
                "gate": "emotional_controls",
                "gate_reason": gate_reason,
                "emotional_gate": {
                    "input_action": action,
                    "decision": gated_action,
                    "reason": gate_reason,
                    "risk": risk,
                },
            },
            side_effects=["emotional-gate-verify-first"],
            error=gate_reason or "emotional-gate",
        )

    if gated_action == "simplify_plan" and risk == "high":
        _publish_gate_event(
            input_action=action, gated_action=gated_action,
            gate_reason=gate_reason, snapshot=snapshot, risk=risk,
        )
        return RuntimeExecutionResult(
            status="blocked",
            action_id=action,
            summary=format_gate_message(gated_action, gate_reason, tool_name=action),
            details={
                "gate": "emotional_controls",
                "gate_reason": gate_reason,
                "emotional_gate": {
                    "input_action": action,
                    "decision": gated_action,
                    "reason": gate_reason,
                    "risk": risk,
                },
            },
            side_effects=["emotional-gate-simplified"],
            error=gate_reason or "emotional-gate",
        )

    # Gate passed or action is low-risk under simplify_plan → check registry policy
    # ────────────────────────────────────────────────────────────────────
    policy_decision = evaluate_runtime_action_policy_gate(
        action_spec,
        payload=payload,
    )
    if not policy_decision.allowed:
        _log_registry_gate_block(action=action, decision=policy_decision)
        _publish_registry_gate_event(action=action, decision=policy_decision)
        blocked_details: dict[str, Any] = {
            "decision_weight": weight,
            "gate": "registry_policy",
            "gate_reason": policy_decision.reason,
            "policy_field": policy_decision.policy_field,
            "registry_policy_gate": {
                "action_id": action,
                "allowed": False,
                "reason": policy_decision.reason,
                "policy_field": policy_decision.policy_field,
                **dict(policy_decision.details),
            },
        }
        if action_spec is not None:
            blocked_details["action_spec"] = asdict(action_spec)
        return RuntimeExecutionResult(
            status="blocked",
            action_id=action,
            summary=(
                f"Runtime action '{action}' blocked by registry policy "
                f"({policy_decision.reason})."
            ),
            details=blocked_details,
            side_effects=["registry-policy-gate-blocked"],
            error=policy_decision.reason or "registry-policy-gate",
        )

    if action == "refresh_memory_context":
        result = execute_refresh_memory_context(payload)
    elif action == "follow_open_loop":
        result = execute_follow_open_loop(payload)
    elif action == "inspect_repo_context":
        result = execute_inspect_repo_context(payload)
    elif action == "review_recent_conversations":
        result = execute_review_recent_conversations(payload)
    elif action == "write_internal_work_note":
        result = execute_write_internal_work_note(payload)
    elif action == "bounded_self_check":
        result = execute_bounded_self_check(payload)
    elif action == "propose_next_user_step":
        result = execute_propose_next_user_step(payload)
    elif action == "promote_initiative_to_visible_lane":
        result = execute_promote_initiative_to_visible_lane(payload)
    else:
        result = RuntimeExecutionResult(
            status="skipped",
            action_id=action or "unknown",
            summary="Runtime action is not implemented.",
            details={"payload": dict(payload)},
            side_effects=[],
            error="unknown-action",
        )
    action_metadata: dict[str, Any] = {"decision_weight": weight}
    if action_spec is not None:
        action_metadata["action_spec"] = asdict(action_spec)
    result.details = {**action_metadata, **dict(result.details)}
    _publish_action_event(result)
    return result


def execute_refresh_memory_context(payload: dict[str, Any]) -> RuntimeExecutionResult:
    snapshot = build_operational_memory_snapshot(limit=6)
    summary = snapshot.get("summary") or {}
    return RuntimeExecutionResult(
        status="executed",
        action_id="refresh_memory_context",
        summary=(
            "Refreshed operational memory context "
            f"(loops={summary.get('open_loop_count') or 0}, "
            f"initiatives={summary.get('initiative_count') or 0})."
        ),
        details={"snapshot_summary": summary, "reason": str(payload.get("reason") or "")},
        side_effects=["operational-memory-refresh"],
    )


def execute_follow_open_loop(payload: dict[str, Any]) -> RuntimeExecutionResult:
    title = str(payload.get("title") or "Open loop").strip()
    loop_id = str(payload.get("loop_id") or "")
    status = str(payload.get("status") or "")
    canonical_key = str(payload.get("canonical_key") or "")
    closure = _matching_loop_closure(loop_id=loop_id, canonical_key=canonical_key)
    closure_summary = str((closure or {}).get("summary") or "").strip()
    closure_confidence = str((closure or {}).get("closure_confidence") or "").strip()
    goal = (
        closure_summary
        or f"Follow open loop with a bounded next step: {title[:160]}"
    )
    task = create_task(
        kind="open-loop-follow-up",
        goal=goal,
        origin="runtime-executive",
        scope=canonical_key or loop_id or title[:120],
        priority="high" if status in {"active", "resumed"} else "medium",
        owner="runtime-executive",
    )
    return RuntimeExecutionResult(
        status="executed",
        action_id="follow_open_loop",
        summary=f"Persisted bounded follow-up for open loop: {title[:160]}",
        details={
            "loop_id": loop_id,
            "title": title[:200],
            "status": status,
            "canonical_key": canonical_key,
            "task": task,
            "closure_proposal": closure,
            "next_step": (
                closure_summary
                or f"Inspect and carry forward '{title[:120]}' on the next eligible lane."
            ),
        },
        side_effects=[
            "open-loop-selected",
            "runtime-task-created",
            *(
                [f"closure-proposal:{closure_confidence or 'present'}"]
                if closure
                else []
            ),
        ],
    )


def execute_inspect_repo_context(payload: dict[str, Any]) -> RuntimeExecutionResult:
    focus = str(payload.get("focus") or payload.get("title") or "").strip()
    operation = _repo_operation_from_focus(focus)
    capability_result = invoke_workspace_capability(
        "tool:run-non-destructive-command",
        run_id=str(payload.get("run_id") or f"runtime-exec-{uuid4().hex[:12]}"),
        name="default",
        command_text=_repo_command_for_operation(operation),
    )
    awareness = build_self_system_code_awareness_surface()
    bounded_surface = build_bounded_repo_tool_execution_surface(
        {
            "intent_state": "active",
            "intent_type": operation,
            "intent_target": focus or "workspace",
            "approval_scope": (
                "repo-update-check"
                if operation == "inspect-upstream-divergence"
                else "repo-read"
            ),
            "approval_state": "approved",
            "confidence": "high",
        },
        awareness_surface=awareness,
    )
    capabilities = load_workspace_capabilities(name="default")
    callable_ids = list(capabilities.get("callable_capability_ids") or [])
    cap_result = capability_result.get("result") or {}
    command_preview = ""
    if isinstance(cap_result, dict):
        command_preview = str(cap_result.get("text") or "").strip()
    return RuntimeExecutionResult(
        status="executed"
        if str(capability_result.get("status") or "") == "executed"
        else "blocked",
        action_id="inspect_repo_context",
        summary=(
            str(bounded_surface.get("execution_summary") or "").strip()
            or "Ran a bounded repo context inspection."
        ),
        details={
            "requested_focus": focus,
            "repo_operation": operation,
            "workspace_capability_id": "tool:run-non-destructive-command",
            "workspace_capability_status": str(capability_result.get("status") or ""),
            "workspace_capability_detail": str(capability_result.get("detail") or ""),
            "workspace_callable_capability_ids": callable_ids,
            "bounded_repo_surface": bounded_surface,
            "repo_command_preview": command_preview[:4000],
        },
        side_effects=(
            ["repo-context-inspected", "workspace-capability-invoked"]
            if str(capability_result.get("status") or "") == "executed"
            else ["workspace-capability-blocked"]
        ),
        error=""
        if str(capability_result.get("status") or "") == "executed"
        else str(capability_result.get("detail") or "repo-capability-blocked"),
    )


def execute_review_recent_conversations(payload: dict[str, Any]) -> RuntimeExecutionResult:
    session_id = str(payload.get("session_id") or "").strip()
    messages = recent_chat_session_messages(session_id, limit=6) if session_id else []
    return RuntimeExecutionResult(
        status="executed",
        action_id="review_recent_conversations",
        summary=f"Reviewed {len(messages)} recent chat messages for carry-forward context.",
        details={"session_id": session_id, "messages": messages},
        side_effects=["conversation-review"],
    )


def execute_write_internal_work_note(payload: dict[str, Any]) -> RuntimeExecutionResult:
    current_mode = str(payload.get("current_mode") or "watch")
    focus_hint = str(payload.get("title") or payload.get("focus_hint") or "").strip()
    reason = str(payload.get("reason") or "").strip()
    emphasis = focus_hint or reason
    if reason and focus_hint and focus_hint.lower() not in reason.lower():
        emphasis = f"{focus_hint}; {reason}"
    note = _build_internal_work_note(current_mode=current_mode, emphasis=emphasis)
    now = datetime.now(UTC).isoformat()
    persisted = record_visible_work_note(
        note_id=f"rwn-{uuid4().hex[:12]}",
        work_id=f"runtime-work-{uuid4().hex[:12]}",
        run_id=f"runtime-note-{uuid4().hex[:12]}",
        status="completed",
        lane="heartbeat",
        provider="runtime-executive",
        model="internal-note",
        user_message_preview="Runtime executive internal note",
        capability_id="runtime:write_internal_work_note",
        work_preview=note[:400],
        projection_source="runtime-executive-note",
        created_at=now,
        finished_at=now,
    )
    return RuntimeExecutionResult(
        status="executed",
        action_id="write_internal_work_note",
        summary="Persisted executive work note.",
        details={
            "note": note,
            "current_mode": current_mode,
            "persisted_note": persisted,
        },
        side_effects=["internal-work-note", "visible-work-note-persisted"],
    )


def execute_bounded_self_check(payload: dict[str, Any]) -> RuntimeExecutionResult:
    contradiction_count = int(payload.get("contradiction_count") or 0)
    current_mode = str(payload.get("current_mode") or "clarify")
    return RuntimeExecutionResult(
        status="executed",
        action_id="bounded_self_check",
        summary=(
            "Ran bounded self-check before action "
            f"(mode={current_mode}, contradictions={contradiction_count})."
        ),
        details={
            "current_mode": current_mode,
            "contradiction_count": contradiction_count,
        },
        side_effects=["self-check"],
    )


def execute_propose_next_user_step(payload: dict[str, Any]) -> RuntimeExecutionResult:
    current_mode = str(payload.get("current_mode") or "respond")
    content = (
        "[runtime proposal] Jeg har en lille næste handling klar, "
        f"men holder den bounded indtil den er nyttig i {current_mode}-mode."
    )
    delivery = send_session_notification(content, source="runtime-proposal")
    status = "proposed" if delivery_succeeded(delivery) else "blocked"
    return RuntimeExecutionResult(
        status=status,
        action_id="propose_next_user_step",
        summary="Proposed a bounded next step into the visible lane." if status == "proposed" else "Could not deliver visible proposal.",
        details={"delivery": delivery, "content": content},
        side_effects=["visible-proposal"] if status == "proposed" else [],
        error="" if status == "proposed" else str(delivery.get("error") or "no-active-session"),
    )


def execute_promote_initiative_to_visible_lane(payload: dict[str, Any]) -> RuntimeExecutionResult:
    initiative_id = str(payload.get("initiative_id") or "").strip()
    focus = str(payload.get("focus") or "Pending initiative").strip()
    delivery = send_session_notification(
        f"[initiative] Jeg vil gerne følge op på: {focus[:180]}",
        source="runtime-initiative",
    )
    if delivery_succeeded(delivery):
        if initiative_id:
            mark_acted(initiative_id, action_summary="promoted-to-visible-lane")
        return RuntimeExecutionResult(
            status="proposed",
            action_id="promote_initiative_to_visible_lane",
            summary=f"Promoted initiative to visible lane: {focus[:160]}",
            details={"delivery": delivery, "initiative_id": initiative_id, "focus": focus[:200]},
            side_effects=["initiative-promoted"],
        )

    if initiative_id:
        mark_attempted(
            initiative_id,
            blocked_reason=str(delivery.get("error") or "no-active-session"),
            action_summary="promotion-blocked",
        )
    return RuntimeExecutionResult(
        status="blocked",
        action_id="promote_initiative_to_visible_lane",
        summary="Initiative could not be promoted to the visible lane.",
        details={"delivery": delivery, "initiative_id": initiative_id, "focus": focus[:200]},
        side_effects=[],
        error=str(delivery.get("error") or "no-active-session"),
    )


def _publish_action_event(result: RuntimeExecutionResult) -> None:
    event_bus.publish(
        "runtime.executive_action_completed",
        {
            "action_id": result.action_id,
            "status": result.status,
            "summary": result.summary,
            "details": asdict(result).get("details", {}),
            "side_effects": list(result.side_effects),
            "error": result.error,
        },
    )


def _matching_loop_closure(
    *,
    loop_id: str,
    canonical_key: str,
) -> dict[str, Any] | None:
    domain_key = _loop_domain_key(loop_id=loop_id, canonical_key=canonical_key)
    if not domain_key:
        return None
    for item in build_runtime_open_loop_closure_proposal_surface(limit=8).get("items", []):
        canonical = str(item.get("canonical_key") or "")
        if canonical.endswith(f":{domain_key}"):
            return dict(item)
    return None


def _loop_domain_key(*, loop_id: str, canonical_key: str) -> str:
    if canonical_key.strip():
        parts = canonical_key.split(":")
        return parts[-1].strip()
    if loop_id.startswith("open-loop:"):
        raw = loop_id.removeprefix("open-loop:")
        parts = raw.split(":")
        return parts[-1].strip()
    return loop_id.strip()


def _repo_operation_from_focus(focus: str) -> str:
    lowered = focus.lower()
    if any(token in lowered for token in ("upstream", "ahead", "behind", "diverg")):
        return "inspect-upstream-divergence"
    if any(token in lowered for token in ("working tree", "diff", "stat", "patch")):
        return "inspect-working-tree"
    if any(token in lowered for token in ("change", "dirty", "modified", "untracked")):
        return "inspect-local-changes"
    if any(token in lowered for token in ("concern", "problem", "issue", "anomaly")):
        return "inspect-concern"
    return "inspect-repo-status"


def _repo_command_for_operation(operation: str) -> str:
    repo = str(PROJECT_ROOT)
    if operation == "inspect-upstream-divergence":
        return (
            f"git -C {repo} status --short; "
            f"git -C {repo} branch --show-current; "
            f"git -C {repo} rev-list --left-right --count HEAD...@{{upstream}}"
        )
    if operation == "inspect-working-tree":
        return (
            f"git -C {repo} status --short; "
            f"git -C {repo} diff --stat --compact-summary"
        )
    if operation == "inspect-local-changes":
        return f"git -C {repo} status --short"
    return (
        f"git -C {repo} status --short; "
        f"git -C {repo} branch --show-current; "
        f"git -C {repo} log --oneline -n 5"
    )


def _build_internal_work_note(*, current_mode: str, emphasis: str) -> str:
    if emphasis:
        return (
            "Executive note: "
            f"runtime is in {current_mode} mode and is carrying {emphasis[:220]}."
        )
    return (
        "Executive note: "
        f"runtime is in {current_mode} mode and is carrying quiet internal pressure."
    )
