"""Tests for core/skills/voice/tts.py — path resolution and pure helpers."""

import os
from pathlib import Path

import pytest


# --- Constants & path resolution ---

def test_ffmpeg_path_resolved():
    """FFMPEG should resolve via shutil.which or conda fallback."""
    from core.skills.voice.tts import _FFMPEG
    assert isinstance(_FFMPEG, str)
    assert _FFMPEG.endswith("ffmpeg")
    # Path should exist at one of the expected locations
    if os.path.exists(_FFMPEG):
        assert os.access(_FFMPEG, os.X_OK)


def test_paplay_path_resolved():
    """PAPLAY should resolve via shutil.which or conda fallback."""
    from core.skills.voice.tts import _PAPLAY
    assert isinstance(_PAPLAY, str)
    assert _PAPLAY.endswith("paplay") or _PAPLAY.endswith("paplay.exe")


def test_ffplay_path_resolved():
    """FFPLAY should resolve via shutil.which or conda fallback."""
    from core.skills.voice.tts import _FFPLAY
    assert isinstance(_FFPLAY, str)
    assert _FFPLAY.endswith("ffplay") or _FFPLAY.endswith("ffplay.exe")


def test_conda_bin_path():
    """CONDA_BIN should point to expected miniconda env bin."""
    from core.skills.voice.tts import _CONDA_BIN
    assert isinstance(_CONDA_BIN, Path)
    assert "miniconda3" in str(_CONDA_BIN)


def test_edge_voices_configured():
    """EDGE_VOICES should have at least a Danish primary voice."""
    from core.skills.voice.tts import EDGE_VOICES
    assert isinstance(EDGE_VOICES, list)
    assert len(EDGE_VOICES) >= 1
    assert EDGE_VOICES[0].startswith("da-")


def test_elevenlabs_voice_id():
    """ELEVENLABS_VOICE_ID should be a non-empty string."""
    from core.skills.voice.tts import ELEVENLABS_VOICE_ID
    assert isinstance(ELEVENLABS_VOICE_ID, str)
    assert len(ELEVENLABS_VOICE_ID) > 0


# --- Helper functions ---

def test_pipewire_env_contains_runtime_dir():
    """_pipewire_env should include XDG_RUNTIME_DIR set to /run/user/<uid>."""
    from core.skills.voice.tts import _pipewire_env
    env = _pipewire_env()
    assert "XDG_RUNTIME_DIR" in env
    assert env["XDG_RUNTIME_DIR"] == f"/run/user/{os.getuid()}"


def test_pipewire_env_inherits_path():
    """_pipewire_env should inherit PATH from the current environment."""
    from core.skills.voice.tts import _pipewire_env
    env = _pipewire_env()
    assert "PATH" in env
    assert env["PATH"] == os.environ.get("PATH", "")


def test_route_and_skill_agree_on_the_voice():
    """Stemme-id'et skal have ÉT hjem.

    Ruten havde sin egen kopi med kommentaren «spejlet fra voice-skillen».
    Syntesen brugte skillens værdi, mens svar-headeren brugte kopien — så hvis
    de drev fra hinanden, ville headeren roligt oplyse en anden stemme end den
    der faktisk talte. Den slags fejl leder man længe efter.
    """
    from apps.api.jarvis_api.routes.tts import _elevenlabs_voice_id
    from core.skills.voice.tts import ELEVENLABS_VOICE_ID

    assert _elevenlabs_voice_id() == ELEVENLABS_VOICE_ID


