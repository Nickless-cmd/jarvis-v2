"""Separate completed file mutations from mutating shell actions."""
from __future__ import annotations

from typing import Any


def classify_denominators(
    events: list[dict[str, Any]], *, file_tools: frozenset[str], shell_tools: frozenset[str]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return file and shell events, independent of their follow-up evidence."""
    files: list[dict[str, Any]] = []
    shells: list[dict[str, Any]] = []
    for event in events:
        if event.get("kind") != "tool.completed":
            continue
        payload = event.get("payload") or {}
        if not isinstance(payload, dict) or payload.get("status") != "ok":
            continue
        tool = str(payload.get("tool") or "")
        item = {"tool": tool, "status": "ok", "ts": str(event.get("created_at") or ""),
                "payload": payload, "heeded": payload.get("readback") is True}
        if tool in file_tools:
            files.append(item)
        elif tool in shell_tools and payload.get("mutating", True):
            shells.append(item)
    return files, shells
