"""Chat terminal route: cwd contained to the repo and owner-only access."""
import asyncio
import subprocess
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

import apps.api.jarvis_api.routes.chat  # noqa: F401  (chat loads first; it imports the router back)
from apps.api.jarvis_api.routes import chat_terminal_routes as routes


def _repo(monkeypatch, tmp_path):
    monkeypatch.setattr(routes._chat, "_repo_root", lambda: tmp_path)
    return tmp_path


def test_cwd_outside_the_repo_falls_back_to_the_repo(monkeypatch, tmp_path):
    repo = _repo(monkeypatch, tmp_path)
    out = routes._terminal_run_sync("pwd", "../../")
    assert out["stdout"].strip() == str(repo)


def test_an_absolute_cwd_outside_the_repo_falls_back(monkeypatch, tmp_path):
    repo = _repo(monkeypatch, tmp_path / "repo")
    repo.mkdir()
    out = routes._terminal_run_sync("pwd", "/tmp")
    assert out["stdout"].strip() == str(repo)


def test_a_cwd_inside_the_repo_is_used(monkeypatch, tmp_path):
    repo = _repo(monkeypatch, tmp_path)
    sub = repo / "sub"
    sub.mkdir()
    out = routes._terminal_run_sync("pwd", "sub")
    assert out["stdout"].strip() == str(sub)


def test_a_timeout_is_reported_as_exit_minus_one(monkeypatch, tmp_path):
    _repo(monkeypatch, tmp_path)

    def _boom(*a, **k):
        raise subprocess.TimeoutExpired(cmd="x", timeout=60)

    monkeypatch.setattr(subprocess, "run", _boom)
    out = routes._terminal_run_sync("sleep 100", "")
    assert out["exit_code"] == -1
    assert "timeout" in out["stderr"]


def test_an_empty_command_is_a_no_op(monkeypatch):
    from core.identity import workspace_context
    monkeypatch.setattr(workspace_context, "current_user_id", lambda: None)
    out = asyncio.run(routes.chat_terminal_run(routes._TerminalRunBody(command="  ")))
    assert out == {"stdout": "", "stderr": "", "exit_code": 0}


def test_a_non_owner_is_refused(monkeypatch):
    from core.identity import users, workspace_context
    monkeypatch.setattr(workspace_context, "current_user_id", lambda: "u1")
    monkeypatch.setattr(users, "find_user_by_discord_id",
                        lambda uid: SimpleNamespace(role="member"))
    with pytest.raises(HTTPException) as exc:
        asyncio.run(routes.chat_terminal_run(routes._TerminalRunBody(command="ls")))
    assert exc.value.status_code == 403
