"""Structured, owner-visible Bash subcalls use the real PTC and Bash gates."""
import contextvars
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from core.identity import workspace_context as wc
from core.services import execution_budget as eb, operator_channel as oc, ptc_dispatch as pd
from core.services import parallel_shell_reads, run_autonomy_context as autonomy, workspace_trust
from core.services.prompt_sections.ptc_toolbox import build_ptc_toolbox_sdk, ptc_toolbox_section
from core.services.ptc_bridge import Call
from core.services.tool_execution_trace import BoundedOutputBuffer, bind_execution, emit_current_output
from core.services.visible_ptc_progress import PtcWave
from core.tools import streaming_subprocess, tool_scoping


@pytest.fixture
def visible(tmp_path, isolated_runtime, monkeypatch):
    sid = "synthetic"
    ctx = pd.for_run(run_id="r", round_key="r:round:0", session_id=sid, role="owner",
                     owner="tester", tool_scope="code", target="server:ptc", parent_call_id="batch")
    monkeypatch.setattr(eb, "_conn", lambda: sqlite3.connect(str(tmp_path / "budget.db")))
    monkeypatch.setattr(eb, "haarde_graenser", lambda: eb.Graenser(
        max_dispatched=20, max_concurrent=8, max_attempts=10, max_seconds=0.0))
    eb.aabn_runde(ctx.run_id, ctx.round_key, bestilt=10)
    root = tmp_path / "project"
    root.mkdir()
    (root / "log").write_text("first\nprivate\nlast\n")
    token = wc.set_context(workspace_name="default", user_id="tester", role="owner", session_id=sid)
    user = autonomy.set_user_present(True)
    trust = workspace_trust.current_trust_context()
    monkeypatch.setattr("core.services.ptc_bash_read.PROJECT_ROOT", root)
    workspace_trust.set_trust_context(kind="container", root="repo", trusted=True)
    try:
        with tool_scoping.tool_scope("code"):
            yield ctx, root
    finally:
        if trust:
            workspace_trust.set_trust_context(**trust)
        else:
            workspace_trust.clear_trust_context()
        autonomy.reset_user_present(user)
        wc.reset_context(token)


def test_sdk_prompt_and_runtime_agree(visible):
    ctx, root = visible
    names = pd.bindings_for(ctx)
    assert "bash_read" in names and "bash" not in names
    assert "tools.bash_read({" in ptc_toolbox_section()
    assert "bash_read" in build_ptc_toolbox_sdk().source
    with tool_scoping.tool_scope("chat"):
        assert "tools.bash_read({" not in ptc_toolbox_section()


def test_no_freeform_bash_or_cross_workspace(visible, tmp_path):
    ctx, root = visible
    dispatch = pd.build_dispatch(ctx, execute=lambda *_: pytest.fail("unexpected execution"))
    path = str(root / "log")
    (tmp_path / "outside").write_text("elsewhere")
    (root / "link").symlink_to(tmp_path / "outside")
    for args in [
        {"op": "cat"}, {"op": "tail", "lines": True}, {"op": "tail", "lines": 501},
        {"op": "tail", "path": path + " && pwd"}, {"op": "tail", "path": str(root / "link")},
        {"op": "lines", "path": str(tmp_path / "outside")}, {"op": "lines", "lines": 5},
        {"op": "head", "command": "pwd"}, {"op": "head", "_runtime_session_id": "other"},
        {"op": "tail", "cwd": "/tmp"}, {"op": "tail", "path": "log"},
    ]:
        assert not dispatch(Call(1, "bash_read", {"path": path, **args})).ok
    raw = {"command": f"head -n 1 {path}"}
    assert not dispatch(Call(1, "bash", raw)).ok
    assert not dispatch(Call(2, "call_loaded_tool", {"name": "bash", "arguments": raw})).ok


@pytest.mark.parametrize("reason", ["autonomous", "absent", "member", "chat", "local", "operator", "untrusted"])
def test_hidden_and_denied(visible, monkeypatch, reason):
    ctx, root = visible
    if reason == "autonomous":
        monkeypatch.setattr(autonomy, "is_autonomous", lambda: True)
    elif reason == "absent":
        monkeypatch.setattr(autonomy, "user_present", lambda: False)
    elif reason == "member":
        ctx.role = "member"
    elif reason == "chat":
        ctx.tool_scope = "chat"
    elif reason == "local":
        monkeypatch.setattr(tool_scoping, "current_local_exec", lambda: True)
    elif reason == "operator":
        monkeypatch.setattr(oc, "_load", lambda: {ctx.session_id: {"open": True, "aabnet": 1}})
    else:
        workspace_trust.set_trust_context(kind="container", root="repo", trusted=False)
    assert "bash_read" not in pd.bindings_for(ctx)
    dispatch = pd.build_dispatch(ctx, execute=lambda *_: pytest.fail("unexpected execution"))
    assert not dispatch(Call(1, "bash_read", {"op": "bytes", "path": str(root / "log")})).ok


