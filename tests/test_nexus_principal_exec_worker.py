"""Tests for principal-exec-workeren på Nexus — patch-proposal-broen.

Dækker: diff gemmes som version-bundet artefakt under principalens
proposals-mappe, base_revision verificeres mod worktreets HEAD, og
patch_read læser den tilbage. Workeren må aldrig skrive i /repo.
"""
from __future__ import annotations

import hashlib
import io
import json
import subprocess
import time

import pytest

from core.services import nexus_principal_exec_worker as worker


def _fake_git(monkeypatch, *, head="a" * 40, exists=True, ancestor=True, tree="b" * 40, dirty=False):
    calls = []

    def _git(repo, scratch, args):
        calls.append(list(args))
        if args[:2] == ["rev-parse", "HEAD"]:
            return subprocess.CompletedProcess(args, 0, stdout=head + "\n", stderr="")
        if args[:2] == ["rev-parse", "HEAD^{tree}"]:
            return subprocess.CompletedProcess(args, 0, stdout=tree + "\n", stderr="")
        if args[:1] == ["cat-file"]:
            return subprocess.CompletedProcess(args, 0 if exists else 128, stdout="", stderr="")
        if args[:1] == ["merge-base"]:
            return subprocess.CompletedProcess(args, 0 if ancestor else 1, stdout="", stderr="")
        if args[:2] == ["diff", "HEAD"]:
            return subprocess.CompletedProcess(args, 0, stdout="diff" if dirty else "", stderr="")
        if args[:1] == ["ls-files"]:
            return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    monkeypatch.setattr(worker, "_git", _git)
    return calls


def _repo(tmp_path, monkeypatch):
    monkeypatch.setattr(worker, "WORK_ROOT", str(tmp_path))
    repo = tmp_path / "muse" / "repo"
    repo.mkdir(parents=True)
    return repo


DIFF = (
    "diff --git a/core/x.py b/core/x.py\n"
    "--- a/core/x.py\n"
    "+++ b/core/x.py\n"
    "@@ -1 +1 @@\n"
    "-old\n"
    "+new\n"
    "diff --git a/tests/test_x.py b/tests/test_x.py\n"
    "--- a/tests/test_x.py\n"
    "+++ b/tests/test_x.py\n"
    "@@ -1 +1 @@\n"
    "-a\n"
    "+b\n"
)


def test_patch_proposal_gemmer_diff_og_manifest(tmp_path, monkeypatch):
    _repo(tmp_path, monkeypatch)
    _fake_git(monkeypatch)
    session = {"principal": "external:muse"}

    out = worker._patch_proposal(session, {
        "title": "Ret x", "summary": "Rettelse af x", "diff": DIFF,
    })

    assert out["status"] == "draft_artifact"
    assert out["applied_to_repo"] is False
    assert out["changed_paths"] == ["core/x.py", "tests/test_x.py"]
    expected_sha = hashlib.sha256((DIFF.rstrip("\n") + "\n").encode()).hexdigest()
    assert out["diff_sha256"] == expected_sha
    assert out["base_revision"] == "a" * 40
    assert out["head_revision"] == "a" * 40

    root = tmp_path / "muse" / "proposals"
    assert (root / f"{out['proposal_id']}.diff").is_file()
    manifest = json.loads((root / f"{out['proposal_id']}.json").read_text())
    assert manifest["diff_sha256"] == expected_sha
    assert manifest["title"] == "Ret x"
    assert manifest["applied_to_repo"] is False


def test_patch_proposal_afviser_tom_diff(tmp_path, monkeypatch):
    _repo(tmp_path, monkeypatch)
    _fake_git(monkeypatch)
    with pytest.raises(worker.WorkerError) as exc:
        worker._patch_proposal({"principal": "external:muse"}, {
            "title": "x", "summary": "y", "diff": "   ",
        })
    assert exc.value.code == "INVALID_PARAMS"


