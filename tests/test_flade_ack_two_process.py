"""Synthetic two-process owner/proxy acknowledgement; no real providers."""
import asyncio
import json
import multiprocessing
import socket

import httpx
import pytest
from core.services.canonical_token_authority import active_generation
from fastapi import FastAPI


@pytest.fixture(autouse=True)
def headless_server_keys(monkeypatch):
    """Model the server store explicitly; never borrow the desktop OS keyring."""
    from core.services import keyring_store
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)


def _serve(listener, ready, session, scope_fields):
    import uvicorn
    from apps.api.jarvis_api.routes.internal_run_stream import router
    from core.services import run_event_log, flade_render_ack_state as ack, tool_client_projection, jarvisx_bridge
    from core.services.flade_surface_provenance import provenance
    from core.services.flade_ack_connections import connections
    from core.services.flade_render_ack_state import RunScope
    from apps.api.jarvis_api.routes import internal_run_stream

    ack.enabled = lambda: True
    tool_client_projection._enabled = lambda: False
    jarvisx_bridge.internal_dispatch_token = lambda: 'synthetic-only-internal-token'
    internal_run_stream.internal_dispatch_token = lambda: 'synthetic-only-internal-token'
    scope = RunScope(*scope_fields)
    from core.services.flade_terminal_provenance import origin, register_detached
    register_detached(origin(scope.run, session, object(), producer_run=scope.run))
    # Siden 92b3828f6 er en release kun synlig hvis den er skrevet durabelt, og
    # det kræver den in-flight-post som et rigtigt run får ved start.
    from core.services import in_flight_runs
    in_flight_runs.mark_started(run_id=scope.run, session_id=session, user_message='synthetic')
    run_event_log.create(scope.run, session)
    run_event_log.create('preoffer', session)
    run_event_log.append('preoffer', 'event: content_block_delta\ndata: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"before"}}\n\n')
    meta = {'surface_id':'surface', 'revision':1, 'block_index':0, 'start':0, 'end':4}
    assert provenance.remember(scope.run, 'surface', 'abcd')
    assert provenance.bind(scope.run, scope.run, 'abcd', [{'surface_id':'surface','revision':1,'start':0,'end':4}], [meta])
    event = {'type':'system_event','kind':'flade_surface_release','payload':{'run_id':scope.run,'surfaces':[meta]}}
    run_event_log.append(scope.run, 'event: system_event\ndata: ' + json.dumps(event) + '\n\n')
    app = FastAPI()
    app.include_router(router)
    @app.on_event('startup')
    async def started():
        ready.set()
    @app.get('/fixture/claim')
    def claim():
        return {'claimed': connections.consume_failure(scope, {'surface'}) == 'surface'}
    @app.get('/fixture/connections')
    def count_connections():
        with connections._lock:
            return {'count': len(connections._connections)}
    uvicorn.Server(uvicorn.Config(app, log_level='critical', access_log=False, lifespan='on')).run(sockets=[listener])


async def _next_offer(response):
    data = ''
    iterator = response.body_iterator.__aiter__()
    while True:
        part = await asyncio.wait_for(anext(iterator), 3)
        data += part.decode() if isinstance(part, bytes) else part
        while '\n\n' in data:
            frame, data = data.split('\n\n', 1)
            if frame.startswith('event: flade_ack_offer\n'):
                return json.loads(next(line[6:] for line in frame.splitlines() if line.startswith('data: ')))


