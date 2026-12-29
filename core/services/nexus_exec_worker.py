"""Exec-worker til Nexus — kører én kommando i en bubblewrap-sandkasse.

Gatewayen på CT105 kalder workeren over SSH (JSON ind på stdin, JSON ud på
stdout). Workeren er den eneste komponent der rører nexussens filsystem, og
den kører ALDRIG kommandoen usandboxet: kan bwrap ikke etableres, afvises
kaldet (fail-closed).

Sandkassen ser tre ting:

* ``/repo``     — repoet, skrivebeskyttet (læs, søg, git log/diff)
* ``/runtime``  — ``~/.jarvis-v2``, skrivebeskyttet, med ``config`` og ``auth``
                  dækket af tomme tmpfs (ingen nøgler, ingen tokens)
* ``/work``     — et skrivbart scratch-område

Netværk, ``~/.ssh`` og værten uden for de tre mounts findes ikke i sandkassen
(``--unshare-all``). Kommandoen er en argv-liste — der er ingen shell.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

MAX_ARGV = 64
MAX_ARG_CHARS = 4000
MAX_TIMEOUT_S = 300
DEFAULT_TIMEOUT_S = 60
MAX_OUTPUT_CHARS = 200_000

REPO_ROOT = "/media/projects/jarvis-v2"
RUNTIME_ROOT = "/home/bs/.jarvis-v2"
SCRATCH_ROOT = "/srv/nexus-inspect/scratch"
CONDA_ROOT = "/opt/miniconda3"
CONDA_BIN = "/opt/miniconda3/envs/ai/bin"

#: Mapper der bindes skrivebeskyttet hvis de findes.
_SYSTEM_RO = (
    "/usr", "/bin", "/lib", "/lib64", "/lib32",
    "/etc/ld.so.cache", "/etc/alternatives", "/etc/ssl/certs",
)
#: Dele af runtime der IKKE må læses inde i sandkassen (nøgler, tokens, login).
_RUNTIME_MASKED = ("config", "auth")


class WorkerError(Exception):
    """Fail-closed fejl fra workeren med stabil kode."""

    def __init__(self, code: str, reason: str = "") -> None:
        super().__init__(f"{code}: {reason}" if reason else code)
        self.code = code
        self.reason = reason


def _bwrap() -> str:
    for candidate in ("/usr/bin/bwrap", "/bin/bwrap"):
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    raise WorkerError("SANDBOX_UNAVAILABLE", "bwrap er ikke installeret på nexus")


def _argv_from_params(params: dict[str, Any]) -> list[str]:
    raw = params.get("argv")
    if not isinstance(raw, list) or not raw:
        raise WorkerError("INVALID_PARAMS", "argv skal være en ikke-tom liste")
    if len(raw) > MAX_ARGV:
        raise WorkerError("INVALID_PARAMS", f"argv må højst have {MAX_ARGV} elementer")
    out: list[str] = []
    for item in raw:
        if not isinstance(item, str):
            raise WorkerError("INVALID_PARAMS", "argv-elementer skal være strenge")
        if len(item) > MAX_ARG_CHARS:
            raise WorkerError("INVALID_PARAMS", "argv-element er for langt")
        out.append(item)
    return out


def _scratch_root(session: dict[str, Any]) -> Path:
    """Scratch-roden for denne session — altid under den faste scratch-sti."""
    base = Path(SCRATCH_ROOT)
    raw = str(session.get("workspace_root") or "").strip()
    if raw:
        # Sessionens egen mappe under scratch: kun det sidste led bruges, så en
        # vilkårlig sti i sessionen ikke kan pege ud af scratch.
        name = Path(raw).name
        if name and name not in (".", "..") and "/" not in name:
            return base / name
    return base


def _build_bwrap(argv: list[str], *, scratch: Path, timeout_s: int) -> list[str]:
    bwrap = _bwrap()
    cmd = [bwrap, "--unshare-all", "--die-with-parent", "--new-session"]
    for path in _SYSTEM_RO:
        if os.path.exists(path):
            cmd += ["--ro-bind", path, path]
    if os.path.isdir(CONDA_ROOT):
        cmd += ["--ro-bind", CONDA_ROOT, CONDA_ROOT]
    cmd += ["--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp"]
    if os.path.isdir(REPO_ROOT):
        cmd += ["--ro-bind", REPO_ROOT, "/repo"]
    if os.path.isdir(RUNTIME_ROOT):
        cmd += ["--ro-bind", RUNTIME_ROOT, "/runtime"]
        for masked in _RUNTIME_MASKED:
            if os.path.isdir(os.path.join(RUNTIME_ROOT, masked)):
                cmd += ["--tmpfs", f"/runtime/{masked}"]
    cmd += [
        "--bind", str(scratch), "/work",
        "--chdir", "/work",
        "--setenv", "HOME", "/work",
        "--setenv", "PATH", f"{CONDA_BIN}:/usr/bin:/bin",
        "--setenv", "LANG", "C.UTF-8",
        "--",
    ]
    return cmd + argv


def _run(session: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    argv = _argv_from_params(params)
    try:
        timeout_s = int(params.get("timeout_s") or DEFAULT_TIMEOUT_S)
    except (TypeError, ValueError) as exc:
        raise WorkerError("INVALID_PARAMS", "timeout_s skal være et tal") from exc
    if timeout_s < 1 or timeout_s > MAX_TIMEOUT_S:
        raise WorkerError("INVALID_PARAMS", f"timeout_s skal være 1..{MAX_TIMEOUT_S}")

    scratch = _scratch_root(session)
    try:
        scratch.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise WorkerError("SCRATCH_UNAVAILABLE", str(exc)) from exc

    cmd = _build_bwrap(argv, scratch=scratch, timeout_s=timeout_s)
    started = time.monotonic()
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout_s + 10, cwd=str(scratch),
        )
    except subprocess.TimeoutExpired as exc:
        raise WorkerError("TIMEOUT", f"kommandoen overskred {timeout_s} s") from exc
    except OSError as exc:
        raise WorkerError("SANDBOX_UNAVAILABLE", str(exc)) from exc
    duration_ms = int((time.monotonic() - started) * 1000)

    stdout = proc.stdout or ""
    stderr = proc.stderr or ""
    truncated = False
    if len(stdout) > MAX_OUTPUT_CHARS:
        stdout = stdout[:MAX_OUTPUT_CHARS]
        truncated = True
    if len(stderr) > MAX_OUTPUT_CHARS:
        stderr = stderr[:MAX_OUTPUT_CHARS]
        truncated = True
    return {
        "exit_code": proc.returncode,
        "stdout": stdout,
        "stderr": stderr,
        "truncated": truncated,
        "duration_ms": duration_ms,
        "sandbox": "bwrap",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--op", default="exec.run")
    args = parser.parse_args()
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        print(json.dumps({"ok": False, "error": {"code": "INVALID_JSON", "reason": "kunne ikke læse stdin"}}))
        return 2
    session = payload.get("session") or {}
    params = payload.get("params") or {}
    try:
        if args.op != "exec.run":
            raise WorkerError("UNKNOWN_OPERATION", args.op)
        result = _run(session, params)
    except WorkerError as exc:
        print(json.dumps({"ok": False, "error": {"code": exc.code, "reason": exc.reason}}))
        return 2
    print(json.dumps({"ok": True, "result": result}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
