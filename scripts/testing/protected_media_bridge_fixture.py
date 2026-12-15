"""Exercise the isolated test-only RN app on a dedicated Android emulator.

Requires the separately built `.bridgefixture` APK and a dedicated ADB server.
This deliberately never targets a physical device or the production app ID.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import threading
import time
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PACKAGE = 'dk.srvlab.jarvis.mobile.bridgefixture'
ACTIVITY = PACKAGE + '/dk.srvlab.jarvis.mobile.MainActivity'
PORTS = (18321, 18322)


class FixtureServer(BaseHTTPRequestHandler):
    def do_GET(self):
        token = self.headers.get('Authorization')
        accepted = self.path == '/api/whoami' and token in ('Bearer fixture-token', 'Bearer fixture-token-b')
        user = 'fixture-user-b' if token == 'Bearer fixture-token-b' else 'fixture-user'
        body = json.dumps({'canonical_user_id': user, 'user_id': user, 'role': 'member'} if accepted else {}).encode()
        self.send_response(200 if accepted else 404)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--adb-port', type=int, required=True)
    parser.add_argument('--serial', required=True)
    args = parser.parse_args()
    if args.adb_port == 5037 or not re.fullmatch(r'emulator-\d+', args.serial):
        raise SystemExit('Requires a dedicated ADB server and emulator serial')
    adb = ['adb', '-P', str(args.adb_port), '-s', args.serial]
    def call(*parts):
        return subprocess.check_output(adb + list(parts), text=True, timeout=30)
    if call('shell', 'getprop', 'ro.kernel.qemu').strip() != '1':
        raise SystemExit('Target is not an emulator')
    if not call('shell', 'pm', 'path', PACKAGE).strip():
        raise SystemExit('Isolated fixture app is not installed')
    if any(f'tcp:{port}' in call('reverse', '--list') for port in PORTS):
        raise SystemExit('Fixture reverse port already in use')
    servers = []
    workers = []
    try:
        for port in PORTS:
            server = ThreadingHTTPServer(('127.0.0.1', port), FixtureServer)
            servers.append(server)
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            workers.append(worker)
    except Exception:
        for server in servers:
            server.shutdown(); server.server_close()
        raise
    def ui():
        call('shell', 'uiautomator', 'dump', '/sdcard/bridge-test.xml')
        root = ET.fromstring(call('shell', 'cat', '/sdcard/bridge-test.xml'))
        if not any(n.get('package') == PACKAGE for n in root.iter('node')):
            raise RuntimeError('Fixture app is not foreground')
        return root
    def node(root, name):
        return next((n for n in root.iter('node') if n.get('resource-id') == name), None)
    def expect(name, value):
        for _ in range(12):
            item = node(ui(), name)
            if item is not None and item.get('text') == value:
                print(f'{name}: {value}', flush=True)
                return
            time.sleep(.25)
        raise RuntimeError(f'{name} did not become {value}')
    def tap(name):
        item = node(ui(), name)
        if item is None:
            raise RuntimeError('Missing fixture control: ' + name)
        bounds = re.findall(r'\d+', item.get('bounds', ''))
        if len(bounds) != 4:
            raise RuntimeError('Invalid fixture control bounds')
        x1, y1, x2, y2 = map(int, bounds)
        call('shell', 'input', 'tap', str((x1+x2)//2), str((y1+y2)//2))
    try:
        for port in PORTS:
            call('reverse', f'tcp:{port}', f'tcp:{port}')
        call('shell', 'pm', 'clear', PACKAGE)
        call('shell', 'am', 'start', '-n', ACTIVITY)
        expect('state', 'signed-out')
        tap('login'); expect('state', 'signed-in'); expect('result', 'login-ok')
        tap('download'); expect('result', 'download-denied')
        tap('seed'); expect('result', 'seeded')
        tap('account-b'); expect('result', 'account-b-ok')
        tap('check'); expect('result', 'file-absent')
        tap('seed'); expect('result', 'seeded')
        tap('origin-b'); expect('result', 'origin-b-ok')
        tap('check'); expect('result', 'file-absent')
        tap('seed'); expect('result', 'seeded')
        call('shell', 'am', 'force-stop', PACKAGE)
        call('shell', 'am', 'start', '-n', ACTIVITY)
        expect('state', 'signed-in'); tap('check'); expect('result', 'file-absent')
        tap('seed'); expect('result', 'seeded')
        tap('logout'); expect('state', 'signed-out'); expect('result', 'logout-ok')
        tap('check'); expect('result', 'file-absent')
        print('Isolated RN bridge fixture passed')
    finally:
        for port in PORTS:
            subprocess.run(adb + ['reverse', '--remove', f'tcp:{port}'], check=False, capture_output=True, timeout=30)
        for server in servers:
            server.shutdown(); server.server_close()
        for worker in workers:
            worker.join(timeout=5)


if __name__ == '__main__':
    main()
