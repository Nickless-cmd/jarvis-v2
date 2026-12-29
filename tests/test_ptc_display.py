"""Preview policy and linkage to the observed handler."""
import json
from types import SimpleNamespace

import pytest

from core.services import ptc_dispatch as pd
from core.tools.tool_execution_gateway import mark_dispatched


@pytest.mark.parametrize("role,autonomous,allowed", [
    ("owner", False, True), ("owner", True, False), ("guest", False, False),
])
def test_owner_command_and_projection_bound_to_child(role, autonomous, allowed, isolated_runtime):
    from contextvars import copy_context
    from core.services.tool_execution_trace import bind_execution
    from core.services.visible_ptc_progress import PtcWave, bind_child

    with bind_execution("batch", None, run_id="run", session_id="s", tool_name="run_code"):
        worker = copy_context()
    wave = PtcWave(worker, "run", "s", "run:round:4", {"batch"}, native_run=SimpleNamespace(autonomous=autonomous))
    ctx = pd.for_run(run_id="run", session_id="s", round_key="run:round:4", parent_call_id="batch", role=role)
    child = bind_child(worker, ctx, "child", 1, "bash", {"command": "git status", "_runtime_user_id": "PRIVATE"})
    worker.run(mark_dispatched, "bash")
    child.finish("ok", result={"text": "fatal: no repo", "exit_code": 128, "text_full": "PRIVATE"})
    started, ended = list(wave.drain())
    row, = wave.completed["batch"]
    assert "PRIVATE" not in json.dumps([started, ended, row])
    assert "output_preview" not in started
    if allowed:
        assert started["command_preview"] == "git status"
        for item in (ended, row):
            assert item["command_preview"] == "git status" and item["status"] == "error"
            assert item["output_preview"] == "fatal: no repo" and item["exit_code"] == 128
    else:
        for item in (started, ended, row):
            assert not {"output_preview", "command_preview", "exit_code"}.intersection(item)


@pytest.mark.parametrize("unsafe", [
    "PASSWORD=PRIVATE", 'curl -H "Authorization: Bearer PRIVATE"', "echo --token PRIVATE",
    "-----BEGIN " + "SAMPLE-----", "https://" + "abc:PRIVATE" + "@example.com", '{"reasoning":"PRIVATE"}',
    "cat ~/.ssh/PRIVATE", "cat ~/.jarvis-v2/config/runtime.json", "printenv", "<think>PRIVATE",
])
def test_no_opaque_or_sensitive_previews(unsafe, isolated_runtime):
    from core.services.ptc_display import start_preview, result_preview
    assert start_preview(SimpleNamespace(role="owner"), SimpleNamespace(autonomous=False), "bash",
                         {"command": unsafe}) == {}
    assert result_preview("bash", {"text": unsafe}) == {"output_preview": "[skjult]"}


def test_preview_is_bounded_and_projection_gate_wins(monkeypatch, isolated_runtime):
    from core.services.ptc_display import start_preview, result_preview
    owner = SimpleNamespace(role="owner")
    run = SimpleNamespace(autonomous=False)
    assert start_preview(owner, run, "unknown", {"command": "x"}) == {}
    assert result_preview("bash", {"text": "[no output]", "exit_code": 0}) == {"exit_code": 0}
    assert result_preview("bash", {"text": {"internal": "PRIVATE"}}) == {}
    out = result_preview("bash", {"text": "hej " * 2048})
    assert len(out["output_preview"]) == 4096 and out["preview_truncated"]
    monkeypatch.setattr("core.services.tool_client_projection._enabled", lambda: True)
    assert start_preview(owner, run, "bash", {"command": "git status"}) == {}
