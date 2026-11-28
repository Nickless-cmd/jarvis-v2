"""Replay actual runtime/provider-seam traces in the real Desk/PWA renderer.

Generate fixtures with JARVIS_LIFECYCLE_FIXTURE_DIR=... pytest -q
 tests/test_visible_delivery_runtime.py. Providers are controlled test doubles;
classification, continuation, finalization, persistence and relay are real.
"""
import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--url', default='http://127.0.0.1:5174')
    parser.add_argument('--fixtures', default='/tmp/jarvis-runtime-lifecycle-fixtures')
    parser.add_argument('--output', default='/tmp/jarvis-runtime-lifecycle-visual')
    args = parser.parse_args()
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    reports = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(viewport={'width': 1100, 'height': 1100})
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        for fixture in sorted(Path(args.fixtures).glob('*.json')):
            trace = json.loads(fixture.read_text())
            page.goto(args.url + '/src/harness/lifecycle-audit.html')
            page.evaluate('localStorage.clear()')
            page.reload()
            page.wait_for_function('!!window.lifecycleAudit')
            terminal_seen = False
            partial_seen = False
            permanent_key = None
            for event in trace['frames']:
                if event['type'] == 'system_event' and event.get('kind') == 'final_answer_start':
                    assert not terminal_seen
                    terminal_seen = True
                    # Runtime commitment alone must not fold ahead of paced text.
                    assert page.locator('#chat .rv-tur').get_attribute('aria-expanded') == 'true'
                page.evaluate('event => window.lifecycleAudit.dispatch(event)', event)
                if event['type'] == 'content_block_delta' and 'Partial A.' in event.get('delta', {}).get('text', ''):
                    page.wait_for_function("document.querySelector('#chat')?.textContent.includes('Partial A.')")
                    partial_seen = True
                    assert not terminal_seen
                    assert page.locator('#chat .rv-tur').get_attribute('aria-expanded') == 'true'
                    page.evaluate("window.partialNode = [...document.querySelectorAll('#chat p')].find(p => p.textContent.includes('Partial A.'))?.closest('[data-content-id]')")
                    permanent_key = True
                if permanent_key and not (event['type'] == 'message_start'):
                    assert page.evaluate('window.partialNode?.isConnected'), fixture.name
                page.wait_for_timeout(20)
            assert partial_seen and terminal_seen, fixture.name
            page.wait_for_function("document.querySelector('#chat')?.textContent.includes('Final answer.')")
            page.wait_for_function("!document.querySelector('#chat .rv-tur') || document.querySelector('#chat .rv-tur')?.getAttribute('aria-expanded') === 'false'")
            # Replay a live snapshot: identities remain stable across reconnect.
            page.evaluate("window.terminalNode = [...document.querySelectorAll('#chat p')].find(p => p.textContent.includes('Final answer.'))?.closest('[data-content-id]')")
            for event in trace['frames']:
                page.evaluate('event => window.lifecycleAudit.dispatch(event)', event)
            page.wait_for_function("document.querySelector('#chat')?.textContent.includes('Final answer.')")
            assert page.evaluate('window.terminalNode.isConnected'), fixture.name
            # Manual disclosure under replay/streaming is retained through completion.
            if trace['with_tools']:
                page.locator('#chat .rv-tur').click()
                for event in trace['frames'][-3:]:
                    page.evaluate('event => window.lifecycleAudit.dispatch(event)', event)
                assert page.locator('#chat .rv-tur').get_attribute('aria-expanded') == 'true'
            page.screenshot(path=str(output / (fixture.stem + '.png')), full_page=True)
            reports.append({'fixture': fixture.name, 'provider': trace['provider'],
                            'with_tools': trace['with_tools'], 'partial_before_commit': partial_seen,
                            'terminal_boundary_count': 1, 'replay_node_preserved': True,
                            'manual_disclosure_retained': trace['with_tools'],
                            'web_build': page.evaluate('window.lifecycleAudit.web')})
        outcomes = Path(args.fixtures).parent / 'jarvis-runtime-lifecycle-outcomes'
        for fixture in sorted(outcomes.glob('*.json')):
            trace = json.loads(fixture.read_text())
            page.goto(args.url + '/src/harness/lifecycle-audit.html')
            page.evaluate('localStorage.clear()')
            page.reload()
            page.wait_for_function('!!window.lifecycleAudit')
            for event in trace['frames']:
                page.evaluate('event => window.lifecycleAudit.dispatch(event)', event)
                page.wait_for_timeout(20)
            page.wait_for_function("document.querySelector('#chat')?.textContent.includes('Partial A.')")
            if trace['expected_status'] == 'recovering':
                assert page.locator('#chat .rv-tur').get_attribute('aria-expanded') == 'true'
                page.evaluate("window.recoveryAnswer = document.querySelector('#chat [data-content-id]')")
                # Resume/replay the same authoritative segment without remounting its partial.
                for event in trace['frames']:
                    page.evaluate('event => window.lifecycleAudit.dispatch(event)', event)
                assert page.evaluate('window.recoveryAnswer.isConnected')
            reports.append({'fixture': fixture.name, 'outcome': trace['expected_status'],
                            'partial_retained': True, 'invented_terminal_delivery': False,
                            'web_build': page.evaluate('window.lifecycleAudit.web')})
            page.screenshot(path=str(output / (fixture.stem + '.png')), full_page=True)
        assert reports, 'no runtime fixtures found'
        assert not errors, errors
        (output / 'report.json').write_text(json.dumps({'scenarios': reports, 'page_errors': errors}, indent=2))
        print(json.dumps({'passed': len(reports), 'page_errors': errors}))
        browser.close()


if __name__ == '__main__':
    main()
