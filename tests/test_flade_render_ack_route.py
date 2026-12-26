"""Authenticated reports require the exact live connection and server offer."""
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
import pytest
from core.services.canonical_token_authority import active_generation

from apps.api.jarvis_api.routes import chat_stream_v2 as route
from core.services import flade_render_ack_state as ack
from core.services.flade_ack_connections import AckConnections


@pytest.fixture(autouse=True)
def headless_server_keys(monkeypatch):
    """Model the server store explicitly; never borrow the desktop OS keyring."""
    from core.services import keyring_store
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)


def test_report_requires_verified_principal_scope_live_nonce_and_enabled_flag(monkeypatch):
    from core.identity import workspace_context
    from core.services import flade_ack_authority
    from apps.api.jarvis_api.routes import chat_session_view
    broker = AckConnections()
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    monkeypatch.setattr(flade_ack_authority, 'record_scoped',
                        lambda _auth, scope, connection, ticket, outcome, broker:
                        broker.record(scope, connection, ticket, outcome))
    monkeypatch.setattr(route, '_render_ack_connections', broker, raising=False)
    monkeypatch.setattr(workspace_context, 'current_user_id', lambda: 'user')
    monkeypatch.setattr(workspace_context, 'current_workspace_name', lambda: 'ws')
    monkeypatch.setattr(chat_session_view, 'kraev_adgang', lambda _: None)
    app = FastAPI()
    @app.middleware('http')
    async def principal(request: Request, call_next):
        request.state.jarvis_user_id = request.headers.get('x-test-user', '')
        request.state.jarvis_token_metadata = {'status': 'verified', 'principal': request.state.jarvis_user_id}
        return await call_next(request)
    app.include_router(route.router)
    client = TestClient(app)
    scope = ack.RunScope('user', 'ws', 'session', 'run')
    connection = broker.open(scope)
    ticket = broker.offer(connection, 'surface-1', 1)
    body = {'session_id': 'session', 'run_id': 'run', 'connection_id': connection,
            'surface_id': ticket.surface_id, 'revision': ticket.revision,
            'nonce': ticket.nonce, 'outcome': 'rendered'}
    assert client.post('/chat/render-ack', json=body).status_code == 401
    assert client.post('/chat/render-ack', json={**body, 'nonce': 'wrong'}, headers={'x-test-user':'user'}).status_code == 404
    assert client.post('/chat/render-ack', json=body, headers={'x-test-user':'foreign'}).status_code == 401
    assert client.post('/chat/render-ack', json=body, headers={'x-test-user':'user'}).status_code == 204
    pending = broker.offer(connection, 'surface-2', 1)
    broker.consume_failure(scope, {'surface-2'}, final=True)
    pending_body = {**body, 'surface_id':pending.surface_id, 'nonce':pending.nonce, 'outcome':'render_failed'}
    assert client.post('/chat/render-ack', json=pending_body, headers={'x-test-user':'user'}).status_code == 425
    assert client.post('/chat/render-ack', json={**pending_body, 'nonce':'wrong'}, headers={'x-test-user':'user'}).status_code == 404
    broker.close(connection)
    assert client.post('/chat/render-ack', json=body, headers={'x-test-user':'user'}).status_code == 404
    monkeypatch.setattr(ack, 'enabled', lambda: False)
    assert client.post('/chat/render-ack', json=body, headers={'x-test-user':'user'}).status_code == 404


def test_stream_offers_require_pilot_capability_and_verified_auth(monkeypatch):
    from types import SimpleNamespace
    from core.identity import workspace_context
    from apps.api.jarvis_api.routes import chat_session_view
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    monkeypatch.setattr(workspace_context, 'current_user_id', lambda: 'user')
    monkeypatch.setattr(workspace_context, 'current_workspace_name', lambda: 'ws')
    monkeypatch.setattr(chat_session_view, 'kraev_adgang', lambda _: None)
    source = object()
    request = SimpleNamespace(headers={'X-Jarvis-Render-Ack': 'v1'}, state=SimpleNamespace(
        jarvis_user_id='user', jarvis_token_metadata={'status':'verified', 'principal':'user'}))
    assert route._render_offer_stream(source, request, 'session', 'run') is not source
    request.state.jarvis_token_metadata = {'status':'unknown'}
    assert route._render_offer_stream(source, request, 'session', 'run') is source
    request.state.jarvis_token_metadata = {'status':'verified', 'principal':'user'}
    request.headers = {}
    assert route._render_offer_stream(source, request, 'session', 'run') is source
    monkeypatch.setattr(ack, 'enabled', lambda: False)
    request.headers = {'X-Jarvis-Render-Ack': 'v1'}
    assert route._render_offer_stream(source, request, 'session', 'run') is source