def test_patch_proposal_afviser_nul_bytes(tmp_path, monkeypatch):
    _repo(tmp_path, monkeypatch)
    _fake_git(monkeypatch)
    with pytest.raises(worker.WorkerError) as exc:
        worker._patch_proposal({"principal": "external:muse"}, {
            "title": "x", "summary": "y", "diff": "diff\x00",
        })
    assert exc.value.code == "INVALID_PARAMS"


def test_patch_proposal_afviser_ukendt_base_revision(tmp_path, monkeypatch):
    _repo(tmp_path, monkeypatch)
    _fake_git(monkeypatch, exists=False)
    with pytest.raises(worker.WorkerError) as exc:
        worker._patch_proposal({"principal": "external:muse"}, {
            "title": "x", "summary": "y", "diff": DIFF, "base_revision": "deadbeef",
        })
    assert exc.value.code == "INVALID_PARAMS"


def test_patch_proposal_afviser_base_som_ikke_er_forfader(tmp_path, monkeypatch):
    _repo(tmp_path, monkeypatch)
    _fake_git(monkeypatch, ancestor=False)
    with pytest.raises(worker.WorkerError) as exc:
        worker._patch_proposal({"principal": "external:muse"}, {
            "title": "x", "summary": "y", "diff": DIFF, "base_revision": "deadbeef",
        })
    assert exc.value.code == "INVALID_PARAMS"


def test_patch_read_laeser_proposal_tilbage(tmp_path, monkeypatch):
    _repo(tmp_path, monkeypatch)
    _fake_git(monkeypatch)
    session = {"principal": "external:muse"}
    made = worker._patch_proposal(session, {
        "title": "x", "summary": "y", "diff": DIFF,
    })
    back = worker._patch_read(session, {"proposal_id": made["proposal_id"]})
    assert back["manifest"]["proposal_id"] == made["proposal_id"]
    assert back["diff"] == DIFF
    assert back["diff_truncated"] is False


def test_patch_read_afviser_ugyldigt_id(tmp_path, monkeypatch):
    _repo(tmp_path, monkeypatch)
    with pytest.raises(worker.WorkerError) as exc:
        worker._patch_read({"principal": "external:muse"}, {"proposal_id": "../etc/passwd"})
    assert exc.value.code == "INVALID_PARAMS"


def test_patch_read_afviser_ukendt_proposal(tmp_path, monkeypatch):
    _repo(tmp_path, monkeypatch)
    with pytest.raises(worker.WorkerError) as exc:
        worker._patch_read({"principal": "external:muse"}, {"proposal_id": "patch-000000000000"})
    assert exc.value.code == "NOT_FOUND"


def test_proposals_ligger_under_principalens_eget_worktree(tmp_path, monkeypatch):
    monkeypatch.setattr(worker, "WORK_ROOT", str(tmp_path))
    (tmp_path / "gpt" / "repo").mkdir(parents=True)
    (tmp_path / "muse" / "repo").mkdir(parents=True)
    _fake_git(monkeypatch)
    worker._patch_proposal({"principal": "external:chatgpt"}, {
        "title": "x", "summary": "y", "diff": DIFF,
    })
    assert (tmp_path / "gpt" / "proposals").is_dir()
    assert not (tmp_path / "muse" / "proposals").exists()


def test_changed_paths_deduplicerer_og_parser():
    paths = worker._changed_paths(DIFF + DIFF)
    assert paths == ["core/x.py", "tests/test_x.py"]


def test_ukendt_op_afvises_uden_at_roere_worktree(tmp_path, monkeypatch):
    import io
    monkeypatch.setattr(worker, "WORK_ROOT", str(tmp_path))
    monkeypatch.setattr(worker.sys, "stdin", io.StringIO("{}"))
    rc = worker.main(["--op", "exec.noget"])
    assert rc == 2


def test_bwrap_indeholder_unshare_all():
    cmd = worker._build_bwrap(["true"], repo=worker.Path("/tmp"), scratch=worker.Path("/tmp"))
    assert "--unshare-all" in cmd


