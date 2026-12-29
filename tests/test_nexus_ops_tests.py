from __future__ import annotations

from dataclasses import fields
import subprocess
import time

import pytest

from core.services import nexus_ops_tests as ops

EXPECTED = {
    "test.list": ("nexus.test.read", False),
    "test.run": ("nexus.test.run", True),
    "test.status": ("nexus.test.read", False),
    "test.output": ("nexus.test.read", False),
    "test.artifact": ("nexus.test.read", False),
    "test.history": ("nexus.test.read", False),
    "test.cancel": ("nexus.test.cancel", True),
}
ALL_CAPS = ["nexus.test.read", "nexus.test.run", "nexus.test.cancel"]


def mandate(principal: str = "chatgpt", caps=ALL_CAPS) -> dict:
    return {"principal_id": principal, "capabilities": list(caps)}


@pytest.fixture()
def sandbox(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    (repo / "tests").mkdir(parents=True)
    (repo / "tests" / "test_ok.py").write_text("def test_a():\n    print('hello-out')\n    assert True\n")
    (repo / "tests" / "test_bad.py").write_text("def test_a():\n    assert False\n")
    (repo / "tests" / "test_slow.py").write_text("import time\n\ndef test_a():\n    time.sleep(60)\n")
    (repo / "tests" / "helper.py").write_text("X = 1\n")
    (repo / "secret.py").write_text("x = 1\n")
    (repo / "tests" / ".env").write_text("token=abc\n")
    monkeypatch.setattr(ops, "REPOSITORY_ROOT", repo)
    monkeypatch.setattr(ops, "JOBS_ROOT", tmp_path / "jobs")
    return repo


def call(op: str, params: dict | None = None, who: dict | None = None):
    return ops.OPERATIONS[op].load(who or mandate(), params or {})


def wait(job_id: str, who: dict | None = None, timeout: float = 60.0) -> dict:
    end = time.time() + timeout
    while time.time() < end:
        status = call("test.status", {"job_id": job_id}, who)
        if status["state"] != "running":
            return status
        time.sleep(0.1)
    raise AssertionError("job did not finish")


def test_operations_publish_complete_contracts() -> None:
    assert set(ops.OPERATIONS) == set(EXPECTED)
    required = {f.name for f in fields(ops.Operation)}
    for operation_id, operation in ops.OPERATIONS.items():
        assert operation.id == operation_id
        assert required <= set(vars(operation))
        assert operation.domain == "test"
        for value in (operation.version, operation.summary, operation.capability,
                      operation.object_boundary, operation.service, operation.evidence):
            assert value
        assert operation.status == "implemented"
        assert operation.load is not None
        assert "load" not in operation.public()


def test_capabilities_and_mutation_flags() -> None:
    for operation_id, (capability, mutation) in EXPECTED.items():
        assert ops.OPERATIONS[operation_id].capability == capability
        assert ops.OPERATIONS[operation_id].mutation is mutation
    assert ops.OPERATIONS["test.run"].mutation is True


@pytest.mark.parametrize("operation_id", sorted(EXPECTED))
def test_principal_without_capability_is_refused(sandbox, operation_id: str) -> None:
    with pytest.raises(ops.OperationRefused, match="lacks"):
        call(operation_id, {"target": "tests/test_ok.py", "job_id": "tj_" + "0" * 16},
             mandate(caps=["nexus.unrelated"]))
    with pytest.raises(ops.OperationRefused, match="principal_id"):
        call(operation_id, {}, {"capabilities": ALL_CAPS})


@pytest.mark.parametrize("target", [
    "../outside/test_x.py", "/etc/passwd", "secret.py", "tests/helper.py",
    "tests/.env", "tests/nope/test_missing.py", "", "-k", "--help",
    "tests/test_ok.py::bad;rm -rf /",
])
def test_unauthorised_target_is_refused_and_nothing_starts(sandbox, target: str) -> None:
    with pytest.raises(ops.OperationRefused):
        call("test.run", {"target": target})
    assert not ops.JOBS_ROOT.exists() or not list(ops.JOBS_ROOT.iterdir())


def test_other_revision_or_worktree_is_refused(sandbox) -> None:
    with pytest.raises(ops.OperationRefused) as info:
        call("test.run", {"target": "tests/test_ok.py", "revision": "HEAD~1"})
    assert info.value.code == "REVISION_UNSUPPORTED"
    with pytest.raises(ops.OperationRefused):
        call("test.run", {"target": "tests/test_ok.py", "worktree": "/tmp/x"})


def test_symlink_out_of_repo_is_refused(sandbox, tmp_path) -> None:
    outside = tmp_path / "test_evil.py"
    outside.write_text("def test_a():\n    pass\n")
    (sandbox / "tests" / "test_link.py").symlink_to(outside)
    with pytest.raises(ops.OperationRefused, match="outside"):
        call("test.run", {"target": "tests/test_link.py"})


def test_argv_is_a_fixed_list_without_shell() -> None:
    argv = ops._argv("tests/test_ok.py", "test_a", ops.Path("/tmp/j.xml"))
    assert isinstance(argv, list) and argv[1:3] == ["-m", "pytest"]
    assert argv[-1] == "tests/test_ok.py::test_a" and argv[-2] == "--"


def test_list_shows_only_allowlisted_targets(sandbox) -> None:
    result = call("test.list")
    assert "tests/test_ok.py" in result["targets"]
    assert "tests/helper.py" not in result["targets"]
    assert result["runnable_revisions"] == ["working-tree"]


def test_run_lifecycle_passed_with_output_artifact_and_history(sandbox) -> None:
    started = call("test.run", {"target": "tests/test_ok.py"})
    assert started["job_id"].startswith("tj_") and started["state"] == "running"
    status = wait(started["job_id"])
    assert status["state"] == "passed" and status["exit_code"] == 0
    output = call("test.output", {"job_id": started["job_id"]})
    assert "hello-out" in output["stdout"] or "1 passed" in output["stdout"]
    assert output["exit_code"] == 0
    junit = call("test.artifact", {"job_id": started["job_id"], "name": "junit.xml"})
    assert "testsuite" in junit["content"] and len(junit["sha256"]) == 64
    assert started["job_id"] in [j["job_id"] for j in call("test.history")["jobs"]]


def test_failed_run_reports_nonzero_exit_code(sandbox) -> None:
    started = call("test.run", {"target": "tests/test_bad.py"})
    status = wait(started["job_id"])
    assert status["state"] == "failed" and status["exit_code"] == 1


def test_revision_binding_records_head_and_dirty_hash(sandbox) -> None:
    for cmd in (["init", "-q"], ["config", "user.name", "t"], ["config", "user.email", "t@example.test"],
                ["add", "."], ["commit", "-q", "-m", "x"]):
        subprocess.run(["git", *cmd], cwd=sandbox, check=True)
    clean = wait(call("test.run", {"target": "tests/test_ok.py"})["job_id"])
    assert len(clean["revision"]) == 40 and clean["dirty"] is False
    (sandbox / "tests" / "test_ok.py").write_text("def test_a():\n    assert True\n")
    dirty = wait(call("test.run", {"target": "tests/test_ok.py"})["job_id"])
    assert dirty["revision"] == clean["revision"] and dirty["dirty"] is True and dirty["dirty_hash"]


def test_artifact_name_is_an_exact_allowlist(sandbox) -> None:
    job = call("test.run", {"target": "tests/test_ok.py"})["job_id"]
    wait(job)
    for name in ("meta.json", "../meta.json", "stdout.txt/../meta.json", ""):
        with pytest.raises(ops.OperationRefused):
            call("test.artifact", {"job_id": job, "name": name})


def test_job_id_must_be_well_formed(sandbox) -> None:
    for bad in ("../x", "tj_../../etc", "tj_short", ""):
        with pytest.raises(ops.OperationRefused):
            call("test.status", {"job_id": bad})


def test_jobs_are_private_to_their_principal(sandbox) -> None:
    job = call("test.run", {"target": "tests/test_ok.py"})["job_id"]
    wait(job)
    other = mandate("someone-else")
    for operation_id in ("test.status", "test.output", "test.cancel"):
        with pytest.raises(ops.OperationRefused) as info:
            call(operation_id, {"job_id": job}, other)
        assert info.value.code == "NOT_FOUND"
    assert call("test.history", {}, other)["jobs"] == []


def test_cancel_kills_own_running_job(sandbox) -> None:
    job = call("test.run", {"target": "tests/test_slow.py"})["job_id"]
    result = call("test.cancel", {"job_id": job})
    assert result["cancelled_now"] is True
    status = wait(job)
    assert status["state"] == "cancelled"


def test_one_running_job_per_principal(sandbox) -> None:
    job = call("test.run", {"target": "tests/test_slow.py"})["job_id"]
    try:
        with pytest.raises(ops.OperationRefused) as info:
            call("test.run", {"target": "tests/test_ok.py"})
        assert info.value.code == "BUSY"
    finally:
        call("test.cancel", {"job_id": job})
        wait(job)


def test_child_environment_carries_no_inherited_credentials(sandbox, monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-should-not-leak")
    (sandbox / "tests" / "test_env.py").write_text(
        "import os\n\ndef test_a():\n    assert 'OPENAI_API_KEY' not in os.environ\n"
        "    assert os.environ['HOME'] == '/job'\n")
    job = call("test.run", {"target": "tests/test_env.py", "timeout_s": 60})["job_id"]
    assert wait(job)["state"] == "passed"


def test_output_is_redacted(sandbox) -> None:
    (sandbox / "tests" / "test_leak.py").write_text(
        "def test_a():\n    print('token=leaky-secret-value')\n")
    job = call("test.run", {"target": "tests/test_leak.py", "timeout_s": 60})["job_id"]
    wait(job)
    output = call("test.output", {"job_id": job})
    assert "leaky-secret-value" not in output["stdout"]


# ── sandbox probes: the job must run inside bwrap, not as the service user ────────────────────
def _run_probe(sandbox, tmp_path, body: str) -> dict:
    (sandbox / "tests" / "test_probe.py").write_text(body)
    job = call("test.run", {"target": "tests/test_probe.py", "timeout_s": 120})["job_id"]
    status = wait(job, timeout=120)
    out = call("test.output", {"job_id": job})
    return {"status": status, "out": out["stdout"] + out["stderr"]}


def test_sandbox_repo_is_readable_but_immutable(sandbox, tmp_path) -> None:
    r = _run_probe(sandbox, tmp_path, """
import pathlib
import pytest

def test_repo_readable_not_writable():
    repo = pathlib.Path('/repo')
    assert (repo / 'secret.py').read_text() == 'x = 1\\n'
    with pytest.raises(OSError):
        (repo / 'evil.txt').write_text('x')
    with pytest.raises(OSError):
        (repo / 'secret.py').write_text('tampered')
    with pytest.raises(OSError):
        (repo / 'tests' / 'test_ok.py').unlink()
    assert (repo / 'secret.py').read_text() == 'x = 1\\n'
""")
    assert r["status"]["state"] == "passed", r["out"]
    # and from the host's side: nothing changed
    assert (sandbox / "secret.py").read_text() == "x = 1\n"
    assert not (sandbox / "evil.txt").exists()


def test_sandbox_write_into_repo_is_rejected_negative(sandbox, tmp_path) -> None:
    """Negative: a test that DOES write into the repo must FAIL (EROFS), and leave no file behind."""
    r = _run_probe(sandbox, tmp_path, """
def test_writes_repo():
    open('/repo/tests/planted.py', 'w').write('x = 1')
""")
    assert r["status"]["state"] == "failed", r["out"]
    assert "Read-only file system" in r["out"] or "OSError" in r["out"], r["out"]
    assert not (sandbox / "tests" / "planted.py").exists()


def test_sandbox_credentials_are_invisible(sandbox, tmp_path, monkeypatch) -> None:
    home = tmp_path / "fakehome"
    (home / ".ssh").mkdir(parents=True)
    (home / ".ssh" / "id_ed25519").write_text("PRIVATE")
    (home / ".jarvis-v2").mkdir()
    (home / ".jarvis-v2" / "runtime.json").write_text("{}")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("OPENAI_API_KEY", "sk-leak")
    r = _run_probe(sandbox, tmp_path, f"""
import os

def test_no_credentials():
    assert os.listdir('/home') == []
    for p in ({str(home / '.ssh' / 'id_ed25519')!r}, {str(home / '.jarvis-v2')!r}, '/root/.ssh'):
        assert not os.path.exists(p), p
    assert not os.path.exists(os.path.expanduser('~/.ssh'))
    assert not os.path.exists(os.path.expanduser('~/.jarvis-v2'))
    assert 'OPENAI_API_KEY' not in os.environ
""")
    assert r["status"]["state"] == "passed", r["out"]


def test_sandbox_network_is_closed(sandbox, tmp_path) -> None:
    r = _run_probe(sandbox, tmp_path, """
import socket
import pytest

def test_no_network():
    ifaces = [l.split(':')[0].strip() for l in open('/proc/net/dev').read().splitlines()[2:]]
    assert ifaces in ([], ['lo']), ifaces
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(3)
    with pytest.raises(OSError):
        s.connect(('1.1.1.1', 53))
    with pytest.raises(OSError):
        socket.create_connection(('127.0.0.1', 22), timeout=3)
""")
    assert r["status"]["state"] == "passed", r["out"]


def test_sandbox_keeps_resource_limits(sandbox, tmp_path) -> None:
    r = _run_probe(sandbox, tmp_path, f"""
import resource

def test_limits():
    assert resource.getrlimit(resource.RLIMIT_AS)[1] == {ops.MEMORY_LIMIT_BYTES}
    assert resource.getrlimit(resource.RLIMIT_FSIZE)[1] == {ops.FILE_LIMIT_BYTES}
""")
    assert r["status"]["state"] == "passed", r["out"]


def test_sandbox_unavailable_refuses_and_starts_nothing(sandbox, monkeypatch) -> None:
    from core.services import agent_sandbox as sb

    def boom(*a, **k):
        raise sb.SandboxUnavailable("bwrap er ikke installeret")
    monkeypatch.setattr(sb, "spawn_in_sandbox", boom)
    with pytest.raises(ops.OperationRefused) as info:
        call("test.run", {"target": "tests/test_ok.py"})
    assert info.value.code == "SANDBOX_UNAVAILABLE"
    assert call("test.history")["jobs"] == []


def test_list_har_tree_felt(sandbox):
    assert "tree" in call("test.list")


def test_run_afviser_forkert_commit_foer_job_startes(sandbox):
    with pytest.raises(ops.OperationRefused) as exc:
        call("test.run", {"target": "tests/test_ok.py", "expected_commit": "deadbeef"})
    assert exc.value.code == "REVISION_MISMATCH"


def test_run_afviser_dirty_trae_naar_kraevet(sandbox, monkeypatch):
    monkeypatch.setattr(ops, "_revision", lambda: {
        "revision": "a" * 40, "tree": "b" * 40, "dirty": True, "dirty_hash": "h",
    })
    with pytest.raises(ops.OperationRefused) as exc:
        call("test.run", {"target": "tests/test_ok.py", "require_clean_tree": True})
    assert exc.value.code == "DIRTY_TREE"
