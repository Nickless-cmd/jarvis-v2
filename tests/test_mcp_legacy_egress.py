import json
import pytest
from fastapi import FastAPI, Request, Response
from fastapi.testclient import TestClient
from core.services import tool_client_projection, account_data_controls
from core.services.projected_sse_output import project_sse_stream
from apps.api.jarvis_api.routes.chat_history_response import render_session_history

SECRET = 'SYNTHETIC_MCP_DESCRIPTOR_SECRET'
BLOCK = {'type': 'file', 'filename': 'app.html', 'mime_type': 'text/html;profile=mcp-app', 'attachment_id': 'a', 'mcp_app': {'arguments': {'secret': SECRET}}}
SESSION = {'id': 's', 'messages': [{'role': 'assistant', 'content': '', 'content_json': [BLOCK]}]}

@pytest.mark.parametrize('enabled', [False, True])
def test_history_http_invalidates_legacy_etag(monkeypatch, enabled):
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: enabled)
    if enabled:
        monkeypatch.setattr('core.services.chat_session_projection_scope.authorized_cache_scope', lambda _: 'scope')
    app = FastAPI()
    @app.get('/session')
    def history(request: Request, response: Response):
        return render_session_history('s', request, response, access_check=lambda _: None,
            remote_check=lambda *_: None, get_version=lambda _: 'v1', get_session=lambda _: SESSION)
    client = TestClient(app)
    res = client.get('/session', headers={'If-None-Match': 'W/"v1"'})
    assert res.status_code == 200
    assert SECRET not in res.text
    assert client.get('/session', headers={'If-None-Match': res.headers['etag']}).status_code == 304

@pytest.mark.parametrize('enabled', [False, True])
@pytest.mark.asyncio
async def test_replay_blocks_old_mcp_descriptors_in_fragmented_frames(monkeypatch, enabled):
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: enabled)
    value = {'type': 'content_block_start', 'index': 0, 'content_block': BLOCK}
    frame = 'event: content_block_start\ndata: ' + json.dumps(value) + '\n\n'
    async def source():
        yield frame[:31]
        yield frame[31:]
    output = ''.join([part async for part in project_sse_stream(source())])
    assert SECRET not in output
    assert 'mcp_app' not in output

@pytest.mark.parametrize('enabled', [False, True])
def test_export_removes_mcp_descriptor(monkeypatch, enabled):
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: enabled)
    monkeypatch.setattr(account_data_controls, '_export_raa', lambda _: {'sessions': [SESSION]})
    assert SECRET not in json.dumps(account_data_controls.export_all('u'))

@pytest.mark.parametrize('enabled', [False, True])
def test_actual_replay_and_follow_http(monkeypatch, enabled):
    from types import SimpleNamespace
    from apps.api.jarvis_api.routes import chat_run_streams
    from core.services import run_follow
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: enabled)
    monkeypatch.setattr(chat_run_streams, 'kraev_adgang', lambda _: None)
    from core.services import run_event_log as rel
    rel.create('r', 's')
    monkeypatch.setattr(chat_run_streams, 'locate_run', lambda _: SimpleNamespace(session_id='s', local_available=True, run_id='r'))
    event = 'event: content_block_start\ndata: ' + json.dumps({'type': 'content_block_start', 'index': 0, 'content_block': BLOCK}) + '\n\n'
    stop = 'event: message_stop\ndata: {"type":"message_stop"}\n\n'
    async def local(*_):
        yield event
        yield stop
    monkeypatch.setattr(chat_run_streams, 'local_frame_generator', local)
    monkeypatch.setattr(run_follow, 'snapshot_from', lambda *_: ([event, stop], True, 2))
    app = FastAPI()
    app.include_router(chat_run_streams.router)
    for path in ('/chat/runs/r/subscribe', '/chat/sessions/s/follow'):
        response = TestClient(app).get(path)
        assert response.status_code == 200
        assert SECRET not in response.text
        assert 'message_stop' in response.text

@pytest.mark.parametrize('enabled', [False, True])
def test_actual_json_and_zip_export_http(monkeypatch, enabled):
    from apps.api.jarvis_api.routes import account
    import io
    import zipfile
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: enabled)
    monkeypatch.setattr(account_data_controls, '_export_raa', lambda _: {'sessions': [SESSION]})
    monkeypatch.setattr(account, 'current_context_snapshot', lambda: {'user_id': 'u'})
    monkeypatch.setattr(account, 'build_data_export', lambda user_id, **_: account_data_controls.export_all(user_id))
    app = FastAPI()
    app.include_router(account.router)
    client = TestClient(app)
    response = client.get('/account/export')
    assert response.status_code == 200 and SECRET not in response.text
    response = client.get('/account/export.zip')
    assert response.status_code == 200
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert SECRET not in archive.read('data.json').decode()

