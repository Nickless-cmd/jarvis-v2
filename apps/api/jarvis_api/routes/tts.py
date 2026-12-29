"""MP3 synthesis. Mobile auto selects Danish ElevenLabs then OpenAI.
Legacy auto keeps its configured ElevenLabs / Edge behavior. Explicit choices
are never sent to another provider.
"""
from __future__ import annotations

import asyncio
import io
import logging
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

router = APIRouter()
logger = logging.getLogger("uvicorn.error")

_DEFAULT_VOICE = "da-DK-JeppeNeural"
_OPENAI_VOICE = "cedar"
_MAX_TEXT_CHARS = 5000  # sanity cap; long Jarvis monologues should be summarized first

def _elevenlabs_voice_id() -> str:
    """Jarvis' stemme-id — ÉT sted, nemlig i voice-skillen.

    Her stod før en kopi af id'et med kommentaren «spejlet fra voice-skillen».
    Syntesen nedenfor brugte skillens værdi, mens svar-headeren brugte kopien:
    to sandheder om samme ting, hvor den ene kun ses udefra. Havde de drevet
    fra hinanden, ville headeren roligt have oplyst en anden stemme end den der
    faktisk talte — og dét er præcis den slags fejl man leder længe efter.

    Jarvis fandt selv den samme fejl samme dag og valgte at synkronisere kopien
    med kommentaren «holdes i sync manuelt». Det virker lige nu, men beskriver
    også præcis den fremtid hvor nogen glemmer det. Derfor er kopien væk i
    stedet for opdateret.
    """
    from core.skills.voice.tts import ELEVENLABS_VOICE_ID
    return ELEVENLABS_VOICE_ID


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, description="Text to synthesize.")
    voice: str | None = Field(
        default=None,
        description=(
            "Edge-TTS voice id (e.g. 'da-DK-ChristelNeural', 'da-DK-JeppeNeural', "
            "'en-US-JennyNeural'). Defaults to Danish Jeppe."
        ),
    )
    rate: str | None = Field(
        default=None,
        description="Speed adjustment, e.g. '+0%', '+20%', '-10%'. Default 0.",
    )
    pitch: str | None = Field(
        default=None,
        description="Pitch adjustment, e.g. '+0Hz', '+20Hz'. Default 0.",
    )
    openai_fallback: bool = Field(
        default=False, description="Ved automatisk valg kan OpenAI overtage ved fejl hos ElevenLabs."
    )
    provider: str | None = Field(
        default=None,
        description="auto, elevenlabs, openai or edge. Explicit providers have no fallback.",
    )


def _elevenlabs_preferred() -> bool:
    """Runtime-flag så credits kan spares uden kode-ændring. Default True (ElevenLabs primær)."""
    try:
        from core.runtime.db_core import get_runtime_state_value
        raw = get_runtime_state_value("tts_prefer_elevenlabs", True)
        if isinstance(raw, str):
            return raw.strip().lower() not in ("0", "false", "no", "off")
        return bool(raw)
    except Exception:
        return True


def _synthesize_elevenlabs_bytes(text: str, *, mobile: bool = False) -> bytes:
    """Jarvis' stemme. Mobilen har kort timeout og dansk udtale."""
    from elevenlabs.client import ElevenLabs
    from core.skills.voice.tts import _get_elevenlabs_key, ELEVENLABS_VOICE_ID
    key = _get_elevenlabs_key()
    if not key:
        raise RuntimeError("no elevenlabs api key")
    client = ElevenLabs(api_key=key, timeout=5) if mobile else ElevenLabs(api_key=key)
    audio = client.text_to_speech.convert(
        voice_id=ELEVENLABS_VOICE_ID, text=text,
        model_id="eleven_flash_v2_5", output_format="mp3_44100_128",
        **({"language_code": "da", "request_options": {"max_retries": 0}} if mobile else {}))
    return b"".join(chunk for chunk in audio if chunk)


def _openai_speech(text: str) -> bytes:
    import requests
    from core.runtime.secrets import read_runtime_key

    key = str(read_runtime_key("openai_api_key") or "").strip()
    if not key:
        return b""
    r = requests.post(
        "https://api.openai.com/v1/audio/speech",
        headers={"Authorization": "Bearer " + key},
        json={"model": "gpt-4o-mini-tts", "voice": _OPENAI_VOICE, "input": text,
              "instructions": (
                  "Speak entirely in clear, natural Danish (da-DK) with a native Danish accent from Denmark. "
                  "Use standard Danish pronunciation, a warm conversational tone and an even pace. "
                  "Avoid an English accent."
              )},
        timeout=(2, 6), allow_redirects=False,
    )
    r.raise_for_status()
    mime = r.headers.get("Content-Type", "").split(";")[0].strip().lower()
    return r.content if r.status_code == 200 and mime in ("audio/mpeg", "audio/mp3", "application/octet-stream") else b""