def test_mobile_voice_fallback_respects_credit_preference(monkeypatch):
    import asyncio
    import sys
    from types import SimpleNamespace
    from apps.api.jarvis_api.routes import tts

    calls = []

    def fail(text, *, mobile):
        calls.append("elevenlabs")
        raise RuntimeError()

    class Edge:
        def __init__(self, **kw):
            calls.append("edge")

        async def stream(self):
            yield {"type": "audio", "data": b"mp3"}

    monkeypatch.setitem(sys.modules, "edge_tts", SimpleNamespace(Communicate=Edge))
    monkeypatch.setattr(tts, "_elevenlabs_preferred", lambda: True)
    monkeypatch.setattr(tts, "_synthesize_elevenlabs_bytes", fail)
    monkeypatch.setattr(tts, "_openai_speech", lambda text: calls.append("openai") or b"mp3")

    def speak(**kw):
        return asyncio.run(tts.synthesize(tts.TTSRequest(text="Hej", **kw)))

    assert speak().headers["x-tts-provider"] == "edge"
    assert calls == ["elevenlabs", "edge"]
    calls.clear()
    response = speak(openai_fallback=True)
    assert response.headers["x-tts-provider"] == "openai"
    assert response.headers["x-tts-voice"] == "cedar"
    assert calls == ["elevenlabs", "openai"]
    calls.clear()
    monkeypatch.setattr(tts, "_elevenlabs_preferred", lambda: False)
    assert speak(openai_fallback=True).headers["x-tts-provider"] == "openai"
    assert calls == ["openai"]
    calls.clear()
    assert speak().headers["x-tts-provider"] == "edge"
    assert calls == ["edge"]


def test_explicit_and_mobile_auto_stay_with_the_chosen_providers(monkeypatch, caplog):
    import asyncio
    import sys
    from types import SimpleNamespace
    from fastapi import HTTPException
    from apps.api.jarvis_api.routes import tts

    calls = []

    def fail(text, *, mobile):
        calls.append("elevenlabs")
        raise RuntimeError("private-provider-details")

    def speak(provider):
        return asyncio.run(tts.synthesize(tts.TTSRequest(text="Hej", provider=provider, openai_fallback=True)))

    monkeypatch.setitem(sys.modules, "edge_tts", SimpleNamespace(Communicate=lambda **kw: pytest.fail("Edge")))
    monkeypatch.setattr(tts, "_elevenlabs_preferred", lambda: True)
    monkeypatch.setattr(tts, "_synthesize_elevenlabs_bytes", fail)
    monkeypatch.setattr(tts, "_openai_speech", lambda text: calls.append("openai") or b"mp3")
    assert speak("openai").headers["X-TTS-Provider"] == "openai"
    assert calls == ["openai"]
    calls.clear()
    with pytest.raises(HTTPException) as error:
        speak("elevenlabs")
    assert error.value.status_code == 502 and calls == ["elevenlabs"]
    assert "private-provider-details" not in str(error.value.detail) + caplog.text
    monkeypatch.setattr(tts, "_openai_speech", lambda text: b"")
    with pytest.raises(HTTPException) as error:
        speak("auto")
    assert error.value.status_code == 502
    with pytest.raises(HTTPException) as error:
        speak("other")
    assert error.value.status_code == 400


def test_speech_config_and_danish(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from apps.api.jarvis_api.routes import tts

    get_key = Mock(return_value=" fixture ")
    monkeypatch.setattr("core.runtime.secrets.read_runtime_key", get_key)
    synth = Mock(return_value=[b"audio"])
    sdk = Mock(return_value=SimpleNamespace(text_to_speech=SimpleNamespace(convert=synth)))
    monkeypatch.setattr("elevenlabs.client.ElevenLabs", sdk)
    assert tts._synthesize_elevenlabs_bytes("Hej", mobile=True) == b"audio"
    get_key.assert_called_once_with("elevenlabs_api_key")
    assert synth.call_args.kwargs["language_code"] == "da"
    assert sdk.call_args.kwargs["timeout"] == 5
    post = Mock(return_value=Mock(status_code=200, headers={"Content-Type": "audio/mpeg"}, content=b"audio"))
    monkeypatch.setattr("requests.post", post)
    assert tts._openai_speech("Hej") == b"audio"
    get_key.assert_called_with("openai_api_key")
    assert "da-DK" in post.call_args.kwargs["json"]["instructions"]
    assert post.call_args.kwargs["json"]["voice"] == "cedar"
    assert not post.call_args.kwargs["allow_redirects"]
    post.return_value.headers["Content-Type"] = "application/json"
    assert tts._openai_speech("Hej") == b""
