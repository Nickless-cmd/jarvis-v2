"""Independent shell reads share a wave without sharing a persistent PTY."""
import json
import subprocess
import threading

import pytest

from core.services import operator_channel
from core.services import parallel_shell_reads as reads

A = "cd /tmp && echo 'first' && grep -rn 'abc' core/ --include=*.py | head -20"
B = r'''cd /tmp && grep -n "abc\|def" tests/test_*.py && sed -n '5,10p' b.py'''


def call(cmd, wrapped=False):
    name, args = "bash", {"command": cmd}
    if wrapped:
        name, args = "call_loaded_tool", {"navn": name, "argumenter": json.dumps(args)}
    return {"function": {"name": name, "arguments": json.dumps(args)}}


@pytest.mark.parametrize("cmd", [
    "cat relative", "cd .. && cat file", "cd /tmp && cat *", "cd /tmp && grep foo *.py",
    "cat /tmp/a; cat /tmp/b", "cat /tmp/a &", "cat /tmp/a > out", "cat /tmp/a\npwd",
    "sed -i '3p' /tmp/a", "sed -n '3w out' /tmp/a", "grep --help /tmp/a",
    'grep "$(date)" /tmp/a', "cat /tmp/a | tee /tmp/out", "grep foo /tmp/a | grep -r bar",
    "cd /tmp && python test.py", "cd /tmp && pytest", "cd /tmp && export X=1 && cat a",
    "cd /tmp && echo ok", "tail -f /tmp/log", "bash -c 'cat /tmp/a'", "cat /tmp/$x", "cd /tmp && grep * a",
])
def test_state_changes_dynamic_or_unknown_commands_are_barriers(cmd):
    assert reads.read_directory(cmd) is None


def test_directory_and_operator_boundaries(monkeypatch):
    calls = [call(c, i % 2) for i, c in enumerate(
        [A, B, A, B, "pwd", "cat /x", "wc -l /y", A, B.replace("/tmp", "/opt")])]
    groups = [[i] for i in range(len(calls))]
    monkeypatch.setattr(operator_channel, "is_open", lambda sid: sid == "operator")
    assert reads.group_shell_reads(calls, groups, "server") == [[0, 1, 2], [3], [4], [5, 6], [7], [8]]
    for sid in ("", "operator"):
        assert reads.group_shell_reads(calls, groups, sid) == groups
    kinds = {0: "run", 1: "run"}
    payloads = {i: dict(name="bash", arguments={"command": c}) for i, c in enumerate((A, B))}
    assert list(reads.checked_groups([[0, 1]], kinds, payloads, "operator")) == [[0], [1]]
    payloads[1]["arguments"]["_runtime_session_id"] = "operator"
    assert list(reads.checked_groups([[0, 1]], kinds, payloads, "server")) == [[0], [1]]
    del payloads[1]["arguments"]["_runtime_session_id"]
    payloads[1]["arguments"]["command"] = "make"
    assert list(reads.checked_groups([[0, 1]], kinds, payloads, "server")) == [[0], [1]]


@pytest.mark.parametrize("mode,force", [("on", True), ("on", False), ("off", False)])
def test_executor_reaches_both_shell_paths_and_preserves_order(monkeypatch, tmp_path, mode, force):
    from core.services import simple_tool_executor as executor
    from core.tools import bash_session, simple_tools, simple_tools_web as web, streaming_subprocess

    monkeypatch.setenv("JARVIS_TOOL_CONCURRENCY_MODE", mode)
    monkeypatch.setattr(operator_channel, "is_open", lambda sid: False)
    monkeypatch.setattr(operator_channel, "maybe_reroute_bash", lambda *a, **kw: None)
    monkeypatch.setattr(executor, "_finalize_call", lambda token, raw, **kw: raw)
    monkeypatch.setattr(web, "_get_or_open_default_bash_session", lambda scope: "test")
    monkeypatch.setattr(simple_tools, "execute_tool_force" if force else "execute_tool",
                        lambda name, args: web._exec_bash(args))
    cmds = [f"cat {tmp_path}/{name}" for name in ("first", "second")]
    for name in ("first", "second"):
        (tmp_path / name).write_text(name)
    calls = [dict(call(c, i == 1), id=str(i)) for i, c in enumerate(cmds)]
    plan = [("run", dict(name="bash", arguments={"command": c, "_runtime_session_id": "test"}), str(i))
            for i, c in enumerate(cmds)]
    arrived = threading.Barrier(2, timeout=5)
    routes = {}
    original = streaming_subprocess.run_streaming

    def once(*args, **kwargs):
        routes[reads.isolated_read.get()] = "once"
        arrived.wait()
        return original(*args, **kwargs)

    def persistent(args):
        routes[args["command"]] = "persistent"
        if mode == "on":
            arrived.wait()
        output = subprocess.check_output(["bash", "-c", args["command"]], text=True)
        return dict(status="ok", exit_code=0, output=output)

    monkeypatch.setattr(streaming_subprocess, "run_streaming", once)
    monkeypatch.setattr(bash_session, "_exec_bash_session_run", persistent)
    out = executor._execute_simple_tool_calls(calls, session_id="test", prepared=(plan, None), force=force)
    assert routes == {cmds[0]: "once" if mode == "on" else "persistent", cmds[1]: "persistent"}, out
    assert [r["text"] for r in out] == ["first", "second"]
    assert reads.isolated_read.get() is None


def test_parallel_read_drains_but_bounds_streams(tmp_path):
    from core.tools.streaming_subprocess import run_streaming
    cmd = "head -c 1048577 /dev/zero"
    token = reads.isolated_read.set(cmd)
    try:
        result = run_streaming(["bash", "-c", cmd], cwd=str(tmp_path), timeout_s=5, on_output=None)
    finally:
        reads.isolated_read.reset(token)
    assert result.exit_code == 0
    assert result.stdout.count("\0") == 1024 * 1024
    assert result.stdout.count("truncated") == 1


def test_isolated_read_still_requires_approval(monkeypatch):
    from core.tools import bash_godkendelse, simple_tools_web, streaming_subprocess
    monkeypatch.setattr(operator_channel, "maybe_reroute_bash", lambda *a, **kw: None)
    monkeypatch.setattr(bash_godkendelse, "godkendelsessvar", lambda *a: {"status": "approval_needed"})
    monkeypatch.setattr(streaming_subprocess, "run_streaming", lambda *a, **kw: pytest.fail("unapproved"))
    token = reads.isolated_read.set(A)
    try:
        assert simple_tools_web._exec_bash({"command": A}) == {"status": "approval_needed"}
    finally:
        reads.isolated_read.reset(token)


def test_channel_status_error_preserves_serial_dispatch(monkeypatch):
    def unavailable(sid):
        raise RuntimeError("offline")
    monkeypatch.setattr(operator_channel, "is_open", unavailable)
    assert reads.group_shell_reads([call(A), call(B)], [[0], [1]], "server") == [[0], [1]]
    payloads = {i: dict(name="bash", arguments={"command": c}) for i, c in enumerate((A, B))}
    groups = reads.checked_groups([[0, 1]], {0: "run", 1: "run"}, payloads, "server")
    assert list(groups) == [[0], [1]]