class _FakePopen:
    pid = 4242


def _fake_start(tmp_path, monkeypatch):
    _repo(tmp_path, monkeypatch)
    _fake_git(monkeypatch)
    monkeypatch.setattr(worker.subprocess, "Popen", lambda *a, **k: _FakePopen())
    return worker._start({"principal": "external:muse"}, {"argv": ["echo", "hej"], "timeout_s": 120})


def test_start_laver_job_mappe_og_meta(tmp_path, monkeypatch):
    out = _fake_start(tmp_path, monkeypatch)
    assert out["job_id"].startswith("job-")
    assert out["status"] == "running"
    assert out["pid"] == 4242
    job_dir = tmp_path / "muse" / "jobs" / out["job_id"]
    meta = json.loads((job_dir / "meta.json").read_text())
    assert meta["argv"] == ["echo", "hej"]
    assert meta["pid"] == 4242
    assert meta["timeout_s"] == 120


def test_start_afviser_ugyldigt_timeout(tmp_path, monkeypatch):
    _repo(tmp_path, monkeypatch)
    with pytest.raises(worker.WorkerError) as exc:
        worker._start({"principal": "external:muse"}, {"argv": ["true"], "timeout_s": 99999})
    assert exc.value.code == "INVALID_PARAMS"


def test_status_running_og_done(tmp_path, monkeypatch):
    out = _fake_start(tmp_path, monkeypatch)
    monkeypatch.setattr(worker, "_pid_alive", lambda pid: True)
    st = worker._status({"principal": "external:muse"}, {"job_id": out["job_id"]})
    assert st["status"] == "running"

    job_dir = tmp_path / "muse" / "jobs" / out["job_id"]
    (job_dir / "exit.json").write_text(json.dumps({
        "exit_code": 0, "duration_ms": 5, "finished_at": "x",
        "timed_out": False, "cancelled": False,
    }))
    st2 = worker._status({"principal": "external:muse"}, {"job_id": out["job_id"]})
    assert st2["status"] == "done"
    assert st2["exit_code"] == 0


def test_output_laeser_fra_offset(tmp_path, monkeypatch):
    out = _fake_start(tmp_path, monkeypatch)
    job_dir = tmp_path / "muse" / "jobs" / out["job_id"]
    (job_dir / "stdout.log").write_text("hej verden\n")

    o = worker._output({"principal": "external:muse"}, {
        "job_id": out["job_id"], "offset": 0, "limit": 3,
    })
    assert o["data"] == "hej"
    assert o["next_offset"] == 3
    assert o["eof"] is False

    o2 = worker._output({"principal": "external:muse"}, {
        "job_id": out["job_id"], "offset": 3,
    })
    assert o2["data"].startswith(" verden")
    assert o2["eof"] is True


def test_cancel_draeber_og_skriver_exit(tmp_path, monkeypatch):
    out = _fake_start(tmp_path, monkeypatch)
    killed = []
    monkeypatch.setattr(worker.os, "killpg", lambda pid, sig: killed.append((pid, sig)))
    clock = {"t": 0.0}

    def _mono():
        clock["t"] += 1.0
        return clock["t"]

    monkeypatch.setattr(worker.time, "monotonic", _mono)

    res = worker._cancel({"principal": "external:muse"}, {"job_id": out["job_id"]})
    assert res["cancelled"] is True
    assert killed and killed[0][0] == 4242
    job_dir = tmp_path / "muse" / "jobs" / out["job_id"]
    ex = json.loads((job_dir / "exit.json").read_text())
    assert ex["cancelled"] is True


def test_list_lister_jobs(tmp_path, monkeypatch):
    out = _fake_start(tmp_path, monkeypatch)
    res = worker._list({"principal": "external:muse"}, {})
    assert res["count"] == 1
    assert res["jobs"][0]["job_id"] == out["job_id"]


