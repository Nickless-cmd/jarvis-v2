"""Desk first pass with the real pump, profile adaptation and a local SSE double."""
import asyncio
from types import SimpleNamespace

import pytest

from core.services import cheap_provider_runtime as cheap, visible_model as visible
from core.services import visible_model_adapters as adapters
from core.services.hollow_promise_guard import HOLLOW_PROMISE_NUDGE
from core.services.run_autonomy_context import current_run_id
from core.services.visible_first_pass_pump import pump_first_pass
from core.services.visible_runs_sections import first_pass_action as action


ORIGINAL_STREAM = visible.stream_visible_model


def run_recovery(run, result, calls, controller=None):
    from core.services.visible_runs_sections.prompt_scope import capture_prompt_target
    target = capture_prompt_target(run, "code")

    async def collect():
        async for _ in action.resolve_first_action(run, result, "code", calls, controller, target):
            pass
        return calls
    return asyncio.run(collect())


def desk(**kw):
    return SimpleNamespace(**(dict(
        run_id="run1", user_id="u", surface="desk", origin="interactive", autonomous=False,
        session_id="s", tool_scope="code", user_message="Tjek indbakken", provider="deepseek",
        model="deepseek-v4-flash", thinking_mode="think", local_tool_exec=False,
    ) | kw))


@pytest.fixture
def wire(monkeypatch):
    state = SimpleNamespace(requests=[], queries=[], events=[], scopes=[], tools=[
        {"type": "function", "function": {"name": "inbox", "parameters": {"type": "object"}}},
    ])
    monkeypatch.setenv("JARVIS_HOLLOW_PROMISE_GUARD", "1")
    monkeypatch.setattr("core.costing.ledger.record_cost", lambda **kw: None)
    monkeypatch.setattr(cheap, "provider_runtime_defaults", lambda _: {"base_url": "http://test"})
    monkeypatch.setattr("core.runtime.provider_router.load_provider_router_registry", lambda: {})
    monkeypatch.setattr("core.services.unconscious_modulation.compute_unconscious_modulation",
                        lambda **kw: (None, None))
    monkeypatch.setattr("core.tools.simple_tools.get_tool_definitions", lambda: state.tools)
    monkeypatch.setattr("core.services.turens_vaerktoejer.vaerktoejer_for_turen", lambda t, **kw: t)
    for name in ("hollow_promise_round.note_detected", "hollow_promise_round.note_outcome",
                 "followup_observer.note_hollow_promise"):
        monkeypatch.setattr("core.services." + name, lambda *a, **k: None)

    def build(message, **kw):
        state.queries.append(message)
        state.scopes.append(current_run_id())
        return [{"role": "system", "content": "IDENTITY"},
                {"role": "assistant", "content": "tidligere", "reasoning_content": "historik"},
                {"role": "system", "content": "indbakke"},
                {"role": "user", "content": message}]

    def stream(**kw):
        state.requests.append(kw)
        yield from state.events.pop(0)
    monkeypatch.setattr(adapters, "_build_visible_chat_messages_for_github", build)
    monkeypatch.setattr(cheap, "_iter_openai_compatible_chat_events", stream)
    monkeypatch.setattr(visible, "stream_visible_model", adapters._stream_openai_compatible_model)
    from core.identity import workspace_context as wc
    from core.services import inbox_binding as ib, prompt_assembly_runtime as runtime
    scope = ib.InboxScope("u", "code", "s", "w", "project", "/tmp/p")
    monkeypatch.setattr(ib, "capture_booking_scope", lambda _: scope)
    monkeypatch.setattr(ib, "validate_scope", lambda candidate: candidate == scope)
    monkeypatch.setattr("core.runtime.db.get_user_row", lambda uid: {"role": "owner"})
    monkeypatch.setattr("core.services.scoped_recall_policy.require_private_scope", lambda _: "u")
    monkeypatch.setattr(runtime, "latest_user_msg_id", lambda _: 8)
    token = wc.set_context(workspace_name="w", session_id="", role="owner", user_id="u")
    try:
        yield state
    finally:
        wc.reset_context(token)


PROMISE = {"kind": "done", "full_text": "Jeg tjekker det nu.", "finish_reason": "stop"}
CALL = {"kind": "tool_call", "name": "inbox", "id": "1", "arguments": "{}"}