def test_parallel_gateway_and_observations(visible, monkeypatch):
    ctx, root = visible
    path = str(root / "log")
    monkeypatch.setenv("JARVIS_TOOL_CONCURRENCY_MODE", "on")
    barrier = threading.Barrier(2, timeout=5)
    routes = []
    real = streaming_subprocess.run_streaming

    def observe(*args, **kwargs):
        routes.append(parallel_shell_reads.isolated_read.get())
        emit_current_output("stdout", "private")
        barrier.wait()
        return real(*args, **kwargs)

    monkeypatch.setattr(streaming_subprocess, "run_streaming", observe)
    output = BoundedOutputBuffer()
    with bind_execution("batch", output, run_id="r", session_id=ctx.session_id, tool_name="run_code"):
        worker = contextvars.copy_context()
        wave = PtcWave(worker, "r", ctx.session_id, ctx.round_key, {"batch"})
        dispatch = worker.run(pd.build_dispatch, ctx)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(dispatch, [
            Call(i, "bash_read", {"op": op, "path": path, "lines": 1})
            for i, op in enumerate(("head", "tail"), 1)
        ]))
    assert all(r.ok for r in results), results
    assert [r.value["text"] for r in results] == ["first", "last"]
    assert sorted(routes) == [f"head -n 1 {path}", f"tail -n 1 {path}"]
    assert parallel_shell_reads.isolated_read.get() is None
    assert not output.drain()
    events = list(wave.drain())
    assert len(events) == 4 and all(e["tool"] == "bash" for e in events)
    assert path not in str(events) and "private" not in str(events)
    assert len(wave.completed["batch"]) == 2


def test_real_node_batch_preserves_counts_and_rejection(visible):
    from core.services.ptc_run_code import run_code

    ctx, root = visible
    script = f"""
    const path = '{root}/log';
    const rows = await Promise.allSettled(['lines','bytes','bad'].map(
        op => tools.bash_read({{op, path}})));
    inspect(rows.map(r => r.status === 'fulfilled' ? parseInt(r.value.text) : r.status));
    """
    result = run_code({"code": script, "description": "Count files"}, dispatch_ctx=ctx)
    assert result["status"] == "ok", result
    assert result["inspected"] == [[3, 19, "rejected"]]
    assert result["subcalls"] == 3


def test_approval_is_not_bypassed(visible, monkeypatch):
    from types import SimpleNamespace
    from core.services import gate_execution

    ctx, root = visible
    seen = []

    def approval(command, session_id):
        seen.append((command, session_id))
        return SimpleNamespace(classification="approval")

    monkeypatch.setattr(gate_execution, "check_command", approval)
    monkeypatch.setattr(streaming_subprocess, "run_streaming", lambda *_a, **_kw: pytest.fail("executed"))
    result = pd.build_dispatch(ctx)(Call(1, "bash_read", {"op": "lines", "path": str(root / "log")}))
    assert not result.ok and "godkendelse" in result.error
    assert seen == [(f"wc -l {root}/log", ctx.session_id)]


@pytest.mark.parametrize("mode,limit", [("on", 3), ("off", 1)])
def test_respects_shell_cap_even_when_ptc_is_wider(visible, monkeypatch, mode, limit):
    ctx, root = visible
    monkeypatch.setenv("JARVIS_TOOL_CONCURRENCY_MODE", mode)
    files = [root / str(i) for i in range(6)]
    for file in files:
        file.write_text("row")
    lock = threading.Lock()
    ready = threading.Event()
    release = threading.Event()
    excess = threading.Event()
    active = peak = 0

    def execute(name, args):
        nonlocal active, peak
        assert name == "bash" and args["command"] == parallel_shell_reads.isolated_read.get()
        with lock:
            active += 1
            peak = max(active, peak)
            if peak >= limit:
                ready.set()
            if peak > limit:
                excess.set()
        assert release.wait(5)
        with lock:
            active -= 1
        return {"status": "ok", "exit_code": 0}

    dispatch = pd.build_dispatch(ctx, execute=execute, max_parallel=6)
    with ThreadPoolExecutor(6) as pool:
        results = [pool.submit(dispatch, Call(i, "bash_read", {"op": "bytes", "path": str(path)}))
                   for i, path in enumerate(files, 1)]
        try:
            assert ready.wait(5)
            assert not excess.wait(0.15)
        finally:
            release.set()
        assert all(r.result().ok for r in results)
    assert peak == limit


