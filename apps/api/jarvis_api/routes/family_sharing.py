"""Fase 2 familie over API. Kun chat_document er aktiveret.

Ejer og version kommer fra kilden: dokumentet -> session ->
chat_sessions.owner_user_id, og dokumentets egen version. Klienten oplyser
kun dokument-id og modtager-id/er; roller slaas op server-side.
"""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/family/sharing", tags=["family-sharing"])


class Recipient(BaseModel):
    user_id: str
    expires_days: int | None = None


class CreateShare(BaseModel):
    item_id: str  # chat_document id; item_kind er fast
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


def _document_source(document_id: str, uid: str) -> tuple[str, int]:
    """(owner, version) fra kilden. 404 hvis ikke kalderens dokument."""
    from core.services import artifact_document
    from core.services.chat_sessions import get_session_owner
    doc = artifact_document.get_document(document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Dokumentet findes ikke")
    owner = str(get_session_owner(str(doc.get("session_id") or "")) or "")
    if not owner or owner != uid:
        raise HTTPException(status_code=404, detail="Dokumentet findes ikke")
    return owner, int(doc.get("version") or 1)


@router.post("")
async def create_share_route(body: CreateShare) -> dict:
    from core.services.family_sharing import create_share
    uid = _uid()
    owner, version = _document_source(body.item_id, uid)
    try:
        rec = await asyncio.to_thread(
            create_share, owner_user_id=owner, item_kind="chat_document",
            item_id=body.item_id, object_version=version,
            recipients=[r.model_dump(exclude_none=True) for r in body.recipients],
            visibility=body.visibility, expires_days=body.expires_days,
            eternal=body.eternal)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    return {"status": "ok", "share": rec}


@router.get("/who-can-see")
async def who_can_see_route(item_id: str) -> dict:
    from core.services.family_sharing import who_can_see
    uid = _uid()
    owner, version = _document_source(item_id, uid)
    return await asyncio.to_thread(
        who_can_see, item_kind="chat_document", item_id=item_id,
        owner_user_id=owner, object_version=version)


@router.get("/access-log")
async def access_log_route(item_id: str | None = None) -> dict:
    from core.services.family_sharing import list_access_log
    entries = await asyncio.to_thread(
        list_access_log, owner_user_id=_uid(),
        item_kind="chat_document", item_id=item_id)
    return {"entries": entries}


@router.post("/revoke")
async def revoke_route(item_id: str) -> dict:
    from core.services.family_sharing import revoke_share
    uid = _uid()
    owner, _version = _document_source(item_id, uid)
    try:
        return await asyncio.to_thread(
            revoke_share, owner_user_id=owner,
            item_kind="chat_document", item_id=item_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None
