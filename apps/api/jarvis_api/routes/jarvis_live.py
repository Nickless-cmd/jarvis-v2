"""Owner-only SDP exchange. The phone delegates through its authenticated chat.

GPT-Live handles WebRTC audio and events directly. No app bearer, chat state,
tool credentials or callable tools go to the provider.
"""
from __future__ import annotations

import asyncio
import re
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from core.runtime.jarvisx_auth import require_owner
from core.runtime.secrets import read_runtime_key

from .flade_validation import PrivateRevisionRoute

_ENDPOINT = "https://api.openai.com/v1/live/sessions"
_MAX_SDP = 64 * 1024
_Mode = Literal["chat", "code"]
_VOICE = (
    "An original male voice in his mid-forties, native speaker of Danish. Speak effortless contemporary "
    "standard Danish with natural Danish melody, stød and soft d sounds. A low, smooth, resonant baritone, "
    "very clear diction, close and intimate studio sound. The discreet poise and crisp timing of a gentleman's "
    "personal assistant, with quiet warmth, subtle dry amusement and exact precision. Conversational, unhurried "
    "yet responsive, short purposeful pauses, lightly polished, never theatrical or metallic. Keep a fully "
    "Danish accent."
)
_STYLE = """Du er Jarvis' talestemme. Tal altid dansk, normalt i en eller to korte sætninger.
Lyt først og giv plads til lange pauser. Tavshed er ikke en ny besked.
Lad samtalen stå åben i stilhed, uden at spørge om brugeren er der. Stop straks midt i sætningen ved afbrydelse eller
rettelse, og lyt til den nye besked. Ved 'stop' eller 'vent' skal du straks tie.
Et lyttende 'mm' eller 'aha' er normalt bare et tegn på, at brugeren følger med."""
_DELEGATION = """Delegate to the backend exactly once for EVERY real user turn.
Start straks en ny klientdelegering til Jarvis for hver ny besked, også en hilsen,
et enkelt spørgsmål, et udsagn, en rettelse, et kort svar som 'ja', en opgave eller
et ønske om hukommelse eller kontekst. Undtag kun ren lyttebekræftelse og talestyring.
Vent altid på Jarvis' svar via session.commentary.append for den aktuelle delegering,
også efter en afbrydelse. Delegér den nye besked og ignorér forsinkede svar på gamle
beskeder. Genoptag ikke selv et afbrudt svar. Gentag aldrig en opgave af dig selv.
Ved ventetid må du kort sige, at du undersøger det. Undgå gentagelser og fyld.
Gengiv resultatet loyalt og kort. Gæt aldrig på svar, tidligere samtaler eller status.
Du har ingen egne værktøjer. Påstå aldrig, at noget er udført, gemt, afbrudt eller
godkendt uden udtrykkelig bekræftelse fra Jarvis. Nævn ikke den tekniske delegering."""
_PROBE = """Dette er en lydprøve. Vent, til brugeren taler. Svar kort på hver ny taletur med
'Jeg hører dig. Du kan afbryde mig når som helst, også midt i en sætning.'
Delegér intet. Udfør ingen opgaver, brug ingen værktøjer, og gem ingen oplysninger."""


class _PrivateCallRoute(PrivateRevisionRoute):
    # Avoid echoing invalid SDP (which includes short-lived ICE credentials).
    max_request_bytes = 96 * 1024
    oversized_detail = "Forbindelsesdata er for store."
    invalid_detail = "Ugyldige forbindelsesdata."


router = APIRouter(prefix="/voice/jarvis-live", route_class=_PrivateCallRoute)


class Offer(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    sdp: str = Field(min_length=1, max_length=_MAX_SDP)
    mode: _Mode
    probe: bool = False


def build_session(voice_id: str, mode: _Mode = "chat", probe: bool = False) -> dict:
    """Return only the Live session configuration. WebRTC negotiates its own format."""
    if not re.fullmatch(r"voice_[a-zA-Z0-9_-]{1,160}", voice_id):
        raise ValueError("Ugyldig Jarvis-stemme.")
    if mode not in ("chat", "code"):
        raise ValueError("Ugyldig samtaletilstand.")
    context = (
        "Du er i Code. Lad Jarvis i den valgte kode-session håndtere kode, filer og kommandoer."
        if mode == "code" else "Du er i Chat. Jarvis har konteksten fra den valgte samtale."
    )
    return {
        "model": "gpt-live-1.2",
        "audio": {"output": {"voice": {"id": voice_id}}},
        "delegation": {"type": "client"},
        "store": False,
        "speech_eagerness": "low",
        "instructions": "\n".join((_VOICE, _STYLE, _PROBE if probe else context + "\n" + _DELEGATION)),
    }


def _settings(mode: _Mode, probe: bool) -> tuple[str, dict]:
    try:
        key = str(read_runtime_key("openai_api_key") or "").strip()
        voice = str(read_runtime_key("openai_jarvis_live_voice_id") or "").strip()
        if not key:
            raise ValueError()
        return key, build_session(voice, mode, probe)
    except Exception:
        raise HTTPException(503, "Jarvis Live eller den valgte stemme er ikke konfigureret.") from None


def _valid_sdp(sdp: object) -> bool:
    # Delegation requires a data channel as well as a microphone. The provider
    # and peer perform full SDP validation. Preserve the exact SDP for both.
    if not isinstance(sdp, str) or not 1 <= len(sdp) <= _MAX_SDP or "\0" in sdp:
        return False
    lines = sdp.splitlines()
    return (lines[0] == "v=0" and any(line.startswith("m=audio ") for line in lines)
            and any(line.startswith("m=application ") for line in lines))


@router.post("/call", dependencies=[Depends(require_owner)])
async def call(offer: Offer):
    if not _valid_sdp(offer.sdp):
        raise HTTPException(422, _PrivateCallRoute.invalid_detail)
    key, session = await asyncio.to_thread(_settings, offer.mode, offer.probe)
    try:
        async with httpx.AsyncClient(timeout=12, follow_redirects=False) as client:
            response = await client.post(
                _ENDPOINT,
                headers={"Authorization": "Bearer " + key},
                json={"session": session, "transport": {"type": "webrtc", "sdp": offer.sdp}},
            )
            if response.status_code != 201:
                raise ValueError()
            transport = response.json()["transport"]
            if transport["type"] != "webrtc" or not _valid_sdp(transport["sdp"]):
                raise ValueError()
    except httpx.TimeoutException:
        raise HTTPException(504, "Jarvis Live svarede ikke i tide.") from None
    except Exception:
        # Do not log exceptions or return the provider's body, session ID or headers.
        raise HTTPException(502, "Kunne ikke åbne Jarvis Live.") from None
    return JSONResponse({"sdp": transport["sdp"]}, headers={"Cache-Control": "private, no-store"})
