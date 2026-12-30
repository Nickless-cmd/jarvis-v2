"""Heap-profil for runtime-processen: hvad der faktisk ligger i hukommelsen.

Tre veje, hver sin pris:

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
  objekter og taelles under deres egen type). Maalt 30/12-2026: 449.480
  trackede objekter = 68 MB — ca. 4 % af anon. Resten er usynlig for gc.

- ``/mc/heap/bytes`` — det gc ikke kan se. bytes/str/bytearray/memoryview er
  ikke gc-trackede, saa de findes ved at walke trackede objekters referenter
  (``gc.get_referents``) og deduplicere paa id. Native-buffere (numpy-arrayers
  raa data) er ikke Python-objekter og taelles via ``nbytes``. Resten af
  cgroup-anon rapporteres som ``unexplained_mb`` i stedet for at blive skjult.

Owner-only: alle tre afsloerer processens interne allokeringer.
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


def _egen_cgroup_sti() -> str | None:
    """Processens egen cgroup-sti fra /proc/self/cgroup (cgroup v2).

    Uden den læses /sys/fs/cgroup/memory.stat, som i en container er
    containerens rod-cgroup — ikke processens. Maalt 30/12-2026: ruten
    rapporterede 9,07 GiB anon for containeren mens service-cgroup'en stod
    paa 3,63 GiB, saa ``unexplained_mb`` blev 8,1 GiB i stedet for 2,4 GiB.
    """
    try:
        with open("/proc/self/cgroup", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("0::"):
                    return line.strip().split("::", 1)[1] or "/"
    except OSError:
        # /proc/self/cgroup findes ikke (fx ikke-Linux): falder tilbage til roden.
        pass
    return None


def _native_memory() -> dict[str, Any]:
    """Processens egne native-tal fra /proc og cgroup — uden at gætte."""
    out: dict[str, Any] = {}
    try:
        with open("/proc/self/status", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith(("VmRSS:", "RssAnon:", "VmSize:")):
                    key, val = line.split(":", 1)
                    out[key.strip().lower()] = val.strip()
    except OSError:
        # /proc findes ikke (fx ikke-Linux): maalingen fortsætter uden proc-tal.
        pass
    try:
        with open("/proc/self/smaps_rollup", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith(("Anonymous:", "Rss:", "Pss_Anon:")):
                    key, val = line.split(":", 1)
                    out["rollup_" + key.strip().lower()] = val.strip()
    except OSError:
        # smaps_rollup er valgfri; uden den bruges cgroup-tallet alene.
        pass
    sti = _egen_cgroup_sti()
    out["cgroup_path"] = sti or "/sys/fs/cgroup"
    cgroup_fil = f"/sys/fs/cgroup{sti}/memory.stat" if sti else "/sys/fs/cgroup/memory.stat"
    try:
        with open(cgroup_fil, encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("anon "):
                    out["cgroup_anon_bytes"] = int(line.split()[1])
                    break
    except (OSError, ValueError, IndexError):
        # cgroup v2 findes ikke i alle miljoer; saa mangler kun det ene tal.
        pass
    return out


def _bytes_snapshot(limit: int = 25, budget_s: float = 10.0) -> dict[str, Any]:
    """Størrelsen paa bytes/str-buffere der hænger paa trackede objekter.

    ``gc.get_objects`` ser kun containere — bytes og str er ikke gc-trackede,
    saa ``/mc/heap/gc`` kan ikke se deres indhold. Her walkes trackede
    objekters referenter og de untracked buffer-typer (bytes/str/bytearray/
    memoryview) tælles med, dedupliceret paa id, saa et objekt der refereres
    fra to steder kun tælles én gang.

    Native-buffere (numpy-arrayers raa data) er ikke Python-objekter og kan
    ikke maales med getsizeof; de summeres via ``nbytes``. Resten af cgroup-
    anon (anon minus gc-shallow, bytes og numpy) rapporteres som
    ``unexplained_mb`` i stedet for at blive skjult.
    """
    started = time.monotonic()
    gc.collect()
    objs = gc.get_objects()
    tracked = len(objs)
    seen: set[int] = set()
    by_type: dict[str, list[int]] = {}
    largest: list[tuple[int, str]] = []
    scanned = 0
    truncated = False
    gc_shallow = 0
    native_nbytes = 0
    native_arrays = 0
    np = None
    try:
        import numpy as np  # type: ignore[import-not-found]
    except Exception:
        # numpy er ikke et krav for maalingen; uden det springes array-scan over.
        np = None

    for obj in objs:
        if (scanned & 0x3FF) == 0 and time.monotonic() - started > budget_s:
            truncated = True
            break
        scanned += 1
        try:
            gc_shallow += sys.getsizeof(obj)
        except Exception:
            # getsizeof kan fejle paa brugerdefineret __sizeof__; springes over.
            pass
        if np is not None and isinstance(obj, np.ndarray):
            nb = int(getattr(obj, "nbytes", 0) or 0)
            if nb:
                native_nbytes += nb
                native_arrays += 1
        try:
            refs = gc.get_referents(obj)
        except Exception:
            # Nogle C-objekter naegter at oplyse referenter; de springes over
            # i stedet for at afbryde hele scanet.
            continue
        for ref in refs:
            cls = type(ref)
            if cls not in (bytes, bytearray, str, memoryview):
                continue
            rid = id(ref)
            if rid in seen:
                continue
            seen.add(rid)
            try:
                size = sys.getsizeof(ref)
            except Exception:
                # getsizeof kan fejle paa brugerdefineret __sizeof__.
                size = -1
            if size < 0:
                continue
            key = cls.__name__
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

    native = _native_memory()
    bytes_total = sum(v[1] for v in by_type.values())
    cgroup_anon = native.get("cgroup_anon_bytes")
    unexplained = None
    if isinstance(cgroup_anon, int):
        explained = gc_shallow + bytes_total + native_nbytes
        unexplained = round(max(0, cgroup_anon - explained) / _MB, 1)
    return {
        "active": True,
        "method": (
            "gc.get_referents -> bytes/str/bytearray/memoryview (dedupe by id) "
            "+ numpy nbytes"
        ),
        "tracked": tracked,
        "scanned": scanned,
        "truncated": truncated,
        "elapsed_ms": round((time.monotonic() - started) * 1000, 1),
        "total_mb": round(bytes_total / _MB, 2),
        "gc_shallow_mb": round(gc_shallow / _MB, 1),
        "by_type": [
            {"type": k, "count": v[0], "mb": round(v[1] / _MB, 2)}
            for k, v in sorted(by_type.items(), key=lambda kv: kv[1][1], reverse=True)[:limit]
        ],
        "largest": [
            {"type": k, "mb": round(s / _MB, 2)} for s, k in sorted(largest, reverse=True)
        ],
        "native": {
            "numpy_arrays": native_arrays,
            "numpy_mb": round(native_nbytes / _MB, 1),
            "unexplained_mb": unexplained,
            "proc": native,
        },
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


@router.get("/bytes")
async def heap_bytes(
    limit: int = Query(default=25, ge=1, le=200),
    budget_s: float = Query(default=10.0, ge=1.0, le=60.0),
) -> dict[str, Any]:
    return await asyncio.to_thread(_bytes_snapshot, limit, budget_s)
