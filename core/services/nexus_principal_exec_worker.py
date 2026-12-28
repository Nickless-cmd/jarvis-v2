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
import fcntl
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

try:
    from core.services import nexus_revision_binding as binding
except ImportError:  # standalone på Nexus: modulet ligger ved siden af workeren
    import nexus_revision_binding as binding  # type: ignore[no-redef]

MAX_ARGV = 64
MAX_ARG_CHARS = 4000
MAX_TIMEOUT_S = 300
DEFAULT_TIMEOUT_S = 60
MAX_OUTPUT_CHARS = 200_000
MAX_DIFF_CHARS = 500_000
MAX_TITLE_CHARS = 200
MAX_SUMMARY_CHARS = 2000
MAX_CHANGED_PATHS = 200
DEFAULT_JOB_TIMEOUT_S = 1800
MAX_JOB_TIMEOUT_S = 3600
MAX_JOBS_PER_PRINCIPAL = 100
MAX_JOB_LOG_BYTES = 2_000_000
#: Samlet logdisk pr. principal på tværs af alle jobmapper (ikke pr. job).
MAX_JOB_LOG_BYTES_PER_PRINCIPAL = 50_000_000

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
_JOB_ID_RE = re.compile(r"^job-[0-9a-f]{12}$")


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


def _identity(repo: Path, scratch: Path) -> dict[str, Any]:
    """Læs worktreets commit, tree og renhed inde i sandkassen."""
    head_proc = _git(repo, scratch, ["rev-parse", "HEAD"])
    head = (head_proc.stdout or "").strip()
    if head_proc.returncode != 0 or not _HEAD_RE.fullmatch(head):
        raise WorkerError("REPO_UNAVAILABLE", "kunne ikke læse worktreets HEAD")
    tree_proc = _git(repo, scratch, ["rev-parse", "HEAD^{tree}"])
    tree = (tree_proc.stdout or "").strip()
    if tree_proc.returncode != 0 or not _HEAD_RE.fullmatch(tree):
        raise WorkerError("REPO_UNAVAILABLE", "kunne ikke læse worktreets tree")
    diff = _git(repo, scratch, ["diff", "HEAD"]).stdout or ""
    untracked = _git(repo, scratch, ["ls-files", "--others", "--exclude-standard"]).stdout or ""
    dirty = bool(diff or untracked.strip())
    digest = hashlib.sha256((diff + "\0" + untracked).encode("utf-8", "replace")).hexdigest()
    return {"revision": head, "tree": tree, "dirty": dirty,
            "dirty_hash": digest if dirty else None}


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


def _jobs_root(principal: str) -> Path:
    return Path(WORK_ROOT) / _work_name(principal) / "jobs"


def _job_log_bytes(root: Path) -> int:
    """Samlet logdisk (stdout.log + stderr.log) på tværs af principalens jobmapper.

    Ukendt stat afvises frem for at tælle nul: en log vi ikke kan måle, må ikke
    åbne for et nyt job.
    """
    total = 0
    if not root.is_dir():
        return 0
    for d in root.iterdir():
        if not (d.is_dir() and _JOB_ID_RE.fullmatch(d.name)):
            continue
        for name in ("stdout.log", "stderr.log"):
            try:
                total += (d / name).stat().st_size
            except FileNotFoundError:  # logfilen findes ikke endnu — tæller nul
                continue
            except OSError as exc:  # ukendt stat — afvis frem for at gætte nul
                raise WorkerError("JOB_LOG_UNKNOWN", str(exc)) from exc
    return total


def _live_job_count(root: Path) -> int:
    """Jobmapper uden exit.json hvis runner lever: deres logplads er reserveret.

    En død runner (dræbt eller crashet uden exit.json) frigiver reservationen —
    de bytes den nåede at skrive tæller allerede i ``_job_log_bytes``.
    """
    count = 0
    if not root.is_dir():
        return 0
    for d in root.iterdir():
        if not (d.is_dir() and _JOB_ID_RE.fullmatch(d.name)):
            continue
        if not (d / "meta.json").is_file() or (d / "exit.json").is_file():
            continue
        try:
            meta = _job_meta(d)
        except WorkerError:  # ulæselig meta — kan ikke afgøres; hold reservationen
            count += 1
            continue
        if _pid_alive(meta.get("pid")):
            count += 1
    return count


