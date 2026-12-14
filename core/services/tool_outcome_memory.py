"""Bridge tool execution outcomes into durable runtime action evidence."""
from __future__ import annotations

import logging
from typing import Any

from core.services import execution_outcome as eo

logger = logging.getLogger(__name__)


def record_tool_outcome_memory(
    *,
    tool_name: str,
    arguments: dict[str, Any] | None,
    result: dict[str, Any] | None,
    mode: str = "tool",
) -> dict[str, Any] | None:
    """Persist a tool outcome as runtime action evidence.

    This gives the executive/memory layer a durable precedent trail for tool
    behavior instead of only transient eventbus facts.
    """
    name = str(tool_name or "").strip()
    if not name:
        return None
    result_dict = dict(result or {})
    status = str(result_dict.get("status") or "unknown")
    family = classify_tool_family(name)
    summary = _summary_for_result(name, result_dict)
    # ── udfaldsdommen på en reel konsument (8/12-2026) ─────────────────────
    # Indtil nu blev kaldet scoret på sin RÅ status-streng. Det er præcis den
    # sammenlægning `execution_outcome` blev bygget for at fjerne: `error` på et
    # muterende værktøj kan være en DELVIS virkning, og et timeout er ikke en
    # fejl vi kender. Dommen lægges derfor på FØR scoringen, så det adaptive
    # spor bærer forskellen — ikke kun de to ord. Uden denne linje havde dommen
    # ingen konsument uden for testene.
    udfald = _udfald(name, status, arguments=arguments, result=result_dict)
    run_id, session_id = _run_anchor(arguments)
    try:
        from core.services.runtime_action_outcome_tracking import (
            record_runtime_action_outcome,
        )
        return record_runtime_action_outcome(
            action_id=f"tool:{name}",
            mode=mode,
            reason="Tool execution completed; persisted as agency evidence.",
            score=_score_for_outcome(
                status=status,
                family=family,
                result=result_dict,
                state=udfald.tilstand,
            ),
            payload={
                "tool_name": name,
                "tool_family": family,
                "arguments_preview": _preview_arguments(arguments or {}),
                "outcome_state": udfald.tilstand,
                "outcome_reason": udfald.grund,
                "retry_safe": udfald.sikkert_at_gentage,
            },
            result={
                **result_dict,
                "status": status,
                "tool_family": family,
                "summary": summary,
                "outcome_state": udfald.tilstand,
                "retry_safe": udfald.sikkert_at_gentage,
            },
            run_id=run_id,
            session_id=session_id,
        )
    except Exception:
        return None


def _udfald(
    tool_name: str,
    status: str,
    *,
    arguments: dict[str, Any] | None = None,
    result: dict[str, Any] | None = None,
) -> eo.Udfald:
    """De fem tilstande — med eksekveringsvejens EGEN disposition først.

    Rækkefølgen er hele pointen (Bjørn 7/12-2026): bærer resultatet allerede en
    kanonisk disposition, må den ikke genfortolkes her. Hukommelseslaget skal
    modtage det autoritative execution-udfald — ellers lærer de adaptive
    mekanismer af en anden dom end den eksekveringsvejen gav, og et muterende
    kald der fejlede efter dispatch kan blive lært som en ren fiasko.

    ``dispatched`` læses nu fra resultatet når det findes. Før var det hardkodet
    ``True``, hvilket var rigtigt for denne sti (konsumenten kaldes fra
    finalize-fasen, altså EFTER kaldet blev sendt) men usandt for enhver anden
    kalder — fx et parkeret eller gate-blokeret kald der aldrig blev afsendt.
    """
    r = dict(result or {})
    kanonisk = str(r.get("outcome_state") or "").strip() or None
    dispatched = bool(r.get("dispatched", True))
    evidens = eo.Evidens(
        dispatched=dispatched,
        partial_effect_confirmed=bool(r.get("partial_effect_confirmed")),
        absence_confirmed=bool(r.get("absence_confirmed")),
        authoritative_state=kanonisk,
    )
    try:
        u = eo.klassificér(
            tool_name=tool_name,
            status=status,
            dispatched=dispatched,
            arguments=arguments,
            evidens=evidens,
        )
        return eo.maa_gentages_automatisk(u, tool_name=tool_name)
    except Exception:  # en fejlet dom er «ved det ikke» — ikke en fejl der må vælte sporet
        logger.warning("udfaldsdom fejlede for %s — behandler som ukendt",
                       tool_name, exc_info=True)
        return eo.Udfald(eo.UNKNOWN, "dommen kunne ikke afgøres", "unknown", False)


