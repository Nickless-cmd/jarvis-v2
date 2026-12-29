"""Order ordinary chat submissions before they become visible to prompt assembly."""
from __future__ import annotations

import asyncio
import hashlib
import json
from collections import deque
from contextlib import asynccontextmanager
import threading
import time

from fastapi import HTTPException

from core.services import run_event_log as rel

# Same process boundary as the detached event log. Never hold the mutex during
# I/O or across an await. No message bodies or credentials in the waiting list.
_lock = threading.Lock()
_waiters: dict[str, deque[bytes]] = {}
_MAX_WAIT = 45.0
_POLL = 0.05


def _busy() -> HTTPException:
    return HTTPException(409, detail="previous_turn_busy")


def submission_key(body) -> bytes:
    """Detect overlapping copies across devices without retaining the message."""
    content = [body.message.strip(), body.attachment_ids, getattr(body, "selected_surface", None)]
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).digest()


@asynccontextmanager
async def admission(session_id: str, request, ticket: bytes):
    """Keep admission until the producer is registered, not until SSE disconnects."""
    with _lock:
        queue = _waiters.setdefault(session_id, deque())
        if ticket in queue:
            raise HTTPException(409, detail="duplicate_turn_pending")
        if len(queue) >= 8:
            raise _busy()
        queue.append(ticket)
    try:
        until = time.monotonic() + _MAX_WAIT
        waited = False
        while True:
            with _lock:
                first = queue[0] == ticket
            active = rel.interactive_post_key(session_id)
            if active == ticket:
                raise HTTPException(409, detail="duplicate_turn_pending")
            if first and active is None:
                break
            if time.monotonic() >= until:
                raise _busy()
            await asyncio.sleep(_POLL)
            waited = True
            if request is not None and await request.is_disconnected():
                raise HTTPException(499, detail="client_disconnected")
        yield waited
    finally:
        with _lock:
            queue.remove(ticket)
            if not queue:
                del _waiters[session_id]
