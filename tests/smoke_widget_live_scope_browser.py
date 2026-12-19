"""Row 47: real-browser measurement with widget_live_scope_pilot=true.

Run (fresh isolated runtime, real uvicorn HTTP SSE, real Chromium via playwright --no-sandbox):
  JARVIS_HOME=/tmp/raekke47-runtime-$$ JARVIS_STATE_DIR=$JARVIS_HOME/state \
  JARVIS_WORKSPACES_DIR=$JARVIS_HOME/workspaces JARVIS_TEST_GUARD=1 \
  DISPLAY=:99 python tests/smoke_widget_live_scope_browser.py
The flag is written under its real key to the runtime's own runtime_state_kv.
"""
import json, os, re, socket, threading, time
from pathlib import Path

runtime = Path(os.environ['JARVIS_HOME']).resolve()
assert str(runtime).startswith('/tmp/raekke47-runtime-') and os.environ['JARVIS_TEST_GUARD'] == '1'

from core.runtime.bootstrap import ensure_runtime_dirs
from core.runtime.db import init_db, set_runtime_state_value
from core.runtime.db_core import connect
from core.identity.workspace_bootstrap import ensure_default_workspace
from core.identity import user_db, users
from core.identity.workspace_context import set_context, reset_context
from core.runtime.jarvisx_auth import issue_token
from core.services.chat_sessions import create_chat_session
from core.services import widget_live_authority as auth
from core.tools import widget_tools
from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
from apps.api.jarvis_api.routes.widgets_live import router
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
import uvicorn

ensure_runtime_dirs(); init_db(); ensure_default_workspace()
set_runtime_state_value('widget_live_scope_pilot', True)
assert auth.enabled()
mk = lambda e, n: user_db.create_user(email=e, name=n, password='password123', role='owner')  # pragma: allowlist secret
user = mk('br@example.test', 'Br'); uid, ws = user['user_id'], user['workspace']
users.add_user(discord_id=uid, name='Br', workspace=ws, role='owner')
other = mk('br-other@example.test', 'Other')
users.add_user(discord_id=other['user_id'], name='Other', workspace=other['workspace'], role='owner')
ctx = set_context(workspace_name=ws, user_id=uid, role='owner')
try: sid = create_chat_session()['id']
finally: reset_context(ctx)
c = set_context(workspace_name=ws, user_id=uid, role='owner', session_id=sid)
try:
    new = widget_tools._exec_vis_widget({'html': '<p id="out">venter</p>', 'live': {'kilde': 'system'}})
    ag = widget_tools._exec_vis_widget({'html': '<p>a</p>', 'live': {'kilde': 'agents'}})
finally: reset_context(c)
assert new['status'] == 'ok', new
assert ag['status'] == 'error', ag
html = Path(new['path']).read_text()
inst = json.loads(re.search(r'id="jarvis-live">([^<]*)</script>', html)[1])['instans']
att = new['attachment_id']
tok = issue_token(user_id=uid, role='owner')['token']
foreign = issue_token(user_id=other['user_id'], role='owner')['token']
with connect() as conn:
    assert conn.execute('SELECT 1 FROM widget_live_bindings WHERE instance_id=? AND session_id=? AND workspace=? AND source=?',
                        (inst, sid, ws, 'system')).fetchone()

app = FastAPI()
app.middleware('http')(jarvisx_user_routing_middleware)
app.include_router(router)
import html as _h
@app.get('/w')
def w():
    # Vaerts-side (som desk-klienten): widgetten renderes i sandboxed iframe (egen CSP default-src 'none'),
    # vaerten laeser deskriptoren og abonnerer med bearer + attachment (jf. widgetLive.ts).
    return HTMLResponse('<!doctype html><body><iframe id="w" sandbox="allow-scripts" srcdoc="' + _h.escape(html, quote=True) + '"></iframe>')

s = socket.socket(); s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]; s.close()
srv = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=port, log_level='warning'))
threading.Thread(target=srv.run, daemon=True).start()
for _ in range(100):
    if srv.started: break
    time.sleep(0.1)
base = f'http://127.0.0.1:{port}'

JS = """async ([tok, kilde, att]) => {
  const d = JSON.parse(new DOMParser().parseFromString(document.getElementById('w').getAttribute('srcdoc'), 'text/html').getElementById('jarvis-live').textContent);
  const h = {Accept: 'text/event-stream'}; if (tok) h.Authorization = 'Bearer ' + tok;
  const u = '/widgets/live/' + kilde + '?interval_s=5&instans=' + encodeURIComponent(d.instans) + '&attachment=' + encodeURIComponent(att);
  const ctrl = new AbortController();
  const r = await fetch(u, {headers: h, signal: ctrl.signal});
  let first = '';
  if (r.status === 200) { const rd = r.body.getReader(); const {value} = await rd.read(); first = new TextDecoder().decode(value); ctrl.abort(); }
  return {status: r.status, first};
}"""
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    br = pw.chromium.launch(args=['--no-sandbox'], headless=False)
    pg = br.new_page(); pg.goto(base + '/w'); pg.wait_for_selector('#w')
    r = pg.evaluate(JS, [tok, 'system', att])
    assert r['status'] == 200 and '"type": "data"' in r['first'] or '"type":"data"' in r['first'], r
    assert 'load1' in r['first'], r
    print('B1 PASS ny system-widget bundet, positivt stream-svar i Chromium:', r['status'], r['first'][:120].replace('\n', ' '))
    r = pg.evaluate(JS, [foreign, 'system', att]); assert r['status'] == 403, r
    print('B2 PASS fremmed owner-bearer -> 403')
    r = pg.evaluate(JS, ['', 'system', att]); assert r['status'] == 403, r
    print('B3 PASS uden bearer -> 403')
    for k in ('agents', 'visible_runs', 'heartbeat'):
        r = pg.evaluate(JS, [tok, k, att]); assert r['status'] == 403, (k, r)
        print(f'B4 PASS {k} med gyldig bearer paa bundet instans -> 403')
    r = pg.evaluate(JS, [tok, 'system', 'forkert-attachment']); assert r['status'] == 403, r
    print('B5 PASS forkert attachment -> 403')
    print('browser', br.version); br.close()
print('ALL PASS')
