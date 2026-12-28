"""Tests for Nexus inspect-workeren, SSH-transporten og snapshot-scriptet."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from core.services import nexus_inspect_transport as transport
from core.services import nexus_inspect_worker as worker


def _git(root: Path, *args: str) -> None:
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": "/nonexistent",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.invalid",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.invalid",
    }
    proc = subprocess.run(["git", *args], cwd=root, env=env, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "snapshot"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    (root / "a.txt").write_text("linje 1\nlinje 2\nlinje 3\n", encoding="utf-8")
    (root / "b.txt").write_text("hej\n", encoding="utf-8")
    _git(root, "add", "a.txt", "b.txt")
    _git(root, "commit", "-q", "-m", "første")
    (root / "a.txt").write_text("linje 1\nlinje 2 ændret\nlinje 3\n", encoding="utf-8")
    _git(root, "add", "a.txt")
    _git(root, "commit", "-q", "-m", "anden")
    return root


def _session(root: Path) -> dict:
    return {"workspace_root": str(root)}


def test_status_reports_head_branch_and_clean_tree(repo: Path) -> None:
    out = worker.run_inspect(_session(repo), "inspect.status", {})
    assert out["branch"] == "main"
    assert len(out["head"]) == 40
    assert out["changed_files"] == 0


def test_read_returns_line_range_and_total(repo: Path) -> None:
    out = worker.run_inspect(_session(repo), "inspect.read", {"path": "a.txt", "start": 2, "end": 2})
    assert out["text"] == "linje 2 ændret"
    assert out["start_line"] == 2 and out["end_line"] == 2
    assert out["total_lines"] == 3
    assert out["truncated"] is False


def test_read_missing_file_is_not_found(repo: Path) -> None:
    with pytest.raises(worker.WorkerError) as exc:
        worker.run_inspect(_session(repo), "inspect.read", {"path": "nope.txt"})
    assert exc.value.code == "NOT_FOUND"


@pytest.mark.parametrize("bad", ["../udenfor.txt", "/etc/passwd", "sub\\..\\x"])
def test_read_rejects_escaping_paths(repo: Path, bad: str) -> None:
    with pytest.raises(worker.WorkerError) as exc:
        worker.run_inspect(_session(repo), "inspect.read", {"path": bad})
    assert exc.value.code == "PATH_OUTSIDE_WORKSPACE"


def test_read_rejects_symlink_out_of_root(repo: Path, tmp_path: Path) -> None:
    outside = tmp_path / "udenfor.txt"
    outside.write_text("hemmeligt", encoding="utf-8")
    (repo / "link.txt").symlink_to(outside)
    with pytest.raises(worker.WorkerError) as exc:
        worker.run_inspect(_session(repo), "inspect.read", {"path": "link.txt"})
    assert exc.value.code == "PATH_OUTSIDE_WORKSPACE"


def test_read_rejects_binary_file(repo: Path) -> None:
    (repo / "billede.bin").write_bytes(b"\x89PNG\x00\x00rest")
    with pytest.raises(worker.WorkerError) as exc:
        worker.run_inspect(_session(repo), "inspect.read", {"path": "billede.bin"})
    assert exc.value.code == "BINARY_FILE"


def test_log_returns_requested_lines(repo: Path) -> None:
    out = worker.run_inspect(_session(repo), "inspect.log", {"limit": 5})
    assert out["count"] == 2
    assert "anden" in out["lines"][0]


def test_diff_against_ref(repo: Path) -> None:
    out = worker.run_inspect(_session(repo), "inspect.diff", {"ref": "HEAD~1..HEAD"})
    assert "linje 2 ændret" in out["diff"]
    assert out["truncated"] is False


def test_diff_rejects_leading_dash_ref(repo: Path) -> None:
    with pytest.raises(worker.WorkerError) as exc:
        worker.run_inspect(_session(repo), "inspect.diff", {"ref": "--output=/tmp/x"})
    assert exc.value.code == "INVALID_PARAMS"


def test_unknown_operation_is_rejected(repo: Path) -> None:
    with pytest.raises(worker.WorkerError) as exc:
        worker.run_inspect(_session(repo), "inspect.write", {})
    assert exc.value.code == "OPERATION_NOT_ALLOWED"


def test_missing_snapshot_root_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(worker.WorkerError) as exc:
        worker.run_inspect({"workspace_root": str(tmp_path / "findes-ikke")}, "inspect.status", {})
    assert exc.value.code == "SNAPSHOT_UNAVAILABLE"


def test_cli_reads_json_stdin_and_prints_json(repo: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr("sys.stdin", __import__("io").StringIO(json.dumps({"session": _session(repo), "params": {"path": "b.txt"}})))
    code = worker.main(["--op", "inspect.read"])
    assert code == 0
    out = json.loads(capsys.readouterr().out.strip())
    assert out["ok"] is True
    assert out["result"]["text"] == "hej"


def test_cli_worker_error_returns_code_2(repo: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr("sys.stdin", __import__("io").StringIO(json.dumps({"session": _session(repo), "params": {"path": "../x"}})))
    code = worker.main(["--op", "inspect.read"])
    assert code == 2
    out = json.loads(capsys.readouterr().out.strip())
    assert out["ok"] is False
    assert out["error"]["code"] == "PATH_OUTSIDE_WORKSPACE"


def test_ssh_transport_returns_result(monkeypatch) -> None:
    captured = {}

    class _Proc:
        returncode = 0
        stdout = json.dumps({"ok": True, "result": {"head": "abc"}}) + "\n"
        stderr = ""

    def _run(cmd, **kwargs):
        captured["cmd"] = cmd
        captured["input"] = kwargs.get("input")
        return _Proc()

    monkeypatch.setattr(transport.subprocess, "run", _run)
    fn = transport.make_ssh_worker(host="10.0.0.155", user="bs")
    out = fn({"workspace_root": "/srv/nexus-inspect/snapshot"}, "inspect.status", {})
    assert out == {"head": "abc"}
    assert "bs@10.0.0.155" in captured["cmd"]
    assert "--op" in captured["cmd"]
    assert json.loads(captured["input"])["session"]["workspace_root"] == "/srv/nexus-inspect/snapshot"


def test_ssh_transport_worker_error_raises(monkeypatch) -> None:
    class _Proc:
        returncode = 2
        stdout = json.dumps({"ok": False, "error": {"code": "NOT_FOUND", "reason": "x"}}) + "\n"
        stderr = ""

    monkeypatch.setattr(transport.subprocess, "run", lambda *a, **k: _Proc())
    fn = transport.make_ssh_worker()
    with pytest.raises(transport.TransportError) as exc:
        fn({"workspace_root": "/x"}, "inspect.read", {"path": "nope"})
    assert "NOT_FOUND" in str(exc.value)


def test_snapshot_excludes_secrets_and_is_readonly(tmp_path: Path) -> None:
    from scripts import nexus_inspect_snapshot as snap

    src = tmp_path / "src"
    src.mkdir()
    (src / "kode.py").write_text("x = 1\n", encoding="utf-8")
    (src / ".env").write_text("SECRET=1\n", encoding="utf-8")
    (src / "node_modules").mkdir()
    (src / "node_modules" / "pakke.js").write_text("1\n", encoding="utf-8")
    dest = tmp_path / "snapshot"

    result = snap.build_snapshot(src, dest)

    assert result["readonly"] is True
    assert (dest / "kode.py").exists()
    assert not (dest / ".env").exists()
    assert not (dest / "node_modules").exists()
    assert not os.access(dest / "kode.py", os.W_OK)


def test_snapshot_restores_tracked_files_that_excludes_hit(tmp_path: Path) -> None:
    from scripts import nexus_inspect_snapshot as snap

    src = tmp_path / "src"
    src.mkdir()
    _git(src, "init", "-q", "-b", "main")
    (src / "kode.py").write_text("x = 1\n", encoding="utf-8")
    (src / "data.db").write_bytes(b"tracked-binary")
    _git(src, "add", "kode.py", "data.db")
    _git(src, "commit", "-q", "-m", "første")
    (src / ".env").write_text("SECRET=1\n", encoding="utf-8")
    dest = tmp_path / "snapshot"

    snap.build_snapshot(src, dest)

    assert (dest / "data.db").exists(), "tracked fil ramt af *.db-exclude skal gendannes"
    assert not (dest / ".env").exists()
