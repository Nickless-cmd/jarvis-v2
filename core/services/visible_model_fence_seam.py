"""Bounded seam connecting visible_model / turens_vaerktoejer to routine_visible_fence.

Preserves exact-run routine enforcement (no SID/latest guessing), raises typed
RoutineFenceDenied on invalid/revoked/missing fences, and leaves ordinary human
turns on shared sessions completely unchanged.
"""
from __future__ import annotations

from typing import Any

from core.services.routine_visible_fence import (
    RoutineFenceDenied,
    assert_model_round_allowed,
    filter_tool_definitions,
    resolve_active_or_persisted_fence,
)


def assert_request_allowed(*, session_id: str | None = None) -> None:
    """Validate the live routine fence immediately before an actual provider request."""
    assert_model_round_allowed(session_id=session_id)


def has_active_routine_fence(*, session_id: str | None = None) -> bool:
    """Return True iff the current trusted run is routine-fenced; raises if invalid."""
    fence, err = resolve_active_or_persisted_fence(session_id=str(session_id or ""))
    if err:
        raise RoutineFenceDenied(err)
    return fence is not None


def filter_returned_tools(
    definitions: list[dict[str, Any]], *, session_id: str | None = None,
) -> list[dict[str, Any]]:
    """Validate live routine fence (raising RoutineFenceDenied if invalid), then intersect."""
    assert_model_round_allowed(session_id=session_id)
    return filter_tool_definitions(definitions)
