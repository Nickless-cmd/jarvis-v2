"""Nexus §13 Test Execution — asynchronous, allowlisted pytest jobs.

OPERATIONS (domain ``test``; seven, chosen to map 1:1 to the §13 verbs)
  test.list      nexus.test.read    read   authorised targets + the revision a run would bind to
  test.run       nexus.test.run     MUTATE start an async job -> stable job id
  test.status    nexus.test.read    read   state, exit code, timing, revision binding
  test.output    nexus.test.read    read   stdout / stderr (tail, redacted)
  test.artifact  nexus.test.read    read   junit.xml / stdout.txt / stderr.txt (fixed names)
  test.history   nexus.test.read    read   the caller's own earlier jobs
  test.cancel    nexus.test.cancel  MUTATE kill the caller's own running job

Exit code is returned by status/output rather than as a separate operation.

STATUS: every operation is ``implemented`` (real handlers). None is
``tested`` here: the registry's own status vocabulary reserves that for what
has been exercised through the live gateway; the unit tests in
``tests/test_nexus_ops_tests.py`` run real pytest subprocesses but not through it.

REUSED
  * ``Operation`` from nexus_operation_contract, ``OperationRefused`` and
    ``_redact_text`` / ``_authorised_path`` rules from nexus_ops_repo (same
    credential-path refusal, same redaction).
  * The pytest argv shape of ``scripts/acceptance/migration_gate._run_pytest``
    (``-o addopts= -q``). No test-runner or job mechanism exists in
    ``core/services``, so the job store below is new and deliberately small.

NOT A SHELL
  Targets must match an allowlist (``tests/**/test_*.py`` inside this
  checkout, optional ``::node`` selector). The command is a fixed argv list
  ``[python, -m, pytest, ..., target]``; no shell, no caller-supplied flags, no
  importlib/getattr on input. A target cannot start with ``-``.

ISOLATION — SANDBOXED (bwrap via ``agent_sandbox.spawn_in_sandbox``)
  Enforced: the job runs in a fresh namespace set — repository mounted READ-ONLY at /repo, only the
  job's own directory writable (/job), ``/home`` is an empty tmpfs so ``~/.jarvis-v2`` and ``~/.ssh``
  do not exist, no network (``--unshare-all``), all capabilities dropped, cleared environment,
  RLIMIT AS/FSIZE/CPU (prlimit) and a cgroup pids ceiling, wall-clock timeout, own process group
  (cancel kills the group), output caps, 1 running job per principal, jobs owned by the creating
  principal. If the sandbox cannot be established the job does NOT run (SANDBOX_UNAVAILABLE).
  Tests that need the network or files outside the repo will fail inside it — by design.
  Revision/worktree selection: only the current checkout is runnable; its HEAD
  and a hash of uncommitted changes are recorded. Other revisions/worktrees are
  refused (REVISION_UNSUPPORTED) — not built.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import uuid
from dataclasses import replace
from pathlib import Path
from typing import Any

from core.services.nexus_operation_contract import Operation
from core.services.nexus_ops_repo import (
    MAX_OUTPUT_CHARS,
    OperationRefused,
    _is_refused,
    _redact_text,
)
from core.services import nexus_revision_binding as binding

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
JOBS_ROOT = Path(os.environ.get("JARVIS_NEXUS_TEST_JOBS", "")
                 or Path.home() / ".jarvis-v2" / "state" / "nexus_test_jobs")

TIMEOUT_S = 300
MAX_RUNNING_PER_PRINCIPAL = 1
MAX_RUNNING_TOTAL = 2
HISTORY_LIMIT = 50
TAIL_LINES = 200
CPU_LIMIT_S = 600
MEMORY_LIMIT_BYTES = 4 * 1024 ** 3
FILE_LIMIT_BYTES = 64 * 1024 ** 2
NOFILE_LIMIT = 512
NPROC_LIMIT = 256

_NODE = re.compile(r"[A-Za-z0-9_\[\]\-.,:/ ]{1,160}\Z")
_JOB_ID = re.compile(r"tj_[0-9a-f]{16}\Z")
ARTIFACTS = ("junit.xml", "stdout.txt", "stderr.txt")

_lock = threading.Lock()
_procs: dict[str, subprocess.Popen] = {}


# ── authorisation / boundaries ───────────────────────────────────────────
def _principal(mandate: dict[str, Any] | None, capability: str) -> str:
    """Verified principal, and defence in depth on the capability.

    The registry gate already checked the capability; a handler that is called
    directly (or via a mis-wired registry) must still fail closed.
    """
    mandate = mandate or {}
    principal = str(mandate.get("principal_id") or "").strip()
    if not principal:
        raise OperationRefused("missing verified principal_id")
    held = {str(c) for c in (mandate.get("capabilities") or ())}
    if "*" not in held and capability not in held:
        raise OperationRefused(f"principal lacks {capability}")
    return principal


def _authorised_target(raw: Any) -> tuple[str, str]:
    """Return (repo-relative file, optional ::node selector) or refuse."""
    text = str(raw or "").strip()
    if not text:
        raise OperationRefused("target is required")
    path_part, sep, node = text.partition("::")
    if sep and not _NODE.fullmatch(node):
        raise OperationRefused("invalid test selector")
    root = REPOSITORY_ROOT.resolve()
    candidate = (root / path_part).resolve()
    try:
        relative = candidate.relative_to(root)
    except ValueError as exc:
        raise OperationRefused("target outside authorised repository") from exc
    if _is_refused(relative):
        raise OperationRefused("refused repository path")
    parts = relative.parts
    if (len(parts) < 2 or parts[0] != "tests" or not candidate.name.startswith("test_")
            or candidate.suffix != ".py"):
        raise OperationRefused("target is not an allowlisted test file (tests/**/test_*.py)")
    if not candidate.is_file():
        raise OperationRefused("target does not exist")
    return relative.as_posix(), node


def _job_dir(job_id: str) -> Path:
    if not _JOB_ID.fullmatch(str(job_id or "")):
        raise OperationRefused("invalid job id")
    return JOBS_ROOT / job_id


def _read_meta(job_id: str) -> dict[str, Any]:
    path = _job_dir(job_id) / "meta.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise OperationRefused("unknown job", code="NOT_FOUND") from exc


def _write_meta(job_id: str, meta: dict[str, Any]) -> None:
    path = _job_dir(job_id) / "meta.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(meta, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)


def _own_job(mandate: dict[str, Any] | None, capability: str, params: dict[str, Any]
             ) -> tuple[str, dict[str, Any]]:
    principal = _principal(mandate, capability)
    job_id = str(params.get("job_id") or "")
    meta = _read_meta(job_id)
    if meta.get("principal_id") != principal:  # same answer as unknown: no existence oracle
        raise OperationRefused("unknown job", code="NOT_FOUND")
    return job_id, _refresh(job_id, meta)


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:  # no such process: the job is not alive
        return False
    except PermissionError:  # it exists but belongs to another user: it IS alive
        return True
    return True


def _refresh(job_id: str, meta: dict[str, Any]) -> dict[str, Any]:
    """A 'running' job whose process is gone and never recorded an exit is 'lost'."""
    if meta.get("state") == "running" and job_id not in _procs:
        pid = int(meta.get("pid") or 0)
        if not pid or not _pid_alive(pid):
            meta = {**meta, "state": "lost", "finished_at": meta.get("finished_at") or time.time()}
            _write_meta(job_id, meta)
    return meta


def _public(meta: dict[str, Any]) -> dict[str, Any]:
    keys = ("job_id", "state", "target", "exit_code", "started_at", "finished_at",
            "revision", "tree", "dirty", "dirty_hash", "timeout_s", "timed_out", "cancelled")
    return {k: meta.get(k) for k in keys}


# ── revision binding ─────────────────────────────────────────────────────
def _git(*args: str) -> str:
    proc = subprocess.run(["git", *args], cwd=REPOSITORY_ROOT.resolve(), capture_output=True,
                          text=True, timeout=15, check=False)
    return proc.stdout if proc.returncode == 0 else ""


def _revision() -> dict[str, Any]:
    head = _git("rev-parse", "HEAD").strip()
    tree = _git("rev-parse", "HEAD^{tree}").strip()
    diff = _git("diff", "HEAD")
    untracked = _git("ls-files", "--others", "--exclude-standard")
    dirty = bool(diff or untracked.strip())
    digest = hashlib.sha256((diff + "\0" + untracked).encode("utf-8", "replace")).hexdigest()
    return {"revision": head or None, "tree": tree or None, "dirty": dirty,
            "dirty_hash": digest if dirty else None}


# ── runner ───────────────────────────────────────────────────────────────
def _argv(target: str, node: str, junit: Path | str) -> list[str]:
    spec = f"{target}::{node}" if node else target
    return [sys.executable, "-m", "pytest", "-o", "addopts=", "-q", "-p", "no:cacheprovider",
            f"--junitxml={junit}", "--", spec]


#: Stier INDE i sandboxen. Repoet er skrivebeskyttet; jobmappen er det eneste skrivbare udover /tmp (tmpfs).
SANDBOX_REPO = "/repo"
SANDBOX_JOB = "/job"


def _spawn(argv: list[str], job_dir: Path, out, err) -> subprocess.Popen:
    """Start jobbet i bwrap-sandboxen (genbrug af ``agent_sandbox``, samme moenster som ``workspace.run``).

    Profil: repoet RO paa /repo, KUN denne jobmappe RW paa /job, ingen ~/.jarvis-v2 / ~/.ssh / andre
    credentials (``/home`` er tmpfs), intet netvaerk (``--unshare-all``), ressourcegraenser AS/FSIZE/CPU
    via prlimit og pids via cgroup-scope. Kan sandboxen ikke etableres, koerer jobbet IKKE."""
    from core.services import agent_sandbox as sb
    try:
        return sb.spawn_in_sandbox(
            argv, stdout=out, stderr=err, worker_files={},
            mounts=[("ro", str(REPOSITORY_ROOT.resolve()), SANDBOX_REPO),
                    ("rw", str(job_dir), SANDBOX_JOB)],
            chdir=SANDBOX_REPO,
            extra_env={"HOME": SANDBOX_JOB, "PYTHONPATH": SANDBOX_REPO, "PYTHONDONTWRITEBYTECODE": "1"},
            address_space=MEMORY_LIMIT_BYTES, cpu_seconds=CPU_LIMIT_S, file_size=FILE_LIMIT_BYTES,
            pids_limit=NPROC_LIMIT)
    except sb.SandboxUnavailable as exc:
        raise OperationRefused(f"sandbox unavailable: {exc}", code="SANDBOX_UNAVAILABLE") from exc


def _watch(job_id: str, proc: subprocess.Popen, timeout_s: int) -> None:
    timed_out = False
    try:
        proc.wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill_group(proc)
        proc.wait()
    meta = _read_meta(job_id)
    cancelled = bool(meta.get("cancelled"))
    state = "cancelled" if cancelled else "timeout" if timed_out else (
        "passed" if proc.returncode == 0 else "failed")
    _write_meta(job_id, {**meta, "state": state, "exit_code": proc.returncode,
                         "timed_out": timed_out, "finished_at": time.time()})
    with _lock:
        _procs.pop(job_id, None)


def _kill_group(proc: subprocess.Popen) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        # The group is already gone, or it is not ours to kill. Both mean there
        # is nothing left to terminate — the caller only wanted it stopped.
        pass


# ── handlers ─────────────────────────────────────────────────────────────
def _test_list(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    _principal(mandate, "nexus.test.read")
    tests_dir = REPOSITORY_ROOT.resolve() / "tests"
    targets: list[str] = []
    if tests_dir.is_dir():
        for path in sorted(tests_dir.rglob("test_*.py")):
            relative = path.resolve().relative_to(REPOSITORY_ROOT.resolve())
            if path.is_file() and not _is_refused(relative):
                targets.append(relative.as_posix())
    return {"targets": targets[:500], "truncated": len(targets) > 500,
            **_revision(), "runnable_revisions": ["working-tree"]}


def _test_run(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    principal = _principal(mandate, "nexus.test.run")
    revision = str(params.get("revision") or "working-tree")
    if revision != "working-tree" or params.get("worktree"):
        raise OperationRefused("only the current working tree can be tested",
                               code="REVISION_UNSUPPORTED")
    try:
        expected = binding.parse_expected(params)
    except binding.BindingError as exc:
        raise OperationRefused(exc.reason, code=exc.code) from exc
    rev = _revision()
    try:
        binding.verify(expected, revision=rev["revision"], tree=rev["tree"], dirty=rev["dirty"])
    except binding.BindingError as exc:
        raise OperationRefused(exc.reason, code=exc.code) from exc
    target, node = _authorised_target(params.get("target"))
    timeout_s = min(max(int(params.get("timeout_s") or TIMEOUT_S), 1), TIMEOUT_S)

    JOBS_ROOT.mkdir(parents=True, exist_ok=True)
    with _lock:
        running = [j for j in _procs
                   if _procs[j].poll() is None]
        own = [j for j in running if _safe_principal(j) == principal]
        if len(own) >= MAX_RUNNING_PER_PRINCIPAL or len(running) >= MAX_RUNNING_TOTAL:
            raise OperationRefused("too many running test jobs", code="BUSY")
        job_id = f"tj_{uuid.uuid4().hex[:16]}"
        job_dir = _job_dir(job_id)
        job_dir.mkdir(parents=True)
        meta = {"job_id": job_id, "principal_id": principal, "target": f"{target}::{node}" if node else target,
                "state": "running", "exit_code": None, "started_at": time.time(),
                "finished_at": None, "timeout_s": timeout_s, "timed_out": False,
                "cancelled": False, **rev}
        argv = _argv(target, node, f"{SANDBOX_JOB}/junit.xml")
        with (job_dir / "stdout.txt").open("wb") as out, (job_dir / "stderr.txt").open("wb") as err:
            try:
                proc = _spawn(argv, job_dir, out, err)
            except BaseException:
                shutil.rmtree(job_dir, ignore_errors=True)  # no job was started: leave no phantom record
                raise
        meta["pid"] = proc.pid
        _write_meta(job_id, meta)
        _procs[job_id] = proc
    threading.Thread(target=_watch, args=(job_id, proc, timeout_s), daemon=True).start()
    return _public(meta)


def _safe_principal(job_id: str) -> str:
    try:
        return str(_read_meta(job_id).get("principal_id") or "")
    except OperationRefused:  # the job dir vanished mid-read: no owner to attribute
        return ""


def _test_status(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    _, meta = _own_job(mandate, "nexus.test.read", params)
    return _public(meta)


def _tail(path: Path) -> tuple[str, bool]:
    try:
        raw = path.read_bytes()[-MAX_OUTPUT_CHARS * 2:].decode("utf-8", errors="replace")
    except OSError:  # not written yet (or removed): an empty tail is the honest answer
        return "", False
    lines = raw.splitlines()
    cut = len(lines) > TAIL_LINES
    return _redact_text("\n".join(lines[-TAIL_LINES:]), max_chars=MAX_OUTPUT_CHARS), cut


def _test_output(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    job_id, meta = _own_job(mandate, "nexus.test.read", params)
    out, out_cut = _tail(_job_dir(job_id) / "stdout.txt")
    err, err_cut = _tail(_job_dir(job_id) / "stderr.txt")
    return {"job_id": job_id, "state": meta.get("state"), "exit_code": meta.get("exit_code"),
            "stdout": out, "stderr": err, "truncated": out_cut or err_cut}


def _test_artifact(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    job_id, _ = _own_job(mandate, "nexus.test.read", params)
    name = str(params.get("name") or "")
    if name not in ARTIFACTS:  # exact-match allowlist; never joined from input
        raise OperationRefused(f"artifact must be one of {list(ARTIFACTS)}")
    path = _job_dir(job_id) / name
    if not path.is_file():
        raise OperationRefused("artifact missing", code="NOT_FOUND")
    content, cut = _tail(path)
    return {"job_id": job_id, "name": name, "content": content, "truncated": cut,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size}


def _test_history(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    principal = _principal(mandate, "nexus.test.read")
    limit = min(max(int(params.get("limit") or 20), 1), HISTORY_LIMIT)
    rows: list[dict[str, Any]] = []
    if JOBS_ROOT.is_dir():
        for directory in JOBS_ROOT.iterdir():
            if not _JOB_ID.fullmatch(directory.name):
                continue
            try:
                meta = _read_meta(directory.name)
            except OperationRefused:
                # A half-written or removed job dir. Skipping it keeps the rest
                # of the history readable; the missing job is not fabricated.
                continue
            if meta.get("principal_id") == principal:
                rows.append(_public(_refresh(directory.name, meta)))
    rows.sort(key=lambda r: r.get("started_at") or 0, reverse=True)
    return {"jobs": rows[:limit], "limit": limit}


def _test_cancel(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    job_id, meta = _own_job(mandate, "nexus.test.cancel", params)
    if meta.get("state") != "running":
        return {**_public(meta), "cancelled_now": False}
    _write_meta(job_id, {**meta, "cancelled": True})
    proc = _procs.get(job_id)
    if proc is not None:
        _kill_group(proc)
    else:
        try:
            os.killpg(int(meta["pid"]), signal.SIGKILL)
        except (ProcessLookupError, PermissionError, KeyError, ValueError):
            # Gone already, not ours, or a pid we cannot parse. In every case
            # there is no process left to signal — the cancel still stands.
            pass
    return {**_public(_read_meta(job_id)), "cancelled_now": True}


# ── contracts ────────────────────────────────────────────────────────────
_JOB_PARAM = {"job_id": {"type": "string"}}


def _op(operation_id: str, summary: str, capability: str, mutation: bool, *, boundary: str,
        service: str, evidence: str, params: dict[str, Any], load: Any) -> Operation:
    return Operation(
        id=operation_id, version="1", domain="test", summary=summary, capability=capability,
        mutation=mutation, approval="none", object_boundary=boundary, service=service,
        evidence=evidence,
        input_schema={"type": "object", "properties": params, "additionalProperties": False},
        output_schema={"type": "object"},
        limits={"timeout_s": TIMEOUT_S, "tail_lines": TAIL_LINES,
                "max_running_per_principal": MAX_RUNNING_PER_PRINCIPAL,
                "network_isolated": False, "filesystem_isolated": False},
        status="implemented", load=load)


def _build_operations() -> dict[str, Operation]:
    ops = [
        _op("test.list", "Authorised test targets and the revision a run would bind to",
            "nexus.test.read", False,
            boundary="tests/**/test_*.py in this checkout; credential paths refused",
            service="nexus_ops_tests._test_list", evidence="target list + HEAD + dirty hash",
            params={}, load=_test_list),
        _op("test.run", "Start an asynchronous pytest job on an allowlisted target",
            "nexus.test.run", True,
            boundary="allowlisted test file (+ optional ::node), working tree only; fixed argv, no shell",
            service="nexus_ops_tests._test_run", evidence="job id bound to HEAD and uncommitted-change hash",
            params={"target": {"type": "string"}, "revision": {"type": "string"},
                    "timeout_s": {"type": "integer"},
                    "expected_commit": {"type": "string"}, "expected_tree": {"type": "string"},
                    "require_clean_tree": {"type": "boolean"}}, load=_test_run),
        _op("test.status", "State, exit code and revision binding of one own job",
            "nexus.test.read", False, boundary="jobs created by the calling principal",
            service="nexus_ops_tests._test_status", evidence="job metadata",
            params=_JOB_PARAM, load=_test_status),
        _op("test.output", "stdout and stderr tail plus exit code of one own job",
            "nexus.test.read", False, boundary="own jobs; tail only; redacted",
            service="nexus_ops_tests._test_output", evidence="redacted output tail",
            params=_JOB_PARAM, load=_test_output),
        _op("test.artifact", "junit.xml, stdout.txt or stderr.txt of one own job",
            "nexus.test.read", False, boundary="own jobs; fixed artifact names only",
            service="nexus_ops_tests._test_artifact", evidence="content tail + sha256",
            params={**_JOB_PARAM, "name": {"type": "string"}}, load=_test_artifact),
        _op("test.history", "The calling principal's earlier test jobs",
            "nexus.test.read", False, boundary="own jobs only",
            service="nexus_ops_tests._test_history", evidence="job metadata list",
            params={"limit": {"type": "integer"}}, load=_test_history),
        _op("test.cancel", "Cancel one own running test job",
            "nexus.test.cancel", True, boundary="own running jobs; kills the job's process group",
            service="nexus_ops_tests._test_cancel", evidence="final job state",
            params=_JOB_PARAM, load=_test_cancel),
    ]
    return {op.id: replace(op) for op in ops}


def build_operations() -> dict[str, Operation]:
    return _build_operations()


OPERATIONS: dict[str, Operation] = _build_operations()
