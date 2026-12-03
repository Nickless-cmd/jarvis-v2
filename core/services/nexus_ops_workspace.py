"""Nexus §14 Isolated External Workspace — per-principal file area and patch diffs.

OPERATIONS (domain ``workspace``; nine, mapped to the §14 capabilities)
  workspace.init      nexus.workspace.write  MUTATE provision the caller's isolated workspace root
  workspace.info      nexus.workspace.read   read   workspace metadata, base revision and quota usage
  workspace.list      nexus.workspace.read   read   list files in the caller's own workspace
  workspace.read      nexus.workspace.read   read   read a file from the caller's own workspace (redacted)
  workspace.write     nexus.workspace.write  MUTATE create or update a file inside the caller's workspace
  workspace.delete    nexus.workspace.write  MUTATE delete a file inside the caller's workspace
  workspace.diff      nexus.workspace.read   read   revision-bound unified diff against an authorised repo file
  workspace.run       nexus.workspace.run    MUTATE [declared] run workspace test/harness code in an OS sandbox
  workspace.snapshot  nexus.workspace.write  MUTATE [declared] materialise a reproducible repo snapshot/worktree

STATUS: the seven file/metadata/diff operations are ``implemented`` (real
handlers). None is ``tested`` here: the registry's own status vocabulary
reserves that for what has been exercised through the live gateway.
``workspace.run`` and ``workspace.snapshot`` remain ``declared`` (``load=None``)
on purpose so §14's full scope stays visible without pretending unsafe or
unbuilt isolation exists.

REUSED
  * ``Operation`` from ``nexus_operation_contract``; ``OperationRefused``,
    ``_is_refused``, ``_redact_text``, ``MAX_LINES`` and ``MAX_OUTPUT_CHARS``
    from ``nexus_ops_repo`` (same credential-path refusal, same redaction).
  * Revision binding pattern (HEAD + dirty hash) from ``nexus_ops_tests``.

ISOLATION — WHAT IS AND IS NOT ENFORCED (honest)
  Enforced:
    * Strict per-principal directory under ``WORKSPACES_ROOT/<principal>/``,
      with metadata (``meta.json``) separated from caller-addressable files
      (``files/``) so a principal can never overwrite its own ownership record.
    * Principal IDs must match an explicit allowlist regex (no slashes, no
      ``..``, no control characters); mandate ``state`` (when present) must be
      ``active``; capability is re-verified inside every handler.
    * Fail-closed on missing workspace: every operation except ``workspace.init``
      refuses with ``NOT_FOUND`` when the principal has no initialised workspace.
    * Every caller path is validated against the principal's ``files/`` root:
      absolute paths, ``..``, backslashes, NUL bytes, credential patterns
      (``.env*``, ``*.key``, ``*.pem``, ``.git``, ``state``), and any symlink
      component (file, parent directory, or dangling link) are refused.
    * ``O_NOFOLLOW`` is used on reads, atomic temp-file + ``os.replace`` on
      writes, and per-file/per-workspace size and file-count quotas apply.
    * ``workspace.diff`` only reads allowlisted repository files read-only;
      this module never mutates ``REPOSITORY_ROOT``.
  NOT enforced / NOT built here:
    * ``workspace.run`` (executing principal-authored test files, reproducers or
      measurement harnesses) is intentionally ``declared`` (``load=None``).
      Running caller-written Python without real OS filesystem + network
      isolation (bwrap/unshare/container) would let external code read host
      credentials and mutate source code, violating §14.
    * ``workspace.snapshot`` (materialising a reproducible repo snapshot or
      isolated git worktree) is intentionally ``declared`` (``load=None``).
      Inspection of ``core/services/agent_worktrees.py`` shows it is tightly
      coupled to the internal ``agent_worktrees`` SQLite lifecycle
      (``agent_id``/``assignment_id``/``owner_user_id``, 20 GiB per-assignment
      quotas and branch-integration states). Reusing it for an external
      principal requires a separate external collaboration mandate, quota table
      and retention contract rather than mixing external principals into the
      internal agent pool.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

from core.services.nexus_operation_contract import Operation
from core.services.nexus_ops_repo import (
    MAX_LINES,
    MAX_OUTPUT_CHARS,
    OperationRefused,
    _is_refused,
    _redact_text,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
WORKSPACES_ROOT = Path(
    os.environ.get("JARVIS_NEXUS_WORKSPACES", "")
    or Path.home() / ".jarvis-v2" / "state" / "nexus_workspaces"
)

MAX_FILE_BYTES = 256 * 1024
MAX_WORKSPACE_BYTES = 16 * 1024 * 1024
MAX_FILES = 200
MAX_LIST_LIMIT = 200
MAX_PATH_LEN = 240
MAX_SEGMENT_LEN = 128

_PRINCIPAL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")
_WRITE_MODES = frozenset({"overwrite", "create", "append"})


# ── authorisation / principal boundaries ─────────────────────────────────
def _principal(mandate: dict[str, Any] | None, capability: str) -> str:
    """Verified principal and defence-in-depth capability check.

    The registry gate already checked the capability; a handler called directly
    (or via a mis-wired registry) must still fail closed.
    """
    if not isinstance(mandate, dict):
        raise OperationRefused("missing verified mandate")
    if "state" in mandate and str(mandate.get("state") or "").strip().lower() != "active":
        raise OperationRefused("mandate is not active")
    principal = str(mandate.get("principal_id") or "").strip()
    if not principal or ".." in principal or not _PRINCIPAL_ID.fullmatch(principal):
        raise OperationRefused("missing or invalid verified principal_id")
    held = {str(c) for c in (mandate.get("capabilities") or ())}
    if "*" not in held and capability not in held:
        raise OperationRefused(f"principal lacks {capability}")
    return principal


def _parse_int(value: Any, name: str, *, default: int, minimum: int, maximum: int) -> int:
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, int):
        raise OperationRefused(f"{name} must be an integer", code="INVALID_PARAMS")
    if value < minimum:
        raise OperationRefused(f"{name} must be >= {minimum}", code="INVALID_PARAMS")
    return min(value, maximum)


def _workspace_dir(principal: str) -> Path:
    """Return the principal's workspace directory, guaranteed inside WORKSPACES_ROOT."""
    root = WORKSPACES_ROOT.resolve()
    candidate = root / principal
    if candidate.is_symlink():
        raise OperationRefused("workspace root cannot be a symlink")
    try:
        candidate.resolve().relative_to(root)
    except ValueError as exc:
        raise OperationRefused("workspace escapes root") from exc
    return candidate


