"""Guardfejl må ikke lade interaktive flader (control/form/scene) slippe uvalideret ud."""
import pytest

from core.tools import surface_tools as st

INDHOLD = {
    "control": {"fields": [{"kind": "slider", "label": "x", "bind": "x", "min": 0, "max": 1}]},
    "form": {"fields": [{"kind": "text", "label": "n", "bind": "n"}]},
    "scene": {"fields": []},
    "html": {"html": "<p>x</p>"},
    "callout": {"text": "hej"},
}


@pytest.fixture
def guard_fejler(monkeypatch):
    import core.services.jarvis_ui_guard as g

    def _boom(_blok, **_kwargs):
        raise RuntimeError("guard nede")

    monkeypatch.setattr(g, "_normalisér_indre", _boom)


@pytest.mark.parametrize("flade", ["control", "form", "scene", "html"])
def test_interaktive_flader_afvises_naar_guard_fejler(guard_fejler, flade):
    blok, fejl = st._byg_flade_blok(flade, INDHOLD[flade])
    assert blok is None
    assert "kunne ikke valideres" in fejl


def test_ren_data_flade_afvises_ogsaa_naar_guard_fejler(guard_fejler):
    blok, fejl = st._byg_flade_blok("callout", INDHOLD["callout"])
    assert blok is None and "kunne ikke valideres" in fejl
