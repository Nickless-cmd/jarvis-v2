from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from core.services import tool_execution_trace as trace


def _capture_timing(monkeypatch):
    sent: list[tuple[str, dict]] = []
    monkeypatch.setattr(
        "core.tools.tool_call_telemetry.udgiv_execution_timing",
        lambda payload: sent.append(("tool.execution_timing", payload)),
    )
    return sent


def test_surface_publishes_exactly_one_summary(monkeypatch):
    sent = _capture_timing(monkeypatch)

    trace.start_call("t1", tool="bash", run_id="r1", announced_at=10.0)
    trace.mark_dispatch("t1", now=10.025)
    trace.note_executor_timing(
        "t1",
        {
            "route": "server_persistent_shell",
            "dispatch_to_lock_ms": 40,
            "first_output_ms": 60,
            "process_ms": 90,
            "had_output": True,
        },
    )
    trace.mark_execution_complete("t1", now=10.140)
    trace.surface_result("t1", status="ok", exit_code=0, now=10.150)
    trace.surface_result("t1", status="ok", exit_code=0, now=10.200)

    assert [kind for kind, _ in sent] == ["tool.execution_timing"]
    assert sent[0][1] == {
        "tool": "bash",
        "run_id": "r1",
        "tool_use_id": "t1",
        "route": "server_persistent_shell",
        "status": "ok",
        "exit_code": 0,
        "dispatched": True,
        "timing_final": True,
        "had_output": True,
        "announced_to_dispatch_ms": 25,
        "dispatch_to_lock_ms": 40,
        "dispatch_to_spawn_ms": None,
        "first_output_ms": 60,
        "process_ms": 90,
        "process_exit_to_result_emit_ms": 10,
        "approval_wait_ms": None,
        "approved_dispatch_to_result_ms": None,
        "total_visible_ms": 150,
    }


def test_disabled_timing_and_unknown_ids_fail_soft(monkeypatch):
    sent = _capture_timing(monkeypatch)

    class Disabled:
        tool_execution_timing_enabled = False

    monkeypatch.setattr("core.runtime.settings.load_settings", lambda: Disabled())
    trace.start_call("disabled", tool="bash", run_id="r1", announced_at=1.0)
    trace.mark_dispatch("disabled", now=1.1)
    trace.surface_result("disabled", status="ok", now=1.2)
    trace.mark_dispatch("unknown", now=1.1)
    trace.mark_execution_complete("unknown", now=1.2)
    trace.note_executor_timing("unknown", {"process_ms": 5})
    trace.surface_result("unknown", status="error", now=1.3)
    assert sent == []


def test_output_flood_is_lossy_but_never_blocks():
    queue = trace.BoundedOutputBuffer(max_frames=2, max_pending_chars=12)
    for seq in range(1000):
        queue.put(trace.OutputDelta("t1", "stdout", seq, "abcdef"))

    drained = queue.drain()
    assert len(drained) <= 2
    assert sum(len(delta.chunk) for delta in drained) <= 12
    assert any(delta.truncated for delta in drained)


def test_two_producers_keep_buffer_bounded_and_timing_can_finish(monkeypatch):
    sent = _capture_timing(monkeypatch)
    queue = trace.BoundedOutputBuffer(max_frames=8, max_pending_chars=64)

    def produce(prefix: str) -> None:
        for seq in range(250):
            queue.put(trace.OutputDelta("threads", "stdout", seq, prefix * 4))

    trace.start_call("threads", tool="bash", run_id="r2", announced_at=20.0)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(produce, ("a", "b")))
    trace.surface_result("threads", status="ok", exit_code=0, now=20.5)

    drained = queue.drain()
    assert len(drained) <= 8
    assert sum(len(delta.chunk) for delta in drained) <= 64
    assert sent[0][1]["total_visible_ms"] == 500


def test_bound_execution_routes_output_and_assigns_sequences():
    queue = trace.BoundedOutputBuffer()
    with trace.bind_execution("bound", queue):
        trace.emit_current_output("stdout", "a")
        trace.emit_current_output("stderr", "b")
    trace.emit_current_output("stdout", "outside")

    assert queue.drain() == [
        trace.OutputDelta("bound", "stdout", 1, "a"),
        trace.OutputDelta("bound", "stderr", 2, "b"),
    ]


def test_cancel_is_terminal_and_late_completion_cannot_publish(monkeypatch):
    sent = _capture_timing(monkeypatch)
    trace.start_call("cancelled", tool="bash", run_id="r3", announced_at=30.0)
    trace.cancel_call("cancelled", now=30.2)
    trace.mark_execution_complete("cancelled", now=30.3)
    trace.surface_result("cancelled", status="ok", exit_code=0, now=30.4)

    assert len(sent) == 1
    assert sent[0][1]["status"] == "cancelled"
    assert sent[0][1]["total_visible_ms"] == 200
    # Intet blev dispatchet her — saa det skal siges eksplicit.
    assert sent[0][1]["dispatched"] is False
    assert sent[0][1]["timing_final"] is False


