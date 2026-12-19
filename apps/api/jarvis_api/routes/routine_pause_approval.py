"""Narrow HTTP boundary for server-issued Routine pause approvals.

There is intentionally no client-created approval endpoint. The pilot remains
OFF until an authoritative producer and rendered approval surface are wired.
"""
from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, StrictBool, StrictInt
from apps.api.jarvis_api.routes.flade_validation import PrivateRevisionRoute


class PrivatePauseRoute(PrivateRevisionRoute):
    max_request_bytes = 1024
    oversized_detail = 'Godkendelsen er for stor.'
    invalid_detail = 'Ugyldig godkendelse.'


router = APIRouter(prefix='/chat/routine-pause-approvals', tags=['chat'], route_class=PrivatePauseRoute)


class Decision(BaseModel):
    approved: StrictBool
    revision: StrictInt

    model_config = ConfigDict(extra='forbid')


def _require_projection():
    from core.services.tool_client_projection import _enabled
    if not _enabled():
        raise HTTPException(status_code=404, detail='Godkendelsen er ikke tilgængelig.')


@router.get('/{approval_id}')
def read_approval(approval_id: str, response: Response):
    _require_projection()
    try:
        from core.services.routine_pause_transaction import read_surface
        result = read_surface(approval_id, require_source=True)
        response.headers['Cache-Control'] = 'no-store'
        return {key: result[key] for key in ('approval_id', 'revision', 'name', 'action', 'status', 'current_paused') if key in result}
    except Exception:
        raise HTTPException(status_code=404, detail='Godkendelsen er ikke tilgængelig.') from None


@router.post('/{approval_id}/decision')
def decide_approval(approval_id: str, decision: Decision, response: Response):
    _require_projection()
    from core.services.visible_runs_approvals import resolve_pending_approval
    result = resolve_pending_approval(approval_id, approved=decision.approved,
                                      surface_revision=decision.revision)
    if result.get('status') in {'conflict', 'stale'}:
        raise HTTPException(status_code=409, detail='Godkendelsen er ikke længere aktuel.')
    if result.get('status') not in {'delivered', 'denied', 'expired'}:
        raise HTTPException(status_code=404, detail='Godkendelsen er ikke tilgængelig.')
    response.headers['Cache-Control'] = 'no-store'
    return result
