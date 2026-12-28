#!/usr/bin/env python3
"""Exec-worker på Nexus for agent-principaler (muse, finch, chatgpt).

Kører som principalens egen Unix-bruger. Sandkassen er den samme som
bs-workerens: bwrap --unshare-all, repo og runtime skrivebeskyttet
(config/auth maskeret), kun /work skrivbart, ingen shell.

Repo-roden er principalens eget worktree under /srv/nexus-work/<navn>/repo,
og scratch ligger under /srv/nexus-work/<navn>/scratch. Principalen kommer
fra sessionen — sat server-side af gatewayen, ikke af klienten.

Operationer (valgt med --op, sat af transporten):

* ``exec.run``             — én argv i sandkassen, venter på svar
* ``exec.patch_proposal``  — gem en version-bundet diff som artefakt
* ``exec.patch_read``      — læs en gemt proposal tilbage
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

MAX_ARGV = 64
MAX_ARG_CHARS = 4000
MAX_TIMEOUT_S = 300
DEFAULT_TIMEOUT_S = 60
MAX_OUTPUT_CHARS = 200_000
MAX_DIFF_CHARS = 500_000
MAX_TITLE_CHARS = 200
MAX_SUMMARY_CHARS = 2000
MAX_CHANGED_PATHS = 200

WORK_ROOT = "/srv/nexus-work"
RUNTIME_ROOT = "/home/bs/.jarvis-v2"
CONDA_ROOT = "/opt/miniconda3"
CONDA_BIN = "/opt/miniconda3/envs/ai/bin"

_SYSTEM_RO = (
    "/usr", "/bin", "/lib", "/lib64", "/lib32",
    "/etc/ld.so.cache", "/etc/alternatives", "/etc/ssl/certs",
)
_RUNTIME_MASKED = ("config", "auth")

_DIFF_GIT_RE = re.compile(r"^diff --git a/(.+?) b/(.+)$")
_PROPOSAL_ID_RE = re.compile(r"^patch-[0-9a-f]{12}$")
_HEAD_RE = re.compile(r"^[0-9a-f]{7,64}$")


class WorkerError(Exception):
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
            raise WorkerError("INVALID_PARAMS", f"argv-element må højst være {MAX_ARG_CHARS} tegn")
        out.append(item)
    return out


def _principal(session: dict[str, Any]) -> str:
    raw = str(session.get("principal") or "").strip()
    if not raw or "/" in raw or raw in (".", ".."):
        raise WorkerError("INVALID_SESSION", "principal mangler eller er ugyldig")
    return raw


#: Principaler der deler ét worktree (muse + finch/muse2).
_SHARED_WORK = {
    "external:muse": "muse",
    "external:muse2": "muse",
    "external:finch": "muse",
    "external:chatgpt": "gpt",
}


def _work_name(principal: str) -> str:
    name = _SHARED_WORK.get(principal)
    if not name:
        raise WorkerError("INVALID_SESSION", "principal har intet worktree")
    return name


def _repo_root(principal: str) -> Path:
    return Path(WORK_ROOT) / _work_name(principal) / "repo"


def _scratch_root(principal: str) -> Path:
    return Path(WORK_ROOT) / _work_name(principal) / "scratch"


def _proposals_root(principal: str) -> Path:
    return Path(WORK_ROOT) / _work_name(principal) / "proposals"


def _build_bwrap(argv: list[str], *, repo: Path, scratch: Path) -> list[str]:
    bwrap = _bwrap()
    cmd = [bwrap, "--unshare-all", "--die-with-parent", "--new-session"]
    for path in _SYSTEM_RO:
        if os.path.exists(path):
            cmd += ["--ro-bind", path, path]
    if os.path.isdir(CONDA_ROOT):
        cmd += ["--ro-bind", CONDA_ROOT, CONDA_ROOT]
    cmd += ["--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp"]
    if repo.is_dir():
        cmd += ["--ro-bind", str(repo), "/repo"]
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


def _prepare_worktree(session: dict[str, Any]) -> tuple[Path, Path]:
    """Validér principalens worktree og returnér (repo, scratch)."""
    principal = _principal(session)
    repo = _repo_root(principal)
    scratch = _scratch_root(principal)
    if repo.is_dir() and repo.stat().st_uid != os.getuid():
        raise WorkerError("WRONG_IDENTITY", "worktreet tilhører en anden Unix-bruger")
    try:
        scratch.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise WorkerError("SCRATCH_UNAVAILABLE", str(exc)) from exc
    return repo, scratch


def _git(repo: Path, scratch: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    """Kør git mod /repo inde i sandkassen — workeren læser aldrig repoet udenfor bwrap."""
    cmd = _build_bwrap(["git", "-C", "/repo", *args], repo=repo, scratch=scratch)
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=60, cwd=str(scratch))
    except subprocess.TimeoutExpired as exc:
        raise WorkerError("TIMEOUT", "git overskred 60 s") from exc
    except OSError as exc:
        raise WorkerError("SANDBOX_UNAVAILABLE", str(exc)) from exc


def _text_param(params: dict[str, Any], key: str, *, max_len: int) -> str:
    raw = params.get(key)
    if not isinstance(raw, str) or not raw.strip():
        raise WorkerError("INVALID_PARAMS", f"{key} skal være en ikke-tom streng")
    if len(raw) > max_len:
        raise WorkerError("INVALID_PARAMS", f"{key} må højst være {max_len} tegn")
    return raw.strip()


def _changed_paths(diff_text: str) -> list[str]:
    """Udled de berørte stier fra diff-teksten (b-siden), dedupliceret og afgrænset."""
    seen: list[str] = []
    for line in diff_text.splitlines():
        match = _DIFF_GIT_RE.match(line)
        if not match:
            continue
        path = match.group(2)
        if path not in seen:
            seen.append(path)
            if len(seen) >= MAX_CHANGED_PATHS:
                break
    return seen


def _run(session: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    argv = _argv_from_params(params)
    try:
        timeout_s = int(params.get("timeout_s") or DEFAULT_TIMEOUT_S)
    except (TypeError, ValueError) as exc:
        raise WorkerError("INVALID_PARAMS", "timeout_s skal være et tal") from exc
    if timeout_s < 1 or timeout_s > MAX_TIMEOUT_S:
        raise WorkerError("INVALID_PARAMS", f"timeout_s skal være 1..{MAX_TIMEOUT_S}")

    repo, scratch = _prepare_worktree(session)

    cmd = _build_bwrap(argv, repo=repo, scratch=scratch)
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


def _patch_proposal(session: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    """Gem en version-bundet diff som artefakt under principalens proposals-mappe.

    Skriver kun i ``/srv/nexus-work/<navn>/proposals/`` — aldrig i /repo og
    aldrig uden for principalens eget worktree.
    """
    repo, scratch = _prepare_worktree(session)
    principal = _principal(session)
    title = _text_param(params, "title", max_len=MAX_TITLE_CHARS)
    summary = _text_param(params, "summary", max_len=MAX_SUMMARY_CHARS)

    diff = params.get("diff")
    if not isinstance(diff, str) or not diff.strip():
        raise WorkerError("INVALID_PARAMS", "diff skal være en ikke-tom streng")
    if "\x00" in diff:
        raise WorkerError("INVALID_PARAMS", "NUL-bytes er forbudt i diff")
    if len(diff) > MAX_DIFF_CHARS:
        raise WorkerError("INVALID_PARAMS", f"diff må højst være {MAX_DIFF_CHARS} tegn")

    head_proc = _git(repo, scratch, ["rev-parse", "HEAD"])
    head = (head_proc.stdout or "").strip()
    if head_proc.returncode != 0 or not _HEAD_RE.fullmatch(head):
        raise WorkerError("REPO_UNAVAILABLE", "kunne ikke læse worktreets HEAD")

    raw_base = str(params.get("base_revision") or "").strip()
    base = raw_base or head
    if raw_base:
        exists = _git(repo, scratch, ["cat-file", "-e", f"{raw_base}^{{commit}}"])
        if exists.returncode != 0:
            raise WorkerError("INVALID_PARAMS", "base_revision findes ikke i worktreet")
        ancestor = _git(repo, scratch, ["merge-base", "--is-ancestor", raw_base, head])
        if ancestor.returncode != 0:
            raise WorkerError("INVALID_PARAMS", "base_revision er ikke en forfader til HEAD")

    diff_text = diff.rstrip("\n") + "\n"
    diff_bytes = diff_text.encode("utf-8")
    sha = hashlib.sha256(diff_bytes).hexdigest()
    changed = _changed_paths(diff_text)
    proposal_id = f"patch-{uuid.uuid4().hex[:12]}"

    root = _proposals_root(principal)
    try:
        root.mkdir(parents=True, exist_ok=True)
        diff_path = root / f"{proposal_id}.diff"
        manifest_path = root / f"{proposal_id}.json"
        diff_path.write_text(diff_text, encoding="utf-8")
        manifest = {
            "proposal_id": proposal_id,
            "principal": principal,
            "title": title,
            "summary": summary,
            "base_revision": base,
            "head_revision": head,
            "diff_sha256": sha,
            "diff_bytes": len(diff_bytes),
            "changed_paths": changed,
            "status": "draft_artifact",
            "applied_to_repo": False,
            "created_at": datetime.now(UTC).isoformat(),
        }
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8",
        )
    except OSError as exc:
        raise WorkerError("PROPOSALS_UNAVAILABLE", str(exc)) from exc

    return {
        "proposal_id": proposal_id,
        "base_revision": base,
        "head_revision": head,
        "diff_sha256": sha,
        "diff_bytes": len(diff_bytes),
        "changed_paths": changed,
        "diff_path": f"proposals/{proposal_id}.diff",
        "manifest_path": f"proposals/{proposal_id}.json",
        "status": "draft_artifact",
        "applied_to_repo": False,
    }


def _patch_read(session: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    """Læs en gemt proposal tilbage fra principalens proposals-mappe."""
    principal = _principal(session)
    proposal_id = str(params.get("proposal_id") or "").strip()
    if not _PROPOSAL_ID_RE.fullmatch(proposal_id):
        raise WorkerError("INVALID_PARAMS", "ugyldigt proposal_id")

    root = _proposals_root(principal)
    manifest_path = root / f"{proposal_id}.json"
    diff_path = root / f"{proposal_id}.diff"
    if not manifest_path.is_file() or not diff_path.is_file():
        raise WorkerError("NOT_FOUND", "proposal findes ikke")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        diff = diff_path.read_text(encoding="utf-8")
    except (OSError, ValueError) as exc:
        raise WorkerError("PROPOSAL_UNREADABLE", str(exc)) from exc
    return {
        "proposal_id": proposal_id,
        "manifest": manifest,
        "diff": diff[:MAX_OUTPUT_CHARS],
        "diff_truncated": len(diff) > MAX_OUTPUT_CHARS,
    }


_DISPATCH = {
    "exec.run": _run,
    "exec.patch_proposal": _patch_proposal,
    "exec.patch_read": _patch_read,
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--op", default="exec.run")
    args = parser.parse_args(argv)
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        print(json.dumps({"ok": False, "error": {"code": "INVALID_JSON", "reason": "kunne ikke læse stdin"}}))
        return 2
    session = payload.get("session") or {}
    params = payload.get("params") or {}
    handler = _DISPATCH.get(args.op)
    if handler is None:
        print(json.dumps({
            "ok": False,
            "error": {"code": "OPERATION_NOT_ALLOWED", "reason": f"ukendt operation {args.op}"},
        }))
        return 2
    try:
        result = handler(session, params)
    except WorkerError as exc:
        print(json.dumps({"ok": False, "error": {"code": exc.code, "reason": exc.reason}}))
        return 1
    print(json.dumps({"ok": True, "result": result}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
