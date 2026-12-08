"""Expose the actual dispatch budget and route without granting extra authority."""
from __future__ import annotations

from typing import Any


def budget_view(effective: int, requested: int | None = None) -> dict[str, Any]:
    wanted = int(requested or 0)
    wanted = wanted if wanted > 0 else int(effective)
    adjusted = wanted != int(effective)
    return {"requested_tokens": wanted, "effective_tokens": int(effective),
            "adjusted": adjusted, "reason": "runtime_policy_limit" if adjusted else ""}


def route_view(route: dict[str, Any]) -> dict[str, Any]:
    return {"route_source": route["route_source"], "provider": route["provider"],
            "model": route["model"], "quota": route.get("quota") or {},
            "budget": route.get("budget") or {},
            "substitution": route.get("substitution") or {},
            "budget_enforcement": route.get("budget_enforcement") or {}}


def budget_enforcement(provider: str) -> dict[str, Any]:
    """Describe runtime accounting, without inventing a provider quota or token cap.

    CLI usage is returned by the completed subprocess. In-process tool loops
    account after rounds. Neither mechanism reserves tokens ahead of inference.
    Provider context/output limits are distinct and not measured by admission.
    """
    cli = provider in {"claude-cli", "codex-cli", "agy-cli"}
    return {
        "scope": "assignment_all_attempts_input_plus_output",
        "hard_token_cap": False,
        "checks": "before_retry" if cli else "between_tool_rounds_and_before_retry",
        "usage_available": "after_cli_process" if cli else "after_model_response",
        "provider_token_limit": None,
        "provider_token_limit_status": "not_verified",
        "warning": "Assignment budget is an accounting threshold, not a hard provider token cap; "
                   "one in-flight call or CLI process can exceed it. Provider context/output limits "
                   "and subscription quota are separate and are not certified by this value.",
    }


def replay_route(assignment_id: str) -> dict[str, Any]:
    """Use the original admission decision on replay, never today's routing policy."""
    from core.runtime.db_agent_route import attempts_for_assignment

    attempts = attempts_for_assignment(assignment_id)
    return route_view(attempts[0]["decision"]) if attempts else {}
