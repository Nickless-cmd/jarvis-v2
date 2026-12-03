"""Isolated Nexus workspace operations (§14 Isoleret ChatGPT Workspace).

WHY THIS MODULE EXISTS
----------------------
Section 14 of the consolidated external collaboration contract requires a
dedicated, isolated workspace where an external collaborator (such as ChatGPT)
can create and edit its own test files, reproductions, measurement harnesses,
reports, patch proposals and test artifacts, and run authorised test code —
without EVER being able to modify Jarvis' authoritative source code, read
credentials, or obtain general system access.

THE HARD BOUNDARY (PATH & PRINCIPAL ISOLATION)
----------------------------------------------
1. **Separate root, never the repository.** Every workspace lives under
   ``WORKSPACES_ROOT`` (default ``~/.jarvis-v2/nexus/workspaces``), never inside
   ``REPOSITORY_ROOT``. ``_principal_root()`` enforces fail-closed that the
   resolved ``WORKSPACES_ROOT`` is neither equal to nor inside
   ``REPOSITORY_ROOT``.
2. **Principal-scoped subdirectory derived from the verified mandate.** The
   caller never chooses a principal or filesystem path. The principal directory
   is computed deterministically from ``mandate["principal_id"]`` using a
   sanitised slug plus a SHA-256 suffix so two distinct principals can never
   collide or traverse into each other's files.
3. **Explicit multi-layer path resolution (``_resolve_workspace_path``).**
   Every file operation resolves caller paths through one function that:
   - rejects NUL bytes, control characters, backslashes, and oversized paths;
   - rejects absolute paths (leading ``/`` or drive prefixes) BEFORE joining;
   - rejects ``..`` traversal components and ``.git`` segments BEFORE joining;
   - rejects credential-style filenames (``.env*``, ``*.key``, ``*.pem``);
   - walks every path component from the resolved workspace root and rejects
     ANY symlink (including dangling symlinks that would otherwise allow
     writing outside the root);
   - verifies ``resolved.relative_to(ws_root_real)`` as an independent second
     containment check;
   - opens files with ``os.O_NOFOLLOW`` and writes files mode ``0600`` (never
     executable) to close symlink race windows.
4. **Scoped deletion.** ``workspace.delete`` removes only one regular file
   strictly inside the calling principal's own workspace — never directories,
   never symlinks, never the workspace root, and never ``.workspace.json``.
5. **Sandboxed test execution (``workspace.run``).** Requires the dedicated
   capability ``nexus.workspace.run`` (``mutation=True``). It accepts NO shell
   strings and NO arbitrary CLI flags — only a closed two-runner allowlist
   (``pytest`` or isolated ``python -I``) targeting a validated path inside the
   caller's own workspace. Execution runs inside ``agent_sandbox`` (bubblewrap
   ``--unshare-all --cap-drop ALL --clearenv``, no network, no ``~/.jarvis-v2``,
   no repository mount, ``prlimit``, cgroup ``TasksMax``). If the sandbox cannot
   be established, it fails closed (``SANDBOX_UNAVAILABLE``) and NEVER falls
   back to unsandboxed execution.
6. **Honest status on repository snapshots (``workspace.snapshot``).**
   Attaching a reproducible repository snapshot or worktree remains
   ``status="declared"`` (``load=None``, ``approval="owner"``) because the
   existing ``agent_worktrees`` infrastructure is bound to internal
   ``agent_assignments``/quotas and mounts raw ``.git/objects`` via
   ``agent_worktree_gitdir``, which would bypass secret redaction in git
   history. A dedicated external snapshot mandate and redacted export must be
   authorised before this operation becomes callable.

NO GENERIC DISPATCH
-------------------
Closed static ``OPERATIONS`` dictionary only: no ``importlib``, no ``getattr``
on caller input, no ``eval``/``exec``, and no shell strings built from
parameters.
"""
from __future__ import annotations

import errno
import hashlib
import json
import logging
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tarfile
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

from core.services import agent_sandbox as sb
from core.services.nexus_operation_contract import Operation

logger = logging.getLogger(__name__)


class OperationRefused(ValueError):
    """Caller request refused by the workspace contract.

    Carries a stable ``code`` attribute so ``nexus_operations._execute`` turns
    refusals into structured error codes (default ``DENIED``) instead of
    ``OPERATION_FAILED``.
    """

    def __init__(self, message: str, code: str = "DENIED") -> None:
        super().__init__(message)
        self.code = code


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
WORKSPACES_ROOT = Path.home() / ".jarvis-v2" / "nexus" / "workspaces"

METADATA_FILENAME = ".workspace.json"
STANDARD_DIRS: tuple[str, ...] = ("tests", "repros", "harnesses", "reports", "proposals", "artifacts")

# ── Resource limits ───────────────────────────────────────────────────────
MAX_WORKSPACES_PER_PRINCIPAL = 16
MAX_FILES_PER_WORKSPACE = 250
MAX_FILE_BYTES = 256 * 1024               # 256 KiB per file
MAX_WORKSPACE_BYTES = 16 * 1024 * 1024    # 16 MiB per workspace
MAX_READ_LINES, MAX_READ_CHARS = 400, 32_000
MAX_LIST_ENTRIES, MAX_LIST_DEPTH = 200, 6
MAX_PATH_LEN, MAX_TITLE_LEN, MAX_SUMMARY_LEN = 240, 160, 2_000
MAX_PURPOSE_LEN, MAX_ARTIFACT_REFS = 240, 20
DEFAULT_RUN_TIMEOUT_S, MAX_RUN_TIMEOUT_S = 30, 60
MAX_RUN_OUTPUT_CHARS, MAX_MAXFAIL = 20_000, 20
SANDBOX_ADDRESS_SPACE = 1 * 1024 ** 3     # 1 GiB virtual memory ceiling
SANDBOX_FILE_SIZE = 16 * 1024 ** 2        # 16 MiB max single file written in sandbox
SANDBOX_PIDS_LIMIT = 64                   # cgroup TasksMax fork-bomb guard

# ── Capabilities ──────────────────────────────────────────────────────────
CAP_READ = "nexus.workspace.read"
CAP_WRITE = "nexus.workspace.write"
CAP_RUN = "nexus.workspace.run"
CAP_SNAPSHOT = "nexus.workspace.snapshot"

# ── Validation patterns ───────────────────────────────────────────────────
_SAFE_WORKSPACE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}\Z")
_SAFE_ARTIFACT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
_SAFE_REVISION_RE = re.compile(r"^[A-Za-z0-9._/@^~-]{1,120}\Z")
_ALLOWED_RUNNERS = frozenset({"pytest", "python"})

# Focused credential redaction for workspace read/run outputs: catches real
# secret patterns and secret assignments without mangling ordinary Python code.
_PRIVATE_KEY_BEGIN = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----", re.IGNORECASE)
_PRIVATE_KEY_END = re.compile(r"-----END [A-Z ]*PRIVATE KEY-----", re.IGNORECASE)
_SECRET_ASSIGNMENT = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_.-]*)\s*[:=]")
_SECRET_KEY_TOKENS = (
    "api_key", "access_key", "private_key", "secret_key",
    "client_secret", "password", "passwd", "authorization",
)
_SECRET_KEY_EXACT = frozenset({
    "secret", "token", "access_token", "refresh_token", "api_token", "bearer_token",
})
_SECRET_INLINE = re.compile(
    r"(?i)(?:bearer\s+\S+|\b(?:sk|whsec|xox[baprs]|gh[opsu])[-_]\S+|"
    r"https?://[^/\s:@]+:[^/\s@]+@\S+)"
)


# ── Time & redaction helpers ──────────────────────────────────────────────
def _now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _is_secret_key(name: str) -> bool:
    lowered = name.lower()
    if lowered in _SECRET_KEY_EXACT:
        return True
    if lowered.endswith(("_secret", "_token", "_password", "_api_key", "_private_key")):
        return True
    return any(tok in lowered for tok in _SECRET_KEY_TOKENS)


def _redact_secrets(text: str, *, max_chars: int) -> str:
    """Redact credential patterns and private-key blocks without corrupting normal code."""
    out: list[str] = []
    in_key = False
    for line in text.splitlines():
        if _PRIVATE_KEY_BEGIN.search(line):
            in_key = True
        if in_key:
            out.append("[redacted]")
            if _PRIVATE_KEY_END.search(line):
                in_key = False
            continue
        match = _SECRET_ASSIGNMENT.match(line)
        if match and _is_secret_key(match.group(1)):
            out.append("[redacted]")
            continue
        if _SECRET_INLINE.search(line):
            out.append(_SECRET_INLINE.sub("[redacted]", line))
            continue
        out.append(line)
    return "\n".join(out)[:max_chars]


