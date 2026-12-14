"""Agent-pool and artifact reads for Nexus — §7 and §12 of the contract.

WHY THIS FILE EXISTS
The registry declared `artifact.list`, `assignment.list` and `assignment.read`
but had no handler behind them, so discovery advertised three operations that
were dead on arrival. The data source was already there and verified: the
durable agent-artifact store at ``~/.jarvis-v2/state/agent-artifacts/`` holds
one directory per agent, one per run, with ``result.json``, ``changes.json``,
``assignment.json``, ``diff.patch``, ``events.jsonl`` and ``final.txt``.

WHAT THIS MODULE DELIBERATELY DOES NOT DO
It lists and describes; it never returns file bodies. ``assignment.json``
carries the agent's full prompt and ``final.txt`` carries its free-text
output — neither is safe to hand an external principal unread, and §7 gives
read access to the pool, not to every byte in it. A caller that needs a body
asks for it through the object that owns it.

MISSING ARTIFACTS ARE REPORTED, NOT HIDDEN
§12 requires that missing, deleted or unavailable artifacts are reported
explicitly. Every read returns ``found: false`` with a reason instead of an
empty object that could be mistaken for "nothing to see".
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from core.services.nexus_operation_contract import Operation

#: The durable artifact store. Deliberately NOT the worktree archive — that
#: directory was measured gone on 22/11-2026 while 30 commands still named it.
_ARTIFACT_ROOT = Path(os.path.expanduser("~/.jarvis-v2/state/agent-artifacts"))

#: Files that may be described but never returned. `assignment.json` holds the
#: agent's prompt; `final.txt` holds its unfiltered output.
_NEVER_RETURNED = frozenset({"assignment.json", "final.txt"})

#: Metadata keys that are safe to lift out of `result.json`. The file also
#: carries `worktree`, which can name a host path — omitted on purpose.
_RESULT_KEYS = (
    "assignment_id",
    "agent_id",
    "run_id",
    "status",
    "error_code",
    "error_phase",
    "has_final_text",
)


def _run_dirs() -> list[tuple[str, str, Path]]:
    """Every (agent_id, run_id, path) under the artifact root, newest first.

    A missing root is not an error — it means no agent has run yet on this
    host, and the caller gets an empty list rather than a crash.
    """
    if not _ARTIFACT_ROOT.is_dir():
        return []
    found: list[tuple[str, str, Path]] = []
    for agent_dir in _ARTIFACT_ROOT.iterdir():
        if not agent_dir.is_dir():
            continue
        for run_dir in agent_dir.iterdir():
            if run_dir.is_dir():
                found.append((agent_dir.name, run_dir.name, run_dir))
    found.sort(key=lambda item: item[2].stat().st_mtime, reverse=True)
    return found


def _read_result(run_dir: Path) -> dict[str, Any]:
    """The safe subset of `result.json`, or a stated reason there is none."""
    path = run_dir / "result.json"
    if not path.is_file():
        return {"found": False, "reason": "result.json is not present for this run"}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        # A corrupt result file is a reportable state, not an empty one.
        return {"found": False, "reason": f"result.json could not be read: {type(exc).__name__}"}
    if not isinstance(raw, dict):
        return {"found": False, "reason": "result.json is not an object"}
    out = {key: raw.get(key) for key in _RESULT_KEYS}
    out["found"] = True
    return out


def _assignment_list(mandate: dict[str, Any] | None, params: dict[str, Any]) -> Any:
    """Assignments across the pool, newest first, with their terminal state."""
    limit = max(1, min(int(params.get("limit") or 25), 100))
    rows: list[dict[str, Any]] = []
    for agent_id, run_id, run_dir in _run_dirs()[:limit]:
        row = {"agent_id": agent_id, "run_id": run_id}
        row.update(_read_result(run_dir))
        rows.append(row)
    return {"status": "ok", "count": len(rows), "assignments": rows}


def _assignment_read(mandate: dict[str, Any] | None, params: dict[str, Any]) -> Any:
    """One run's metadata plus the names of the artifacts it left behind."""
    run_id = str(params.get("run_id") or "").strip()
    if not run_id:
        return {"status": "error", "reason": "run_id is required"}
    for agent_id, candidate, run_dir in _run_dirs():
        if candidate != run_id:
            continue
        artifacts = []
        for path in sorted(run_dir.iterdir()):
            if not path.is_file():
                continue
            artifacts.append({
                "name": path.name,
                "bytes": path.stat().st_size,
                # Says plainly whether this one can be fetched through here.
                "readable": path.name not in _NEVER_RETURNED,
            })
        out = {"status": "ok", "agent_id": agent_id, "run_id": run_id}
        out.update(_read_result(run_dir))
        out["artifacts"] = artifacts
        return out
    return {"status": "error", "found": False,
            "reason": f"no run {run_id!r} in the artifact store"}


def _artifact_list(mandate: dict[str, Any] | None, params: dict[str, Any]) -> Any:
    """Artifact inventory, optionally narrowed to one run."""
    run_filter = str(params.get("run_id") or "").strip()
    limit = max(1, min(int(params.get("limit") or 50), 200))
    rows: list[dict[str, Any]] = []
    for agent_id, run_id, run_dir in _run_dirs():
        if run_filter and run_id != run_filter:
            continue
        for path in sorted(run_dir.iterdir()):
            if not path.is_file():
                continue
            rows.append({
                "agent_id": agent_id,
                "run_id": run_id,
                "name": path.name,
                "bytes": path.stat().st_size,
                "readable": path.name not in _NEVER_RETURNED,
            })
            if len(rows) >= limit:
                break
        if len(rows) >= limit:
            break
    return {"status": "ok", "count": len(rows), "artifacts": rows}


OPERATIONS: dict[str, Operation] = {
    "artifact.list": Operation(
        id="artifact.list", version="1", domain="artifact",
        summary="Artifact inventory across the agent pool, or for one run",
        capability="nexus.artifact.read", mutation=False, approval="none",
        object_boundary="artifact names, sizes and readability; never file bodies",
        service="nexus_ops_artifacts._artifact_list",
        evidence="directory listing of the durable agent-artifact store",
        input_schema={"type": "object", "properties": {
            "run_id": {"type": "string"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 200}}},
        limits={"max_rows": 200},
        status="implemented", load=_artifact_list,
    ),
    "assignment.list": Operation(
        id="assignment.list", version="1", domain="workforce",
        summary="Agent runs with their terminal state, newest first",
        capability="nexus.workforce.read", mutation=False, approval="none",
        object_boundary="run metadata only; no prompts, no output bodies",
        service="nexus_ops_artifacts._assignment_list",
        evidence="result.json per run, reduced to its safe keys",
        input_schema={"type": "object", "properties": {
            "limit": {"type": "integer", "minimum": 1, "maximum": 100}}},
        limits={"max_rows": 100},
        status="implemented", load=_assignment_list,
    ),
    "assignment.read": Operation(
        id="assignment.read", version="1", domain="workforce",
        summary="One agent run's metadata and the artifacts it left behind",
        capability="nexus.workforce.read", mutation=False, approval="none",
        object_boundary="one run; names and sizes, never the prompt or output body",
        service="nexus_ops_artifacts._assignment_read",
        evidence="result.json plus a directory listing of the run",
        input_schema={"type": "object", "required": ["run_id"],
                      "properties": {"run_id": {"type": "string"}}},
        status="implemented", load=_assignment_read,
    ),
}
