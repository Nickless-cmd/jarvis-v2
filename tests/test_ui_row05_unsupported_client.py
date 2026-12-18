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
import os
import socket
import threading
import time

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


@pytest.fixture
def served(app):
    import uvicorn
    from fastapi.responses import HTMLResponse
    app.add_api_route('/', lambda: HTMLResponse(PAGE), methods=['GET'])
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
    yield f'http://127.0.0.1:{port}/'
    server.should_exit = True
    th.join(timeout=5)


@pytest.mark.parametrize('v,mode,kort', [('999', 'text', False), ('abc', 'text', False), ('1', 'cards', True)])
def test_browser_klient_uden_katalogstoette_faar_ren_tekst(served, monkeypatch, v, mode, kort):
    from playwright.sync_api import sync_playwright
    monkeypatch.setenv('PLAYWRIGHT_BROWSERS_PATH', os.environ.get('PLAYWRIGHT_BROWSERS_PATH') or '/home/bs/.cache/ms-playwright')
    with sync_playwright() as p:
        b = p.chromium.launch()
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
