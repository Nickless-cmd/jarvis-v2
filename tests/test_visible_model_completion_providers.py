"""Codex' review af 2abd3b4ba (P2): openai-codex og github-copilot kunne aldrig kvittere for et wake-up.

Begge adaptere byggede ``VisibleModelResult`` uden ``completion_confirmed``, så vagten i ``_confirm_wakeup_for_attempt`` afviste
ALLE deres leverancer. Da mærket ikke længere rykker ved forberedelse, stod de samme hændelser ventende for evigt og digesten
blev gentaget hver tur for de to udbydere.

Reglen er den samme som for de øvrige adaptere: kun providerens EGEN terminale markør kvitterer. For Codex er det SSE-eventet
``response.completed``; for Copilot en ren ``finish_reason`` (stop, tool_calls ...). En stream der blot slutter, en afkortet
tekst (``length``) eller en fejl kvitterer ikke. Begge drives gennem den RIGTIGE kode; kun netværket er stubbet.
"""
from __future__ import annotations

import json

import pytest

import core.services.cheap_provider_runtime_streaming as streaming
import core.services.visible_model as visible_model
import core.services.visible_model_adapters as adapters
import core.tools.copilot_tool_pruning as pruning
import core.tools.simple_tools as simple_tools


# ── openai-codex ────────────────────────────────────────────────────────────

class _CodexResponse:
    status_code = 200
    headers: dict = {}

    def __init__(self, events, *, done_marker=False):
        self._lines = [f"data: {json.dumps(e)}" for e in events] + (["data: [DONE]"] if done_marker else [])

    def iter_lines(self):
        return iter(self._lines)

    def iter_bytes(self):
        return iter(())

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _codex_events(monkeypatch, events, *, done_marker=False):
    monkeypatch.setattr("core.auth.openai_oauth.get_openai_bearer_token", lambda **_k: "token")
    monkeypatch.setattr(streaming.httpx, "stream", lambda *a, **k: _CodexResponse(events, done_marker=done_marker))
    return list(streaming._iter_openai_codex_chat_events(model="gpt-x", auth_profile="p", base_url="http://x", message="hej"))


def _delta(text):
    return {"type": "response.output_text.delta", "delta": text}


_COMPLETED = {"type": "response.completed", "response": {"usage": {"input_tokens": 5, "output_tokens": 2}, "model": "gpt-x"}}


def test_codex_iteratoren_markerer_completed_paa_done_eventet(monkeypatch):
    done = _codex_events(monkeypatch, [_delta("Helt svar"), _COMPLETED])[-1]
    assert done["kind"] == "done"
    assert done["full_text"] == "Helt svar"
    assert done["completed"] is True


@pytest.mark.parametrize("events,done_marker", [
    ([_delta("Halvt svar")], False),                                   # streamen sluttede blot
    ([_delta("Halvt svar")], True),                                    # [DONE] er ikke providerens afslutning
    ([_delta("Halvt svar"), {"type": "response.incomplete"}], False),  # eksplicit ufuldstændig
])
def test_codex_iteratoren_uden_completed_er_ikke_bekraeftet(monkeypatch, events, done_marker):
    done = _codex_events(monkeypatch, events, done_marker=done_marker)[-1]
    assert done["kind"] == "done" and done["full_text"] == "Halvt svar"
    assert done["completed"] is False


def _codex_adapter(monkeypatch, iter_events):
    import core.services.cheap_provider_runtime as cheap
    monkeypatch.setattr(cheap, "_iter_openai_codex_chat_events", lambda **_k: iter(iter_events))
    monkeypatch.setattr(adapters, "_provider_router_config", lambda provider: {})
    monkeypatch.setattr(visible_model, "_build_openai_codex_visible_prompt", lambda **_k: "prompt")
    monkeypatch.setattr(simple_tools, "get_tool_definitions", lambda: [])
    monkeypatch.setattr("core.services.turens_vaerktoejer.vaerktoejer_for_turen", lambda tools, **_k: tools)
    done = [e.result for e in adapters._stream_openai_codex_model(message="hej", model="gpt-x")
            if isinstance(e, visible_model.VisibleModelStreamDone)]
    assert len(done) == 1
    return done[0]


@pytest.mark.parametrize("completed,expected", [(True, ("completed", True)), (False, ("", False)), (None, ("", False))])
def test_codex_adapteren_kvitterer_kun_med_providerens_completed(monkeypatch, completed, expected):
    ev = {"kind": "done", "full_text": "Svar", "input_tokens": 3, "output_tokens": 1}
    if completed is not None:
        ev["completed"] = completed
    done = _codex_adapter(monkeypatch, [{"kind": "delta", "text": "Svar"}, ev])
    assert done.text == "Svar"
    assert (done.provider_finish_reason, done.completion_confirmed) == expected


# ── github-copilot ──────────────────────────────────────────────────────────

class _Resp:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _chunk(text="", finish=None):
    return {"choices": [{"delta": {"content": text} if text else {}, "finish_reason": finish}]}


def _copilot(monkeypatch, events):
    class _Settings:
        visible_auth_profile = "default"

    monkeypatch.setattr(adapters, "load_settings", lambda: _Settings())
    monkeypatch.setattr(adapters, "_resolve_copilot_profile", lambda p: p)
    monkeypatch.setattr(adapters, "_is_github_visible_cooled_down", lambda profile: False)
    monkeypatch.setattr(adapters, "_ensure_github_copilot_model_available", lambda **_k: None)
    monkeypatch.setattr(visible_model, "_load_github_copilot_token", lambda profile=None: "t")
    monkeypatch.setattr(visible_model, "get_copilot_session_token", lambda profile=None: "s")
    monkeypatch.setattr(visible_model, "_build_visible_chat_messages_for_github", lambda **_k: [])
    monkeypatch.setattr(simple_tools, "get_tool_definitions", lambda: [])
    monkeypatch.setattr(pruning, "select_tools_for_copilot", lambda tools, **_k: tools)
    monkeypatch.setattr(visible_model.urllib_request, "urlopen", lambda req, timeout=0: _Resp())
    monkeypatch.setattr(visible_model, "_iter_sse_events", lambda response, provider, model: iter(events))
    done = [e.result for e in adapters._stream_github_copilot_model(message="hej", model="gpt-4o")
            if isinstance(e, visible_model.VisibleModelStreamDone)]
    assert len(done) == 1
    return done[0]


@pytest.mark.parametrize("reason", ["stop", "tool_calls", "function_call", "end_turn"])
def test_copilot_med_ren_finish_reason_er_bekraeftet(monkeypatch, reason):
    done = _copilot(monkeypatch, [_chunk("Helt svar"), _chunk(finish=reason)])
    assert done.text == "Helt svar"
    assert (done.provider_finish_reason, done.completion_confirmed) == (reason, True)


@pytest.mark.parametrize("events,reason", [
    ([_chunk("Halvt svar")], ""),                                    # streamen sluttede blot
    ([_chunk("Afkortet"), _chunk(finish="length")], "length"),       # afkortet er ikke en gyldig afslutning
    ([_chunk("Filtreret"), _chunk(finish="content_filter")], "content_filter"),
])
def test_copilot_uden_ren_finish_reason_er_ikke_bekraeftet(monkeypatch, events, reason):
    done = _copilot(monkeypatch, events)
    assert (done.provider_finish_reason, done.completion_confirmed) == (reason, False)