def test_invalid_report_never_echoes_nonce_in_validation_error(monkeypatch):
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    app = FastAPI()
    app.include_router(route.router)
    client = TestClient(app)
    secret = 'synthetic-only-' + 'x' * 250
    body = {'session_id':'s', 'run_id':'r', 'connection_id':'c', 'surface_id':'id',
            'revision':1, 'nonce':secret, 'outcome':'rendered'}
    response = client.post('/chat/render-ack', json=body)
    assert response.status_code in (400, 401, 413)
    assert secret not in response.text


def test_fresh_revocation_blocks_real_signed_bearer_even_with_stale_auth_cache(isolated_runtime, monkeypatch):
    import json
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from core.identity import user_db, users, workspace_context
    from core.runtime import db_core
    from core.runtime.jarvisx_auth import issue_token
    from core.services.chat_sessions import create_chat_session

    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    broker = AckConnections()
    monkeypatch.setattr(route, '_render_ack_connections', broker)
    # Model the actual revocation cache still reporting an old result.
    monkeypatch.setattr(user_db, 'is_api_key_revoked', lambda _: False)
    user = user_db.create_user(email='render@example.test', name='render', password='synthetic-password')
    uid, workspace = user['user_id'], user['workspace']
    users.add_user(discord_id=uid, name='render', workspace=workspace)
    context_token = workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member')
    try:
        sid = create_chat_session(title='render')['id']
    finally:
        workspace_context.reset_context(context_token)
    signed = issue_token(user_id=uid, role='member', canonical_generation=active_generation(uid))
    headers = {'Authorization': 'Bearer ' + signed['token']}
    scope = ack.RunScope(uid, workspace, sid, 'run')
    connection = broker.open(scope)
    first = broker.offer(connection, 'first', 1)
    second = broker.offer(connection, 'second', 1)
    from core.services.flade_late_tickets import initialize, capture_generation, issue
    initialize()
    stamp = capture_generation(scope)
    assert issue(scope, connection, first, 'a' * 64, expected_generation=stamp)
    assert issue(scope, connection, second, 'b' * 64, expected_generation=stamp)
    def body(ticket):
        return {'session_id':sid, 'run_id':'run', 'connection_id':connection,
                'surface_id':ticket.surface_id, 'revision':1, 'nonce':ticket.nonce, 'outcome':'rendered'}
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(route.router)
    with TestClient(app) as client:
        assert client.post('/chat/render-ack', headers=headers, json=body(first)).status_code == 204
        with db_core.connect() as conn:
            conn.execute('INSERT OR REPLACE INTO runtime_state_kv (key, value_json, updated_at) VALUES (?, ?, ?)',
                         (user_db._REVOKED_KEY, json.dumps([signed['jti']]), 'synthetic'))
        assert client.post('/chat/render-ack', headers=headers, json=body(second)).status_code in (401, 403, 404)
        with db_core.connect() as conn:
            conn.execute('UPDATE runtime_state_kv SET value_json = ? WHERE key = ?', ('{}', user_db._REVOKED_KEY))
        assert client.post('/chat/render-ack', headers=headers, json=body(second)).status_code in (401, 403, 404)
        assert broker.record(scope, connection, second, 'rendered') == 'accepted'


