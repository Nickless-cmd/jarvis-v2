"""Scenarie 90: unknown client/catalog version → ren tekst (18/12-2026).

Produktionskæde: producent → remember_native → lookup_native → seal_delivery →
SSE-frame → project_sse_stream (samme grænse som chat_stream_v2/replay bruger).
"""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from core.services import ui_catalog_version as ucv

RUN = 'visible-' + '9' * 32


@pytest.fixture
def card_env(isolated_runtime, monkeypatch):
    from core.identity import user_db, workspace_context
    from core.services import attachment_authorization, chat_sessions, keyring_store, tool_client_projection
    from core.services.flade_surface_provenance import stream_capability
    from core.tools.tool_scoping import reset_tool_scope, set_tool_scope

    user = user_db.create_user(email='k90@example.test', name='A', password='password123')
    uid = user['user_id']
    monkeypatch.setattr(attachment_authorization, 'current_verified_principal', lambda: uid)
    monkeypatch.setattr(keyring_store, 'read_existing_headless_user_key', lambda *a, **k: b'k' * 32)
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: True)
    ctx = workspace_context.set_context(workspace_name=user['workspace'], user_id=uid, role='owner')
    scope = set_tool_scope('chat')
    cap = stream_capability.set(object())
    try:
        sid = chat_sessions.create_chat_session()['id']
        workspace_context.set_session_id(sid)
        yield sid
    finally:
        stream_capability.reset(cap)
        reset_tool_scope(scope)
        workspace_context.reset_context(ctx)


def _sealed_card_frame(sid):
    from core.services import registered_tool_cards as rtc
    from core.services.routine_change_card import present_routine_change
    from core.services.tool_execution_trace import bind_execution

    view = SimpleNamespace(routine_id='r-1', name='Morgenrutine', status='active', version=3,
                           instruction=b'HEMMELIG', trigger_config={'secret': 'PRIVATE_SENTINEL'})  # pragma: allowlist secret
    with bind_execution('c90', None, run_id=RUN, session_id=sid, tool_name='routine_change'):
        present_routine_change(view, actor=None)
    card = rtc.lookup_native(session_id=sid, run_id=RUN, call_id='c90')
    sealed = rtc.seal_delivery(card, index=3, run_id=RUN)
    assert sealed
    data = {'type': 'system_event', 'kind': 'registered_tool_card', 'payload': sealed}
    return f'event: system_event\ndata: {json.dumps(data)}\n\n', card


async def _projekter(frame, sid, katalog):
    from core.services.projected_sse_output import project_sse_stream

    async def src():
        yield frame
    return ''.join([f async for f in project_sse_stream(
        src(), trusted_run_id=RUN, trusted_session_id=sid, client_catalog=katalog)])


@pytest.mark.parametrize('raa,mode', [
    (None, 'cards'), ('', 'cards'), ('1', 'cards'),
    ('2', 'text'), ('0', 'text'), ('999', 'text'), ('v1', 'text'), ('1.0', 'text'),
    ('-1', 'text'), ('1; drop', 'text'), ('9' * 40, 'text'),
])
def test_forhandling_afgoer_kort_eller_tekst(raa, mode):
    assert ucv.mode_for(raa) == mode


def test_header_laeses_fra_request():
    class _BrokenHeaders:
        def get(self, _k):
            raise RuntimeError("kaput")

    r = SimpleNamespace(headers={ucv.HEADER: '77'})
    assert ucv.raw_header_for_request(r) == '77'
    assert ucv.mode_for_request(r) == 'text'
    assert ucv.mode_for_request(SimpleNamespace(headers={})) == 'cards'
    assert ucv.mode_for_request(SimpleNamespace(headers=_BrokenHeaders())) == 'cards'
    assert ucv.mode_for_request(None) == 'cards'


def test_stream_v2_rute_er_bundet_til_chat_stream_v2():
    from apps.api.jarvis_api.routes import chat_stream_v2 as mod

    endpoints = [
        r.endpoint for r in mod.router.routes
        if getattr(r, 'path', '').endswith('/stream/v2') and 'POST' in getattr(r, 'methods', set())
    ]
    assert endpoints == [mod.chat_stream_v2]