def turn(run):
    items = []
    pump_first_pass(run, controller=None, tool_scope="code",
                    loop=SimpleNamespace(call_soon_threadsafe=lambda fn, v: fn(v)),
                    queue=SimpleNamespace(put_nowait=items.append), sentinel=None)
    for i in items:
        if isinstance(i, Exception):
            raise i
    result = next(i.result for i in items if isinstance(i, visible.VisibleModelStreamDone))
    calls = next((i.tool_calls for i in items if isinstance(i, visible.VisibleModelToolCalls)), [])
    return run_recovery(run, result, calls)


def test_promise_with_native_call_one_request(wire):
    wire.events = [[CALL, PROMISE]]
    assert [tc["id"] for tc in turn(desk())] == ["1"]
    req, = wire.requests
    messages = req["messages"]
    assert messages[0]["content"] == "IDENTITY"
    assert messages[1]["reasoning_content"] == "historik"
    assert messages[-2]["role"] == "system" and "indbakke" in messages[-2]["content"]
    assert action.ACTION_NOTE in messages[-2]["content"]
    assert messages[-1] == {"role": "user", "content": desk().user_message}
    assert req["tools"] == wire.tools and "tool_choice" not in req
    assert HOLLOW_PROMISE_NUDGE not in str(req)


@pytest.mark.parametrize("with_reply", [False, True])
def test_requested_source_lookup_is_distinct_from_an_unapproved_action(wire, with_reply, monkeypatch):
    build = adapters._build_visible_chat_messages_for_github

    def replay(**kw):
        messages = build(**kw)
        if with_reply and len(wire.queries) == 2:
            messages.insert(-2, {"role": "assistant", "content": PROMISE["full_text"]})
        return messages

    monkeypatch.setattr(adapters, "_build_visible_chat_messages_for_github", replay)
    wire.tools.append({"type": "function", "function": {"name": "web_search",
                       "parameters": {"type": "object"}}})
    run = desk(user_message="Læs den offentlige vejledning. Vent med at sende ansøgningen.")
    call = dict(CALL, name="web_search", arguments='{"query":"offentlig vejledning"}')
    wire.events = [[PROMISE], [call, dict(PROMISE, finish_reason="tool_calls", full_text="")]]
    calls = turn(run)
    first, retry = wire.requests
    for req in (first, retry):
        assert req["messages"][-1] == {"role": "user", "content": run.user_message}
        assert req["tools"] == wire.tools and "tool_choice" not in req
        note = req["messages"][-2]["content"]
        assert "allerede bedt om et tilladt opslag" in note
        assert "andre handlinger" in note
    note = retry["messages"][-2]["content"]
    assert "Der blev ikke kaldt værktøjer" in note
    assert "seneste brugerbesked" in note
    assert "Dit sidste svar" not in note
    assert (PROMISE["full_text"] in str(retry)) == with_reply
    assert PROMISE["full_text"] not in note
    assert "gyldigt resultat" in note
    assert [c["function"]["name"] for c in calls] == ["web_search"]


def test_existing_lookup_result_stays_available_without_retry_or_rewriting(wire, monkeypatch):
    build = adapters._build_visible_chat_messages_for_github
    result = "Vejledning 42 er gældende."
    wire.tools.append({"type": "function", "function": {"name": "web_search"}})

    def answered(**kw):
        messages = build(**kw)
        messages[-2:-2] = [
            {"role": "assistant", "content": "", "tool_calls": [
                {"id": "prior", "type": "function", "function": {"name": "web_search", "arguments": "{}"}}]},
            {"role": "tool", "content": result, "tool_call_id": "prior"},
        ]
        return messages

    monkeypatch.setattr(adapters, "_build_visible_chat_messages_for_github", answered)
    wire.events = [[dict(PROMISE, full_text=result)]]
    assert not turn(desk(user_message="Hvilken vejledning gjaldt ifølge opslaget?"))
    request, = wire.requests
    assert [m["content"] for m in request["messages"] if m["role"] == "tool"] == [result]
    assert "gyldigt resultat" in request["messages"][-2]["content"]


