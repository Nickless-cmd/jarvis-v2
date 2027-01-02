"""Dictation-transskription til jarvis-desk's mic-knap.

Som standard lokal faster-whisper. Ekstern talegenkendelse kræver et eksplicit valg. Adskilt fra
core.skills.voice.stt (som er host-mic/VAD-orienteret og bruger en lille
"tiny"-model) — her bruger vi en bedre default ("small") til diktering og
accepterer en uploadet lydfil (webm/opus/wav — afkodes via PyAV).

Model-størrelse kan overstyres via runtime.json-nøglen
``dictation_whisper_model`` (default "small"), og ordforråds-vinket via
``dictation_initial_prompt``.
"""
from __future__ import annotations

import io
import logging
import wave
from pathlib import Path
from threading import Lock
from typing import Any

logger = logging.getLogger(__name__)

_DEFAULT_MODEL_SIZE = "small"

# Et vink om HVAD der bliver talt om, før modellen hører et ord.
#
# Uden det blev "Jarvis" til "Thomas", og en hel sætning blev til noget andet:
# «Hæld dig der, Thomas. Hæld dig ud.» Det er ikke en svag model — målt på et
# forringet klip er dette vink det eneste der redder navnet, mens både bredere
# søgning, `medium` OG `large-v3` fejler (de to sidste er også 3-6x langsommere).
# Whisper gætter altid på noget dansk-klingende; vinket gør bare Jarvis' eget
# navn til et af de gæt.
#
# Holdt KORT med vilje: et langt vink begynder at trække ord ind i
# transskriptionen som aldrig blev sagt. Efterprøvet — en sætning uden navne
# fik ingen navne indsat, og stilhed forblev stille.
_DEFAULT_INITIAL_PROMPT = "Samtale med Jarvis. Bjørn taler dansk."

# Grådig afkodning (beam_size=1) sparer ~0,1s og koster nøjagtighed på svær
# lyd. Målt: 1,7s → 1,8s. Det er ikke en afvejning værd at holde fast i.
_BEAM_SIZE = 5
_model_lock = Lock()
_model_cache: dict[tuple[str, str, str], Any] = {}


def _resolve_model_size(explicit: str | None) -> str:
    if explicit:
        return explicit
    try:
        from core.runtime.secrets import read_runtime_key
        cfg = read_runtime_key("dictation_whisper_model")
        if cfg:
            return str(cfg)
    except Exception:
        pass
    return _DEFAULT_MODEL_SIZE


def _resolve_initial_prompt(explicit: str | None) -> str | None:
    if explicit is not None:
        return explicit or None
    try:
        from core.runtime.secrets import read_runtime_key
        cfg = read_runtime_key("dictation_initial_prompt")
        if cfg is not None:
            return str(cfg) or None
    except Exception:
        pass
    return _DEFAULT_INITIAL_PROMPT


def _get_model(model_size: str, device: str = "cpu", compute_type: str = "int8") -> Any:
    key = (model_size, device, compute_type)
    with _model_lock:
        cached = _model_cache.get(key)
        if cached is None:
            from faster_whisper import WhisperModel
            cached = WhisperModel(model_size, device=device, compute_type=compute_type)
            _model_cache[key] = cached
        return cached


def _join_segments(segments: Any) -> str:
    """Saml whisper-segmenter til én streng. Ren funktion (testbar)."""
    return " ".join(s.text.strip() for s in segments).strip()


def _cloud_transcript(path: str, provider: str, language: str | None) -> dict[str, str]:
    """Only call after opt-in. Neither the original filename nor private Whisper prompt leaves Jarvis."""
    import requests
    from core.runtime.secrets import read_runtime_key

    if provider == "openai":
        key = str(read_runtime_key("openai_api_key") or "").strip()
        url = "https://api.openai.com/v1/audio/transcriptions"
        headers = {"Authorization": f"Bearer {key}"}
        data = {"model": "gpt-4o-mini-transcribe"}
        if language:
            data["language"] = language
    elif provider == "elevenlabs":
        from core.skills.voice.tts import _get_elevenlabs_key
        key = _get_elevenlabs_key()
        url = "https://api.elevenlabs.io/v1/speech-to-text"
        headers = {"xi-api-key": key}
        data = {"model_id": "scribe_v1", "tag_audio_events": "false"}
        if language:
            data["language_code"] = language
    else:
        raise ValueError("Unknown dictation provider")
    if not key:
        raise RuntimeError("Not configured")
    suffix = Path(path).suffix.lower()
    with open(path, "rb") as audio:
        response = requests.post(
            url, headers=headers, data=data,
            files={"file": ("audio" + suffix, audio, "application/octet-stream")},
            timeout=(2, 8), allow_redirects=False,
        )
    if response.status_code != 200:
        raise RuntimeError("Transcription unavailable")
    result = response.json()
    if not isinstance(result, dict) or not isinstance(result.get("text"), str):
        raise ValueError("Invalid transcription")
    # Empty text means silence. Never share the same clip again on silence.
    detected = result.get("language_code") or result.get("language")
    return {"status": "ok", "text": result["text"].strip(), "provider": provider,
            "language": language or (detected if isinstance(detected, str) else "")}


