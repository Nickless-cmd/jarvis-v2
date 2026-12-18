"""Raekke 05 (required fallback when unsupported client).

A) Svar-handshaken maalt paa en AEGTE HTTP-respons gennem den rigtige rute
   (`GET /chat/runs/{id}/subscribe`, FastAPI TestClient/httpx).
B) Browserprobe (Chromium mod rigtig uvicorn): en klient der annoncerer en
   katalogversion den ikke kender (og en uden stoette) faar ren tekst uden kort
   i DOM'en; en understoettet klient faar kortet.

Probe-siden er en minimal klient (fetch + SSE-parse + DOM), IKKE desk-bundlen.
"""
from __future__ import annotations

import json
import multiprocessing
import os
import socket
import threading
import time
from contextlib import contextmanager

import pytest

from core.services import ui_catalog_version as ucv
from tests.test_ui_catalog_version import RUN, _sealed_card_frame, card_env  # noqa: F401


@pytest.fixture
def app(card_env, monkeypatch):
    from fastapi import FastAPI
    from apps.api.jarvis_api.routes import chat_run_streams as crs
    from core.services.run_stream_proxy import RunStreamLocation

    frame, _ = _sealed_card_frame(card_env)

    async def frames(*_a, **_k):
        yield frame

    loc = RunStreamLocation(run_id=RUN, session_id=card_env, lifecycle='running',
                            producer_process='api', local_available=True, journal_status='open')
    monkeypatch.setattr(crs, 'locate_run', lambda _r: loc)
    monkeypatch.setattr(crs, 'local_frame_generator', frames)
    monkeypatch.setattr(crs, 'kraev_adgang', lambda _s: None)
    a = FastAPI()
    a.include_router(crs.router)
    return a


@pytest.mark.parametrize('sendt,mode', [(None, 'cards'), ('1', 'cards'), ('999', 'text'), ('abc', 'text')])
def test_http_svar_header_paa_aegte_respons(app, sendt, mode):
    from fastapi.testclient import TestClient
    h = {ucv.HEADER: sendt} if sendt is not None else {}
    with TestClient(app) as c:
        r = c.get(f'/chat/runs/{RUN}/subscribe', headers=h)
    assert r.status_code == 200
    assert r.headers[ucv.MODE_HEADER] == mode
    assert r.headers[ucv.SUPPORTED_HEADER] == '1'
    if mode == 'text':
        assert 'registered_tool_card' not in r.text
        assert 'HEMMELIG' not in r.text and 'PRIVATE_SENTINEL' not in r.text


ANSWER = 'Du har én sideopgave: Min opgave.'


def _serve_owner(listener, ready, sid, frame):
    import uvicorn
    from fastapi import FastAPI
    from apps.api.jarvis_api.routes import internal_run_stream as owner
    from core.services import run_event_log

    owner.internal_dispatch_token = lambda: 'fixture-only'
    run_event_log.create(RUN, sid)
    assert run_event_log.append(RUN, frame)
    for event in (
        {'type': 'content_block_start', 'index': 4, 'content_block': {'type': 'text', 'text': ''}},
        {'type': 'content_block_delta', 'index': 4, 'delta': {'type': 'text_delta', 'text': ANSWER}},
        {'type': 'message_stop'},
    ):
        assert run_event_log.append(RUN, f"event: {event['type']}\ndata: {json.dumps(event)}\n\n")
    assert run_event_log.mark_done(RUN)
    app = FastAPI()
    app.include_router(owner.router)
    app.add_event_handler('startup', ready.set)
    uvicorn.Server(uvicorn.Config(app, log_level='error')).run(sockets=[listener])


@pytest.fixture
def proxy_app(card_env, monkeypatch):
    from fastapi import FastAPI
    from apps.api.jarvis_api.routes import chat_run_streams as crs
    from core.services import jarvisx_bridge
    from core.services.run_stream_proxy import RunStreamLocation

    frame, _ = _sealed_card_frame(card_env)
    ctx = multiprocessing.get_context('fork')
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        listener.listen(16)
        port = listener.getsockname()[1]
        ready = ctx.Event()
        proc = ctx.Process(target=_serve_owner, args=(listener, ready, card_env, frame))
        proc.start()
        try:
            assert ready.wait(10), 'owner process did not start'
            monkeypatch.setattr(jarvisx_bridge, '_port_for_process', lambda _: port)
            monkeypatch.setattr(jarvisx_bridge, 'internal_dispatch_token', lambda: 'fixture-only')
            loc = RunStreamLocation(RUN, card_env, 'running', 'runtime', False, 'open')
            monkeypatch.setattr(crs, 'locate_run', lambda _: loc)
            monkeypatch.setattr(crs, 'kraev_adgang', lambda _: None)
            app = FastAPI()
            app.include_router(crs.router)
            yield app
        finally:
            proc.terminate()
            proc.join(10)
            if proc.is_alive():
                proc.kill()
                proc.join()


@pytest.mark.parametrize('header,mode', [(None, 'cards'), ('', 'cards'), ('1', 'cards'), (' 1 ', 'cards'), ('99', 'text'), ('x' * 65, 'text'), ('æ', 'text')])
def test_two_process_http_catalog(proxy_app, header, mode):
    from fastapi.testclient import TestClient
    headers = {} if header is None else [(ucv.HEADER.encode(), header.encode('latin-1'))]
    with TestClient(proxy_app) as client:
        response = client.get(f'/chat/runs/{RUN}/subscribe', headers=headers)
    assert response.status_code == 200
    assert response.headers[ucv.MODE_HEADER] == mode
    assert response.headers[ucv.SUPPORTED_HEADER] == '1'
    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith('data: ')]
    assert any(e.get('kind') == 'registered_tool_card' for e in events) == (mode == 'cards')
    assert ''.join(e.get('delta', {}).get('text', '') for e in events if e.get('index') == 4) == ANSWER
    assert ('Morgenrutine' in response.text)
    assert events[-1]['type'] == 'message_stop'


