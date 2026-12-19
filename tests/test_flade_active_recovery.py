"""Active render notices stay bounded and never become failure claims."""
from types import SimpleNamespace

from core.services import flade_active_recovery


def test_no_notice_without_render_surfaces(monkeypatch):
    monkeypatch.setattr("core.services.flade_render_ack_state.enabled", lambda: True)
    turn = SimpleNamespace(render_surface_ids=None)
    assert flade_active_recovery.active_render_notice(SimpleNamespace(), turn) == ""


def test_no_notice_when_pilot_is_off(monkeypatch):
    monkeypatch.setattr("core.services.flade_render_ack_state.enabled", lambda: False)
    turn = SimpleNamespace(render_surface_ids={"s1"})
    assert flade_active_recovery.active_render_notice(SimpleNamespace(), turn) == ""


def test_note_released_surfaces_ignores_missing_surfaces():
    flade_active_recovery.note_released_surfaces("run-1", SimpleNamespace(), "text", None)


def test_note_released_surfaces_requires_id_set_and_fallbacks():
    turn = SimpleNamespace(render_surface_ids=None, render_surface_fallbacks=None)
    surface = SimpleNamespace(surface_id="s1", start=0, end=4)
    flade_active_recovery.note_released_surfaces("run-1", turn, "text", [surface])


def test_note_released_surfaces_records_semantic_fallback(monkeypatch):
    ids = set()
    fallbacks = {}
    turn = SimpleNamespace(render_surface_ids=ids, render_surface_fallbacks=fallbacks)
    surface = SimpleNamespace(surface_id="s1", start=0, end=4)
    monkeypatch.setattr("core.services.flade_semantic_fallback.semantic_fallback", lambda src: {"kind": "text"})
    monkeypatch.setattr("core.services.flade_surface_provenance.provenance", SimpleNamespace(remember=lambda *a: None))
    flade_active_recovery.note_released_surfaces("run-1", turn, "abcd", [surface])
    assert "s1" in ids
    assert fallbacks["s1"] == {"kind": "text"}
