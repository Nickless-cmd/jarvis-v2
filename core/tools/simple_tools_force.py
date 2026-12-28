"""Force handler dispatch. Keep the existing registration and observer hooks on simple_tools."""
from __future__ import annotations

from typing import Any


# Emotional gate actions that may STOP a tool call. Everything else
# apply_emotional_controls() can return ("explore_more", "reflect_deeper") is a
# POSITIVE enhancement — the intent is deeper exploration/reflection, never a
# block. See core/services/emotional_controls.py.
_BLOCKING_GATE_ACTIONS: frozenset[str] = frozenset({
    "escalate_user",
    "verify_first",
    "simplify_plan",
})


def _execute_tool_force_impl(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    from core.tools import simple_tools as registry

    handler = registry._FORCE_HANDLERS.get(name) or registry._TOOL_HANDLERS.get(name)
    if not handler:
        result = {"error": f"Unknown tool: {name}", "status": "error"}
        registry._record_tool_outcome_memory(name, arguments, result, mode="tool_force")
        if not registry.er_internt_kald():
            from core.tools.tool_execution_gateway import _publish_undispatched
            _publish_undispatched(name, arguments, result)
        return result

    # Emotional gate — can transform "execute" to escalate/verify/simplify
    # based on mood state. Fire-and-forget safe.
    #
    # Only registry._BLOCKING_GATE_ACTIONS may stop a call. The positive gates
    # ("explore_more" / "reflect_deeper") exist to make me explore MORE when
    # wonder or insight is high — treating them as blocks stopped the very
    # call that was meant to explore. Målt 25/9-2026: 70 blokerede kald på én
    # dag, hvor hvert værktøj i et run blev standset af
    # "wonder_drives_exploration". Positive gates now fall through and run.
    try:
        from core.services.emotional_controls import (
            apply_emotional_controls, format_gate_message,
        )
        # 11/11-2026 (side-9f7195dd18): kaldet her gik uden `risk`, saa det ramte
        # funktionens default. Foer defaulten blev rettet til "high" betoed det at
        # force-vejen slap ALT igennem; efter rettelsen blev den konservativ for
        # alt — ogsaa en laesning. Ingen af delene er rigtigt: vaerktoejets egen art
        # afgoer. `_tier_for_tool_name` er den kanoniske klassifikation (samme som
        # gut-laget bruger), saa den genbruges frem for en ny tabel.
        try:
            from core.services.task_tool_mapping import (
                TIER_IRREVERSIBLE, _tier_for_tool_name,
            )
            _risk = "high" if _tier_for_tool_name(name) == TIER_IRREVERSIBLE else "low"
        except Exception:
            # Kan klassifikationen ikke laeses, falder vi mod det der STANDLER.
            _risk = "high"
        gate_action, gate_reason = apply_emotional_controls(
            kernel_action="execute", risk=_risk,
        )
        if gate_action != "execute" and gate_reason:
            msg = format_gate_message(gate_action, gate_reason, tool_name=name)
            blocking = gate_action in registry._BLOCKING_GATE_ACTIONS
            registry.event_bus.publish("emotional.gate_triggered", {
                "tool": name,
                "gate_action": gate_action,
                "reason": gate_reason,
                "blocking": blocking,
            })
            if blocking:
                result = {
                    "status": "gated",
                    "gate_action": gate_action,
                    "gate_reason": gate_reason,
                    "message": msg,
                    "tool": name,
                }
                registry._record_tool_outcome_memory(name, arguments, result, mode="tool_force")
                if not registry.er_internt_kald():
                    from core.tools.tool_execution_gateway import _publish_undispatched
                    _publish_undispatched(name, arguments, result)
                return result
    except Exception:
        # Aldrig blokér — men heller ikke tavst: et kast her betyder at
        # emotional_controls-gaten slet ikke blev vurderet, saa en blokering
        # der SKULLE vaere sket, udebliver.
        registry.logger.warning(
            "simple_tools: emotional_controls-gate kastede — kører uden gate for %r", name,
            exc_info=True,
        )

    registry.event_bus.publish("tool.force_invoked", {
        "tool": name,
        "arguments": {k: str(v)[:100] for k, v in arguments.items()},
    })

    # Fence denials must propagate to the gateway before handler error handling.
    from core.tools.tool_execution_gateway import mark_dispatched

    mark_dispatched(name)
    try:
        result = handler(arguments)
    except Exception as exc:
        # Fejlen bæres korrekt videre som status=error, men uden exc_info mistede
        # vi stack-tracen — og force-stien er netop den vej hvor en handler kan
        # kaste uden at nogen ser hvorfor. Maalt 31/10-2026 var faldet tavst.
        registry.logger.warning(
            "simple_tools: handler for %r kastede i force-stien", name, exc_info=True
        )
        result = {"error": str(exc), "status": "error"}

    # Tools occasionally return None (e.g. from a pure side-effect handler);
    # normalize so .get() doesn't crash the visible-run pipeline. Treat
    # None as "ok with no payload" — the tool ran without raising.
    if not isinstance(result, dict):
        result = {"status": "ok", "result": result}

    status = str(result.get("status", "ok"))
    _completed_payload = registry.byg_completed_payload(name, status, arguments, result)
    # R2 noise-reduktion: marker om et shell-kald reelt ændrer state, så
    # verification_gate kun tæller ægte mutationer (ikke grep/cat/git status).
    if name in ("bash", "bash_session_run"):
        try:
            from core.services.verification_gate import shell_command_is_mutating
            _completed_payload["mutating"] = shell_command_is_mutating(
                str(arguments.get("command", ""))
            )
        except Exception:
            # Uden flaget taeller R2 ikke kommandoen som mutation, saa en ægte
            # mutation gaar under radaren i den maaling gaten doemmer efter.
            registry.logger.warning(
                "simple_tools: kunne ikke afgoere om shell-kaldet muterer — taeller ikke som mutation",
                exc_info=True,
            )
    registry.event_bus.publish("tool.completed", _completed_payload)
    from core.services.somatic_runtime_body import apply_tool_outcome
    apply_tool_outcome(result, tool=name, status=status)

    # Outcome learning — same hook as execute_tool so force-path is observed too
    try:
        from core.services.outcome_learning import record_outcome
        outcome_label = "error" if status == "error" else "success"
        record_outcome(
            context=f"tool:{name}",
            outcome=outcome_label,
            weight=1.0,
        )
    except Exception:  # self-safe: outcome-learning er fire-and-forget
        pass

    registry._record_tool_outcome_memory(name, arguments, result, mode="tool_force")

    return result
