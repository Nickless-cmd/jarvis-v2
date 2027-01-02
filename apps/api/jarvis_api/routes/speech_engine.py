"""Ephemeral owner-initiated Speech Engine relay on the single API worker.

Only the phone talks to the authenticated Jarvis chat APIs. This relay never
executes a prompt, supplies a role, opens a chat or holds a Jarvis credential.
WebSockets do not traverse the HTTP authentication middleware.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
import secrets
from contextlib import suppress
from dataclasses import dataclass, field

import httpx
import jwt
from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse

from core.runtime.jarvisx_auth import require_owner
from core.runtime.secrets import read_runtime_key
from core.skills.voice.tts import _get_elevenlabs_key

router = APIRouter(prefix="/voice/engine")
_HEADER = "x-elevenlabs-speech-engine-authorization"
_ISSUER = "https://api.elevenlabs.io/convai/speech-engine"
_SUBJECT = "convai_speech_engine_upstream"
_BIND_SECONDS = 60
_CALL_SECONDS = 3600
_PING_SECONDS = 30
_CAPACITY = 16
_CALLS: dict[str, "_Call"] = {}
_handshakes = 0


def _verified(raw: str) -> bool:
    """ElevenLabs Speech Engine SDK authentication, using PyJWT."""
    if not raw or len(raw) > 8192:
        return False
    try:
        key = _get_elevenlabs_key()
        if not key:
            return False
        # The issuer signs with the base key even on regional accounts.
        base = re.sub(r"_residency_[a-z0-9]+$", "", key.strip())
        if not base:
            return False
        token = re.sub(r"^bearer\s+", "", raw.strip(), flags=re.IGNORECASE)
        claims = jwt.decode(
            token, hashlib.sha256(base.encode()).digest(), algorithms=["HS256"],
            issuer=_ISSUER, leeway=60,
            options={"require": ["iss", "sub", "exp", "iat"]},
        )
        return (claims["sub"] == _SUBJECT and type(claims["iat"]) in (int, float)
                and type(claims["exp"]) in (int, float) and claims["exp"] > claims["iat"])
    except (jwt.PyJWTError, ValueError, TypeError, OverflowError):  # Malformed provider claims must deny the handshake.
        return False


async def _issue() -> tuple[str, str]:
    def settings():
        return _get_elevenlabs_key(), str(read_runtime_key("elevenlabs_speech_engine_id")).strip()

    try:
        key, engine = await asyncio.to_thread(settings)
    except Exception:
        key, engine = None, ""
    if not key or not re.fullmatch(r"(?:seng|agent)_[A-Za-z0-9_-]{1,160}", engine):
        raise HTTPException(503, "Talesamtale er ikke konfigureret.")
    try:
        async with httpx.AsyncClient(timeout=8, follow_redirects=False) as client:
            response = await client.get(
                "https://api.elevenlabs.io/v1/convai/conversation/token",
                params={"agent_id": engine}, headers={"xi-api-key": key},
            )
            response.raise_for_status()
            body = response.json()
        token, cid = body["token"], body["conversation_id"]
        if not isinstance(token, str) or not token.strip() or not isinstance(cid, str) or not 1 <= len(cid) <= 256:
            raise ValueError()
        return token, cid
    except Exception:
        raise HTTPException(502, "Kunne ikke åbne talesamtalen.") from None


@router.post("/token", dependencies=[Depends(require_owner)])
async def token():
    if len(_CALLS) >= _CAPACITY:
        raise HTTPException(429, "Prøv igen om lidt.")
    value, cid = await _issue()
    if cid in _CALLS or len(_CALLS) >= _CAPACITY:
        raise HTTPException(503, "Prøv igen om lidt.")
    ticket = secrets.token_urlsafe(32)
    call = _Call(cid, ticket)
    _CALLS[cid] = call
    call.expiry = asyncio.get_running_loop().call_later(_BIND_SECONDS, call.drop)
    return JSONResponse({"token": value, "conversation_id": cid, "ticket": ticket},
                        headers={"Cache-Control": "private, no-store"})


async def _read(ws: WebSocket, limit: int) -> dict:
    packet = await ws.receive()
    if packet["type"] == "websocket.disconnect":
        raise WebSocketDisconnect()
    data = packet.get("text")
    if not data or len(data) > limit:
        raise ValueError()
    frame = json.loads(data)
    if not isinstance(frame, dict):
        raise ValueError()
    return frame


async def _send(ws: WebSocket, frame: dict) -> None:
    await asyncio.wait_for(ws.send_json(frame), timeout=4)


@dataclass
class _Call:
    cid: str
    ticket: str = field(repr=False)
    mobile: WebSocket | None = None
    engine: WebSocket | None = None
    expiry: asyncio.TimerHandle | None = None
    closed: asyncio.Event = field(default_factory=asyncio.Event)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    current: str | None = None
    event_id: int | None = None
    history_length: int = 0
    pending: str = field(default="", repr=False)
    answer_size: int = 0
    last_words: str = field(default="", repr=False)
    last_at: float = 0
    settling: asyncio.Task | None = field(default=None, repr=False)

    def drop(self) -> None:
        if _CALLS.get(self.cid) is self:
            del _CALLS[self.cid]
        if self.expiry:
            self.expiry.cancel()
        if self.settling:
            self.settling.cancel()
            self.settling = None
        self.last_words = self.pending = self.ticket = ""
        self.current = None
        self.closed.set()

    async def attach(self, ws: WebSocket, mobile: bool) -> None:
        if mobile:
            await _send(ws, {"type": "bound"})
        else:
            await _send(ws, {"type": "init_ack", "auth_scheme": "hs256"})
        if self.engine and self.mobile:
            if self.expiry:
                self.expiry.cancel()
            self.expiry = asyncio.get_running_loop().call_later(_CALL_SECONDS, self.drop)
            await _send(self.mobile, {"type": "ready"})
            if not self.settling:
                await self.deliver()

    async def deliver(self) -> None:
        if self.mobile and self.pending:
            await _send(self.mobile, {"type": "turn", "id": self.current, "text": self.pending})
            self.pending = ""

    async def settle(self, delay: float) -> None:
        # Keep the websocket reader free for revisions, pings and hangup.
        try:
            await asyncio.sleep(delay)
            async with self.lock:
                if self.settling is asyncio.current_task() and not self.closed.is_set():
                    self.settling = None
                    await self.deliver()
        except (WebSocketDisconnect, RuntimeError, OSError, TimeoutError):
            self.drop()

    async def transcript(self, frame: dict) -> None:
        # The provider sends its whole transcript. Only a new trailing user
        # utterance goes to the phone. Never relay historical or agent text.
        history = frame.get("user_transcript")
        if not isinstance(history, list) or not history:
            return
        last = history[-1]
        if not isinstance(last, dict) or last.get("role") != "user":
            return
        event = frame.get("event_id")
        if event is None:
            if self.event_id is not None or len(history) <= self.history_length:
                return
        elif type(event) is not int or event < 0:
            raise ValueError()
        elif self.event_id is not None and event <= self.event_id:
            return
        text = last.get("content")
        if not isinstance(text, str) or len(text) > 12000:
            raise ValueError()
        # Speech Engine emits "..." on silence, and can revise punctuation
        # under a second event ID. Neither is another instruction to Jarvis.
        words = re.sub(r"[.,?!…]+(?=\s|$)", "", " ".join(text.casefold().split())).strip()
        if not words:
            # Close synthetic silence prompts so the provider does not wait
            # for a missing upstream reply. Do not cut off an active job.
            if self.engine and not self.current and text.strip() in {"...", "…"}:
                self.event_id = event
                await _send(self.engine, {
                    "type": "agent_response", "event_id": event, "content": "", "is_final": True,
                })
            return
        self.event_id = event
        now = asyncio.get_running_loop().time()
        if words == self.last_words and now - self.last_at < 1.8 and len(history) == self.history_length:
            return
        self.last_words, self.last_at = words, now
        self.history_length = len(history)
        self.current = secrets.token_urlsafe(16)
        self.answer_size = 0
        self.pending = text.strip()
        # The provider may revise a whole sentence several times under
        # successive IDs. Never start multiple jobs for those hypotheses.
        if self.settling:
            self.settling.cancel()
        greeting = re.fullmatch(r"(?:(?:hej|hallo|hey) )?jarvis|hej|hallo", words)
        self.settling = asyncio.create_task(self.settle(1.35 if greeting else 0.56))

    async def answer(self, frame: dict) -> None:
        if not self.engine or not self.current or frame.get("id") != self.current:
            return
        chunk, final = frame.get("text"), frame.get("final")
        if not isinstance(chunk, str) or type(final) is not bool:
            raise ValueError()
        self.answer_size += len(chunk)
        if self.answer_size > 64000:
            raise ValueError()
        reply = {"type": "agent_response", "event_id": self.event_id}
        if chunk:
            await _send(self.engine, {**reply, "content": chunk, "is_final": False})
        if final:
            self.current = None
            await _send(self.engine, {**reply, "content": "", "is_final": True})

    async def pump(self, ws: WebSocket, mobile: bool) -> None:
        while not self.closed.is_set():
            try:
                if mobile:
                    try:
                        msg = await asyncio.wait_for(_read(ws, 32768), timeout=_PING_SECONDS)
                    except TimeoutError:
                        async with self.lock:
                            if self.closed.is_set():
                                return
                            await _send(ws, {"type": "ping"})
                        msg = await asyncio.wait_for(_read(ws, 32768), timeout=_PING_SECONDS)
                else:
                    # The call lease and the mobile ping/pong bound idle resources.
                    msg = await _read(ws, 512000)
            except WebSocketDisconnect:  # Normal end of call, also closes the peer.
                return
            kind = msg.get("type")
            async with self.lock:
                if self.closed.is_set() or kind in ("close", "error"):
                    return
                if kind == "ping":
                    await _send(ws, {"type": "pong"})
                elif mobile and kind == "answer":
                    await self.answer(msg)
                elif not mobile and kind == "user_transcript":
                    await self.transcript(msg)


async def _connect(ws: WebSocket, *, mobile: bool) -> None:
    global _handshakes
    owner: _Call | None = None
    code = 1008
    try:
        if _handshakes >= _CAPACITY * 2:
            return
        _handshakes += 1
        try:
            async with asyncio.timeout(6):
                if not mobile:
                    headers = ws.headers.getlist(_HEADER)
                    if len(headers) != 1 or not await asyncio.to_thread(_verified, headers[0]):
                        return
                await ws.accept()
                first = await _read(ws, 4096)
                if mobile:
                    ticket = first.get("ticket")
                    if first.get("type") != "bind" or not isinstance(ticket, str) or not ticket.isascii() or not ticket:
                        return
                    call = next((c for c in _CALLS.values() if secrets.compare_digest(c.ticket, ticket)), None)
                else:
                    cid = first.get("conversation_id")
                    if first.get("type") != "init" or not isinstance(cid, str):
                        return
                    call = _CALLS.get(cid)
                if call is None:
                    return
                async with call.lock:
                    if call.closed.is_set() or (call.mobile if mobile else call.engine) is not None:
                        return
                    owner = call
                    if mobile:
                        call.ticket = ""
                        call.mobile = ws
                    else:
                        call.engine = ws
                    await call.attach(ws, mobile)
        finally:
            _handshakes -= 1

        # Each side owns its reader. A disconnection on either side interrupts
        # the other reader immediately, including while waiting for the peer.
        async with asyncio.TaskGroup() as group:
            reader = group.create_task(owner.pump(ws, mobile))
            closed = group.create_task(owner.closed.wait())
            await asyncio.wait((reader, closed), return_when=asyncio.FIRST_COMPLETED)
            reader.cancel()
            closed.cancel()
        code = 1000
    except Exception:
        # No raw provider errors, transcripts, headers or tickets in logs.
        code = 1008
    finally:
        if owner is not None:
            owner.drop()
        with suppress(Exception):
            await asyncio.wait_for(ws.close(code=code), timeout=2)


@router.websocket("/mobile")
async def mobile_socket(ws: WebSocket):
    await _connect(ws, mobile=True)


@router.websocket("/ws")
async def provider_socket(ws: WebSocket):
    await _connect(ws, mobile=False)
