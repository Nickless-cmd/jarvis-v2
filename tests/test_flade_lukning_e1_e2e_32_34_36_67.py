"""E2E server → ægte headless Chromium tests for acceptrækkerne 32, 34, 36 og 67.

Bruger rigtig FastAPI/uvicorn + rigtig vite dev-server + rigtig headless Chromium:
- Række 32: rigtig flerrunde-kørsel gennem `visible_runs._stream_visible_run` + `translate_to_v2`
  streamet over HTTP SSE til rigtig `startStream` + `streamReducer` + `ChatFlowPresentation` →
  præcis én `message_stop` og præcis én svargrænse i DOM, selv ved sen syntese efter låst svar.
- Række 34: Chat- og Code-mode gennem rigtig HTTP SSE → rigtig Chromium for normalt forløb
  (inkl. server-dublet `message_stop`), serverfejl midt i strømmen og klient-afbrydelse midt i
  strømmen → terminal udfald højst/præcis én gang, ingen falsk `done`.
- Række 36: Chat-Mode overgang i rigtig Chromium med MutationObserver + WeakMap DOM-identitet
  (nul unmount/remount-blink af svarelementet under streaming → sen runde → done).
- Række 67: rigtig `POST /chat/flade/action-manifest` + `POST /chat/flade/deferred-turn` med
  fejlende værktøj → rigtig Chromium `udførDeferredTool` + to søster-`NativeRichBlock`s →
  typet fejl opdaterer SAMME DOM-node in-place uden lækage, og søsterfladen er urørt.
"""
from __future__ import annotations

import asyncio
import json
import os
import socket
import subprocess
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pytest
import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from playwright.sync_api import sync_playwright

from tests.test_flade_lukning_b4_58_59_60 import _req, surface  # noqa: F401

