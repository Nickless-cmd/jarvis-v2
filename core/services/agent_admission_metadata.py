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
            "substitution": route.get("substitution") or {}}


def replay_route(assignment_id: str) -> dict[str, Any]:
    """Use the original admission decision on replay, never today's routing policy."""
    from core.runtime.db_agent_route import attempts_for_assignment

    attempts = attempts_for_assignment(assignment_id)
    return route_view(attempts[0]["decision"]) if attempts else {}
