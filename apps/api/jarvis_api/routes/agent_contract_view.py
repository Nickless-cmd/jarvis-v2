"""Desks laese- og styrings-API til agentkontrakten (agent-contract-v1 G, spec 10).

Ruten er KUN en adapter. Al logik ligger i ``core.services.agent_contract_projection``, saa AgentInspector,
Baggrundsjob-panelet og notifikationsfeedet laeser den samme DB-projektion.

EJEREN er den autentificerede bruger (``current_user_id``) - aldrig et felt i anmodningen. Ingen af
request-modellerne har et ejer- eller sessionsfelt. En andens agent/artefakt er 404, identisk med "findes
ikke". Handlinger genbruger de eksisterende service-funktioner; kvitteringen er ``accepted``, ikke
``delivered``/``stopped``.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/agents/contract", tags=["agent-contract-view"])

_HTTP = {"POLICY_DENIED": 403, "INVALID_SCOPE": 404, "EXPIRED": 410, "INVALID_TRANSITION": 409,
         "IDEMPOTENCY_CONFLICT": 409, "CAPACITY": 429, "MODEL_UNAVAILABLE": 503, "CLIENT_OFFLINE": 503}


class MessageBody(BaseModel):
    content: str


class FollowupBody(BaseModel):
    goal: str
    idempotency_key: str = ""


class StopBody(BaseModel):
    note: str = ""


class DispatchBody(BaseModel):
    session_id: str
    goal: str
    description: str = ""
    role: str = "researcher"
    expected_result: str = ""
    tool_policy: str = ""
    target: str = "runtime-container"
    workspace: str = ""
    writes: bool = False
    budget_tokens: int = 0
    max_turns: int = 0
    model: str = ""
    model_required: bool = False
    idempotency_key: str = ""


def _bruger() -> str:
    from core.identity.workspace_context import current_user_id
    uid = (current_user_id() or "").strip()
    if not uid:
        raise HTTPException(status_code=401, detail="Ikke logget ind")
    return uid


def _ok(out: dict[str, Any]) -> dict[str, Any]:
    if out.get("status") == "error":
        raise HTTPException(status_code=_HTTP.get(str(out.get("code")), 400), detail=out.get("error") or "fejl")
    return out


def dispatch_for_authenticated_session(body: DispatchBody) -> dict[str, Any]:
    """One API admission path. The requested session must already belong to the caller."""
    uid = _bruger()
    from core.services.chat_sessions import get_session_owner
    if not body.session_id.strip() or get_session_owner(body.session_id) != uid:
        raise HTTPException(status_code=404, detail="Sessionen findes ikke")
    from core.services import agent_contract_service as svc
    return _ok(svc.dispatch_agent(
        owner_user_id=uid, origin_session_id=body.session_id, goal=body.goal,
        description=body.description, role=body.role, expected_result=body.expected_result,
        tool_policy=body.tool_policy, target=body.target, workspace=body.workspace,
        writes=body.writes, budget_tokens=body.budget_tokens, max_turns=body.max_turns,
        model=body.model, model_required=body.model_required,
        idempotency_key=body.idempotency_key))


@router.post("/dispatch")
async def dispatch(body: DispatchBody) -> dict[str, Any]:
    return await asyncio.to_thread(dispatch_for_authenticated_session, body)


# Only share work while a read is running. Each event loop owns its tasks.
_overview_reads: dict[tuple[asyncio.AbstractEventLoop, str, str, str], asyncio.Task] = {}


@router.get("/overview")
async def overview(scope: str = "panel", session: str = "") -> dict:
    """Liste + taellere (aktive og opmaerksomhed er adskilte tal). ``scope=all`` giver hele agenttraeet."""
    from core.services import agent_contract_projection as proj
    uid = _bruger()
    scope = "all" if scope == "all" else "panel"
    loop = asyncio.get_running_loop()
    key = (loop, uid, scope, session)
    task = _overview_reads.get(key)
    if task is None or task.done():
        task = loop.create_task(asyncio.to_thread(proj.overview, uid, scope=scope, session_id=session))
        _overview_reads[key] = task

        def finished(done):
            if _overview_reads.get(key) is done:
                del _overview_reads[key]
            if not done.cancelled():
                done.exception()  # All clients may have disconnected.

        task.add_done_callback(finished)
    return _ok(await asyncio.shield(task))


@router.get("/agents/{agent_id}")
async def agent(agent_id: str) -> dict:
    from core.services import agent_contract_projection as proj
    uid = _bruger()
    out = await asyncio.to_thread(proj.agent_detail, uid, agent_id)
    if out is None:
        raise HTTPException(status_code=404, detail="Agenten findes ikke")
    return out


@router.get("/agents/{agent_id}/artifacts/{run_id}/{name}")
async def artifact(agent_id: str, run_id: str, name: str, offset: int = 0, limit: int = 20000,
                   session: str = "") -> dict:
    from core.services import agent_contract_projection as proj
    uid = _bruger()
    out = await asyncio.to_thread(proj.read_artifact, uid, agent_id, run_id, name, offset=offset,
                                  limit=max(1, min(int(limit), 200000)), session_id=session)
    if out.get("status") == "NOT_FOUND":
        raise HTTPException(status_code=404, detail="Artefakten findes ikke")
    return out


@router.post("/agents/{agent_id}/message")
async def message(agent_id: str, body: MessageBody) -> dict:
    from core.services import agent_contract_projection as proj
    return _ok(await asyncio.to_thread(proj.send_message, _bruger(), agent_id, body.content))


@router.post("/agents/{agent_id}/followup")
async def followup(agent_id: str, body: FollowupBody) -> dict:
    from core.services import agent_contract_projection as proj
    return _ok(await asyncio.to_thread(proj.followup, _bruger(), agent_id, body.goal,
                                       idempotency_key=body.idempotency_key))


@router.post("/agents/{agent_id}/stop")
async def stop(agent_id: str, body: StopBody | None = None) -> dict:
    from core.services import agent_contract_projection as proj
    return _ok(await asyncio.to_thread(proj.stop, _bruger(), agent_id, (body.note if body else "")))


@router.post("/agents/{agent_id}/close")
async def close(agent_id: str) -> dict:
    from core.services import agent_contract_projection as proj
    return _ok(await asyncio.to_thread(proj.close, _bruger(), agent_id))


@router.get("/feed")
async def feed() -> dict:
    """Kort til notifikationsfeedet (een reference pr. assignment + een pr. ventende approval)."""
    from core.services import agent_contract_projection as proj
    return _ok(await asyncio.to_thread(proj.feed, _bruger()))


@router.post("/feed/{ref_kind}/{ref_id}/read")
async def read(ref_kind: str, ref_id: str) -> dict:
    from core.services import agent_contract_projection as proj
    ok = await asyncio.to_thread(proj.mark_read, _bruger(), ref_kind, ref_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Referencen findes ikke")
    return {"status": "ok", "read": True}


@router.post("/assignments/{assignment_id}/acknowledge")
async def acknowledge(assignment_id: str) -> dict:
    from core.services import agent_contract_projection as proj
    return _ok(await asyncio.to_thread(proj.acknowledge, _bruger(), assignment_id))