def test_annulleret_kald_hvis_proces_fuldfoerer_rapporteres_ikke_som_u_dispatchet(
    monkeypatch,
):
    """Maalt 4/11-2026: 5 af 5 cancelled kald fik senere `tool.completed` med
    aegte exit-kode. Timing-eventet blev skrevet mens processen koerte, saa
    route/process_ms/first_output_ms var null — og null laeses som «kommandoen
    koerte ikke», altsaa «ingen side-effekt». Et dispatchet kald skal derfor
    baere `dispatched: True` selv om maalingen ikke er faerdig.
    """
    sent = _capture_timing(monkeypatch)
    trace.start_call("dispatched-cancel", tool="bash", run_id="r5", announced_at=50.0)
    trace.mark_dispatch("dispatched-cancel", now=50.05)
    trace.cancel_call("dispatched-cancel", now=50.3)
    trace.mark_execution_complete("dispatched-cancel", now=50.9)
    trace.surface_result("dispatched-cancel", status="ok", exit_code=0, now=51.0)

    payload = sent[0][1]
    assert payload["status"] == "cancelled"
    assert payload["route"] is None
    assert payload["process_ms"] is None
    assert payload["announced_to_dispatch_ms"] == 50
    # Kernekravet: null-felterne er «ikke maalt endnu», ikke «skete ikke».
    assert payload["dispatched"] is True
    assert payload["timing_final"] is False
    # Cancel er stadig terminal i timing-laget: den sene completion udgiver intet.
    assert len(sent) == 1


def test_start_event_baerer_den_menneskelige_jobtitel():
    """Desk skal kunne navngive kortet ved start, foer et snapshot findes."""
    from core.services import live_job_events

    live_job_events.reset_for_tests()
    subscription = live_job_events.subscribe(session_id="s-title", after=0)

    trace.start_call(
        "title-call",
        tool="edit_file",
        run_id="r-title",
        session_id="s-title",
        title="Redigerer fil: jobsApi.ts",
        command="/workspace/jobsApi.ts",
    )

    event = subscription.queue.get_nowait()
    subscription.close()
    trace.cancel_call("title-call")
    assert event.payload["title"] == "Redigerer fil: jobsApi.ts"
    assert event.payload["command"] == "/workspace/jobsApi.ts"


def test_approval_wait_is_measured_separately_from_approved_execution(monkeypatch):
    sent = _capture_timing(monkeypatch)
    trace.start_call("approved", tool="bash", run_id="r4", announced_at=40.0)
    trace.mark_dispatch("approved", now=40.01)
    trace.mark_approval_wait("approved", now=40.02)
    trace.mark_approved_dispatch("approved", now=42.02)
    trace.mark_execution_complete("approved", now=42.12)
    trace.surface_result("approved", status="ok", now=42.13)

    assert sent[0][1]["approval_wait_ms"] == 2000
    assert sent[0][1]["approved_dispatch_to_result_ms"] == 110


def test_mixed_shell_requests_are_not_two_live_processes(monkeypatch, tmp_path):
    import threading
    from core.tools import bash_session as bs
    from core.tools.streaming_subprocess import run_streaming

    sent = _capture_timing(monkeypatch)
    signals = threading.Event()
    release = tmp_path / "release"
    shell = bs._Session("isolated")

    def local_ipc(request, **_):
        return shell.run(request["command"], timeout=3)

    monkeypatch.setattr(bs, "_client_call", local_ipc)
    for cid in ("one", "pty", "other"):
        trace.start_call(cid, tool="call_loaded_tool" if cid == "one" else "bash",
                         run_id="r", session_id="s" if cid != "other" else "other")

    def held():
        with trace.bind_execution("one", None, tool_name="bash"):
            return run_streaming(
                ["bash", "-c", 'echo running; until test -f release; do sleep .02; done'],
                cwd=str(tmp_path), timeout_s=6, on_output=lambda *_: signals.set(),
            )

    try:
        with ThreadPoolExecutor(1) as pool:
            future = pool.submit(held)
            try:
                assert signals.wait(3)
                for cid in ("other", "pty"):
                    with trace.bind_execution(cid, None):
                        result = bs._exec_bash_session_run({
                            "session_id": "isolated", "command": "echo hidden",
                            "_runtime_tool_use_id": cid,
                        })
                        assert result["exit_code"] == 0 and result["output"].strip() == "hidden"
            finally:
                release.touch()
            assert future.result().exit_code == 0
    finally:
        shell.close()
    for cid in ("one", "pty", "other"):
        trace.surface_result(cid, status="ok")
    assert len(sent) == 3 and "hidden" not in str(sent)
    assert all(p["bash_via_ptc"] is False for _, p in sent)
    assert [(p["bash_inflight_peak"], p["bash_live_oneshot_peak"],
             p["bash_oneshots"], p["bash_pty_requests"]) for _, p in sent] == [
        (2, 1, 1, 0), (2, 0, 0, 1), (1, 0, 0, 1),
    ]


def test_unavailable_process_probe_never_breaks_execution(monkeypatch, tmp_path):
    from core.tools.streaming_subprocess import run_streaming

    sent = _capture_timing(monkeypatch)
    monkeypatch.delattr(trace.os, "waitid", raising=False)
    trace.start_call("missing", tool="bash", run_id="r", session_id="s")
    with trace.bind_execution("missing", None):
        result = run_streaming(["bash", "-c", "echo okay"], cwd=str(tmp_path),
                               timeout_s=2, on_output=None)
    trace.surface_result("missing", status="ok")
    assert (result.stdout, result.exit_code) == ("okay\n", 0)
    assert len(sent) == 1 and sent[0][1]["bash_oneshots"] == 1
    assert sent[0][1]["bash_live_oneshot_peak"] == 0