@pytest.mark.asyncio
async def test_two_process_private_offer_ack_and_restart_fail_closed(isolated_runtime, monkeypatch):
    from core.identity import user_db, users, workspace_context
    from core.runtime.jarvisx_auth import issue_token
    from core.services.chat_sessions import create_chat_session
    from core.services.flade_render_ack_state import RunScope
    from core.services.run_stream_locator import RunStreamLocation
    from core.services.run_stream_proxy import proxy_owner_stream
    from core.services.flade_ack_proxy import forward_to_owner
    from core.services import jarvisx_bridge
    from core.runtime import db_core

    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    user = user_db.create_user(email='cross@example.test', name='render', password='synthetic-password')
    uid, workspace = user['user_id'], user['workspace']
    users.add_user(discord_id=uid, name='render', workspace=workspace)
    ctx = workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member')
    try:
        sid = create_chat_session(title='render')['id']
    finally:
        workspace_context.reset_context(ctx)
    authorization = 'Bearer ' + issue_token(user_id=uid, role='member', canonical_generation=active_generation(uid))['token']
    revoked_token = issue_token(user_id=uid, role='member', canonical_generation=active_generation(uid))
    scope = RunScope(uid, workspace, sid, 'run')
    location = RunStreamLocation('run', sid, 'running', 'runtime', False, 'running')
    listener = socket.socket()
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(('127.0.0.1', 0))
    listener.listen(100)
    port = listener.getsockname()[1]
    monkeypatch.setattr(jarvisx_bridge, '_port_for_process', lambda _: port)
    monkeypatch.setattr(jarvisx_bridge, 'internal_dispatch_token', lambda: 'synthetic-only-internal-token')
    ready = multiprocessing.Event()
    proc = multiprocessing.Process(target=_serve, args=(listener, ready, sid, (uid, workspace, sid, 'run')))
    proc.start()
    listener.close()
    try:
        assert await asyncio.to_thread(ready.wait, 5)
        early_scope = RunScope(uid, workspace, sid, 'preoffer')
        early_location = RunStreamLocation('preoffer', sid, 'running', 'runtime', False, 'running')
        early = await proxy_owner_stream(early_location, 0, render_scope=early_scope)
        initial = await asyncio.wait_for(anext(early.body_iterator.__aiter__()), 3)
        initial_text = initial.decode() if isinstance(initial, bytes) else initial
        assert 'flade_ack_offer' not in initial_text
        await early.body_iterator.aclose()
        async with httpx.AsyncClient(trust_env=False) as client:
            for _ in range(40):
                remaining = (await client.get(f'http://127.0.0.1:{port}/fixture/connections')).json()['count']
                if not remaining:
                    break
                await asyncio.sleep(.05)
            assert remaining == 0
        first = await proxy_owner_stream(location, 0, render_scope=scope)
        second = await proxy_owner_stream(location, 0, render_scope=scope)
        offer_a, offer_b = await _next_offer(first), await _next_offer(second)
        assert offer_a['connection_id'] != offer_b['connection_id']
        def body(offer, outcome):
            return {k:offer[k] for k in ('session_id','run_id','connection_id','surface_id','revision','nonce')} | {'outcome':outcome}
        wrong = body(offer_a, 'render_failed') | {'nonce':offer_b['nonce']}
        assert not await forward_to_owner(location, scope, authorization, wrong)
        assert not await forward_to_owner(location, scope, 'Bearer synthetic-invalid', body(offer_a, 'render_failed'))
        with db_core.connect() as conn:
            conn.execute('INSERT OR REPLACE INTO runtime_state_kv (key,value_json,updated_at) VALUES (?,?,?)',
                         (user_db._REVOKED_KEY, json.dumps([revoked_token['jti']]), 'synthetic'))
        assert not await forward_to_owner(location, scope, 'Bearer ' + revoked_token['token'], body(offer_a, 'render_failed'))
        assert await forward_to_owner(location, scope, authorization, body(offer_a, 'render_failed'))
        async with httpx.AsyncClient(trust_env=False) as client:
            claimed = await client.get(f'http://127.0.0.1:{port}/fixture/claim')
        assert claimed.json() == {'claimed': True}
        assert await forward_to_owner(location, scope, authorization, body(offer_b, 'rendered'))
        await first.body_iterator.aclose()
        await second.body_iterator.aclose()
        async with httpx.AsyncClient(trust_env=False) as client:
            for _ in range(40):
                remaining = (await client.get(f'http://127.0.0.1:{port}/fixture/connections')).json()['count']
                if not remaining:
                    break
                await asyncio.sleep(.05)
            assert remaining == 0
        assert not await forward_to_owner(location, scope, authorization, body(offer_a, 'render_failed'))
        proc.terminate()
        await asyncio.to_thread(proc.join, 3)
        assert not await forward_to_owner(location, scope, authorization, body(offer_a, 'render_failed'))
        restarted_listener = socket.socket()
        restarted_listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        restarted_listener.bind(('127.0.0.1', port))
        restarted_listener.listen(100)
        ready = multiprocessing.Event()
        proc = multiprocessing.Process(target=_serve, args=(restarted_listener, ready, sid, (uid, workspace, sid, 'run')))
        proc.start()
        restarted_listener.close()
        assert await asyncio.to_thread(ready.wait, 5)
        assert not await forward_to_owner(location, scope, authorization, body(offer_a, 'render_failed'))
        fresh_stream = await proxy_owner_stream(location, 0, render_scope=scope)
        fresh_offer = await _next_offer(fresh_stream)
        assert await forward_to_owner(location, scope, authorization, body(fresh_offer, 'rendered'))
        await fresh_stream.body_iterator.aclose()
    finally:
        if proc.is_alive():
            proc.terminate()
            await asyncio.to_thread(proc.join, 3)


