"""Separate completed file mutations from mutating shell actions."""
from __future__ import annotations

from typing import Any


def expand_staged_commits(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Treat every applied file as a separate mutation, not one batch target."""
    expanded: list[dict[str, Any]] = []
    for event in events:
        payload = event.get("payload") or {}
        if (event.get("kind") == "tool.completed" and isinstance(payload, dict)
                and payload.get("tool") == "commit_staged_edits" and payload.get("status") == "ok"):
            paths = payload.get("paths")
            if isinstance(paths, list):
                for path in paths:
                    if isinstance(path, str) and path:
                        expanded.append({**event, "payload": {**payload, "path": path}})
            continue
        expanded.append(event)
    return expanded


def classify_denominators(
    events: list[dict[str, Any]], *, file_tools: frozenset[str], shell_tools: frozenset[str]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return file and shell events, independent of their follow-up evidence."""
    files: list[dict[str, Any]] = []
    shells: list[dict[str, Any]] = []
    for event in expand_staged_commits(events):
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