def test_ack_rejects_deleted_account_or_changed_session_owner(isolated_runtime, monkeypatch):
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from core.identity import user_db, users, workspace_context
    from core.runtime import db_core
    from core.runtime.jarvisx_auth import issue_token
    from core.services.chat_sessions import create_chat_session

    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    broker = AckConnections()
    monkeypatch.setattr(route, '_render_ack_connections', broker)
    user = user_db.create_user(email='ack-race@example.test', name='render', password='synthetic-password')
    uid, workspace = user['user_id'], user['workspace']
    users.add_user(discord_id=uid, name='render', workspace=workspace)
    token = workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member')
    try:
        sid = create_chat_session(title='render')['id']
    finally:
        workspace_context.reset_context(token)
    headers = {'Authorization': 'Bearer ' + issue_token(user_id=uid, role='member', canonical_generation=active_generation(uid))['token']}
    scope = ack.RunScope(uid, workspace, sid, 'run')
    connection = broker.open(scope)
    ticket = broker.offer(connection, 'surface', 1)
    body = {'session_id':sid, 'run_id':'run', 'connection_id':connection,
            'surface_id':ticket.surface_id, 'revision':1, 'nonce':ticket.nonce, 'outcome':'rendered'}
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(route.router)
    with TestClient(app) as client:
        with db_core.connect() as conn:
            conn.execute('UPDATE users SET deleted_at=? WHERE user_id=?', ('synthetic', uid))
        assert client.post('/chat/render-ack', headers=headers, json=body).status_code in (401, 403, 404)
        with db_core.connect() as conn:
            conn.execute('UPDATE users SET deleted_at=NULL WHERE user_id=?', (uid,))
            conn.execute('UPDATE chat_sessions SET owner_user_id=? WHERE session_id=?', ('different-owner', sid))
        assert client.post('/chat/render-ack', headers=headers, json=body).status_code in (401, 403, 404)
        assert broker.record(scope, connection, ticket, 'rendered') == 'accepted'


@pytest.mark.asyncio
async def test_busy_authority_work_does_not_block_event_loop(monkeypatch):
    import asyncio
    import time
    import httpx
    from core.services import flade_ack_authority
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    monkeypatch.setattr(route, '_verified_render_scope', lambda *_: ack.RunScope('u', 'w', 's', 'r'))
    def slow(*_):
        time.sleep(.2)
        return 'rejected'
    monkeypatch.setattr(flade_ack_authority, 'record_scoped', slow)
    app = FastAPI()
    app.include_router(route.router)
    body = {'session_id':'s', 'run_id':'r', 'connection_id':'c', 'surface_id':'id',
            'revision':1, 'nonce':'synthetic', 'outcome':'rendered'}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
        request = asyncio.create_task(client.post('/chat/render-ack', json=body))
        await asyncio.sleep(.03)
        assert not request.done()
        assert (await request).status_code == 404


def test_oversized_single_body_chunk_is_rejected(monkeypatch):
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    app = FastAPI()
    app.include_router(route.router)
    with TestClient(app) as client:
        response = client.post('/chat/render-ack', content=b'x' * 200_000)
    assert response.status_code == 413
    assert 'x' * 100 not in response.text


def test_terminal_failure_post_appends_one_scoped_followup(isolated_runtime, monkeypatch):
    import hashlib
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from core.identity import user_db, users, workspace_context
    from core.runtime.jarvisx_auth import issue_token
    from core.services import chat_sessions
    from core.services.flade_late_tickets import capture_generation, initialize, issue, finish

    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    user = user_db.create_user(email='late-http@example.test', name='render', password='synthetic-password')
    uid, workspace = user['user_id'], user['workspace']
    users.add_user(discord_id=uid, name='render', workspace=workspace)
    context = workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member')
    try:
        sid = chat_sessions.create_chat_session(title='Synthetic')['id']
        surface = '```jarvis-ui\n{"type":"stats","items":[{"label":"Tal","value":"42"}]}\n```'
        chat_sessions.append_chat_message(session_id=sid, role='assistant', content=surface, run_id='run')
    finally:
        workspace_context.reset_context(context)
    scope = ack.RunScope(uid, workspace, sid, 'run')
    broker = AckConnections()
    monkeypatch.setattr(route, '_render_ack_connections', broker)
    connection = broker.open(scope)
    ticket = broker.offer(connection, 'surface', 1)
    initialize()
    assert issue(scope, connection, ticket, hashlib.sha256(surface.encode()).hexdigest(), expected_generation=capture_generation(scope))
    body = {'session_id':sid, 'run_id':'run', 'connection_id':connection, 'surface_id':'surface',
            'revision':1, 'nonce':ticket.nonce, 'outcome':'render_failed'}
    headers = {'Authorization': 'Bearer ' + issue_token(user_id=uid, role='member', canonical_generation=active_generation(uid))['token']}
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(route.router)
    with TestClient(app) as client:
        assert broker.consume_failure(scope, {'surface'}, final=True) is None
        assert client.post('/chat/render-ack', headers=headers, json=body).status_code == 425
        assert finish(scope, connection, terminal=True)
        broker.close(connection)
        assert client.post('/chat/render-ack', headers=headers, json=body).status_code == 204
        assert client.post('/chat/render-ack', headers=headers, json=body).status_code == 204
    # Route mounting varies by app; verify the authoritative session directly.
    context = workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member')
    try:
        session = chat_sessions.get_chat_session(sid)
        assert len(session['messages']) == 2
        assert '- Tal: 42' in session['messages'][-1]['content']
    finally:
        workspace_context.reset_context(context)