def _error() -> dict[str, str]:
    return {"status": "error", "text": "", "error": "Kunne ikke genkende talen. Prøv igen."}


def transcribe_file(
    path: str,
    *,
    provider: str = "local",
    model_size: str | None = None,
    language: str | None = None,
    initial_prompt: str | None = None,
) -> dict[str, Any]:
    """Transskribér en lydfil. Returnerer {status, text, language}.

    language=None → auto-detektion (håndterer dansk + engelsk). Blokerende
    (CPU-bundet) — kald via threadpool fra async-routes.
    """
    if provider not in ("local", "auto", "elevenlabs", "openai"):
        return _error()
    if provider != "local":
        choices = ("openai", "elevenlabs") if provider == "auto" else (provider,)
        for choice in choices:
            try:
                return _cloud_transcript(path, choice, language)
            except Exception as exc:
                logger.warning("dictation: %s failed (%s)", choice, type(exc).__name__)
        if provider != "auto":
            return _error()
    size = _resolve_model_size(model_size)
    try:
        model = _get_model(size)
        segments, info = model.transcribe(
            path,
            language=language,
            beam_size=_BEAM_SIZE,
            vad_filter=True,
            condition_on_previous_text=False,
            initial_prompt=_resolve_initial_prompt(initial_prompt),
        )
        text = _join_segments(segments)
        return {
            "status": "ok",
            "provider": "local",
            "text": text,
            "language": getattr(info, "language", "") or "",
        }
    except Exception as exc:
        logger.error("dictation: local failed (%s)", type(exc).__name__)
        return _error()


def lift_quiet_speech(data: bytes, suffix: str) -> bytes | None:
    """Return mono PCM only for weak, varying audio. None preserves the exact upload."""
    if len(data) > 2_000_000:
        return None
    if suffix == ".webm" and data.startswith(b"\x1aE\xdf\xa3"):
        fmt = "webm"
    elif suffix in {".mp4", ".m4a"} and data[4:8] == b"ftyp":
        fmt = "mov"
    else:
        return None

    try:
        import av
        import numpy as np
    except ImportError:
        logger.debug("Microphone levelling unavailable, keeping original clip")
        return None

    rate = 24000
    pcm = bytearray()
    try:
        # Never auto-detect a playlist or follow external file references.
        with av.open(io.BytesIO(data), format=fmt, options={"protocol_whitelist": "pipe"}) as source:
            if len(source.streams) != 1 or len(source.streams.audio) != 1:
                return None
            track = source.streams.audio[0]
            if track.codec_context.name not in ("aac", "opus") or not 1 <= track.channels <= 2:
                return None
            if not 8000 <= track.rate <= 96000:
                return None
            resample = av.AudioResampler(format="s16", layout="mono", rate=rate)
            for frame in source.decode(track):
                for chunk in resample.resample(frame):
                    pcm.extend(chunk.to_ndarray().tobytes())
                if len(pcm) > 2 * rate * 32:
                    return None
            for chunk in resample.resample(None):
                pcm.extend(chunk.to_ndarray().tobytes())
    except (av.error.FFmpegError, OSError, ValueError, TypeError, OverflowError) as exc:
        logger.debug("Keeping original microphone clip (%s)", type(exc).__name__)
        return None
    if len(pcm) < rate // 2:
        return None
    samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
    peak = float(np.max(np.abs(samples)))
    if not 100 < peak < 6554:
        return None
    # Compare energy across 20 ms frames. Keep constant noise and near-silence unchanged.
    width = rate // 50
    frames = samples[:len(samples) // width * width].reshape(-1, width)
    quiet, loud = np.percentile(np.sqrt(np.mean(frames**2, axis=1)), [15, 95])
    if loud < 45 or loud < 3 * quiet:
        return None
    # One fixed gain for the whole clip. Maximum +12 dB, no pumping, no trimming.
    gain = min(3.98, 8192 / peak, 3300 / loud)
    if gain < 1.25:
        return None
    out = io.BytesIO()
    with wave.open(out, "wb") as wav:
        wav.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        wav.writeframes((samples * gain).astype("<i2").tobytes())
    return out.getvalue()
