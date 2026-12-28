"""Native Bash is a live host continuation, not a sandbox privilege."""

import asyncio
import time
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from core.services import ptc_native_bash as native


@pytest.mark.parametrize("override", [
    {"_runtime_trust_all": True}, {"cwd": "/tmp"}, {"approved": True},
    {"_runtime_session_id": "other"}, {"description": ""}, {"command": []},
    {"command": "ab\0cd"}, {"runde_etiket": 5},
])
def test_sandbox_cannot_override_executor(override):
    args = {"command": "pwd", "description": "Folder"}
    assert native.valid_args(args)
    assert not native.valid_args({**args, **override})


def test_lost_host_after_claim_settles_without_execution(isolated_runtime, monkeypatch):
    from core.services import approval_bridge_shadow as shadow, visible_runs as vr
    from core.tools import simple_tools

    events = []
    key = "approval-ptc-closed"
    monkeypatch.setattr(shadow, "note_claim", lambda *a, **kw: (events.append("claim") or True, "ok"))
    monkeypatch.setattr(shadow, "note_settled", lambda k, ok: events.append((k, ok)))
    monkeypatch.setattr(simple_tools, "execute_tool_force", lambda *a, **kw: pytest.fail("late dispatch"))
    vr._set_visible_approval_state(key, {
        "approval_id": key, "status": "pending", "tool_name": "bash", "ptc_native_bash": True,
        "arguments": {"command": "pwd"}, "created_at": datetime.now(UTC).isoformat(),
        "session_id": "session", "run_id": "run", "owner_user_id": "owner",
    })
    result = vr.resolve_pending_approval(key, approved=True, answered_by="owner")
    assert result["status"] == "expired"
    assert vr._get_visible_approval_state(key)["status"] == "expired"
    assert events == ["claim", (key, False)]


def test_unsettled_command_stops_queued_calls(monkeypatch):
    from core.services import visible_first_pass_results as publisher, visible_runs as vr

    async def timeout(results, *, run, out, ptc_register, **kwargs):
        results[0]["approval_id"] = "card"
        ptc_register("card")
        assert native.claim("card")
        assert not native.claim("card")
        out["resolved_result_texts"] = {0: "timeout"}
        yield "event: capability\n"

    monkeypatch.setattr(publisher, "publish_first_pass_results", timeout)
    monkeypatch.setattr(vr, "_get_visible_approval_state", lambda key: {"status": "resolving"})
    host = native.HostWait(None)
    result = asyncio.run(native._approval({}, SimpleNamespace(native_run=object()), host, lambda: True))
    assert not result.ok and "Uafklaret" in result.error
    assert host.stopped() and host.uncertain.is_set()


def test_bridge_waits_for_host_but_keeps_js_limit():
    from core.services import ptc_runtime

    host = native.HostWait(None)

    def dispatch(call):
        host.interval = (0, time.monotonic())
        time.sleep(1.25)
        host.interval = (host.elapsed(), None)
        return native.DispatchResult(True, value={"text": "ready"})

    dispatch.native_wait = host
    result = ptc_runtime.execute(
        'inspect((await tools.bash({command:"pwd", description:"Folder"})).text)',
        bindings=("bash",), dispatch=dispatch, limits=ptc_runtime.Limits(timeout_s=1),
    )
    assert result.inspected == ("ready",)
    assert host.stopped()


@pytest.mark.parametrize("cancelled,status", [(False, "pending"), (True, "resolving")])
def test_bridge_stop_or_claimed_approval_is_not_a_confirmed_cancel(monkeypatch, cancelled, status):
    from core.services import visible_first_pass_results as publisher, visible_runs as vr

    host = native.HostWait(lambda: cancelled)

    async def unused(*args, **kwargs):
        pytest.fail("stopped bridge must not publish")
        yield ""

    monkeypatch.setattr(publisher, "publish_first_pass_results", unused)
    monkeypatch.setattr(vr, "_get_visible_approval_state", lambda key: {"status": status})
    monkeypatch.setattr(native, "_expire", lambda key: None)
    host.bridge_stop.set()
    result = asyncio.run(native._approval(
        {"approval_id": "card"}, SimpleNamespace(native_run=object()), host, lambda: True))
    assert not result.ok and result.error == "Afbrudt" and not hasattr(result, "reason")