def _run_anchor(arguments: dict[str, Any] | None) -> tuple[str, str]:
    """Hvilken kørsel handlingen skete i — og hvilken session.

    Ankeret findes allerede i argumenterne: ``simple_tool_executor._prepare_call``
    stempler ``_runtime_turn_id`` (og ``_runtime_session_id``) ind før dispatchen.
    ``_preview_arguments`` filtrerer dem bevidst ud af payload'en, så de skal
    læses HER og gemmes som kolonner — ellers står 288.544 handlings-rækker uden
    forbindelse til den tur de beskriver.

    Bro-kald (``operator_bash``) går uden om executoren og bærer derfor intet
    stempel. Der falder vi tilbage til kørslens ContextVar — samme fallback som
    ``tool_call_telemetry`` bruger, og af samme grund: en proces-global ville
    blive overskrevet når to kørsler overlapper.
    """
    args = dict(arguments or {})
    run_id = str(args.get("_runtime_turn_id") or args.get("_runtime_run_id") or "").strip()
    if not run_id:
        try:
            from core.services.run_autonomy_context import current_run_id

            run_id = str(current_run_id() or "").strip()
        except Exception:
            run_id = ""
    session_id = str(args.get("_runtime_session_id") or "").strip()
    return run_id, session_id


def _summary_for_result(tool_name: str, result: dict[str, Any]) -> str:
    for key in ("summary", "message", "error", "result_text"):
        value = str(result.get(key) or "").strip()
        if value:
            return value[:300]
    return f"{tool_name} finished with status {result.get('status') or 'unknown'}"


def classify_tool_family(tool_name: str) -> str:
    name = str(tool_name or "").lower().replace("_", "-")
    if any(part in name for part in ("read", "list", "grep", "search", "find", "inspect", "open")):
        return "read"
    if any(part in name for part in ("write", "edit", "patch", "replace", "delete", "move", "commit")):
        return "write"
    if any(part in name for part in ("bash", "shell", "exec", "command", "pytest", "npm", "test")):
        return "execution"
    if any(part in name for part in ("browser", "navigate", "click", "web", "http", "curl")):
        return "browser"
    if any(part in name for part in ("memory", "brain", "recall", "remember")):
        return "memory"
    return "general"


def _score_for_outcome(
    *, status: str, family: str, result: dict[str, Any], state: str = "",
) -> float:
    normalized = str(status or "").lower()
    family_name = str(family or "general")
    # ── de fem tilstande (8/12-2026) ───────────────────────────────────────
    # `state` er dommen fra `execution_outcome`; er den sat, erstatter den
    # status-strengen. Rækkefølgen er ikke vilkårlig: `PARTIAL` er den mest
    # negative, fordi den er en mutation med ukendt rest, mens
    # `FAILED_DOCUMENTED` er MILDERE end en rå fejl — vi VED at intet blev
    # ændret. `UNKNOWN` ligger i midten: vi hverken ved eller formoder.
    if state:
        if state == eo.SUCCEEDED:
            return {
                "read": 0.62,
                "write": 0.9,
                "execution": 0.82,
                "browser": 0.7,
                "memory": 0.78,
            }.get(family_name, 0.75)
        if state == eo.REJECTED:
            return 0.18 if family_name in {"write", "execution"} else 0.08
        if state == eo.FAILED_DOCUMENTED:
            return {"write": -0.3, "execution": -0.35}.get(family_name, -0.4)
        if state == eo.PARTIAL:
            return {"write": -0.85, "execution": -0.7}.get(family_name, -0.6)
        if state == eo.UNKNOWN:
            return -0.5
    if normalized in {"ok", "success", "completed", "executed"}:
        return {
            "read": 0.62,
            "write": 0.9,
            "execution": 0.82,
            "browser": 0.7,
            "memory": 0.78,
        }.get(family_name, 0.75)
    if normalized in {"approval_needed", "gated", "gate_blocked", "blocked"}:
        return 0.18 if family_name in {"write", "execution"} else 0.08
    if normalized in {"error", "failed", "timeout"}:
        if normalized == "timeout":
            return -0.45 if family_name in {"browser", "execution"} else -0.35
        if family_name == "write":
            return -0.75
        if family_name == "execution":
            return -0.65
        return -0.5
    return 0.0


def _preview_arguments(arguments: dict[str, Any]) -> dict[str, str]:
    return {
        str(key): str(value)[:160]
        for key, value in dict(arguments or {}).items()
        if not str(key).startswith("_runtime_")
    }
