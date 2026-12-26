#!/usr/bin/python3
"""Recycle a memory-heavy API only after sustained pressure and an idle check.

Installed as the body of ``jarvis-mem-guard.service`` on CT105. The timer may
run while a visible turn is active; a memory threshold is never permission to
interrupt that turn. A later timer tick retries. Systemd still handles a real
process failure under its existing Restart policy.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

SERVICE = "jarvis-api.service"
CGROUP_ROOT = Path("/sys/fs/cgroup")
STATE_FILE = Path("/run/jarvis-mem-guard/pressure.json")
LOG_FILE = Path("/var/log/jarvis-mem-guard.log")
ANON_THRESHOLD = 10 * 1024**3
SUSTAINED_SECONDS = 60
IDLE_MARGIN_SECONDS = 5
REPO = "/media/projects/jarvis-v2"
PYTHON = "/opt/conda/envs/ai/bin/python"
NTFY_URL = "https://ntfy.sh/jarvis-heartbeat"


def _run(*args: str, timeout: int = 15) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)


def _log(message: str) -> None:
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as handle:
        handle.write(f"{datetime.now(timezone.utc).isoformat()} {message}\n")


def _unit_value(property_name: str) -> str:
    result = _run("systemctl", "show", SERVICE, f"-p{property_name}", "--value")
    return result.stdout.strip() if result.returncode == 0 else ""


def _anon_bytes(cgroup: str) -> int | None:
    if not cgroup.startswith("/system.slice/") or ".." in cgroup:
        return None
    try:
        stat = (CGROUP_ROOT / cgroup.lstrip("/") / "memory.stat").read_text()
        return int(next(line.split()[1] for line in stat.splitlines()
                        if line.startswith("anon ")))
    except (OSError, StopIteration, ValueError, IndexError):  # Unreadable stat must never authorize a restart.
        return None


def _state() -> dict:
    try:
        value = json.loads(STATE_FILE.read_text())
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):  # Missing or corrupt history starts a fresh pressure window.
        return {}


def _save_state(pid: str, first_seen: float) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_name(f"{STATE_FILE.name}.tmp-{os.getpid()}")
    try:
        tmp.write_text(json.dumps({"pid": pid, "first_seen": first_seen}))
        os.replace(tmp, STATE_FILE)
    finally:
        tmp.unlink(missing_ok=True)


def _idle_state() -> str:
    """Use the same cross-process visible-run source as deferred_restart.

    Run as ``bs`` so root's home cannot silently make an empty state appear
    idle. Any import, read or timeout failure is unknown and postpones restart.
    """
    code = (
        'from scripts.deferred_restart import _andre_lever; '
        'x=_andre_lever(""); '
        'print("idle" if x=="" else "unknown" if x=="?" else "busy")'
    )
    try:
        result = _run(
            "runuser", "-u", "bs", "--", "env",
            "JARVIS_HOME=/home/bs/.jarvis-v2", f"PYTHONPATH={REPO}",
            PYTHON, "-c", code, timeout=12,
        )
    except (OSError, subprocess.TimeoutExpired):  # Liveness failure is unknown, never idle.
        return "unknown"
    value = result.stdout.strip().splitlines()[-1:] if result.returncode == 0 else []
    return value[0] if value and value[0] in {"idle", "busy"} else "unknown"


def main(*, dry_run: bool = False) -> int:
    cgroup, pid = _unit_value("ControlGroup"), _unit_value("ExecMainPID")
    if not cgroup or not pid or pid == "0":
        _log("api state unavailable; no restart")
        return 0
    anon = _anon_bytes(cgroup)
    if anon is None:
        _log("api memory unreadable; no restart")
        return 0
    if anon <= ANON_THRESHOLD:
        STATE_FILE.unlink(missing_ok=True)
        return 0

    now = time.time()
    previous = _state()
    try:
        first_seen = float(previous["first_seen"]) if previous.get("pid") == pid else now
    except (KeyError, TypeError, ValueError, OverflowError):
        first_seen = now
    if first_seen > now or now - first_seen < SUSTAINED_SECONDS:
        _save_state(pid, min(first_seen, now))
        _log(f"api anon={anon} above threshold; waiting for sustained sample")
        return 0

    first = _idle_state()
    if first != "idle":
        _log(f"api anon={anon} above threshold; restart deferred ({first})")
        return 0
    time.sleep(IDLE_MARGIN_SECONDS)
    # A new turn, changed PID or recovered memory during the margin cancels it.
    if _unit_value("ExecMainPID") != pid or _idle_state() != "idle":
        _log("api restart deferred; new turn or process started during margin")
        return 0
    latest = _anon_bytes(cgroup)
    if latest is None or latest <= ANON_THRESHOLD:
        STATE_FILE.unlink(missing_ok=True)
        return 0

    if dry_run:
        _log(f"api anon={latest} sustained and idle; dry run, no restart")
        return 0
    _log(f"api anon={latest} sustained and idle; graceful restart")
    try:
        restart = _run("systemctl", "restart", SERVICE, timeout=90)
    except (OSError, subprocess.TimeoutExpired) as exc:
        _log(f"api restart failed: {type(exc).__name__}")
        return 1
    if restart.returncode:
        _log(f"api restart failed: exit={restart.returncode}")
        return 1
    STATE_FILE.unlink(missing_ok=True)
    _log("api restart complete")
    try:
        _run(
            "curl", "-fsS", "--max-time", "8", "-H", "Title: Jarvis auto-recycle",
            "-H", "Tags: recycle", "-d",
            f"jarvis-api nåede {latest // 1024**3} GiB anon; genstartet efter idle-check.",
            NTFY_URL, timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        pass  # Notification is best effort; the restart result is already logged.
    return 0


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["--dry-run"]):
        raise SystemExit("usage: jarvis_mem_guard.py [--dry-run]")
    raise SystemExit(main(dry_run="--dry-run" in sys.argv))
