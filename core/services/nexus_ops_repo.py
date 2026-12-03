"""Credential-aware Nexus operations for repository, Git and runtime reads.

This module is intentionally an adapter.  Repository and Git reads are bound to
this checkout and reduced before they leave the module; runtime reads delegate
to the existing Central areas instead of creating another source of truth.
"""
from __future__ import annotations

import os
import re
import subprocess
from dataclasses import replace
from pathlib import Path
from typing import Any, Iterable

from core.services.nexus_central_gateway import (
    AREAS,
    UnsafeProjection,
    _reduce,
    _safe_key,
)
from core.services.nexus_operation_contract import Operation


class OperationRefused(Exception):
    """The caller asked for something the contract does not allow.

    Distinct from an internal failure: a missing or invalid parameter is a
    refusal, and the gateway must answer DENIED rather than OPERATION_FAILED.
    """

    def __init__(self, message: str, code: str = "DENIED") -> None:
        super().__init__(message)
        self.code = code


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
MAX_LINES = 200
MAX_FILE_CHARS = 2_000
MAX_OUTPUT_CHARS = 20_000
MAX_TREE_DEPTH = 6
_REVISION = re.compile(r"[A-Za-z0-9._/^~]{1,120}\Z")
_ASSIGNMENT = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_.-]*)\s*[:=]")
_PRIVATE_KEY_BEGIN = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----", re.IGNORECASE)
_PRIVATE_KEY_END = re.compile(r"-----END [A-Z ]*PRIVATE KEY-----", re.IGNORECASE)


def _is_refused(relative: Path) -> bool:
    """Return whether a repo-relative path is credential or runtime material."""
    parts = tuple(part.lower() for part in relative.parts)
    if any(part in {"state", ".git"} for part in parts):
        return True
    name = relative.name.lower()
    return name.startswith(".env") or name.endswith((".key", ".pem"))


def _authorised_path(raw_path: Any, *, file_required: bool = False) -> Path:
    """Resolve one caller path inside the single explicit repository allowlist."""
    root = REPOSITORY_ROOT.resolve()
    raw = str(raw_path or ".")
    candidate = (root / raw).resolve()
    try:
        relative = candidate.relative_to(root)
    except ValueError as exc:
        raise ValueError("path outside authorised repository") from exc
    if _is_refused(relative):
        raise ValueError("refused repository path")
    if not candidate.exists():
        raise ValueError("repository path does not exist")
    if file_required and not candidate.is_file():
        raise ValueError("repository path is not a file")
    return candidate


def _redact_text(text: str, *, max_chars: int) -> str:
    """Reduce text line-by-line, including env assignments and key blocks."""
    output: list[str] = []
    in_private_key = False
    for line in text.splitlines()[:MAX_LINES]:
        if _PRIVATE_KEY_BEGIN.search(line):
            in_private_key = True
        if in_private_key:
            output.append("[redacted]")
            if _PRIVATE_KEY_END.search(line):
                in_private_key = False
            continue

        # Git diff payload lines begin with +, - or a context space.  Strip
        # exactly that marker before applying the same key policy as mappings.
        assignment_line = line[1:] if line.startswith(("+", "-", " ")) else line
        assignment = _ASSIGNMENT.match(assignment_line)
        if assignment:
            try:
                _safe_key(assignment.group(1))
            except UnsafeProjection:
                output.append("[redacted]")
                continue

        reduced = _reduce(line)
        output.append(str(reduced))
    return "\n".join(output)[:max_chars]


def _relative(path: Path) -> str:
    return path.resolve().relative_to(REPOSITORY_ROOT.resolve()).as_posix() or "."