def test_duplicate_http_ack_is_idempotent_and_does_not_change_outcome(monkeypatch):
    """Matrix 28 (HTTP-niveau): identisk gentagelse -> samme 204, ingen ændret udfald."""
    from core.identity import workspace_context
    from core.services import flade_ack_authority
    from apps.api.jarvis_api.routes import chat_session_view
    broker = AckConnections()
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    monkeypatch.setattr(flade_ack_authority, 'record_scoped',
                        lambda _auth, scope, connection, ticket, outcome, broker:
                        broker.record(scope, connection, ticket, outcome))
    monkeypatch.setattr(route, '_render_ack_connections', broker, raising=False)
    monkeypatch.setattr(workspace_context, 'current_user_id', lambda: 'user')
    monkeypatch.setattr(workspace_context, 'current_workspace_name', lambda: 'ws')
    monkeypatch.setattr(chat_session_view, 'kraev_adgang', lambda _: None)
    app = FastAPI()
    @app.middleware('http')
    async def principal(request: Request, call_next):
        request.state.jarvis_user_id = request.headers.get('x-test-user', '')
        request.state.jarvis_token_metadata = {'status': 'verified', 'principal': request.state.jarvis_user_id}
        return await call_next(request)
    app.include_router(route.router)
    client = TestClient(app)
    scope = ack.RunScope('user', 'ws', 'session', 'run')
    connection = broker.open(scope)
    ticket = broker.offer(connection, 'surface-1', 1)
    body = {'session_id': 'session', 'run_id': 'run', 'connection_id': connection,
            'surface_id': ticket.surface_id, 'revision': ticket.revision,
            'nonce': ticket.nonce, 'outcome': 'rendered'}
    h = {'x-test-user': 'user'}
    first = client.post('/chat/render-ack', json=body, headers=h)
    second = client.post('/chat/render-ack', json=body, headers=h)
    assert first.status_code == 204
    assert second.status_code == 204
    # En modstridende gentagelse ændrer ikke det første udfald (ingen 5xx).
    third = client.post('/chat/render-ack', json={**body, 'outcome': 'render_failed'}, headers=h)
    assert third.status_code < 500


def test_ack_timeout_gennem_http_ruten_er_ukendt_og_sen_kvittering_afvises(monkeypatch):
    """Række 26: ægte route + ægte broker + injiceret klokke. Ingen ack inden fristen
    => ack_timeout (hverken bekræftet render eller observeret fejl); en sen kvittering
    afvises gennem HTTP-laget og ændrer intet."""
    from core.identity import workspace_context
    from core.services import flade_ack_authority
    from apps.api.jarvis_api.routes import chat_session_view
    now = [100.0]
    broker = AckConnections(clock=lambda: now[0])
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    monkeypatch.setattr(flade_ack_authority, 'record_scoped',
                        lambda _auth, scope, connection, ticket, outcome, broker:
                        broker.record(scope, connection, ticket, outcome))
    monkeypatch.setattr(route, '_render_ack_connections', broker, raising=False)
    monkeypatch.setattr(workspace_context, 'current_user_id', lambda: 'user')
    monkeypatch.setattr(workspace_context, 'current_workspace_name', lambda: 'ws')
    monkeypatch.setattr(chat_session_view, 'kraev_adgang', lambda _: None)
    app = FastAPI()
    @app.middleware('http')
    async def principal(request: Request, call_next):
        request.state.jarvis_user_id = request.headers.get('x-test-user', '')
        request.state.jarvis_token_metadata = {'status': 'verified', 'principal': request.state.jarvis_user_id}
        return await call_next(request)
    app.include_router(route.router)
    client = TestClient(app)
    scope = ack.RunScope('user', 'ws', 'session', 'run')
    connection = broker.open(scope)
    ticket = broker.offer(connection, 'surf-t', 1)
    state = broker._connections[connection][1]
    assert state.status(scope, connection, ticket) == 'server_accepted'
    body = {'session_id': 'session', 'run_id': 'run', 'connection_id': connection,
            'surface_id': ticket.surface_id, 'revision': ticket.revision,
            'nonce': ticket.nonce, 'outcome': 'rendered'}

    now[0] += ack._MAX_DEADLINE_SECONDS + 0.01  # fristen udløber uden HTTP-kvittering

    assert state.status(scope, connection, ticket) == 'ack_timeout'
    assert broker.confirmed_render(scope, {'surf-t'}) is None
    assert broker.observed_failure(scope, {'surf-t'}) is None
    # Sen kvittering (rendered og render_failed) afvises gennem ruten.
    for outcome in ('rendered', 'render_failed'):
        r = client.post('/chat/render-ack', json={**body, 'outcome': outcome}, headers={'x-test-user': 'user'})
        assert r.status_code == 404, (outcome, r.status_code)
    assert broker.record(scope, connection, ticket, 'rendered') == 'expired'
    assert state.status(scope, connection, ticket) == 'ack_timeout'
    assert broker.confirmed_render(scope, {'surf-t'}) is None
    assert broker.observed_failure(scope, {'surf-t'}) is None


