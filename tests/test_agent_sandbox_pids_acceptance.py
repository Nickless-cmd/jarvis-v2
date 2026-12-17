"""Sikkerhedsaccepttest: agentens INDIVIDUELLE cgroup-graense (TasksMax).

Kører KUN gennem sikkerhedsvejen `scripts/run_pids_acceptance.sh`, hvor cgroup
etableres FØR pid-namespace (systemd-run --scope yderst, unshare --mount inderst)
og produktions-state er maskeret med tmpfs. I den almindelige isolerede testvej
(bwrap med --unshare-pid) kan `systemd-run --user` ikke forbinde til
bruger-manageren, så testen springes over der — de funktionelle parking-tests
bruger RLIMIT_NPROC-fallbacket i det verificerede testmiljø.

Målt i sikkerhedsvejen 17/12-2026: scope med pids.max=48, pids.current=3,
fork-bombe holdt ved PROCS=46, vært responsiv, prod-DB usynlig.
"""
from __future__ import annotations

import glob
import pathlib
import sqlite3
import subprocess
import time

import pytest

from core.services import agent_sandbox as sb
from core.services import test_isolation as ti

_CGROUP_OK, _CGROUP_WHY = sb.cgroup_pids_available(force=True)


def _acceptance_miljoe() -> bool:
    return bool(_CGROUP_OK and ti.masking_verified() and ti.scope_verified())


pytestmark = pytest.mark.skipif(
    not _acceptance_miljoe(),
    reason=(
        "sikkerhedsaccepttest: kør scripts/run_pids_acceptance.sh "
        f"(cgroup={_CGROUP_OK} {_CGROUP_WHY}, maskering={ti.masking_verified()}, "
        f"scope={ti.scope_verified()})"
    ),
)


BOMB = (
    "bomb() { local d=$1; if [ $d -le 0 ]; then sleep 6; return; fi; bomb $((d-1)) & bomb $((d-1)) & wait; }\n"
    "bomb 10 &\n"
    "sleep 2\n"
    "n=0; for d in /proc/[0-9]*; do n=$((n+1)); done\n"
    "echo PROCS=$n\n"
)


def _alle_scopes() -> dict[str, dict]:
    """Alle cgroup-scope-mapper synlige fra /proc/*/cgroup med deres pids-filer."""
    ud: dict[str, dict] = {}
    for cg in glob.glob("/proc/[0-9]*/cgroup"):
        try:
            sti = pathlib.Path(cg).read_text().strip().split("::", 1)[-1]
        except OSError:
            continue
        if ".scope" not in sti or sti in ud:
            continue
        d = pathlib.Path("/sys/fs/cgroup" + sti)
        try:
            ud[sti] = {
                "sti": sti,
                "max": (d / "pids.max").read_text().strip(),
                "current": (d / "pids.current").read_text().strip(),
                "events": (d / "pids.events").read_text().replace("\n", " ").strip(),
            }
        except OSError:
            continue
    return ud


def _agent_scope(limit: int) -> dict | None:
    """Agentens EGEN scope: den kørende scope hvis pids.max == limit.

    Den ydre test-scope har pids.max = TEST_PIDS_MAX (512); agentens individuelle
    scope har TasksMax = limit. Den findes ved at scanne /proc/*/cgroup — popen'ens
    egen pid står i den ydre scope (systemd-run-klienten).
    """
    for info in _alle_scopes().values():
        if info["max"] == str(limit):
            return info
    return None


def _vent_paa_agent_scope(limit: int, *, timeout_s: float = 10.0) -> dict | None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        info = _agent_scope(limit)
        if info is not None:
            return info
        time.sleep(0.1)
    return None


def test_produktionsdatabasen_er_utilgaengelig_i_sikkerhedsvejen():
    prod = pathlib.Path.home() / ".jarvis-v2" / "state" / "jarvis.db"
    assert not prod.exists(), f"produktionsdatabasen er synlig: {prod}"
    with pytest.raises((sqlite3.OperationalError, AssertionError)):
        sqlite3.connect(str(prod))


def test_den_individuelle_scope_er_en_cgroup_med_tasksmax_og_pids_events():
    """Måler: agentens scope findes med pids.max=48, pids.current >= 1, pids.events."""
    proc = sb.spawn_in_sandbox(
        ["/usr/bin/bash", "-c", "sleep 5"], worker_files={}, pids_limit=48,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    try:
        info = _vent_paa_agent_scope(48)
        assert info is not None, f"ingen agent-scope med pids.max=48: {list(_alle_scopes().values())}"
        assert info["max"] == "48", info
        assert int(info["current"]) >= 1, info
        assert "max" in info["events"], info
    finally:
        proc.kill()
        proc.communicate(timeout=10)


def test_agentens_egen_scope_haandhaever_graensen_mod_fork_bombe():
    """Kernen holder bomben ved agentens TasksMax — og pids.events tæller max."""
    t0 = time.monotonic()
    proc = sb.spawn_in_sandbox(
        ["/usr/bin/bash", "-c", BOMB], worker_files={}, pids_limit=48,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    events_max = 0
    try:
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            info = _agent_scope(48)
            if info is not None:
                for linje in info["events"].splitlines():
                    if linje.startswith("max"):
                        events_max = max(events_max, int(linje.split()[1]))
            if events_max > 0 or proc.poll() is not None:
                break
            time.sleep(0.2)
        out, err = proc.communicate(timeout=30)
    finally:
        if proc.poll() is None:
            proc.kill()
    n = int(out.decode().split("PROCS=")[1].split()[0])
    assert proc.returncode == 0
    assert 20 <= n <= 48, f"PROCS={n}"
    assert b"fork" in err.lower() or b"retry" in err or b"Resource" in err
    assert events_max > 0, "pids.events max blev aldrig talt — grænsen blev ikke ramt"
    assert time.monotonic() - t0 < 20
    assert subprocess.run(["true"]).returncode == 0


def test_scope_etableres_foer_pid_namespace_og_nested_bwrap_virker():
    """Rækkefølgen i argv: systemd-run --scope før bwrap --unshare-all — og det
    nestede bwrap kan stadig etablere sit namespace i sikkerhedsvejen."""
    seen: dict = {}
    real = sb.spawn_in_sandbox

    def spy(*a, **kw):
        seen["argv"] = list(a)
        return real(*a, **kw)

    proc = real(
        ["/usr/bin/bash", "-c", "echo NESTET_OK"], worker_files={}, pids_limit=48,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    out, err = proc.communicate(timeout=20)
    assert proc.returncode == 0, err[-400:]
    assert b"NESTET_OK" in out, out
    argv = sb.resource_prefix(address_space=1, cpu_seconds=1) + sb.pids_prefix(48) + sb.build_bwrap_argv(
        ["/usr/bin/true"], worker_files={}, nproc_limit=None)
    i_sd = next(i for i, a in enumerate(argv) if a.endswith("systemd-run"))
    i_bw = next(i for i, a in enumerate(argv) if a.endswith("bwrap"))
    assert i_sd < i_bw, argv
    assert "TasksMax=48" in argv[i_sd:i_sd + 8]
