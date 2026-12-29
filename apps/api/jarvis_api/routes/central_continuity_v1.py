"""Central 'continuity-v1' route — kontinuitet mellem samtaler (owner-view, read-only, self-safe).

Viser seneste gode opdatering pr. kilde, dækningshuller, løfter, revision, udeladte sektioner, om lokalt svar er
muligt og hvad der brugte tiden. Intet privat indhold og ingen skrivning."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter

router = APIRouter(prefix="/central", tags=["central-continuity-v1"])


def _require_owner() -> None:
    from apps.api.jarvis_api.routes.central_auth import require_central_owner
    require_central_owner()


@router.get("/continuity-v1")
def get_continuity_v1() -> dict:
    """Continuity-v1 surface. Owner-only."""
    _require_owner()
    from core.services.continuity_surface import build_continuity_surface
    surf = build_continuity_surface()
    surf["ts"] = datetime.now(timezone.utc).isoformat()
    return surf
