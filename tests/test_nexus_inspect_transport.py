"""Tests for SSH-transporten mellem gatewayen og inspect-workeren på Nexus."""
from __future__ import annotations

import json

import pytest

from core.services import nexus_inspect_transport as transport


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


def test_ssh_transport_timeout_raises(monkeypatch) -> None:
    import subprocess as real_subprocess

    def _boom(*a, **k):
        raise real_subprocess.TimeoutExpired(cmd="ssh", timeout=1)

    monkeypatch.setattr(transport.subprocess, "run", _boom)
    fn = transport.make_ssh_worker()
    with pytest.raises(transport.TransportError) as exc:
        fn({"workspace_root": "/x"}, "inspect.status", {})
    assert "TimeoutExpired" in str(exc.value)


def test_ssh_transport_empty_stdout_raises(monkeypatch) -> None:
    class _Proc:
        returncode = 255
        stdout = ""
        stderr = "Permission denied (publickey)\n"

    monkeypatch.setattr(transport.subprocess, "run", lambda *a, **k: _Proc())
    fn = transport.make_ssh_worker()
    with pytest.raises(transport.TransportError) as exc:
        fn({"workspace_root": "/x"}, "inspect.status", {})
    assert "Permission denied" in str(exc.value)