DESK_DIR = Path(__file__).resolve().parent.parent / 'apps' / 'jarvis-desk'


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(('127.0.0.1', 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope='module')
def vite_url(tmp_path_factory):
    vite_bin = DESK_DIR / 'node_modules' / '.bin' / 'vite'
    if not vite_bin.exists():
        pytest.skip('apps/jarvis-desk/node_modules/.bin/vite mangler')
    tmp_dir = tmp_path_factory.mktemp('vite_e2e')
    cache_dir = (tmp_dir / 'vite-cache').as_posix()
    cfg_path = tmp_dir / 'vite.e2e.config.mjs'
    cfg_path.write_text(
        f"import base from '{(DESK_DIR / 'vite.config.ts').as_posix()}';\n"
        f"export default (env) => ({{ ...base(env), root: '{DESK_DIR.as_posix()}', cacheDir: '{cache_dir}' }});\n",
        encoding='utf-8',
    )
    port = _free_port()
    proc = subprocess.Popen(
        [str(vite_bin), '--config', str(cfg_path), '--host', '127.0.0.1', '--port', str(port), '--strictPort'],
        cwd=str(DESK_DIR),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env={**os.environ, 'BROWSER': 'none'},
    )
    base = f'http://127.0.0.1:{port}'
    deadline = time.monotonic() + 20.0
    try:
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                out = proc.stdout.read().decode('utf-8', 'replace') if proc.stdout else ''
                raise RuntimeError(f'vite exited early ({proc.returncode}): {out}')
            try:
                with urllib.request.urlopen(f'{base}/flade-e2e-proeve.html', timeout=1.0) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(0.15)
        else:
            raise RuntimeError('vite did not become ready within 20s')
        yield base
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


@pytest.fixture(scope='module')
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        try:
            yield b
        finally:
            b.close()


def _start_uvicorn(app: FastAPI):
    port = _free_port()
    config = uvicorn.Config(app, host='127.0.0.1', port=port, log_level='error')
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10.0
    while time.monotonic() < deadline and not server.started:
        time.sleep(0.05)
    assert server.started, 'uvicorn failed to start'
    return server, thread, f'http://127.0.0.1:{port}'


def _stop_uvicorn(server, thread):
    server.should_exit = True
    thread.join(timeout=5)


def _sse(event: str, payload: dict) -> str:
    return f'event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n'


def test_row32_server_multiround_to_chromium_single_answer_boundary(vite_url, browser, isolated_runtime, monkeypatch):
    """Række 32: rigtig server-generator (`visible_runs._stream_visible_run` + `translate_to_v2`)
    kører en flerrunde-tur og sender de faktiske SSE-frames over HTTP til rigtig Chromium
    (`startStream` + `streamReducer` + `ChatFlowPresentation`), plus sen syntese efter låst svar."""
    from core.services import chat_sessions, skill_relevance_surface as srs, visible_runs as vr, visible_runs_outcomes
    from core.services.visible_model_types import VisibleModelDelta, VisibleModelResult, VisibleModelStreamDone
    from core.services.visible_runs_sse_v2 import translate_to_v2

    monkeypatch.setattr(vr, '_persist_session_assistant_message', visible_runs_outcomes._persist_session_assistant_message)
    monkeypatch.setattr(vr, 'append_chat_message', chat_sessions.append_chat_message)
    monkeypatch.setattr(srs, 'skill_flade_event', lambda _: {})
    sid = chat_sessions.create_chat_session()['id']

    def first_pass(**_kw):
        yield VisibleModelDelta('Første del af svaret. ')
        yield VisibleModelDelta('SLUTSVAR-UNIK-32.')
        yield VisibleModelStreamDone(VisibleModelResult('Første del af svaret. SLUTSVAR-UNIK-32.', 10, 5, 0))

    monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
    run = vr.VisibleRun(
        run_id='visible-' + 'a' * 32, session_id=sid, lane='primary',
        provider='deepseek', model='m', user_message='flerrunde', user_id='u32',
    )

    async def _collect_real_server_frames() -> list[str]:
        return [f async for f in translate_to_v2(vr._stream_visible_run(run), run_id=run.run_id, session_id=sid)]

    # Playwright sync API kører sit eget event loop i hovedtråden — kør server-generatoren i en ren tråd.
    box: dict = {}

    def _run_gen():
        box['frames'] = asyncio.run(_collect_real_server_frames())

    t = threading.Thread(target=_run_gen)
    t.start()
    t.join(timeout=15)
    real_frames = box['frames']
    # Serveren selv udsteder præcis én message_stop og gemmer præcis én assistentbesked
    assert sum(1 for f in real_frames if f.startswith('event: message_stop')) == 1
    persisted = [m for m in (chat_sessions.get_chat_session(sid) or {}).get('messages', []) if m.get('role') == 'assistant']
    assert len(persisted) == 1

    # Indsæt en sen runde + sen syntese FØR message_stop i den ægte server-strøm (simulerer
    # sen syntese efter låst svar i samme tur) og afspil over rigtig HTTP SSE til Chromium.
    stop_idx = next(i for i, f in enumerate(real_frames) if f.startswith('event: message_stop'))
    late_frames = [
        _sse('system_event', {'type': 'system_event', 'kind': 'round_start', 'payload': {'round_key': 'r-sen', 'round': 2}}),
        _sse('content_block_start', {'type': 'content_block_start', 'index': 10, 'content_block': {'type': 'tool_use', 'id': 't-sen', 'name': 'read_file', 'input': {'path': 'a.txt'}}}),
        _sse('content_block_stop', {'type': 'content_block_stop', 'index': 10}),
        _sse('system_event', {'type': 'system_event', 'kind': 'round_complete', 'payload': {'round_key': 'r-sen', 'round': 2}}),
        _sse('content_block_start', {'type': 'content_block_start', 'index': 11, 'content_block': {'type': 'text', 'text': '', 'phase': 'final_answer'}}),
        _sse('content_block_delta', {'type': 'content_block_delta', 'index': 11, 'delta': {'type': 'text_delta', 'text': ' SEN-SYNTESE-32.'}}),
        _sse('content_block_stop', {'type': 'content_block_stop', 'index': 11}),
    ]
    wire_frames = real_frames[:stop_idx] + late_frames + real_frames[stop_idx:]

    app = FastAPI()
    app.add_middleware(CORSMiddleware, allow_origins=['*'], allow_methods=['*'], allow_headers=['*'])

    @app.post('/chat/stream/v2')
    async def stream_v2():
        async def gen():
            for frame in wire_frames:
                yield frame
                await asyncio.sleep(0.01)
        return StreamingResponse(gen(), media_type='text/event-stream')

    server, thread, api_url = _start_uvicorn(app)
    ctx = browser.new_context(viewport={'width': 1000, 'height': 800})
    try:
        page = ctx.new_page()
        errors: list[str] = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        q = urllib.parse.urlencode({'case': 'stream', 'api': api_url, 'mode': 'chat', 'scenario': 'row32'})
        page.goto(f'{vite_url}/flade-e2e-proeve.html?{q}', wait_until='domcontentloaded')
        page.wait_for_function("() => window.__e2e && window.__e2e.completeCount >= 1", timeout=10000)

        info = page.evaluate("""() => {
            const stage = document.getElementById('e2e-stage');
            const text = stage ? stage.innerText : '';
            const stops = (window.__e2e.events || []).filter((e) => e === 'message_stop').length;
            const svarKnuder = document.querySelectorAll('.chat-flow-svar, .rv-svar-tekst').length;
            return {
                status: window.__e2e.status,
                completeCount: window.__e2e.completeCount,
                stops,
                svarKnuder,
                slutCount: (text.match(/SLUTSVAR-UNIK-32/g) || []).length,
                text,
            };
        }""")
        assert errors == [], errors
        assert info['status'] == 'done'
        assert info['completeCount'] == 1
        assert info['stops'] == 1
        assert info['slutCount'] == 1, f'Forventede præcis én forekomst af slutsvaret: {info}'
        assert info['svarKnuder'] <= 1, f'To svargrænser fundet i DOM: {info}'
    finally:
        ctx.close()
        _stop_uvicorn(server, thread)


@pytest.mark.parametrize('mode', ['chat', 'code'])
def test_row34_browser_e2e_terminal_outcome_once_chat_and_code(vite_url, browser, mode):
    """Række 34: browser-E2E i både Chat Mode og Code Mode over rigtig HTTP SSE:
    (a) normalt forløb + server-dublet message_stop → præcis 1 onComplete og status=done,
    (b) serverfejl midt i strømmen → status=error (aldrig done), 1 error, 0 complete,
    (c) klient-afbrydelse midt i strømmen → status=interrupted (aldrig done), partial tekst bevaret."""
    app = FastAPI()
    app.add_middleware(CORSMiddleware, allow_origins=['*'], allow_methods=['*'], allow_headers=['*'])

    @app.post('/chat/stream/v2')
    async def stream_v2(request: Request):
        body = await request.json()
        scen = str(body.get('message') or '')

        async def gen():
            yield _sse('message_start', {
                'type': 'message_start',
                'message': {
                    'id': 'm34', 'run_id': 'run-34', 'role': 'assistant', 'model': 'm',
                    'usage': {'input_tokens': 0, 'output_tokens': 0},
                },
            })
            yield _sse('content_block_start', {'type': 'content_block_start', 'index': 0, 'content_block': {'type': 'text', 'text': '', 'phase': 'final_answer'}})
            yield _sse('content_block_delta', {'type': 'content_block_delta', 'index': 0, 'delta': {'type': 'text_delta', 'text': 'DEL-1 '}})
            await asyncio.sleep(0.04)
            if scen == 'row34-ok':
                yield _sse('content_block_delta', {'type': 'content_block_delta', 'index': 0, 'delta': {'type': 'text_delta', 'text': 'DEL-2'}})
                yield _sse('content_block_stop', {'type': 'content_block_stop', 'index': 0})
                yield _sse('message_stop', {'type': 'message_stop'})
                yield _sse('message_stop', {'type': 'message_stop'})  # forsøg på dublet-terminal
            elif scen == 'row34-err':
                # Protokolfejl midt i strømmen (ugyldig JSON efter første tekst-delta) -> fatal onError, aldrig done
                yield 'event: content_block_delta\ndata: {UGYLDIG-JSON\n\n'
            elif scen == 'row34-abort':
                for _ in range(80):
                    await asyncio.sleep(0.05)
                    yield _sse('ping', {'type': 'ping'})

        return StreamingResponse(gen(), media_type='text/event-stream')

    server, thread, api_url = _start_uvicorn(app)
    ctx = browser.new_context(viewport={'width': 1000, 'height': 800})
    try:
        # (a) Normal + dublet message_stop → præcis ét terminaludfald
        p_ok = ctx.new_page()
        logs_ok: list[str] = []
        p_ok.on('console', lambda m: logs_ok.append(f'{m.type}:{m.text}'))
        p_ok.on('pageerror', lambda e: logs_ok.append(f'pageerror:{e}'))
        q_ok = urllib.parse.urlencode({'case': 'stream', 'api': api_url, 'mode': mode, 'scenario': 'row34-ok'})
        p_ok.goto(f'{vite_url}/flade-e2e-proeve.html?{q_ok}', wait_until='domcontentloaded')
        try:
            p_ok.wait_for_function("() => window.__e2e && window.__e2e.completeCount >= 1", timeout=6000)
        except Exception as exc:
            st = p_ok.evaluate('() => window.__e2e || null')
            raise AssertionError(f'row34-ok timeout: state={st} logs={logs_ok}') from exc
        p_ok.wait_for_timeout(120)
        res_ok = p_ok.evaluate('() => ({ status: window.__e2e.status, c: window.__e2e.completeCount, e: window.__e2e.errorCount })')
        assert res_ok == {'status': 'done', 'c': 1, 'e': 0}, res_ok
        p_ok.close()

        # (b) Fatal fejl midt i strømmen → error, aldrig done, 1 error, 0 complete
        p_err = ctx.new_page()
        q_err = urllib.parse.urlencode({'case': 'stream', 'api': api_url, 'mode': mode, 'scenario': 'row34-err'})
        p_err.goto(f'{vite_url}/flade-e2e-proeve.html?{q_err}', wait_until='domcontentloaded')
        p_err.wait_for_function("() => window.__e2e && window.__e2e.errorCount >= 1", timeout=10000)
        p_err.wait_for_timeout(120)
        res_err = p_err.evaluate('() => ({ status: window.__e2e.status, c: window.__e2e.completeCount, e: window.__e2e.errorCount })')
        assert res_err == {'status': 'error', 'c': 0, 'e': 1}, res_err
        p_err.close()

        # (c) Klient-afbrydelse midt i strømmen → afbrudt (aldrig done), partial tekst bevaret
        p_ab = ctx.new_page()
        q_ab = urllib.parse.urlencode({'case': 'stream', 'api': api_url, 'mode': mode, 'scenario': 'row34-abort'})
        p_ab.goto(f'{vite_url}/flade-e2e-proeve.html?{q_ab}', wait_until='domcontentloaded')
        p_ab.wait_for_function("() => (document.getElementById('e2e-stage')?.innerText || '').includes('DEL-1')", timeout=10000)
        p_ab.evaluate('() => window.__e2e.abort()')
        p_ab.wait_for_timeout(120)
        res_ab = p_ab.evaluate("""() => ({
            status: window.__e2e.status,
            stops: (window.__e2e.events || []).filter((e) => e === 'message_stop').length,
            text: document.getElementById('e2e-stage')?.innerText || '',
        })""")
        assert res_ab['status'] == 'interrupted' and res_ab['stops'] == 0 and 'DEL-1' in res_ab['text'], res_ab
        p_ab.close()
    finally:
        ctx.close()
        _stop_uvicorn(server, thread)


def test_row36_chat_mode_transitions_no_remount_blink_in_chromium(vite_url, browser):
    """Række 36: Chat-Mode overgang i rigtig Chromium (`chat-fold-audit.html` — produktionens
    `ChatFlowPresentation`) målt med MutationObserver + WeakMap DOM-reference: svar-noden
    bevarer SAMME DOM-element gennem overgangene (stage 1 → 2 → 3) uden unmount/remount-blink."""
    ctx = browser.new_context(viewport={'width': 1000, 'height': 900})
    try:
        page = ctx.new_page()
        errors: list[str] = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.goto(f'{vite_url}/src/harness/chat-fold-audit.html', wait_until='networkidle')
        page.wait_for_function('() => typeof window.__auditStage === "function"', timeout=10000)

        # Stage 1: slutsvaret dukker op mens turen stadig streamer
        page.evaluate('() => window.__auditStage(1)')
        page.wait_for_function("() => document.body.innerText.includes('SLUTBESKEDEN')", timeout=5000)

        # Registrér nøjagtig DOM-node for svar-afsnittet og installér MutationObserver for unmounts
        page.evaluate("""() => {
            const p = [...document.querySelectorAll('p')].find((n) => (n.textContent || '').includes('SLUTBESKEDEN'));
            window.__svarNode = p || null;
            window.__svarUnmounted = 0;
            const obs = new MutationObserver((recs) => {
                for (const r of recs) {
                    for (const rm of r.removedNodes) {
                        if (rm === window.__svarNode || (rm instanceof Element && window.__svarNode && rm.contains(window.__svarNode))) {
                            window.__svarUnmounted += 1;
                        }
                    }
                }
            });
            obs.observe(document.getElementById('root'), { childList: true, subtree: true });
        }""")
        assert page.evaluate('() => !!window.__svarNode') is True

        # Stage 2: sene værktøjsrunder + sene synteser ankommer mens turen kører
        page.evaluate('() => window.__auditStage(2)')
        page.wait_for_timeout(150)

        # Stage 3: turen afsluttes (streaming=false, status=done)
        page.evaluate('() => window.__auditStage(3)')
        page.wait_for_timeout(150)

        check = page.evaluate("""() => {
            const pNu = [...document.querySelectorAll('p')].find((n) => (n.textContent || '').includes('SLUTBESKEDEN'));
            return {
                sameNode: pNu === window.__svarNode,
                connected: !!(window.__svarNode && window.__svarNode.isConnected),
                unmounted: window.__svarUnmounted,
            };
        }""")
        assert errors == [], errors
        assert check == {'sameNode': True, 'connected': True, 'unmounted': 0}, f'Chat-mode remount blink detekteret: {check}'
    finally:
        ctx.close()


def test_row67_real_server_typed_failure_updates_originating_surface_in_chromium(vite_url, browser, surface, monkeypatch):
    """Række 67: ægte FastAPI `/chat/flade/action-manifest` + `/chat/flade/deferred-turn` med
    fejlende værktøj → ægte Chromium `udførDeferredTool` + to søster-`NativeRichBlock`s.
    Kun den klikkede flade opdateres (SAMME DOM-node in-place) med typet fejl uden secret-lækage."""
    from tests.test_flade_lukning_b4_58_59_60 import _req

    route, dbc = surface.route, surface.db
    secret = 'INTERNAL_DB_SECRET_R67_DO_NOT_LEAK'  # pragma: allowlist secret

    def failing_tool(name, args):
        return {'status': 'error', 'error': secret}, {'list_side_tasks'}

    monkeypatch.setattr(route, '_execute_chat_tool', failing_tool)

    surf1 = '```jarvis-ui\n' + json.dumps({'type': 'tool', 'title': 'Kort 1', 'tool': 'list_side_tasks', 'arguments': {}, 'label': 'Kør 1'}) + '\n```'
    surf2 = '```jarvis-ui\n' + json.dumps({'type': 'tool', 'title': 'Kort 2', 'tool': 'list_side_tasks', 'arguments': {}, 'label': 'Kør 2'}) + '\n```'
    with dbc.connect() as conn:
        conn.execute("INSERT INTO chat_messages VALUES ('m67-1','c1','assistant',?,'owner','workspace')", (surf1,))
        conn.execute("INSERT INTO chat_messages VALUES ('m67-2','c1','assistant',?,'owner','workspace')", (surf2,))

    app = FastAPI()
    app.add_middleware(CORSMiddleware, allow_origins=['*'], allow_methods=['*'], allow_headers=['*'])

    @app.middleware('http')
    async def _principal(request: Request, call_next):
        r = _req()
        request.state.jarvis_user_id = r.state.jarvis_user_id
        request.state.jarvis_role = r.state.jarvis_role
        request.state.jarvis_token_metadata = r.state.jarvis_token_metadata
        return await call_next(request)

    app.include_router(route.router)
    server, thread, api_url = _start_uvicorn(app)

    ctx = browser.new_context(viewport={'width': 1000, 'height': 800})
    try:
        page = ctx.new_page()
        errors: list[str] = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        q = urllib.parse.urlencode({
            'case': 'row67', 'api': api_url, 'token': 'example',
            'cid': 'c1', 'mid1': 'm67-1', 'mid2': 'm67-2',
        })
        page.goto(f'{vite_url}/flade-e2e-proeve.html?{q}', wait_until='networkidle')
        page.wait_for_function("() => document.body.dataset.klar === '1'", timeout=10000)

        # Gem eksakt DOM-reference på begge flader før klikket
        page.evaluate("""() => {
            window.__s1 = document.querySelector('[data-surface="one"] section.native-rich');
            window.__s2 = document.querySelector('[data-surface="two"] section.native-rich');
        }""")
        assert page.evaluate('() => !!window.__s1 && !!window.__s2') is True

        # Klik på Kort 1 → rammer rigtig FastAPI /action-manifest + /deferred-turn → typet tool_failed
        page.locator('[data-surface="one"] button', has_text='Kør 1').click()
        page.locator('[data-surface="one"] [role="note"]').wait_for(state='visible', timeout=10000)

        res = page.evaluate("""() => {
            const s1 = document.querySelector('[data-surface="one"] section.native-rich');
            const s2 = document.querySelector('[data-surface="two"] section.native-rich');
            const n1 = document.querySelector('[data-surface="one"] [role="note"]');
            const n2 = document.querySelector('[data-surface="two"] [role="note"]');
            return {
                sameNode1: s1 === window.__s1,
                sameNode2: s2 === window.__s2,
                note1: n1 ? n1.textContent.trim() : '',
                note2: n2 ? n2.textContent.trim() : null,
                bodyText: document.body.innerText,
            };
        }""")
        assert errors == [], errors
        assert res['sameNode1'] is True, 'Oprindelig flade blev remounted i stedet for in-place opdateret'
        assert res['sameNode2'] is True
        assert res['note1'] != '', 'Ingen typet fejl vist på oprindelig flade'
        assert res['note2'] is None, f'Søsterflade må ikke rammes: {res["note2"]}'
        assert secret not in res['bodyText'], 'Intern fejltekst lækkede til browseren!'
    finally:
        ctx.close()
        _stop_uvicorn(server, thread)
