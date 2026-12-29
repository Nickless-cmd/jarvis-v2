"""Continuity-v1 R3: providerens EGET terminale udfald, adskilt fra UI-udfaldet.

Hvorfor (ChatGPTs review af c574b1848, begge punkter efterprøvet i koden):
- compat-stien omskrev ``finish_reason`` til «stop» efter en mislykket fortsættelse, så en
  kvittering der læste feltet ville lukke en leverance på en afkortet tekst;
- Responses-stien dannede ``VisibleModelStreamDone`` af opsamlet tekst efter EOF, også uden
  ``response.completed``;
- Ollama-stien (Desks vej) dannede ``StreamDone`` efter en stream der blot sluttede uden ``done``.

Alle tre drives gennem den RIGTIGE adapter; kun netværket er stubbet.
"""
from __future__ import annotations

import json

import pytest

import core.services.cheap_provider_runtime as cheap
import core.services.visible_model as visible_model
import core.services.visible_model_adapters as adapters
import core.services.visible_model_ollama as vmo
import core.tools.copilot_tool_pruning as pruning
import core.tools.simple_tools as simple_tools


# ── compat (deepseek m.fl.) ─────────────────────────────────────────────────

def _stub_compat(monkeypatch, done_event: dict) -> None:
    monkeypatch.setattr(adapters, "_build_visible_chat_messages_for_github", lambda **_k: [])
    monkeypatch.setattr(cheap, "provider_runtime_defaults", lambda _p: {"base_url": "http://test"})
    monkeypatch.setattr(cheap, "deepseek_model_for_thinking_mode", lambda model, _m: model)
    monkeypatch.setattr(cheap, "_iter_openai_compatible_chat_events", lambda **_k: iter([done_event]))
    monkeypatch.setattr(simple_tools, "get_tool_definitions", lambda: [])
    monkeypatch.setattr(pruning, "select_tools_for_visible", lambda *_a, **_k: [])
    monkeypatch.setattr("core.runtime.provider_router.load_provider_router_registry",
                        lambda: {"providers": []})
    monkeypatch.setattr("core.services.unconscious_modulation.compute_unconscious_modulation",
                        lambda **_k: (None, None))


def _compat_done():
    done = [
        e.result for e in visible_model._stream_openai_compatible_model(
            provider="deepseek", model="deepseek-v4-flash", message="hej",
        ) if isinstance(e, visible_model.VisibleModelStreamDone)
    ]
    assert len(done) == 1
    return done[0]


def _event(finish_reason, text="Færdigt svar."):
    return {"kind": "done", "full_text": text, "reasoning_content": "",
            "input_tokens": 10, "output_tokens": 3, "finish_reason": finish_reason}


def test_mislykket_length_fortsaettelse_overskriver_ui_udfaldet_men_ikke_providerens(monkeypatch):
    _stub_compat(monkeypatch, _event("length", "Så Antarktis er stedet hvor vi"))
    monkeypatch.setattr("core.services.visible_followup.synthesize_continuation", lambda **_k: "")

    done = _compat_done()

    assert done.finish_reason == "stop"             # UI-udfaldet
    assert done.provider_finish_reason == "length"   # providerens eget
    assert done.completion_confirmed is False


def test_vellykket_fortsaettelse_efter_length_er_ikke_en_ren_afslutning(monkeypatch):
    _stub_compat(monkeypatch, _event("length", "Så Antarktis er stedet hvor vi"))
    monkeypatch.setattr("core.services.visible_followup.synthesize_continuation",
                        lambda **_k: "lytter efter ting.")

    done = _compat_done()

    assert (done.finish_reason, done.provider_finish_reason) == ("stop", "length")
    assert done.completion_confirmed is False


def test_ren_stop_fra_provideren_er_bekraeftet(monkeypatch):
    _stub_compat(monkeypatch, _event("stop"))

    done = _compat_done()

    assert (done.text, done.provider_finish_reason, done.completion_confirmed) == (
        "Færdigt svar.", "stop", True)


