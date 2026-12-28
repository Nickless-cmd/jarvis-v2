"""Inspect-worker til Nexus — læser et renset, skrivebeskyttet snapshot.

Gatewayen på CT105 kalder workeren over SSH (JSON ind på stdin, JSON ud på
stdout). Workeren er den eneste komponent der læser på nexussens filsystem,
og den læser KUN under snapshot-roden (``session["workspace_root"]``).

Fire operationer, alle read-only:

* ``inspect.status`` — HEAD, branch og ændrede filer i snapshotet
* ``inspect.read``   — læs en fil med linjeinterval og størrelsesloft
* ``inspect.log``    — git log (begrænset)
* ``inspect.diff``   — git diff mod en ref (begrænset)

Git kaldes med argv (ingen shell), med hooks og fsmonitor slået fra, og med
``GIT_OPTIONAL_LOCKS=0`` så et skrivebeskyttet snapshot ikke røres.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

MAX_READ_LINES = 2000
MAX_READ_CHARS = 200_000
MAX_READ_FILE_BYTES = 2_000_000
MAX_LOG_LINES = 200
MAX_DIFF_CHARS = 200_000
GIT_TIMEOUT_S = 20

_REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/~^\-]{0,200}$")


class WorkerError(Exception):
    """Fail-closed fejl fra workeren med stabil kode."""

    def __init__(self, code: str, reason: str = "") -> None:
        super().__init__(f"{code}: {reason}" if reason else code)
        self.code = code
        self.reason = reason


def _git_env() -> dict[str, str]:
    return {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": "/nonexistent",
        "LC_ALL": "C",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_OPTIONAL_LOCKS": "0",
    }


def _git(root: Path, *args: str) -> str:
    cmd = [
        "git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
        "-c", "protocol.ext.allow=never", "-c", "safe.directory=*",
        "-C", str(root), *args,
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=GIT_TIMEOUT_S, env=_git_env())
    except (OSError, subprocess.SubprocessError) as exc:
        raise WorkerError("GIT_FAILED", type(exc).__name__) from exc
    if proc.returncode != 0:
        raise WorkerError("GIT_FAILED", (proc.stderr or proc.stdout).strip()[:300])
    return proc.stdout


def _resolve_inside(root: Path, rel: str) -> Path:
    """Returnér stien under roden — eller afvis eskapende sti eller symlink."""
    raw = str(rel or "").strip()
    if not raw:
        raise WorkerError("INVALID_PARAMS", "path mangler")
    if raw.startswith("/") or "\\" in raw:
        raise WorkerError("PATH_OUTSIDE_WORKSPACE", "stien skal være relativ")
    if any(part == ".." for part in raw.split("/")):
        raise WorkerError("PATH_OUTSIDE_WORKSPACE", ".. er ikke tilladt")
    root_resolved = root.resolve()
    candidate = (root_resolved / raw).resolve()
    if candidate != root_resolved and root_resolved not in candidate.parents:
        raise WorkerError("PATH_OUTSIDE_WORKSPACE", "stien peger ud af roden")
    return candidate


def _op_status(root: Path, params: dict[str, Any]) -> dict[str, Any]:
    head = _git(root, "rev-parse", "HEAD").strip()
    branch = _git(root, "rev-parse", "--abbrev-ref", "HEAD").strip()
    porcelain = _git(root, "status", "--porcelain")
    changed = [line for line in porcelain.splitlines() if line.strip()]
    return {
        "head": head,
        "branch": branch,
        "changed_files": len(changed),
        "changed": changed[:50],
    }


def _op_read(root: Path, params: dict[str, Any]) -> dict[str, Any]:
    rel = str(params.get("path") or "").strip()
    target = _resolve_inside(root, rel)
    if not target.exists():
        raise WorkerError("NOT_FOUND", rel)
    if not target.is_file():
        raise WorkerError("NOT_A_FILE", rel)
    size = target.stat().st_size
    if size > MAX_READ_FILE_BYTES:
        raise WorkerError("FILE_TOO_LARGE", str(size))
    try:
        raw = target.read_bytes()
    except OSError as exc:
        raise WorkerError("READ_FAILED", type(exc).__name__) from exc
    if b"\x00" in raw[:8192]:
        raise WorkerError("BINARY_FILE", rel)
    text = raw.decode("utf-8", errors="replace")
    lines = text.splitlines()
    try:
        start = max(1, int(params.get("start") or 1))
        end = int(params.get("end") or 0)
    except (TypeError, ValueError) as exc:
        raise WorkerError("INVALID_PARAMS", "start/end skal være tal") from exc
    if end <= 0 or end > len(lines):
        end = len(lines)
    if end < start:
        raise WorkerError("INVALID_PARAMS", "end < start")
    if end - start + 1 > MAX_READ_LINES:
        end = start + MAX_READ_LINES - 1
    chunk = "\n".join(lines[start - 1:end])
    truncated = len(chunk) > MAX_READ_CHARS
    if truncated:
        chunk = chunk[:MAX_READ_CHARS]
    return {
        "path": rel,
        "start_line": start,
        "end_line": end,
        "total_lines": len(lines),
        "truncated": truncated,
        "text": chunk,
    }


def _op_log(root: Path, params: dict[str, Any]) -> dict[str, Any]:
    try:
        limit = int(params.get("limit") or 20)
    except (TypeError, ValueError) as exc:
        raise WorkerError("INVALID_PARAMS", "limit skal være et tal") from exc
    limit = max(1, min(limit, MAX_LOG_LINES))
    out = _git(root, "log", f"-n{limit}", "--oneline", "--decorate=short", "--no-color")
    lines = out.splitlines()[:limit]
    return {"limit": limit, "count": len(lines), "lines": lines}


def _op_diff(root: Path, params: dict[str, Any]) -> dict[str, Any]:
    ref = str(params.get("ref") or "").strip()
    rel = str(params.get("path") or "").strip()
    args = ["diff", "--no-color", "--no-ext-diff"]
    if ref:
        if not _REF.match(ref):
            raise WorkerError("INVALID_PARAMS", "ref har ugyldige tegn")
        args.append(ref)
    if rel:
        target = _resolve_inside(root, rel)
        args.extend(["--", str(target.relative_to(root.resolve()))])
    out = _git(root, *args)
    truncated = len(out) > MAX_DIFF_CHARS
    return {"ref": ref, "path": rel, "truncated": truncated, "diff": out[:MAX_DIFF_CHARS]}


def run_inspect(
    session: dict[str, Any],
    operation: str,
    params: dict[str, Any] | None = None,
    *,
    root: str | Path | None = None,
) -> dict[str, Any]:
    """Udfør én inspect-operation mod snapshot-roden. Fail-closed."""
    root_value = str(root or session.get("workspace_root") or "").strip()
    if not root_value:
        raise WorkerError("SNAPSHOT_UNAVAILABLE", "ingen snapshot-rod")
    root_path = Path(root_value)
    if not root_path.is_dir():
        raise WorkerError("SNAPSHOT_UNAVAILABLE", root_value)
    op = str(operation or "").strip()
    handlers = {
        "inspect.status": _op_status,
        "inspect.read": _op_read,
        "inspect.log": _op_log,
        "inspect.diff": _op_diff,
    }
    handler = handlers.get(op)
    if handler is None:
        raise WorkerError("OPERATION_NOT_ALLOWED", op)
    return handler(root_path, dict(params or {}))


def _emit(payload: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main(argv: list[str] | None = None) -> int:
    """CLI: JSON på stdin (``{session, params}``), JSON på stdout."""
    parser = argparse.ArgumentParser(description="Nexus inspect-worker (read-only)")
    parser.add_argument("--op", required=True)
    parser.add_argument("--root", default="")
    args = parser.parse_args(argv)
    raw = sys.stdin.read() or "{}"
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        _emit({"ok": False, "error": {"code": "INVALID_JSON", "reason": str(exc)[:200]}})
        return 2
    if not isinstance(payload, dict):
        _emit({"ok": False, "error": {"code": "INVALID_PAYLOAD", "reason": "forventede et objekt"}})
        return 2
    session = payload.get("session") if isinstance(payload.get("session"), dict) else {}
    params = payload.get("params") if isinstance(payload.get("params"), dict) else {}
    try:
        result = run_inspect(session, args.op, params, root=args.root or None)
    except WorkerError as exc:
        _emit({"ok": False, "error": {"code": exc.code, "reason": exc.reason}})
        return 2
    _emit({"ok": True, "result": result})
    return 0


if __name__ == "__main__":
    sys.exit(main())
