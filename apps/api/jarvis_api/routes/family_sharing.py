"""Fase 2 familie: privat, delt og gaest over API.

Konto-scope udledes server-side fra sessionen (current_user_id), aldrig
stolet fra klienten: ejeren i enhver delings-post er den indloggede bruger.
Hvem-kan-se-hvad returneres til selve tingen i eksisterende design;
mobilfladen viser den, den opfinder den ikke.
"""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/family/sharing", tags=["family-sharing"])


class Recipient(BaseModel):
    user_id: str
    role: str


class CreateShare(BaseModel):
    item_kind: str
    item_id: str
    recipients: list[Recipient]
    visibility: str = "shared"
    expires_days: int | None = None
    eternal: bool = False


def _uid() -> str:
    from core.identity.workspace_context import current_user_id
    uid = str(current_user_id() or "").strip()
    if not uid:
        raise HTTPException(status_code=401, detail="user required")
    return uid


@router.post("")
async def create_share_route(body: CreateShare) -> dict:
    from core.services.family_sharing import create_share
    try:
        rec = await asyncio.to_thread(
            create_share, owner_user_id=_uid(), item_kind=body.item_kind,
            item_id=body.item_id,
            recipients=[r.model_dump() for r in body.recipients],
            visibility=body.visibility, expires_days=body.expires_days,
            eternal=body.eternal)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    return {"status": "ok", "share": rec}


@router.get("/who-can-see")
async def who_can_see_route(item_kind: str, item_id: str) -> dict:
    from core.services.family_sharing import who_can_see
    return await asyncio.to_thread(
        who_can_see, item_kind=item_kind, item_id=item_id, owner_user_id=_uid())


@router.get("/access-log")
async def access_log_route(item_kind: str | None = None,
                           item_id: str | None = None) -> dict:
    from core.services.family_sharing import list_access_log
    entries = await asyncio.to_thread(
        list_access_log, owner_user_id=_uid(),
        item_kind=item_kind, item_id=item_id)
    return {"entries": entries}


@router.post("/revoke")
async def revoke_route(item_kind: str, item_id: str) -> dict:
    from core.services.family_sharing import revoke_share
    try:
        return await asyncio.to_thread(
            revoke_share, owner_user_id=_uid(),
            item_kind=item_kind, item_id=item_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None
