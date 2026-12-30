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
