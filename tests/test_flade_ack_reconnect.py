import asyncio
from types import SimpleNamespace

import pytest
from fastapi.responses import StreamingResponse

from core.services.run_stream_locator import RunStreamLocation


@pytest.mark.parametrize('local', [True, False])
def test_reconnect_wraps_projected_local_and_proxy_frames(monkeypatch, local):
    from apps.api.jarvis_api.routes import chat_run_streams as route, chat_stream_v2
    from core.services import run_event_log as rel
    location = RunStreamLocation('run', 'session', 'running', 'runtime', local, 'running')
    rel.create('run', 'session')
    monkeypatch.setattr(route, 'kraev_adgang', lambda _: None)
    observed = []
    request = SimpleNamespace(headers={'X-Jarvis-Render-Ack': 'v1'})
    async def frames(*_args):
        yield 'event: ping\ndata: {"type":"ping"}\n\n'
    async def proxy(*_args, render_scope=None):
        return StreamingResponse(frames())
    monkeypatch.setattr(route, 'local_frame_generator', frames)
    monkeypatch.setattr(route, 'proxy_owner_stream', proxy)
    def wrapped(source, req, session, run, **kwargs):
        observed.append((req, session, run))
        return source
    monkeypatch.setattr(chat_stream_v2, '_render_offer_stream', wrapped)
    async def run():
        response = await route.subscribe_authorized(location, 0, request)
        return [part async for part in response.body_iterator]
    result = asyncio.run(run())
    assert observed == [(request, 'session', 'run')]
    assert result == ['event: ping\ndata: {"type":"ping"}\n\n']


@pytest.mark.asyncio
@pytest.mark.parametrize('local', [True, False])
async def test_reconnect_without_terminal_authority_does_not_issue_offer(monkeypatch, local):
    import json
    from apps.api.jarvis_api.routes import chat_run_streams as route, chat_stream_v2
    from apps.api.jarvis_api.routes import chat_session_view
    from core.identity import workspace_context
    from core.services import flade_render_ack_state as ack
    from core.services.flade_ack_connections import AckConnections
    from core.services.flade_surface_provenance import provenance

    location = RunStreamLocation('run', 'session', 'running', 'runtime', local, 'running')
    release = 'event: system_event\ndata: ' + json.dumps({'type':'system_event', 'kind':'flade_surface_release', 'payload': {
        'run_id':'run', 'surfaces':[{'surface_id':'surface', 'revision':1, 'block_index':0, 'start':0, 'end':4}]}}) + '\n\n'
    async def frames(*_args):
        yield release
    async def proxy(*_args, render_scope=None):
        if render_scope is not None:
            from apps.api.jarvis_api.routes.flade_ack_stream import with_private_offers
            return StreamingResponse(with_private_offers(frames(), render_scope, broker))
        return StreamingResponse(frames())
    monkeypatch.setattr(route, 'local_frame_generator', frames)
    monkeypatch.setattr(route, 'proxy_owner_stream', proxy)
    monkeypatch.setattr(route, 'kraev_adgang', lambda _: None)
    monkeypatch.setattr(chat_session_view, 'kraev_adgang', lambda _: None)
    monkeypatch.setattr(workspace_context, 'current_user_id', lambda: 'user')
    monkeypatch.setattr(workspace_context, 'current_workspace_name', lambda: 'ws')
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    broker = AckConnections()
    surface = {'surface_id':'surface', 'revision':1, 'block_index':0, 'start':0, 'end':4}
    assert provenance.remember('run', 'surface', 'abcd')
    assert provenance.bind('run', 'run', 'abcd', [{'surface_id':'surface', 'revision':1, 'start':0, 'end':4}], [surface])
    monkeypatch.setattr(chat_stream_v2, '_render_ack_connections', broker)
    request = SimpleNamespace(headers={'X-Jarvis-Render-Ack':'v1'}, state=SimpleNamespace(
        jarvis_user_id='user', jarvis_token_metadata={'status':'verified', 'principal':'user'}))
    response = await route.subscribe_authorized(location, 0, request)
    stream = response.body_iterator
    assert [frame async for frame in stream] == [release]
