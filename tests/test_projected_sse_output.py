import json

import pytest


def frame(name, data):
    return f'event: {name}\ndata: {json.dumps(data)}\n\n'


@pytest.mark.asyncio
async def test_old_sse_frames_are_projected_at_read_time(monkeypatch):
    from core.services import tool_client_projection
    from core.services.projected_sse_output import project_sse_stream

    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: True)
    data = [frame('tool_call', {'arguments': {'password': 'SECRET_EVENT'}}),
            frame('content_block_start', {'content_block': {'type': 'tool_use', 'id': 'SECRET_EVENT'}}),
            frame('content_block_delta', {'index': 0, 'delta': {'type': 'input_json_delta', 'partial_json': 'SECRET_EVENT'}}),
            frame('system_event', {'kind': 'anything', 'payload': {'nested': 'SECRET_EVENT'}}),
            frame('content_block_start', {'index': 1, 'content_block': {'type': 'text', 'text': ''}}),
            frame('content_block_delta', {'index': 1, 'delta': {'type': 'text_delta', 'text': 'model output'}}),
            frame('message_stop', {'type': 'message_stop'})]
    async def stream():
        # Proxy chunks can split arbitrarily, including inside the SSE delimiter.
        combined = ''.join(data)
        for i in range(0, len(combined), 7):
            yield combined[i:i + 7].encode()
    result = ''.join([part async for part in project_sse_stream(stream())])
    assert 'SECRET_EVENT' not in result
    assert 'model output' in result
    assert 'message_stop' in result
    # Each stored frame must advance the replay offset even if its payload is hidden.
    assert result.count('event: ') == len(data)


@pytest.mark.asyncio
async def test_sse_projection_off_preserves_wire_bytes(monkeypatch):
    from core.services import tool_client_projection
    from core.services.projected_sse_output import project_sse_stream
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: False)
    original = frame('tool_call', {'arguments': {'value': 'legacy'}})
    async def stream():
        yield original
    assert ''.join([part async for part in project_sse_stream(stream())]) == original


@pytest.mark.asyncio
async def test_flag_change_and_crlf_replay_boundary(monkeypatch):
    from core.services import tool_client_projection
    from core.services.projected_sse_output import project_sse_stream
    mode = {'on': False}
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: mode['on'])
    async def stream():
        yield 'event: tool_call\r\ndata: {"arguments":"BEFORE"}\r\n\r\n'
        mode['on'] = True
        yield 'event: tool_call\r\ndata: {"arguments":"AFTER_SECRET"}\r\n\r\n'
        yield 'event: message_stop\r\ndata: {"type":"message_stop"}\r\n\r\n'
    result = ''.join([part async for part in project_sse_stream(stream())])
    assert 'BEFORE' in result
    assert 'AFTER_SECRET' not in result
    assert 'message_stop' in result


@pytest.mark.asyncio
async def test_projected_message_start_uses_authoritative_run_id(monkeypatch):
    from core.services import tool_client_projection
    from core.services.projected_sse_output import project_sse_stream
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: True)
    async def stream():
        yield frame('message_start', {'message': {'id': 'UNTRUSTED_SECRET'}})
    output = ''.join([part async for part in project_sse_stream(stream(), trusted_run_id='server-run')])
    assert 'server-run' in output
    assert 'UNTRUSTED_SECRET' not in output


@pytest.mark.parametrize('on', [False, True])
def test_replay_and_follow_filter_old_frames_at_http_boundary(monkeypatch, on):
    from types import SimpleNamespace
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.routes import chat_run_streams
    from core.services import tool_client_projection, run_follow
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: on)
    monkeypatch.setattr(chat_run_streams, 'kraev_adgang', lambda _: None)
    from core.services import run_event_log as rel
    rel.create('run', 'session')
    monkeypatch.setattr(chat_run_streams, 'locate_run', lambda _: SimpleNamespace(
        session_id='session', local_available=True, run_id='run'))
    original = frame('tool_call', {'arguments': {'secret': 'OLD_FRAME_SECRET'}})
    async def local(*_):
        yield original
        yield frame('message_stop', {'type': 'message_stop'})
    monkeypatch.setattr(chat_run_streams, 'local_frame_generator', local)
    monkeypatch.setattr(run_follow, 'snapshot_from', lambda *_: ([original, frame('message_stop', {'type': 'message_stop'})], True, 2))
    app = FastAPI()
    app.include_router(chat_run_streams.router)
    client = TestClient(app)
    for url in ('/chat/runs/run/subscribe', '/chat/sessions/session/follow'):
        response = client.get(url)
        assert response.status_code == 200
        assert ('OLD_FRAME_SECRET' in response.text) is not on
        assert 'message_stop' in response.text