def _serve_live(listener, ready, release_provider, session, uid, workspace, run_id, projection, alias, location_surface=False):
    import asyncio
    import uvicorn
    from apps.api.jarvis_api.routes.internal_run_stream import router
    from core.identity.workspace_context import set_context, reset_context
    from core.services import run_event_log, flade_render_ack_state as ack, tool_client_projection, jarvisx_bridge
    from core.services import visible_runs as vr
    from core.services.visible_runs_sse_v2 import translate_to_v2
    from core.services.visible_model_types import VisibleModelDelta, VisibleModelResult, VisibleModelStreamDone
    from apps.api.jarvis_api.routes import internal_run_stream

    ack.enabled = lambda: True
    tool_client_projection._enabled = lambda: projection
    jarvisx_bridge.internal_dispatch_token = lambda: 'synthetic-only-internal-token'
    internal_run_stream.internal_dispatch_token = lambda: 'synthetic-only-internal-token'
    surface = '```jarvis-ui\n{"type":"stats","title":"Måling","items":[{"label":"Tal","value":"42"}]}\n```'
    if location_surface:
        surface = '```jarvis-ui\n{"type":"location","title":"Sted","address":"Torvet 4","latitude":55.1,"longitude":12.1}\n```'
    def provider(**_):
        yield VisibleModelDelta(surface)
        release_provider.wait(8)
        yield VisibleModelStreamDone(VisibleModelResult(surface, 3, 2, 0))
    vr.stream_visible_model = provider
    log_id = 'detached-' + run_id if alias else run_id
    run_event_log.create(log_id, session)
    if alias:
        run_event_log.alias(run_id, log_id)
    from core.services.flade_terminal_provenance import origin, register_detached
    terminal_origin = origin(run_id, session, object(), producer_run=run_id)
    register_detached(terminal_origin)
    app = FastAPI()
    app.include_router(router)
    @app.post('/fixture-final-checkpoint')
    async def fixture_final_checkpoint(body: dict):
        from core.services.flade_ack_connections import connections
        from core.services.flade_render_ack_state import RunScope
        connections.consume_failure(RunScope(uid, workspace, session, run_id), {body['surface_id']}, final=True)
        return {'ok': True}
    async def produce():
        token = set_context(workspace_name=workspace, user_id=uid, role='member')
        try:
            run = vr.VisibleRun(run_id=run_id, session_id=session, user_id=uid, lane='primary',
                                provider='deepseek', model='synthetic', user_message='task')
            async for frame in translate_to_v2(vr._stream_visible_run(run), run_id=run_id, session_id=session, terminal_origin=terminal_origin):
                run_event_log.append(log_id, frame)
        finally:
            run_event_log.mark_done(log_id)
            reset_context(token)
    @app.on_event('startup')
    async def started():
        asyncio.create_task(produce())
        ready.set()
    uvicorn.Server(uvicorn.Config(app, log_level='critical', access_log=False, lifespan='on')).run(sockets=[listener])