LEGACY_PAGE = """<!doctype html><html><body><div id=chat></div><script>
// Legacy reducer: only the text block protocol is implemented. Unknown events
// are ignored; there is no catalog negotiation or registered card renderer.
(async () => {
  const r = await fetch('/chat/runs/%s/subscribe');
  const stream = await r.text();
  const blocks = new Map();
  for (const line of stream.split('\\n')) {
    if (!line.startsWith('data: ')) continue;
    const e = JSON.parse(line.slice(6));
    if (e.type === 'content_block_start' && e.content_block.type === 'text') {
      blocks.set(e.index, e.content_block.text || '');
    } else if (e.type === 'content_block_delta' && e.delta.type === 'text_delta' && blocks.has(e.index)) {
      blocks.set(e.index, blocks.get(e.index) + e.delta.text);
    }
  }
  const chat = document.getElementById('chat');
  for (const text of blocks.values()) {
    const p = document.createElement('p'); p.textContent = text; chat.appendChild(p);
  }
  document.body.dataset.ready = '1';
})();
</script></body></html>""" % RUN


PAGE = """<!doctype html><html><body><div id=chat></div><script>
const v = new URLSearchParams(location.search).get('v');
(async () => {
  const headers = {}; if (v !== null) headers['X-Jarvis-UI-Catalog'] = v;
  const r = await fetch('/chat/runs/%s/subscribe', {headers});
  const mode = r.headers.get('X-Jarvis-UI-Catalog-Mode');
  const chat = document.getElementById('chat');
  chat.setAttribute('data-mode', mode || '');
  for (const part of (await r.text()).split('\\n\\n')) {
    const d = part.split('\\n').find(l => l.startsWith('data: ')); if (!d) continue;
    const e = JSON.parse(d.slice(6));
    if (e.kind === 'registered_tool_card') {
      const c = document.createElement('div'); c.className = 'card'; c.textContent = 'KORT'; chat.appendChild(c);
    } else if (e.type === 'content_block_delta' && e.delta && e.delta.text) {
      const t = document.createElement('p'); t.className = 'text'; t.textContent = e.delta.text; chat.appendChild(t);
    }
  }
  document.body.setAttribute('data-ready', '1');
})();
</script></body></html>""" % RUN


@contextmanager
def _serve_http(app, page_html):
    import uvicorn
    from fastapi.responses import HTMLResponse
    app.add_api_route('/', lambda: HTMLResponse(page_html), methods=['GET'])
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
    import contextvars
    captured = contextvars.copy_context()

    async def asgi(scope, receive, send):  # bring testens bruger-/session-kontekst ind i uvicorn-traaden
        for var, val in captured.items():
            var.set(val)
        await app(scope, receive, send)

    server = uvicorn.Server(uvicorn.Config(asgi, host='127.0.0.1', port=port, log_level='error'))
    th = threading.Thread(target=server.run, daemon=True)
    th.start()
    t0 = time.monotonic()
    while not server.started and time.monotonic() - t0 < 10:
        time.sleep(0.05)
    assert server.started
    try:
        yield f'http://127.0.0.1:{port}/'
    finally:
        server.should_exit = True
        th.join(timeout=5)


@pytest.fixture
def served(app):
    with _serve_http(app, PAGE) as url:
        yield url


@pytest.mark.parametrize('v,mode,kort', [('999', 'text', False), ('abc', 'text', False), ('1', 'cards', True)])
def test_browser_klient_uden_katalogstoette_faar_ren_tekst(served, monkeypatch, v, mode, kort):
    from playwright.sync_api import sync_playwright
    monkeypatch.setenv('PLAYWRIGHT_BROWSERS_PATH', os.environ.get('PLAYWRIGHT_BROWSERS_PATH') or '/home/bs/.cache/ms-playwright')
    with sync_playwright() as p:
        b = p.chromium.launch(args=['--no-sandbox'])
        try:
            pg = b.new_page()
            pg.goto(f'{served}?v={v}')
            pg.wait_for_selector('body[data-ready="1"]', state='attached', timeout=15000)
            assert pg.get_attribute('#chat', 'data-mode') == mode
            assert (pg.locator('.card').count() == 1) is kort
            body = pg.inner_text('#chat')
            assert 'HEMMELIG' not in body and 'PRIVATE_SENTINEL' not in body
            if not kort:
                assert pg.locator('.card').count() == 0
                assert 'Morgenrutine' in body  # kortets verificerede tekst vises
        finally:
            b.close()


def test_legacy_browser_receives_card_and_preserves_answer(proxy_app, monkeypatch):
    from playwright.sync_api import sync_playwright
    monkeypatch.setenv('PLAYWRIGHT_BROWSERS_PATH', os.environ.get('PLAYWRIGHT_BROWSERS_PATH') or '/home/bs/.cache/ms-playwright')
    with _serve_http(proxy_app, LEGACY_PAGE) as url:
        with sync_playwright() as p:
            browser = p.chromium.launch(args=['--no-sandbox'])
            try:
                page = browser.new_page()
                with page.expect_response(lambda r: '/subscribe' in r.url) as received:
                    page.goto(url)
                response = received.value
                assert response.status == 200
                assert ucv.HEADER.lower() not in response.request.headers
                assert 'registered_tool_card' in response.text()
                page.wait_for_selector('body[data-ready="1"]', state='attached', timeout=15000)
                assert page.locator('#chat').inner_text() == ANSWER
                assert page.locator('#chat > *').count() == 1
            finally:
                browser.close()