def test_example_keeps_per_file_result_including_partial_failure(visible):
    from core.services.ptc_run_code import run_code

    ctx, root = visible
    snippet = next(line.strip("`") for line in ptc_toolbox_section().splitlines()
                   if "tools.bash_read({" in line)
    code = f"const paths = ['{root}/log', '{root}/missing'];\n" + snippet
    result = run_code({"code": code, "description": "Check logs"}, dispatch_ctx=ctx)
    assert result["status"] == "ok", result
    assert result["subcalls"] == 2
    first, second = result["inspected"]
    assert first == {"path": str(root / "log"), "result": "first\nprivate\nlast"}
    assert second["path"] == str(root / "missing")
    assert "projektfil" in second["result"]


def test_operator_change_before_execution_blocks_both_routes(visible, monkeypatch):
    ctx, root = visible
    from core.tools.simple_tools import execute_tool

    def changed(name, args):
        monkeypatch.setattr(oc, "_load", lambda: {ctx.session_id: {"open": True, "aabnet": 1}})
        return execute_tool(name, args)

    monkeypatch.setattr(oc, "_koer_over_broen", lambda *_: pytest.fail("operator execution"))
    monkeypatch.setattr(streaming_subprocess, "run_streaming", lambda *_a, **_kw: pytest.fail("local execution"))
    dispatch = pd.build_dispatch(ctx, execute=changed)
    result = dispatch(Call(1, "bash_read", {"op": "head", "path": str(root / "log")}))
    assert not result.ok and "operatørkanal" in result.error


@pytest.mark.parametrize("kind,root", [
    ("workstation", "repo"), ("container", "jarvis-v2"), ("container", "workspace"),
    ("server", "repo"), ("container", "/tmp"), ("container", "repo/.."),
])
def test_unrelated_workspace_never_maps_to_server_repo(visible, kind, root):
    ctx, folder = visible
    workspace_trust.set_trust_context(kind=kind, root=root, trusted=True)
    assert "bash_read" not in pd.bindings_for(ctx)
    assert "tools.bash_read({" not in ptc_toolbox_section()
    dispatch = pd.build_dispatch(ctx, execute=lambda *_: pytest.fail("unexpected server read"))
    assert not dispatch(Call(1, "bash_read", {"op": "lines", "path": str(folder / "log")})).ok


def test_desk_code_container_session_to_real_repo(visible, monkeypatch):
    from apps.api.jarvis_api.routes import chat, chat_workspace_trust as api
    from core.runtime.config import PROJECT_ROOT
    from core.services import chat_sessions
    from core.services.ptc_run_code import run_code

    ctx, _ = visible
    monkeypatch.setattr("core.services.ptc_bash_read.PROJECT_ROOT", PROJECT_ROOT)
    uid = wc.current_user_id()
    assert chat._allowed_roots("owner", uid)["repo"] == PROJECT_ROOT
    sid = chat_sessions.create_chat_session(kind="code")["id"]
    ctx.session_id = sid
    wc.set_session_id(sid)
    chat_sessions.set_session_workspace(sid, kind="container", root="repo")
    session = chat_sessions.get_chat_session(sid)
    kind, root = session["workspace_kind"], session["workspace_root"]
    assert (kind, root) == ("container", "repo")
    api.set_workspace_trust(api.WorkspaceTrustRequest(kind=kind, root=root, trusted=True))
    workspace_trust.set_trust_context(
        kind=kind, root=root, trusted=workspace_trust.is_trusted(uid, kind, root))
    assert "tools.bash_read({" in ptc_toolbox_section(session_id=sid)
    path = PROJECT_ROOT / "core/services/ptc_bash_read.py"
    script = f"inspect(parseInt((await tools.bash_read({{op:'bytes',path:'{path}'}})).text))"
    result = run_code({"code": script, "description": "Count source bytes"}, dispatch_ctx=ctx)
    assert result["status"] == "ok" and result["inspected"] == [path.stat().st_size], result


