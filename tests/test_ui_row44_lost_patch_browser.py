"""Lost patch recovery through the real relay, SSE, Desk and persisted chat route."""
from __future__ import annotations

import asyncio
from urllib.parse import urlencode

import pytest
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from tests.test_ui_fallback_og_hul_e2e import _rettelse
from tests.test_ui_row53_historical_vs_live_browser import (
    _sse, _start_uvicorn, _stop_uvicorn, browser, vite_url,
)


@pytest.mark.parametrize('scenario', ['relay_gap', 'projection_omitted'])
def test_lost_patch_resync_in_chromium(isolated_runtime, monkeypatch, vite_url, browser, scenario):
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes.chat import router as chat_router
    from core.identity import user_db
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime import db_core
    from core.runtime.jarvisx_auth import issue_token
    from core.services import chat_sessions, run_event_log, tool_client_projection
    from core.services.projected_sse_output import project_sse_stream
    from core.services.run_stream_proxy import local_frame_generator

    monkeypatch.setenv('JARVISX_AUTH_REQUIRED', '1')
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'a' * 64)  # pragma: allowlist secret
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: True)
    db_core.set_runtime_state_value('chat_crypto_v2_write_pilot', True)
    user = user_db.create_user(email='row44@example.test', name='R44', password='password123')  # pragma: allowlist secret
    scope = dict(user_id=user['user_id'], workspace_name=user['workspace'], role='member')
    token = issue_token(user_id=user['user_id'], role='member')['token']
    context = set_context(**scope)
    try:
        sid = chat_sessions.create_chat_session(title='Row 44')['id']
        chat_sessions.append_chat_message(session_id=sid, role='user', content='BEFORE-44',
                                          user_id=user['user_id'], workspace_name=user['workspace'])
    finally:
        reset_context(context)

    run = 'visible-' + ('4' if scenario == 'relay_gap' else '5') * 32
    snapshot = 'RECOVERED-SNAPSHOT-44-' + scenario
    history_statuses = []
    wire = []
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.add_middleware(CORSMiddleware, allow_origins=['*'], allow_methods=['*'],
                       allow_headers=['*'], expose_headers=['etag'])
    app.include_router(chat_router)

    @app.middleware('http')
    async def observe_history(request: Request, call_next):
        response = await call_next(request)
        if request.method == 'GET' and request.url.path == f'/chat/sessions/{sid}':
            history_statuses.append(response.status_code)
        return response

    @app.post('/chat/stream/v2')
    async def replay(request: Request):
        assert (await request.json())['session_id'] == sid
        context = set_context(**scope)
        try:
            chat_sessions.append_chat_message(session_id=sid, role='assistant', content=snapshot,
                                              user_id=user['user_id'], workspace_name=user['workspace'], run_id=run)
        finally:
            reset_context(context)
        run_event_log.create(run, sid)
        if scenario == 'relay_gap':
            # Shrink the ring, exercising actual eviction via append().
            monkeypatch.setattr(run_event_log, '_MAX_FRAMES', 2)
            monkeypatch.setattr(run_event_log, '_ROLL_CHUNK', 1)
        assert run_event_log.append(run, _rettelse(run, 'lost-surface'))
        if scenario == 'relay_gap':
            assert run_event_log.append(run, _sse('content_block_stop', {'type': 'content_block_stop', 'index': 0}))
        assert run_event_log.append(run, _sse('message_stop', {'type': 'message_stop'}))
        assert run_event_log.mark_done(run)

        async def frames():
            async for frame in project_sse_stream(local_frame_generator(run, 0),
                                                  trusted_run_id=run, trusted_session_id=sid):
                wire.append(frame)
                yield frame
                if scenario in frame:
                    # Wait for resync before allowing terminal delivery, so a
                    # fetch at stream completion cannot satisfy the assertion.
                    for _ in range(100):
                        if len(history_statuses) == 2:
                            break
                        await asyncio.sleep(.05)
                    assert history_statuses == [200, 200], 'No snapshot GET before terminal'

        return StreamingResponse(frames(), media_type='text/event-stream')

    server, thread, api_url = _start_uvicorn(app)
    try:
        page = browser.new_page()
        pageerrors: list[str] = []
        page.on('pageerror', lambda err: pageerrors.append(str(err)))
        try:
            query = urlencode(dict(api=api_url, token=token, session=sid))
            page.goto(f'{vite_url}/flade-row44-proeve.html?{query}')
            page.locator('#history').get_by_text('BEFORE-44').wait_for()
            assert history_statuses == [200]
            assert snapshot not in page.locator('#history').inner_text()
            page.get_by_role('button', name='Send').click()
            page.locator('#history').get_by_text(snapshot, exact=True).wait_for(timeout=10000)
            page.locator('main[data-status="done"]').wait_for(timeout=10000)
            assert history_statuses == [200, 200]
            assert scenario in ''.join(wire)
            assert 'scan_correction' not in ''.join(wire)
            assert 'message_stop' in ''.join(wire)
            if scenario == 'relay_gap':
                assert '"resume_idx": 1' in ''.join(wire)
            assert pageerrors == [], f'pageerrors: {pageerrors}'
        finally:
            page.close()
    finally:
        _stop_uvicorn(server, thread)
