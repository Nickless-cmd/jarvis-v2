"""Heap-profil for runtime-processen: hvad der faktisk ligger i hukommelsen.

Tracemalloc aktiveres ved processtart via PYTHONTRACEMALLOC i unit'ens
drop-in (tracemalloc.conf, 25 frames). Ruten taender det IKKE selv: et
snapshot der starter midt i drift daekker kun tiden efter aktiveringen og
ville vise naesten ingenting — og det ville se ud som om der intet er.

Owner-only: et snapshot afsloerer processens interne allokeringer.
"""
from __future__ import annotations

import asyncio
import gc
import tracemalloc
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query


def _kun_ejer() -> None:
    from core.identity.workspace_context import current_role

    if current_role() not in {"", "owner"}:
        raise HTTPException(status_code=403, detail="heap profile is owner only")


router = APIRouter(prefix="/mc/heap", tags=["mc-heap"], dependencies=[Depends(_kun_ejer)])

_MB = 1024 * 1024


def _snapshot(limit: int) -> dict[str, Any]:
    if not tracemalloc.is_tracing():
        return {
            "active": False,
            "reason": "PYTHONTRACEMALLOC er ikke sat ved processtart",
            "top": [],
        }
    current, peak = tracemalloc.get_traced_memory()
    frames = tracemalloc.get_traceback_limit()
    # gc foerst: ellers taeller snapshotet ogsaa blokke der kun venter paa at
    # blive frigivet af en cyklus-rydning.
    gc.collect()
    snap = tracemalloc.take_snapshot()
    stats = snap.statistics("lineno")
    top = []
    for stat in stats[:limit]:
        frame = stat.traceback[0]
        top.append(
            {
                "file": frame.filename,
                "line": frame.lineno,
                "size_mb": round(stat.size / _MB, 2),
                "count": stat.count,
            }
        )
    return {
        "active": True,
        "frames": frames,
        "traced_current_mb": round(current / _MB, 1),
        "traced_peak_mb": round(peak / _MB, 1),
        "total_traced_mb": round(sum(s.size for s in stats) / _MB, 1),
        "top": top,
    }


@router.get("/snapshot")
async def heap_snapshot(limit: int = Query(default=25, ge=1, le=200)) -> dict[str, Any]:
    return await asyncio.to_thread(_snapshot, limit)
