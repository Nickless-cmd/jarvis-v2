"""No human recipient or implicit tools when a heartbeat falls back to plain text."""
import pytest
from types import SimpleNamespace

from core.services import non_visible_fallback as fb, run_autonomy_context as ctx
from core.services import visible_runs as vr, session_model_pin


FOCUS = "Find det manglende eksempel i testdokumentet."
RESULT = "Én værdi er angivet i teksten."


@pytest.fixture
def call(monkeypatch, isolated_runtime):
    monkeypatch.setattr(session_model_pin, "choice_for_conversation", lambda _: None)
    monkeypatch.setattr(fb, "_fallback_enabled", lambda: True)
    monkeypatch.setattr(fb, "_rate_cap_enabled", lambda: False)
    monkeypatch.setattr(fb, "_observe_central", lambda _: None)
    received = []

    def fixture(reply, *, route="pool", origin="heartbeat", present=False):
        def answer(**kw):
            return {"text": reply, "provider": "fixture", "lane": "cheap", "tokens": 7}

        def pool(**kw):
            received.append(("pool", kw["message"]))
            if route == "failure":
                raise RuntimeError("offline")
            if route == "retry" and len(received) == 1:
                return {"text": "<|channel|>analysis<|message|>" * 80, "provider": "broken"}
            return answer()

        def floor(**kw):
            received.append(("floor", kw["message"]))
            return answer()

        monkeypatch.setattr(fb, "execute_cheap_lane_via_pool", pool)
        monkeypatch.setattr(fb, "attempt_floor", floor)
        if route == "cap":
            monkeypatch.setattr(fb, "_rate_cap_enabled", lambda: True)
            monkeypatch.setattr(fb.non_visible_rate_cap, "allow", lambda: False)
        run = SimpleNamespace(autonomous=True, user_message=FOCUS, origin=origin,
                              session_id="auto-heartbeat-20991231")
        auto, user = ctx.set_autonomous(True), ctx.set_user_present(present)
        try:
            with ctx.run_identity_scope("autonomous-demo", origin):
                result = vr._maybe_fallback_for_autonomous(run, RuntimeError("simulated primary error"))
                return received, result
        finally:
            ctx.reset_user_present(user)
            ctx.reset_autonomous(auto)

    return fixture


@pytest.mark.parametrize(("route", "sequence"), [
    ("pool", ["pool"]), ("failure", ["pool", "floor"]), ("cap", ["floor"]), ("retry", ["pool", "pool"]),
])
def test_source_and_limits_on_every_fallback(call, route, sequence):
    calls, result = call("RESULTAT\n" + RESULT, route=route)
    assert [kind for kind, _ in calls] == sequence
    prompts = {text for _, text in calls}
    assert len(prompts) == 1
    prompt = prompts.pop()
    assert prompt.count(FOCUS) == 1 and "heartbeat" in prompt
    assert "ingen bruger" in prompt and "ingen værktøjer" in prompt
    assert result == {"text": RESULT, "provider": "fixture", "lane": "cheap", "tokens": 7}


@pytest.mark.parametrize("route", ["pool", "failure", "cap"])
@pytest.mark.parametrize("reply", ["BLOKERET", "Vil du sende dokumentet?", "RESULTAT\n", "",
                                   "RESULTAT\nKan du sende det?"])
def test_insufficient_evidence_is_not_a_completed_reply(call, route, reply):
    calls, result = call(reply, route=route)
    assert calls
    assert result is None


@pytest.mark.parametrize(("origin", "present"), [("inbox", False), ("heartbeat", True)])
def test_other_calls_unchanged(call, origin, present):
    calls, result = call("Uændret", origin=origin, present=present)
    assert calls == [("pool", FOCUS)]
    assert result["text"] == "Uændret"


@pytest.mark.parametrize("body", [
    "Kan du dele udklippet? Send det gerne!",
    "Vil du sende dokumentet?\nSå ser jeg på det.",
    "BLOKERET: Mangler filen.",
])
def test_tag_alone_does_not_make_a_request_a_result(call, body):
    assert call("RESULTAT\n" + body)[1] is None


def test_a_report_can_include_a_quoted_question(call):
    body = "Dokumentets overskrift er »Er piloten klar?«"
    assert call("RESULTAT\n" + body)[1]["text"] == body
