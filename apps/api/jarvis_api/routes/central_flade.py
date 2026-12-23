"""Central 'flade-projektion' route — read-only operatørprojektion af flade-telemetri (række 76/81).

Eksponerer præcis samme read-only projektion som den headless CLI (`scripts/flade_projektion.py`)
over HTTP for verificeret owner via `require_central_owner_strict` (fail-closed: medlemmer og
uautentificerede kald afvises med 403).
"""
from __future__ import annotations

from fastapi import APIRouter, Query

from core.services.flade_projektion import projektion

router = APIRouter(prefix="/central", tags=["central-flade"])


def _require_owner_strict() -> None:
    from apps.api.jarvis_api.routes.central_auth import require_central_owner_strict
    require_central_owner_strict()


@router.get("/flade-projektion")
def get_flade_projektion(dage: int = Query(default=7, ge=1, le=90)) -> dict:
    """Read-only operatørprojektion af flade-tællere, dækning, adoption og ack-status. Kun owner."""
    _require_owner_strict()
    return projektion(dage)


@router.get("/baseline")
def get_central_baseline(dage: int = Query(default=1, ge=1, le=90)) -> dict:
    """P0.5: read-only Centralen-baseline — målepunkterne før awareness ændres. Kun owner."""
    _require_owner_strict()
    from core.services.central_baseline import baseline

    return baseline(dage)