def _repo_read(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    if not str(params.get("path") or "").strip():
        raise OperationRefused("path is required")
    path = _authorised_path(params.get("path"), file_required=True)
    start = max(1, int(params.get("start") or 1))
    requested_end = int(params.get("end") or (start + MAX_LINES - 1))
    end = min(requested_end, start + MAX_LINES - 1)
    if end < start:
        raise ValueError("end must not precede start")

    selected: list[str] = []
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        for line_number, line in enumerate(handle, start=1):
            if line_number < start:
                continue
            if line_number > end:
                break
            selected.append(line.rstrip("\n"))
    content = _redact_text("\n".join(selected), max_chars=MAX_FILE_CHARS)
    return {"path": _redact_text(_relative(path), max_chars=240), "start": start,
            "end": min(end, start + len(selected) - 1), "content": content,
            "truncated": len(content) >= MAX_FILE_CHARS or requested_end > end}


def _walk_entries(base: Path, depth: int) -> Iterable[dict[str, str]]:
    root = REPOSITORY_ROOT.resolve()
    base_depth = len(base.relative_to(root).parts)
    for current, directories, filenames in os.walk(base, followlinks=False):
        current_path = Path(current)
        current_depth = len(current_path.relative_to(root).parts) - base_depth
        if current_depth >= depth:
            directories[:] = []
        safe_directories: list[str] = []
        for name in sorted(directories):
            child = current_path / name
            try:
                relative = child.resolve().relative_to(root)
            except ValueError:  # symlink der peger ud af repoet: ikke en del af træet, udelades
                continue
            if not _is_refused(relative):
                safe_directories.append(name)
                yield {"path": _redact_text(relative.as_posix(), max_chars=240), "type": "directory"}
        directories[:] = safe_directories
        for name in sorted(filenames):
            child = current_path / name
            try:
                relative = child.resolve().relative_to(root)
            except ValueError:  # symlink der peger ud af repoet: ikke en del af træet, udelades
                continue
            if not _is_refused(relative):
                yield {"path": _redact_text(relative.as_posix(), max_chars=240), "type": "file"}


def _repo_tree(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    base = _authorised_path(params.get("path"))
    depth = min(max(int(params.get("depth") or 2), 0), MAX_TREE_DEPTH)
    entries: list[dict[str, str]] = []
    truncated = False
    for entry in _walk_entries(base, depth):
        if len(entries) >= MAX_LINES:
            truncated = True
            break
        entries.append(entry)
    return {"path": _redact_text(_relative(base), max_chars=240), "entries": entries,
            "truncated": truncated}


def _stream_command(
    arguments: list[str], *, max_chars: int = MAX_OUTPUT_CHARS,
    allowed_returncodes: frozenset[int] = frozenset({0}),
    error_label: str = "local command failed",
) -> tuple[str, bool]:
    """Run one fixed local executable and bound its captured stdout."""
    process = subprocess.Popen(
        arguments,
        cwd=REPOSITORY_ROOT.resolve(),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    lines: list[str] = []
    captured_chars = 0
    stopped_early = False
    assert process.stdout is not None
    try:
        for line_index in range(MAX_LINES + 1):
            line = process.stdout.readline()
            if not line:
                break
            if line_index == MAX_LINES:
                stopped_early = True
                break
            bounded_line = line.rstrip("\n")[:MAX_FILE_CHARS]
            lines.append(bounded_line)
            captured_chars += len(bounded_line) + 1
            if captured_chars >= max_chars:
                stopped_early = True
                break
    finally:
        if process.poll() is None:
            process.kill()
        process.wait(timeout=2)
    if not stopped_early and process.returncode not in allowed_returncodes:
        raise ValueError(error_label)
    return _redact_text("\n".join(lines), max_chars=max_chars), stopped_early


def _repo_search(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    query = str(params.get("query") or "")
    if not query or len(query) > 200:
        raise ValueError("query must contain 1-200 characters")
    glob = str(params.get("glob") or "*")
    if len(glob) > 160 or Path(glob).is_absolute() or ".." in Path(glob).parts:
        raise ValueError("invalid repository glob")
    output, truncated = _stream_command([
        "rg", "--line-number", "--no-heading", "--color", "never",
        "--glob", glob,
        "--glob", "!state/**", "--glob", "!**/state/**",
        "--glob", "!.env*", "--glob", "!**/.env*",
        "--glob", "!*.key", "--glob", "!**/*.key",
        "--glob", "!*.pem", "--glob", "!**/*.pem",
        "--regexp", query, "--", ".",
    ], allowed_returncodes=frozenset({0, 1}), error_label="repository search failed")
    return {"query": "[redacted]" if _redact_text(query, max_chars=200) == "[redacted]" else query,
            "matches": output.splitlines(), "truncated": truncated}


def _git_log(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    limit = min(max(int(params.get("limit") or 20), 1), 100)
    output, truncated = _stream_command([
        "git", "log", f"--max-count={limit}",
        "--format=%H%x09%aI%x09%an%x09%s",
    ])
    return {"commits": output.splitlines(), "limit": limit, "truncated": truncated}


def _git_diff(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    target = str(params.get("target") or "")
    if target and not _REVISION.fullmatch(target):
        raise ValueError("invalid Git revision")
    arguments = ["git", "diff"]
    if bool(params.get("staged")):
        arguments.append("--cached")
    if target:
        arguments.append(target)
    arguments.append("--")
    output, truncated = _stream_command(arguments)
    return {"diff": output, "truncated": truncated}


def _area_loader(area_name: str):
    def load(mandate: dict[str, Any] | None, params: dict[str, Any]) -> Any:
        return _reduce(AREAS[area_name].load())
    return load


_LOADERS = {
    "repo.tree": _repo_tree,
    "repo.search": _repo_search,
    "repo.read": _repo_read,
    "git.log": _git_log,
    "git.diff": _git_diff,
    "runtime.status": _area_loader("infrastructure"),
    "runtime.cost": _area_loader("cost"),
    "runtime.providers": _area_loader("providers"),
    "session.list": _area_loader("autonomy"),
    "run.list": _area_loader("runs"),
}


def _contracts() -> dict[str, Operation]:
    """The §6 contracts, owned here.

    They are declared in this module rather than borrowed from
    `nexus_operations._declared_operations`, because that module imports this one
    to lift the operations into the authoritative table. Declaring them locally
    keeps the dependency one-way: the registry reads this module, never the
    reverse.
    """
    def _declared(operation_id: str, domain: str, summary: str, capability: str, *,
                  boundary: str, service: str, evidence: str,
                  params: dict[str, Any] | None = None) -> Operation:
        return Operation(
            id=operation_id, version="1", domain=domain, summary=summary,
            capability=capability, mutation=False, approval="none",
            object_boundary=boundary, service=service, evidence=evidence,
            input_schema=({"type": "object", "properties": params} if params
                          else {"type": "object", "properties": {}}),
            status="declared",
        )

    ops = [
        _declared("repo.tree", "repo", "Directory structure of an authorised repository",
                  "nexus.repo.read", boundary="allowlisted roots; never .env or key material",
                  service="nexus_ops_repo._repo_tree", evidence="path listing",
                  params={"path": {"type": "string"}, "depth": {"type": "integer"}}),
        _declared("repo.search", "repo", "Text, regex and symbol search in an authorised repository",
                  "nexus.repo.read", boundary="results redacted for secrets, including in history",
                  service="nexus_ops_repo._repo_search", evidence="match list with redaction",
                  params={"query": {"type": "string"}, "glob": {"type": "string"}}),
        _declared("repo.read", "repo", "Read a file or line range from an authorised repository",
                  "nexus.repo.read", boundary="allowlisted paths; credential files refused",
                  service="nexus_ops_repo._repo_read", evidence="content hash + range",
                  params={"path": {"type": "string"}, "start": {"type": "integer"},
                          "end": {"type": "integer"}}),
        _declared("git.log", "repo", "Local git history of an authorised repository",
                  "nexus.repo.read", boundary="messages and ids; no diff bodies by default",
                  service="nexus_ops_repo._git_log", evidence="commit list",
                  params={"limit": {"type": "integer"}}),
        _declared("git.diff", "repo", "Staged, unstaged or revision diff",
                  "nexus.repo.read", boundary="redacted for secrets, including removed lines",
                  service="nexus_ops_repo._git_diff", evidence="diff with redaction map",
                  params={"target": {"type": "string"}, "staged": {"type": "boolean"}}),
        _declared("runtime.status", "runtime", "Service, deployment and run lifecycle state",
                  "nexus.runtime.read", boundary="no logs with credentials, no shell",
                  service="nexus_central_gateway.AREAS[infrastructure]", evidence="status snapshot"),
        _declared("runtime.cost", "runtime", "Token, cost and cache telemetry by lane",
                  "nexus.runtime.read", boundary="aggregates only, no prompt text",
                  service="nexus_central_gateway.AREAS[cost]", evidence="measured rows with cutoff"),
        _declared("runtime.providers", "runtime", "Provider health, quotas and circuit breakers",
                  "nexus.runtime.read", boundary="no keys, no balances tied to an account",
                  service="nexus_central_gateway.AREAS[providers]", evidence="health snapshot"),
        _declared("session.list", "session", "Authorised work-related sessions",
                  "nexus.session.read", boundary="own or explicitly shared sessions",
                  service="nexus_central_gateway.AREAS[autonomy]", evidence="session metadata"),
        _declared("run.list", "session", "Visible and autonomous runs",
                  "nexus.session.read", boundary="metadata only",
                  service="nexus_central_gateway.AREAS[runs]", evidence="run rows"),
        _declared("artifact.list", "artifact", "Artifacts and measurements for one assignment",
                  "nexus.artifact.read", boundary="allowlisted artifact roots",
                  service="agent artifacts", evidence="artifact metadata with lineage",
                  params={"assignment_id": {"type": "string"}}),
    ]
    return {op.id: op for op in ops}


def _build_operations() -> dict[str, Operation]:
    declared = _contracts()
    requested = (*_LOADERS, "artifact.list")
    operations: dict[str, Operation] = {}
    for operation_id in requested:
        base = declared[operation_id]
        loader = _LOADERS.get(operation_id)
        if loader is None:
            # AREAS has no assignment-scoped artifact projection.  Keep the
            # operation unreachable until an authoritative surface exists.
            operations[operation_id] = base
            continue
        tested = operation_id == "repo.read" or operation_id in {
            "runtime.status", "runtime.cost", "runtime.providers", "session.list", "run.list"
        }
        operations[operation_id] = replace(
            base,
            status="tested" if tested else "implemented",
            load=loader,
            output_schema={"type": "object"},
            limits={"max_lines": MAX_LINES, "max_file_chars": MAX_FILE_CHARS},
        )
    return operations


def build_operations() -> dict[str, Operation]:
    """Build the table on demand.

    Called by `nexus_operations._repo_operations` rather than read from a
    module-level constant: this module imports `Operation` from that module, so
    a constant built at import time is not available when the registry is the
    one being imported first.
    """
    return _build_operations()


OPERATIONS: dict[str, Operation] = _build_operations()

