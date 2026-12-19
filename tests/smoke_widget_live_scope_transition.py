"""Measure the legacy-widget cutover in a fresh isolated runtime.

Run using the command in acceptance row 47. The rejected request uses the
production bearer-token middleware and route, without mocking authority.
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
assert os.environ.get('JARVIS_TEST_PROD_DB')
assert not (runtime / 'state' / 'jarvis.db').exists()

from core.runtime.bootstrap import ensure_runtime_dirs
from core.runtime.db import init_db, set_runtime_state_value
from core.runtime.db_core import connect
from core.identity.workspace_bootstrap import ensure_default_workspace
from core.identity import user_db, users
from core.identity.workspace_context import set_context, reset_context
from core.runtime.jarvisx_auth import issue_token
from core.services.chat_sessions import create_chat_session
from core.services import widget_live_authority
from core.tools import widget_tools
from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
from apps.api.jarvis_api.routes.widgets_live import router
from fastapi import FastAPI
from httpx import AsyncClient, ASGITransport

ensure_runtime_dirs()
init_db()
ensure_default_workspace()
user = user_db.create_user(
    email='transition@example.test', name='Transition',
    password='password123', role='owner',  # pragma: allowlist secret
)
uid, ws = user['user_id'], user['workspace']
users.add_user(discord_id=uid, name='Transition', workspace=ws, role='owner')
ctx = set_context(workspace_name=ws, user_id=uid, role='owner')
try:
    sid = create_chat_session()['id']
finally:
    reset_context(ctx)
assert not widget_live_authority.enabled()
ctx = set_context(workspace_name=ws, user_id=uid, role='owner', session_id=sid)
try:
    legacy = widget_tools._exec_vis_widget({'html': '<p>Legacy</p>', 'live': {'kilde': 'system'}})
    assert legacy['status'] == 'ok', legacy
finally:
    reset_context(ctx)
inst = json.loads(re.search(r'id="jarvis-live">([^<]*)</script>', Path(legacy['path']).read_text())[1])['instans']
with connect() as conn:
    assert conn.execute('SELECT 1 FROM channel_attachments WHERE attachment_id=?', (legacy['attachment_id'],)).fetchone()
    exists = conn.execute("SELECT 1 FROM sqlite_master WHERE name='widget_live_bindings'").fetchone()
    assert not exists or not conn.execute('SELECT 1 FROM widget_live_bindings WHERE instance_id=?', (inst,)).fetchone()
print('Absent flag: actual legacy attachment stored without binding', flush=True)
set_runtime_state_value('widget_live_scope_pilot', True)
assert widget_live_authority.enabled()
ctx = set_context(workspace_name=ws, user_id=uid, role='owner', session_id=sid)
try:
    fresh = widget_tools._exec_vis_widget({'html': '<p>Fresh</p>', 'live': {'kilde': 'system'}})
    assert fresh['status'] == 'ok', fresh
finally:
    reset_context(ctx)
with connect() as conn:
    bound = conn.execute(
        'SELECT session_id, workspace, source, instance_id FROM widget_live_bindings WHERE attachment_id=?',
        (fresh['attachment_id'],),
    ).fetchone()
    assert tuple(bound)[:3] == (sid, ws, 'system')
    fresh_instance = str(bound[3])
    assert not conn.execute(
        'SELECT 1 FROM widget_live_bindings WHERE instance_id=?', (inst,),
    ).fetchone()
print('New attachment bound; legacy binding still absent', flush=True)
app = FastAPI()
app.middleware('http')(jarvisx_user_routing_middleware)
app.include_router(router)
headers = {'Authorization': 'Bearer ' + issue_token(user_id=uid, role='owner')['token']}
# Positive control: the same new credential grants access to the bound widget.
widget_live_authority.authorize(
    headers['Authorization'], uid, ws, fresh_instance, 'system', fresh['attachment_id'],
)
print('Same owner credential authorized for new binding', flush=True)

async def main():
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as client:
        response = await asyncio.wait_for(
            client.get('/widgets/live/system', headers=headers, params={
                'instans': inst, 'attachment': legacy['attachment_id'],
            }),
            timeout=5,
        )
        assert response.status_code == 403, response.status_code
        assert response.json()['detail'] == 'Live-fladen er ikke længere tilgængelig.', response.text
        print('After activation: actual legacy attachment rejected via middleware and HTTP route: 403', flush=True)

asyncio.run(main())
