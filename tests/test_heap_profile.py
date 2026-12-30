"""Tests for /mc/heap/snapshot — heap-attribution uden at taende tracemalloc selv."""
from __future__ import annotations

import types

import pytest
import tracemalloc
from fastapi import HTTPException

from apps.api.jarvis_api.routes import heap_profile as hp


def test_snapshot_uden_tracing_melder_inaktivt(monkeypatch):
    """Uden PYTHONTRACEMALLOC ved processtart maa ruten ikke lyve om et tomt billede."""
    monkeypatch.setattr(hp, "tracemalloc", types.SimpleNamespace(is_tracing=lambda: False))
    svar = hp._snapshot(5)
    assert svar["active"] is False
    assert svar["top"] == []
    assert "reason" in svar


def test_snapshot_med_tracing_giver_top_liste():
    if tracemalloc.is_tracing():
        pytest.skip("tracemalloc allerede aktiv i testprocessen")
    tracemalloc.start(5)
    try:
        blob = [bytearray(1024) for _ in range(200)]
        svar = hp._snapshot(10)
    finally:
        tracemalloc.stop()
    assert len(blob) == 200
    assert svar["active"] is True
    assert svar["frames"] == 5
    assert svar["total_traced_mb"] > 0
    assert 0 < len(svar["top"]) <= 10
    assert all({"file", "line", "size_mb", "count"} <= set(r) for r in svar["top"])


def test_kun_ejer_afviser_fremmed_rolle(monkeypatch):
    monkeypatch.setattr("core.identity.workspace_context.current_role", lambda: "member")
    with pytest.raises(HTTPException) as fejl:
        hp._kun_ejer()
    assert fejl.value.status_code == 403


def test_kun_ejer_tillader_owner(monkeypatch):
    monkeypatch.setattr("core.identity.workspace_context.current_role", lambda: "owner")
    hp._kun_ejer()  # ingen undtagelse


def test_gc_snapshot_grupperer_efter_type():
    """gc-attributionen skal give baade type-fordeling og stoerste enkeltobjekter."""
    hold = [bytearray(2048) for _ in range(500)]
    svar = hp._gc_snapshot(limit=10, budget_s=10.0)
    assert len(hold) == 500
    assert svar["active"] is True
    assert svar["scanned"] > 0
    assert svar["tracked"] >= svar["scanned"]
    assert svar["total_mb"] > 0
    assert 0 < len(svar["by_type"]) <= 10
    assert all({"type", "count", "mb"} <= set(r) for r in svar["by_type"])
    assert len(svar["largest"]) <= 10
    assert all({"type", "mb"} <= set(r) for r in svar["largest"])


def test_gc_snapshot_budget_afbryder_og_melder_trunkeret():
    """Et afbrudt scan maa ikke ligne et komplet billede."""
    svar = hp._gc_snapshot(limit=5, budget_s=-1.0)
    assert svar["truncated"] is True
    assert svar["scanned"] == 0
    assert svar["by_type"] == []


def test_bytes_snapshot_taeller_bytes_og_str():
    """Bytes og str er ikke gc-trackede — de skal findes via referenter."""
    hold = ["x" * 5000, b"y" * 7000]
    svar = hp._bytes_snapshot(limit=10, budget_s=10.0)
    assert len(hold) == 2
    assert svar["active"] is True
    assert svar["total_mb"] > 0
    typer = {r["type"] for r in svar["by_type"]}
    assert "str" in typer or "bytes" in typer
    assert all({"type", "count", "mb"} <= set(r) for r in svar["by_type"])


def test_bytes_snapshot_native_blok_har_tal():
    """Native-blokken skal baere numpy og cgroup-anon — og ikke skjule resten."""
    svar = hp._bytes_snapshot(limit=5, budget_s=10.0)
    assert "native" in svar
    assert "numpy_mb" in svar["native"]
    assert "unexplained_mb" in svar["native"]
    assert "proc" in svar["native"]


def test_bytes_snapshot_budget_afbryder_og_melder_trunkeret():
    """Et afbrudt scan maa ikke ligne et komplet billede."""
    svar = hp._bytes_snapshot(limit=5, budget_s=-1.0)
    assert svar["truncated"] is True
    assert svar["scanned"] == 0
    assert svar["by_type"] == []