def test_late_positive_ack_for_terminal_run_is_acknowledged_without_recording(monkeypatch):
    """Racet målt 20/12-2026: klientens `rendered`-kvittering nåede API'et ~0,4 s efter
    at run'et var terminalt. Forbindelsen var afkoblet (offeret væk) og forward afviste
    fordi lifecycle=terminal — routen svarede 404, og browseren loggede det som
    konsolfejl. En positiv kvittering for et bekræftet terminalt run i SAMME session
    kvitteres nu 204 uden at registrere noget; ukendt eller fremmed run forbliver 404."""
    from types import SimpleNamespace
    from core.identity import workspace_context
    from core.services import flade_ack_authority
    from core.services.run_stream_locator import RunStreamLocation
    from core.services import run_stream_locator, flade_ack_proxy, flade_late_followup
    from apps.api.jarvis_api.routes import chat_session_view
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    monkeypatch.setattr(flade_ack_authority, 'record_scoped', lambda *a, **k: 'rejected')
    monkeypatch.setattr(workspace_context, 'current_user_id', lambda: 'user')
    monkeypatch.setattr(workspace_context, 'current_workspace_name', lambda: 'ws')
    monkeypatch.setattr(chat_session_view, 'kraev_adgang', lambda _: None)
    monkeypatch.setattr(flade_late_followup, 'deliver', lambda *a, **k: 'rejected')

    async def _no_forward(*_a, **_k):
        return False
    monkeypatch.setattr(flade_ack_proxy, 'forward_to_owner', _no_forward)

    def _location(**overrides):
        base = dict(run_id='run', session_id='session', lifecycle='terminal',
                    producer_process='api', local_available=False, journal_status='completed')
        base.update(overrides)
        return RunStreamLocation(**base)

    app = FastAPI()
    @app.middleware('http')
    async def principal(request: Request, call_next):
        request.state.jarvis_user_id = request.headers.get('x-test-user', '')
        request.state.jarvis_token_metadata = {'status': 'verified', 'principal': request.state.jarvis_user_id}
        return await call_next(request)
    app.include_router(route.router)
    client = TestClient(app)
    body = {'session_id': 'session', 'run_id': 'run', 'connection_id': 'conn',
            'surface_id': 'surf', 'revision': 1, 'nonce': 'synthetic-nonce'}
    h = {'x-test-user': 'user'}

    monkeypatch.setattr(run_stream_locator, 'locate_run', lambda _r: _location())
    assert client.post('/chat/render-ack', json={**body, 'outcome': 'rendered'}, headers=h).status_code == 204
    assert client.post('/chat/render-ack', json={**body, 'outcome': 'interactive_ready'}, headers=h).status_code == 204

    # En fejl-kvittering er ikke en positiv kvittering — den forbliver 404.
    assert client.post('/chat/render-ack', json={**body, 'outcome': 'render_failed'}, headers=h).status_code == 404

    # Ukendt run (ack_timeout-tilfældet) og fremmed session er ikke den terminale race.
    monkeypatch.setattr(run_stream_locator, 'locate_run', lambda _r: _location(lifecycle='unknown', session_id=''))
    assert client.post('/chat/render-ack', json={**body, 'outcome': 'rendered'}, headers=h).status_code == 404
    monkeypatch.setattr(run_stream_locator, 'locate_run', lambda _r: _location(session_id='other-session'))
    assert client.post('/chat/render-ack', json={**body, 'outcome': 'rendered'}, headers=h).status_code == 404
    monkeypatch.setattr(run_stream_locator, 'locate_run', lambda _r: _location(run_id='other-run'))
    assert client.post('/chat/render-ack', json={**body, 'outcome': 'rendered'}, headers=h).status_code == 404


