"""Et udloebet attempt maa MEKANISK ikke kunne skrive videre (side-cf8dfbb282).

Rigtige processer og rigtig lease-tabel: det der maales er om filen holder op med at vokse,
ikke om en funktion returnerer en fejlkode.
"""
from __future__ import annotations

import subprocess
import sys
import threading
import time
from datetime import UTC, datetime, timedelta

import pytest


def _assignment(name: str = "a1", *, deadline_s: float | None = None) -> str:
    import core.runtime.db_agent_contract as c
    from core.runtime.db_agent_runtime import create_agent_registry_entry

    create_agent_registry_entry(agent_id=name, role="executor", goal="g")
    c.bind_agent_owner(agent_id=name, owner_user_id="bjorn", owner_session_id="s1")
    deadline = ("" if deadline_s is None
                else (datetime.now(UTC) + timedelta(seconds=deadline_s)).isoformat())
    return c.accept_assignment(agent_id=name, owner_user_id="bjorn", origin_session_id="s1",
                               goal="g", parent_agent_id="jarvis", parent_run_id="pr",
                               deadline_at=deadline)["assignment_id"]


def _takeover(assignment_id: str) -> None:
    """Forsoeg 1's lease udloeber, og forsoeg 2 erhverver assignmentet (hoejere token)."""
    import core.runtime.db_agent_contract as c
    from core.runtime import db_agent_lease as lease

    conn = c._conn()
    conn.execute("UPDATE agent_leases SET lease_until='2000-01-01T00:00:00Z' WHERE assignment_id=?",
                 (assignment_id,))
    conn.commit()
    lease.acquire(assignment_id=assignment_id, holder="attempt-2")


def _stops_growing(path) -> bool:
    before = path.stat().st_size
    time.sleep(0.5)
    return path.stat().st_size == before


#: Skriver selv og gennem et baggrundsbarn, som en CLI med en loebende test/bygge-kommando.
_WRITER = ("(while :; do echo c >> {d}/child; sleep 0.05; done) & "
           "while :; do echo p >> {d}/parent; sleep 0.05; done")


def _cli(monkeypatch, tmp_path, spawned: list):
    """``run_task_cli`` med en rigtig skrivende proces i stedet for en rigtig CLI."""
    from core.services import agent_cli_backend as backend
    from core.services import agentic_checkpoints

    monkeypatch.setattr(backend, "resolve_executable", lambda _: "/bin/true")
    monkeypatch.setattr(backend, "admission_reason", lambda _: "")
    monkeypatch.setattr(backend, "_working_root", lambda *a: (str(tmp_path), True))
    monkeypatch.setattr(backend, "_command",
                        lambda *a, **k: ["/bin/bash", "-c", _WRITER.format(d=tmp_path)])
    monkeypatch.setattr(backend, "_claude_spawn_env", lambda _: {})
    monkeypatch.setattr(backend, "_codex_git_env", lambda *a, **k: {})
    monkeypatch.setattr(backend, "_identitet_til_barn", lambda: {})
    monkeypatch.setattr(backend, "_skriv_abort_checkpoint", lambda **k: None)
    monkeypatch.setattr(agentic_checkpoints, "cli_resume_decision", lambda *a, **k: {"decision": "fresh"})
    real_popen = subprocess.Popen

    def popen(*a, **k):
        spawned.append(real_popen(*a, **k))
        return spawned[-1]

    monkeypatch.setattr(backend.subprocess, "Popen", popen)
    return backend


def _run_cli(backend):
    return backend.run_task_cli(agent={"agent_id": "a1", "provider": "claude-cli",
                                       "tool_policy": "worktree-write"},
                                prompt="p", run_id="run-1", timeout_s=8)


@pytest.mark.parametrize("expiry, code", [("lease", "LEASE_LOST"), ("deadline", "AGENT_BUDGET_EXHAUSTED")])
def test_a_running_cli_attempt_is_killed_when_it_expires(isolated_runtime, monkeypatch, tmp_path,
                                                         expiry, code):
    from core.runtime import db_agent_lease as lease

    asg = _assignment(deadline_s=1.5 if expiry == "deadline" else None)
    spawned: list = []
    backend = _cli(monkeypatch, tmp_path, spawned)
    with lease.agent_lease_scope("a1"):
        if expiry == "lease":
            timer = threading.Timer(1.0, _takeover, (asg,))
            timer.start()
        with pytest.raises(backend.CliBackendError) as caught:
            _run_cli(backend)
    assert caught.value.error_code == code
    assert spawned[0].poll() is not None
    assert (tmp_path / "parent").stat().st_size and (tmp_path / "child").stat().st_size
    assert _stops_growing(tmp_path / "parent") and _stops_growing(tmp_path / "child")