def test_job_runner_skriver_logs_og_exit_json(tmp_path, monkeypatch):
    monkeypatch.setattr(worker, "WORK_ROOT", str(tmp_path))
    (tmp_path / "muse" / "repo").mkdir(parents=True)
    job_dir = tmp_path / "muse" / "jobs" / "job-000000000001"
    job_dir.mkdir(parents=True)
    (job_dir / "meta.json").write_text(json.dumps({
        "job_id": "job-000000000001", "principal": "external:muse",
        "argv": ["echo", "hej"], "timeout_s": 60, "started_at": "x", "pid": 1,
    }))

    class _FakeProc:
        returncode = 0

        def __init__(self):
            self.stdout = io.BytesIO(b"hej\n")
            self.stderr = io.BytesIO(b"")

        def wait(self, timeout=None):
            return 0

    monkeypatch.setattr(worker.subprocess, "Popen", lambda *a, **k: _FakeProc())
    rc = worker._job_runner(str(job_dir))
    assert rc == 0
    assert (job_dir / "stdout.log").read_text() == "hej\n"
    ex = json.loads((job_dir / "exit.json").read_text())
    assert ex["exit_code"] == 0
    assert ex["timed_out"] is False
    assert ex["output_truncated"] is False


def test_job_runner_streamer_output_under_koersel(tmp_path, monkeypatch):
    """Output skal være læsbart mens jobbet kører, ikke først ved afslutning."""
    monkeypatch.setattr(worker, "WORK_ROOT", str(tmp_path))
    (tmp_path / "muse" / "repo").mkdir(parents=True)
    job_dir = tmp_path / "muse" / "jobs" / "job-000000000002"
    job_dir.mkdir(parents=True)
    (job_dir / "meta.json").write_text(json.dumps({
        "job_id": "job-000000000002", "principal": "external:muse",
        "argv": ["echo", "hej"], "timeout_s": 60, "started_at": "x", "pid": 1,
    }))
    seen: dict[str, str] = {}

    class _FakeProc:
        returncode = 0

        def __init__(self):
            self.stdout = io.BytesIO(b"del1\n")
            self.stderr = io.BytesIO(b"")

        def wait(self, timeout=None):
            # Mens jobbet stadig kører: pumpen skal have skrevet til logfilen.
            for _ in range(500):
                p = job_dir / "stdout.log"
                if p.is_file() and p.stat().st_size > 0:
                    seen["during"] = p.read_text()
                    return 0
                time.sleep(0.01)
            return 0

    monkeypatch.setattr(worker.subprocess, "Popen", lambda *a, **k: _FakeProc())
    worker._job_runner(str(job_dir))
    assert seen["during"] == "del1\n"


def test_pump_haandhaever_loftet_under_koersel(tmp_path, monkeypatch):
    monkeypatch.setattr(worker, "MAX_JOB_LOG_BYTES", 8)
    dst = tmp_path / "stdout.log"
    truncated = {"flag": False}
    worker._pump(io.BytesIO(b"x" * 100), dst, truncated)
    assert dst.read_bytes() == b"x" * 8
    assert truncated["flag"] is True
    assert worker._truncated_marker(tmp_path).is_file()


def test_pump_skriver_markør_og_output_flagger_under_koersel(tmp_path, monkeypatch):
    """output_truncated er True mens jobbet kører — ikke først når exit.json findes."""
    monkeypatch.setattr(worker, "MAX_JOB_LOG_BYTES", 8)
    out = _fake_start(tmp_path, monkeypatch)
    job_dir = tmp_path / "muse" / "jobs" / out["job_id"]
    truncated = {"flag": False}
    worker._pump(io.BytesIO(b"x" * 100), job_dir / "stdout.log", truncated)
    assert worker._truncated_marker(job_dir).is_file()
    o = worker._output({"principal": "external:muse"}, {"job_id": out["job_id"]})
    assert o["output_truncated"] is True
    st = worker._status({"principal": "external:muse"}, {"job_id": out["job_id"]})
    assert st["output_truncated"] is True


