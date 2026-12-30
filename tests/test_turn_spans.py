"""Ydre timing-spans for ét modelforsøg (Continuity-v1 §9.2).

Uret er et falsk ur, så spans kan afgøres eksakt. Kravet er at spans er disjunkte,
at det de ikke dækker står som residual, og at det der ikke kunne måles bliver
navngivet i stedet for at se ud som en måling.
"""
from __future__ import annotations

import pytest

from core.services import turn_spans


class Clock:
    def __init__(self):
        self.now = 100.0

    def monotonic(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(turn_spans, "time", c)
    return c


def test_spans_er_disjunkte_og_residual_gaar_op(clock):
    attempt, token = turn_spans.begin()
    clock.advance(0.250)                     # kø/admission
    with turn_spans.build_span():
        clock.advance(2.000)                 # build
    clock.advance(1.500)                     # til første event
    turn_spans.note_event(attempt, has_text=False)
    clock.advance(0.500)                     # tanke → første tekst
    turn_spans.note_event(attempt, has_text=True)
    clock.advance(3.000)                     # tekst → slut
    attempt.ended = clock.monotonic()
    report = turn_spans.spans_ms(attempt)
    turn_spans.release(token)
    assert report["spans_ms"] == {
        "queue_to_build": 250, "build": 2000, "build_to_first_event": 1500,
        "first_event_to_text": 500, "text_to_end": 3000,
    }
    assert report["total_ms"] == 7250 and report["residual_ms"] == 0
    assert report["missing"] == ["dispatch_split"]


def test_hul_mellem_builds_havner_i_residual_ikke_i_en_span(clock):
    attempt, token = turn_spans.begin()
    with turn_spans.build_span():
        clock.advance(1.0)
    clock.advance(4.0)                       # genforsøg uden for en build
    with turn_spans.build_span():
        clock.advance(1.0)
    turn_spans.note_event(attempt, has_text=True)
    attempt.ended = clock.monotonic()
    report = turn_spans.spans_ms(attempt)
    turn_spans.release(token)
    assert report["spans_ms"]["build"] == 2000
    assert report["residual_ms"] == 4000
    assert sum(report["spans_ms"].values()) + report["residual_ms"] == report["total_ms"]


def test_manglende_maalinger_navngives_ikke_opfindes(clock):
    attempt, token = turn_spans.begin()
    clock.advance(9.0)                       # stream døde før build og første event
    attempt.ended = clock.monotonic()
    report = turn_spans.spans_ms(attempt)
    turn_spans.release(token)
    assert report["spans_ms"] == {}
    assert report["residual_ms"] == report["total_ms"] == 9000
    assert set(report["missing"]) == {
        "dispatch_split", "queue_to_build", "build", "build_to_first_event",
        "first_event_to_text", "text_to_end",
    }


def test_build_span_uden_forsoeg_er_en_no_op():
    assert turn_spans.current() is None
    with turn_spans.build_span():
        pass
    assert turn_spans.current() is None


def _manifest(text="Siden vi sidst snakkede:\n- [09:00:00] runtime.error: fejl"):
    from core.services.session_wakeup import WakeupManifest

    return WakeupManifest(
        manifest_id="m1", session_id="s1", binding=("", "", "", ""), text=text,
        last_id=0, scanned_to=1, covered=frozenset({1}),
    )


def test_note_request_beholder_inklusionen_naar_teksten_staar_i_requesten():
    attempt, token = turn_spans.begin()
    attempt.manifest = _manifest()
    request = [{"role": "system", "content": [{"type": "input_text", "text": "x\n" + attempt.manifest.text}]}]
    turn_spans.note_request(request)
    turn_spans.release(token)
    assert attempt.manifest.included is True and attempt.manifest.covered == frozenset({1})


def test_note_request_nedgraderer_naar_halen_blev_fjernet():
    attempt, token = turn_spans.begin()
    attempt.manifest = _manifest()
    turn_spans.note_request([{"role": "user", "content": "hej"}])
    turn_spans.release(token)
    assert attempt.manifest.included is False and attempt.manifest.covered == frozenset()


def test_note_request_opgraderer_aldrig_og_roerer_ikke_et_manifest_uden_tekst():
    attempt, token = turn_spans.begin()
    attempt.manifest = _manifest().with_inclusion(False)
    turn_spans.note_request([{"role": "system", "content": attempt.manifest.text}])
    assert attempt.manifest.included is False  # en gang udeladt, forbliver udeladt
    attempt.manifest = _manifest(text=None)
    turn_spans.note_request([])
    turn_spans.release(token)
    assert attempt.manifest.included is True


def test_note_request_uden_forsoeg_er_en_no_op():
    turn_spans.note_request([{"role": "user", "content": "hej"}])


def test_release_gendanner_konteksten():
    attempt, token = turn_spans.begin()
    assert turn_spans.current() is attempt
    turn_spans.release(token)
    assert turn_spans.current() is None
