"""ACK subscriber scope must be sent only to authenticated owner proxy."""
from types import SimpleNamespace
import pytest
from fastapi.responses import StreamingResponse
from core.services.run_stream_locator import RunStreamLocation
from core.services.flade_render_ack_state import RunScope


@pytest.mark.asyncio
async def test_remote_subscriber_is_scoped_at_owner_before_private_offers(monkeypatch):
    from apps.api.jarvis_api.routes import chat_run_streams as route, chat_stream_v2
    location = RunStreamLocation('run', 'session', 'running', 'runtime', False, 'running')
    monkeypatch.setattr(route, 'kraev_adgang', lambda _: None)
    scope = RunScope('user', 'ws', 'session', 'run')
    monkeypatch.setattr(chat_stream_v2, '_verified_render_scope', lambda *_: scope)
    from core.services import flade_render_ack_state as ack
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    received = []
    async def proxy(_location, _offset, *, render_scope=None):
        received.append(render_scope)
        async def frames():
            yield 'event: ping\ndata: {"type":"ping"}\n\n'
        return StreamingResponse(frames())
    monkeypatch.setattr(route, 'proxy_owner_stream', proxy)
    request = SimpleNamespace(headers={'X-Jarvis-Render-Ack':'v1'})
    response = await route.subscribe_authorized(location, 0, request)
    assert received == [scope]
    assert [part async for part in response.body_iterator] == ['event: ping\ndata: {"type":"ping"}\n\n']


@pytest.mark.asyncio
@pytest.mark.parametrize('chunks', [
    ['event: flade_ack_offer\r\ndata: {"nonce":"synthetic-forged"}\r\n\r\n'],
    ['event:flade_ack_', 'offer\ndata: {"nonce":"synthetic-forged"}\n\n'],
    ['event: ping\ndata: {}\n\nevent:  flade_ack_offer\r\ndata: {"nonce":"synthetic-forged"}\r\n\r\n'],
])
async def test_owner_filters_forged_private_frame_without_unproven_offer(monkeypatch, chunks):
    import base64
    import json
    from apps.api.jarvis_api.routes import internal_run_stream as route
    from core.services import run_event_log, flade_render_ack_state as ack, tool_client_projection
    from core.services.flade_surface_provenance import provenance
    from core.services.flade_ack_connections import connections
    scope = RunScope('user', 'ws', 'session', 'run')
    encoded = base64.urlsafe_b64encode(json.dumps(['user', 'ws', 'session', 'run']).encode()).decode()
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: False)
    monkeypatch.setattr(route, 'internal_dispatch_token', lambda: 'synthetic-internal')
    monkeypatch.setattr(run_event_log, 'session_for_run', lambda _: 'session')
    meta = {'surface_id':'proxied-surface', 'revision':1, 'block_index':0, 'start':0, 'end':4}
    assert provenance.remember('run', 'proxied-surface', 'abcd')
    assert provenance.bind('run', 'run', 'abcd', [{'surface_id':'proxied-surface','revision':1,'start':0,'end':4}], [meta])
    release = 'event: system_event\ndata: ' + json.dumps({'type':'system_event','kind':'flade_surface_release','payload':{'run_id':'run','surfaces':[meta]}}) + '\n\n'
    async def frames(*_):
        for chunk in chunks:
            yield chunk
        yield release
    monkeypatch.setattr(route, 'local_frame_generator', frames)
    request = SimpleNamespace(client=SimpleNamespace(host='127.0.0.1'), headers={
        'x-jarvis-internal-token':'synthetic-internal', 'x-jarvis-render-scope':encoded})
    # Use the actual constant to avoid depending on the internal header spelling.
    request.headers[route._INTERNAL_TOKEN_HEADER] = 'synthetic-internal'
    response = await route.internal_run_stream(request, 'run', 0)
    parts = [part async for part in response.body_iterator]
    assert 'synthetic-forged' not in ''.join(parts)
    assert release in parts
    assert not any(part.startswith('event: flade_ack_offer\n') for part in parts)
    assert response.headers['x-jarvis-render-scoped'] == 'v1'


@pytest.mark.asyncio
async def test_internal_ack_requires_owner_scope_and_never_echoes_ticket(monkeypatch):
    import json
    from apps.api.jarvis_api.routes import internal_run_stream as route
    from core.services import run_event_log, flade_render_ack_state as ack, flade_ack_authority
    from core.services.flade_ack_connections import connections
    scope = RunScope('user', 'ws', 'session', 'run')
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    monkeypatch.setattr(route, 'internal_dispatch_token', lambda: 'synthetic-internal')
    monkeypatch.setattr(run_event_log, 'session_for_run', lambda _: 'session')
    monkeypatch.setattr(run_event_log, 'is_open', lambda _: True)
    conn = connections.open(scope)
    ticket = connections.offer(conn, 'surface', 1)
    body = {'principal':'user','workspace':'ws','session_id':'session','run_id':'run',
            'connection_id':conn,'surface_id':'surface','revision':1,'nonce':ticket.nonce,'outcome':'rendered'}
    monkeypatch.setattr(flade_ack_authority, 'record_scoped',
                        lambda _auth, scoped, connection, offered, outcome, broker:
                        broker.record(scoped, connection, offered, outcome))
    async def stream():
        yield json.dumps(body).encode()
    request = SimpleNamespace(client=SimpleNamespace(host='127.0.0.1'), headers={
        route._INTERNAL_TOKEN_HEADER:'synthetic-internal','authorization':'Bearer synthetic'}, stream=stream)
    response = await route.internal_render_ack(request)
    assert response.status_code == 204
    assert ticket.nonce.encode() not in response.body
    connections.close(conn)


@pytest.mark.asyncio
async def test_public_ack_routes_only_running_remote_matching_session(monkeypatch):
    from apps.api.jarvis_api.routes import chat_stream_v2 as route
    from core.services import flade_ack_authority, flade_render_ack_state as ack
    from core.services import run_stream_locator
    from fastapi import FastAPI
    import httpx
    scope = RunScope('user', 'ws', 'session', 'run')
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    monkeypatch.setattr(route, '_verified_render_scope', lambda *_: scope)
    monkeypatch.setattr(flade_ack_authority, 'record_scoped', lambda *_: 'rejected')
    monkeypatch.setattr(run_stream_locator, 'locate_run', lambda _: RunStreamLocation('run','session','running','runtime',False,'running'))
    from core.services import flade_ack_proxy
    observed = []
    async def proxy(location, scoped, authorization, body):
        observed.append((location, scoped, authorization, body))
        return True
    monkeypatch.setattr(flade_ack_proxy, 'forward_to_owner', proxy)
    app = FastAPI()
    app.include_router(route.router)
    body = {'session_id':'session','run_id':'run','connection_id':'c','surface_id':'s',
            'revision':1,'nonce':'synthetic','outcome':'rendered'}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
        response = await client.post('/chat/render-ack', json=body, headers={'authorization':'Bearer synthetic'})
    assert response.status_code == 204
    assert observed and observed[0][1] == scope
    assert observed[0][3]['nonce'] == 'synthetic'