@pytest.mark.parametrize('record, late, forwarded, status, niveau', [
    ('accepted', None, None, 204, 'observation_accepteret_i_aktiv_tur_accepted'),
    ('rejected', 'accepted', None, 204, 'persisteret_sen_evidens_accepted'),
    ('rejected', 'duplicate', None, 204, 'persisteret_sen_evidens_duplicate'),
    ('rejected', 'unavailable', None, 503, 'ikke_persisteret_503'),
    ('rejected', 'rejected', True, 204, 'videresendt_til_ejerproces_udfald_ukendt_her'),
    ('rejected', 'rejected', False, 404, 'ukendt_tilbud_404'),
])
def test_render_failed_udfald_skelner_modtaget_accepteret_og_persisteret(monkeypatch, caplog, record, late, forwarded, status, niveau):
    """204 betyder KUN «modtaget». Kun `persisteret_sen_evidens_*` betyder at failure_context er committet; `observation_accepteret_i_aktiv_tur`
    er den aktive tur (hukommelse + ticketens observation); `videresendt…` er ukendt i denne proces. Hver sti logger sit niveau."""
    import logging
    from types import SimpleNamespace
    from core.identity import workspace_context
    from core.services import flade_ack_authority, flade_ack_proxy, flade_late_followup, run_stream_locator
    from apps.api.jarvis_api.routes import chat_session_view
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    monkeypatch.setattr(flade_ack_authority, 'record_scoped', lambda *a, **k: record)
    monkeypatch.setattr(flade_late_followup, 'deliver', lambda *a, **k: late)
    monkeypatch.setattr(run_stream_locator, 'locate_run', lambda run: SimpleNamespace(lifecycle='terminal', run_id=run, session_id='session'))

    async def _fwd(*a, **k):
        return forwarded
    monkeypatch.setattr(flade_ack_proxy, 'forward_to_owner', _fwd)
    monkeypatch.setattr(workspace_context, 'current_user_id', lambda: 'user')
    monkeypatch.setattr(workspace_context, 'current_workspace_name', lambda: 'ws')
    monkeypatch.setattr(chat_session_view, 'kraev_adgang', lambda _: None)
    app = FastAPI()

    @app.middleware('http')
    async def principal(request: Request, call_next):
        request.state.jarvis_user_id = request.headers.get('x-test-user', '')
        request.state.jarvis_token_metadata = {'status': 'verified', 'principal': request.state.jarvis_user_id}
        return await call_next(request)
    app.include_router(route.router)
    body = {'session_id': 'session', 'run_id': 'run', 'connection_id': 'c', 'surface_id': 'surface-1', 'revision': 1, 'nonce': 'n', 'outcome': 'render_failed'}
    with caplog.at_level(logging.INFO):
        r = TestClient(app).post('/chat/render-ack', json=body, headers={'x-test-user': 'user'})
    assert r.status_code == status
    linje = [x for x in caplog.messages if 'render-ack: udfald' in x]
    assert linje and f'niveau={niveau} ' in linje[-1]                         # sidste linje = det endelige udfald (en afvist sen vej logger først sit eget trin)
    assert all('nonce' not in x and 'Bearer' not in x for x in linje)          # ingen hemmeligheder i loggen


