"""Synthetic authenticated Desk smoke test inside the isolated network namespace."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, sync_playwright

OUTPUT = Path('/sandbox')
ORIGIN = 'http://127.0.0.1:18099'


def wait_for_ui(page) -> None:
    # Long-lived application streams can prevent networkidle indefinitely.
    try:
        page.wait_for_load_state('networkidle', timeout=5000)
    except PlaywrightTimeoutError:
        pass
    page.locator('textarea').first.wait_for(timeout=15000)


def run(mode: str) -> dict:
    token = (OUTPUT / 'token').read_text().strip()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path='/browser/chrome-linux64/chrome',
            args=['--no-sandbox', '--disable-dev-shm-usage'],
        )
        try:
            reduced_motion = os.environ.get('FIXTURE_REDUCED_MOTION') == '1'
            context = browser.new_context(viewport={'width': 1100, 'height': 900},
                                          reduced_motion='reduce' if reduced_motion else 'no-preference')
            session_id = ''
            if mode == 'code':
                headers = {'Authorization': f'Bearer {token}', 'X-Jarvis-Klient': 'desk'}
                response = context.request.post(f'{ORIGIN}/chat/sessions', headers=headers,
                                                data={'title': 'Synthetic Code', 'kind': 'code'})
                assert response.ok, f'code session returned {response.status}'
                session_id = response.json()['session']['id']
                response = context.request.put(f'{ORIGIN}/chat/sessions/{session_id}/remote-visible',
                                               headers=headers, data={'visible': True})
                assert response.ok, f'code visibility returned {response.status}'
            context.add_init_script(script=f"""(() => {{
                Object.defineProperty(navigator, 'onLine', {{get: () => true}});
                localStorage.setItem('jarvis:web-auth', JSON.stringify({{origin:location.origin, authToken:{json.dumps(token)}}}));
                if ({json.dumps(bool(session_id))}) localStorage.setItem('jarvis-desk:activeSession', {json.dumps(session_id)});
                window.__fixtureTiming = [];
                const note = (kind) => window.__fixtureTiming.push({{kind, at: performance.now()}});
                const originalParse = JSON.parse.bind(JSON);
                if ({json.dumps(os.environ.get('FIXTURE_RENDER_FAILURE') == '1')}) {{
                    JSON.parse = (source, ...rest) => {{
                        const value = originalParse(source, ...rest);
                        // Simulate an older renderer rejecting this otherwise valid fixture.
                        if (typeof source === 'string' && (source.startsWith('{{"type":"stats"') ||
                            ({json.dumps(os.environ.get('FIXTURE_BOX') == '1')} && source.startsWith('{{"type":"box"')))
                            && source.includes('Fixture total')) return {{...value, type:'fixture-unsupported'}};
                        return value;
                    }};
                }}
                const legacyMcpBlock = {{type:'file',filename:'mcp.html',mime_type:'text/html;profile=mcp-app',
                    attachment_id:'synthetic-mcp',kilde:'generated',mcp_app:{{server:'synthetic',tool:'fixture',
                    arguments:{{secret:'synthetic-mcp-sentinel'}},result:{{secret:'synthetic-mcp-sentinel'}}}}}};
                const originalFetch = window.fetch.bind(window);
                window.fetch = async (...args) => {{
                    const url = String(args[0]);
                    if (url.includes('/chat/render-ack')) {{
                        let outcome = 'unknown';
                        try {{ outcome = originalParse(args[1].body).outcome; }} catch {{}}
                        note('ack-request:' + (['rendered','render_failed'].includes(outcome) ? outcome : 'unknown'));
                    }}
                    const catalogUnknownClient = {json.dumps(os.environ.get('FIXTURE_CATALOG_UNKNOWN_CLIENT') == '1')};
                    const catalogUnknownServer = {json.dumps(os.environ.get('FIXTURE_CATALOG_UNKNOWN_SERVER') == '1')};
                    if (catalogUnknownClient && (url.includes('/chat/stream/v2') || url.includes('/chat/sessions/'))) {{
                        const rewritten = [...args];
                        const init = rewritten[1];
                        if (init && typeof init === 'object' && init.headers) {{
                            const headers = new Headers(init.headers);
                            headers.set('X-Jarvis-UI-Catalog', '999');
                            rewritten[1] = {{...init, headers}};
                        }} else if (typeof Request !== 'undefined' && rewritten[0] instanceof Request) {{
                            const headers = new Headers(rewritten[0].headers);
                            headers.set('X-Jarvis-UI-Catalog', '999');
                            rewritten[0] = new Request(rewritten[0], {{headers}});
                        }} else {{
                            rewritten[1] = {{...(init || {{}}), headers: {{'X-Jarvis-UI-Catalog': '999'}}}};
                        }}
                        args = rewritten;
                    }}
                    let response = await originalFetch(...args);
                    // Scenarie 90 (ukendt version fra serveren) omskrives i fixturens
                    // API-lag, ikke her: klienten skal modtage den aegte version.
                    if ({json.dumps(os.environ.get('FIXTURE_LEGACY_MCP_CLIENT') == '1')}
                        && url.includes('/chat/stream/v2') && response.body) {{
                        // Deliberately model a legacy wire block; it is not an
                        // assertion about the current server's projection.
                        const buffered = await response.text();
                        const event = {{type:'content_block_start',index:1,content_block:legacyMcpBlock}};
                        const injected = 'event: content_block_start\\ndata: '+JSON.stringify(event)+'\\n\\n'
                            +'event: content_block_stop\\ndata: '+JSON.stringify({{type:'content_block_stop',index:1}})+'\\n\\n';
                        response = new Response(buffered.replace('event: message_stop\\n',injected+'event: message_stop\\n'),
                            {{status:response.status,headers:response.headers}});
                    }}
                    if ({json.dumps(os.environ.get('FIXTURE_LEGACY_MCP_CLIENT') == '1')}
                        && /\\/chat\\/sessions\\/[^/?]+(?:\\?.*)?$/.test(url) && response.status === 200) {{
                        const payload = await response.json();
                        const messages = payload?.session?.messages;
                        const target = Array.isArray(messages) ? [...messages].reverse().find(m => m.role === 'assistant') : null;
                        if (target) {{
                            const blocks = Array.isArray(target.content_json) ? target.content_json : [];
                            target.content_json = [...blocks, legacyMcpBlock];
                        }}
                        response = new Response(JSON.stringify(payload), {{status:response.status,headers:response.headers}});
                    }}
                    if ({json.dumps(os.environ.get('FIXTURE_LATE_RENDER_FAILURE') == '1')}
                        && url.includes('/chat/stream/v2') && response.body) {{
                        // Deliberately deliver the entire synthetic SSE stream in one
                        // chunk, so React mounts the surface after message_stop.
                        const buffered = await response.text();
                        response = new Response(buffered, {{status: response.status, headers: response.headers}});
                    }}
                    if (url.includes('/chat/stream/v2') && response.body) {{
                        const reader = response.clone().body.getReader(), decoder = new TextDecoder();
                        (async () => {{
                            let buffer = '';
                            while (true) {{
                                const part = await reader.read();
                                if (part.done) break;
                                buffer += decoder.decode(part.value, {{stream:true}});
                                let split;
                                while ((split = buffer.indexOf('\\n\\n')) >= 0) {{
                                    const frame = buffer.slice(0, split); buffer = buffer.slice(split + 2);
                                    if (frame.startsWith('event: flade_ack_offer\\n')) note('offer');
                                    if (frame.startsWith('event: message_stop\\n')) note('stop');
                                }}
                                if (buffer.length > 200000) buffer = '';
                            }}
                        }})().catch(() => note('observation-error'));
                    }}
                    if (/\\/chat\\/sessions\\/[^/?]+(?:\\?.*)?$/.test(url) && response.status === 200) {{
                        // Playwright drops a response body once the page navigates again,
                        // so the reloaded history is captured while it is still live.
                        try {{
                            const sent = {{}};
                            const init = args[1];
                            const raw = (init && init.headers)
                                || (typeof Request !== 'undefined' && args[0] instanceof Request ? args[0].headers : null);
                            if (raw instanceof Headers) raw.forEach((v, k) => {{ sent[k.toLowerCase()] = v; }});
                            else if (raw && typeof raw === 'object') {{
                                Object.keys(raw).forEach(k => {{ sent[k.toLowerCase()] = String(raw[k]); }});
                            }}
                            response.clone().json().then(payload => {{
                                (window.__fixtureHistory = window.__fixtureHistory || []).push({{url, headers: sent, payload}});
                            }}).catch(() => {{}});
                        }} catch (error) {{}}
                    }}
                    return response;
                }};
            }})()""")
            page = context.new_page()
            responses = []
            stream_requests = []
            page.on('request', lambda request: stream_requests.append(request)
                    if request.method == 'POST' and request.url.endswith('/chat/stream/v2') else None)
            ack_statuses = []
            errors = []
            history_statuses = []
            history_responses = []
            decisions = []
            revision_requests = []
            flade_outcomes = []
            mcp_requests = []
            page.on('response', lambda response: responses.append(response)
                    if '/chat/stream/v2' in response.url else None)
            page.on('response', lambda response: ack_statuses.append(response.status)
                    if '/chat/render-ack' in response.url else None)
            page.on('response', lambda response: history_statuses.append({'path': response.url.split('?')[0].removeprefix(ORIGIN), 'status': response.status})
                    if '/chat/sessions/' in response.url else None)
            page.on('response', lambda response: history_responses.append(response)
                    if '/chat/sessions/' in response.url and response.status == 200 and response.url.split('?')[0].count('/') == 5 else None)
            all_requests = []
            page.on('request', lambda request: all_requests.append(request.url))
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.on('request', lambda request: decisions.append(request.method)
                    if '/chat/routine-pause-approvals/' in request.url and request.url.endswith('/decision') else None)
            page.on('request', lambda request: revision_requests.append(request.method)
                    if '/flade/revision' in request.url else None)
            page.on('request', lambda request: flade_outcomes.append((request.post_data_json or {}).get('udfald'))
                    if '/flade-log' in request.url and request.method == 'POST' else None)
            page.on('request', lambda request: mcp_requests.append(request.url)
                    if '/attachments/media/synthetic-mcp' in request.url or '/account/mcp/' in request.url else None)
            page.goto(ORIGIN, wait_until='domcontentloaded')
            wait_for_ui(page)
            consent = page.get_by_role('button', name='Forstået')
            if consent.count():
                consent.click()
            intro = page.get_by_role('button', name='Kom i gang')
            if intro.count():
                intro.click()
            if mode == 'code':
                code = page.get_by_role('button', name='Åbn Code')
                if code.count():
                    code.click()
                page.wait_for_timeout(3000)
            page.locator('textarea').fill(f'Vis den syntetiske {mode}-fixture.')
            page.get_by_role('button', name='Send', exact=True).click()
            if os.environ.get('FIXTURE_REGISTERED_CARD') or os.environ.get('FIXTURE_PAUSE_APPROVAL') == '1':
                for _ in range(60):
                    if responses: break
                    page.wait_for_timeout(500)
            elif os.environ.get('FIXTURE_REVISION_UNAVAILABLE') == '1':
                try:
                    page.get_by_text('Fixture kontrol', exact=False).first.wait_for(timeout=30000)
                except Exception:
                    page.screenshot(path=str(OUTPUT / f'{mode}-initial-failure.png'))
                    (OUTPUT / f'{mode}-initial-failure.txt').write_text(page.locator('body').inner_text())
                    if responses:
                        wire = responses[-1].text()
                        safe_wire = '\n\n'.join(frame for frame in wire.split('\n\n')
                                                  if not frame.startswith('event: flade_ack_offer\n'))
                        (OUTPUT / f'{mode}-initial-stream.txt').write_text(safe_wire)
                    raise
            elif os.environ.get('FIXTURE_RENDER_FAILURE') == '1':
                page.wait_for_function("window.__fixtureTiming.some(x => x.kind === 'ack-request:render_failed')", timeout=30000)
            else:
                page.get_by_text('Fixture total', exact=False).first.wait_for(timeout=30000)
                page.evaluate("window.__fixtureTiming.push({kind:'visible',at:performance.now()})")
            if os.environ.get('FIXTURE_STATS_A11Y') == '1':
                stats = page.get_by_role('region', name='Nøgletal', exact=True)
                stats.first.wait_for(timeout=20000)
                assert stats.count() == 1, 'stats region lacks an accessible name'
                assert stats.locator('dl dt').all_inner_texts() == ['Fixture total']
                assert stats.locator('dl dd').all_inner_texts() == ['42']
                ax = page.context.new_cdp_session(page).send('Accessibility.getFullAXTree')['nodes']
                assert any(n.get('role', {}).get('value') == 'region' and n.get('name', {}).get('value') == 'Nøgletal' for n in ax)
                assert any(n.get('name', {}).get('value') == 'Fixture total' for n in ax)
                assert any(n.get('name', {}).get('value') == '42' for n in ax)
            assert responses, 'missing v2 response'
            if os.environ.get('FIXTURE_LEGACY_MCP_CLIENT') == '1':
                page.get_by_text('MCP App er midlertidigt utilgængelig.', exact=True).first.wait_for(timeout=20000)
                assert page.locator('iframe.rv-mcp-app').count() == 0
                assert not mcp_requests, 'legacy MCP block triggered an attachment or bridge request'
            wire = responses[-1].text()
            events = []
            for line in wire.splitlines():
                if line.startswith('data: '):
                    try:
                        events.append(json.loads(line[6:]))
                    except json.JSONDecodeError:
                        pass
            terminal_count = sum(event.get('type') == 'message_stop' for event in events)
            assert terminal_count == 1, f'expected one terminal, got {terminal_count}'
            offers = sum(event.get('type') == 'flade_ack_offer' for event in events)
            # Offers contain ephemeral bearer-like nonces; never persist them.
            safe_wire = '\n\n'.join(frame for frame in wire.split('\n\n')
                                      if not frame.startswith('event: flade_ack_offer\n'))
            (OUTPUT / f'{mode}-stream.txt').write_text(safe_wire)
            if os.environ.get('FIXTURE_SELECTED_SURFACE') == '1':
                assert len(stream_requests) == 1
                first = stream_requests[0].post_data_json
                assert 'selected_surface' not in first
                try:
                    page.get_by_role('button', name='Vis flade-ID’er', exact=True).first.wait_for(timeout=20000)
                except Exception:
                    (OUTPUT / f'{mode}-identity-failure.txt').write_text(page.locator('body').inner_text())
                    page.screenshot(path=str(OUTPUT / f'{mode}-identity-failure.png'))
                    (OUTPUT / f'{mode}-identity-history.json').write_text(json.dumps([{k: v for k, v in m.items() if k != 'content'} for r in history_responses for m in r.json().get('session', {}).get('messages', [])], indent=1))
                    raise
                # Raekke 11: intet synligt ved mount -- ingen ID-request, ingen 32-tegns ID i DOM.
                page.wait_for_timeout(1000)
                assert not [r for r in all_requests if r.endswith('/surface-identities')], 'identity request fired at mount'
                assert not re.search(r'[A-Za-z0-9_-]{32}', page.locator('body').inner_text()), 'ID visible at mount'
                assert page.get_by_role('button', name='Vis flade-ID’er', exact=True).first.get_attribute('aria-expanded') == 'false'
                with page.expect_response(lambda response: response.url.endswith('/surface-identities')) as disclosure:
                    page.get_by_role('button', name='Vis flade-ID’er', exact=True).first.click()
                identity_response = disclosure.value
                assert identity_response.ok, f'identity disclosure returned {identity_response.status}'
                identities = identity_response.json()['surfaces']
                assert len(identities) == 1, f'expected exactly one authorized surface: {identity_response.url} {identity_response.text()}'
                run_id = identity_response.url.split('/')[-2]
                session_id = identity_response.url.split('/')[-4]
                shown = page.get_by_role('status').filter(has_text='revision')
                shown.first.wait_for(timeout=10000)
                assert identities[0]['surface_id'] in shown.first.inner_text(), 'click did not show the ID'
                # Autorisationskontrol: fremmed (men autentificeret) bruger afvises af samme endpoint.
                foreign_token = (OUTPUT / 'token-foreign').read_text().strip()
                denied = page.evaluate(
                    '''async ([url, tok]) => { const r = await fetch(url, {method:'POST',
                        headers:{Authorization:'Bearer '+tok,'X-Jarvis-Klient':'desk'}});
                        return {status:r.status, body:await r.text()}; }''',
                    [identity_response.url, foreign_token])
                assert denied['status'] == 403, f"foreign owner got {denied['status']}"
                assert identities[0]['surface_id'] not in denied['body'], 'ID leaked to foreign owner'
                row11 = {'mount_visible': False, 'click_visible': True, 'foreign_status': denied['status']}
                selected = {'run_id': run_id, **identities[0]}
                model_calls_path = OUTPUT / 'row54-model-calls.jsonl'
                calls_before_selection = model_calls_path.read_text().splitlines()
                assert calls_before_selection, 'missing initial model invocation'
                try:
                    page.get_by_role('button', name='Vælg flade til næste besked', exact=True).click(timeout=8000)
                except Exception:
                    (OUTPUT / f'{mode}-select-failure.txt').write_text(page.locator('body').inner_text())
                    raise
                page.get_by_role('button', name='Valgt til næste besked', exact=True).wait_for()
                page.wait_for_timeout(500)
                assert len(stream_requests) == 1, 'local selection triggered a model POST'
                assert model_calls_path.read_text().splitlines() == calls_before_selection, 'local selection triggered a model invocation'
                page.locator('textarea').fill('ROW54 hvilken flade valgte jeg?')
                page.get_by_role('button', name='Send', exact=True).click()
                expected = f"ROW54 valgt ID {selected['surface_id']}, revision {selected['revision']}, run {run_id}"
                page.get_by_text(expected, exact=True).wait_for(timeout=30000)
                assert len(stream_requests) == 2
                request = stream_requests[1]
                assert request.header_value('authorization') == f'Bearer {token}'
                assert request.post_data_json['session_id'] == first['session_id']
                assert request.post_data_json['selected_surface'] == selected
                assert request.post_data_json['message'] == 'ROW54 hvilken flade valgte jeg?'
                assert request.post_data_json['attachment_ids'] == []
                assert request.post_data_json['file_refs'] == []
                assert set(selected) == {'run_id', 'surface_id', 'revision'}
                responses[-1].finished()
                calls_after_send = model_calls_path.read_text().splitlines()
                assert len(calls_after_send) == len(calls_before_selection) + 1
                assert json.loads(calls_after_send[-1])['kind'] == 'stream'
                page.locator('textarea').fill('ROW54 uden nyt valg')
                page.get_by_role('button', name='Send', exact=True).click()
                page.get_by_text('ROW54 ingen reference', exact=True).wait_for(timeout=30000)
                assert len(stream_requests) == 3
                assert 'selected_surface' not in stream_requests[2].post_data_json
                responses[-1].finished()
                assert len(model_calls_path.read_text().splitlines()) == len(calls_after_send) + 1
                assert not errors, errors
                return {'mode': mode, 'row11': row11, 'selected_surface': selected, 'selection_posts': 0,
                        'authenticated': True, 'model_reference': True, 'next_send_cleared': True,
                        'selection_model_calls': 0, 'model_calls_on_send': 1,
                        'provider': 'synthetic'}
            if os.environ.get('FIXTURE_MARKDOWN_EXAMPLE') == '1':
                if os.environ.get('FIXTURE_MARKDOWN_UNMATCHED') == '1':
                    page.get_by_text('Eksempel med `umatchet citat.', exact=False).first.wait_for(timeout=20000)
                else:
                    selector = 'code' if os.environ.get('FIXTURE_MARKDOWN_INLINE') == '1' else 'pre'
                    example = page.locator(selector).filter(has_text='Eksempel i kode')
                    assert example.count() == 1, 'code example was not preserved as code'
                    assert example.locator('.native-rich').count() == 0, 'code example became an interactive surface'
                assert page.get_by_text('Fixture total', exact=True).count() == 1
                if os.environ.get('FIXTURE_RENDER_ACK') == '1':
                    assert offers == 1, f'expected only real surface offer, got {offers}'
            if os.environ.get('FIXTURE_REVISION_UNAVAILABLE') == '1':
                page.get_by_text('Revisionshistorik er midlertidigt utilgængelig. Ændringer gemmes ikke.', exact=True).first.wait_for(timeout=20000)
                slider = page.get_by_role('slider', name='Fixture antal').first
                # Reach the control by keyboard rather than assigning focus directly.
                for _ in range(120):
                    if slider.evaluate('(element) => document.activeElement === element'):
                        break
                    page.keyboard.press('Tab')
                else:
                    raise AssertionError('revision slider was not reachable by keyboard')
                before = slider.input_value()
                slider.press('ArrowRight')
                assert slider.input_value() != before, 'keyboard did not change slider value'
                page.wait_for_timeout(1500)
                assert 'GET' in revision_requests and 'POST' not in revision_requests, f'unsafe revision requests: {revision_requests}'
                assert page.get_by_text('Gemt som revision', exact=False).count() == 0
            if os.environ.get('FIXTURE_PAUSE_APPROVAL') == '1':
                assert 'FIXTURE_ROUTINE_SECRET' not in wire
                denied = os.environ.get('FIXTURE_PAUSE_DENY') == '1'
                outcome_text = 'Pause blev afvist.' if denied else 'Rutinen er sat på pause.'
                approval = page.get_by_role('region', name='Godkend rutinepause')
                try:
                    approval.wait_for(state='visible', timeout=20000)
                except PlaywrightTimeoutError:
                    page.screenshot(path=str(OUTPUT / 'pause-missing.png'))
                    (OUTPUT / 'pause-missing.json').write_text(json.dumps({
                        'body': page.locator('body').inner_text()[:4000],
                        'history_statuses': history_statuses, 'errors': errors,
                        'histories': [response.json() for response in history_responses[-4:]],
                    }))
                    raise
                assert 'Fixture pause' in approval.inner_text()
                button = approval.get_by_role('button', name='Afvis' if denied else 'Godkend pause')
                button.wait_for(state='visible')
                page.wait_for_function("!document.querySelector('[aria-label=\"Godkend rutinepause\"] button').disabled", timeout=20000)
                assert decisions == [], 'decision sent before user approval'
                button.click()
                page.get_by_text(outcome_text, exact=True).wait_for(timeout=20000)
                assert decisions == ['POST'], f'unexpected decision requests: {decisions}'
            if os.environ.get('FIXTURE_RENDER_ACK') == '1' and not os.environ.get('FIXTURE_REGISTERED_CARD'):
                # The stream can finish before the independent ack fetch's
                # response callback has reached Playwright's event loop.
                for _ in range(20):
                    if 204 in ack_statuses:
                        break
                    page.wait_for_timeout(500)
                # Structural metadata only; never persist ticket nonce/IDs.
                observed = [{k: event.get(k) for k in ('block_index', 'start', 'end', 'revision')}
                            for event in events if event.get('type') == 'flade_ack_offer']
                (OUTPUT / f'{mode}-ack-observation.json').write_text(json.dumps({
                    'offers': observed, 'response_statuses': ack_statuses,
                    'timing': page.evaluate('window.__fixtureTiming'),
                }, indent=2))
                page.screenshot(path=str(OUTPUT / f'{mode}-ack-observation.png'))
                assert offers > 0, 'no verified render offer received'
                assert 204 in ack_statuses, f'no accepted render ack: {ack_statuses}'
                if os.environ.get('FIXTURE_SLOW_ACK') == '1':
                    entries = [json.loads(line) for line in (OUTPUT / 'ack-asgi.jsonl').read_text().splitlines()]
                    start = next(entry['at'] for entry in reversed(entries) if entry['kind'] == 'start')
                    response = next(entry['at'] for entry in reversed(entries) if entry['kind'] == 'response' and entry['status'] == 204)
                    assert response - start >= 3, 'ACK response was not delayed beyond the offer deadline'
                if os.environ.get('FIXTURE_LATE_RENDER_FAILURE') == '1':
                    timing = page.evaluate('window.__fixtureTiming')
                    stop = next(i for i, event in enumerate(timing) if event['kind'] == 'stop')
                    failure = next(i for i, event in enumerate(timing) if event['kind'] == 'ack-request:render_failed')
                    assert stop < failure, 'failure was reported before terminal observation'
                    # The user must see the recovery without manually reloading.
                    page.get_by_text('Fixture total: 42', exact=False).first.wait_for(timeout=5000)
                    if os.environ.get('FIXTURE_BOX') == '1':
                        page.get_by_text('Fixture færdig', exact=False).first.wait_for(timeout=5000)
                elif os.environ.get('FIXTURE_RENDER_FAILURE') == '1':
                    text = ''.join(event.get('delta', {}).get('text', '') for event in events
                                   if event.get('type') == 'content_block_delta'
                                   and isinstance(event.get('delta'), dict))
                    # Same-turn bounded repair: the correction round's text alternative is
                    # delivered inside the SAME stream; a handled repair must not be
                    # followed by a stale failure notice.
                    assert 'Tekstalternativ: ' in text, 'same-turn repair text missing from stream'
                    assert 'Fixture total: 42' in text.split('Tekstalternativ: ', 1)[1], 'repair facts missing from stream'
                    assert 'Fladen kunne ikke tegnes' not in text, 'stale failure notice after handled repair'
                    assert any(event.get('type') == 'message_stop' for event in events), 'turn did not finish'
            if os.environ.get('FIXTURE_PAUSE_APPROVAL') == '1':
                page.get_by_text(outcome_text, exact=True).wait_for(timeout=20000)
                assert page.get_by_role('button', name='Godkend pause').count() == 0
            elif os.environ.get('FIXTURE_REGISTERED_CARD'):
                expected = 'Fixture sideopgave' if os.environ['FIXTURE_REGISTERED_CARD'] == 'side_tasks' else 'Fixture rutine'
                catalog_unknown = (os.environ.get('FIXTURE_CATALOG_UNKNOWN_CLIENT') == '1'
                                   or os.environ.get('FIXTURE_CATALOG_UNKNOWN_SERVER') == '1')
                card_region_name = 'Sideopgaver' if os.environ['FIXTURE_REGISTERED_CARD'] == 'side_tasks' else 'Rutiner'
                if catalog_unknown:
                    if os.environ.get('FIXTURE_CATALOG_UNKNOWN_CLIENT') == '1':
                        assert stream_requests[-1].header_value('x-jarvis-ui-catalog') == '999'
                        assert not any(event.get('kind') == 'registered_tool_card' for event in events)
                        text_indices = {event['index'] for event in events
                                        if event.get('type') == 'content_block_start'
                                        and event.get('content_block', {}).get('type') == 'text'}
                        assert any(expected in ''.join(event.get('delta', {}).get('text', '')
                                                       for event in events
                                                       if event.get('type') == 'content_block_delta'
                                                       and event.get('index') == index)
                                   for index in text_indices), 'text fallback absent from wire'
                    else:
                        assert any(event.get('kind') == 'registered_tool_card'
                                   and event.get('payload', {}).get('catalog_version') == 999
                                   and expected in event.get('payload', {}).get('result', '')
                                   for event in events), 'unknown server card absent from wire'
                    page.get_by_text(expected, exact=False).first.wait_for(state='visible', timeout=20000)
                    assert page.get_by_role('region', name=card_region_name).count() == 0, 'card mounted despite unknown catalog version'
                    assert all(item['status'] < 500 for item in history_statuses), f'history returned a server error: {history_statuses}'
                    for secret in ('FIXTURE_TASK_SECRET', 'FIXTURE_ROUTINE_SECRET', 'FIXTURE_FOREIGN_SECRET'):
                        assert secret not in wire and secret not in page.locator('body').inner_text(), 'unclassified fixture field reached client'
                else:
                    assert expected in wire, 'registered card absent from wire'
                    page.get_by_text(expected, exact=False).first.wait_for(timeout=20000)
                    page.set_viewport_size({'width': 390, 'height': 844})
                    page.keyboard.press('Tab')
                    card = page.get_by_role('region', name=card_region_name)
                    assert card.count() == 1, f'expected exactly one registered card, got {card.count()}'
                    card.first.wait_for(state='visible', timeout=10000)
                    assert card.first.evaluate('(el) => el.scrollWidth <= el.clientWidth + 1'), 'card overflows narrow viewport'
                    for secret in ('FIXTURE_TASK_SECRET', 'FIXTURE_ROUTINE_SECRET', 'FIXTURE_FOREIGN_SECRET'):
                        assert secret not in wire, 'unclassified fixture field reached wire'
            if reduced_motion:
                assert page.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches")
                surface = page.locator('.native-rich').first
                surface.wait_for(state='visible', timeout=10000)
                assert surface.evaluate("""el => [...el.querySelectorAll('*')].every(node => {
                    const style = getComputedStyle(node);
                    return style.transitionDuration.split(',').every(t => parseFloat(t) === 0)
                        && style.animationName === 'none';
                })"""), 'fixture surface still animates with reduced motion'
            page.screenshot(path=str(OUTPUT / f'{mode}-before-reload.png'))
            history_count_before_reload = len(history_responses)
            page.reload(wait_until='domcontentloaded')
            try:
                wait_for_ui(page)
            except Exception:
                page.screenshot(path=str(OUTPUT / f'{mode}-reload-error.png'))
                (OUTPUT / f'{mode}-reload-error.json').write_text(json.dumps({
                    'page_errors': errors, 'body': page.locator('body').inner_text()[:4000],
                }))
                raise
            if os.environ.get('FIXTURE_LEGACY_MCP_CLIENT') == '1':
                page.get_by_text('MCP App er midlertidigt utilgængelig.', exact=True).first.wait_for(timeout=20000)
                assert page.locator('iframe.rv-mcp-app').count() == 0
                assert not mcp_requests, 'legacy history block triggered an attachment or bridge request'
            if os.environ.get('FIXTURE_REVISION_UNAVAILABLE') == '1':
                page.get_by_text('Revisionshistorik er midlertidigt utilgængelig. Ændringer gemmes ikke.', exact=True).first.wait_for(timeout=20000)
                assert 'POST' not in revision_requests
            elif os.environ.get('FIXTURE_STATS_A11Y') == '1':
                stats = page.get_by_role('region', name='Nøgletal', exact=True)
                stats.wait_for(timeout=20000)
                assert stats.locator('dl dt').all_inner_texts() == ['Fixture total']
                assert stats.locator('dl dd').all_inner_texts() == ['42']
            elif os.environ.get('FIXTURE_MARKDOWN_EXAMPLE') == '1':
                if os.environ.get('FIXTURE_MARKDOWN_UNMATCHED') == '1':
                    page.get_by_text('Eksempel med `umatchet citat.', exact=False).first.wait_for(timeout=20000)
                else:
                    selector = 'code' if os.environ.get('FIXTURE_MARKDOWN_INLINE') == '1' else 'pre'
                    example = page.locator(selector).filter(has_text='Eksempel i kode')
                    example.first.wait_for(timeout=20000)
                    assert example.count() == 1 and example.locator('.native-rich').count() == 0
                page.get_by_text('Fixture total', exact=True).first.wait_for(timeout=20000)
                page.wait_for_timeout(500)
                assert not set(flade_outcomes).intersection({'wrong-lang', 'no-pre-node'}), f'false code-example diagnostic: {flade_outcomes}'
            elif os.environ.get('FIXTURE_PAUSE_APPROVAL') == '1':
                try:
                    page.get_by_text(outcome_text, exact=True).wait_for(timeout=20000)
                except PlaywrightTimeoutError:
                    page.screenshot(path=str(OUTPUT / 'pause-reload-missing.png'))
                    (OUTPUT / 'pause-reload-missing.json').write_text(json.dumps({
                        'body': page.locator('body').inner_text()[:4000],
                        'history_statuses': history_statuses, 'errors': errors,
                        'histories': [response.json() for response in history_responses[-4:]],
                    }))
                    raise
                assert page.get_by_role('button', name='Godkend pause').count() == 0
                assert decisions == ['POST'], f'decision repeated after reload: {decisions}'
            elif os.environ.get('FIXTURE_REGISTERED_CARD'):
                if os.environ.get('FIXTURE_CATALOG_UNKNOWN_CLIENT') == '1' or os.environ.get('FIXTURE_CATALOG_UNKNOWN_SERVER') == '1':
                    page.get_by_text(expected, exact=False).first.wait_for(state='visible', timeout=20000)
                    reloaded = history_responses[history_count_before_reload:]
                    assert reloaded, 'no successful history response after reload'
                    captured = page.evaluate("window.__fixtureHistory || []")
                    assert captured, 'no reloaded history payload captured'
                    blocks = [block for entry in captured
                              for message in entry.get('payload', {}).get('session', {}).get('messages', [])
                              if message.get('role') == 'assistant'
                              for block in (message.get('content_json') or [])]
                    if os.environ.get('FIXTURE_CATALOG_UNKNOWN_CLIENT') == '1':
                        assert any(response.request.header_value('x-jarvis-ui-catalog') == '999'
                                   for response in reloaded), 'unknown catalog header absent after reload'
                        assert any(block.get('type') == 'text' and expected in block.get('text', '')
                                   for block in blocks), 'history text fallback missing'
                        assert not any(block.get('type') == 'registered_presentation' for block in blocks)
                    else:
                        assert any(block.get('type') == 'registered_presentation'
                                   and block.get('catalog_version') == 999
                                   and expected in block.get('result', '')
                                   for block in blocks), 'unknown server card absent from history'
                    assert page.get_by_role('region', name=card_region_name).count() == 0, 'card mounted after reload despite unknown catalog version'
                    assert all(item['status'] < 500 for item in history_statuses), f'history returned a server error after reload: {history_statuses}'
                    for secret in ('FIXTURE_TASK_SECRET', 'FIXTURE_ROUTINE_SECRET', 'FIXTURE_FOREIGN_SECRET'):
                        assert secret not in json.dumps(blocks) and secret not in page.locator('body').inner_text(), 'unclassified fixture field reached reloaded client'
                else:
                    page.get_by_text(expected, exact=False).first.wait_for(timeout=20000)
            elif os.environ.get('FIXTURE_RENDER_FAILURE') == '1':
                page.get_by_text('Fladen kunne ikke tegnes', exact=False).first.wait_for(timeout=20000)
                page.get_by_text('Fixture total: 42', exact=False).first.wait_for(timeout=20000)
                if os.environ.get('FIXTURE_BOX') == '1':
                    page.get_by_text('Fixture færdig', exact=False).first.wait_for(timeout=20000)
                if os.environ.get('FIXTURE_LATE_RENDER_FAILURE') == '1':
                    assert page.locator('body').inner_text().count('Fixture total: 42') == 1, 'duplicate late facts after reload'
            else:
                page.get_by_text('Fixture total', exact=False).first.wait_for(timeout=20000)
            page.screenshot(path=str(OUTPUT / f'{mode}-after-reload.png'))
            assert not errors, f'page errors: {errors}'
            return {'mode': mode, 'terminal_count': terminal_count, 'reload': True,
                    'provider': 'synthetic', 'online': 'stubbed', 'offers': offers,
                    'ack_statuses': ack_statuses, 'reduced_motion': reduced_motion}
        finally:
            browser.close()


if __name__ == '__main__':
    results = [run('chat')] if (os.environ.get('FIXTURE_PAUSE_APPROVAL') == '1' or os.environ.get('FIXTURE_SELECTED_SURFACE') == '1') else [run('chat'), run('code')]
    (OUTPUT / 'browser-result.json').write_text(json.dumps(results, indent=2))
    print(json.dumps(results))