def test_no_lookup_request_or_new_tool_is_inferred_from_a_refusal(wire):
    wire.tools.append({"type": "function", "function": {"name": "web_fetch"}})
    wire.events = [[dict(PROMISE, full_text="Jeg sender ikke ansøgningen.")]]
    assert not turn(desk(user_message="Undlad at slå noget op."))
    req, = wire.requests
    assert "tool_choice" not in req and req["tools"] == wire.tools
    assert "Der blev ikke kaldt værktøjer" not in str(req)


@pytest.mark.parametrize("second", [[CALL, PROMISE], [PROMISE]])
def test_single_recovery_original_query_runtime_provenance(wire, second):
    wire.events = [[PROMISE], second]
    assert len(turn(desk())) == len(second) - 1
    assert wire.queries == [desk().user_message] * 2
    assert wire.scopes == ["run1", "run1"]
    first, retry = wire.requests
    assert first["messages"][:-2] == retry["messages"][:-2]
    assert first["messages"][-1] == retry["messages"][-1]
    assert retry["messages"][-2]["role"] == "system"
    assert HOLLOW_PROMISE_NUDGE in retry["messages"][-2]["content"]
    assert retry["tools"] == first["tools"] and retry["extra_body"] == first["extra_body"]
    assert not current_run_id()


@pytest.mark.parametrize("change", [{}, {"autonomous": True}, {"origin": "heartbeat"},
                                   {"local_tool_exec": True}, {"surface": "other"},
                                   {"provider": "groq"}, {"tools": False}, {"guard": False}])
def test_direct_answer_one_request_no_leak(change, wire, monkeypatch):
    run = desk(**change)
    if "tools" in change:
        wire.tools.clear()
    if "guard" in change:
        monkeypatch.setenv("JARVIS_HOLLOW_PROMISE_GUARD", "0")
    wire.events = [[dict(PROMISE, full_text="Det er tirsdag.")]]
    assert not turn(run)
    req, = wire.requests
    assert (action.ACTION_NOTE in str(req)) == (not change)
    assert action.with_action_note(req["messages"], run.provider, "s", wire.tools) is req["messages"]


def test_routine_denied_before_wire(wire):
    from core.services.routine_visible_fence import RoutineFenceDenied
    with pytest.raises(RoutineFenceDenied):
        turn(desk(origin="routine"))
    assert not wire.requests


@pytest.mark.parametrize("wrong", ["user", "session", "run"])
def test_conflicting_context_cannot_trigger_retry(wire, wrong):
    from core.identity import workspace_context as wc
    from core.services.run_autonomy_context import run_identity_scope
    token = wc.set_context(workspace_name="w", session_id="s2" if wrong == "session" else "",
                           user_id="v" if wrong == "user" else "u", role="owner")
    try:
        with run_identity_scope("run2" if wrong == "run" else ""):
            assert not run_recovery(desk(), SimpleNamespace(text=PROMISE["full_text"]), [])
        assert not wire.requests and not wire.queries
    finally:
        wc.reset_context(token)


def test_note_never_rewrites_history_or_structured_user():
    from core.services.run_autonomy_context import run_identity_scope
    original = [{"role": "system", "content": "soul"},
                {"role": "user", "content": [{"type": "text", "text": "test"}]}]
    with run_identity_scope("run1"), action.action_context(desk()):
        result = action.with_action_note(original, "deepseek", "s", ["inbox"])
        assert result[0] == original[0] and result[-1] == original[-1]
        assert len(original) == 2 and result[1]["role"] == "system"
        assert action.with_action_note(original, "deepseek", "other", ["inbox"]) is original
        with run_identity_scope("other"):
            assert action.with_action_note(original, "deepseek", "s", ["inbox"]) is original


