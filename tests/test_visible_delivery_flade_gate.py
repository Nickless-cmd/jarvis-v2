"""Terminal delivery must persist precisely the text released to clients."""
import asyncio
import json
from types import SimpleNamespace

import pytest

from core.services import visible_delivery as delivery
from core.services.flade_stream_gate import _DEGRADERET
from core.services.visible_model_types import VisibleModelStreamCancelled

SURFACE = '```jarvis-ui\n{"type":"stats","title":"T","items":[{"label":"a","value":"b"}]}\n```'
BROKEN = '```jarvis-ui\n{"type":"stats","items":[}\n```'


def terminal_text(frames):
    payloads = [json.loads(next(line[6:] for line in frame.splitlines() if line.startswith('data: '))) for frame in frames]
    return ''.join(p.get('delta', '') for p in payloads if p.get('type') == 'delta')


def setup_delivery(monkeypatch, chunks, error=None):
    async def stream(*args, **kwargs):
        for chunk in chunks:
            yield delivery.DeliveryDelta(chunk)
        if error:
            raise error
        yield delivery.DeliveryResult(''.join(chunks))
    monkeypatch.setattr(delivery, 'stream_delivery', stream)
    monkeypatch.setattr('core.runtime.process_lifecycle.lukker_ned', lambda: False)
    monkeypatch.setattr('core.services.unfinished_intent.detect_unfinished_intent', lambda _: None)
    monkeypatch.setattr('core.services.visible_runs._update_visible_execution_trace', lambda *args: None)
    turn = SimpleNamespace(delivery_text='', delivery_status='', declared_closing_answer=lambda reject: '',
                           toolless_closing_answer=lambda reject: '', render_surface_ids=set(),
                           render_surface_fallbacks={})
    turn.add_delivery_text = lambda text, degradations=(): setattr(turn, 'delivery_text', turn.delivery_text + text)
    run = SimpleNamespace(run_id='synthetic', session_id='s', provider='ollama', model='m', autonomous=False)
    gen = delivery.complete_delivery(run, turn=turn, outcome=SimpleNamespace(status='completed'),
        controller=SimpleNamespace(is_cancelled=lambda: False), work_text='work', reason='done', base_messages=[])
    return turn, gen


@pytest.mark.asyncio
@pytest.mark.parametrize('chunks, expected', [
    (['Almindelig ', 'prosa.'], 'Almindelig prosa.'),
    (['Før\n```jar', SURFACE[len('```jar'):], '\nEfter'], 'Før\n' + SURFACE + '\nEfter'),
    (['Før\n```jar', BROKEN[len('```jar'):], '\nEfter'], 'Før\n' + _DEGRADERET + '\nEfter'),
    (['Før\n```jarvis-ui\n{'], 'Før\n' + _DEGRADERET),
])
async def test_delivery_gates_before_sse_and_turn_storage(monkeypatch, chunks, expected):
    turn, gen = setup_delivery(monkeypatch, chunks)
    frames = [frame async for frame in gen]
    assert terminal_text(frames) == expected
    assert turn.delivery_text == expected


@pytest.mark.asyncio
async def test_delivery_cancel_flushes_pending_fence_before_recording_failure(monkeypatch):
    turn, gen = setup_delivery(monkeypatch, ['Før\n```jarvis-ui\n{'], VisibleModelStreamCancelled('cancel'))
    frames = []
    with pytest.raises(VisibleModelStreamCancelled):
        async for frame in gen:
            frames.append(frame)
    assert terminal_text(frames) == 'Før\n' + _DEGRADERET
    assert turn.delivery_text == terminal_text(frames)
    assert turn.delivery_status == 'cancelled'


@pytest.mark.asyncio
async def test_async_task_cancellation_never_yields_held_raw_fence(monkeypatch):
    turn, gen = setup_delivery(monkeypatch, ['Før\n```jarvis-ui\n{'], asyncio.CancelledError())
    frames = []
    with pytest.raises(asyncio.CancelledError):
        async for frame in gen:
            frames.append(frame)
    assert terminal_text(frames) == 'Før\n'
    assert turn.delivery_text == 'Før\n'
    assert turn.delivery_status == 'cancelled'


@pytest.mark.asyncio
async def test_empty_terminal_fence_fails_closed_without_losing_prose(monkeypatch):
    turn, gen = setup_delivery(monkeypatch, ['Før\n```jarvis-ui\n```\nEfter'])
    frames = [frame async for frame in gen]
    assert terminal_text(frames) == 'Før\n' + _DEGRADERET + '\nEfter'
    assert turn.delivery_text == terminal_text(frames)


