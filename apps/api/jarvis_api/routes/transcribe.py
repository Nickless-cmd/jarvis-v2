"""POST /transcribe — diktering-transskription til jarvis-desk's mic-knap.

Lokal som standard. provider=auto bruger OpenAI, ElevenLabs og til sidst
lokal Whisper. Et enkelt udbydervalg tillader kun den valgte udbyder.
"""
from __future__ import annotations

import asyncio
import os
import tempfile

from fastapi import APIRouter, Form, UploadFile, Response

router = APIRouter(tags=["chat"])

# Maks ~25 MB lyd (rigeligt til en diktering; beskytter mod misbrug).
_MAX_AUDIO_BYTES = 25 * 1024 * 1024


@router.post("/transcribe")
async def transcribe(
    file: UploadFile, response: Response, language: str = Form(default="da"),
    provider: str = Form(default="local"),
) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    provider = provider.strip().lower() or "local"
    if provider not in ("local", "auto", "openai", "elevenlabs"):
        return {"status": "error", "text": "", "error": "Ukendt udbyder."}
    # Whisper auto-detekterede sprog PR. YTRING → korte/mumlede sætninger blev
    # gættet forkert (skiftede til engelsk). Standard = dansk (Bjørn/Mikkel taler
    # dansk til Jarvis); send language="auto"/"" for at genaktivere auto-detektion.
    lang: str | None = (language or "").strip().lower() or None
    if lang in ("auto", "detect"):
        lang = None
    if lang and not (lang.isascii() and lang.isalpha() and len(lang) in (2, 3)):
        return {"status": "error", "text": "", "error": "Ugyldigt sprog."}
    data = await file.read(_MAX_AUDIO_BYTES + 1)
    if not data:
        return {"status": "error", "text": "", "error": "empty audio"}
    if len(data) > _MAX_AUDIO_BYTES:
        return {"status": "error", "text": "", "error": "audio too large"}

    # Suffix fra upload-filnavnet hjælper PyAV med at vælge demuxer.
    suffix = os.path.splitext(file.filename or "")[1].lower()
    if suffix not in {".m4a", ".webm", ".opus", ".wav", ".mp3", ".mp4", ".ogg", ".flac", ".aac", ".mpeg"}:
        suffix = ".m4a" if file.content_type in ("audio/m4a", "audio/mp4") else ".webm"
    from core.services.dictation import lift_quiet_speech

    lifted = await asyncio.to_thread(lift_quiet_speech, data, suffix)
    if lifted is not None:
        data, suffix = lifted, ".wav"
    tmp_path = ""
    try:
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp.write(data)
            tmp_path = tmp.name

        from core.services.dictation import transcribe_file
        # Blokerende (CPU-bundet) → kør i threadpool så event-loop ikke hænger.
        result = await asyncio.to_thread(transcribe_file, tmp_path, language=lang, provider=provider)
        return result
    finally:
        if tmp_path:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