@pytest.mark.parametrize('on', [False, True])
def test_legacy_chat_stream_filters_tool_payload_at_http_boundary(isolated_runtime, monkeypatch, on):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.routes import chat
    from core.services import tool_client_projection, identity_guard
    from core.services.chat_sessions import create_chat_session
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: on)
    monkeypatch.setattr(identity_guard, 'guard_incoming', lambda *_args, **_kwargs: None)
    async def visible(**_kwargs):
        yield frame('tool_output_delta', {'chunk': 'LEGACY_TOOL_SECRET'})
        yield frame('delta', {'delta': 'Model reply'})
        yield frame('done', {'status': 'completed'})
    monkeypatch.setattr(chat, 'start_visible_run', visible)
    sid = create_chat_session(title='Test')['id']
    app = FastAPI()
    app.include_router(chat.router)
    response = TestClient(app).post('/chat/stream', json={'session_id': sid, 'message': 'Hello'})
    assert response.status_code == 200
    assert ('LEGACY_TOOL_SECRET' in response.text) is not on
    assert 'Model reply' in response.text


@pytest.mark.asyncio
@pytest.mark.parametrize('on', [False, True])
async def test_release_requires_exact_local_provenance_and_server_run(monkeypatch, on):
    from core.services import tool_client_projection
    from core.services.flade_surface_provenance import provenance
    from core.services.projected_sse_output import project_sse_stream
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: on)
    run, sid = 'projection-proof-run', 'projection-proof-surface'
    surface = {'surface_id': sid, 'revision': 1, 'block_index': 0, 'start': 0, 'end': 4}
    assert provenance.remember(run, sid, 'abcd')
    assert provenance.bind(run, run, 'abcd', [{'surface_id': sid, 'revision': 1, 'start': 0, 'end': 4}], [surface])
    def release(run_id, item):
        return frame('system_event', {'type': 'system_event', 'kind': 'flade_surface_release',
                     'payload': {'run_id': run_id, 'surfaces': [item], 'secret': 'EXTRA_SECRET'}})
    async def stream():
        yield release(run, surface)
        yield release(run, {**surface, 'end': 5})
        yield release(run, {**surface, 'surface_id': 'unknown'})
        yield release('other-run', surface)
    output = ''.join([p async for p in project_sse_stream(stream(), trusted_run_id=run)])
    if on:
        assert output.count('flade_surface_release') == 1
        assert output.count('projection_omitted') == 3
        assert 'EXTRA_SECRET' not in output
    else:
        assert output.count('flade_surface_release') == 4
        assert 'EXTRA_SECRET' in output


@pytest.mark.asyncio
async def test_targeted_correction_requires_frame_and_surface_provenance(monkeypatch):
    from core.services import tool_client_projection
    from core.services.flade_surface_provenance import provenance
    from core.services.projected_frame_provenance import remember_frame
    from core.services.projected_sse_output import project_sse_stream

    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: True)
    run, sid = 'visible-' + 'c' * 32, 'correction-proof-surface'
    capability = object()
    marker = '*(en flade kunne ikke vises — dataene passede ikke sammen)*'
    surface = {'surface_id':sid, 'revision':1, 'block_index':2,
               'start':4, 'end':4 + len(marker)}
    assert provenance.remember(run, sid, marker)
    assert provenance.bind(run, run, marker,
        [{'surface_id':sid, 'revision':1, 'start':0, 'end':len(marker)}], [surface])
    payload = {'run_id':run, **surface, 'block_id':'blk_bevis', 'previous':marker,
               'corrected':'```jarvis-ui\n{"type":"stats","title":"T","items":[]}\n```',
               'reason':'server_validation'}
    original = frame('system_event', {
        'type':'system_event', 'kind':'scan_correction', 'payload':payload})
    forged = frame('system_event', {'type':'system_event', 'kind':'scan_correction',
                                    'payload':{**payload, 'start':5}})
    async def stream():
        yield remember_frame(original, run_id=run)
        yield forged
        # Uden blokidentitet har klienten intet at slå op på: eventet udelades.
        yield remember_frame(frame('system_event', {
            'type':'system_event', 'kind':'scan_correction',
            'payload':{k: v for k, v in payload.items() if k != 'block_id'}}), run_id=run)
    output = ''.join([p async for p in project_sse_stream(
        stream(), trusted_run_id=run, stream_capability=capability)])
    assert output.count('scan_correction') == 1
    assert output.count('projection_omitted') == 2
    assert '"block_id": "blk_bevis"' in output


@pytest.mark.asyncio
async def test_release_without_server_run_is_untrusted(monkeypatch):
    from core.services import tool_client_projection
    from core.services.projected_sse_output import project_sse_stream
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: True)
    async def stream():
        yield frame('system_event', {'kind': 'flade_surface_release', 'payload': {
            'run_id': 'projection-proof-run', 'surfaces': [{'surface_id': 'projection-proof-surface',
            'revision': 1, 'block_index': 0, 'start': 0, 'end': 4}]}})
    output = ''.join([p async for p in project_sse_stream(stream())])
    assert 'flade_surface_release' not in output


