"""Heap-profil for runtime-processen: hvad der faktisk ligger i hukommelsen.

Fire veje, hver sin pris:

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

- ``/mc/heap/malloc`` — glibc's egne tal via ``mallinfo2`` og ``malloc_info``
  gennem ctypes. Hverken gc eller smaps kan se om arenaerne er spild eller
  reel data; denne rute svarer paa hvor meget der er hentet fra OS'et, hvor
  meget der er i brug, og hvor meget der ligger som free space pr. arena.

Owner-only: alle fire afsloerer processens interne allokeringer.
"""
from __future__ import annotations

import asyncio
import ctypes
import ctypes.util
import gc
import heapq
import sys
import time
import tracemalloc
import xml.etree.ElementTree as ET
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


class _Mallinfo2(ctypes.Structure):
    """glibc's ``struct mallinfo2`` — ti size_t-felter i samme raekkefoelge som i C."""

    _fields_ = [
        ("arena", ctypes.c_size_t),
        ("ordblks", ctypes.c_size_t),
        ("smblks", ctypes.c_size_t),
        ("hblks", ctypes.c_size_t),
        ("hblkhd", ctypes.c_size_t),
        ("usmblks", ctypes.c_size_t),
        ("fsmblks", ctypes.c_size_t),
        ("uordblks", ctypes.c_size_t),
        ("fordblks", ctypes.c_size_t),
        ("keepcost", ctypes.c_size_t),
    ]


def _libc() -> Any | None:
    """glibc med ``malloc_info`` — None hvis biblioteket ikke findes her."""
    try:
        libc = ctypes.CDLL(ctypes.util.find_library("c") or "libc.so.6", use_errno=True)
    except OSError:
        # Ikke-glibc platform: ruten melder inaktivt i stedet for at gætte.
        return None
    if not hasattr(libc, "malloc_info"):
        return None
    return libc


def _malloc_info_xml(libc: Any) -> str | None:
    """Hent glibc's malloc_info-XML gennem en memstream — intet filsystem.

    ``malloc_info`` skriver til en ``FILE*``. ``open_memstream`` giver en
    saadan der samler alt i hukommelsen, saa kaldet ikke roerer disken.
    """
    buf = ctypes.c_char_p()
    storrelse = ctypes.c_size_t(0)
    libc.open_memstream.restype = ctypes.c_void_p
    libc.open_memstream.argtypes = [
        ctypes.POINTER(ctypes.c_char_p),
        ctypes.POINTER(ctypes.c_size_t),
    ]
    libc.malloc_info.restype = ctypes.c_int
    libc.malloc_info.argtypes = [ctypes.c_int, ctypes.c_void_p]
    libc.fflush.argtypes = [ctypes.c_void_p]
    libc.fclose.argtypes = [ctypes.c_void_p]
    libc.free.argtypes = [ctypes.c_void_p]

    fp = libc.open_memstream(ctypes.byref(buf), ctypes.byref(storrelse))
    if not fp:
        return None
    try:
        rc = libc.malloc_info(0, fp)
        libc.fflush(fp)
    finally:
        libc.fclose(fp)
    try:
        if rc != 0 or not buf:
            return None
        return ctypes.string_at(buf, storrelse.value).decode("utf-8", "replace")
    finally:
        libc.free(buf)


def _parse_malloc_info(raw: str) -> dict[str, Any]:
    """Parse glibc's malloc_info-XML til i-brug vs. free pr. arena.

    ``system current`` er hvad arenaen har hentet fra OS'et. ``total rest``
    og ``total fast`` er FREE space i binnede bidder — maalt 30/12-2026 i en
    frisk proces: 196 MB allokering loeftede ``mallinfo2.uordblks`` med 196 MB
    og lod ``total rest`` staa stille paa 0,1 MB. I-brug er derfor ``system``
    minus de to. ``total mmap`` er de store blokke der gaar uden om arenaerne.
    """
    rod = ET.fromstring(raw)
    arener: list[dict[str, Any]] = []
    for heap in rod.findall("heap"):
        system = 0
        for node in heap.findall("system"):
            if node.get("type") == "current":
                system = int(node.get("size", "0") or 0)
        free_binnet = 0
        for node in heap.findall("total"):
            if node.get("type") in {"rest", "fast"}:
                free_binnet += int(node.get("size", "0") or 0)
        arener.append(
            {
                "nr": heap.get("nr"),
                "system_bytes": system,
                "in_use_bytes": max(0, system - free_binnet),
                "free_bytes": free_binnet,
                "free_pct": round(free_binnet / system * 100, 1) if system else None,
            }
        )

    total_system = 0
    for node in rod.findall("system"):
        if node.get("type") == "current":
            total_system = int(node.get("size", "0") or 0)
    total_free = 0
    total_mmap = 0
    for node in rod.findall("total"):
        typ = node.get("type")
        if typ == "mmap":
            total_mmap = int(node.get("size", "0") or 0)
        elif typ in {"rest", "fast"}:
            total_free += int(node.get("size", "0") or 0)
    total_i_brug = max(0, total_system - total_free)
    return {
        "arena_count": len(arener),
        "arenas": arener,
        "totals": {
            "system_mb": round(total_system / _MB, 1),
            "in_use_mb": round(total_i_brug / _MB, 1),
            "free_mb": round(total_free / _MB, 1),
            "free_pct": round(total_free / total_system * 100, 1) if total_system else None,
            "mmap_mb": round(total_mmap / _MB, 1),
        },
    }


def _malloc_snapshot() -> dict[str, Any]:
    """glibc's egne tal: hvor meget af arenaerne er i brug, og hvor meget er spild.

    Hverken gc, bytes-scanningen eller smaps kan se forskel paa spild og reel
    data i arenaerne. ``malloc_info`` giver svaret pr. arena — saa de 498 MB
    ``[heap]`` kan siges at vaere enten free space der kan frigives eller
    data der faktisk bruges.
    """
    libc = _libc()
    if libc is None:
        return {
            "active": False,
            "reason": "glibc malloc_info findes ikke i dette miljoe",
            "arenas": [],
        }
    ud: dict[str, Any] = {"active": True, "method": "glibc mallinfo2 + malloc_info (ctypes)"}
    try:
        libc.mallinfo2.restype = _Mallinfo2
        libc.mallinfo2.argtypes = []
        mi = libc.mallinfo2()
        ud["mallinfo2"] = {
            "arena_mb": round(mi.arena / _MB, 1),
            "in_use_mb": round(mi.uordblks / _MB, 1),
            "free_mb": round(mi.fordblks / _MB, 1),
            "mmap_mb": round(mi.hblkhd / _MB, 1),
            "keepcost_mb": round(mi.keepcost / _MB, 1),
        }
    except Exception:
        # mallinfo2 er valgfri; malloc_info nedenfor giver samme billede pr. arena.
        ud["mallinfo2"] = None
    xml = _malloc_info_xml(libc)
    if xml is None:
        ud["error"] = "malloc_info returnerede ingen XML"
        return ud
    ud.update(_parse_malloc_info(xml))
    return ud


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


@router.get("/malloc")
async def heap_malloc() -> dict[str, Any]:
    return await asyncio.to_thread(_malloc_snapshot)