@pytest.mark.parametrize("mode,peak", [("on", 2), ("off", 1)])
def test_run_code_records_real_bash_concurrency(visible, monkeypatch, mode, peak):
    """Slow down the two real commands after the gateway so both can be sampled."""
    from core.services import tool_execution_trace as trace

    ctx, root = visible
    path = str(root / "log")
    monkeypatch.setenv("JARVIS_TOOL_CONCURRENCY_MODE", mode)
    sent = []
    monkeypatch.setattr("core.tools.tool_call_telemetry.udgiv_execution_timing", sent.append)
    real = streaming_subprocess.run_streaming
    rendezvous = threading.Barrier(2, timeout=5)

    def slow(argv, **kwargs):
        if mode == "on":
            rendezvous.wait()
        return real(["bash", "-c", 'sleep 0.25; exec "$@"', "--", *argv], **kwargs)

    monkeypatch.setattr(streaming_subprocess, "run_streaming", slow)
    trace.start_call("batch", tool="run_code", run_id="r", session_id=ctx.session_id)
    with bind_execution("batch", None):
        dispatch = pd.build_dispatch(ctx)
        with ThreadPoolExecutor(2) as pool:
            replies = list(pool.map(dispatch, [
                Call(i, "bash_read", {"op": op, "path": path, "lines": 1})
                for i, op in enumerate(("head", "tail"), 1)
            ]))
    trace.surface_result("batch", status="ok")
    assert [r.value["text"] for r in replies] == ["first", "last"]
    assert len(sent) == 1
    assert {k: v for k, v in sent[0].items() if k.startswith("bash_")} == {
        "bash_via_ptc": True, "bash_oneshots": 2, "bash_pty_requests": 0,
        "bash_inflight_peak": peak, "bash_live_oneshot_peak": peak,
    }
    assert path not in str(sent) and "private" not in str(sent)


def test_bash_reads_reach_initial_and_lean_code_rounds(visible, tmp_path, monkeypatch):
    from types import SimpleNamespace

    from core.identity import users
    from core.services import chat_sessions, visible_runs
    from core.services.ollama_visible_prompt import serialize_ollama_chat_messages
    from core.services.visible_agentic_toolbox import build_agentic_toolbox
    from core.services.visible_followup_lean import build_lean_base_messages
    from core.tools.simple_tools import get_tool_definitions

    # Keep unrelated compaction and embedding providers offline.
    monkeypatch.setattr("core.context.compact_llm._call_cheap_no_groq", lambda *a, **kw: None)
    monkeypatch.setattr("core.services.memory_search._embed_ollama", lambda texts: None)
    monkeypatch.setattr(users, "_users_file", lambda: tmp_path / "users.json")
    users.add_user(discord_id=wc.current_user_id(), name="Tester", role="owner")
    sid = chat_sessions.create_chat_session(kind="code")["id"]
    wc.set_session_id(sid)
    chat_sessions.set_session_workspace(sid, kind="container", root="repo")
    message = "Tæl linjer og vis de sidste linjer i to filer"

    def assemble(phase):
        prompt = visible_runs._build_visible_input_with_scope(
            "code", message, session_id=sid, caller_phase=phase,
            provider="deepseek", model="deepseek-v4-flash",
        )
        return serialize_ollama_chat_messages(prompt)

    first = assemble("initial")
    following = assemble("post_tool")
    lean, metrics = build_lean_base_messages(following)
    for messages in (first, following, lean):
        system = "\n".join(m["content"] for m in messages if m["role"] == "system")
        assert "tools.bash_read({" in system
        assert "Promise.allSettled(paths.map" in system
        assert "wc -l brug op='lines'" in system
        assert "wc -c brug op='bytes'" in system
    assert metrics["changed"]

    tools = build_agentic_toolbox(
        SimpleNamespace(user_message=message, session_id=sid, run_id="visible-ptc"),
        tool_scope="code", get_definitions=get_tool_definitions,
    )
    functions = {t["function"]["name"]: t["function"] for t in tools}
    assert "strukturerede Bash-læsninger" in functions["run_code"]["description"]
    assert "bash_read" not in functions


def test_turn_cache_tracks_bash_read_eligibility(visible):
    from core.services import prompt_assembly_runtime as runtime

    ctx, _ = visible

    def assemble():
        return runtime.build_with_turn_cache(
            builder=lambda **kw: ptc_toolbox_section(kw["user_message"], kw["session_id"]),
            latest_message_id=7, provider="deepseek", model="deepseek-v4-flash",
            user_message="Tæl linjer", session_id=ctx.session_id, name="default",
            runtime_self_report_context=None, caller_phase="post_tool",
        )

    first = assemble()
    assert "tools.bash_read({" in first
    assert assemble() is first
    workspace_trust.set_trust_context(kind="container", root="repo", trusted=False)
    assert "tools.bash_read({" not in assemble()
    workspace_trust.set_trust_context(kind="container", root="repo", trusted=True)
    assert "tools.bash_read({" in assemble()
