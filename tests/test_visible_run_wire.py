import json
import pytest
from core.services.code_answer_boundary import ANSWER_MARKER
from core.services.visible_run_wire import _sse, explicit_answer_stream


@pytest.mark.asyncio
async def test_wire_emits_boundary_before_answer_and_cleans_all_consumers():
    @explicit_answer_stream
    async def source():
        yield _sse('delta', {'run_id': 'r', 'delta': 'Synthesis'})
        yield _sse('working_step', {'action': 'thinking'})
        for char in ANSWER_MARKER + '\nOK':
            yield _sse('delta', {'run_id': 'r', 'delta': char})
        yield _sse('done', {'text': ANSWER_MARKER + '\nOK', 'status': 'completed'})
    events = [chunk async for chunk in source()]
    assert sum('event: answer_start\n' in chunk for chunk in events) == 1
    assert not any(ANSWER_MARKER in chunk for chunk in events)
    index = next(i for i, chunk in enumerate(events) if 'event: answer_start\n' in chunk)
    answer_deltas = [json.loads(chunk.split('data: ')[1])['delta'] for chunk in events[index+1:] if chunk.startswith('event: delta\n')]
    assert ''.join(answer_deltas).lstrip() == 'OK'
    payloads = [json.loads(chunk.split('data: ')[1]) for chunk in events if chunk.startswith('event: delta\n')]
    assert ''.join(p['delta'] for p in payloads) == 'Synthesis\nOK'


@pytest.mark.asyncio
async def test_work_marker_does_not_fold_and_real_answer_can_precede_late_work():
    @explicit_answer_stream
    async def source():
        yield _sse('delta', {'run_id': 'r', 'delta': ANSWER_MARKER + '\nNu skal jeg måle, ikke bygge.'})
        yield _sse('working_step', {'action': 'thinking'})
        yield _sse('tool_use', {'id': 'check'})
        for char in ANSWER_MARKER + '\nKoblingen virker.':
            yield _sse('delta', {'run_id': 'r', 'delta': char})
        yield _sse('tool_use', {'id': 'late'})
        yield _sse('delta', {'run_id': 'r', 'delta': 'Sen syntese.'})
        yield _sse('done', {'status': 'completed'})
    events = [chunk async for chunk in source()]
    boundary = next(i for i, chunk in enumerate(events) if chunk.startswith('event: answer_start'))
    check = next(i for i, chunk in enumerate(events) if '"check"' in chunk)
    late = next(i for i, chunk in enumerate(events) if '"late"' in chunk)
    assert check < boundary < late
    assert sum(chunk.startswith('event: answer_start') for chunk in events) == 1
    assert not any(ANSWER_MARKER in chunk for chunk in events)

@pytest.mark.asyncio
async def test_terminal_delivery_preserves_exact_deltas_and_surface_metadata():
    chunks = [
        {'run_id': 'r', 'delivery': 'terminal', 'delta': '[', 'flade_release': [{'start': 0, 'end': 1}]},
        {'run_id': 'r', 'delivery': 'terminal', 'delta': '[ordinary text'},
    ]
    @explicit_answer_stream
    async def source():
        yield _sse('delivery_committed', {'run_id': 'r'})
        for chunk in chunks:
            yield _sse('delta', chunk)
        yield _sse('done', {'run_id': 'r'})
    actual = [json.loads(chunk.split('data: ')[1]) async for chunk in source() if chunk.startswith('event: delta\n')]
    assert actual == chunks


@pytest.mark.asyncio
async def test_partial_declaration_never_reuses_surface_offsets_for_changed_text():
    @explicit_answer_stream
    async def source():
        yield _sse('delta', {'run_id': 'r', 'delta': ANSWER_MARKER[:7]})
        yield _sse('delta', {'run_id': 'r', 'delta': ANSWER_MARKER[7:] + '\nSvar',
                             'flade_release': [{'start': 0, 'end': 4}]})
        yield _sse('done', {'run_id': 'r'})
    actual = [json.loads(chunk.split('data: ')[1]) async for chunk in source() if chunk.startswith('event: delta\n')]
    assert ''.join(part['delta'] for part in actual).strip() == 'Svar'
    assert all('flade_release' not in part for part in actual)


async def _release_efter_wire(delta: str, release: list[dict]):
    @explicit_answer_stream
    async def source():
        yield _sse('delta', {'run_id': 'r', 'delta': delta, 'flade_release': release})
        yield _sse('done', {'run_id': 'r'})
    return [json.loads(c.split('data: ')[1]) async for c in source() if c.startswith('event: delta\n')]


FENCE = '```jarvis-ui\n{"title": "T", "type": "choices", "options": []}\n```'


@pytest.mark.asyncio
@pytest.mark.parametrize('foran', ['', '\nJeg kalder.\n\n'])
async def test_release_flyttes_naar_kun_svarmarkoeren_fjernes(foran):
    """Modellen lægger [[jarvis:answer]] i SAMME delta som fladen: releasen må ikke tabes, offsets flyttes og peger på præcis fladen."""
    kilde = ANSWER_MARKER + foran + FENCE
    start = kilde.index('```jarvis-ui')
    actual = await _release_efter_wire(kilde, [{'surface_id': 's', 'revision': 1, 'start': start, 'end': start + len(FENCE)}])
    assert len(actual) == 1
    r = actual[0]['flade_release'][0]
    assert actual[0]['delta'][r['start']:r['end']] == FENCE
    assert (r['surface_id'], r['revision']) == ('s', 1)


@pytest.mark.asyncio
async def test_release_peger_aldrig_forkert_naar_markoeren_ligger_i_fladen():
    """En markør inde i en indhegnet flade er ikke en grænse og bliver stående; releasen må enten beholdes med offsets der stadig rammer
    fladens egen tekst, eller droppes — aldrig pege på forkert tekst."""
    kilde = FENCE[:20] + ANSWER_MARKER + FENCE[20:]
    actual = await _release_efter_wire(kilde, [{'surface_id': 's', 'revision': 1, 'start': 0, 'end': len(kilde)}])
    for p in actual:
        for r in p.get('flade_release', []):
            assert p['delta'][r['start']:r['end']] == kilde[0:len(kilde)][: r['end'] - r['start']]


@pytest.mark.asyncio
async def test_release_flyttes_naar_scanneren_frigiver_holdt_tekst_foran_fladen():
    """Produktionsmønstret (24/12): markør + åbning holdes som kandidat; det næste delta er KUN fladen, og scanneren sender den holdte tekst med foran."""
    @explicit_answer_stream
    async def source():
        yield _sse('delta', {'run_id': 'r', 'delta': ANSWER_MARKER + '\nJeg kalder'})
        yield _sse('delta', {'run_id': 'r', 'delta': FENCE, 'flade_release': [{'surface_id': 's', 'revision': 1, 'start': 0, 'end': len(FENCE)}]})
        yield _sse('done', {'run_id': 'r'})
    payloads = [json.loads(c.split('data: ')[1]) for c in [c async for c in source()] if c.startswith('event: delta\n')]
    med = [p for p in payloads if 'flade_release' in p]
    assert len(med) == 1
    r = med[0]['flade_release'][0]
    assert med[0]['delta'][r['start']:r['end']] == FENCE