def test_cancel_efter_cap_baerer_trunkeret_flag(tmp_path, monkeypatch):
    """En cancel efter loftet må ikke skrive en syntetisk exit.json der skjuler afkortningen."""
    monkeypatch.setattr(worker, "MAX_JOB_LOG_BYTES", 8)
    out = _fake_start(tmp_path, monkeypatch)
    job_dir = tmp_path / "muse" / "jobs" / out["job_id"]
    worker._pump(io.BytesIO(b"x" * 100), job_dir / "stdout.log", {"flag": False})
    monkeypatch.setattr(worker.os, "killpg", lambda pid, sig: None)
    clock = {"t": 0.0}

    def _mono():
        clock["t"] += 1.0
        return clock["t"]

    monkeypatch.setattr(worker.time, "monotonic", _mono)
    res = worker._cancel({"principal": "external:muse"}, {"job_id": out["job_id"]})
    assert res["status"] == "cancelled"
    ex = json.loads((job_dir / "exit.json").read_text())
    assert ex["output_truncated"] is True


def test_job_runner_haandhaever_loft_og_markerer_trunkeret(tmp_path, monkeypatch):
    monkeypatch.setattr(worker, "WORK_ROOT", str(tmp_path))
    monkeypatch.setattr(worker, "MAX_JOB_LOG_BYTES", 8)
    (tmp_path / "muse" / "repo").mkdir(parents=True)
    job_dir = tmp_path / "muse" / "jobs" / "job-000000000003"
    job_dir.mkdir(parents=True)
    (job_dir / "meta.json").write_text(json.dumps({
        "job_id": "job-000000000003", "principal": "external:muse",
        "argv": ["echo", "hej"], "timeout_s": 60, "started_at": "x", "pid": 1,
    }))

    class _FakeProc:
        returncode = 0

        def __init__(self):
            self.stdout = io.BytesIO(b"y" * 100)
            self.stderr = io.BytesIO(b"z" * 50)

        def wait(self, timeout=None):
            return 0

    monkeypatch.setattr(worker.subprocess, "Popen", lambda *a, **k: _FakeProc())
    worker._job_runner(str(job_dir))
    assert (job_dir / "stdout.log").stat().st_size == 8
    assert (job_dir / "stderr.log").stat().st_size == 8
    ex = json.loads((job_dir / "exit.json").read_text())
    assert ex["output_truncated"] is True


def test_output_laeser_ikke_hele_filen(tmp_path, monkeypatch):
    """_output må kun læse det udsnit der spørges om, ikke hele loggen i RAM."""
    out = _fake_start(tmp_path, monkeypatch)
    job_dir = tmp_path / "muse" / "jobs" / out["job_id"]
    (job_dir / "stdout.log").write_bytes(b"a" * 100 + b"HEJ" + b"b" * 100)

    def _forbudt(self):
        raise AssertionError("read_bytes må ikke bruges")

    monkeypatch.setattr(worker.Path, "read_bytes", _forbudt)
    o = worker._output({"principal": "external:muse"}, {
        "job_id": out["job_id"], "offset": 100, "limit": 3,
    })
    assert o["data"] == "HEJ"
    assert o["size"] == 203
    assert o["next_offset"] == 103


def test_output_stor_fil_laeser_kun_limit(tmp_path, monkeypatch):
    out = _fake_start(tmp_path, monkeypatch)
    job_dir = tmp_path / "muse" / "jobs" / out["job_id"]
    (job_dir / "stdout.log").write_bytes(b"x" * 3_000_000 + b"SLUT")
    o = worker._output({"principal": "external:muse"}, {
        "job_id": out["job_id"], "offset": 3_000_000, "limit": 4,
    })
    assert o["data"] == "SLUT"
    assert o["size"] == 3_000_004