def test_a_cli_attempt_past_its_deadline_is_never_spawned(isolated_runtime, monkeypatch, tmp_path):
    from core.runtime import db_agent_lease as lease

    _assignment(deadline_s=-1)
    spawned: list = []
    backend = _cli(monkeypatch, tmp_path, spawned)
    with lease.agent_lease_scope("a1"), pytest.raises(backend.CliBackendError) as caught:
        _run_cli(backend)
    assert caught.value.error_code == "AGENT_BUDGET_EXHAUSTED" and not spawned


@pytest.fixture
def worktree(isolated_runtime, monkeypatch, tmp_path):
    from core.services import agent_worktrees as wtm

    repo = tmp_path / "ws" / "proj"
    repo.mkdir(parents=True)

    def git(*args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=repo, check=True)

    git("init", "-q", "-b", "main")
    (repo / "a.txt").write_text("a\n")
    git("add", "-A")
    git("commit", "-q", "-m", "init")
    monkeypatch.setenv("JARVIS_AGENT_WORKSPACE_ROOTS", str(tmp_path / "ws"))

    def make(**kw):
        asg = _assignment(**kw)
        return asg, wtm.provision(owner_user_id="bjorn", assignment_id=asg, repo_path=str(repo))

    return make


def _need_sandbox():
    from core.services import agent_sandbox as sb

    ok, why = sb.sandbox_usable()
    if not ok:
        pytest.skip(f"sandbox utilgaengelig: {why}")


@pytest.mark.parametrize("expiry, code", [("lease", "LEASE_LOST"), ("deadline", "DEADLINE_EXPIRED")])
def test_an_expired_attempt_cannot_start_a_worktree_write(worktree, expiry, code):
    from core.runtime import db_agent_lease as lease
    from core.services import agent_worktree_exec as ex

    asg, wt = worktree(deadline_s=-1 if expiry == "deadline" else None)
    with lease.agent_lease_scope("a1"):
        if expiry == "lease":
            _takeover(asg)
        with pytest.raises(ex.ExecError) as caught:
            ex.write_file_in_worktree(worktree_id=wt["worktree_id"], path="late.txt", content="x")
    assert caught.value.code == code
    assert not (__import__("pathlib").Path(wt["path"]) / "late.txt").exists()


def test_a_worktree_command_is_killed_when_its_lease_is_taken_over(worktree):
    """``setsid`` forlader procesgruppen; sandboxens pid-namespace skal tage den alligevel."""
    from pathlib import Path

    from core.runtime import db_agent_lease as lease
    from core.services import agent_worktree_exec as ex

    _need_sandbox()
    asg, wt = worktree()
    cmd = ("setsid bash -c 'while :; do echo c >> child; sleep 0.05; done' & "
           "while :; do echo p >> parent; sleep 0.05; done")
    with lease.agent_lease_scope("a1"):
        threading.Timer(1.5, _takeover, (asg,)).start()
        with pytest.raises(ex.ExecError) as caught:
            ex.run_in_worktree(worktree_id=wt["worktree_id"], command=cmd, timeout_s=8)
    assert caught.value.code == "LEASE_LOST"
    parent, child = Path(wt["path"]) / "parent", Path(wt["path"]) / "child"
    assert parent.stat().st_size and child.stat().st_size
    assert _stops_growing(parent) and _stops_growing(child)


def test_the_approval_gate_already_refuses_a_tool_call_after_the_deadline():
    """Eksisterende spaerring for Jarvis' egen vaerktoejsloekke - maalt, ikke bygget her."""
    from core.services.agent_approval_gate import _mandate_verdict

    mandate = {"target": "t", "deadline_at": (datetime.now(UTC) - timedelta(seconds=1)).isoformat()}
    verdict, reason = _mandate_verdict(mandate=mandate, assignment={"target": "t"},
                                       name="wt_write_file", arguments={})
    assert (verdict, reason) == ("child_exceeded", "deadline er overskredet")
