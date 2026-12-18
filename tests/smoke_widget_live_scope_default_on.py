"""Row 47: positive path with widget_live_scope_pilot ON from runtime start.

Fresh isolated runtime; the flag is seeded in the runtime's own
runtime_state_kv BEFORE any widget exists (simulates 'default on' without
changing the code default or the production flag). Run with the command in
acceptance row 47.
"""
import asyncio
import json
import os
import re
from pathlib import Path

runtime = Path(os.environ['JARVIS_HOME']).resolve()
assert str(runtime).startswith('/tmp/raekke47-runtime-')
assert Path(os.environ['JARVIS_STATE_DIR']) == runtime / 'state'
assert Path(os.environ['JARVIS_WORKSPACES_DIR']) == runtime / 'workspaces'
assert os.environ['JARVIS_TEST_GUARD'] == '1'
assert not (runtime / 'state' / 'jarvis.db').exists()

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
from httpx import AsyncClient, ASGITransport

ensure_runtime_dirs()
init_db()
ensure_default_workspace()
assert not auth.enabled()  # code default (unchanged): OFF
set_runtime_state_value('widget_live_scope_pilot', True)  # runtime-local default ON
assert auth.enabled()
user = user_db.create_user(email='defon@example.test', name='DefOn', password='password123', role='owner')  # pragma: allowlist secret
uid, ws = user['user_id'], user['workspace']
users.add_user(discord_id=uid, name='DefOn', workspace=ws, role='owner')
ctx = set_context(workspace_name=ws, user_id=uid, role='owner')
try:
    sid = create_chat_session()['id']
finally:
    reset_context(ctx)

def make(html, kilde):
    c = set_context(workspace_name=ws, user_id=uid, role='owner', session_id=sid)
    try:
        return widget_tools._exec_vis_widget({'html': html, 'live': {'kilde': kilde}})
    finally:
        reset_context(c)

def inst_of(r):
    return json.loads(re.search(r'id="jarvis-live">([^<]*)</script>', Path(r['path']).read_text())[1])['instans']

# 1. New widget bound to own session/workspace/source
new = make('<p>New</p>', 'system')
assert new['status'] == 'ok', new
ni = inst_of(new)
with connect() as conn:
    row = conn.execute('SELECT session_id, workspace, source, attachment_id FROM widget_live_bindings WHERE instance_id=?', (ni,)).fetchone()
assert tuple(row) == (sid, ws, 'system', new['attachment_id']), tuple(row)
print('1 PASS new widget bound to own session/workspace/source/attachment', flush=True)

# 2. Unscoped sources refused at creation
for k in ('visible_runs', 'heartbeat', 'agents'):
    r = make('<p>x</p>', k)
    assert r['status'] == 'error', (k, r)
print('2 PASS visible_runs/heartbeat/agents refused at creation', flush=True)

# 3. Historic unbound widget: created, then binding row removed (== pre-activation widget)
old = make('<p>Old</p>', 'system')
oi = inst_of(old)
with connect() as conn:
    conn.execute('DELETE FROM widget_live_bindings WHERE instance_id=?', (oi,))
    assert not conn.execute('SELECT 1 FROM widget_live_bindings WHERE instance_id=?', (oi,)).fetchone()
    assert conn.execute('SELECT 1 FROM channel_attachments WHERE attachment_id=?', (old['attachment_id'],)).fetchone()

app = FastAPI()
app.middleware('http')(jarvisx_user_routing_middleware)
app.include_router(router)
bearer = 'Bearer ' + issue_token(user_id=uid, role='owner')['token']
headers = {'Authorization': bearer}
auth.authorize(bearer, uid, ws, ni, 'system', new['attachment_id'])
print('4 PASS same bearer authorized positively for new binding (authorize)', flush=True)

async def main():
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as c:
        async def get(kilde, inst, att):
            return await asyncio.wait_for(c.get(f'/widgets/live/{kilde}', headers=headers,
                params={'instans': inst, 'attachment': att}), timeout=5)
        # positive on the route function (ASGITransport buffers SSE bodies, so
        # call the handler directly with a real Request, as the pilot test does)
        from fastapi import Request
        from apps.api.jarvis_api.routes import widgets_live as live
        live._pilot_system_snapshot = lambda: {'load1': 1}
        req = Request({'type': 'http', 'method': 'GET', 'path': '/', 'headers': [(b'authorization', bearer.encode())]})
        req.state.jarvis_user_id = uid
        req.state.jarvis_token_metadata = {'status': 'verified', 'principal': uid}
        cx = set_context(workspace_name=ws, user_id=uid, role='owner')
        try:
            resp = await live.widgets_live('system', instans=ni, attachment=new['attachment_id'], request=req)
            first = await asyncio.wait_for(anext(resp.body_iterator), timeout=5)
            assert 'load1' in first, first
            await resp.body_iterator.aclose()
        finally:
            reset_context(cx)
        print('4b PASS same bearer gets first live frame on new widget (route handler)', flush=True)
        r = await get('system', oi, old['attachment_id'])
        assert r.status_code == 403, r.status_code
        print('3 PASS historic unbound widget -> 403', flush=True)
        for k in ('visible_runs', 'heartbeat', 'agents'):
            r = await get(k, ni, new['attachment_id'])
            assert r.status_code in (403, 404), (k, r.status_code)
            assert r.status_code == 403, (k, r.status_code)
            print(f'5 PASS {k} on bound instance -> {r.status_code}', flush=True)
        # foreign bearer
        other = user_db.create_user(email='other-defon@example.test', name='O', password='password123', role='owner')  # pragma: allowlist secret
        users.add_user(discord_id=other['user_id'], name='O', workspace=other['workspace'], role='owner')
        oh = {'Authorization': 'Bearer ' + issue_token(user_id=other['user_id'], role='owner')['token']}
        r = await c.get('/widgets/live/system', headers=oh, params={'instans': ni, 'attachment': new['attachment_id']})
        assert r.status_code == 403, r.status_code
        print('6 PASS foreign owner bearer on new widget -> 403', flush=True)

asyncio.run(main())
print('ALL PASS')