def test_stream_uden_finish_reason_er_ikke_bekraeftet(monkeypatch):
    _stub_compat(monkeypatch, _event("", "Svar uden slutmarkør."))

    done = _compat_done()

    assert done.text == "Svar uden slutmarkør." and done.completion_confirmed is False


def _compat_included(monkeypatch, request_text):
    """Kør den rigtige STREAM-gren af compat-adapteren med et manifest på forsøget."""
    from core.services import turn_spans
    from core.services.session_wakeup import WakeupManifest

    manifest = WakeupManifest(
        manifest_id="m1", session_id="s1", binding=("", "", "", ""),
        text="Siden vi sidst snakkede:\n- [09:00:00] runtime.error: boom",
        last_id=0, scanned_to=1, covered=frozenset({1}),
    )
    _stub_compat(monkeypatch, _event("stop"))
    monkeypatch.setattr(adapters, "_build_visible_chat_messages_for_github", lambda **_k: [
        {"role": "system", "content": request_text(manifest)},
        {"role": "user", "content": "hej"},
    ])
    attempt, token = turn_spans.begin()
    attempt.manifest = manifest
    try:
        list(visible_model._stream_openai_compatible_model(
            provider="deepseek", model="deepseek-v4-flash", message="hej",
        ))
    finally:
        turn_spans.release(token)
    return attempt.manifest


def test_compat_stream_endelig_request_med_digesten_bevarer_daekningen(monkeypatch):
    m = _compat_included(monkeypatch, lambda manifest: "regler\n" + manifest.text)
    assert m.included is True and m.covered == frozenset({1})


def test_compat_stream_endelig_request_uden_digesten_kvitteres_ikke(monkeypatch):
    """Før målte jeg kun execute-grenen; stream-grenen, som danner den bekræftede StreamDone,
    blev ikke målt efter profil-tilpasning."""
    m = _compat_included(monkeypatch, lambda manifest: "regler uden hale")
    assert m.included is False and m.covered == frozenset()


# ── Responses (openai) ──────────────────────────────────────────────────────

class _Resp:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _responses_done(monkeypatch, events):
    monkeypatch.setattr(visible_model, "_load_openai_api_key", lambda: "k")
    monkeypatch.setattr(visible_model, "_build_visible_input", lambda m, session_id=None: [])
    monkeypatch.setattr(visible_model.urllib_request, "urlopen", lambda req, timeout=0: _Resp())
    monkeypatch.setattr(visible_model, "_iter_sse_events",
                        lambda response, provider, model: iter(events))
    done = [
        e.result for e in adapters._stream_openai_model(message="hej", model="gpt-x")
        if isinstance(e, visible_model.VisibleModelStreamDone)
    ]
    assert len(done) == 1
    return done[0]


def test_responses_uden_completed_er_ikke_bekraeftet(monkeypatch):
    done = _responses_done(monkeypatch, [
        {"type": "response.output_text.delta", "delta": "Halvt svar"},
    ])

    assert done.text == "Halvt svar"
    assert (done.provider_finish_reason, done.completion_confirmed) == ("", False)


def test_responses_med_completed_er_bekraeftet(monkeypatch):
    done = _responses_done(monkeypatch, [
        {"type": "response.output_text.delta", "delta": "Helt svar"},
        {"type": "response.completed",
         "response": {"usage": {"input_tokens": 5, "output_tokens": 2}}},
    ])

    assert (done.provider_finish_reason, done.completion_confirmed) == ("completed", True)


# ── Ollama (Desks vej) ──────────────────────────────────────────────────────

class _NdjsonResp:
    def __init__(self, events):
        self._lines = [json.dumps(e).encode() for e in events]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def __iter__(self):
        return iter(self._lines)

    def close(self):
        pass


def _ollama_done(monkeypatch, events):
    monkeypatch.setattr(visible_model, "_build_visible_input", lambda m, session_id=None: [
        {"role": "user", "content": [{"type": "input_text", "text": "hej"}]},
    ])
    monkeypatch.setattr(visible_model.urllib_request, "urlopen",
                        lambda req, timeout=0: _NdjsonResp(events))
    done = [
        e.result for e in vmo._stream_ollama_model(message="hej", model="glm-5.2:cloud")
        if isinstance(e, visible_model.VisibleModelStreamDone)
    ]
    assert len(done) == 1
    return done[0]