@pytest.mark.parametrize('projection', [False, True])
@pytest.mark.parametrize('alias', [False, True])
@pytest.mark.parametrize('late_mode', ['active', 'legacy', 'shadow', 'ledger', 'pending', 'location'])
@pytest.mark.asyncio
async def test_real_gate_cross_process_failure_stream_matches_sqlite_reload(isolated_runtime, monkeypatch, projection, alias, late_mode):
    from core.identity import user_db, users, workspace_context
    from core.runtime.jarvisx_auth import issue_token
    from core.services import chat_sessions, visible_runs as vr, visible_runs_outcomes
    from core.services.flade_render_ack_state import RunScope
    from core.services.run_stream_locator import RunStreamLocation
    from core.services.run_stream_proxy import proxy_owner_stream
    from core.services.flade_ack_proxy import forward_to_owner
    from core.services import jarvisx_bridge
    from core.runtime import db_core
    import sqlite3

    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    user = user_db.create_user(email='cross-real@example.test', name='render', password='synthetic-password')
    uid, workspace = user['user_id'], user['workspace']
    users.add_user(discord_id=uid, name='render', workspace=workspace)
    ctx = workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member')
    try:
        sid = chat_sessions.create_chat_session(title='render')['id']
    finally:
        workspace_context.reset_context(ctx)
    authorization = 'Bearer ' + issue_token(user_id=uid, role='member', canonical_generation=active_generation(uid))['token']
    if late_mode in {'shadow', 'ledger'}:
        from core.runtime import db_session_ledger
        assert db_session_ledger.advance_storage_mode(sid, to='shadow')
        if late_mode == 'ledger':
            assert db_session_ledger.advance_storage_mode(sid, to='ledger')
    monkeypatch.setattr(vr, '_visible_run_cancelled', lambda _: False)
    monkeypatch.setattr(vr, '_build_visible_input', lambda *a, **k: [{'role':'user','content':'task'}])
    monkeypatch.setattr(vr, '_persist_session_assistant_message', visible_runs_outcomes._persist_session_assistant_message)
    monkeypatch.setattr(vr, 'append_chat_message', chat_sessions.append_chat_message)
    monkeypatch.setattr(vr.event_bus, 'publish', lambda *a, **k: None)
    monkeypatch.setattr('core.costing.ledger.record_cost', lambda **kw: None)
    for name in ('_run_memory_postprocess', '_track_runtime_candidates', 'write_private_terminal_layers', '_update_cognitive_systems_async'):
        monkeypatch.setattr(vr, name, lambda *a, **k: None)
    monkeypatch.setattr('core.runtime.process_lifecycle.lukker_ned', lambda: False)
    monkeypatch.setattr('core.services.hollow_promise_guard.hollow_promise_guard_enabled', lambda: False)
    monkeypatch.setattr('core.services.repetition_guard.should_nudge', lambda *a, **k: False)
    monkeypatch.setattr('core.services.suggest_standing_guard.suggest_standing_guard_enabled', lambda: False)
    monkeypatch.setattr('core.services.lifecycle_hooks.hooks_for', lambda *a, **k: [])
    monkeypatch.setattr('core.services.inner_voice_shadow._persist', lambda *a, **k: None)
    monkeypatch.setattr('core.services.structured_content_flag.structured_content_v2_enabled', lambda: True)
    async def no_background(*a, **k): return None
    monkeypatch.setattr('core.services.background_resume.poll_async', no_background)
    run_id = 'visible-' + 'e' * 32
    scope = RunScope(uid, workspace, sid, run_id)
    location = RunStreamLocation(run_id, sid, 'running', 'runtime', False, 'running')
    listener = socket.socket()
    listener.bind(('127.0.0.1', 0))
    listener.listen(100)
    port = listener.getsockname()[1]
    monkeypatch.setattr(jarvisx_bridge, '_port_for_process', lambda _: port)
    monkeypatch.setattr(jarvisx_bridge, 'internal_dispatch_token', lambda: 'synthetic-only-internal-token')
    ready, release_provider = multiprocessing.Event(), multiprocessing.Event()
    proc = multiprocessing.Process(target=_serve_live, args=(listener, ready, release_provider, sid, uid, workspace, run_id, projection, alias, late_mode == 'location'))
    proc.start()
    listener.close()
    try:
        assert await asyncio.to_thread(ready.wait, 5)
        stream = await proxy_owner_stream(location, 0, render_scope=scope)
        wire = ''
        iterator = stream.body_iterator.__aiter__()
        offer = None
        while offer is None:
            part = await asyncio.wait_for(anext(iterator), 6)
            wire += part.decode() if isinstance(part, bytes) else part
            for frame in wire.split('\n\n'):
                if frame.startswith('event: flade_ack_offer\n'):
                    offer = json.loads(next(line[6:] for line in frame.splitlines() if line.startswith('data: ')))
                    break
        body = {k:offer[k] for k in ('session_id','run_id','connection_id','surface_id','revision','nonce')} | {'outcome':'render_failed'}
        if late_mode == 'active':
            assert await forward_to_owner(location, scope, authorization, body)
        elif late_mode == 'pending':
            async with httpx.AsyncClient() as client:
                assert (await client.post(f'http://127.0.0.1:{port}/fixture-final-checkpoint', json={'surface_id':body['surface_id']})).status_code == 200
            assert await forward_to_owner(location, scope, authorization, body) == 'pending_terminal'
        release_provider.set()
        async for part in iterator:
            wire += part.decode() if isinstance(part, bytes) else part
        events = [json.loads(next(line[6:] for line in frame.splitlines() if line.startswith('data: ')))
                  for frame in wire.split('\n\n') if frame.startswith(('event: content_block_delta\n', 'event: message_stop\n'))]
        text = ''.join(e['delta']['text'] for e in events if e['type'] == 'content_block_delta' and e['delta']['type'] == 'text_delta')
        if late_mode == 'active':
            assert text.count('Fladens visning kan ikke bekræftes.') == 1
            assert 'Data fra fladen:' not in text
        else:
            assert 'Fladens visning kan ikke bekræftes.' not in text
        assert sum(e['type'] == 'message_stop' for e in events) == 1
        if late_mode == 'active':
            assert not await forward_to_owner(location, scope, authorization, body)
            from core.services.flade_render_ack_state import Ticket
            from core.services.flade_late_tickets import lookup_locked
            import time
            with sqlite3.connect(str(db_core.DB_PATH)) as check:
                assert lookup_locked(check, scope, body['connection_id'], Ticket(body['surface_id'], body['revision'], body['nonce']), now=time.time()) is None
        else:
            # Kill the actual producer process; the public authenticated
            # route must recover exclusively from durable scoped evidence.
            proc.terminate()
            await asyncio.to_thread(proc.join, 3)
            from core.services.flade_late_tickets import lookup_evidence_locked
            from core.services.flade_render_ack_state import Ticket
            from core.services.flade_late_followup import _projected_facts
            import time
            with sqlite3.connect(str(db_core.DB_PATH)) as check:
                evidence = lookup_evidence_locked(check, scope, body['connection_id'], Ticket(body['surface_id'], body['revision'], body['nonce']), now=time.time())
            assert evidence is not None, 'terminal evidence missing'
            with sqlite3.connect(str(db_core.DB_PATH)) as check:
                stored_rows = check.execute('SELECT run_id,LENGTH(content),encrypted FROM chat_messages WHERE session_id=?', (sid,)).fetchall()
            assert _projected_facts(scope, *evidence) is not None, f'persisted exact surface missing: {stored_rows!r}'
            from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
            from apps.api.jarvis_api.routes.chat_stream_v2 import router as public_router
            from core.services import flade_render_ack_state as ack
            monkeypatch.setattr(ack, 'enabled', lambda: True)
            app = FastAPI()
            app.middleware('http')(jarvisx_user_routing_middleware)
            app.include_router(public_router)
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url='http://test') as client:
                headers = {'Authorization': authorization}
                if late_mode == 'ledger':
                    assert (await client.post('/chat/render-ack', headers=headers, json=body)).status_code == 503
                    assert (await client.post('/chat/render-ack', headers=headers, json=body)).status_code == 503
                    with sqlite3.connect(str(db_core.DB_PATH)) as check:
                        assert check.execute('SELECT COUNT(*) FROM chat_messages WHERE session_id=?', (sid,)).fetchone()[0] == 1
                        assert check.execute('SELECT followup_id FROM flade_late_tickets WHERE session_id=?', (sid,)).fetchone()[0] == ''
                    return
                assert (await client.post('/chat/render-ack', headers=headers, json=body)).status_code == 204
                assert (await client.post('/chat/render-ack', headers=headers, json=body)).status_code == 204
        with sqlite3.connect(str(db_core.DB_PATH)) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute('SELECT content, content_json, user_id FROM chat_messages WHERE session_id=? AND role=? ORDER BY id', (sid, 'assistant')).fetchall()
        assert len(rows) == (1 if late_mode == 'active' else 2)
        from core.services.chat_crypto import dekrypter_sessionsraekker
        restored = dekrypter_sessionsraekker([dict(row) for row in rows], sid)
        assert restored[0]['content'] == text
        assert ''.join(b.get('text','') for b in json.loads(restored[0]['content_json']) if b.get('type') == 'text') == text
        if late_mode != 'active':
            assert 'Fladen kunne ikke tegnes i den tilsluttede klient.' in restored[1]['content']
            if late_mode == 'location':
                assert 'Sted\nTorvet 4\nKortet kan ikke åbnes her.' in restored[1]['content']
                assert '55.1' not in restored[1]['content'] and '12.1' not in restored[1]['content']
            else:
                assert 'Måling\n- Tal: 42' in restored[1]['content']
    finally:
        release_provider.set()
        proc.terminate()
        await asyncio.to_thread(proc.join, 3)