def _log_reservation() -> int:
    """Plads et nyt job reserverer: begge streams op til loftet hver."""
    return 2 * MAX_JOB_LOG_BYTES


def _job_dir(principal: str, job_id: str) -> Path:
    if not _JOB_ID_RE.fullmatch(job_id):
        raise WorkerError("INVALID_PARAMS", "ugyldigt job_id")
    return _jobs_root(principal) / job_id


def _pid_alive(pid: Any) -> bool:
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:  # ingen sådan proces — den er væk
        return False
    except PermissionError:  # processen lever, men tilhører en anden bruger
        return True
    except (OSError, TypeError, ValueError):  # ugyldig pid eller anden OS-fejl — kan ikke bekræftes levende
        return False
    return True


def _job_meta(job_dir: Path) -> dict[str, Any]:
    try:
        return json.loads((job_dir / "meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise WorkerError("JOB_UNREADABLE", str(exc)) from exc


def _truncated_marker(job_dir: Path) -> Path:
    return job_dir / "output_truncated.flag"


def _mark_truncated(job_dir: Path) -> None:
    """Sæt en synlig markør mens jobbet lever — exit.json findes først ved afslutning."""
    try:
        _truncated_marker(job_dir).write_text("1", encoding="utf-8")
    except OSError:  # manglende skriveret må ikke dræbe pumpen; exit.json bærer flaget ved afslutning
        return


def _output_truncated(job_dir: Path) -> bool:
    if _truncated_marker(job_dir).is_file():
        return True
    try:
        ex = json.loads((job_dir / "exit.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):  # ingen exit.json endnu eller ulæselig — ikke klippet
        return False
    return bool(ex.get("output_truncated"))


def _job_status(job_dir: Path, meta: dict[str, Any]) -> dict[str, Any]:
    exit_path = job_dir / "exit.json"
    if exit_path.is_file():
        try:
            ex = json.loads(exit_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise WorkerError("JOB_UNREADABLE", str(exc)) from exc
        status = "cancelled" if ex.get("cancelled") else "done"
        return {
            "job_id": job_dir.name,
            "status": status,
            "exit_code": ex.get("exit_code"),
            "duration_ms": ex.get("duration_ms"),
            "finished_at": ex.get("finished_at"),
            "timed_out": bool(ex.get("timed_out")),
            "started_at": meta.get("started_at"),
            "output_truncated": bool(ex.get("output_truncated")),
            "revision": ex.get("revision") or meta.get("revision"),
            "tree": ex.get("tree") or meta.get("tree"),
            "revision_drifted": ex.get("revision_drifted"),
        }
    pid = meta.get("pid")
    return {
        "job_id": job_dir.name,
        "status": "running" if _pid_alive(pid) else "lost",
        "started_at": meta.get("started_at"),
        "pid": pid,
        "timeout_s": meta.get("timeout_s"),
        "output_truncated": _output_truncated(job_dir),
        "revision": meta.get("revision"),
        "tree": meta.get("tree"),
        "dirty": meta.get("dirty"),
        "dirty_hash": meta.get("dirty_hash"),
    }


def _start(session: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    """Start én argv i sandkassen som et baggrundsjob og returnér straks."""
    argv = _argv_from_params(params)
    try:
        timeout_s = int(params.get("timeout_s") or DEFAULT_JOB_TIMEOUT_S)
    except (TypeError, ValueError) as exc:
        raise WorkerError("INVALID_PARAMS", "timeout_s skal være et tal") from exc
    if timeout_s < 1 or timeout_s > MAX_JOB_TIMEOUT_S:
        raise WorkerError("INVALID_PARAMS", f"timeout_s skal være 1..{MAX_JOB_TIMEOUT_S}")
    try:
        expected = binding.parse_expected(params)
    except binding.BindingError as exc:
        raise WorkerError(exc.code, exc.reason) from exc

    repo, scratch = _prepare_worktree(session)
    identity = _identity(repo, scratch)
    try:
        binding.verify(expected, revision=identity["revision"], tree=identity["tree"],
                       dirty=identity["dirty"])
    except binding.BindingError as exc:
        raise WorkerError(exc.code, exc.reason) from exc
    principal = _principal(session)
    root = _jobs_root(principal)
    try:
        root.mkdir(parents=True, exist_ok=True)
        with (root / ".log-budget.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                existing = sum(1 for p in root.iterdir() if p.is_dir() and _JOB_ID_RE.fullmatch(p.name))
                if existing >= MAX_JOBS_PER_PRINCIPAL:
                    raise WorkerError("JOB_LIMIT", f"højst {MAX_JOBS_PER_PRINCIPAL} jobmapper pr. principal")
                reserved = _log_reservation()
                committed = _job_log_bytes(root) + _live_job_count(root) * reserved
                if committed + reserved > MAX_JOB_LOG_BYTES_PER_PRINCIPAL:
                    raise WorkerError(
                        "JOB_LOG_LIMIT",
                        f"samlet joblog pr. principal er nået ({MAX_JOB_LOG_BYTES_PER_PRINCIPAL} bytes)",
                    )
                job_id = f"job-{uuid.uuid4().hex[:12]}"
                job_dir = root / job_id
                job_dir.mkdir(parents=True, exist_ok=False)
                meta = {
                    "job_id": job_id,
                    "principal": principal,
                    "argv": argv,
                    "timeout_s": timeout_s,
                    "started_at": datetime.now(UTC).isoformat(),
                    "pid": None,
                    "revision": identity["revision"],
                    "tree": identity["tree"],
                    "dirty": identity["dirty"],
                    "dirty_hash": identity["dirty_hash"],
                    "expected_commit": expected["expected_commit"],
                    "expected_tree": expected["expected_tree"],
                    "require_clean_tree": expected["require_clean_tree"],
                }
                (job_dir / "meta.json").write_text(
                    json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8",
                )
                runner = subprocess.Popen(
                    [sys.executable, os.path.abspath(__file__), "--op", "exec.job-runner", "--job-dir", str(job_dir)],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    start_new_session=True, cwd=str(job_dir),
                )
                meta["pid"] = runner.pid
                (job_dir / "meta.json").write_text(
                    json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8",
                )
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)
    except OSError as exc:
        raise WorkerError("JOBS_UNAVAILABLE", str(exc)) from exc

    return {
        "job_id": job_id,
        "status": "running",
        "started_at": meta["started_at"],
        "pid": runner.pid,
        "timeout_s": timeout_s,
        "revision": identity["revision"],
        "tree": identity["tree"],
        "dirty": identity["dirty"],
        "dirty_hash": identity["dirty_hash"],
    }


def _status(session: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    principal = _principal(session)
    job_id = str(params.get("job_id") or "").strip()
    job_dir = _job_dir(principal, job_id)
    if not (job_dir / "meta.json").is_file():
        raise WorkerError("NOT_FOUND", "job findes ikke")
    return _job_status(job_dir, _job_meta(job_dir))


def _output(session: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    principal = _principal(session)
    job_id = str(params.get("job_id") or "").strip()
    job_dir = _job_dir(principal, job_id)
    if not (job_dir / "meta.json").is_file():
        raise WorkerError("NOT_FOUND", "job findes ikke")
    stream = str(params.get("stream") or "stdout").strip()
    if stream not in ("stdout", "stderr"):
        raise WorkerError("INVALID_PARAMS", "stream skal være stdout eller stderr")
    try:
        offset = max(0, int(params.get("offset") or 0))
        limit = int(params.get("limit") or 20000)
    except (TypeError, ValueError) as exc:
        raise WorkerError("INVALID_PARAMS", "offset og limit skal være tal") from exc
    limit = max(1, min(limit, MAX_OUTPUT_CHARS))
    path = job_dir / f"{stream}.log"
    data = ""
    size = 0
    if path.is_file():
        try:
            with path.open("rb") as f:
                size = os.fstat(f.fileno()).st_size
                if offset < size:
                    f.seek(offset)
                    chunk = f.read(min(limit, size - offset))
                else:
                    chunk = b""
        except OSError as exc:
            raise WorkerError("JOB_UNREADABLE", str(exc)) from exc
        data = chunk.decode("utf-8", errors="replace")
        next_offset = offset + len(chunk)
    else:
        next_offset = offset
    return {
        "job_id": job_id,
        "stream": stream,
        "data": data,
        "offset": offset,
        "next_offset": next_offset,
        "size": size,
        "eof": next_offset >= size,
        "running": not (job_dir / "exit.json").is_file(),
        "output_truncated": _output_truncated(job_dir),
    }


def _cancel(session: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    principal = _principal(session)
    job_id = str(params.get("job_id") or "").strip()
    job_dir = _job_dir(principal, job_id)
    if not (job_dir / "meta.json").is_file():
        raise WorkerError("NOT_FOUND", "job findes ikke")
    exit_path = job_dir / "exit.json"
    if exit_path.is_file():
        return {"job_id": job_id, "cancelled": False, "status": "already_finished"}
    meta = _job_meta(job_dir)
    pid = meta.get("pid")
    if not pid:
        raise WorkerError("JOB_UNTRACKED", "jobbet har ingen pid")
    killed = False
    try:
        os.killpg(int(pid), signal.SIGTERM)
        killed = True
    except ProcessLookupError:
        killed = False
    except OSError as exc:
        raise WorkerError("CANCEL_FAILED", str(exc)) from exc
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and not exit_path.is_file():
        time.sleep(0.1)
    if not exit_path.is_file():
        try:
            exit_path.write_text(json.dumps({
                "exit_code": -15,
                "duration_ms": None,
                "finished_at": datetime.now(UTC).isoformat(),
                "timed_out": False,
                "cancelled": True,
                "output_truncated": _output_truncated(job_dir),
            }), encoding="utf-8")
        except OSError as exc:
            raise WorkerError("CANCEL_FAILED", str(exc)) from exc
    return {"job_id": job_id, "cancelled": killed, "status": "cancelled"}


def _list(session: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    principal = _principal(session)
    root = _jobs_root(principal)
    jobs: list[dict[str, Any]] = []
    if root.is_dir():
        dirs = [p for p in root.iterdir() if p.is_dir() and _JOB_ID_RE.fullmatch(p.name)]
        dirs.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        for d in dirs[:50]:
            if not (d / "meta.json").is_file():
                continue
            try:
                info = _job_status(d, _job_meta(d))
            except WorkerError:  # én ødelagt job-mappe må ikke skjule resten af listen
                continue
            jobs.append({
                "job_id": info["job_id"],
                "status": info["status"],
                "exit_code": info.get("exit_code"),
                "started_at": info.get("started_at"),
            })
    return {"jobs": jobs, "count": len(jobs)}


def _pump(stream: Any, dst_path: Path, truncated: dict[str, bool]) -> None:
    """Skriv barnets output til logfilen mens jobbet kører, højst MAX_JOB_LOG_BYTES.

    Resten af strømmen drænes (læses og kasseres), så barnet ikke blokerer på
    en fuld pipe. Loftet håndhæves dermed mens jobbet lever — en cancel eller
    timeout kan ikke nå at gemme en log der er vokset ud over loftet.
    """
    written = 0
    read = getattr(stream, "read1", stream.read)
    try:
        with dst_path.open("wb") as dst:
            while True:
                chunk = read(65536)
                if not chunk:
                    break
                if written < MAX_JOB_LOG_BYTES:
                    room = MAX_JOB_LOG_BYTES - written
                    dst.write(chunk[:room])
                    written += min(len(chunk), room)
                    dst.flush()
                    if len(chunk) > room:
                        truncated["flag"] = True
                        _mark_truncated(dst_path.parent)
                else:
                    truncated["flag"] = True
                    _mark_truncated(dst_path.parent)
    finally:
        stream.close()


def _job_runner(job_dir_raw: str) -> int:
    """Intern runner: kører ét job i sandkassen og skriver exit.json.

    Startes af ``_start`` i en ny session, så den overlever at SSH-kaldet
    slutter. ``--die-with-parent`` i bwrap binder sandkassen til runneren:
    dør runneren, dør kommandoen.
    """
    job_dir = Path(job_dir_raw)
    meta = _job_meta(job_dir)
    principal = str(meta.get("principal") or "")
    argv = list(meta.get("argv") or [])
    timeout_s = int(meta.get("timeout_s") or DEFAULT_JOB_TIMEOUT_S)
    repo = _repo_root(principal)
    scratch = _scratch_root(principal)
    scratch.mkdir(parents=True, exist_ok=True)
    cmd = _build_bwrap(argv, repo=repo, scratch=scratch)
    started = time.monotonic()
    timed_out = False
    exit_code = -9
    out_path = job_dir / "stdout.log"
    err_path = job_dir / "stderr.log"
    # Barnets output pumpes til logfilerne mens jobbet kører, så ``exec.output``
    # kan læse løbende — og loftet håndhæves mens processen lever, ikke først
    # når den er slut (målt 28/12-2026: loftet blev først sat efter proc.wait).
    truncated = {"flag": False}
    proc = subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=str(scratch),
    )
    pumps = [
        threading.Thread(target=_pump, args=(proc.stdout, out_path, truncated), daemon=True),
        threading.Thread(target=_pump, args=(proc.stderr, err_path, truncated), daemon=True),
    ]
    for pump in pumps:
        pump.start()
    try:
        exit_code = proc.wait(timeout=timeout_s + 10)
    except subprocess.TimeoutExpired:
        timed_out = True
        proc.kill()
        exit_code = proc.wait()
    for pump in pumps:
        pump.join(timeout=10)
    duration_ms = int((time.monotonic() - started) * 1000)
    after: dict[str, Any] = {}
    if meta.get("revision"):
        try:
            after = _identity(repo, scratch)
        except WorkerError:  # worktreet kan ikke læses ved afslutning; drift kan ikke afgøres
            after = {}
    drifted = (
        (after["revision"] != meta.get("revision") or after["tree"] != meta.get("tree"))
        if after else None
    )
    (job_dir / "exit.json").write_text(json.dumps({
        "exit_code": exit_code,
        "duration_ms": duration_ms,
        "finished_at": datetime.now(UTC).isoformat(),
        "timed_out": timed_out,
        "cancelled": False,
        "output_truncated": bool(truncated["flag"]),
        "revision": after.get("revision") or meta.get("revision"),
        "tree": after.get("tree") or meta.get("tree"),
        "revision_drifted": drifted,
    }), encoding="utf-8")
    return 0


_DISPATCH = {
    "exec.run": _run,
    "exec.patch_proposal": _patch_proposal,
    "exec.patch_read": _patch_read,
    "exec.start": _start,
    "exec.status": _status,
    "exec.output": _output,
    "exec.cancel": _cancel,
    "exec.list": _list,
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--op", default="exec.run")
    parser.add_argument("--job-dir", default="")
    args = parser.parse_args(argv)
    if args.op == "exec.job-runner":
        if not args.job_dir:
            print(json.dumps({"ok": False, "error": {"code": "INVALID_PARAMS", "reason": "job-dir mangler"}}))
            return 2
        try:
            return _job_runner(args.job_dir)
        except WorkerError as exc:
            print(json.dumps({"ok": False, "error": {"code": exc.code, "reason": exc.reason}}))
            return 1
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