def test_output_offset_ved_og_over_eof(tmp_path, monkeypatch):
    out = _fake_start(tmp_path, monkeypatch)
    job_dir = tmp_path / "muse" / "jobs" / out["job_id"]
    (job_dir / "stdout.log").write_text("abc")
    o = worker._output({"principal": "external:muse"}, {"job_id": out["job_id"], "offset": 3})
    assert o["data"] == "" and o["eof"] is True and o["next_offset"] == 3
    o2 = worker._output({"principal": "external:muse"}, {"job_id": out["job_id"], "offset": 99})
    assert o2["data"] == "" and o2["eof"] is True


def test_job_id_valideres(tmp_path, monkeypatch):
    _repo(tmp_path, monkeypatch)
    with pytest.raises(worker.WorkerError) as exc:
        worker._status({"principal": "external:muse"}, {"job_id": "../etc/passwd"})
    assert exc.value.code == "INVALID_PARAMS"


def test_start_afviser_forkert_commit(tmp_path, monkeypatch):
    _repo(tmp_path, monkeypatch)
    _fake_git(monkeypatch, head="a" * 40)
    monkeypatch.setattr(worker.subprocess, "Popen", lambda *a, **k: _FakePopen())
    with pytest.raises(worker.WorkerError) as exc:
        worker._start({"principal": "external:muse"}, {
            "argv": ["echo", "hej"], "expected_commit": "b" * 40,
        })
    assert exc.value.code == "REVISION_MISMATCH"


def test_start_afviser_forkert_tree(tmp_path, monkeypatch):
    _repo(tmp_path, monkeypatch)
    _fake_git(monkeypatch, head="a" * 40, tree="b" * 40)
    monkeypatch.setattr(worker.subprocess, "Popen", lambda *a, **k: _FakePopen())
    with pytest.raises(worker.WorkerError) as exc:
        worker._start({"principal": "external:muse"}, {
            "argv": ["true"], "expected_tree": "c" * 40,
        })
    assert exc.value.code == "TREE_MISMATCH"


def test_start_afviser_dirty_trae_naar_kraevet(tmp_path, monkeypatch):
    _repo(tmp_path, monkeypatch)
    _fake_git(monkeypatch, head="a" * 40, tree="b" * 40, dirty=True)
    monkeypatch.setattr(worker.subprocess, "Popen", lambda *a, **k: _FakePopen())
    with pytest.raises(worker.WorkerError) as exc:
        worker._start({"principal": "external:muse"}, {
            "argv": ["true"], "require_clean_tree": True,
        })
    assert exc.value.code == "DIRTY_TREE"


def test_start_kvitterer_revision_og_tree(tmp_path, monkeypatch):
    _repo(tmp_path, monkeypatch)
    _fake_git(monkeypatch, head="a" * 40, tree="b" * 40)
    monkeypatch.setattr(worker.subprocess, "Popen", lambda *a, **k: _FakePopen())
    out = worker._start({"principal": "external:muse"}, {
        "argv": ["true"], "expected_commit": "a" * 40,
    })
    assert out["revision"] == "a" * 40
    assert out["tree"] == "b" * 40
    meta = json.loads((tmp_path / "muse" / "jobs" / out["job_id"] / "meta.json").read_text())
    assert meta["revision"] == "a" * 40 and meta["tree"] == "b" * 40


def test_runner_markerer_revision_drift(tmp_path, monkeypatch):
    monkeypatch.setattr(worker, "WORK_ROOT", str(tmp_path))
    (tmp_path / "muse" / "repo").mkdir(parents=True)
    job_dir = tmp_path / "muse" / "jobs" / "job-000000000004"
    job_dir.mkdir(parents=True)
    (job_dir / "meta.json").write_text(json.dumps({
        "job_id": "job-000000000004", "principal": "external:muse",
        "argv": ["echo", "hej"], "timeout_s": 60, "started_at": "x", "pid": 1,
        "revision": "a" * 40, "tree": "b" * 40,
    }))
    _fake_git(monkeypatch, head="c" * 40, tree="b" * 40)

    class _FakeProc:
        returncode = 0

        def __init__(self):
            self.stdout = io.BytesIO(b"")
            self.stderr = io.BytesIO(b"")

        def wait(self, timeout=None):
            return 0

    monkeypatch.setattr(worker.subprocess, "Popen", lambda *a, **k: _FakeProc())
    worker._job_runner(str(job_dir))
    ex = json.loads((job_dir / "exit.json").read_text())
    assert ex["revision_drifted"] is True