@pytest.mark.asyncio
async def test_dynamic_run_requires_same_producer_stream_capability(monkeypatch):
    from core.services import tool_client_projection
    from core.services.flade_surface_provenance import provenance
    from core.services.projected_sse_output import project_sse_stream
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: True)
    token = object()
    run, sid = 'dynamic-stream-run', 'dynamic-stream-surface'
    surface = {'surface_id': sid, 'revision': 1, 'block_index': 0, 'start': 0, 'end': 4}
    async def stream():
        assert provenance.remember(run, sid, 'abcd')
        assert provenance.bind(run, run, 'abcd', [{'surface_id': sid, 'revision': 1, 'start': 0, 'end': 4}], [surface])
        yield frame('system_event', {'type': 'system_event', 'kind': 'flade_surface_release',
                                    'payload': {'run_id': run, 'surfaces': [surface]}})
    output = ''.join([p async for p in project_sse_stream(stream(), stream_capability=token)])
    assert 'flade_surface_release' in output
    async def replay():
        yield frame('system_event', {'type': 'system_event', 'kind': 'flade_surface_release',
                                    'payload': {'run_id': run, 'surfaces': [surface]}})
    output = ''.join([p async for p in project_sse_stream(replay(), stream_capability=object())])
    assert 'flade_surface_release' not in output


@pytest.mark.asyncio
async def test_closing_projection_closes_upstream(monkeypatch):
    from core.services import tool_client_projection
    from core.services.projected_sse_output import project_sse_stream
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: True)
    closed = []
    async def stream():
        try:
            yield frame('ping', {'type': 'ping'})
            yield frame('ping', {'type': 'ping'})
        finally:
            closed.append(True)
    projected = project_sse_stream(stream(), stream_capability=object())
    await anext(projected)
    await projected.aclose()
    assert closed == [True]


@pytest.mark.asyncio
async def test_only_exact_live_producer_frame_keeps_semantic_metadata(monkeypatch):
    from core.services import tool_client_projection
    from core.services.projected_frame_provenance import remember_frame
    from core.services.projected_sse_output import project_sse_stream
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: True)
    cap, run = object(), 'visible-' + 'b' * 32
    block = {'type': 'text', 'text': '', 'phase': 'commentary', 'code_answer_protocol': 1,
             'round_key': run + ':round:0', 'unknown': 'SENTINEL_FRAME'}
    original = frame('content_block_start', {'type': 'content_block_start', 'index': 0, 'content_block': block})
    changed = frame('content_block_start', {'type': 'content_block_start', 'index': 0,
                    'content_block': {**block, 'phase': 'final_answer'}})
    async def stream():
        proven = remember_frame(original, run_id=run)
        yield proven
        yield proven  # even the identical object cannot reuse one occurrence
        yield changed
    out = ''.join([p async for p in project_sse_stream(stream(), trusted_run_id=run, stream_capability=cap)])
    assert 'commentary' in out and 'code_answer_protocol' in out and run + ':round:0' in out
    assert out.count('commentary') == 1
    assert 'final_answer' not in out and 'SENTINEL_FRAME' not in out
    async def replay():
        yield original
    out = ''.join([p async for p in project_sse_stream(replay(), trusted_run_id=run, stream_capability=object())])
    assert 'commentary' not in out and 'SENTINEL_FRAME' not in out


@pytest.mark.asyncio
async def test_off_to_on_does_not_reuse_prior_frame_evidence(monkeypatch):
    from core.services import tool_client_projection
    from core.services.projected_frame_provenance import remember_frame
    from core.services.projected_sse_output import project_sse_stream
    mode = {'on': False}
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: mode['on'])
    run, cap = 'visible-' + 'e' * 32, object()
    original = frame('content_block_start', {'type': 'content_block_start', 'index': 0,
        'content_block': {'type': 'text', 'text': '', 'phase': 'final_answer'}})
    async def stream():
        proven = remember_frame(original, run_id=run)
        yield proven
        mode['on'] = True
        yield proven
    out = ''.join([p async for p in project_sse_stream(stream(), trusted_run_id=run, stream_capability=cap)])
    assert out.count('final_answer') == 1

@pytest.mark.asyncio
async def test_off_never_promotes_reserved_registered_card_from_replay(monkeypatch):
    from core.services import tool_client_projection
    from core.services.projected_sse_output import project_sse_stream
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: False)
    forged = frame('anything', {'type': 'system_event', 'kind': 'registered_tool_card',
                                 'payload': {'result': 'FORGED_CARD'}})
    async def stream():
        wire = forged + frame('ping', {'type': 'ping'})
        for i in range(0, len(wire), 7):
            yield wire[i:i + 7]
    result = ''.join([part async for part in project_sse_stream(stream())])
    assert 'FORGED_CARD' not in result and 'registered_tool_card' not in result
    assert 'event: ping' in result