@router.post("/synthesize")
async def synthesize(req: TTSRequest) -> Response:
    """Synthesize text into MP3 with the configured provider and fallbacks.

    Returns audio/mpeg directly so callers can stream-write to a file
    or pipe straight to a player without a roundtrip through JSON.
    """
    text = (req.text or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="text is required")
    if len(text) > _MAX_TEXT_CHARS:
        raise HTTPException(
            status_code=413,
            detail=f"text too long ({len(text)} chars, max {_MAX_TEXT_CHARS})",
        )

    voice = (req.voice or _DEFAULT_VOICE).strip() or _DEFAULT_VOICE
    rate = (req.rate or "+0%").strip() or "+0%"
    pitch = (req.pitch or "+0Hz").strip() or "+0Hz"
    provider = (req.provider or "auto").strip().lower() or "auto"

    audio = b""
    used = ""

    if provider not in ("auto", "elevenlabs", "openai", "edge"):
        raise HTTPException(status_code=400, detail="Ukendt stemmeudbyder")
    mobile_auto = provider == "auto" and req.openai_fallback
    if provider == "elevenlabs" or (provider == "auto" and _elevenlabs_preferred()):
        try:
            audio = await asyncio.to_thread(
                _synthesize_elevenlabs_bytes, text, mobile=mobile_auto or provider == "elevenlabs",
            )
            if audio:
                used = "elevenlabs"
        except Exception as exc:
            logger.info("tts: elevenlabs failed (%s)", type(exc).__name__)
    if not audio and (provider == "openai" or mobile_auto):
        try:
            audio = await asyncio.to_thread(_openai_speech, text)
            if audio:
                used = "openai"
        except Exception as exc:
            logger.info("tts: openai failed (%s)", type(exc).__name__)

    if not audio and (provider == "edge" or (provider == "auto" and not mobile_auto)):
        try:
            import edge_tts
        except ImportError:
            raise HTTPException(status_code=503, detail="Stemmen er ikke tilgængelig") from None
        buf = io.BytesIO()
        try:
            communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
            async for chunk in communicate.stream():
                if chunk.get("type") == "audio":
                    buf.write(chunk.get("data") or b"")
        except Exception as exc:
            logger.warning("edge-tts failed (%s)", type(exc).__name__)
            raise HTTPException(status_code=502, detail="Kunne ikke danne tale") from None
        audio = buf.getvalue()
        used = "edge"

    if not audio:
        raise HTTPException(status_code=502, detail="Kunne ikke danne tale")

    return Response(
        content=audio,
        media_type="audio/mpeg",
        headers={
            "Content-Disposition": "inline; filename=tts.mp3",
            "X-TTS-Provider": used,
            "X-TTS-Voice": (_elevenlabs_voice_id() if used == "elevenlabs" else _OPENAI_VOICE if used == "openai" else voice),
            "Cache-Control": "private, no-store",
            "X-TTS-Bytes": str(len(audio)),
        },
    )


@router.get("/voices")
async def list_voices(lang: str | None = None) -> dict[str, Any]:
    """List available Edge-TTS voices, optionally filtered by language tag.

    Useful for surfacing a voice picker in the UI. lang is matched as a
    case-insensitive prefix on the voice's Locale field (e.g. 'da' →
    all Danish voices; 'en-US' → US English only).
    """
    try:
        import edge_tts
    except ImportError:
        raise HTTPException(status_code=503, detail="Stemmer er ikke tilgængelige") from None

    try:
        all_voices = await edge_tts.list_voices()
    except Exception:
        raise HTTPException(status_code=502, detail="Kunne ikke hente stemmer") from None

    if lang:
        prefix = lang.strip().lower()
        all_voices = [v for v in all_voices if (v.get("Locale") or "").lower().startswith(prefix)]

    # Slim shape — just what a picker UI needs.
    return {
        "count": len(all_voices),
        "voices": [
            {
                "name": v.get("ShortName") or v.get("Name"),
                "locale": v.get("Locale"),
                "gender": v.get("Gender"),
                "friendly": v.get("FriendlyName"),
            }
            for v in all_voices
        ],
    }
