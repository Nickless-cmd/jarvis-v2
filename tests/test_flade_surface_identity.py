"""Identity follows gate-released occurrences, independently of chunking."""
from core.services.flade_stream_gate import FladeReleaseGate

SURFACE = '```jarvis-ui\n{"type":"stats","title":"T","items":[{"label":"a","value":"b"}]}\n```'


def test_two_identical_surfaces_have_distinct_ids_and_exact_spans():
    gate = FladeReleaseGate(identity_enabled=True)
    source = 'før\n' + SURFACE + '\nmellem\n' + SURFACE + '\nefter'
    result = gate.feed_structured(source)
    assert result.text == FladeReleaseGate().feed(source)
    assert len(result.surfaces) == 2
    first, second = result.surfaces
    assert first.surface_id != second.surface_id
    assert first.revision == second.revision == 1
    assert result.text[first.start:first.end] == SURFACE
    assert result.text[second.start:second.end] == SURFACE
    assert first.end < second.start


def test_split_surface_reports_its_span_only_when_released():
    gate = FladeReleaseGate(identity_enabled=True)
    assert gate.feed_structured('før\n```jar').surfaces == ()
    result = gate.feed_structured(SURFACE[len('```jar'):] + '\nefter')
    assert result.text == SURFACE + '\nefter'
    assert len(result.surfaces) == 1
    occurrence = result.surfaces[0]
    assert result.text[occurrence.start:occurrence.end] == SURFACE


def test_disabled_or_degraded_surfaces_emit_no_identity():
    assert FladeReleaseGate().feed_structured(SURFACE).surfaces == ()
    gate = FladeReleaseGate(identity_enabled=True)
    assert gate.feed_structured('```jarvis-ui\n{bad}\n```').surfaces == ()


def test_fail_closed_degradation_keeps_one_stable_repair_identity():
    from core.services.flade_stream_gate import _DEGRADERET

    errors = []
    gate = FladeReleaseGate(run_id='r', identity_enabled=True, fail_closed=True,
                            fejlsink=errors)
    result = gate.feed_structured(
        'før ```jarvis-ui\n{"title":"T","columns":["A"],"rows":[["1"]]}\n``` efter')
    assert result.text == 'før ' + _DEGRADERET + ' efter'
    assert result.surfaces == () and len(result.degradations) == 1
    occurrence = result.degradations[0]
    assert errors[0].surface_id == occurrence.surface_id
    assert errors[0].revision == occurrence.revision == 1
    assert result.text[occurrence.start:occurrence.end] == _DEGRADERET
    assert (errors[0].start, errors[0].end) == (occurrence.start, occurrence.end)


def test_flush_of_complete_bare_surface_has_span_in_normalized_output():
    gate = FladeReleaseGate(identity_enabled=True)
    assert gate.feed_structured('jarvis-ui {"type":"stats","title":"T","items":[{"label":"a","value":"b"}]}').text == ''
    result = gate.flush_structured()
    assert len(result.surfaces) == 1
    occurrence = result.surfaces[0]
    assert result.text[occurrence.start:occurrence.end] == result.text
    assert result.text.startswith('```jarvis-ui')


def test_empty_fence_does_not_get_an_identity():
    empty = '```jarvis-ui\n```'
    result = FladeReleaseGate(identity_enabled=True).feed_structured(empty)
    assert result.text == FladeReleaseGate().feed(empty)
    assert result.surfaces == ()


def test_guard_internal_failure_preserves_legacy_text_but_never_certifies(monkeypatch):
    from core.services import jarvis_ui_guard

    def fail(*args, **kwargs):
        raise RuntimeError('synthetic guard failure')

    monkeypatch.setattr(jarvis_ui_guard, '_normalisér_indre', fail)
    legacy = FladeReleaseGate().feed(SURFACE)
    result = FladeReleaseGate(identity_enabled=True).feed_structured(SURFACE)
    assert result.text == legacy == SURFACE
    assert result.surfaces == ()


def test_identity_capacity_is_explicit_and_never_partially_certifies_release():
    gate = FladeReleaseGate(identity_enabled=True)
    result = gate.feed_structured('\n'.join([SURFACE] * 33))
    assert result.text == FladeReleaseGate().feed('\n'.join([SURFACE] * 33))
    assert result.identity_overflow is True
    assert result.surfaces == ()


def test_identity_capacity_is_bounded_across_multiple_releases():
    gate = FladeReleaseGate(identity_enabled=True)
    results = [gate.feed_structured(SURFACE + '\n') for _ in range(33)]
    assert all(len(result.surfaces) == 1 for result in results[:32])
    assert results[-1].surfaces == () and results[-1].identity_overflow


def test_oversized_fence_discards_all_continuations_until_split_closer():
    from core.services.flade_stream_gate import FladeReleaseGate, _DEGRADERET
    for step in (1, 2, 7, 100):
        g = FladeReleaseGate(maks_hold=24, fail_closed=True)
        chunks = ['Før\n```jarvis-ui\n' + 'x'*30, 'SENTINEL', '```\nEfter.']
        out = ''
        for chunk in chunks:
            for i in range(0, len(chunk), step):
                out += g.feed(chunk[i:i+step])
        out += g.flush()
        assert out == 'Før\n' + _DEGRADERET + '\nEfter.'


def test_oversized_bare_json_discards_through_balanced_closer():
    from core.services.flade_stream_gate import FladeReleaseGate, _DEGRADERET
    source = 'Før\njarvis-ui\n{"x":"' + 'x'*40 + 'SENTINEL\\\"still-string","y":{"z":1}}\nEfter.'
    for step in (1, 2, 9, 100):
        g = FladeReleaseGate(maks_hold=24, fail_closed=True)
        out = ''.join(g.feed(source[i:i+step]) for i in range(0, len(source), step)) + g.flush()
        assert out == 'Før\n' + _DEGRADERET + '\nEfter.'


def test_overflow_and_unfinished_fence_each_report_one_degradation(monkeypatch):
    from core.services import flade_server_taeller
    from core.services.flade_stream_gate import FladeReleaseGate
    reported = []
    monkeypatch.setattr(flade_server_taeller, 'noter', lambda *args, **kwargs: reported.append((args, kwargs)))
    gate = FladeReleaseGate(maks_hold=24, fail_closed=True)
    gate.feed('```jarvis-ui\n' + 'x'*40)
    gate.feed('SENTINEL`')
    gate.feed('``\nEfter')
    gate.flush()
    assert len(reported) == 1 and reported[0][0] == ('degraderet',)
    gate2 = FladeReleaseGate(maks_hold=100, fail_closed=True)
    gate2.feed('```jarvis-ui\n{')
    gate2.flush()
    gate2.flush()
    assert len(reported) == 2 and reported[1][0] == ('degraderet',)