@pytest.mark.asyncio
async def test_guard_internal_failure_degrades_terminal_surface_only(monkeypatch):
    from core.services import jarvis_ui_guard
    def fail(*args, **kwargs):
        raise RuntimeError('synthetic guard failure')
    monkeypatch.setattr(jarvis_ui_guard, '_normalisér_indre', fail)
    turn, gen = setup_delivery(monkeypatch, ['Før\n' + SURFACE + '\nEfter'])
    frames = [frame async for frame in gen]
    assert terminal_text(frames) == 'Før\n' + _DEGRADERET + '\nEfter'
    assert turn.delivery_text == terminal_text(frames)


@pytest.mark.asyncio
@pytest.mark.parametrize('enabled', [False, True])
async def test_terminal_surface_identity_reaches_v2_without_changing_text(monkeypatch, enabled):
    from core.services import flade_render_ack_state as ack
    from core.services.visible_runs_sse_v2 import translate_to_v2
    from core.services.visible_lifecycle_stream import work_content_stream
    from core.services import svar_tempo, visible_runs_sse_v2
    monkeypatch.setattr(ack, 'enabled', lambda: enabled)
    monkeypatch.setattr(svar_tempo, 'foerste_token', lambda *_: None)
    monkeypatch.setattr(visible_runs_sse_v2, '_laes_tempo', lambda *args: {})
    text = '😀\n' + SURFACE + '\n' + SURFACE
    turn, gen = setup_delivery(monkeypatch, ['😀\n```jar', text[len('😀\n```jar'):]])
    @work_content_stream
    async def source():
        async for frame in gen:
            yield frame
    frames = [json.loads(next(line[6:] for line in frame.splitlines() if line.startswith('data: ')))
              async for frame in translate_to_v2(source(), run_id='synthetic', ping_interval_s=999)]
    actual = ''.join(p['delta']['text'] for p in frames
                     if p.get('type') == 'content_block_delta' and p['delta']['type'] == 'text_delta')
    assert actual == turn.delivery_text == text
    events = [p for p in frames if p.get('type') == 'system_event' and p.get('kind') == 'flade_surface_release']
    if not enabled:
        assert events == []
        return
    surfaces = [s for event in events for s in event['payload']['surfaces']]
    assert len(surfaces) == 2 and surfaces[0]['surface_id'] != surfaces[1]['surface_id']
    assert surfaces[0]['start'] == len('😀\n'.encode('utf-16-le')) // 2
    assert surfaces[1]['start'] == len(('😀\n' + SURFACE + '\n').encode('utf-16-le')) // 2
    assert all(s['revision'] == 1 for s in surfaces)


@pytest.mark.asyncio
async def test_identity_fails_closed_when_v2_removes_echo(monkeypatch):
    from core.services import flade_render_ack_state as ack, visible_runs_sse_v2 as v2, svar_tempo
    from core.services.visible_tool_echo import ToolEchoFilter
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    monkeypatch.setattr(v2, 'ToolEchoFilter', lambda: ToolEchoFilter(tool_names=['read_file']))
    monkeypatch.setattr(v2, '_laes_tempo', lambda *args: {})
    monkeypatch.setattr(svar_tempo, 'foerste_token', lambda *_: None)
    _, gen = setup_delivery(monkeypatch, ['[read_file]: hidden\n' + SURFACE])
    frames = [json.loads(next(line[6:] for line in frame.splitlines() if line.startswith('data: ')))
              async for frame in v2.translate_to_v2(gen, run_id='synthetic', ping_interval_s=999)]
    assert not any(p.get('kind') == 'flade_surface_release' for p in frames)
    text = ''.join(p['delta']['text'] for p in frames
                   if p.get('type') == 'content_block_delta' and p['delta']['type'] == 'text_delta')
    assert text == SURFACE


@pytest.mark.asyncio
async def test_identity_fails_closed_if_marker_has_prior_buffer(monkeypatch):
    from core.services import flade_render_ack_state as ack, visible_runs_sse_v2 as v2, svar_tempo
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    monkeypatch.setattr(v2, '_laes_tempo', lambda *args: {})
    monkeypatch.setattr(svar_tempo, 'foerste_token', lambda *_: None)
    _, gen = setup_delivery(monkeypatch, ['[', SURFACE])
    frames = [json.loads(next(line[6:] for line in frame.splitlines() if line.startswith('data: ')))
              async for frame in v2.translate_to_v2(gen, run_id='synthetic', ping_interval_s=999)]
    assert not any(p.get('kind') == 'flade_surface_release' for p in frames)
