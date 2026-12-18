"""Raekke 90: katalog-header gennem to-proces-proxy og ved historik-genindlaesning."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from core.services import ui_catalog_version as ucv
from tests.test_ui_catalog_version import RUN, _sealed_card_frame, card_env  # noqa: F401


class _Headers(dict):
    def get(self, key, default=None):
        return next((v for k, v in self.items() if k.lower() == key.lower()), default)


def _wire_two_process(monkeypatch, frame, sid, seen):
    """Public route -> real proxy_owner_stream -> (faked httpx) -> real internal route."""
    from apps.api.jarvis_api.routes import chat_run_streams as crs
    from apps.api.jarvis_api.routes import internal_run_stream as route
    from core.services import jarvisx_bridge, run_event_log, run_stream_proxy

    async def frames(*_):
        yield frame

    monkeypatch.setattr(route, 'local_frame_generator', frames)
    monkeypatch.setattr(route, 'internal_dispatch_token', lambda: 'fixture')
    monkeypatch.setattr(run_event_log, 'session_for_run', lambda _: sid)
    monkeypatch.setattr(jarvisx_bridge, 'internal_dispatch_token', lambda: 'fixture')
    monkeypatch.setattr(jarvisx_bridge, '_port_for_process', lambda _p: 1)
    monkeypatch.setattr(crs, 'kraev_adgang', lambda _sid: None)

    class _Ctx:
        def __init__(self, headers):
            self.headers = headers

        async def __aenter__(self):
            seen.append(dict(self.headers))
            req = SimpleNamespace(client=SimpleNamespace(host='127.0.0.1'), headers=_Headers(self.headers))
            resp = await route.internal_run_stream(req, RUN, 0)

            async def raw():
                async for part in resp.body_iterator:
                    yield part.encode() if isinstance(part, str) else part
            return SimpleNamespace(status_code=200, headers={'content-type': 'text/event-stream'}, aiter_raw=raw)

        async def __aexit__(self, *a):
            return None

    class _Client:
        def __init__(self, *a, **k):
            pass

        def stream(self, _m, _url, params=None, headers=None):
            return _Ctx(headers or {})

        async def aclose(self):
            return None

    import httpx
    monkeypatch.setattr(httpx, 'AsyncClient', _Client)
    return crs, run_stream_proxy


async def _body(resp):
    return ''.join([c.decode() if isinstance(c, bytes) else c async for c in resp.body_iterator])


@pytest.mark.asyncio
@pytest.mark.parametrize('katalog,kort', [('999', False), ('2', False)])
async def test_to_proces_proxy_bærer_katalogheader_og_giver_fallback(card_env, monkeypatch, katalog, kort):
    frame, _ = _sealed_card_frame(card_env)
    seen: list = []
    crs, rsp = _wire_two_process(monkeypatch, frame, card_env, seen)
    loc = rsp.RunStreamLocation(run_id=RUN, session_id=card_env, lifecycle='running',
                                producer_process='runtime', local_available=False, journal_status='open')
    headers = {ucv.HEADER: katalog} if katalog is not None else {}
    resp = await crs.subscribe_authorized(loc, 0, request=SimpleNamespace(headers=_Headers(headers)))
    body = await _body(resp)
    # headeren naaede ejerprocessen (eller er fraværende naar klienten ikke sendte den)
    assert (seen[0].get(ucv.HEADER) == katalog) if katalog is not None else (ucv.HEADER not in seen[0])
    if kort:
        assert '"kind": "registered_tool_card"' in body
    else:
        assert 'registered_tool_card' not in body
        assert 'Morgenrutine — Udført' in body
        assert 'HEMMELIG' not in body and 'PRIVATE_SENTINEL' not in body


@pytest.mark.asyncio
async def test_proxy_sender_kun_header_naar_klienten_har_sendt_den(monkeypatch):
    from core.services import jarvisx_bridge, run_stream_proxy as rsp
    seen: list = []
    monkeypatch.setattr(jarvisx_bridge, 'internal_dispatch_token', lambda: 'fixture')
    monkeypatch.setattr(jarvisx_bridge, '_port_for_process', lambda _p: 1)

    class _Ctx:
        def __init__(self, h):
            seen.append(h)

        async def __aenter__(self):
            raise RuntimeError('stop efter header-capture')

    class _Client:
        def __init__(self, *a, **k):
            pass

        def stream(self, *a, headers=None, **k):
            return _Ctx(headers)

        async def aclose(self):
            return None
    import httpx
    monkeypatch.setattr(httpx, 'AsyncClient', _Client)
    loc = rsp.RunStreamLocation(run_id=RUN, session_id='s', lifecycle='running',
                                producer_process='runtime', local_available=False, journal_status='open')
    for kat in ('77', None):
        with pytest.raises(Exception):
            await rsp.proxy_owner_stream(loc, 0, **({'client_catalog': kat} if kat else {}))
    assert seen[0][ucv.HEADER] == '77' and ucv.HEADER not in seen[1]


@pytest.mark.parametrize('katalog,kort', [('999', False), ('1', True), (None, True)])
def test_historik_genindlaesning_katalogfallback(card_env, monkeypatch, katalog, kort):
    """Rigtig render_session_history med lagret kort; ukendt katalog -> ren tekst."""
    from apps.api.jarvis_api.routes.chat_history_response import render_session_history
    from core.services import central_projection_cache, tool_client_projection, versioneret_json_svar
    _, card = _sealed_card_frame(card_env)
    raw = {'messages': [{'id': 'message-' + 'a' * 32, 'role': 'assistant', 'content': 'Done',
                         'content_json': [{'type': 'tool_result', 'registered_card': card}]}]}
    monkeypatch.setattr(central_projection_cache, 'cached_by_version', lambda key, version, fn: (fn(), False))
    monkeypatch.setattr('core.services.agentic_checkpoints._unclassified_checkpoint_restricted', lambda: True)
    monkeypatch.setattr('core.services.chat_session_projection_scope.authorized_cache_scope', lambda sid: 'sc')
    shown = {}

    def fake_svar(**kw):
        shown.update(kw)
        from fastapi import Response
        return Response(content=b'{}', status_code=200)
    monkeypatch.setattr(versioneret_json_svar, 'versioneret_json_svar', fake_svar)
    headers = {ucv.HEADER: katalog} if katalog is not None else {}
    render_session_history(card_env, SimpleNamespace(headers=_Headers(headers)), __import__('fastapi').Response(),
                           access_check=lambda s: None, remote_check=lambda s, r: None,
                           get_version=lambda s: 1, get_session=lambda s: raw)
    blocks = shown['indhold']()['session']['messages'][0]['content_json']
    kinds = [b['type'] for b in blocks]
    if kort:
        assert 'registered_presentation' in kinds
        assert next(b for b in blocks if b['type'] == 'registered_presentation')['catalog_version'] == ucv.CATALOG_VERSION
    else:
        assert 'registered_presentation' not in kinds
        assert any(b['type'] == 'text' and 'Morgenrutine' in b['text'] for b in blocks)
    assert 'HEMMELIG' not in json.dumps(shown['indhold']()) and 'PRIVATE_SENTINEL' not in json.dumps(shown['indhold']())


@pytest.mark.asyncio
async def test_to_proces_proxy_kendt_katalog_giver_kort(card_env, monkeypatch):
    frame, _ = _sealed_card_frame(card_env)
    crs, rsp = _wire_two_process(monkeypatch, frame, card_env, [])
    loc = rsp.RunStreamLocation(run_id=RUN, session_id=card_env, lifecycle='running',
                                producer_process='runtime', local_available=False, journal_status='open')
    resp = await crs.subscribe_authorized(loc, 0, request=SimpleNamespace(headers=_Headers({ucv.HEADER: '1'})))
    body = await _body(resp)
    assert '"kind": "registered_tool_card"' in body
    assert 'projection_omitted' not in body
    assert 'HEMMELIG' not in body and 'PRIVATE_SENTINEL' not in body


@pytest.mark.asyncio
@pytest.mark.parametrize('katalog,kort', [('999', False), ('1', True)])
async def test_sessions_live_ruten_bærer_katalogheader_gennem_proxy(card_env, monkeypatch, katalog, kort):
    """/sessions/{id}/live (apiRealtime.followRun) -> proxy -> ejerproces: header + fallback."""
    frame, _ = _sealed_card_frame(card_env)
    seen: list = []
    crs, rsp = _wire_two_process(monkeypatch, frame, card_env, seen)
    loc = rsp.RunStreamLocation(run_id=RUN, session_id=card_env, lifecycle='running',
                                producer_process='runtime', local_available=False, journal_status='open')
    monkeypatch.setattr(crs, 'live_run_for_session', lambda _sid: loc)
    resp = await crs.chat_session_live(card_env, request=SimpleNamespace(headers=_Headers({ucv.HEADER: katalog})))
    body = await _body(resp)
    assert seen[0].get(ucv.HEADER) == katalog
    if kort:
        assert '"kind": "registered_tool_card"' in body
    else:
        assert 'registered_tool_card' not in body
        assert 'Morgenrutine — Udført' in body
        assert 'HEMMELIG' not in body and 'PRIVATE_SENTINEL' not in body
