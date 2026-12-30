"""Heap-profil for runtime-processen: hvad der faktisk ligger i hukommelsen.

To veje, hver sin pris:

- ``/mc/heap/snapshot`` — tracemalloc. Kraever PYTHONTRACEMALLOC ved
  processtart (drop-in ``tracemalloc.conf``, 25 frames). Ruten taender det
  IKKE selv: et snapshot der starter midt i drift daekker kun tiden efter
  aktiveringen og ville vise naesten ingenting — og det ville se ud som om
  der intet er. Maalt 30/12-2026: 25 frames paa ~3,4 GiB anon gjorde
  opstarten 35x langsommere (8 s -> 4 min 37 s) og snapshotet ramte
  7 GiB-loftet saa systemd draebte processen. Brug den kun med et bevidst
  lille traceback-loft.

- ``/mc/heap/gc`` — attribuér trackede objekter via ``gc.get_objects()`` og
  ``sys.getsizeof``. Ingen processtart-omkostning, intet tracemalloc, og et
  tidsbudget saa kaldet ikke holder GIL'en i minutter. Størrelserne er
  SHALLOW: en dicts egen størrelse, ikke dens indhold (indholdet er separate
  objekter og taelles under deres egen type).

Owner-only: begge afsloerer processens interne allokeringer.
"""
from __future__ import annotations

import asyncio
import gc
import heapq
import sys
import time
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


def _gc_snapshot(limit: int = 25, budget_s: float = 10.0) -> dict[str, Any]:
    """Gruppér trackede objekter efter type — letvaegts, uden tracemalloc.

    ``sys.getsizeof`` giver objektets EGEN størrelse. For bytes/str/bytearray
    er det hele indholdet; for dict/list er det kun header'en, mens indholdet
    taelles under de typer det bestaar af. Tidsbudgettet afbryder midt i
    listen og saetter ``truncated`` — et afbrudt scan maa ikke ligne et
    komplet billede.
    """
    started = time.monotonic()
    gc.collect()
    objs = gc.get_objects()
    tracked = len(objs)
    by_type: dict[str, list[int]] = {}
    largest: list[tuple[int, str]] = []
    scanned = 0
    unsized = 0
    truncated = False

    for obj in objs:
        if (scanned & 0xFFFF) == 0 and time.monotonic() - started > budget_s:
            truncated = True
            break
        scanned += 1
        cls = type(obj)
        key = f"{cls.__module__}.{cls.__qualname__}"
        try:
            size = sys.getsizeof(obj)
        except Exception:
            # getsizeof kan fejle paa objekter med brugerdefineret __sizeof__;
            # de taelles som unsized i stedet for at forsvinde fra totalen.
            size = -1
        if size < 0:
            unsized += 1
            continue
        slot = by_type.get(key)
        if slot is None:
            by_type[key] = [1, size]
        else:
            slot[0] += 1
            slot[1] += size
        if limit > 0:
            if len(largest) < limit:
                heapq.heappush(largest, (size, key))
            elif size > largest[0][0]:
                heapq.heapreplace(largest, (size, key))

    return {
        "active": True,
        "method": "gc.get_objects + sys.getsizeof (shallow)",
        "tracked": tracked,
        "scanned": scanned,
        "truncated": truncated,
        "unsized": unsized,
        "elapsed_ms": round((time.monotonic() - started) * 1000, 1),
        "total_mb": round(sum(v[1] for v in by_type.values()) / _MB, 1),
        "by_type": [
            {"type": k, "count": v[0], "mb": round(v[1] / _MB, 2)}
            for k, v in sorted(by_type.items(), key=lambda kv: kv[1][1], reverse=True)[:limit]
        ],
        "largest": [
            {"type": k, "mb": round(s / _MB, 2)} for s, k in sorted(largest, reverse=True)
        ],
    }


@router.get("/snapshot")
async def heap_snapshot(limit: int = Query(default=25, ge=1, le=200)) -> dict[str, Any]:
    return await asyncio.to_thread(_snapshot, limit)


@router.get("/gc")
async def heap_gc(
    limit: int = Query(default=25, ge=1, le=200),
    budget_s: float = Query(default=10.0, ge=1.0, le=60.0),
) -> dict[str, Any]:
    return await asyncio.to_thread(_gc_snapshot, limit, budget_s)