def _read_meta(ws_dir: Path, principal: str) -> dict[str, Any]:
    meta_path = ws_dir / "meta.json"
    if meta_path.is_symlink() or not meta_path.is_file():
        raise OperationRefused("workspace does not exist", code="NOT_FOUND")
    try:
        raw = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise OperationRefused("workspace metadata unreadable", code="NOT_FOUND") from exc
    if not isinstance(raw, dict) or raw.get("principal_id") != principal:
        raise OperationRefused("workspace ownership mismatch", code="NOT_FOUND")
    return raw


def _write_meta(ws_dir: Path, meta: dict[str, Any]) -> None:
    meta_path = ws_dir / "meta.json"
    if meta_path.is_symlink():
        raise OperationRefused("workspace metadata cannot be a symlink")
    fd, tmp_name = tempfile.mkstemp(prefix=".meta.", suffix=".tmp", dir=str(ws_dir))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(meta, handle, sort_keys=True)
        os.replace(tmp_path, meta_path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise


def _require_workspace(principal: str) -> tuple[Path, Path, dict[str, Any]]:
    """Return (ws_dir, files_root, meta) or fail closed with NOT_FOUND."""
    ws_dir = _workspace_dir(principal)
    if ws_dir.is_symlink() or not ws_dir.is_dir():
        raise OperationRefused("workspace does not exist", code="NOT_FOUND")
    meta = _read_meta(ws_dir, principal)
    files_root = ws_dir / "files"
    if files_root.is_symlink() or not files_root.is_dir():
        raise OperationRefused("workspace files directory is missing", code="NOT_FOUND")
    try:
        files_root.resolve().relative_to(ws_dir.resolve())
    except ValueError as exc:
        raise OperationRefused("workspace files root escapes workspace") from exc
    return ws_dir, files_root, meta


# ── path validation ──────────────────────────────────────────────────────
def _parse_relative_parts(raw: Any, *, allow_empty: bool = False) -> tuple[str, ...]:
    """Validate and split a caller-supplied workspace-relative POSIX path."""
    if raw is None or raw == "":
        if allow_empty:
            return ()
        raise OperationRefused("path is required", code="INVALID_PATH")
    if not isinstance(raw, str):
        raise OperationRefused("path must be a string", code="INVALID_PATH")
    text = raw.strip()
    if not text:
        if allow_empty:
            return ()
        raise OperationRefused("path is required", code="INVALID_PATH")
    if len(text) > MAX_PATH_LEN:
        raise OperationRefused("path exceeds maximum length", code="INVALID_PATH")
    if "\x00" in text or "\\" in text or any(ord(ch) < 32 for ch in text):
        raise OperationRefused("path contains forbidden characters", code="INVALID_PATH")
    if text.startswith("/"):
        raise OperationRefused("absolute paths are not allowed", code="INVALID_PATH")
    parts = text.split("/")
    for part in parts:
        if not part or part in (".", ".."):
            raise OperationRefused("path traversal or empty segment is not allowed", code="INVALID_PATH")
        if len(part) > MAX_SEGMENT_LEN:
            raise OperationRefused("path segment exceeds maximum length", code="INVALID_PATH")
    relative = Path(*parts)
    if _is_refused(relative):
        raise OperationRefused("refused workspace path", code="INVALID_PATH")
    return tuple(parts)


def _authorised_workspace_path(files_root: Path, raw: Any, *, allow_empty: bool = False) -> tuple[Path, str]:
    """Resolve a caller path strictly inside ``files_root``, refusing any symlink."""
    parts = _parse_relative_parts(raw, allow_empty=allow_empty)
    root_resolved = files_root.resolve()
    if not parts:
        return root_resolved, "."
    cursor = root_resolved
    for part in parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise OperationRefused("symlinks are not allowed in workspace", code="INVALID_PATH")
    try:
        resolved = cursor.resolve()
        relative = resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise OperationRefused("path escapes workspace root", code="INVALID_PATH") from exc
    if _is_refused(relative):
        raise OperationRefused("refused workspace path", code="INVALID_PATH")
    return cursor, relative.as_posix()


def _authorised_repo_file(raw: Any) -> tuple[Path, str]:
    """Resolve a read-only allowlisted file inside ``REPOSITORY_ROOT``."""
    parts = _parse_relative_parts(raw, allow_empty=False)
    root = REPOSITORY_ROOT.resolve()
    cursor = root
    for part in parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise OperationRefused("symlinks are not allowed in repository target", code="INVALID_PATH")
    try:
        resolved = cursor.resolve()
        relative = resolved.relative_to(root)
    except ValueError as exc:
        raise OperationRefused("target outside authorised repository", code="INVALID_PATH") from exc
    if _is_refused(relative):
        raise OperationRefused("refused repository path", code="INVALID_PATH")
    if not resolved.exists():
        raise OperationRefused("repository target does not exist", code="NOT_FOUND")
    if not resolved.is_file():
        raise OperationRefused("repository target is not a file", code="INVALID_PATH")
    return resolved, relative.as_posix()


def _read_bytes_nofollow(path: Path) -> bytes:
    """Read a regular file without following a final symlink."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(str(path), flags)
    except FileNotFoundError as exc:
        raise OperationRefused("file does not exist", code="NOT_FOUND") from exc
    except OSError as exc:
        raise OperationRefused("file cannot be opened safely", code="INVALID_PATH") from exc
    with os.fdopen(fd, "rb") as handle:
        data = handle.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise OperationRefused("file exceeds maximum readable size", code="LIMIT_EXCEEDED")
    return data


# ── revision binding & inventory ─────────────────────────────────────────
def _git(*args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=REPOSITORY_ROOT.resolve(),
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    return proc.stdout if proc.returncode == 0 else ""


def _revision() -> dict[str, Any]:
    head = _git("rev-parse", "HEAD").strip()
    diff = _git("diff", "HEAD")
    untracked = _git("ls-files", "--others", "--exclude-standard")
    dirty = bool(diff or untracked.strip())
    digest = hashlib.sha256((diff + "\0" + untracked).encode("utf-8", "replace")).hexdigest()
    return {"revision": head or None, "dirty": dirty, "dirty_hash": digest if dirty else None}


def _inventory(files_root: Path, base: Path | None = None) -> list[tuple[str, Path, int]]:
    """Return sorted (workspace-relative posix path, path, size) for real files inside files_root."""
    root_resolved = files_root.resolve()
    start = (base or root_resolved).resolve()
    rows: list[tuple[str, Path, int]] = []
    for current, directories, filenames in os.walk(start, followlinks=False):
        current_path = Path(current)
        safe_dirs: list[str] = []
        for name in sorted(directories):
            child = current_path / name
            if child.is_symlink():
                continue
            try:
                rel = child.resolve().relative_to(root_resolved)
            except ValueError:  # symlink eller sti der peger uden for roden: udelades af listen
                continue
            if not _is_refused(rel):
                safe_dirs.append(name)
        directories[:] = safe_dirs
        for name in sorted(filenames):
            child = current_path / name
            if child.is_symlink():
                continue
            try:
                rel = child.resolve().relative_to(root_resolved)
            except ValueError:  # sti uden for workspace-roden: udelades af listen
                continue
            if _is_refused(rel) or not child.is_file():
                continue
            rows.append((rel.as_posix(), child, child.stat().st_size))
    rows.sort(key=lambda item: item[0])
    return rows


def _mkdir_safe(files_root: Path, parent: Path) -> None:
    """Create parent directories strictly inside ``files_root``, checking every component."""
    root_resolved = files_root.resolve()
    rel = parent.relative_to(root_resolved)
    cursor = root_resolved
    for part in rel.parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise OperationRefused("symlinks are not allowed in workspace", code="INVALID_PATH")
        if cursor.exists():
            if not cursor.is_dir():
                raise OperationRefused("parent path component is not a directory", code="INVALID_PATH")
        else:
            cursor.mkdir()


def _prune_empty_parents(files_root: Path, start_dir: Path) -> None:
    root_resolved = files_root.resolve()
    cursor = start_dir.resolve()
    while cursor != root_resolved:
        try:
            cursor.relative_to(root_resolved)
        except ValueError:  # sikkerhedsstop: rør aldrig noget over files_root
            break
        if cursor.is_symlink() or any(cursor.iterdir()):
            break
        cursor.rmdir()
        cursor = cursor.parent


# ── handlers ─────────────────────────────────────────────────────────────
def _workspace_init(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    principal = _principal(mandate, "nexus.workspace.write")
    WORKSPACES_ROOT.mkdir(parents=True, exist_ok=True)
    ws_dir = _workspace_dir(principal)
    now = time.time()
    created = False
    if ws_dir.exists():
        if not ws_dir.is_dir():
            raise OperationRefused("workspace path is not a directory")
        meta = _read_meta(ws_dir, principal)
        files_root = ws_dir / "files"
        if files_root.is_symlink():
            raise OperationRefused("workspace files root cannot be a symlink")
        files_root.mkdir(exist_ok=True)
    else:
        ws_dir.mkdir(parents=False)
        (ws_dir / "files").mkdir()
        rev = _revision()
        meta = {
            "principal_id": principal,
            "created_at": now,
            "updated_at": now,
            "base_revision": rev["revision"],
            "dirty": rev["dirty"],
            "dirty_hash": rev["dirty_hash"],
        }
        _write_meta(ws_dir, meta)
        created = True
    return {
        "principal_id": principal,
        "created": created,
        "created_at": meta.get("created_at"),
        "updated_at": meta.get("updated_at"),
        "base_revision": meta.get("base_revision"),
        "dirty": meta.get("dirty"),
        "limits": {
            "max_files": MAX_FILES,
            "max_file_bytes": MAX_FILE_BYTES,
            "max_workspace_bytes": MAX_WORKSPACE_BYTES,
        },
    }


def _workspace_info(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    principal = _principal(mandate, "nexus.workspace.read")
    _, files_root, meta = _require_workspace(principal)
    items = _inventory(files_root)
    return {
        "principal_id": principal,
        "created_at": meta.get("created_at"),
        "updated_at": meta.get("updated_at"),
        "base_revision": meta.get("base_revision"),
        "dirty": meta.get("dirty"),
        "dirty_hash": meta.get("dirty_hash"),
        "file_count": len(items),
        "total_bytes": sum(size for _, _, size in items),
        "limits": {
            "max_files": MAX_FILES,
            "max_file_bytes": MAX_FILE_BYTES,
            "max_workspace_bytes": MAX_WORKSPACE_BYTES,
        },
    }


def _workspace_list(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    principal = _principal(mandate, "nexus.workspace.read")
    _, files_root, _ = _require_workspace(principal)
    limit = _parse_int(params.get("limit"), "limit", default=100, minimum=1, maximum=MAX_LIST_LIMIT)
    prefix_path, prefix_rel = _authorised_workspace_path(files_root, params.get("prefix"), allow_empty=True)
    if prefix_rel != ".":
        if not prefix_path.exists():
            raise OperationRefused("prefix does not exist", code="NOT_FOUND")
        if not prefix_path.is_dir():
            raise OperationRefused("prefix is not a directory", code="INVALID_PATH")
    items = _inventory(files_root, prefix_path)
    selected = items[:limit]
    files = []
    for rel, path, size in selected:
        data = _read_bytes_nofollow(path)
        files.append({
            "path": rel,
            "bytes": size,
            "sha256": hashlib.sha256(data).hexdigest(),
        })
    return {
        "prefix": prefix_rel,
        "count": len(files),
        "total": len(items),
        "truncated": len(items) > limit,
        "files": files,
    }


def _workspace_read(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    principal = _principal(mandate, "nexus.workspace.read")
    _, files_root, _ = _require_workspace(principal)
    path, rel = _authorised_workspace_path(files_root, params.get("path"))
    if not path.exists():
        raise OperationRefused("file does not exist", code="NOT_FOUND")
    if not path.is_file():
        raise OperationRefused("path is not a regular file", code="INVALID_PATH")
    data = _read_bytes_nofollow(path)
    text = data.decode("utf-8", errors="replace")
    all_lines = text.splitlines()
    start = _parse_int(params.get("start"), "start", default=1, minimum=1, maximum=1_000_000)
    requested_end = _parse_int(
        params.get("end"), "end", default=start + MAX_LINES - 1, minimum=1, maximum=1_000_000
    )
    if requested_end < start:
        raise OperationRefused("end must not precede start", code="INVALID_PARAMS")
    end = min(requested_end, start + MAX_LINES - 1)
    selected = all_lines[start - 1 : end]
    raw_window = "\n".join(selected)
    content = _redact_text(raw_window, max_chars=MAX_OUTPUT_CHARS)
    actual_end = start + len(selected) - 1 if selected else start - 1
    truncated = (
        len(raw_window) > MAX_OUTPUT_CHARS
        or len(all_lines) > end
        or requested_end > end
    )
    return {
        "path": rel,
        "start": start,
        "end": actual_end,
        "total_lines": len(all_lines),
        "content": content,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "truncated": truncated,
    }


def _workspace_write(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    principal = _principal(mandate, "nexus.workspace.write")
    ws_dir, files_root, meta = _require_workspace(principal)
    path, rel = _authorised_workspace_path(files_root, params.get("path"))
    content = params.get("content")
    if not isinstance(content, str):
        raise OperationRefused("content must be a string", code="INVALID_PARAMS")
    mode = str(params.get("mode") or "overwrite").strip().lower()
    if mode not in _WRITE_MODES:
        raise OperationRefused(f"mode must be one of {sorted(_WRITE_MODES)}", code="INVALID_PARAMS")

    existed = path.exists()
    if existed and path.is_dir():
        raise OperationRefused("path is a directory", code="INVALID_PATH")
    if mode == "create" and existed:
        raise OperationRefused("file already exists", code="ALREADY_EXISTS")

    existing_bytes = _read_bytes_nofollow(path) if existed else b""
    encoded = content.encode("utf-8")
    payload = (existing_bytes + encoded) if mode == "append" else encoded
    if len(payload) > MAX_FILE_BYTES:
        raise OperationRefused(
            f"file exceeds maximum size ({MAX_FILE_BYTES} bytes)", code="LIMIT_EXCEEDED"
        )

    items = _inventory(files_root)
    if not existed and len(items) >= MAX_FILES:
        raise OperationRefused(
            f"workspace file limit reached ({MAX_FILES})", code="LIMIT_EXCEEDED"
        )
    current_total = sum(size for _, _, size in items)
    projected_total = current_total - len(existing_bytes) + len(payload)
    if projected_total > MAX_WORKSPACE_BYTES:
        raise OperationRefused(
            f"workspace quota exceeded ({MAX_WORKSPACE_BYTES} bytes)", code="LIMIT_EXCEEDED"
        )

    _mkdir_safe(files_root, path.parent)
    fd, tmp_name = tempfile.mkstemp(prefix=".ws.", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise

    meta = {**meta, "updated_at": time.time()}
    _write_meta(ws_dir, meta)
    return {
        "path": rel,
        "mode": mode,
        "created": not existed,
        "bytes": len(payload),
        "sha256": hashlib.sha256(payload).hexdigest(),
    }


def _workspace_delete(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    principal = _principal(mandate, "nexus.workspace.write")
    ws_dir, files_root, meta = _require_workspace(principal)
    path, rel = _authorised_workspace_path(files_root, params.get("path"))
    if not path.exists():
        raise OperationRefused("file does not exist", code="NOT_FOUND")
    if not path.is_file():
        raise OperationRefused("path is not a regular file", code="INVALID_PATH")
    path.unlink()
    _prune_empty_parents(files_root, path.parent)
    meta = {**meta, "updated_at": time.time()}
    _write_meta(ws_dir, meta)
    return {"path": rel, "deleted": True}


def _workspace_diff(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    principal = _principal(mandate, "nexus.workspace.read")
    _, files_root, _ = _require_workspace(principal)
    ws_path, ws_rel = _authorised_workspace_path(files_root, params.get("path"))
    if not ws_path.exists():
        raise OperationRefused("workspace file does not exist", code="NOT_FOUND")
    if not ws_path.is_file():
        raise OperationRefused("workspace path is not a regular file", code="INVALID_PATH")
    repo_path, repo_rel = _authorised_repo_file(params.get("target_repo_path"))

    repo_bytes = _read_bytes_nofollow(repo_path)
    ws_bytes = _read_bytes_nofollow(ws_path)
    repo_lines = repo_bytes.decode("utf-8", errors="replace").splitlines()
    ws_lines = ws_bytes.decode("utf-8", errors="replace").splitlines()
    diff_lines = list(
        difflib.unified_diff(
            repo_lines,
            ws_lines,
            fromfile=f"a/{repo_rel}",
            tofile=f"b/{repo_rel}",
            lineterm="",
        )
    )
    raw_diff = "\n".join(diff_lines)
    redacted = _redact_text(raw_diff, max_chars=MAX_OUTPUT_CHARS)
    return {
        "workspace_path": ws_rel,
        "target_repo_path": repo_rel,
        "changed": bool(diff_lines),
        "base_sha256": hashlib.sha256(repo_bytes).hexdigest(),
        "proposed_sha256": hashlib.sha256(ws_bytes).hexdigest(),
        "diff": redacted,
        "truncated": len(diff_lines) > MAX_LINES or len(raw_diff) > MAX_OUTPUT_CHARS,
        **_revision(),
    }


# ── contracts ────────────────────────────────────────────────────────────
_PATH_PARAM = {"path": {"type": "string"}}


def _op(
    operation_id: str,
    summary: str,
    capability: str,
    mutation: bool,
    *,
    boundary: str,
    service: str,
    evidence: str,
    params: dict[str, Any],
    load: Any,
    status: str = "implemented",
) -> Operation:
    return Operation(
        id=operation_id,
        version="1",
        domain="workspace",
        summary=summary,
        capability=capability,
        mutation=mutation,
        approval="none",
        object_boundary=boundary,
        service=service,
        evidence=evidence,
        input_schema={"type": "object", "properties": params, "additionalProperties": False},
        output_schema={"type": "object"},
        limits={
            "max_files": MAX_FILES,
            "max_file_bytes": MAX_FILE_BYTES,
            "max_workspace_bytes": MAX_WORKSPACE_BYTES,
            "max_read_lines": MAX_LINES,
            "max_output_chars": MAX_OUTPUT_CHARS,
        },
        status=status,
        load=load,
    )


def _build_operations() -> dict[str, Operation]:
    ops = [
        _op(
            "workspace.init",
            "Provision the calling principal's isolated workspace bound to the current base revision",
            "nexus.workspace.write",
            True,
            boundary="principal's own isolated workspace directory only; never touches repository",
            service="nexus_ops_workspace._workspace_init",
            evidence="workspace metadata record bound to principal_id and base_revision",
            params={},
            load=_workspace_init,
        ),
        _op(
            "workspace.info",
            "Metadata, base revision and quota usage for the calling principal's workspace",
            "nexus.workspace.read",
            False,
            boundary="calling principal's own workspace only; fails closed if missing",
            service="nexus_ops_workspace._workspace_info",
            evidence="workspace metadata and live file inventory counts",
            params={},
            load=_workspace_info,
        ),
        _op(
            "workspace.list",
            "List files inside the calling principal's isolated workspace",
            "nexus.workspace.read",
            False,
            boundary="calling principal's own files/ root; symlinks and traversal refused",
            service="nexus_ops_workspace._workspace_list",
            evidence="sorted relative paths with sizes and sha256 digests",
            params={"prefix": {"type": "string"}, "limit": {"type": "integer"}},
            load=_workspace_list,
        ),
        _op(
            "workspace.read",
            "Read one file from the calling principal's isolated workspace (redacted)",
            "nexus.workspace.read",
            False,
            boundary="calling principal's own files/ root; symlinks, traversal and credential names refused",
            service="nexus_ops_workspace._workspace_read",
            evidence="line window, sha256 and byte length",
            params={
                **_PATH_PARAM,
                "start": {"type": "integer"},
                "end": {"type": "integer"},
            },
            load=_workspace_read,
        ),
        _op(
            "workspace.write",
            "Create or edit one file inside the calling principal's isolated workspace",
            "nexus.workspace.write",
            True,
            boundary="calling principal's own files/ root; quota-bounded, atomic, never touches repository",
            service="nexus_ops_workspace._workspace_write",
            evidence="written path, byte length and sha256 digest",
            params={
                **_PATH_PARAM,
                "content": {"type": "string"},
                "mode": {"type": "string", "enum": ["overwrite", "create", "append"]},
            },
            load=_workspace_write,
        ),
        _op(
            "workspace.delete",
            "Delete one file inside the calling principal's isolated workspace",
            "nexus.workspace.write",
            True,
            boundary="calling principal's own files/ root; regular files only, symlinks and traversal refused",
            service="nexus_ops_workspace._workspace_delete",
            evidence="deleted relative path confirmation",
            params=_PATH_PARAM,
            load=_workspace_delete,
        ),
        _op(
            "workspace.diff",
            "Produce a revision-bound unified diff between a workspace file and an allowlisted repo file",
            "nexus.workspace.read",
            False,
            boundary="own workspace file vs. read-only allowlisted repo file; never mutates repository",
            service="nexus_ops_workspace._workspace_diff",
            evidence="redacted unified diff bound to HEAD, dirty hash and sha256 digests",
            params={
                **_PATH_PARAM,
                "target_repo_path": {"type": "string"},
            },
            load=_workspace_diff,
        ),
        # Intentionally declared (load=None): running caller-authored test files
        # or harnesses requires real OS filesystem + network isolation
        # (bwrap/unshare/container). Without a sandbox, arbitrary workspace code
        # would violate §14's boundary against reading credentials or modifying
        # Jarvis' authoritative source.
        _op(
            "workspace.run",
            "Run authorised test or harness code from the calling principal's workspace in an OS sandbox",
            "nexus.workspace.run",
            True,
            boundary="caller's own workspace inside an OS-isolated sandbox with no credentials or repo write",
            service="nexus_ops_workspace._workspace_run",
            evidence="sandboxed job id, exit code, redacted output and revision binding",
            params={"path": {"type": "string"}, "timeout_s": {"type": "integer"}},
            load=None,
            status="declared",
        ),
        # Intentionally declared (load=None): materialising a reproducible repo
        # snapshot or isolated git worktree needs a dedicated external mandate
        # and retention/quota store separate from the internal agent_worktrees table.
        _op(
            "workspace.snapshot",
            "Materialise a reproducible read-only repository snapshot or isolated worktree for the principal",
            "nexus.workspace.write",
            True,
            boundary="isolated external snapshot/worktree bound to a dedicated external collaboration mandate",
            service="nexus_ops_workspace._workspace_snapshot",
            evidence="snapshot id bound to base commit and quota record",
            params={"revision": {"type": "string"}},
            load=None,
            status="declared",
        ),
    ]
    return {op.id: replace(op) for op in ops}


def build_operations() -> dict[str, Operation]:
    return _build_operations()


OPERATIONS: dict[str, Operation] = _build_operations()