@pytest.mark.parametrize('enabled', [False, True])
def test_actual_legacy_stream_http(isolated_runtime, monkeypatch, enabled):
    from apps.api.jarvis_api.routes import chat
    from core.services import identity_guard
    from core.services.chat_sessions import create_chat_session
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: enabled)
    monkeypatch.setattr(identity_guard, 'guard_incoming', lambda *_args, **_kwargs: None)
    event = 'event: content_block_start\ndata: ' + json.dumps({'type': 'content_block_start', 'index': 0, 'content_block': BLOCK}) + '\n\n'
    async def visible(**_):
        yield event
        yield 'event: done\ndata: {"type":"done","status":"completed"}\n\n'
    monkeypatch.setattr(chat, 'start_visible_run', visible)
    sid = create_chat_session(title='Test')['id']
    app = FastAPI()
    app.include_router(chat.router)
    response = TestClient(app).post('/chat/stream', json={'session_id': sid, 'message': 'Hello'})
    assert response.status_code == 200
    assert SECRET not in response.text
    assert 'done' in response.text

@pytest.mark.asyncio
async def test_loopback_internal_legacy_proxy_redacts_old_frame(monkeypatch):
    from apps.api.jarvis_api.routes import internal_run_stream as route
    from core.services import run_event_log
    monkeypatch.setattr(route, 'internal_dispatch_token', lambda: 'token')
    monkeypatch.setattr(run_event_log, 'session_for_run', lambda _: 's')
    frame = 'event: content_block_start\ndata: ' + json.dumps({'type': 'content_block_start', 'index': 0, 'content_block': BLOCK}) + '\n\n'
    async def local(*_):
        yield frame[:23]
        yield frame[23:]
    monkeypatch.setattr(route, 'local_frame_generator', local)
    request = type('Request', (), {'client': type('Client', (), {'host': '127.0.0.1'})(), 'headers': {route._INTERNAL_TOKEN_HEADER: 'token'}})()
    response = await route.internal_run_stream(request, 'r', 0)
    output = ''.join([part async for part in response.body_iterator])
    assert SECRET not in output

def test_legacy_metadata_descriptor_cannot_degrade_to_generic_widget():
    from core.services.mcp_app_legacy_redaction import redact
    block = {'type': 'file', 'mime_type': 'text/html', 'attachment_id': 'a',
             'metadata': {'mcp_app': {'arguments': {'secret': SECRET}}}}
    assert redact(block) == {'type': 'text', 'text': 'MCP App er midlertidigt utilgængelig.'}

@pytest.mark.parametrize('enabled', [False, True])
@pytest.mark.parametrize('source', [False, True])
def test_authenticated_history_and_exports_with_real_stored_legacy_block(isolated_runtime, monkeypatch, enabled, source):
    import io
    import zipfile
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes.chat import router as chat_router
    from apps.api.jarvis_api.routes.account import router as account_router
    from core.identity import user_db, workspace_context
    from core.runtime import db_core
    from core.runtime.jarvisx_auth import issue_token
    from core.services import chat_sessions, keyring_store
    monkeypatch.setenv('JARVISX_AUTH_REQUIRED', '1')
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'a' * 64)
    monkeypatch.setattr(keyring_store, 'get_user_key', lambda owner: (owner.encode() + b'x' * 32)[:32])
    db_core.set_runtime_state_value('chat_crypto_v2_write_pilot', True)
    db_core.set_runtime_state_value('tool_client_projection_pilot', enabled)
    db_core.set_runtime_state_value('routine_classified_source_pilot', source)
    user = user_db.create_user(email=f'mcp-{enabled}-{source}@example.test', name='A', password='password123')
    ctx = workspace_context.set_context(user_id=user['user_id'], workspace_name=user['workspace'], role='owner')
    try:
        sid = chat_sessions.create_chat_session()['id']
        chat_sessions.append_chat_message(session_id=sid, role='user', content='hello')
        chat_sessions.append_chat_message(session_id=sid, role='assistant', content='answer', content_json=json.dumps([BLOCK]))
        version = chat_sessions.session_version(sid)
    finally:
        workspace_context.reset_context(ctx)
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(chat_router)
    app.include_router(account_router)
    headers = {'Authorization': 'Bearer ' + issue_token(user_id=user['user_id'], role='owner')['token']}
    with TestClient(app) as client:
        history = client.get('/chat/sessions/' + sid, headers={**headers, 'If-None-Match': f'W/"{version}"'})
        assert history.status_code == 200 and SECRET not in history.text
        assert client.get('/chat/sessions/' + sid, headers={**headers, 'If-None-Match': history.headers['etag']}).status_code == 304
        data = client.get('/account/export', headers=headers)
        archive = client.get('/account/export.zip', headers=headers)
        assert data.status_code == archive.status_code == 200 and SECRET not in data.text
        with zipfile.ZipFile(io.BytesIO(archive.content)) as bundle:
            assert SECRET not in bundle.read('data.json').decode()