def test_egen_cgroup_sti_laeser_proc_self_cgroup(monkeypatch):
    """Cgroup-stien skal komme fra processens egen cgroup, ikke container-roden."""
    import io

    monkeypatch.setattr(
        "builtins.open",
        lambda path, *a, **k: io.StringIO("0::/system.slice/jarvis-runtime.service\n")
        if path == "/proc/self/cgroup"
        else (_ for _ in ()).throw(OSError("no file")),
    )
    assert hp._egen_cgroup_sti() == "/system.slice/jarvis-runtime.service"


def test_egen_cgroup_sti_uden_proc_giver_none(monkeypatch):
    """Uden /proc/self/cgroup falder opslaget tilbage til None — ikke et gæt."""
    monkeypatch.setattr("builtins.open", lambda *a, **k: (_ for _ in ()).throw(OSError("no")))
    assert hp._egen_cgroup_sti() is None


_MALLOC_INFO_XML = (
    '<malloc version="1">'
    '<heap nr="0">'
    '<total type="rest" count="2" size="2048"/>'
    '<system type="current" size="4096"/>'
    "</heap>"
    '<heap nr="1">'
    '<total type="fast" count="1" size="512"/>'
    '<total type="rest" count="1" size="1536"/>'
    '<system type="current" size="8192"/>'
    "</heap>"
    '<total type="rest" count="3" size="3584"/>'
    '<total type="mmap" count="1" size="65536"/>'
    '<system type="current" size="12288"/>'
    "</malloc>"
)


def test_parse_malloc_info_skiller_ibrug_fra_free():
    """total rest/fast er free space — i-brug er system minus dem."""
    svar = hp._parse_malloc_info(_MALLOC_INFO_XML)
    assert svar["arena_count"] == 2
    arena0, arena1 = svar["arenas"]
    assert arena0["nr"] == "0"
    assert arena0["system_bytes"] == 4096
    assert arena0["free_bytes"] == 2048
    assert arena0["in_use_bytes"] == 2048
    assert arena0["free_pct"] == 50.0
    # fastbins er ogsaa free: 512 + 1536
    assert arena1["free_bytes"] == 2048
    assert arena1["in_use_bytes"] == 8192 - 2048
    assert svar["totals"]["free_pct"] == round(3584 / 12288 * 100, 1)
    assert svar["totals"]["mmap_mb"] == round(65536 / (1024 * 1024), 1)


def test_mallinfo2_og_totals_siger_det_samme():
    """De to halvdele af svaret maa ikke vaere spejlvendte.

    Maalt 30/12-2026: mallinfo2 sagde 488 MB i brug og XML-totalen 503 MB —
    praecis omvendt. XML'ens total rest/fast er free space, saa i-brug er
    system minus dem. Vagten holder de to blokke op mod hinanden.
    """
    svar = hp._malloc_snapshot()
    if not svar.get("active"):
        pytest.skip("glibc malloc_info findes ikke")
    mi = svar.get("mallinfo2") or {}
    if not mi:
        pytest.skip("mallinfo2 ikke tilgaengelig")
    tot = svar["totals"]
    slak = max(2.0, tot["system_mb"] * 0.05)
    assert abs(mi["in_use_mb"] - tot["in_use_mb"]) <= slak
    assert abs(mi["free_mb"] - tot["free_mb"]) <= slak


def test_malloc_snapshot_uden_glibc_melder_inaktivt(monkeypatch):
    """Uden malloc_info maa ruten ikke ligne en gyldig maaling."""
    monkeypatch.setattr(hp, "_libc", lambda: None)
    svar = hp._malloc_snapshot()
    assert svar["active"] is False
    assert svar["arenas"] == []
    assert "reason" in svar


def test_malloc_snapshot_live_giver_arena_tal():
    """Det levende kald skal give mindst én arena og et samlet facit."""
    svar = hp._malloc_snapshot()
    assert svar["active"] is True
    assert svar["arena_count"] >= 1
    assert svar["totals"]["system_mb"] >= 0
    assert "in_use_mb" in svar["totals"]
    assert "free_mb" in svar["totals"]
    assert all(
        {"nr", "system_bytes", "in_use_bytes", "free_bytes"} <= set(a) for a in svar["arenas"]
    )

