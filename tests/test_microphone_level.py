import io
import wave

import pytest

np = pytest.importorskip("numpy")
av = pytest.importorskip("av")

from core.services.dictation import lift_quiet_speech


def recording(level, ext=".webm", steady=False):
    """Mono AAC or Opus with the same pauses and level envelope as speech."""
    t = np.arange(48000, dtype=np.float64) / 48000
    amp = level if steady else level * np.where((t > .2) & (t < .8), 1., .015)
    x = (amp * np.sin(2 * np.pi * 310 * t)).astype(np.float32)
    buf = io.BytesIO()
    with av.open(buf, "w", format="webm" if ext == ".webm" else "mp4") as c:
        stream = c.add_stream("libopus" if ext == ".webm" else "aac", rate=48000)
        stream.layout = "mono"
        f = av.AudioFrame.from_ndarray(x[None, :], format="fltp", layout="mono")
        f.sample_rate = 48000
        for packet in [*stream.encode(f), *stream.encode(None)]:
            c.mux(packet)
    return buf.getvalue()


@pytest.mark.parametrize("ext", [".webm", ".m4a"])
def test_raise_soft_clip_without_clipping_or_trimming(ext):
    output = lift_quiet_speech(recording(.027, ext), ext)
    assert output is not None
    with wave.open(io.BytesIO(output)) as wav:
        assert wav.getnchannels() == 1
        assert .98 < wav.getnframes() / wav.getframerate() < 1.05
        pcm = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
        assert .08 < np.max(np.abs(pcm)) / 32768 < .16


def test_never_raise_silence_steady_hum_or_normal_speech():
    for value, steady in [(0, False), (.0003, False), (.04, True), (.55, False)]:
        assert lift_quiet_speech(recording(value, steady=steady), ".webm") is None
    assert lift_quiet_speech(b"invalid", ".webm") is None
    assert lift_quiet_speech(b"\x1aE\xdf\xa3broken", ".webm") is None
    assert lift_quiet_speech(recording(.027), ".unknown") is None


def test_transcribe_preserves_provider_and_cleans_up_quiet_wav(monkeypatch, isolated_runtime):
    from pathlib import Path
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.routes.transcribe import router
    from core.services import dictation

    files = []

    def hear(path, *, provider, language):
        files.append(Path(path))
        assert files[-1].suffix == ".wav" and files[-1].read_bytes().startswith(b"RIFF")
        assert (provider, language) == ("openai", "da")
        return {"provider": provider, "status": "ok", "text": "test"}

    monkeypatch.setattr(dictation, "transcribe_file", hear)
    test = FastAPI()
    test.include_router(router)
    with TestClient(test) as client:
        response = client.post("/transcribe", files={"file": ("mic.webm", recording(.027))},
                               data={"provider": "openai"})
        assert response.json()["provider"] == "openai"
    assert len(files) == 1 and not files[0].exists()


def test_browser_can_identify_actual_voice(isolated_runtime):
    from apps.api.jarvis_api.app import app
    from starlette.middleware.cors import CORSMiddleware
    cors = next(m for m in app.user_middleware if m.cls is CORSMiddleware)
    assert "X-TTS-Provider" in cors.kwargs["expose_headers"]
