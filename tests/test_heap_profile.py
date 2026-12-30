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