def test_recovery_usage_single_attempt_no_delivery_ack(monkeypatch, wire):
    from core.services import turn_spans, inference_identity
    from core.services.run_autonomy_context import current_round_key
    actual, ack, costs = [], [], []

    def routed(**kw):
        actual.append((inference_identity.current_identity(), current_round_key(), kw["controller"]))
        turn_spans.current().manifest = SimpleNamespace(session_id="s", included=True)
        yield visible.VisibleModelStreamDone(result=SimpleNamespace(
            input_tokens=80, output_tokens=20, cost_usd=0.01, completion_confirmed=True))

    monkeypatch.setattr(visible, "stream_visible_model", ORIGINAL_STREAM)
    monkeypatch.setattr(visible, "_stream_visible_model_routed", routed)
    monkeypatch.setattr("core.services.session_wakeup.confirm_delivery", lambda *a, **k: ack.append(1))
    monkeypatch.setattr("core.costing.ledger.record_cost", lambda **kw: costs.append(kw))
    control = SimpleNamespace(is_cancelled=lambda: False)
    with inference_identity.attempt("visible_run", "user_turn") as first:
        assert not run_recovery(desk(), SimpleNamespace(text=PROMISE["full_text"]), [], control)
        assert inference_identity.current_identity()["attempt_id"] == first
    (ident, key, ctrl), = actual
    assert ctrl is control and key and ident["attempt_id"] != first and ident["attempt_id"]
    assert not ack and len(costs) == 1
    assert costs[0]["input_tokens"] == 80 and costs[0]["attempt_id"] == ident["attempt_id"]


def test_stop_prevents_call_and_discards_late_tool_calls(monkeypatch, wire):
    controller = SimpleNamespace(stopped=True)
    controller.is_cancelled = lambda: controller.stopped
    result = SimpleNamespace(text=PROMISE["full_text"])
    assert not run_recovery(desk(), result, [], controller)
    assert not wire.queries
    controller.stopped = False

    def stop_after_tool(**kw):
        assert kw["controller"] is controller
        yield visible.VisibleModelToolCalls(tool_calls=[CALL])
        controller.stopped = True

    monkeypatch.setattr(visible, "stream_visible_model", stop_after_tool)
    assert not run_recovery(desk(), result, [], controller)
    assert controller.stopped


def test_recovery_with_no_tools_does_not_repeat_unusable_request(wire):
    wire.tools.clear()
    wire.events = [[PROMISE]]
    assert not turn(desk())
    assert len(wire.requests) == 1


def test_slow_recovery_emits_heartbeat_then_stops_without_handing_off(monkeypatch, wire):
    import threading
    from core.services import visible_run_firstpass as fp
    stopped = threading.Event()
    controller = SimpleNamespace(is_cancelled=stopped.is_set, cancel=stopped.set)
    monkeypatch.setattr(fp, "KEEPALIVE_S", .01)
    monkeypatch.setattr(fp, "loft_naaet", lambda elapsed: bool(beats))
    beats, calls = [], []

    def delayed(*args):
        stopped.wait(timeout=1)
        return [CALL]

    monkeypatch.setattr(action, "_retry", delayed)

    async def check():
        async for beat in action.resolve_first_action(
            desk(), SimpleNamespace(text=PROMISE["full_text"]), "code", calls, controller,
        ):
            beats.append(beat)

    asyncio.run(check())
    assert stopped.is_set() and not calls
    assert len(beats) == 1 and beats[0]["phase"] == "first_pass_recovery"


def test_recovery_does_not_dispatch_incomplete_tool_arguments(wire):
    wire.events = [[PROMISE], [CALL, dict(PROMISE, finish_reason="length", full_text="")]]
    assert not turn(desk())


def test_changed_user_turn_after_recovery_build_blocks_send(wire, monkeypatch):
    from core.services import prompt_assembly_runtime as runtime
    build = adapters._build_visible_chat_messages_for_github

    def advance(**kw):
        answer = build(**kw)
        if len(wire.queries) == 2:
            monkeypatch.setattr(runtime, "latest_user_msg_id", lambda _: 9)
        return answer

    monkeypatch.setattr(adapters, "_build_visible_chat_messages_for_github", advance)
    wire.events = [[PROMISE], [CALL, PROMISE]]
    assert not turn(desk())
    assert len(wire.requests) == 1


def test_revoke_during_provider_call_blocks_handoff(wire, monkeypatch):
    from core.services import inbox_binding
    stream = cheap._iter_openai_compatible_chat_events

    def revoke(**kw):
        for event in stream(**kw):
            if len(wire.requests) == 2 and event.get("kind") == "done":
                monkeypatch.setattr(inbox_binding, "validate_scope", lambda _: False)
            yield event

    monkeypatch.setattr(cheap, "_iter_openai_compatible_chat_events", revoke)
    wire.events = [[PROMISE], [CALL, PROMISE]]
    assert not turn(desk())
    assert len(wire.requests) == 2
