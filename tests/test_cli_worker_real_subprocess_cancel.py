"""Raekke 69/70: en RIGTIG worker-subprocess draebes under cancel.

Ingen Popen-fake: ``run_task_cli`` starter en reel python-proces (en falsk CLI), som
skriver en effekt-linje hvert 50 ms. Cancel sker gennem den rigtige ``_cancelled``-sti
(registry-status). Testen beviser (1) processen og dens baggrundsbarn dor, (2) ingen
effekter skrives efter dodsfaldet, (3) genoptagelse efter restart gentager ikke
completede trin.
"""
from __future__ import annotations

import os
import sys
import textwrap
import threading
import time

import pytest

_WORKER = textwrap.dedent('''
    import os, subprocess, sys, time
    effects, pidfile = sys.argv[1], sys.argv[2]
    child = subprocess.Popen([sys.executable, "-c",
        "import sys,time\\nwhile True:\\n open(sys.argv[1],'a').write('child\\\\n'); time.sleep(0.05)",
        effects])
    open(pidfile, "w").write(f"{os.getpid()} {child.pid}")
    print('{"type":"system","subtype":"init","session_id":"sess-real"}', flush=True)
    while True:
        with open(effects, "a") as f:
            f.write("tick\\n")
        time.sleep(0.05)
''')


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    try:  # zombie = doed
        with open(f"/proc/{pid}/stat") as f:
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False
    return True


def _lines(p) -> int:
    return len(p.read_text().splitlines()) if p.exists() else 0


@pytest.fixture
def real_worker(monkeypatch, tmp_path):
    import core.services.agent_cli_backend as b
    script = tmp_path / "fake_cli.py"
    script.write_text(_WORKER)
    effects, pidfile = tmp_path / "effects.log", tmp_path / "pids"
    cancelled = threading.Event()
    aborts: list[str] = []

    monkeypatch.setattr(b, "resolve_executable", lambda p: sys.executable)
    monkeypatch.setattr(b, "admission_reason", lambda *a: "")
    monkeypatch.setattr(b, "_assignment", lambda aid: {})
    monkeypatch.setattr(b, "_working_root", lambda agent, asg: (str(tmp_path), False))
    monkeypatch.setattr(b, "_validate_cli_lease", lambda aid: None)
    monkeypatch.setattr(b, "_command", lambda *a, **k: [sys.executable, str(script), str(effects), str(pidfile)])
    monkeypatch.setattr(b, "_skriv_abort_checkpoint", lambda **kw: aborts.append(kw["grund"]))
    monkeypatch.setattr("core.services.agentic_checkpoints.bind_cli_session", lambda *a, **k: True)
    monkeypatch.setattr("core.runtime.db_agent_lease.write_denial", lambda: "")
    # den rigtige _cancelled laeser registry-status; kun opslaget styres af testen
    monkeypatch.setattr("core.runtime.db_agent_runtime.get_agent_registry_entry",
                        lambda aid: {"status": "cancelled" if cancelled.is_set() else "running"})
    monkeypatch.setattr("core.runtime.db_agent_wait.agent_parent_stopped", lambda aid: False)
    return b, effects, pidfile, cancelled, aborts


def test_cancel_kills_real_subprocess_and_no_effects_follow(real_worker):
    b, effects, pidfile, cancelled, aborts = real_worker
    result: dict = {}

    def run():
        try:
            b.run_task_cli(agent={"agent_id": "agent-real", "provider": "claude-cli",
                                  "model": "sonnet", "tool_policy": "read-only-runtime"},
                           prompt="x", run_id="run-real", timeout_s=60)
        except Exception as exc:  # noqa: BLE001
            result["exc"] = exc

    t = threading.Thread(target=run)
    t.start()
    deadline = time.time() + 15
    while time.time() < deadline and not (pidfile.exists() and _lines(effects) >= 3):
        time.sleep(0.05)
    assert pidfile.exists() and _lines(effects) >= 3, "workeren startede ikke"
    pid, child = (int(x) for x in pidfile.read_text().split())
    assert _alive(pid) and _alive(child), "begge processer skal leve foer cancel"
    assert pid != os.getpid()

    cancelled.set()                       # CANCEL
    t.join(timeout=20)
    assert not t.is_alive()
    assert "Task blev afbrudt" in str(result.get("exc")), result
    assert aborts == ["cancelled"]

    deadline = time.time() + 5
    while time.time() < deadline and (_alive(pid) or _alive(child)):
        time.sleep(0.05)
    assert not _alive(pid), "worker-processen lever stadig efter cancel"
    assert not _alive(child), "worker'ens baggrundsbarn lever stadig efter cancel"

    n = _lines(effects)
    time.sleep(0.5)                       # 10 tick-perioder
    assert _lines(effects) == n, "der kom effekter efter at processen var doed"


# --- genoptagelse efter restart: den doede proces er reel, ikke simuleret ------------------
from tests.test_agent_contract_service import O, _crash_midrun, sv  # noqa: E402,F401


def _spawn_and_sigkill_real_worker(tmp_path):
    import signal
    import subprocess
    effects = tmp_path / "restart-effects.log"
    p = subprocess.Popen([sys.executable, "-c",
        "import sys,time\nwhile True:\n open(sys.argv[1],'a').write('x\\n'); time.sleep(0.02)",
        str(effects)], start_new_session=True)
    deadline = time.time() + 10
    while time.time() < deadline and _lines(effects) < 3:
        time.sleep(0.02)
    assert _lines(effects) >= 3 and _alive(p.pid)
    os.killpg(p.pid, signal.SIGKILL)       # reelt proces-doedsfald (restart)
    p.wait(timeout=10)
    assert not _alive(p.pid)
    return effects


