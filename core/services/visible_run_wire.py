"""Visible-run wire encoding and explicit lifecycle boundaries.

These frames describe runtime decisions, not provider invocation completion.
Tool identities are stable through live delivery, replay and persistence.
"""
from __future__ import annotations

import json


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def round_complete(run_id: str, calls: list[dict]) -> str:
    """Close one executed tool batch without closing the agentic run."""
    ids = [str(call["id"]) for call in calls if call.get("id")]
    return _sse("round_complete", {
        "run_id": run_id, "round_id": ids[0] if ids else "",
        "tool_use_ids": ids,
    })
