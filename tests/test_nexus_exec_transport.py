"""Tests for SSH-transporten til exec-workeren på Nexus."""
from __future__ import annotations

import json

import pytest

from core.services import nexus_exec_transport as exec_transport
from core.services import nexus_inspect_transport as inspect_transport


def test_exec_worker_bruger_exec_scriptet_og_330s_timeout(monkeypatch) -> None:
    captured = {}

    class _Proc:
        returncode = 0
        stdout = json.dumps({"ok": True, "result": {"exit_code": 0, "stdout": "hej\n"}}) + "\n"
        stderr = ""

    def _run(cmd, **kwargs):
        captured["cmd"] = cmd
        captured["kwargs"] = kwargs
        return _Proc()

    monkeypatch.setattr(inspect_transport.subprocess, "run", _run)
    fn = exec_transport.make_exec_worker(host="10.0.0.155", user="bs")
    out = fn({"workspace_root": "/srv/nexus-inspect/snapshot"}, "exec.run", {"argv": ["echo", "hej"]})
    assert out == {"exit_code": 0, "stdout": "hej\n"}
    assert exec_transport.EXEC_WORKER in captured["cmd"]
    assert captured["kwargs"]["timeout"] == exec_transport.EXEC_SSH_TIMEOUT_S == 330


def test_principal_worker_vaelger_ssh_bruger_og_worker_pr_principal(monkeypatch) -> None:
    captured = []

    class _Proc:
        returncode = 0
        stdout = json.dumps({"ok": True, "result": {"exit_code": 0}}) + "\n"
        stderr = ""

    def _run(cmd, **kwargs):
        captured.append(cmd)
        return _Proc()

    monkeypatch.setattr(inspect_transport.subprocess, "run", _run)
    worker = exec_transport.make_principal_worker(host="10.0.0.155")
    worker({"principal": "external:chatgpt"}, "exec.run", {"argv": ["id", "-u"]})
    worker({"principal": "external:muse"}, "exec.run", {"argv": ["id", "-u"]})
    assert "gpt@10.0.0.155" in captured[0]
    assert "/srv/nexus-work/gpt/nexus_exec_worker.py" in captured[0]
    assert "muse@10.0.0.155" in captured[1]
    assert "/srv/nexus-work/muse/nexus_exec_worker.py" in captured[1]


def test_principal_worker_afviser_ukendt_principal_uden_ssh(monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(inspect_transport.subprocess, "run", lambda *a, **k: calls.append(a))
    worker = exec_transport.make_principal_worker()
    with pytest.raises(exec_transport.TransportError) as exc:
        worker({"principal": "external:ukendt"}, "exec.run", {"argv": ["true"]})
    assert "UNKNOWN_PRINCIPAL" in str(exc.value)
    assert calls == []


def test_exec_worker_raises_paa_worker_fejl(monkeypatch) -> None:
    class _Proc:
        returncode = 2
        stdout = json.dumps({"ok": False, "error": {"code": "EXEC_TIMEOUT", "reason": "x"}}) + "\n"
        stderr = ""

    monkeypatch.setattr(inspect_transport.subprocess, "run", lambda *a, **k: _Proc())
    fn = exec_transport.make_exec_worker()
    with pytest.raises(exec_transport.TransportError) as exc:
        fn({"workspace_root": "/srv/nexus-inspect/snapshot"}, "exec.run", {"argv": ["true"]})
    assert "EXEC_TIMEOUT" in str(exc.value)
