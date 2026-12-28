"""Tests for principal-exec-workeren på Nexus — patch-proposal-broen.

Dækker: diff gemmes som version-bundet artefakt under principalens
proposals-mappe, base_revision verificeres mod worktreets HEAD, og
patch_read læser den tilbage. Workeren må aldrig skrive i /repo.
"""
from __future__ import annotations

import hashlib
import json
import subprocess

import pytest

from core.services import nexus_principal_exec_worker as worker


def _fake_git(monkeypatch, *, head="a" * 40, exists=True, ancestor=True):
    calls = []

    def _git(repo, scratch, args):
        calls.append(list(args))
        if args[:2] == ["rev-parse", "HEAD"]:
            return subprocess.CompletedProcess(args, 0, stdout=head + "\n", stderr="")
        if args[:1] == ["cat-file"]:
            return subprocess.CompletedProcess(args, 0 if exists else 128, stdout="", stderr="")
        if args[:1] == ["merge-base"]:
            return subprocess.CompletedProcess(args, 0 if ancestor else 1, stdout="", stderr="")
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

        def wait(self, timeout=None):
            return 0

    def _fake_popen(cmd, **kwargs):
        kwargs["stdout"].write(b"hej\n")
        kwargs["stdout"].flush()
        return _FakeProc()

    monkeypatch.setattr(worker.subprocess, "Popen", _fake_popen)
    rc = worker._job_runner(str(job_dir))
    assert rc == 0
    assert (job_dir / "stdout.log").read_text() == "hej\n"
    ex = json.loads((job_dir / "exit.json").read_text())
    assert ex["exit_code"] == 0
    assert ex["timed_out"] is False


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

        def wait(self, timeout=None):
            # Mens jobbet stadig kører: logfilen skal allerede have indhold.
            seen["during"] = (job_dir / "stdout.log").read_text()
            return 0

    def _fake_popen(cmd, **kwargs):
        kwargs["stdout"].write(b"del1\n")
        kwargs["stdout"].flush()
        return _FakeProc()

    monkeypatch.setattr(worker.subprocess, "Popen", _fake_popen)
    worker._job_runner(str(job_dir))
    assert seen["during"] == "del1\n"


def test_job_id_valideres(tmp_path, monkeypatch):
    _repo(tmp_path, monkeypatch)
    with pytest.raises(worker.WorkerError) as exc:
        worker._status({"principal": "external:muse"}, {"job_id": "../etc/passwd"})
    assert exc.value.code == "INVALID_PARAMS"