def _canonical_hash(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# ── Mandate & parameter validation ────────────────────────────────────────
def _require(mandate: dict[str, Any] | None, capability: str) -> str:
    """Verify active mandate, principal identity and exact capability fail-closed."""
    if not isinstance(mandate, dict):
        raise OperationRefused("no active mandate", code="DENIED")
    if "state" in mandate and str(mandate.get("state") or "").strip().lower() != "active":
        raise OperationRefused("mandate is not active", code="DENIED")
    principal = str(mandate.get("principal_id") or "").strip()
    if not principal or len(principal) > 120 or "\x00" in principal:
        raise OperationRefused("missing verified principal_id", code="DENIED")
    caps = frozenset(str(c) for c in (mandate.get("capabilities") or ()))
    if "*" not in caps and capability not in caps:
        raise OperationRefused(f"missing capability {capability}", code="DENIED")
    return principal


def _ensure_params(params: Any) -> dict[str, Any]:
    if params is None:
        return {}
    if not isinstance(params, dict):
        raise OperationRefused("params must be an object", code="INVALID_PARAMS")
    return params


def _parse_workspace_id(params: dict[str, Any], *, required: bool = True) -> str:
    raw = params.get("workspace_id")
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        if required:
            raise OperationRefused("workspace_id is required", code="INVALID_PARAMS")
        return ""
    if not isinstance(raw, str):
        raise OperationRefused("workspace_id must be a string", code="INVALID_PARAMS")
    value = raw.strip()
    if not _SAFE_WORKSPACE_ID_RE.fullmatch(value):
        raise OperationRefused("invalid workspace_id: must match ^[a-z0-9][a-z0-9_-]{0,63}$", code="INVALID_PARAMS")
    return value


def _parse_artifact_id(raw: Any, *, field: str, prefix: str) -> str:
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return f"{prefix}-{uuid.uuid4().hex[:12]}"
    if not isinstance(raw, str):
        raise OperationRefused(f"{field} must be a string", code="INVALID_PARAMS")
    value = raw.strip()
    if not _SAFE_ARTIFACT_ID_RE.fullmatch(value):
        raise OperationRefused(f"invalid {field}", code="INVALID_PARAMS")
    return value


def _parse_optional_text(params: dict[str, Any], key: str, *, max_len: int) -> str:
    raw = params.get(key)
    if raw is None:
        return ""
    if not isinstance(raw, str):
        raise OperationRefused(f"{key} must be a string", code="INVALID_PARAMS")
    if "\x00" in raw:
        raise OperationRefused(f"invalid {key}", code="INVALID_PARAMS")
    value = raw.strip()
    if len(value) > max_len:
        raise OperationRefused(f"{key} exceeds {max_len} characters", code="INVALID_PARAMS")
    return value


def _parse_revision(params: dict[str, Any], *, required: bool = False) -> str:
    raw = params.get("base_revision")
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        if required:
            raise OperationRefused("base_revision is required", code="INVALID_PARAMS")
        return ""
    if not isinstance(raw, str):
        raise OperationRefused("base_revision must be a string", code="INVALID_PARAMS")
    value = raw.strip()
    if ".." in value or not _SAFE_REVISION_RE.fullmatch(value):
        raise OperationRefused("invalid base_revision", code="INVALID_PARAMS")
    return value


def _parse_int(params: dict[str, Any], key: str, *, default: int, minimum: int, maximum: int) -> int:
    raw = params.get(key, default)
    if raw is None:
        return default
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise OperationRefused(f"{key} must be an integer", code="INVALID_PARAMS")
    if raw < minimum or raw > maximum:
        raise OperationRefused(f"{key} must be between {minimum} and {maximum}", code="INVALID_PARAMS")
    return raw


# ── Hard path & principal isolation boundary ──────────────────────────────
def _principal_dirname(principal: str) -> str:
    """Collision-free directory name for one verified principal."""
    slug = re.sub(r"[^a-z0-9]+", "-", principal.lower()).strip("-")[:32] or "principal"
    digest = hashlib.sha256(principal.encode("utf-8")).hexdigest()[:16]
    return f"{slug}-{digest}"


def _workspaces_base_root() -> Path:
    """Return resolved WORKSPACES_ROOT after verifying it never overlaps REPOSITORY_ROOT."""
    base = Path(WORKSPACES_ROOT).expanduser().resolve()
    repo = Path(REPOSITORY_ROOT).resolve()
    if base == repo or repo in base.parents or base in repo.parents:
        raise OperationRefused("workspace root must never overlap the authoritative repository", code="DENIED")
    return base


def _principal_root(principal: str, *, create: bool = False) -> Path:
    base = _workspaces_base_root()
    if create:
        base.mkdir(parents=True, exist_ok=True)
        os.chmod(base, stat.S_IRWXU)
    p_dir = base / _principal_dirname(principal)
    if p_dir.is_symlink():
        raise OperationRefused("principal workspace root must not be a symlink", code="DENIED")
    if create:
        p_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(p_dir, stat.S_IRWXU)
    return p_dir


def _workspace_dir(principal: str, workspace_id: str, *, must_exist: bool = True) -> Path:
    p_root = _principal_root(principal, create=False)
    ws_dir = p_root / workspace_id
    if ws_dir.is_symlink():
        raise OperationRefused("workspace root must not be a symlink", code="DENIED")
    if must_exist:
        if not ws_dir.is_dir():
            raise OperationRefused("workspace not found", code="NOT_FOUND")
        resolved = ws_dir.resolve()
        try:
            resolved.relative_to(p_root.resolve())
        except ValueError as exc:
            raise OperationRefused("workspace resolves outside principal root", code="DENIED") from exc
        return resolved
    return ws_dir


def _is_refused_filename(name: str) -> bool:
    """Refuse credential-style filenames inside the workspace."""
    lowered = name.lower()
    return lowered.startswith(".env") or lowered.endswith((".key", ".pem"))


def _resolve_workspace_path(
    ws_root: Path,
    raw_path: Any,
    *,
    must_exist: bool = False,
    allow_root: bool = False,
    allow_dir: bool = False,
    refuse_metadata: bool = True,
) -> tuple[Path, PurePosixPath]:
    """Resolve one caller-supplied relative path strictly inside ``ws_root``.

    Rejects:
    - non-strings, NUL bytes, control chars, backslashes, oversized paths;
    - absolute paths (leading ``/``, Windows drive prefixes) before joining;
    - any ``..`` or ``.git`` path component before joining;
    - credential-style filenames (``.env*``, ``*.key``, ``*.pem``);
    - any symlink anywhere along the path chain (including dangling symlinks);
    - any resolved path outside ``ws_root.resolve()``;
    - the internal metadata file ``.workspace.json`` when ``refuse_metadata=True``.
    """
    ws_real = ws_root.resolve()
    if raw_path is None:
        if allow_root:
            return ws_real, PurePosixPath(".")
        raise OperationRefused("path is required", code="INVALID_PARAMS")
    if not isinstance(raw_path, str):
        raise OperationRefused("path must be a string", code="INVALID_PARAMS")
    if "\x00" in raw_path or "\n" in raw_path or "\r" in raw_path:
        raise OperationRefused("invalid control character in path", code="DENIED")
    if "\\" in raw_path:
        raise OperationRefused("backslashes are forbidden in workspace paths", code="DENIED")
    cleaned = raw_path.strip()
    if len(cleaned) > MAX_PATH_LEN:
        raise OperationRefused(f"path exceeds {MAX_PATH_LEN} characters", code="INVALID_PARAMS")
    if not cleaned or cleaned == ".":
        if allow_root:
            return ws_real, PurePosixPath(".")
        raise OperationRefused("path is required", code="INVALID_PARAMS")

    # Explicit rejection of absolute paths BEFORE joining with ws_root.
    if cleaned.startswith("/") or Path(cleaned).is_absolute():
        raise OperationRefused("absolute paths are forbidden outside workspace root", code="DENIED")
    first_seg = cleaned.split("/", 1)[0]
    if ":" in first_seg:
        raise OperationRefused("drive-prefixed paths are forbidden", code="DENIED")

    raw_segments = cleaned.split("/")
    parts: list[str] = []
    for seg in raw_segments:
        if seg in ("", "."):
            continue
        if seg == "..":
            raise OperationRefused("path traversal ('..') is forbidden", code="DENIED")
        if seg.lower() == ".git":
            raise OperationRefused("'.git' paths are forbidden in workspace", code="DENIED")
        parts.append(seg)

    if not parts:
        if allow_root:
            return ws_real, PurePosixPath(".")
        raise OperationRefused("path must name a file inside workspace", code="INVALID_PARAMS")

    if refuse_metadata and parts == [METADATA_FILENAME]:
        raise OperationRefused("workspace metadata file is protected", code="DENIED")
    if any(_is_refused_filename(seg) for seg in parts):
        raise OperationRefused("credential-style filenames are refused in workspace", code="DENIED")

    # Walk component-by-component to catch ANY symlink (including dangling ones).
    current = ws_real
    for seg in parts:
        current = current / seg
        if current.is_symlink():
            raise OperationRefused("symlinks are forbidden in workspace paths", code="DENIED")

    resolved = current.resolve(strict=False)
    try:
        rel = resolved.relative_to(ws_real)
    except ValueError as exc:
        raise OperationRefused("path resolves outside workspace root", code="DENIED") from exc

    if must_exist:
        try:
            st = os.lstat(resolved)
        except FileNotFoundError as exc:
            raise OperationRefused("workspace path does not exist", code="NOT_FOUND") from exc
        if stat.S_ISLNK(st.st_mode):
            raise OperationRefused("symlinks are forbidden in workspace paths", code="DENIED")
        if stat.S_ISDIR(st.st_mode):
            if not allow_dir:
                raise OperationRefused("workspace path is a directory, not a file", code="DENIED")
        elif not stat.S_ISREG(st.st_mode):
            raise OperationRefused("special files are forbidden in workspace", code="DENIED")

    return resolved, PurePosixPath(*rel.parts) if rel.parts else PurePosixPath(".")


def _workspace_stats(ws_root: Path, *, include_snapshots: bool = False) -> tuple[int, int]:
    """Return ``(file_count, total_bytes)`` inside ``ws_root`` without following symlinks.

    ``snapshots/`` is excluded by default. A snapshot is a read-only reference to a
    commit, not the principal's own files, and it has its own limits
    (``MAX_SNAPSHOT_FILES``/``MAX_SNAPSHOT_BYTES``). Counting it here made the two
    quotas disagree: a legal snapshot could push the workspace over
    ``MAX_WORKSPACE_BYTES`` and block every later ``workspace.write``.
    """
    files = 0
    total_bytes = 0
    ws_real = ws_root.resolve()
    for current, dirs, filenames in os.walk(ws_root, followlinks=False):
        current_path = Path(current)
        if not include_snapshots and current_path.resolve() == ws_real:
            dirs[:] = [d for d in dirs if d != SNAPSHOT_DIRNAME]
        for name in filenames:
            if name == METADATA_FILENAME and current_path.resolve() == ws_real:
                continue
            child = current_path / name
            try:
                st = os.lstat(child)
            except OSError:  # forsvandt mellem listning og stat: spring over, optællingen er bedst-mulig
                continue
            if stat.S_ISREG(st.st_mode):
                files += 1
                total_bytes += st.st_size
    return files, total_bytes


def _ensure_parent_dirs(ws_root: Path, target: Path) -> None:
    """Create missing parent directories inside ``ws_root`` mode 0700 without traversing symlinks."""
    ws_real = ws_root.resolve()
    rel_parent = target.parent.relative_to(ws_real)
    current = ws_real
    for seg in rel_parent.parts:
        current = current / seg
        if current.is_symlink():
            raise OperationRefused("symlinks are forbidden in workspace paths", code="DENIED")
        if not current.exists():
            current.mkdir(mode=stat.S_IRWXU)
            os.chmod(current, stat.S_IRWXU)
        elif not current.is_dir():
            raise OperationRefused("parent path component is not a directory", code="DENIED")


def _open_nofollow(target: Path, flags: int, mode: int = 0o600) -> int:
    """Open a file descriptor with ``O_NOFOLLOW``, turning ``ELOOP`` into ``OperationRefused``."""
    try:
        return os.open(target, flags | os.O_NOFOLLOW, mode)
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            raise OperationRefused("symlinks are forbidden in workspace paths", code="DENIED") from exc
        raise


def _write_file_secure(
    ws_root: Path, target: Path, data: bytes, *, overwrite: bool = True, enforce_quota: bool = True,
) -> dict[str, Any]:
    """Write ``data`` to ``target`` mode 0600 with ``O_NOFOLLOW`` and read-back verification."""
    if len(data) > MAX_FILE_BYTES:
        raise OperationRefused(f"file exceeds {MAX_FILE_BYTES} bytes limit", code="LIMIT_EXCEEDED")
    existed = False
    old_size = 0
    try:
        st = os.lstat(target)
    except FileNotFoundError:
        st = None
    if st is not None:
        if stat.S_ISLNK(st.st_mode):
            raise OperationRefused("symlinks are forbidden in workspace paths", code="DENIED")
        if stat.S_ISDIR(st.st_mode):
            raise OperationRefused("cannot overwrite a directory", code="DENIED")
        if not stat.S_ISREG(st.st_mode):
            raise OperationRefused("cannot overwrite a special file in workspace", code="DENIED")
        if not overwrite:
            raise OperationRefused("file already exists", code="ALREADY_EXISTS")
        existed = True
        old_size = st.st_size

    if enforce_quota:
        file_count, total_bytes = _workspace_stats(ws_root)
        if not existed and file_count >= MAX_FILES_PER_WORKSPACE:
            raise OperationRefused(f"workspace file limit ({MAX_FILES_PER_WORKSPACE}) reached", code="LIMIT_EXCEEDED")
        if total_bytes - old_size + len(data) > MAX_WORKSPACE_BYTES:
            raise OperationRefused(f"workspace size limit ({MAX_WORKSPACE_BYTES} bytes) exceeded", code="LIMIT_EXCEEDED")

    _ensure_parent_dirs(ws_root, target)
    fd = _open_nofollow(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, stat.S_IRUSR | stat.S_IWUSR)
    fd_owned = True
    try:
        os.fchmod(fd, stat.S_IRUSR | stat.S_IWUSR)
        handle = os.fdopen(fd, "wb")
        fd_owned = False
        with handle:
            handle.write(data)
    except Exception:
        if fd_owned:
            os.close(fd)
        raise

    # Disk read-back proof (no symlink traversal).
    rfd = _open_nofollow(target, os.O_RDONLY)
    rfd_owned = True
    try:
        rhandle = os.fdopen(rfd, "rb")
        rfd_owned = False
        with rhandle:
            readback_bytes = rhandle.read(MAX_FILE_BYTES + 1)
    except Exception:
        if rfd_owned:
            os.close(rfd)
        raise
    digest = hashlib.sha256(readback_bytes).hexdigest()
    _, new_total_bytes = _workspace_stats(ws_root)
    return {
        "bytes": len(readback_bytes), "sha256": digest,
        "readback": readback_bytes == data, "workspace_bytes": new_total_bytes,
    }


def _read_metadata(ws_root: Path) -> dict[str, Any]:
    meta_path = ws_root / METADATA_FILENAME
    if meta_path.is_symlink() or not meta_path.is_file():
        return {}
    try:
        fd = os.open(meta_path, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, "r", encoding="utf-8") as handle:
            loaded = json.load(handle)
        return loaded if isinstance(loaded, dict) else {}
    except (OSError, ValueError):  # ulæselig eller korrupt metadata betyder "ingen metadata", ikke et fejlet kald
        return {}


# ── Operation handlers ────────────────────────────────────────────────────
def workspace_create(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    """Create a dedicated, isolated workspace directory for the verified principal."""
    principal = _require(mandate, CAP_WRITE)
    p = _ensure_params(params)
    workspace_id = _parse_workspace_id(p, required=True)
    purpose = _parse_optional_text(p, "purpose", max_len=MAX_PURPOSE_LEN)
    base_revision = _parse_revision(p, required=False)
    exist_ok = p.get("exist_ok", False)
    if not isinstance(exist_ok, bool):
        raise OperationRefused("exist_ok must be a boolean", code="INVALID_PARAMS")

    p_root = _principal_root(principal, create=True)
    ws_dir = p_root / workspace_id
    if ws_dir.is_symlink():
        raise OperationRefused("workspace root must not be a symlink", code="DENIED")
    if ws_dir.exists():
        if not exist_ok:
            raise OperationRefused("workspace already exists", code="ALREADY_EXISTS")
        meta = _read_metadata(ws_dir)
        return {
            "workspace_id": workspace_id, "created": False,
            "purpose": str(meta.get("purpose") or ""), "base_revision": str(meta.get("base_revision") or ""),
            "created_at": str(meta.get("created_at") or ""), "directories": list(STANDARD_DIRS),
        }

    existing = [d for d in p_root.iterdir()
                if d.is_dir() and not d.is_symlink() and _SAFE_WORKSPACE_ID_RE.fullmatch(d.name)]
    if len(existing) >= MAX_WORKSPACES_PER_PRINCIPAL:
        raise OperationRefused(f"maximum workspaces per principal ({MAX_WORKSPACES_PER_PRINCIPAL}) reached",
                               code="LIMIT_EXCEEDED")

    ws_dir.mkdir(mode=stat.S_IRWXU)
    os.chmod(ws_dir, stat.S_IRWXU)
    for sub in STANDARD_DIRS:
        sub_path = ws_dir / sub
        sub_path.mkdir(mode=stat.S_IRWXU, exist_ok=True)
        os.chmod(sub_path, stat.S_IRWXU)

    created_at = _now_iso()
    meta = {
        "schema_version": 1, "workspace_id": workspace_id, "principal_id": principal,
        "purpose": purpose, "base_revision": base_revision, "created_at": created_at,
    }
    meta_bytes = json.dumps(meta, ensure_ascii=False, indent=2).encode("utf-8")
    _write_file_secure(ws_dir, ws_dir / METADATA_FILENAME, meta_bytes, overwrite=True, enforce_quota=False)
    return {
        "workspace_id": workspace_id, "created": True, "purpose": purpose,
        "base_revision": base_revision, "created_at": created_at, "directories": list(STANDARD_DIRS),
    }


def workspace_list(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    """List the principal's own workspaces, or the entries inside one workspace."""
    principal = _require(mandate, CAP_READ)
    p = _ensure_params(params)
    workspace_id = _parse_workspace_id(p, required=False)

    if not workspace_id:
        p_root = _principal_root(principal, create=False)
        if not p_root.is_dir():
            return {"workspaces": [], "total": 0}
        workspaces: list[dict[str, Any]] = []
        for entry in sorted(p_root.iterdir(), key=lambda x: x.name):
            if entry.is_symlink() or not entry.is_dir():
                continue
            if not _SAFE_WORKSPACE_ID_RE.fullmatch(entry.name):
                continue
            meta = _read_metadata(entry)
            file_count, size_bytes = _workspace_stats(entry)
            workspaces.append({
                "workspace_id": entry.name, "purpose": str(meta.get("purpose") or ""),
                "base_revision": str(meta.get("base_revision") or ""),
                "created_at": str(meta.get("created_at") or ""),
                "file_count": file_count, "size_bytes": size_bytes,
            })
        return {"workspaces": workspaces, "total": len(workspaces)}

    ws_root = _workspace_dir(principal, workspace_id, must_exist=True)
    base, base_rel = _resolve_workspace_path(ws_root, p.get("path"), must_exist=True, allow_root=True, allow_dir=True)
    depth = _parse_int(p, "depth", default=3, minimum=0, maximum=MAX_LIST_DEPTH)

    ws_real = ws_root.resolve()
    base_depth = len(base.relative_to(ws_real).parts)
    entries: list[dict[str, Any]] = []
    truncated = False

    for current, directories, filenames in os.walk(base, followlinks=False):
        current_path = Path(current)
        current_depth = len(current_path.relative_to(ws_real).parts) - base_depth
        if current_depth >= depth:
            directories[:] = []

        safe_dirs: list[str] = []
        for name in sorted(directories):
            if name.lower() == ".git":
                continue
            child = current_path / name
            if child.is_symlink():
                continue
            try:
                rel = child.resolve().relative_to(ws_real)
            except ValueError:
                # Uden for roden (fx et symlink der peger ud): posten filtreres
                # væk fra listen. Det er formålet med loopen, ikke en fejl.
                continue
            safe_dirs.append(name)
            if len(entries) >= MAX_LIST_ENTRIES:
                truncated = True
                break
            entries.append({"path": rel.as_posix(), "type": "directory"})
        directories[:] = safe_dirs
        if truncated:
            break

        for name in sorted(filenames):
            if name == METADATA_FILENAME and current_path.resolve() == ws_real:
                continue
            if _is_refused_filename(name):
                continue
            child = current_path / name
            if child.is_symlink():
                continue
            try:
                st = os.lstat(child)
                if not stat.S_ISREG(st.st_mode):
                    continue
                rel = child.resolve().relative_to(ws_real)
            except (OSError, ValueError):
                # Filen kan vaere forsvundet eller utjekkelig under listningen;
                # den springes over saa resten af listen stadig leveres.
                continue
            if len(entries) >= MAX_LIST_ENTRIES:
                truncated = True
                break
            entries.append({"path": rel.as_posix(), "type": "file", "size_bytes": st.st_size})
        if truncated:
            break

    return {"workspace_id": workspace_id, "path": base_rel.as_posix(), "entries": entries, "truncated": truncated}


def workspace_read(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    """Read one regular file (or line range) from the principal's own workspace."""
    principal = _require(mandate, CAP_READ)
    p = _ensure_params(params)
    workspace_id = _parse_workspace_id(p, required=True)
    ws_root = _workspace_dir(principal, workspace_id, must_exist=True)
    target, rel = _resolve_workspace_path(ws_root, p.get("path"), must_exist=True, allow_root=False, allow_dir=False)

    start = _parse_int(p, "start", default=1, minimum=1, maximum=1_000_000)
    requested_end = _parse_int(p, "end", default=start + MAX_READ_LINES - 1, minimum=1, maximum=1_000_000)
    if requested_end < start:
        raise OperationRefused("end must not precede start", code="INVALID_PARAMS")
    end = min(requested_end, start + MAX_READ_LINES - 1)

    fd = _open_nofollow(target, os.O_RDONLY | os.O_NONBLOCK)
    fd_owned = True
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise OperationRefused("workspace path is not a regular file", code="DENIED")
        if st.st_size > MAX_FILE_BYTES:
            raise OperationRefused(f"file exceeds {MAX_FILE_BYTES} bytes read limit", code="LIMIT_EXCEEDED")
        handle = os.fdopen(fd, "rb")
        fd_owned = False
        with handle:
            raw_bytes = handle.read(MAX_FILE_BYTES + 1)
    except Exception:
        if fd_owned:
            os.close(fd)
        raise

    if b"\x00" in raw_bytes:
        raise OperationRefused("binary files cannot be read as text", code="DENIED")

    text = raw_bytes.decode("utf-8", errors="replace")
    all_lines = text.splitlines()
    selected = all_lines[start - 1 : end]
    joined = "\n".join(selected)
    content = _redact_secrets(joined, max_chars=MAX_READ_CHARS)
    return {
        "workspace_id": workspace_id, "path": rel.as_posix(), "start": start,
        "end": min(end, start + len(selected) - 1) if selected else start - 1,
        "content": content, "sha256": hashlib.sha256(raw_bytes).hexdigest(),
        "size_bytes": len(raw_bytes), "truncated": len(joined) > MAX_READ_CHARS or requested_end > end,
    }


def workspace_write(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    """Create or edit a working file strictly inside the principal's own workspace."""
    principal = _require(mandate, CAP_WRITE)
    p = _ensure_params(params)
    workspace_id = _parse_workspace_id(p, required=True)
    ws_root = _workspace_dir(principal, workspace_id, must_exist=True)
    target, rel = _resolve_workspace_path(ws_root, p.get("path"), must_exist=False, allow_root=False, allow_dir=False)

    content = p.get("content")
    if not isinstance(content, str):
        raise OperationRefused("content must be a string", code="INVALID_PARAMS")
    if "\x00" in content:
        raise OperationRefused("NUL bytes are not allowed in text workspace files", code="INVALID_PARAMS")
    overwrite = p.get("overwrite", True)
    if not isinstance(overwrite, bool):
        raise OperationRefused("overwrite must be a boolean", code="INVALID_PARAMS")

    proof = _write_file_secure(ws_root, target, content.encode("utf-8"), overwrite=overwrite, enforce_quota=True)
    return {"workspace_id": workspace_id, "path": rel.as_posix(), **proof}


def workspace_delete(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    """Delete ONE regular file owned by the calling principal inside its own workspace."""
    principal = _require(mandate, CAP_WRITE)
    p = _ensure_params(params)
    workspace_id = _parse_workspace_id(p, required=True)
    ws_root = _workspace_dir(principal, workspace_id, must_exist=True)
    target, rel = _resolve_workspace_path(
        ws_root, p.get("path"), must_exist=True, allow_root=False, allow_dir=False, refuse_metadata=True
    )

    # Final lstat check directly before unlink: regular file only, never symlink or directory.
    st = os.lstat(target)
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
        raise OperationRefused("only regular workspace files may be deleted", code="DENIED")
    target.unlink()
    return {"workspace_id": workspace_id, "path": rel.as_posix(), "deleted": True}


def workspace_remove(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    """Remove a directory tree inside the principal's OWN workspace, with a receipt.

    Without ``path`` the whole workspace is removed (frees a slot under
    ``MAX_WORKSPACES_PER_PRINCIPAL``); with ``path`` only that subdirectory
    (e.g. ``snapshots`` or ``snapshots/<commit>``). ``confirm`` must equal the
    workspace_id exactly. The tree is pre-scanned with ``os.lstat`` and the whole
    call is refused, before anything is deleted, if it contains a symlink or a
    special file. Deletion uses unlink/rmdir only, never following links.
    """
    principal = _require(mandate, CAP_WRITE)
    p = _ensure_params(params)
    workspace_id = _parse_workspace_id(p, required=True)
    confirm = p.get("confirm")
    if not isinstance(confirm, str) or not confirm or confirm != workspace_id:
        raise OperationRefused("confirm must equal workspace_id exactly; nothing was removed", code="INVALID_PARAMS")
    ws_root = _workspace_dir(principal, workspace_id, must_exist=True)
    p_root_real = _principal_root(principal, create=False).resolve()
    if p.get("path") is None:
        target, rel = ws_root, PurePosixPath(".")
    else:
        target, rel = _resolve_workspace_path(
            ws_root, p.get("path"), must_exist=True, allow_root=False, allow_dir=True, refuse_metadata=True
        )
    try:
        target.relative_to(p_root_real)
    except ValueError as exc:
        raise OperationRefused("remove target resolves outside principal root", code="DENIED") from exc
    st = os.lstat(target)
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
        raise OperationRefused("only directories may be removed; use workspace.delete for files", code="DENIED")

    # Pre-scan: refuse the whole call before deleting anything if the tree holds links/special files.
    files = 0
    total_bytes = 0
    dirs_seen = 1
    for current, dirnames, filenames in os.walk(target, followlinks=False):
        for name in dirnames:
            dst = os.lstat(os.path.join(current, name))
            if not stat.S_ISDIR(dst.st_mode):
                raise OperationRefused("tree contains a symlink; nothing was removed", code="DENIED")
            dirs_seen += 1
        for name in filenames:
            fst = os.lstat(os.path.join(current, name))
            if not stat.S_ISREG(fst.st_mode):
                raise OperationRefused("tree contains a symlink or special file; nothing was removed", code="DENIED")
            files += 1
            total_bytes += fst.st_size

    for current, dirnames, filenames in os.walk(target, topdown=False, followlinks=False):
        for name in filenames:
            os.unlink(os.path.join(current, name))
        os.rmdir(current)
    return {
        "workspace_id": workspace_id,
        "path": rel.as_posix(),
        "removed": not target.exists(),
        "workspace_removed": rel.as_posix() == ".",
        "files_removed": files,
        "bytes_removed": total_bytes,
        "dirs_removed": dirs_seen,
    }


def workspace_run(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    """Run authorised test code in an isolated bubblewrap sandbox (fail-closed).

    No shell strings and no arbitrary command arguments are accepted. Only two
    fixed runners are permitted — ``pytest`` and isolated ``python -I`` —
    against a validated target inside the caller's own workspace. The workspace
    is mounted as ``/work``; Jarvis' repository, ``~/.jarvis-v2`` credentials,
    and network access are completely absent from the sandbox namespace.
    """
    principal = _require(mandate, CAP_RUN)
    p = _ensure_params(params)
    workspace_id = _parse_workspace_id(p, required=True)
    ws_root = _workspace_dir(principal, workspace_id, must_exist=True)

    runner = str(p.get("runner") or "").strip().lower()
    if runner not in _ALLOWED_RUNNERS:
        raise OperationRefused(f"runner must be one of {sorted(_ALLOWED_RUNNERS)}", code="INVALID_PARAMS")

    target, rel = _resolve_workspace_path(
        ws_root, p.get("target"), must_exist=True,
        allow_root=(runner == "pytest"), allow_dir=(runner == "pytest"),
    )
    if runner == "python":
        if not target.is_file() or target.suffix != ".py":
            raise OperationRefused("python runner requires an existing .py file in workspace", code="DENIED")
    elif target.is_file() and target.suffix != ".py":
        raise OperationRefused("pytest target file must end with .py", code="DENIED")

    timeout_s = _parse_int(p, "timeout_s", default=DEFAULT_RUN_TIMEOUT_S, minimum=1, maximum=MAX_RUN_TIMEOUT_S)
    maxfail = _parse_int(p, "maxfail", default=5, minimum=1, maximum=MAX_MAXFAIL)

    _, current_bytes = _workspace_stats(ws_root)
    if current_bytes > MAX_WORKSPACE_BYTES:
        raise OperationRefused("workspace is over size quota", code="LIMIT_EXCEEDED")

    sandbox_target = "/work" if rel.as_posix() == "." else f"/work/{rel.as_posix()}"
    if runner == "pytest":
        command = [
            sys.executable, "-m", "pytest", "-q", "--no-header", "--tb=short",
            f"--maxfail={maxfail}", "-o", "cache_dir=/tmp/pytest_cache", sandbox_target,
        ]
    else:
        command = [sys.executable, "-I", sandbox_target]

    meta_file = ws_root / METADATA_FILENAME
    ro_mounts: list[tuple[str, str, str]] = (
        [("ro", str(meta_file), f"/work/{METADATA_FILENAME}")]
        if meta_file.is_file() and not meta_file.is_symlink() else []
    )

    t0 = time.monotonic()
    try:
        proc = sb.spawn_in_sandbox(
            command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, worker_files={},
            rw_binds={str(ws_root): "/work"}, mounts=ro_mounts or None, chdir="/work",
            extra_env={"PYTHONPATH": "/work"}, address_space=SANDBOX_ADDRESS_SPACE,
            cpu_seconds=timeout_s + 5, file_size=SANDBOX_FILE_SIZE, pids_limit=SANDBOX_PIDS_LIMIT,
        )
    except sb.SandboxUnavailable as exc:
        raise OperationRefused(f"sandbox unavailable: {exc}", code="SANDBOX_UNAVAILABLE") from exc

    timed_out = False
    try:
        out_bytes, err_bytes = proc.communicate(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            # Processen er allerede vaek — praecis det vi ville opnaa.
            pass
        out_bytes, err_bytes = proc.communicate(timeout=5)
    finally:
        if proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                # Samme som ovenfor: den er allerede doed.
                pass
            proc.wait(timeout=5)

    duration_ms = int((time.monotonic() - t0) * 1000)
    raw_out = out_bytes.decode("utf-8", errors="replace")
    raw_err = err_bytes.decode("utf-8", errors="replace")
    stdout = _redact_secrets(raw_out, max_chars=MAX_RUN_OUTPUT_CHARS)
    stderr = _redact_secrets(raw_err, max_chars=MAX_RUN_OUTPUT_CHARS)
    truncated = len(raw_out) > MAX_RUN_OUTPUT_CHARS or len(raw_err) > MAX_RUN_OUTPUT_CHARS

    run_id = f"run-{uuid.uuid4().hex[:12]}"
    artifact_rel = PurePosixPath("artifacts") / "runs" / f"{run_id}.json"
    artifact_target, _ = _resolve_workspace_path(
        ws_root, artifact_rel.as_posix(), must_exist=False, allow_root=False, allow_dir=False
    )
    record = {
        "run_id": run_id, "workspace_id": workspace_id, "principal_id": principal,
        "runner": runner, "target": rel.as_posix(), "exit_code": proc.returncode,
        "timed_out": timed_out, "duration_ms": duration_ms, "stdout": stdout,
        "stderr": stderr, "truncated": truncated, "sandbox": "bwrap", "created_at": _now_iso(),
    }
    _write_file_secure(
        ws_root, artifact_target, json.dumps(record, ensure_ascii=False, indent=2).encode("utf-8"),
        overwrite=True, enforce_quota=True,
    )
    return {
        "run_id": run_id, "workspace_id": workspace_id, "runner": runner, "target": rel.as_posix(),
        "exit_code": proc.returncode, "timed_out": timed_out, "duration_ms": duration_ms,
        "stdout": stdout, "stderr": stderr, "truncated": truncated,
        "artifact_path": artifact_rel.as_posix(), "sandbox": "bwrap",
    }


def workspace_report(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    """Produce and preserve a structured report artifact inside the principal's workspace."""
    principal = _require(mandate, CAP_WRITE)
    p = _ensure_params(params)
    workspace_id = _parse_workspace_id(p, required=True)
    ws_root = _workspace_dir(principal, workspace_id, must_exist=True)

    title = _parse_optional_text(p, "title", max_len=MAX_TITLE_LEN)
    if not title:
        raise OperationRefused("title is required", code="INVALID_PARAMS")
    body = p.get("body")
    if not isinstance(body, str) or not body.strip():
        raise OperationRefused("body is required", code="INVALID_PARAMS")
    if "\x00" in body:
        raise OperationRefused("NUL bytes are forbidden in report body", code="INVALID_PARAMS")

    report_id = _parse_artifact_id(p.get("report_id"), field="report_id", prefix="rep")
    run_id = _parse_optional_text(p, "run_id", max_len=64)
    if run_id and not _SAFE_ARTIFACT_ID_RE.fullmatch(run_id):
        raise OperationRefused("invalid run_id", code="INVALID_PARAMS")
    base_revision = _parse_revision(p, required=False)

    raw_refs = p.get("artifact_refs") or []
    if not isinstance(raw_refs, list) or len(raw_refs) > MAX_ARTIFACT_REFS:
        raise OperationRefused(f"artifact_refs must be a list of at most {MAX_ARTIFACT_REFS} paths",
                               code="INVALID_PARAMS")
    validated_refs: list[str] = []
    for ref in raw_refs:
        _, rel_ref = _resolve_workspace_path(ws_root, ref, must_exist=True, allow_root=False, allow_dir=False)
        validated_refs.append(rel_ref.as_posix())

    created_at = _now_iso()
    md_lines = [f"# {title}", "", f"- report_id: `{report_id}`",
                f"- workspace_id: `{workspace_id}`", f"- created_at: `{created_at}`"]
    if base_revision:
        md_lines.append(f"- base_revision: `{base_revision}`")
    if run_id:
        md_lines.append(f"- run_id: `{run_id}`")
    if validated_refs:
        md_lines.append(f"- artifact_refs: {', '.join(f'`{r}`' for r in validated_refs)}")
    md_lines.extend(["", body.rstrip(), ""])
    md_bytes = "\n".join(md_lines).encode("utf-8")

    report_rel = PurePosixPath("reports") / f"{report_id}.md"
    manifest_rel = PurePosixPath("reports") / f"{report_id}.json"
    report_target, _ = _resolve_workspace_path(ws_root, report_rel.as_posix(), must_exist=False)
    manifest_target, _ = _resolve_workspace_path(ws_root, manifest_rel.as_posix(), must_exist=False)

    proof = _write_file_secure(ws_root, report_target, md_bytes, overwrite=True, enforce_quota=True)
    manifest = {
        "report_id": report_id, "workspace_id": workspace_id, "principal_id": principal,
        "title": title, "base_revision": base_revision, "run_id": run_id,
        "artifact_refs": validated_refs, "report_path": report_rel.as_posix(),
        "sha256": proof["sha256"], "bytes": proof["bytes"], "created_at": created_at,
    }
    _write_file_secure(
        ws_root, manifest_target, json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"),
        overwrite=True, enforce_quota=True,
    )
    return {
        "report_id": report_id, "workspace_id": workspace_id,
        "report_path": report_rel.as_posix(), "manifest_path": manifest_rel.as_posix(),
        "sha256": proof["sha256"], "bytes": proof["bytes"], "artifact_refs": validated_refs,
    }


def workspace_patch_proposal(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    """Produce a version-bound patch proposal artifact inside the principal's workspace.

    Writes ONLY diff and manifest artifacts inside the caller's own workspace.
    Never modifies Jarvis' authoritative repository and never merges changes.
    """
    principal = _require(mandate, CAP_WRITE)
    p = _ensure_params(params)
    workspace_id = _parse_workspace_id(p, required=True)
    ws_root = _workspace_dir(principal, workspace_id, must_exist=True)

    title = _parse_optional_text(p, "title", max_len=MAX_TITLE_LEN)
    if not title:
        raise OperationRefused("title is required", code="INVALID_PARAMS")
    summary = _parse_optional_text(p, "summary", max_len=MAX_SUMMARY_LEN)
    if not summary:
        raise OperationRefused("summary is required", code="INVALID_PARAMS")
    base_revision = _parse_revision(p, required=True)

    diff = p.get("diff")
    if not isinstance(diff, str) or not diff.strip():
        raise OperationRefused("diff is required", code="INVALID_PARAMS")
    if "\x00" in diff:
        raise OperationRefused("NUL bytes are forbidden in diff", code="INVALID_PARAMS")

    proposal_id = _parse_artifact_id(p.get("proposal_id"), field="proposal_id", prefix="patch")
    side_task_id = _parse_optional_text(p, "side_task_id", max_len=64)
    if side_task_id and not _SAFE_ARTIFACT_ID_RE.fullmatch(side_task_id):
        raise OperationRefused("invalid side_task_id", code="INVALID_PARAMS")
    run_id = _parse_optional_text(p, "run_id", max_len=64)
    if run_id and not _SAFE_ARTIFACT_ID_RE.fullmatch(run_id):
        raise OperationRefused("invalid run_id", code="INVALID_PARAMS")

    repro_raw = p.get("reproduction_path")
    reproduction_path = ""
    if repro_raw is not None and str(repro_raw).strip():
        _, rel_repro = _resolve_workspace_path(ws_root, repro_raw, must_exist=True, allow_root=False, allow_dir=False)
        reproduction_path = rel_repro.as_posix()

    diff_rel = PurePosixPath("proposals") / f"{proposal_id}.diff"
    manifest_rel = PurePosixPath("proposals") / f"{proposal_id}.json"
    diff_target, _ = _resolve_workspace_path(ws_root, diff_rel.as_posix(), must_exist=False)
    manifest_target, _ = _resolve_workspace_path(ws_root, manifest_rel.as_posix(), must_exist=False)

    diff_bytes = (diff.rstrip("\n") + "\n").encode("utf-8")
    diff_proof = _write_file_secure(ws_root, diff_target, diff_bytes, overwrite=True, enforce_quota=True)

    canonical_payload = {
        "proposal_id": proposal_id, "principal_id": principal, "workspace_id": workspace_id,
        "base_revision": base_revision, "title": title, "summary": summary,
        "side_task_id": side_task_id, "reproduction_path": reproduction_path,
        "run_id": run_id, "diff_sha256": diff_proof["sha256"],
    }
    payload_hash = _canonical_hash(canonical_payload)
    manifest = {
        **canonical_payload, "diff_path": diff_rel.as_posix(), "diff_bytes": diff_proof["bytes"],
        "payload_hash": payload_hash, "status": "draft_artifact", "applied_to_repo": False,
        "created_at": _now_iso(),
    }
    _write_file_secure(
        ws_root, manifest_target, json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"),
        overwrite=True, enforce_quota=True,
    )
    return {
        "proposal_id": proposal_id, "workspace_id": workspace_id, "base_revision": base_revision,
        "diff_path": diff_rel.as_posix(), "manifest_path": manifest_rel.as_posix(),
        "payload_hash": payload_hash, "diff_bytes": diff_proof["bytes"],
        "status": "draft_artifact", "applied_to_repo": False,
    }


# ── Closed operation registry slice ───────────────────────────────────────
# ── Repository snapshot (§14, owner-authorised redacted export) ────────────
# A snapshot is a different object class than a working file: it is a whole
# repository tree pinned to ONE commit, so it does not count against the
# principal's working-file quota. It carries its own, tighter caps instead.
SNAPSHOT_DIRNAME = "snapshots"
# Målt 3/12-2026 mod den sporede træ (git ls-tree -r -l HEAD): 8.319 filer,
# 105,9 MiB, 13,0 KiB i gennemsnit. De gamle 2.000 filer skar 76 % af træet væk,
# og byte-loftet på 32 MiB bandt aldrig først (2.000 × 13,0 KiB ≈ 25,5 MiB) — så
# det var fil-loftet, ikke byte-loftet, der gjorde snapshottet ubrugeligt til
# gennemgang. Begge rummer nu hele træet med luft. Antallet af snapshots pr.
# workspace er begrænset, fordi snapshots ikke tæller i principalens kvote.
MAX_SNAPSHOT_FILES = 9_000
MAX_SNAPSHOT_BYTES = 128 * 1024 * 1024
MAX_SNAPSHOTS_PER_WORKSPACE = 4
SNAPSHOT_GIT_TIMEOUT_S = 120
_SNAPSHOT_REFUSED_SUFFIXES = (
    ".pem", ".key", ".p12", ".pfx", ".jks", ".keystore", ".enc", ".age", ".gpg",
    ".kdbx", ".sqlite", ".db", ".pcap", ".ovpn", ".ppk",
)
_SNAPSHOT_REFUSED_BASENAMES = frozenset({
    ".netrc", ".pgpass", ".htpasswd", "id_rsa", "id_ed25519", "id_ecdsa", "id_dsa",
})
_SNAPSHOT_BINARY_PROBE = 8192


def _is_snapshot_refused_path(rel_posix: str) -> bool:
    """Credential-bearing filenames never enter a snapshot, whatever their content."""
    lowered = rel_posix.lower()
    base = lowered.rsplit("/", 1)[-1]
    if base.startswith(".env") or base in _SNAPSHOT_REFUSED_BASENAMES:
        return True
    return lowered.endswith(_SNAPSHOT_REFUSED_SUFFIXES)


def _snapshot_member_path(name: str) -> PurePosixPath:
    """Validate one ``git archive`` member name; refuse anything that could escape the root."""
    if not name or "\x00" in name or "\\" in name:
        raise OperationRefused("invalid snapshot member name", code="DENIED")
    cleaned = name.strip()
    if cleaned.startswith("/"):
        raise OperationRefused("absolute paths are forbidden in snapshots", code="DENIED")
    parts = [seg for seg in cleaned.split("/") if seg not in ("", ".")]
    if not parts:
        raise OperationRefused("empty snapshot member name", code="DENIED")
    for seg in parts:
        if seg == "..":
            raise OperationRefused("path traversal ('..') is forbidden in snapshots", code="DENIED")
        if seg.lower() == ".git":
            raise OperationRefused("'.git' paths are forbidden in snapshots", code="DENIED")
    if len(parts) > MAX_LIST_DEPTH + 6:
        raise OperationRefused("snapshot path too deep", code="LIMIT_EXCEEDED")
    return PurePosixPath(*parts)


def _resolve_repository_commit(revision: str) -> str:
    """Resolve ``revision`` to a full commit SHA in the authoritative repo (read-only).

    ``--end-of-options`` keeps a caller-supplied revision from being read as a
    git flag, and the ``^{commit}`` peel refuses tags, blobs and trees so only a
    commit can ever be exported.
    """
    repo = REPOSITORY_ROOT
    if not (repo / ".git").exists():
        raise OperationRefused("authoritative repository not available", code="UNAVAILABLE")
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "--verify", "--end-of-options", f"{revision}^{{commit}}"],
            capture_output=True, timeout=SNAPSHOT_GIT_TIMEOUT_S, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise OperationRefused("could not resolve base_revision", code="UNAVAILABLE") from exc
    sha = proc.stdout.decode("utf-8", "replace").strip()
    if proc.returncode != 0 or not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise OperationRefused("base_revision does not resolve to a commit", code="INVALID_PARAMS")
    return sha


def _export_snapshot_into(ws_root: Path, staging_root: Path, *, commit: str) -> dict[str, Any]:
    """Stream ``git archive`` for ``commit`` into ``staging_root``, filtered and redacted."""
    snap_rel = PurePosixPath(SNAPSHOT_DIRNAME) / commit[:12]
    _ensure_parent_dirs(ws_root, staging_root / "MANIFEST.json")

    proc = subprocess.Popen(
        ["git", "-C", str(REPOSITORY_ROOT), "archive", "--format=tar", commit],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    files: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    redactions = 0
    total_bytes = 0
    tree_lines: list[str] = []
    truncated = False
    try:
        with tarfile.open(fileobj=proc.stdout, mode="r|") as tar:
            for member in tar:
                if len(files) >= MAX_SNAPSHOT_FILES:
                    truncated = True
                    skipped.append({"path": "*", "reason": f"file cap {MAX_SNAPSHOT_FILES} reached"})
                    break
                if not member.isfile():
                    continue
                try:
                    rel = _snapshot_member_path(member.name)
                except OperationRefused:
                    skipped.append({"path": member.name[:240], "reason": "unsafe path"})
                    continue
                rel_posix = rel.as_posix()
                if _is_snapshot_refused_path(rel_posix):
                    skipped.append({"path": rel_posix, "reason": "credential-style filename"})
                    continue
                if member.size > MAX_FILE_BYTES:
                    skipped.append({"path": rel_posix, "reason": f"larger than {MAX_FILE_BYTES} bytes"})
                    continue
                handle = tar.extractfile(member)
                if handle is None:
                    skipped.append({"path": rel_posix, "reason": "unreadable member"})
                    continue
                raw = handle.read(MAX_FILE_BYTES + 1)
                if len(raw) > MAX_FILE_BYTES:
                    skipped.append({"path": rel_posix, "reason": f"larger than {MAX_FILE_BYTES} bytes"})
                    continue
                if b"\x00" in raw[:_SNAPSHOT_BINARY_PROBE]:
                    skipped.append({"path": rel_posix, "reason": "binary content"})
                    continue
                text = raw.decode("utf-8", "replace")
                # ``_redact_secrets`` joins ``splitlines()``, which drops the final
                # terminator. A snapshot is meant to reproduce the commit, so the
                # trailing newline is carried over instead of silently lost.
                tail = text[len(text.rstrip("\n")):]
                body_text = text[:len(text) - len(tail)]
                redacted_body = _redact_secrets(body_text, max_chars=MAX_FILE_BYTES)
                was_redacted = redacted_body != body_text
                redacted = redacted_body + tail
                if was_redacted:
                    redactions += 1
                data = redacted.encode("utf-8")
                total_bytes += len(data)
                if total_bytes > MAX_SNAPSHOT_BYTES:
                    raise OperationRefused(
                        f"snapshot exceeds {MAX_SNAPSHOT_BYTES} bytes", code="LIMIT_EXCEEDED")
                target = staging_root / rel
                _ensure_parent_dirs(ws_root, target)
                _write_file_secure(ws_root, target, data, overwrite=True, enforce_quota=False)
                digest = hashlib.sha256(data).hexdigest()
                files.append({"path": rel_posix, "sha256": digest, "bytes": len(data),
                              "redacted": was_redacted})
                tree_lines.append(f"{digest}  {rel_posix}")
    finally:
        if proc.stdout is not None:
            proc.stdout.close()
        err = b""
        if proc.stderr is not None:
            err = proc.stderr.read() or b""
            proc.stderr.close()
        proc.wait(timeout=SNAPSHOT_GIT_TIMEOUT_S)

    if proc.returncode != 0 and not truncated:
        detail = err.decode("utf-8", "replace").strip()[:300]
        raise OperationRefused(f"git archive failed ({proc.returncode}): {detail}".strip(), code="UNAVAILABLE")

    tree_sha = hashlib.sha256("\n".join(sorted(tree_lines)).encode("utf-8")).hexdigest()
    manifest: dict[str, Any] = {
        "snapshot_id": f"snap-{commit[:12]}",
        "base_commit": commit,
        "created_at": _now_iso(),
        "path": snap_rel.as_posix(),
        "files": files,
        "skipped": skipped,
        "counts": {"included": len(files), "skipped": len(skipped), "redacted": redactions},
        "total_bytes": total_bytes,
        "tree_sha256": tree_sha,
        "truncated": truncated,
        "raw_git_objects": False,
    }
    body = json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False).encode("utf-8")
    _write_file_secure(ws_root, staging_root / "MANIFEST.json", body, overwrite=True, enforce_quota=False)
    return manifest


def _publish_snapshot(staging_root: Path, snap_root: Path) -> None:
    """Move a fully written snapshot into place; restore the previous one if the move fails."""
    previous: Path | None = None
    if snap_root.is_symlink() or snap_root.exists():
        previous = snap_root.with_name(f".old-{snap_root.name}-{uuid.uuid4().hex[:12]}")
        os.replace(snap_root, previous)
    try:
        os.replace(staging_root, snap_root)
    except OSError:
        if previous is not None:
            os.replace(previous, snap_root)
        raise
    if previous is not None:
        shutil.rmtree(previous, ignore_errors=True)


def _export_snapshot(ws_root: Path, *, commit: str) -> dict[str, Any]:
    """Export ``commit`` into a staging directory and publish it atomically.

    A snapshot becomes visible only once ``MANIFEST.json`` is written, so an
    interrupted export — file cap, byte cap, git failure or a dead stream —
    leaves nothing behind that counts against the principal's quota.
    """
    snap_root = ws_root / SNAPSHOT_DIRNAME / commit[:12]
    if snap_root.is_symlink() or (snap_root.exists() and not snap_root.is_dir()):
        raise OperationRefused("snapshot path is not a plain directory", code="DENIED")
    # Snapshots tæller ikke i principalens kvote (se _workspace_stats), så antallet
    # skal være begrænset her — ellers er diskforbruget ubegrænset. En gentagen
    # eksport af SAMME commit overskriver sin egen mappe og tæller ikke som ny.
    snap_dir = ws_root / SNAPSHOT_DIRNAME
    if not snap_root.exists() and snap_dir.is_dir():
        eksisterende = [
            p for p in snap_dir.iterdir()
            if p.is_dir() and not p.is_symlink() and not p.name.startswith(".partial-")
        ]
        if len(eksisterende) >= MAX_SNAPSHOTS_PER_WORKSPACE:
            raise OperationRefused(
                f"snapshot limit ({MAX_SNAPSHOTS_PER_WORKSPACE}) reached for this workspace",
                code="LIMIT_EXCEEDED",
            )
    staging_root = ws_root / SNAPSHOT_DIRNAME / f".partial-{commit[:12]}-{uuid.uuid4().hex[:12]}"
    try:
        manifest = _export_snapshot_into(ws_root, staging_root, commit=commit)
        _publish_snapshot(staging_root, snap_root)
    except BaseException:
        shutil.rmtree(staging_root, ignore_errors=True)
        raise
    return manifest


def workspace_snapshot(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    """Attach a redacted, version-bound repository snapshot to the caller's own workspace.

    The export is produced by ``git archive`` for ONE resolved commit, so it
    carries that commit's file tree and never the repository's ``.git`` objects,
    refs or history. Every file is filtered (credential-style names and binaries
    are skipped, with the reason recorded) and redacted with the same rules that
    guard workspace reads. The manifest binds the result to the full commit SHA
    and a tree hash, so a reproduction can be verified rather than assumed.
    """
    principal = _require(mandate, CAP_SNAPSHOT)
    p = _ensure_params(params)
    workspace_id = _parse_workspace_id(p, required=True)
    ws_root = _workspace_dir(principal, workspace_id, must_exist=True)
    revision = _parse_revision(p, required=True)
    commit = _resolve_repository_commit(revision)
    manifest = _export_snapshot(ws_root, commit=commit)
    return {
        "workspace_id": workspace_id,
        "snapshot_id": manifest["snapshot_id"],
        "base_revision": revision,
        "base_commit": commit,
        "path": manifest["path"],
        "counts": manifest["counts"],
        "total_bytes": manifest["total_bytes"],
        "tree_sha256": manifest["tree_sha256"],
        "truncated": manifest["truncated"],
        "raw_git_objects": False,
    }


def _schema(props: dict[str, Any], *, required: list[str] | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {"type": "object", "properties": props, "additionalProperties": False}
    if required:
        out["required"] = required
    return out


def _op(operation_id: str, summary: str, capability: str, *, mutation: bool,
        approval: str = "none", boundary: str, service: str, evidence: str,
        input_schema: dict[str, Any], limits: dict[str, Any], status: str, load: Any) -> Operation:
    return Operation(
        id=operation_id, version="1", domain="workspace", summary=summary,
        capability=capability, mutation=mutation, approval=approval,
        object_boundary=boundary, service=service, evidence=evidence,
        input_schema=input_schema, output_schema={"type": "object"},
        limits=limits, status=status, load=load,
    )


def _build_operations() -> dict[str, Operation]:
    _ws_id = {"type": "string"}
    _path_prop = {"type": "string", "maxLength": MAX_PATH_LEN}
    ops = [
        _op("workspace.create", "Create a dedicated, isolated workspace directory for your own investigations",
            CAP_WRITE, mutation=True,
            boundary="calling principal's own workspace root only; never repository paths",
            service="nexus_ops_workspace.workspace_create",
            evidence="workspace metadata file + directory list (no host paths)",
            input_schema=_schema({
                "workspace_id": {"type": "string", "pattern": "^[a-z0-9][a-z0-9_-]{0,63}$"},
                "purpose": {"type": "string", "maxLength": MAX_PURPOSE_LEN},
                "base_revision": {"type": "string", "maxLength": 120}, "exist_ok": {"type": "boolean"},
            }, required=["workspace_id"]),
            limits={"max_workspaces_per_principal": MAX_WORKSPACES_PER_PRINCIPAL},
            status="tested", load=workspace_create),
        _op("workspace.list", "List your own workspaces or the files inside one of your workspaces",
            CAP_READ, mutation=False,
            boundary="calling principal's own workspace root only; symlinks and credential names excluded",
            service="nexus_ops_workspace.workspace_list", evidence="relative path listing with file sizes",
            input_schema=_schema({
                "workspace_id": _ws_id, "path": _path_prop,
                "depth": {"type": "integer", "minimum": 0, "maximum": MAX_LIST_DEPTH},
            }),
            limits={"max_entries": MAX_LIST_ENTRIES, "max_depth": MAX_LIST_DEPTH},
            status="tested", load=workspace_list),
        _op("workspace.read", "Read a text file or line range from your own isolated workspace",
            CAP_READ, mutation=False,
            boundary="calling principal's own workspace root only; traversal, absolute paths and symlinks refused",
            service="nexus_ops_workspace.workspace_read", evidence="redacted content + sha256 + line range",
            input_schema=_schema({
                "workspace_id": _ws_id, "path": _path_prop,
                "start": {"type": "integer", "minimum": 1}, "end": {"type": "integer", "minimum": 1},
            }, required=["workspace_id", "path"]),
            limits={"max_lines": MAX_READ_LINES, "max_chars": MAX_READ_CHARS, "max_file_bytes": MAX_FILE_BYTES},
            status="tested", load=workspace_read),
        _op("workspace.write", "Create or edit a test file, reproduction, harness or artifact in your own workspace",
            CAP_WRITE, mutation=True,
            boundary="calling principal's own workspace root only; mode 0600, O_NOFOLLOW, never repository",
            service="nexus_ops_workspace.workspace_write", evidence="disk read-back verification + sha256 + byte size",
            input_schema=_schema({
                "workspace_id": _ws_id, "path": _path_prop,
                "content": {"type": "string"}, "overwrite": {"type": "boolean"},
            }, required=["workspace_id", "path", "content"]),
            limits={"max_file_bytes": MAX_FILE_BYTES, "max_files_per_workspace": MAX_FILES_PER_WORKSPACE,
                    "max_workspace_bytes": MAX_WORKSPACE_BYTES},
            status="tested", load=workspace_write),
        _op("workspace.delete", "Delete one of your own working files inside your isolated workspace",
            CAP_WRITE, mutation=True,
            boundary="regular files inside calling principal's own workspace only; never roots, dirs, symlinks or metadata",
            service="nexus_ops_workspace.workspace_delete", evidence="deleted relative path confirmation",
            input_schema=_schema({"workspace_id": _ws_id, "path": _path_prop}, required=["workspace_id", "path"]),
            limits={"max_path_len": MAX_PATH_LEN}, status="tested", load=workspace_delete),
        _op("workspace.remove", "Remove a directory tree (e.g. snapshots/) or a whole workspace of your own, with a receipt",
            CAP_WRITE, mutation=True,
            boundary="directory trees inside calling principal's own workspace root only; realpath-verified, symlinks and special files refuse the whole call; requires confirm == workspace_id",
            service="nexus_ops_workspace.workspace_remove", evidence="files_removed + bytes_removed + dirs_removed receipt",
            input_schema=_schema({"workspace_id": _ws_id, "confirm": _ws_id, "path": _path_prop},
                                 required=["workspace_id", "confirm"]),
            limits={"max_path_len": MAX_PATH_LEN}, status="tested", load=workspace_remove),
        _op("workspace.run", "Run authorised test code (pytest or isolated python) inside a bubblewrap sandbox",
            CAP_RUN, mutation=True,
            boundary="bwrap --unshare-all sandbox mounting only caller's workspace as /work; no network, no ~/.jarvis-v2, no repo; fail-closed",
            service="nexus_ops_workspace.workspace_run",
            evidence="exit code + redacted stdout/stderr + preserved artifacts/runs/<run_id>.json",
            input_schema=_schema({
                "workspace_id": _ws_id, "runner": {"type": "string", "enum": sorted(_ALLOWED_RUNNERS)},
                "target": _path_prop, "timeout_s": {"type": "integer", "minimum": 1, "maximum": MAX_RUN_TIMEOUT_S},
                "maxfail": {"type": "integer", "minimum": 1, "maximum": MAX_MAXFAIL},
            }, required=["workspace_id", "runner", "target"]),
            limits={"max_timeout_s": MAX_RUN_TIMEOUT_S, "max_output_chars": MAX_RUN_OUTPUT_CHARS,
                    "address_space_bytes": SANDBOX_ADDRESS_SPACE, "pids_limit": SANDBOX_PIDS_LIMIT},
            status="tested", load=workspace_run),
        _op("workspace.report", "Write a structured Markdown report and JSON manifest into your own workspace",
            CAP_WRITE, mutation=True,
            boundary="reports/ inside calling principal's own workspace; artifact_refs must exist in same workspace",
            service="nexus_ops_workspace.workspace_report", evidence="report markdown + manifest json + sha256",
            input_schema=_schema({
                "workspace_id": _ws_id, "title": {"type": "string", "maxLength": MAX_TITLE_LEN},
                "body": {"type": "string"}, "report_id": {"type": "string"}, "run_id": {"type": "string"},
                "base_revision": {"type": "string"},
                "artifact_refs": {"type": "array", "items": {"type": "string"}, "maxItems": MAX_ARTIFACT_REFS},
            }, required=["workspace_id", "title", "body"]),
            limits={"max_file_bytes": MAX_FILE_BYTES, "max_artifact_refs": MAX_ARTIFACT_REFS},
            status="tested", load=workspace_report),
        _op("workspace.patch_proposal",
            "Produce a version-bound patch proposal artifact in your workspace without touching Jarvis' repo",
            CAP_WRITE, mutation=True,
            boundary="proposals/ inside calling principal's own workspace only; never modifies or merges into authoritative repository",
            service="nexus_ops_workspace.workspace_patch_proposal",
            evidence="diff file + canonical sha256 manifest + applied_to_repo=false",
            input_schema=_schema({
                "workspace_id": _ws_id, "title": {"type": "string", "maxLength": MAX_TITLE_LEN},
                "summary": {"type": "string", "maxLength": MAX_SUMMARY_LEN}, "base_revision": {"type": "string"},
                "diff": {"type": "string"}, "proposal_id": {"type": "string"}, "side_task_id": {"type": "string"},
                "reproduction_path": _path_prop, "run_id": {"type": "string"},
            }, required=["workspace_id", "title", "summary", "base_revision", "diff"]),
            limits={"max_file_bytes": MAX_FILE_BYTES}, status="tested", load=workspace_patch_proposal),
        _op("workspace.snapshot",
            "Attach a redacted, version-bound repository snapshot (git archive of one commit) to your workspace",
            CAP_SNAPSHOT, mutation=True,
            boundary="read-only export of ONE resolved commit via git archive; never .git objects, refs or history; credential-style filenames and binaries skipped with recorded reason; redacted with the workspace secret rules; written inside the calling principal's own workspace only",
            service="nexus_ops_workspace.workspace_snapshot",
            evidence="snapshot manifest + full base commit SHA + tree_sha256 + per-file sha256 + redaction and skip report",
            input_schema=_schema({"workspace_id": _ws_id,
                                  "base_revision": {"type": "string", "maxLength": 120}},
                                 required=["workspace_id", "base_revision"]),
            limits={"max_files": MAX_SNAPSHOT_FILES, "max_bytes": MAX_SNAPSHOT_BYTES,
                    "max_file_bytes": MAX_FILE_BYTES,
                    "max_snapshots_per_workspace": MAX_SNAPSHOTS_PER_WORKSPACE},
            status="tested", load=workspace_snapshot),
    ]
    return {op.id: op for op in ops}


def build_operations() -> dict[str, Operation]:
    """Build the workspace operation table on demand."""
    return _build_operations()


OPERATIONS: dict[str, Operation] = _build_operations()
