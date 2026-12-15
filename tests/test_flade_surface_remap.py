"""Conservative mapping of gate spans to actual emitted v2 text blocks."""
from core.services.flade_stream_gate import GateResult, SurfaceOccurrence
from core.services.flade_surface_remap import TextPart, remap_surfaces


def test_unicode_and_split_deltas_map_to_one_v2_block_in_utf16_units():
    result = GateResult('😀førABefter', (SurfaceOccurrence('surface', 1, 4, 6),))
    mapped = remap_surfaces(result, [TextPart(7, 0, '😀fø'), TextPart(7, 4, 'rA'), TextPart(7, 6, 'Befter')])
    assert len(mapped) == 1
    assert (mapped[0].surface_id, mapped[0].revision, mapped[0].block_index, mapped[0].start, mapped[0].end) == ('surface', 1, 7, 5, 7)


def test_removal_or_change_makes_positions_unknown_even_with_duplicate_text():
    result = GateResult('ABAB', (SurfaceOccurrence('first', 1, 0, 2), SurfaceOccurrence('second', 1, 2, 4)))
    assert remap_surfaces(result, [TextPart(0, 0, 'AB')]) == ()
    assert remap_surfaces(result, [TextPart(0, 0, 'ABAC')]) == ()


def test_surface_crossing_v2_blocks_or_discontinuous_offsets_is_unknown():
    result = GateResult('ABCD', (SurfaceOccurrence('surface', 1, 1, 3),))
    assert remap_surfaces(result, [TextPart(0, 0, 'AB'), TextPart(1, 0, 'CD')]) == ()
    assert remap_surfaces(result, [TextPart(0, 0, 'AB'), TextPart(0, 9, 'CD')]) == ()


async def _through_real_transforms(result, monkeypatch):
    import json
    import core.services.visible_runs_sse_v2 as v2
    from core.services.visible_run_wire import _sse, explicit_answer_stream
    from core.services.visible_tool_echo import ToolEchoFilter
    from core.services import svar_tempo

    monkeypatch.setattr(v2, 'ToolEchoFilter', lambda: ToolEchoFilter(tool_names=['read_file']))
    monkeypatch.setattr(v2, '_laes_tempo', lambda *args: {})
    monkeypatch.setattr(svar_tempo, 'foerste_token', lambda *args: None)

    @explicit_answer_stream
    async def source():
        yield _sse('delta', {'type': 'delta', 'delta': result.text, 'run_id': 'synthetic'})
        yield _sse('done', {'type': 'done', 'run_id': 'synthetic', 'status': 'completed'})

    parts = []
    positions = {}
    async for frame in v2.translate_to_v2(source(), run_id='synthetic', ping_interval_s=999):
        payload = json.loads(next(line[6:] for line in frame.splitlines() if line.startswith('data: ')))
        if payload.get('type') == 'content_block_delta' and payload['delta']['type'] == 'text_delta':
            index = payload['index']
            text = payload['delta']['text']
            start = positions.get(index, 0)
            parts.append(TextPart(index, start, text))
            positions[index] = start + len(text.encode('utf-16-le')) // 2
    return parts


import pytest
from core.services.flade_stream_gate import FladeReleaseGate


@pytest.mark.asyncio
async def test_real_gate_answer_wrapper_and_v2_pacing_preserve_unicode_spans(monkeypatch):
    surface = '```jarvis-ui\n{"type":"stats","title":"T","items":[{"label":"a","value":"b"}]}\n```'
    gate = FladeReleaseGate(identity_enabled=True)
    gate.feed_structured('😀 før\n```jar')
    result = gate.feed_structured(surface[len('```jar'):] + '\n😀\n' + surface)
    parts = await _through_real_transforms(result, monkeypatch)
    mapped = remap_surfaces(result, parts)
    assert len(mapped) == 2
    assert mapped[0].surface_id != mapped[1].surface_id
    assert mapped[1].start == len((surface + '\n😀\n').encode('utf-16-le')) // 2
    assert len(parts) > 2  # actual v2 pacing split the release


@pytest.mark.asyncio
async def test_real_echo_filter_removal_fails_closed(monkeypatch):
    surface = '```jarvis-ui\n{"type":"stats","title":"T","items":[{"label":"a","value":"b"}]}\n```'
    result = FladeReleaseGate(identity_enabled=True).feed_structured('[read_file]: secret\n' + surface)
    parts = await _through_real_transforms(result, monkeypatch)
    assert ''.join(part.text for part in parts) != result.text
    assert remap_surfaces(result, parts) == ()


def test_inverted_offsets_across_different_surfaces_in_same_block_are_unknown():
    result = GateResult('ABCD', (SurfaceOccurrence('first', 1, 0, 2), SurfaceOccurrence('second', 1, 2, 4)))
    assert remap_surfaces(result, [TextPart(2, 100, 'AB'), TextPart(2, 0, 'CD')]) == ()


def test_large_split_release_maps_all_bounded_surfaces():
    text = 'a' * 4096
    surfaces = tuple(SurfaceOccurrence(f's{i}', 1, i * 128, i * 128 + 2) for i in range(32))
    parts = [TextPart(1, i * 2, 'aa') for i in range(2048)]
    mapped = remap_surfaces(GateResult(text, surfaces), parts)
    assert [(m.start, m.end) for m in mapped] == [(s.start, s.end) for s in surfaces]


def test_mapping_rejects_excess_fragments_before_emitting_any_identity():
    text = 'x' * 4097
    result = GateResult(text, (SurfaceOccurrence('surface', 1, 0, 1),))
    assert remap_surfaces(result, [TextPart(1, i, 'x') for i in range(4097)]) == ()


def test_mapping_rejects_too_many_surfaces_and_declared_overflow():
    surfaces = tuple(SurfaceOccurrence(f's{i}', 1, i, i + 1) for i in range(33))
    assert remap_surfaces(GateResult('x' * 33, surfaces), [TextPart(1, 0, 'x' * 33)]) == ()
    assert remap_surfaces(GateResult('x', surfaces[:1], True), [TextPart(1, 0, 'x')]) == ()