def test_ollama_stream_der_blot_slutter_uden_done_er_ikke_bekraeftet(monkeypatch):
    """Ren EOF uden done og uden en ødelagt chunk kastede ikke; StreamDone blev dannet af delteksten."""
    done = _ollama_done(monkeypatch, [
        {"message": {"content": "Halvt svar"}, "done": False},
    ])

    assert done.text == "Halvt svar" and done.completion_confirmed is False


def test_ollama_med_done_er_bekraeftet(monkeypatch):
    done = _ollama_done(monkeypatch, [
        {"message": {"content": "Helt svar"}, "done": False},
        {"message": {"content": ""}, "done": True, "done_reason": "stop",
         "prompt_eval_count": 12, "eval_count": 3},
    ])

    assert (done.text, done.provider_finish_reason, done.completion_confirmed) == (
        "Helt svar", "stop", True)


def _ollama_included(monkeypatch, request_text):
    """Kør den rigtige Ollama-adapter med et manifest på forsøget; returnér om digesten
    stod i den endelige beskedliste."""
    from core.services import turn_spans
    from core.services.session_wakeup import WakeupManifest

    manifest = WakeupManifest(
        manifest_id="m1", session_id="s1", binding=("", "", "", ""),
        text="Siden vi sidst snakkede:\n- [09:00:00] runtime.error: boom",
        last_id=0, scanned_to=1, covered=frozenset({1}),
    )
    monkeypatch.setattr(visible_model, "_build_visible_input", lambda m, session_id=None: [
        {"role": "system", "content": [{"type": "input_text", "text": request_text(manifest)}]},
        {"role": "user", "content": [{"type": "input_text", "text": "hej"}]},
    ])
    monkeypatch.setattr(visible_model.urllib_request, "urlopen", lambda req, timeout=0: _NdjsonResp([
        {"message": {"content": "ok"}, "done": True, "done_reason": "stop"},
    ]))
    attempt, token = turn_spans.begin()
    attempt.manifest = manifest
    try:
        list(vmo._stream_ollama_model(message="hej", model="glm-5.2:cloud"))
    finally:
        turn_spans.release(token)
    return attempt.manifest


def test_ollama_endelig_request_med_digesten_bevarer_dækningen(monkeypatch):
    m = _ollama_included(monkeypatch, lambda manifest: "regler\n" + manifest.text)
    assert m.included is True and m.covered == frozenset({1})


def test_ollama_endelig_request_uden_digesten_kvitteres_ikke(monkeypatch):
    m = _ollama_included(monkeypatch, lambda manifest: "regler uden hale")
    assert m.included is False and m.covered == frozenset()


def _ollama_final(monkeypatch, done_event):
    return _ollama_done(monkeypatch, [{"message": {"content": "Svar"}, "done": False}, done_event])


def test_ollama_done_som_streng_false_er_ikke_bekraeftet(monkeypatch):
    """`event.get("done")` er sandfærdig for strengen "false" (Codex' modprøve)."""
    done = _ollama_final(monkeypatch, {"message": {"content": ""}, "done": "false",
                                        "done_reason": "stop"})
    assert done.completion_confirmed is False


@pytest.mark.parametrize("reason", ["error", "cancelled", "load", "unload", "", "ukendt"])
def test_ollama_done_true_med_ikke_ren_grund_er_ikke_bekraeftet(monkeypatch, reason):
    done = _ollama_final(monkeypatch, {"message": {"content": ""}, "done": True,
                                        "done_reason": reason})
    assert done.provider_finish_reason == reason
    assert done.completion_confirmed is False


def test_ollama_done_med_length_er_ikke_bekraeftet(monkeypatch):
    done = _ollama_done(monkeypatch, [
        {"message": {"content": "Afkortet"}, "done": False},
        {"message": {"content": ""}, "done": True, "done_reason": "length"},
    ])

    assert (done.provider_finish_reason, done.completion_confirmed) == ("length", False)