def test_afventer_terminal_425_mister_ikke_evidens_men_kraever_klientens_genforsoeg(isolated_runtime, monkeypatch, caplog):
    """Regression for den sidste 425-koersel (akt_B/B5, 25/12-2026): en render_failed der rammer EFTER at runnet er finaliseret men FOER terminal faar 425
    og skriver INTET (hverken ticket-evidens, notits eller note). Evidensen opstaar først naar klienten SENDER IGEN efter terminal (den rigtige klient gør:
    renderAck.ts retry paa 425/5xx hver 100 ms indtil fristen). B5's harness sendte kun én gang → ingen evidens; det var en maalefejl, ikke tabt serverevidens.
    Deterministisk: faste ticket-tider, ingen model, ingen netvaerk."""
    import hashlib
    import logging
    import sqlite3
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from core.identity import user_db, users, workspace_context
    from core.runtime import db_core
    from core.runtime.jarvisx_auth import issue_token
    from core.services import chat_sessions
    from core.services.flade_late_tickets import capture_generation, finish, initialize, issue
    from core.services.prompt_sections.flade_render_feedback import flade_render_feedback_section

    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    user = user_db.create_user(email='late-425@example.test', name='render', password='synthetic-password')  # pragma: allowlist secret
    uid, workspace = user['user_id'], user['workspace']
    users.add_user(discord_id=uid, name='render', workspace=workspace)
    context = workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member')
    try:
        sid = chat_sessions.create_chat_session(title='Synthetic')['id']
        surface = '```jarvis-ui\n{"type":"comparison","title":"A mod B","columns":["A","B"],"rows":[{"label":"Pris","values":["1","2"]}]}\n```'
        chat_sessions.append_chat_message(session_id=sid, role='assistant', content=surface, run_id='run')
    finally:
        workspace_context.reset_context(context)
    scope = ack.RunScope(uid, workspace, sid, 'run')
    broker = AckConnections()
    monkeypatch.setattr(route, '_render_ack_connections', broker)
    connection = broker.open(scope)
    ticket = broker.offer(connection, 'surface', 1)
    initialize()
    assert issue(scope, connection, ticket, hashlib.sha256(surface.encode()).hexdigest(), expected_generation=capture_generation(scope))
    body = {'session_id': sid, 'run_id': 'run', 'connection_id': connection, 'surface_id': 'surface', 'revision': 1, 'nonce': ticket.nonce, 'outcome': 'render_failed'}
    headers = {'Authorization': 'Bearer ' + issue_token(user_id=uid, role='member', canonical_generation=active_generation(uid))['token']}
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(route.router)

    def raekke():
        with sqlite3.connect(str(db_core.DB_PATH)) as conn:
            return conn.execute('SELECT observation, failure_context, followup_id FROM flade_late_tickets').fetchone()

    def antal_beskeder():
        c = workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member')
        try:
            return len(chat_sessions.get_chat_session(sid)['messages'])
        finally:
            workspace_context.reset_context(c)

    with TestClient(app) as client, caplog.at_level(logging.INFO):
        assert broker.consume_failure(scope, {'surface'}, final=True) is None        # runnet er finaliseret (som active_render_notice goer det)
        for _ in range(3):                                                           # gentagne forsoeg foer terminal: stadig 425, stadig INGEN evidens
            assert client.post('/chat/render-ack', headers=headers, json=body).status_code == 425
        assert raekke() == ('unknown', None, '') and antal_beskeder() == 1           # ingen observation, ingen kontekst, ingen notits
        assert flade_render_feedback_section() is None
        assert finish(scope, connection, terminal=True)                              # runnet bliver terminalt
        broker.close(connection)
        assert client.post('/chat/render-ack', headers=headers, json=body).status_code == 204      # klientens genforsoeg efter terminal
    obs, ctx, followup = raekke()
    assert obs == 'render_failed' and followup.startswith('message-render-') and '"via":"sen"' in ctx and '"type":"comparison"' in ctx
    assert antal_beskeder() == 2
    niveauer = [m.split('niveau=')[1].split()[0] for m in caplog.messages if 'render-ack: udfald' in m]
    assert niveauer.count('afventer_terminal_425') == 3 and niveauer[-1] == 'persisteret_sen_evidens_accepted'
    from core.runtime.db_core import set_runtime_state_value
    from core.identity import workspace_context as wc
    set_runtime_state_value('flade_render_feedback_v1', True)
    wc.set_context(workspace_name=workspace, user_id=uid, role='member', session_id=sid)
    tekst = flade_render_feedback_section()
    assert tekst and 'type=comparison' in tekst and 'efter turens afslutning' in tekst           # evidensen er nu tilgængelig for næste turs første request
