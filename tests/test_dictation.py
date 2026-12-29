"""Tests for core.services.dictation — diktering-transskription.

faster-whisper mockes, så vi tester glue-logikken (segment-join, config-
default, fejl-håndtering) uden at loade en rigtig model.
"""
from __future__ import annotations

from types import SimpleNamespace
from unittest import mock

import pytest

import core.services.dictation as d


@pytest.fixture(autouse=True)
def isolated_keys(monkeypatch):
    monkeypatch.setattr("core.runtime.secrets.read_runtime_key", lambda name: None)


def _seg(text):
    return SimpleNamespace(text=text)


class TestJoinSegments:

    def test_joins_and_strips(self):
        segs = [_seg("  Hej "), _seg(" Bjørn.")]
        assert d._join_segments(segs) == "Hej Bjørn."

    def test_empty(self):
        assert d._join_segments([]) == ""


class TestResolveModelSize:

    def test_explicit_wins(self):
        assert d._resolve_model_size("medium") == "medium"

    def test_default_when_none(self, monkeypatch):
        monkeypatch.setattr(d, "read_runtime_key", None, raising=False)
        # Ingen runtime-nøgle → default "small"
        with mock.patch("core.runtime.secrets.read_runtime_key", return_value=None):
            assert d._resolve_model_size(None) == "small"


class TestTranscribeFile:

    def setup_method(self):
        d._model_cache.clear()

    def test_happy_path(self):
        fake_info = SimpleNamespace(language="da")
        fake_model = mock.Mock()
        fake_model.transcribe.return_value = ([_seg("hej"), _seg("verden")], fake_info)
        with mock.patch.object(d, "_get_model", return_value=fake_model):
            out = d.transcribe_file("/tmp/x.webm")
        assert out["status"] == "ok"
        assert out["text"] == "hej verden"
        assert out["language"] == "da"

    def test_error_handled(self):
        with mock.patch.object(d, "_get_model", side_effect=RuntimeError("boom")):
            out = d.transcribe_file("/tmp/x.webm")
        assert out["status"] == "error"
        assert out["text"] == ""
        assert out["error"] and "boom" not in out["error"]

    def test_model_cached(self):
        fake_model = mock.Mock()
        fake_model.transcribe.return_value = ([], SimpleNamespace(language="en"))
        with mock.patch("faster_whisper.WhisperModel", return_value=fake_model) as ctor:
            d.transcribe_file("/tmp/a.webm", model_size="small")
            d.transcribe_file("/tmp/b.webm", model_size="small")
        assert ctor.call_count == 1  # cachet på (size, device, compute_type)


# ---------------------------------------------------------------------------
# Ordforråds-vink. Uden det blev "Jarvis" til "Thomas" i Bjørns egne ture.
# ---------------------------------------------------------------------------

def test_initial_prompt_defaults_to_naming_jarvis():
    from core.services.dictation import _resolve_initial_prompt

    assert "Jarvis" in (_resolve_initial_prompt(None) or "")


def test_explicit_initial_prompt_wins_over_default():
    from core.services.dictation import _resolve_initial_prompt

    assert _resolve_initial_prompt("kun dette") == "kun dette"


def test_empty_prompt_disables_the_hint():
    """En tom streng skal SLUKKE vinket, ikke falde tilbage til standarden —
    ellers kan man ikke slå det fra hvis det en dag trækker ord ind."""
    from core.services.dictation import _resolve_initial_prompt

    assert _resolve_initial_prompt("") is None


def test_transcribe_passes_hint_and_wide_search_to_whisper(monkeypatch):
    """Vinket og søgebredden skal faktisk NÅ modellen. Målingen viste at
    vinket er det eneste der redder navnet på svær lyd; en regression her
    ville være tavs — teksten ville bare blive dårligere igen."""
    import core.services.dictation as d

    seen: dict[str, object] = {}

    class _FakeModel:
        def transcribe(self, path, **kw):
            seen.update(kw)
            return ([], type("I", (), {"language": "da"})())

    monkeypatch.setattr(d, "_get_model", lambda *a, **k: _FakeModel())
    out = d.transcribe_file("/tmp/x.m4a", language="da")

    assert out["status"] == "ok"
    assert seen["beam_size"] == 5
    assert "Jarvis" in str(seen["initial_prompt"])
    assert seen["condition_on_previous_text"] is False


def test_cloud_opt_in_provider_order_local_default_and_silence(monkeypatch, tmp_path, caplog):
    path = tmp_path / "private.m4a"
    path.write_bytes(b"fixture")
    model = mock.Mock()
    model.transcribe.return_value = ([_seg("lokal")], SimpleNamespace(language="da"))
    monkeypatch.setattr(d, "_get_model", lambda _: model)
    monkeypatch.setattr("core.runtime.secrets.read_runtime_key", lambda k: "fixture" if k.endswith("api_key") else None)
    calls = []

    def post(url, **kw):
        assert kw["files"]["file"][0] == "audio.m4a"
        assert kw["files"]["file"][1].read() == b"fixture"
        assert not kw["allow_redirects"] and kw["timeout"]
        calls.append(kw["data"])
        if "openai.com" in url:
            raise RuntimeError("private-provider-details")
        return mock.Mock(status_code=200, json=lambda: {"text": " dansk "})

    monkeypatch.setattr("requests.post", post)
    assert d.transcribe_file(str(path))["provider"] == "local"
    assert not calls
    assert d.transcribe_file(str(path), language="da", provider="auto") == {
        "status": "ok", "text": "dansk", "provider": "elevenlabs", "language": "da",
    }
    assert calls[0]["language"] == calls[1]["language_code"] == "da"
    error = d.transcribe_file(str(path), provider="openai")
    assert error["status"] == "error" and len(calls) == 3
    assert "private-provider-details" not in str(error) + caplog.text
    silence = mock.Mock(return_value=mock.Mock(status_code=200, json=lambda: {"text": ""}))
    monkeypatch.setattr("requests.post", silence)
    assert d.transcribe_file(str(path), provider="auto")["provider"] == "openai"
    assert silence.call_count == 1
    monkeypatch.setattr("requests.post", mock.Mock(side_effect=TimeoutError()))
    assert d.transcribe_file(str(path), provider="auto")["text"] == "lokal"
    assert d.transcribe_file(str(path), provider="elevenlabs")["status"] == "error"


def test_upload_provider_and_private_temporary_file(monkeypatch):
    from pathlib import Path
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.routes.transcribe import router

    app = FastAPI()
    app.include_router(router)
    calls = []

    def transcribe(path, *, language, provider):
        calls.append((Path(path), language, provider))
        assert Path(path).read_bytes() == b"fixture"
        return {"status": "ok", "provider": provider, "text": "Hej"}

    monkeypatch.setattr(d, "transcribe_file", transcribe)
    with TestClient(app) as client:
        for form, expected in (({}, "local"), ({"provider": "auto"}, "auto"),
                               ({"provider": "elevenlabs"}, "elevenlabs"), ({"provider": "openai"}, "openai")):
            response = client.post("/transcribe", files={"file": ("name.m4a", b"fixture")}, data=form)
            assert response.headers["cache-control"] == "private, no-store"
            assert response.json()["provider"] == expected
            temp, language, _ = calls[-1]
            assert language == "da" and temp.suffix == ".m4a" and not temp.exists()
        invalid = client.post("/transcribe", files={"file": ("name", b"fixture")}, data={"provider": "invalid"})
        assert invalid.json()["status"] == "error" and len(calls) == 4
