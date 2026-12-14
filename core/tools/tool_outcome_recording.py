"""Self-safe persistence of tool outcomes, independent of dispatch."""
from __future__ import annotations

from typing import Any


def _record_tool_outcome_memory(
    name: str,
    arguments: dict[str, Any],
    result: dict[str, Any],
    *,
    mode: str,
) -> None:
    try:
        from core.services.tool_outcome_memory import record_tool_outcome_memory
        record_tool_outcome_memory(
            tool_name=name,
            arguments=arguments,
            result=result,
            mode=mode,
        )
    except Exception:  # self-safe: tool-outcome-memory ma ikke vælte tool-flow
        pass

