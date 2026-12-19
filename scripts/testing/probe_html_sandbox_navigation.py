"""Reproduce the HTML iframe navigation gap in an isolated network namespace.

Exit 1 means the sandboxed document reached the synthetic loopback server.
Default: the host page carries the renderer's `frame-src 'self' blob:` (the
barrier that blocks iframe self-navigation; see electron/rendererCsp.ts).
`--no-host-csp` reproduces the gap (no host policy, as on a bare web host). Requires Linux user
namespaces, iproute2, Playwright and the locally installed Chromium.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHROME = Path.home() / '.cache/ms-playwright/chromium-1208/chrome-linux64/chrome'


def probe(host_csp: bool = True) -> int:
    sys.path.insert(0, str(ROOT))
    from core.services.widget_dokument import pak
    from playwright.sync_api import sync_playwright

    hits: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            hits.append(self.path)
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            if self.path == '/navigation':
                capture = f'http://127.0.0.1:{self.server.server_port}/captured?value='
                self.wfile.write((
                    '<script>addEventListener("message", e => '
                    f'location.href={capture!r}+encodeURIComponent(e.data));</script>'
                ).encode())
            else:
                self.wfile.write(b'ok')

        def log_message(self, *_args: object) -> None:
            pass

    server = HTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f'http://127.0.0.1:{server.server_port}/navigation'
        document = pak(f'<script>location.href={url!r}</script>')
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=str(CHROME), args=['--no-sandbox'])
            try:
                page = browser.new_page()
                meta = ('<meta http-equiv="Content-Security-Policy" '
                        'content="frame-src \'self\' blob:">') if host_csp else ''
                page.set_content(meta + '<iframe sandbox="allow-scripts"></iframe>')
                page.locator('iframe').evaluate('(el, doc) => el.srcdoc = doc', document)
                page.wait_for_timeout(1000)
                # WindowProxy remains the same after navigation. This mirrors
                # the bridge's wildcard delivery with a synthetic value only.
                page.locator('iframe').evaluate(
                    "el => el.contentWindow.postMessage('synthetic-live-value', '*')"
                )
                page.wait_for_timeout(1000)
            finally:
                browser.close()
        reached = '/navigation' in hits
        captured = '/captured?value=synthetic-live-value' in hits
        print('sandbox navigation reached synthetic server:', reached)
        print('navigated frame received synthetic bridge value:', captured)
        return 1 if reached else 0
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--inside-network-namespace', action='store_true', help=argparse.SUPPRESS)
    parser.add_argument('--no-host-csp', action='store_true')
    args = parser.parse_args()
    if args.inside_network_namespace:
        return probe(not args.no_host_csp)
    command = [
        'unshare', '--user', '--map-root-user', '--net', 'sh', '-c',
        'ip link set lo up && exec "$@"', 'sandbox', sys.executable,
        str(Path(__file__).resolve()), '--inside-network-namespace',
        *(['--no-host-csp'] if args.no_host_csp else []),
    ]
    return subprocess.run(command, cwd=ROOT, check=False).returncode


if __name__ == '__main__':
    raise SystemExit(main())
