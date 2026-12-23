"""Regressionstests for flade-ACK-kæden over subscribe-ruten (23/12-2026).

Klienten abonnerer på runnets eget id (aliasets inner-side), mens
flade-frigivelsen er bundet under log-id'et (wrapperen). Uden log_run_id
projicerede subscribe-ruten mod det forkerte id, og release-rammen blev
afvist som fremmed — tavst. Her prøves bindingen, de fire negative
relationer, offer-vejen, dublerede rammer og Centralen-observabiliteten.
"""
from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest

from core.services.flade_render_ack_state import RunScope


def frame(kind, payload):
    return 'event: system_event\ndata: ' + json.dumps({'type': 'system_event', 'kind': kind, 'payload': payload}) + '\n\n'


def data(text):
    return json.loads(next(line[6:] for line in text.splitlines() if line.startswith('data: ')))


def _konto(run):
    from core.identity import user_db
    from core.runtime import db_core
    user = user_db.create_user(email=f'{run}@example.test', name='render', password='synthetic-password')
    sid = f'session-{run}'
    with db_core.connect() as conn:
        conn.execute(
            'INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?,?,?,?,?)',
            (sid, 'x', 'x', 'x', user['user_id']))
    return user, sid


def _surface(name):
    return {'surface_id': name, 'revision': 1, 'block_index': 0, 'start': 0, 'end': 4}


def _prove(producer, wire, surface):
    from core.services.flade_surface_provenance import provenance
    assert provenance.remember(producer, surface['surface_id'], 'abcd')
    assert provenance.bind(producer, wire, 'abcd',
                           [{'surface_id': surface['surface_id'], 'revision': 1, 'start': 0, 'end': 4}],
                           [surface])


def _request(uid):
    return SimpleNamespace(headers={'X-Jarvis-Render-Ack': 'v1'}, state=SimpleNamespace(
        jarvis_user_id=uid, jarvis_token_metadata={'status': 'verified', 'principal': uid}))


class _FakeCentral:
    def __init__(self):
        self.observed = []

    def observe(self, event, **kwargs):
        self.observed.append(event)


def _fang_central(monkeypatch):
    from core.services import central_core
    fake = _FakeCentral()
    monkeypatch.setattr(central_core, 'central', lambda: fake)
    return fake


def test_log_run_id_binder_alias_og_log_id():
    from core.services import run_event_log as rel
    rel.create('log-bind-1', 'sess-bind-1')
    rel.alias('inner-bind-1', 'log-bind-1')
    assert rel.log_run_id('inner-bind-1', session_id='sess-bind-1') == 'log-bind-1'
    assert rel.log_run_id('log-bind-1', session_id='sess-bind-1') == 'log-bind-1'


def test_log_run_id_afviser_ukendt_fremmed_tvetydig_og_stale():
    from core.services import run_event_log as rel
    assert rel.log_run_id('findes-ikke', session_id='s') is None
    rel.create('log-neg-1', 'sess-neg-1')
    rel.alias('inner-neg-1', 'log-neg-1')
    assert rel.log_run_id('inner-neg-1', session_id='sess-fremmed') is None
    assert rel.log_run_id('log-neg-1', session_id='sess-fremmed') is None
    assert rel.log_run_id('inner-neg-1', session_id='') is None
    rel.alias('inner-neg-2', 'log-neg-1')
    assert rel.log_run_id('inner-neg-1', session_id='sess-neg-1') is None
    assert rel.log_run_id('inner-neg-2', session_id='sess-neg-1') == 'log-neg-1'
    with rel._lock:
        rel._RUNS.pop('log-neg-1', None)
    assert rel.log_run_id('inner-neg-2', session_id='sess-neg-1') is None


@pytest.mark.parametrize('case', ['ukendt', 'fremmed_session'])
def test_subscribe_afviser_ubegviselig_run_binding(monkeypatch, case):
    from fastapi import HTTPException
    from apps.api.jarvis_api.routes import chat_run_streams as route
    from core.services import run_event_log as rel
    from core.services.run_stream_locator import RunStreamLocation
    rel.create('log-fc-1', 'sess-fc-1')
    if case == 'ukendt':
        location = RunStreamLocation('findes-ikke-fc', 'sess-fc-1', 'running', 'api', True, 'running')
    else:
        location = RunStreamLocation('log-fc-1', 'sess-anden', 'running', 'api', True, 'running')
    monkeypatch.setattr(route, 'kraev_adgang', lambda _: None)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(route.subscribe_authorized(location, 0))
    assert exc.value.status_code == 404
    assert exc.value.detail['code'] == 'run_unknown'