def test_start_afviser_naar_samlet_joblog_er_naaet(tmp_path, monkeypatch):
    _repo(tmp_path, monkeypatch)
    _fake_git(monkeypatch)
    monkeypatch.setattr(worker.subprocess, "Popen", lambda *a, **k: _FakePopen())
    monkeypatch.setattr(worker, "MAX_JOB_LOG_BYTES", 20)
    monkeypatch.setattr(worker, "MAX_JOB_LOG_BYTES_PER_PRINCIPAL", 100)
    jobs = tmp_path / "muse" / "jobs"
    (jobs / "job-000000000001").mkdir(parents=True)
    (jobs / "job-000000000001" / "stdout.log").write_bytes(b"x" * 60)
    (jobs / "job-000000000001" / "stderr.log").write_bytes(b"y" * 60)
    with pytest.raises(worker.WorkerError) as exc:
        worker._start({"principal": "external:muse"}, {"argv": ["true"]})
    assert exc.value.code == "JOB_LOG_LIMIT"


def test_start_taeller_kun_principalens_egne_logfiler(tmp_path, monkeypatch):
    _repo(tmp_path, monkeypatch)
    _fake_git(monkeypatch)
    monkeypatch.setattr(worker.subprocess, "Popen", lambda *a, **k: _FakePopen())
    monkeypatch.setattr(worker, "MAX_JOB_LOG_BYTES", 20)
    monkeypatch.setattr(worker, "MAX_JOB_LOG_BYTES_PER_PRINCIPAL", 100)
    jobs = tmp_path / "muse" / "jobs"
    (jobs / "job-000000000001").mkdir(parents=True)
    (jobs / "job-000000000001" / "stdout.log").write_bytes(b"x" * 60)
    # en anden principal og en ikke-job-mappe må ikke tælle med
    (tmp_path / "gpt" / "jobs" / "job-000000000002").mkdir(parents=True)
    (tmp_path / "gpt" / "jobs" / "job-000000000002" / "stdout.log").write_bytes(b"z" * 500)
    (jobs / "not-a-job").mkdir()
    (jobs / "not-a-job" / "stdout.log").write_bytes(b"q" * 500)
    out = worker._start({"principal": "external:muse"}, {"argv": ["true"]})
    assert out["status"] == "running"


def test_start_reserverer_for_levende_job_med_tom_log(tmp_path, monkeypatch):
    _repo(tmp_path, monkeypatch)
    _fake_git(monkeypatch)
    monkeypatch.setattr(worker.subprocess, "Popen", lambda *a, **k: _FakePopen())
    monkeypatch.setattr(worker, "MAX_JOB_LOG_BYTES", 20)
    monkeypatch.setattr(worker, "MAX_JOB_LOG_BYTES_PER_PRINCIPAL", 60)
    jobs = tmp_path / "muse" / "jobs"
    live = jobs / "job-000000000001"
    live.mkdir(parents=True)
    (live / "meta.json").write_text(json.dumps({"job_id": "job-000000000001", "pid": 4242}))
    monkeypatch.setattr(worker, "_pid_alive", lambda pid: True)
    # ingen logfiler endnu — men jobbet lever og har reserveret plads
    with pytest.raises(worker.WorkerError) as exc:
        worker._start({"principal": "external:muse"}, {"argv": ["true"]})
    assert exc.value.code == "JOB_LOG_LIMIT"


