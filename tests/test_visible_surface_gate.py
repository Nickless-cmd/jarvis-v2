"""Tests for adapteren der binder en synlig turs flade-gate til dens stream-payloads.

``bind_surface_gate`` returnerer tre funktioner: rundens feed, rundens afslutning
(feed + flush som ét stykke, så flushede markører også får identitet) og den
felt-udledning der følger flader og degenerationer med til streamen.
"""
from __future__ import annotations

from core.services.flade_stream_gate import GateResult, SurfaceOccurrence
from core.services.visible_surface_gate import bind_surface_gate


class _Gate:
    """Stub af FladeReleaseGate: feed og flush leverer forudbestemte resultater."""

    def __init__(self, feed: GateResult, flush: GateResult):
        self._feed = feed
        self._flush = flush

    def feed_structured(self, text: str) -> GateResult:
        return self._feed

    def flush_structured(self) -> GateResult:
        return self._flush


class _Turn:
    def __init__(self, blok_id: str = ""):
        self._blok_id = blok_id

    def tekst_blok_id(self) -> str:
        return self._blok_id


class _Run:
    run_id = "run-1"


def _occ(sid: str, start: int, end: int, revision: int = 1) -> SurfaceOccurrence:
    return SurfaceOccurrence(sid, revision, start, end)


def test_gate_feed_returnerer_tekst_surfaces_og_degradations():
    surface, degradation = _occ("s1", 0, 4), _occ("d1", 0, 2)
    gate = _Gate(GateResult("hej", (surface,), False, (degradation,)), GateResult(""))
    feed, _afslut, _fields = bind_surface_gate(_Run(), _Turn(), gate)

    text, surfaces, degradations = feed("hej")

    assert text == "hej"
    assert surfaces == (surface,)
    assert degradations == (degradation,)


def test_gate_afslut_forskubber_flush_offsets_med_feed_tekstens_laengde():
    feed_res = GateResult("fire", (_occ("s1", 0, 4),), False, ())
    flush_res = GateResult("mere", (_occ("s2", 0, 4),), False, (_occ("d2", 0, 2),))
    gate = _Gate(feed_res, flush_res)
    _feed, afslut, _fields = bind_surface_gate(_Run(), _Turn(), gate)

    text, surfaces, degradations = afslut("fire")

    assert text == "firemere"
    assert [(s.surface_id, s.start, s.end) for s in surfaces] == [("s1", 0, 4), ("s2", 4, 8)]
    assert [(d.surface_id, d.start, d.end) for d in degradations] == [("d2", 4, 6)]


def test_gate_afslut_uden_flush_bevarer_feed_spans_uaendret():
    surface = _occ("s1", 2, 5)
    gate = _Gate(GateResult("abcde", (surface,), False, ()), GateResult(""))
    _feed, afslut, _fields = bind_surface_gate(_Run(), _Turn(), gate)

    text, surfaces, _degradations = afslut("abcde")

    assert text == "abcde"
    assert surfaces == (surface,)


def test_surface_fields_baerer_blok_id_naar_turn_har_et():
    gate = _Gate(GateResult(""), GateResult(""))
    _feed, _afslut, fields_fn = bind_surface_gate(_Run(), _Turn("blok-7"), gate)

    assert fields_fn((), (), "") == {"blok_id": "blok-7"}


def test_surface_fields_uden_blok_id_og_uden_flader_giver_tomt():
    gate = _Gate(GateResult(""), GateResult(""))
    _feed, _afslut, fields_fn = bind_surface_gate(_Run(), _Turn(), gate)

    assert fields_fn((), (), "") == {}


def test_surface_fields_udleder_flade_release_og_noterer_spans(monkeypatch):
    from core.services import flade_active_recovery as recovery

    kaldt = {}
    monkeypatch.setattr(recovery, "note_released_surfaces",
                        lambda run_id, turn, text, surfaces: kaldt.update(
                            run_id=run_id, text=text, antal=len(surfaces)))
    gate = _Gate(GateResult(""), GateResult(""))
    _feed, _afslut, fields_fn = bind_surface_gate(_Run(), _Turn(), gate)
    surfaces = (_occ("s1", 0, 4, revision=2),)

    fields = fields_fn(surfaces, (), "abcd")

    assert fields["flade_release"] == [
        {"surface_id": "s1", "revision": 2, "start": 0, "end": 4}]
    assert kaldt == {"run_id": "run-1", "text": "abcd", "antal": 1}


def test_surface_fields_udleder_flade_degradation_kun_naar_release_huskes(monkeypatch):
    from core.services import flade_surface_release_binding as binding

    monkeypatch.setattr(binding, "remember_release", lambda run_id, text, degradations: True)
    gate = _Gate(GateResult(""), GateResult(""))
    _feed, _afslut, fields_fn = bind_surface_gate(_Run(), _Turn(), gate)

    fields = fields_fn((), (_occ("d1", 1, 3),), "abcd")

    assert fields["flade_degradation"] == [
        {"surface_id": "d1", "revision": 1, "start": 1, "end": 3}]


def test_surface_fields_udelader_flade_degradation_naar_release_ikke_huskes(monkeypatch):
    from core.services import flade_surface_release_binding as binding

    monkeypatch.setattr(binding, "remember_release", lambda run_id, text, degradations: False)
    gate = _Gate(GateResult(""), GateResult(""))
    _feed, _afslut, fields_fn = bind_surface_gate(_Run(), _Turn(), gate)

    assert fields_fn((), (_occ("d1", 1, 3),), "abcd") == {}