def _setup_subscribe(monkeypatch, run, *, prove=True, duplicate=False):
    from apps.api.jarvis_api.routes import chat_run_streams as route, chat_stream_v2, chat_session_view
    from core.identity import workspace_context
    from core.services import flade_render_ack_state as ack, run_event_log as rel
    from core.services.flade_ack_connections import AckConnections
    from core.services.flade_terminal_provenance import origin, register_detached
    from core.services.run_stream_locator import RunStreamLocation

    monkeypatch.setattr(ack, 'enabled', lambda: True)
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    user, sid = _konto(run)
    uid, ws = user['user_id'], user['workspace']
    wrapper, inner = 'visible-' + 'a' * 32, 'visible-' + 'b' * 32
    rel.create(wrapper, sid)
    rel.alias(inner, wrapper)
    surface = _surface(f'surf-{run}')
    if prove:
        _prove(inner, wrapper, surface)
    register_detached(origin(wrapper, sid, object(), producer_run=inner))
    release = frame('flade_surface_release', {'run_id': wrapper, 'surfaces': [surface]})
    async def frames(*_args):
        yield release
        if duplicate:
            yield release
    broker = AckConnections()
    monkeypatch.setattr(chat_stream_v2, '_render_ack_connections', broker)
    monkeypatch.setattr(route, 'local_frame_generator', frames)
    monkeypatch.setattr(route, 'kraev_adgang', lambda _: None)
    monkeypatch.setattr(chat_session_view, 'kraev_adgang', lambda _: None)
    monkeypatch.setattr(workspace_context, 'current_user_id', lambda: uid)
    monkeypatch.setattr(workspace_context, 'current_workspace_name', lambda: ws)
    location = RunStreamLocation(inner, sid, 'running', 'api', True, 'running')
    return route, location, uid, wrapper, sid


@pytest.mark.asyncio
async def test_subscribe_med_alias_udsender_offer_paa_log_id(isolated_runtime, monkeypatch):
    fake = _fang_central(monkeypatch)
    route, location, uid, wrapper, _sid = _setup_subscribe(monkeypatch, 'sub-offer')
    response = await route.subscribe_authorized(location, 0, _request(uid))
    values = [item async for item in response.body_iterator]
    offers = [v for v in values if v.startswith('event: flade_ack_offer')]
    assert offers, (values, fake.observed)
    offer = data(offers[0])
    assert offer['run_id'] == wrapper
    assert offer['surface_id'] == 'surf-sub-offer'
    assert offer['nonce']


@pytest.mark.asyncio
async def test_dubleret_release_frame_giver_kun_et_offer(isolated_runtime, monkeypatch):
    fake = _fang_central(monkeypatch)
    route, location, uid, wrapper, _sid = _setup_subscribe(monkeypatch, 'sub-dup', duplicate=True)
    response = await route.subscribe_authorized(location, 0, _request(uid))
    values = [item async for item in response.body_iterator]
    offers = [v for v in values if v.startswith('event: flade_ack_offer')]
    assert len(offers) == 1
    assert any(e.get('event') == 'release afvist' and e.get('reason') == 'issue' and e.get('run_id') == wrapper
               for e in fake.observed)


@pytest.mark.asyncio
async def test_afvist_release_bliver_observerbar_i_centralen(monkeypatch):
    from apps.api.jarvis_api.routes.flade_ack_stream import with_private_offers
    from core.services.flade_ack_connections import AckConnections
    fake = _fang_central(monkeypatch)
    scope = RunScope('user', 'ws', 'session', 'run-obs')
    forged = frame('flade_surface_release', {'run_id': 'run-obs', 'surfaces': [_surface('forged-obs')]})
    async def upstream():
        yield forged
    values = [item async for item in with_private_offers(upstream(), scope, AckConnections())]
    assert values == [forged]
    assert any(e.get('event') == 'release afvist' and e.get('reason') == 'lag_ikke_klar'
               and e.get('run_id') == 'run-obs' for e in fake.observed)
    assert any(e.get('event') == 'gate' and e.get('reason') == 'terminal.herkomst' for e in fake.observed)


@pytest.mark.asyncio
async def test_forfalsket_release_afvises_med_provenance_grund_og_observeres(isolated_runtime, monkeypatch):
    from apps.api.jarvis_api.routes.flade_ack_stream import with_private_offers
    from core.services.flade_ack_connections import AckConnections
    from core.services.flade_terminal_provenance import origin
    fake = _fang_central(monkeypatch)
    user, sid = _konto('forged-obs')
    scope = RunScope(user['user_id'], user['workspace'], sid, 'run-forged-obs')
    forged = frame('flade_surface_release', {'run_id': scope.run, 'surfaces': [_surface('forged-provenance')]})
    async def upstream():
        yield forged
    source = origin(scope.run, sid, object())
    values = [item async for item in with_private_offers(upstream(), scope, AckConnections(),
                                                          terminal_subscriber=object(), terminal_origin=source)]
    assert values == [forged]
    assert any(e.get('event') == 'release afvist' and e.get('reason') == 'provenance'
               and e.get('run_id') == scope.run and e.get('antal') == 1 for e in fake.observed)
