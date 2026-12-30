"""Klientens egen del af TTFT-målingen: ``POST /chat/turn-timeline/client`` (jarvis-ttft-20261230).

Bygget som ``/chat/render-ack``: kun den indloggede ejer, kun hendes egen samtale, 204 ved ok. Klienten sender KUN varigheder i sit eget monotone ur
(ms relativt til C0) og hvilken ramme den parrede; ingen absolutte tider, ingen tekst. Se ``core/services/turn_timeline.py`` for kontrakten.
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field, StrictBool, StrictInt

router = APIRouter(prefix="/chat", tags=["chat"])


class _Client(BaseModel):
    type: Literal["desk", "pwa"]
    build: str = Field(default="", max_length=40)
    mode: Literal["chat", "code"]


class _Marks(BaseModel):
    c1: float | None = None
    c2: float | None = None
    c3: float | None = None
    processed: float | None = None
    commit: float | None = None


class _Matched(BaseModel):
    attempt: StrictInt = Field(ge=0, le=1000)
    block: StrictInt = Field(ge=0, le=1000)
    seq: StrictInt = Field(ge=0, le=10_000_000)


class _Flags(BaseModel):
    hidden: StrictBool = False
    reconnect: StrictBool = False
    replay: StrictBool = False
    out_of_view: StrictBool = False
    late: StrictBool = False


class TurnTimelineClientBody(BaseModel):
    session_id: str = Field(min_length=1, max_length=200)
    run_id: str = Field(min_length=1, max_length=200)
    trace_id: str = Field(min_length=1, max_length=100)
    client: _Client
    marks_ms: _Marks = _Marks()
    matched: _Matched | None = None
    flags: _Flags = _Flags()


@router.post("/turn-timeline/client", status_code=204)
def turn_timeline_client(body: TurnTimelineClientBody) -> Response:
    """Flet klientens måling ind i ejerens egen post. 404 når posten ikke findes for DIG (også når målingen er slukket): ingen lækage."""
    from apps.api.jarvis_api.routes.chat_session_view import kraev_adgang
    from core.identity.workspace_context import current_user_id, current_workspace_name
    from core.services import turn_timeline

    owner = str(current_user_id() or "").strip()
    if not owner:
        raise HTTPException(status_code=401, detail="Verified authentication required")
    kraev_adgang(body.session_id)
    result = turn_timeline.merge_client_report(owner, str(current_workspace_name() or "").strip(), body.model_dump())
    if result == "ok":
        return Response(status_code=204)
    if result == "invalid":
        raise HTTPException(status_code=400, detail="invalid timeline report")
    raise HTTPException(status_code=404, detail="timeline not found")
