"""TTS synthesis route — ElevenLabs primær (Jarvis' egen stemme, Mads),
valgfri OpenAI-reserve på mobil og Edge som sidste udvej.

ElevenLabs er produktions-stien; edge-tts bruges kun ved eksplicit valg,
manglende nøgle eller fejl/credit-mangel — ikke som standard. Returns
audio/mpeg bytes so callers (operator_speak on the JarvisX bridge,
future voice modules) can stream-play it.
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
            "'en-US-JennyNeural'). Defaults to Danish Christel."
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
        description="TTS-provider: 'auto' (default: ElevenLabs → edge fallback), "
                    "'elevenlabs' (Jarvis' egen stemme), 'edge' (Microsoft neural).",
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
    """Jarvis' egen ElevenLabs-stemme → MP3-bytes. Genbruger nøgle+voice_id fra voice-skillen
    (ingen dobbelt nøgle-læsning). Kaster ved manglende nøgle / credits-out / fejl → caller falder
    tilbage til edge-tts."""
    from elevenlabs.client import ElevenLabs
    from core.skills.voice.tts import _get_elevenlabs_key, ELEVENLABS_VOICE_ID
    key = _get_elevenlabs_key()
    if not key:
        raise RuntimeError("no elevenlabs api key")
    client = ElevenLabs(api_key=key, timeout=5) if mobile else ElevenLabs(api_key=key)
    audio = client.text_to_speech.convert(
        voice_id=ELEVENLABS_VOICE_ID, text=text,
        model_id="eleven_flash_v2_5", output_format="mp3_44100_128",
        **({"request_options": {"max_retries": 0}} if mobile else {}))
    return b"".join(chunk for chunk in audio if chunk)


def _openai_speech(text: str) -> bytes:
    import requests
    from core.runtime.secrets import read_runtime_key

    key = read_runtime_key("openai_api_key")
    if not key:
        return b""
    r = requests.post(
        "https://api.openai.com/v1/audio/speech",
        headers={"Authorization": "Bearer " + key},
        json={"model": "gpt-4o-mini-tts", "voice": "onyx", "input": text,
              "instructions": "Tal naturligt dansk."},
        timeout=(2, 6),
    )
    r.raise_for_status()
    return r.content if r.headers.get("Content-Type", "").startswith("audio/") else b""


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

    # 1) ElevenLabs primær (Jarvis' egen stemme) — medmindre eksplicit 'edge' valgt, eller
    #    runtime-flag'et sparer credits. Fejl (ingen nøgle / credits-out) → falder til edge.
    if provider in ("auto", "elevenlabs") and (provider == "elevenlabs" or _elevenlabs_preferred()):
        mobile = provider == "auto" and req.openai_fallback
        try:
            audio = await asyncio.to_thread(_synthesize_elevenlabs_bytes, text, mobile=mobile)
            if audio:
                used = "elevenlabs"
        except Exception as exc:
            logger.info("tts: elevenlabs failed (%s)", type(exc).__name__)
        if not audio and mobile:
            try:
                audio = await asyncio.to_thread(_openai_speech, text)
                if audio:
                    used = "openai"
            except Exception as exc:
                logger.info("tts: openai failed (%s)", type(exc).__name__)

    # 2) edge-tts fallback (eller når 'edge' er eksplicit valgt)
    if not audio:
        try:
            import edge_tts
        except ImportError as exc:
            raise HTTPException(status_code=500, detail=f"edge-tts not installed: {exc}")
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
        raise HTTPException(status_code=502, detail="tts returned empty audio")

    return Response(
        content=audio,
        media_type="audio/mpeg",
        headers={
            "Content-Disposition": "inline; filename=tts.mp3",
            "X-TTS-Provider": used,
            "X-TTS-Voice": (_elevenlabs_voice_id() if used == "elevenlabs" else "onyx" if used == "openai" else voice),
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
    except ImportError as exc:
        raise HTTPException(status_code=500, detail=f"edge-tts not installed: {exc}")

    try:
        all_voices = await edge_tts.list_voices()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"voice listing failed: {exc!s}"[:200])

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