@pytest.mark.asyncio
async def test_subscribe_rute_videresender_ukendt_katalog_til_tekstfallback(card_env, monkeypatch):
    from apps.api.jarvis_api.routes import chat_run_streams as crs
    from core.services.run_stream_proxy import RunStreamLocation

    frame, _ = _sealed_card_frame(card_env)

    async def fake_local(_run_id, _from_idx):
        yield frame

    monkeypatch.setattr(crs, 'kraev_adgang', lambda _sid: None)
    monkeypatch.setattr(crs, 'local_frame_generator', fake_local)
    loc = RunStreamLocation(
        run_id=RUN, session_id=card_env, lifecycle='running',
        producer_process='api', local_available=True, journal_status='open',
    )

    resp_unknown = await crs.subscribe_authorized(
        loc, 0, request=SimpleNamespace(headers={ucv.HEADER: '999'}),
    )
    body_unknown = ''.join([
        c.decode('utf-8') if isinstance(c, bytes) else c
        async for c in resp_unknown.body_iterator
    ])
    assert 'registered_tool_card' not in body_unknown
    assert 'Morgenrutine — Udført' in body_unknown

    resp_known = await crs.subscribe_authorized(
        loc, 0, request=SimpleNamespace(headers={ucv.HEADER: '1'}),
    )
    body_known = ''.join([
        c.decode('utf-8') if isinstance(c, bytes) else c
        async for c in resp_known.body_iterator
    ])
    assert '"kind": "registered_tool_card"' in body_known


@pytest.mark.asyncio
async def test_kendt_katalogversion_faar_kortet(card_env):
    frame, card = _sealed_card_frame(card_env)
    for katalog in ('1', None):
        ud = await _projekter(frame, card_env, katalog)
        assert '"kind": "registered_tool_card"' in ud
        assert 'content_block_start' not in ud
        assert json.loads(ud.split('data: ', 1)[1])['payload']['catalog_version'] == ucv.CATALOG_VERSION


@pytest.mark.asyncio
@pytest.mark.parametrize('katalog', ['2', '999', 'ukendt', '1 OR 1'])
async def test_ukendt_katalogversion_faar_ren_tekst_og_intet_kort(card_env, katalog):
    frame, card = _sealed_card_frame(card_env)
    ud = await _projekter(frame, card_env, katalog)
    assert 'registered_tool_card' not in ud
    assert 'registered_presentation' not in ud and 'tool_use' not in ud
    assert 'event: content_block_start' in ud
    frames = [json.loads(f.split('data: ', 1)[1]) for f in ud.strip().split('\n\n')]
    assert [f['type'] for f in frames] == ['content_block_start', 'content_block_delta']
    assert {f['index'] for f in frames} == {3}                      # kortets egen plads
    assert frames[0]['content_block']['type'] == 'text'
    tekst = frames[1]['delta']['text']
    assert 'Morgenrutine — Udført' in tekst
    # intet af det klassificerede/hemmelige slipper igennem i tekstfallbacken
    assert 'HEMMELIG' not in ud and 'PRIVATE_SENTINEL' not in ud


@pytest.mark.asyncio
async def test_forfalsket_kort_giver_hverken_kort_eller_tekst_uanset_version(card_env):
    frame, card = _sealed_card_frame(card_env)
    forfalsket = frame.replace('Morgenrutine', 'Hacker')
    for katalog in ('1', '999'):
        ud = await _projekter(forfalsket, card_env, katalog)
        assert 'Hacker' not in ud and 'registered_tool_card' not in ud.replace('projection_omitted', '')


@pytest.mark.asyncio
async def test_internal_owner_stream_negotiates_catalog(card_env, monkeypatch):
    from apps.api.jarvis_api.routes import internal_run_stream as route
    from core.services import run_event_log
    frame, _ = _sealed_card_frame(card_env)

    async def frames(*_):
        yield frame

    monkeypatch.setattr(route, 'local_frame_generator', frames)
    monkeypatch.setattr(route, 'internal_dispatch_token', lambda: 'fixture')
    monkeypatch.setattr(run_event_log, 'session_for_run', lambda _: card_env)
    request = SimpleNamespace(client=SimpleNamespace(host='127.0.0.1'), headers={
        route._INTERNAL_TOKEN_HEADER: 'fixture', ucv.HEADER: '99'})
    response = await route.internal_run_stream(request, RUN, 0)
    result = ''.join([p async for p in response.body_iterator])
    assert 'Morgenrutine — Udført' in result
    assert 'registered_tool_card' not in result


def test_response_headers_handshake_svar():
    """Server -> klient: understøttet = cards, ukendt/ulæselig = text, ingen header = cards."""
    from types import SimpleNamespace as NS
    mk = lambda v: NS(headers={} if v is None else {ucv.HEADER: v})
    ok = ucv.response_headers(mk('1'))
    assert ok == {ucv.MODE_HEADER: 'cards', ucv.SUPPORTED_HEADER: '1'}
    assert ucv.response_headers(mk('999'))[ucv.MODE_HEADER] == 'text'
    assert ucv.response_headers(mk('abc'))[ucv.MODE_HEADER] == 'text'
    assert ucv.response_headers(mk(None))[ucv.MODE_HEADER] == 'cards'
    assert ucv.response_headers(object())[ucv.MODE_HEADER] == 'cards'