def test_restart_after_real_process_death_does_not_repeat_started_effect(sv, tmp_path):
    sv.on()
    out = sv.d(goal="write the file", idempotency_key="real-1")
    effects = _spawn_and_sigkill_real_worker(tmp_path)
    _crash_midrun(sv, out, open_write=True)
    n = _lines(effects)
    assert [r["action"] for r in sv.svc_.resume_after_restart()] == ["outcome_unknown"]
    sv.run_all()
    time.sleep(0.2)
    assert sv.executions == [] and sv.rows("agent_runs") == 1
    assert _lines(effects) == n, "den doede proces skrev efter restart"
    assert sv.svc_.resume_after_restart() == []   # andet sweep er idempotent


def test_restart_after_real_process_death_does_not_rerun_completed_step(sv, tmp_path):
    sv.on()
    out = sv.d(goal="done step", idempotency_key="real-2")
    sv.run_all()
    assert sv.executions == [out["run_id"]]
    _spawn_and_sigkill_real_worker(tmp_path)
    assert sv.svc_.resume_after_restart() == []
    sv.run_all()
    assert sv.executions == [out["run_id"]] and sv.rows("agent_runs") == 1
    replay = sv.d(goal="done step", idempotency_key="real-2")
    assert replay["replayed"] is True and sv.rows("agent_assignments") == 1


# --- række 69: ÆGTE proces-restart -------------------------------------------------------------
# Barneprocessen er en rigtig Python-proces mod den samme fil-DB. Den dispatcher en Task, workeren
# skriver en effekt og aabner et write-vaerktoejskald, og processen doeder af SIGKILL paa sig selv
# MIDT i koerslen (leasen er taget af den rigtige kode). Foerst DEREFTER genoptager en ANDEN proces.
_CHILD = r'''
import os, signal, sys, logging
logging.basicConfig(level=logging.WARNING)
sys.path.insert(0, sys.argv[1])
effects = sys.argv[2]
from core.services import agent_contract_service as svc, agent_runtime_spawn as M
svc.set_capability(True, role="owner")
import core.services.agent_sandbox as sb
sb.sandbox_usable = lambda: (True, "")
pending = []
svc._run_in_background = lambda fn: pending.append(fn)
M.agent_tools_enabled = lambda: False
M._snapshot_tools = lambda agent: []
def worker(**kw):
    from core.runtime.db_agent_runtime import create_agent_tool_call
    open(effects, "a").write(kw["run_id"] + "\n")
    create_agent_tool_call(tool_call_id="tc-w", run_id=kw["run_id"], agent_id=kw["agent"]["agent_id"],
                           tool_name="write_file", status="running", started_at="t", finished_at="")
    os.kill(os.getpid(), signal.SIGKILL)
import core.services.agent_worker_runner as wr
wr.run_agent_in_worker = worker
import core.services.agent_cli_backend as cb
cb.is_cli_provider = lambda p: False   # kilo er ikke en CLI-backend; tving worker-stien
print(svc.dispatch_agent(owner_user_id=sys.argv[3], origin_session_id=sys.argv[4], goal="write the file",
                   parent_run_id=sys.argv[5], idempotency_key="proc-restart-1"), flush=True)
for fn in pending:
    fn()
'''


def test_resume_in_a_second_process_after_real_sigkill_midrun_does_not_repeat_effect(sv, tmp_path):
    import subprocess
    from datetime import UTC, datetime, timedelta

    from core.runtime import db_agent_lease as lease
    from tests.test_agent_contract_service import R, S

    sv.on()
    script = tmp_path / "child.py"
    script.write_text(_CHILD)
    effects = tmp_path / "proc-effects.log"
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    p = subprocess.run([sys.executable, str(script), repo, str(effects), O, S, R],
                       env=dict(os.environ), capture_output=True, text=True, timeout=120)
    assert p.returncode == -9, (p.returncode, p.stdout[-300:], p.stderr[-2500:])       # doede af SIGKILL, ikke exception
    assert _lines(effects) == 1                                        # effekten blev startet én gang
    run_id = effects.read_text().strip()
    assert sv.rows("agent_runs") == 1 and sv.rows("agent_assignments") == 1

    # Den doede proces' lease er reel (taget af den rigtige kode). Kun uret spoles frem forbi udloeb.
    future = datetime.now(UTC) + timedelta(seconds=lease.LEASE_SECONDS + 5)
    monkeypatch_now = lambda now=None: now or future  # noqa: E731
    orig = lease._now
    lease._now = monkeypatch_now
    try:
        resumed = sv.svc_.resume_after_restart()
        assert [r["action"] for r in resumed] == ["outcome_unknown"], resumed
        sv.run_all()
        assert sv.svc_.resume_after_restart() == []                   # idempotent
    finally:
        lease._now = orig
    assert _lines(effects) == 1 and effects.read_text().strip() == run_id
    assert sv.executions == [] and sv.rows("agent_runs") == 1          # ingen ny eksekvering / nyt run-id
    replay = sv.d(goal="write the file", idempotency_key="proc-restart-1")
    assert replay["replayed"] is True and sv.rows("agent_assignments") == 1