def test_start_afviser_naar_reservationen_overstiger_loftet(tmp_path, monkeypatch):
    _repo(tmp_path, monkeypatch)
    _fake_git(monkeypatch)
    monkeypatch.setattr(worker.subprocess, "Popen", lambda *a, **k: _FakePopen())
    monkeypatch.setattr(worker, "MAX_JOB_LOG_BYTES", 60)
    monkeypatch.setattr(worker, "MAX_JOB_LOG_BYTES_PER_PRINCIPAL", 100)
    with pytest.raises(worker.WorkerError) as exc:
        worker._start({"principal": "external:muse"}, {"argv": ["true"]})
    assert exc.value.code == "JOB_LOG_LIMIT"


def test_job_log_bytes_afviser_ukendt_stat(tmp_path, monkeypatch):
    root = tmp_path / "jobs"
    (root / "job-000000000001").mkdir(parents=True)
    log = root / "job-000000000001" / "stdout.log"
    log.write_bytes(b"x")
    real_stat = worker.Path.stat

    def _boom(self, *a, **k):
        if self == log:
            raise PermissionError("nægtet")
        return real_stat(self, *a, **k)

    monkeypatch.setattr(worker.Path, "stat", _boom)
    with pytest.raises(worker.WorkerError) as exc:
        worker._job_log_bytes(root)
    assert exc.value.code == "JOB_LOG_UNKNOWN"


def test_to_samtidige_starter_kan_ikke_begge_reservere(tmp_path, monkeypatch):
    import threading

    _repo(tmp_path, monkeypatch)
    _fake_git(monkeypatch)
    monkeypatch.setattr(worker.subprocess, "Popen", lambda *a, **k: _FakePopen())
    monkeypatch.setattr(worker, "MAX_JOB_LOG_BYTES", 20)
    monkeypatch.setattr(worker, "MAX_JOB_LOG_BYTES_PER_PRINCIPAL", 60)
    monkeypatch.setattr(worker, "_pid_alive", lambda pid: True)
    results: list[str] = []
    lock = threading.Lock()

    def go() -> None:
        try:
            worker._start({"principal": "external:muse"}, {"argv": ["true"]})
            outcome = "running"
        except worker.WorkerError as exc:
            outcome = exc.code
        with lock:
            results.append(outcome)

    threads = [threading.Thread(target=go) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == ["JOB_LOG_LIMIT", "running"]


def test_doed_runner_frigiver_logreservationen(tmp_path, monkeypatch):
    _repo(tmp_path, monkeypatch)
    _fake_git(monkeypatch)
    monkeypatch.setattr(worker.subprocess, "Popen", lambda *a, **k: _FakePopen())
    monkeypatch.setattr(worker, "MAX_JOB_LOG_BYTES", 20)
    monkeypatch.setattr(worker, "MAX_JOB_LOG_BYTES_PER_PRINCIPAL", 60)
    jobs = tmp_path / "muse" / "jobs"
    dead = jobs / "job-000000000001"
    dead.mkdir(parents=True)
    (dead / "meta.json").write_text(json.dumps({"job_id": "job-000000000001", "pid": 4242}))
    monkeypatch.setattr(worker, "_pid_alive", lambda pid: False)
    # runneren er død uden exit.json — dens reservation skal ikke blokere et nyt job
    out = worker._start({"principal": "external:muse"}, {"argv": ["true"]})
    assert out["status"] == "running"


def test_live_job_count_taeller_kun_levende_runnere(tmp_path, monkeypatch):
    root = tmp_path / "jobs"
    for job_id, pid in (("job-000000000001", 111), ("job-000000000002", 222)):
        d = root / job_id
        d.mkdir(parents=True)
        (d / "meta.json").write_text(json.dumps({"job_id": job_id, "pid": pid}))
    finished = root / "job-000000000003"
    finished.mkdir()
    (finished / "meta.json").write_text(json.dumps({"job_id": "job-000000000003", "pid": 333}))
    (finished / "exit.json").write_text("{}")
    monkeypatch.setattr(worker, "_pid_alive", lambda pid: pid == 111)
    assert worker._live_job_count(root) == 1
