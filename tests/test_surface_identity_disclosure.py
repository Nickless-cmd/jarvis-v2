"""Explicit, authenticated disclosure of released surface identities."""
import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from apps.api.jarvis_api.routes.chat_run_streams import router
from core.services import attachment_authorization, flade_surface_provenance, run_stream_locator

SURFACE = 's' * 32
OTHER = 't' * 32
RUN = 'visible-' + 'a' * 32
SESSION = 'session-owner'


@pytest.fixture
def disclosure(monkeypatch):
    now = [0.0]
    proof = flade_surface_provenance.SurfaceProvenance(clock=lambda: now[0])
    monkeypatch.setattr(flade_surface_provenance, 'provenance', proof)
    source = 'safe surface'
    coords = {'surface_id': SURFACE, 'revision': 1, 'start': 0, 'end': len(source)}
    assert proof.remember(RUN, SURFACE, source)
    assert proof.bind(RUN, RUN, source, [coords], [{**coords, 'block_index': 0}])
    assert proof.remember(RUN, OTHER, 'unreleased')
    monkeypatch.setattr(run_stream_locator, 'locate_run', lambda run: run_stream_locator.RunStreamLocation(
        run, SESSION if run == RUN else '', 'running', 'api', True, ''))
    app = FastAPI()
    app.include_router(router)

    @app.middleware('http')
    async def principal(request: Request, call_next):
        subject = request.headers.get('x-test-user', '')
        request.state.jarvis_user_id = subject
        request.state.jarvis_token_metadata = {'status': 'verified', 'principal': subject}
        return await call_next(request)

    def require_owner(session, subject):
        from fastapi import HTTPException
        if (session, subject) != (SESSION, 'owner'):
            raise HTTPException(403, 'Access denied')

    monkeypatch.setattr(attachment_authorization, 'require_session_owner', require_owner)
    yield TestClient(app), now


def test_explicit_post_returns_only_released_ids(disclosure):
    client, _ = disclosure
    url = f'/chat/sessions/{SESSION}/runs/{RUN}/surface-identities'
    headers = {'x-test-user': 'owner'}
    assert client.get(url, headers=headers).status_code == 405
    response = client.post(url, headers=headers)
    assert response.status_code == 200
    assert response.headers['cache-control'] == 'no-store'
    assert response.json() == {'surfaces': [{'surface_id': SURFACE, 'revision': 1}]}


@pytest.mark.parametrize('session,run,subject', [
    (SESSION, RUN, ''), (SESSION, RUN, 'other'), ('foreign-session', RUN, 'owner'),
    (SESSION, 'foreign-run', 'owner'),
])
def test_disclosure_denied(disclosure, session, run, subject):
    client, _ = disclosure
    response = client.post(f'/chat/sessions/{session}/runs/{run}/surface-identities',
                           headers={'x-test-user': subject})
    assert response.status_code == 403
    assert SURFACE not in response.text


def test_expired_proof_is_not_disclosed(disclosure):
    client, now = disclosure
    now[0] = 601
    response = client.post(f'/chat/sessions/{SESSION}/runs/{RUN}/surface-identities',
                           headers={'x-test-user': 'owner'})
    assert response.status_code == 200
    assert response.json() == {'surfaces': []}


def test_authenticated_owner_and_foreign_session(isolated_runtime, monkeypatch):
    """Use actual user routing, signed tokens and persisted session ownership."""
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from core.identity import user_db, workspace_context
    from core.runtime.jarvisx_auth import issue_token
    from core.services import chat_sessions

    monkeypatch.setenv('JARVISX_AUTH_REQUIRED', '1')
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'z' * 64)
    owner = user_db.create_user(email='surface-owner@example.test', name='A', password='password123', role='owner')
    other = user_db.create_user(email='surface-other@example.test', name='B', password='password123')
    ctx = workspace_context.set_context(user_id=owner['user_id'], workspace_name=owner['workspace'], role='owner')
    try:
        session = chat_sessions.create_chat_session()['id']
    finally:
        workspace_context.reset_context(ctx)
    proof = flade_surface_provenance.SurfaceProvenance()
    monkeypatch.setattr(flade_surface_provenance, 'provenance', proof)
    source = 'safe surface'
    coords = {'surface_id': SURFACE, 'revision': 1, 'start': 0, 'end': len(source)}
    assert proof.remember(RUN, SURFACE, source)
    assert proof.bind(RUN, RUN, source, [coords], [{**coords, 'block_index': 0}])
    monkeypatch.setattr(run_stream_locator, 'locate_run', lambda run: run_stream_locator.RunStreamLocation(
        run, session if run == RUN else '', 'running', 'api', True, ''))
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(router)
    url = f'/chat/sessions/{session}/runs/{RUN}/surface-identities'
    with TestClient(app) as client:
        for user, expected in ((owner, 200), (other, 403)):
            token = issue_token(user_id=user['user_id'], role=user['role'])['token']
            response = client.post(url, headers={'Authorization': 'Bearer ' + token})
            assert response.status_code == expected
            assert (SURFACE in response.text) == (expected == 200)
