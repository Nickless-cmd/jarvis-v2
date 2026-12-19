"""Lukning C2: widget-live revoke/logout/cancel (rækker 30, 47, 48, 49, 52)."""
import asyncio
import json
import re
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.asyncio


def _pilot(monkeypatch, live, *, authorize=None):
    monkeypatch.setattr(live, '_require_owner', lambda: None)
    monkeypatch.setattr('core.services.widget_live_authority.enabled', lambda: True)
    monkeypatch.setattr('core.services.widget_live_authority.authorize', authorize or (lambda *a: None))
    monkeypatch.setattr('core.services.attachment_authorization.verified_principal', lambda request: 'owner')
    monkeypatch.setattr('core.identity.workspace_context.current_workspace_name', lambda: 'ws-a')
    monkeypatch.setattr(live, '_pilot_system_snapshot', lambda: {'load1': 1})


def _leases():
    from core.runtime.db_core import connect
    with connect() as conn:
        conn.execute('CREATE TABLE IF NOT EXISTS widget_live_leases '
                     '(ticket TEXT PRIMARY KEY, principal TEXT NOT NULL, expires REAL NOT NULL)')
        return conn.execute('SELECT COUNT(*) FROM widget_live_leases').fetchone()[0]


async def test_52_cancelled_sse_task_releases_lease(isolated_runtime, monkeypatch):
    from apps.api.jarvis_api.routes import widgets_live as live
    _pilot(monkeypatch, live)
    response = await live.widgets_live('system', instans='one', attachment='a', request=SimpleNamespace(headers={}))
    got = asyncio.Event()

    async def consume():
        async for _ in response.body_iterator:
            got.set()

    task = asyncio.create_task(consume())
    await asyncio.wait_for(got.wait(), 5)
    assert _leases() == 1
    task.cancel()  # klient afbrudt mens generatoren sover i loopet
    with pytest.raises(asyncio.CancelledError):
        await task
    assert _leases() == 0


async def test_52_slow_consumer_gets_no_unbounded_buffer(isolated_runtime, monkeypatch):
    """Generatoren er pull-baseret: uden en læser produceres der ingen nye rammer."""
    from apps.api.jarvis_api.routes import widgets_live as live
    _pilot(monkeypatch, live)
    calls = []
    monkeypatch.setattr(live, '_pilot_system_snapshot', lambda: calls.append(1) or {'load1': len(calls)})

    real_sleep = asyncio.sleep
    monkeypatch.setattr(live.asyncio, 'sleep', lambda s: real_sleep(0))
    response = await live.widgets_live('system', instans='one', attachment='a', request=SimpleNamespace(headers={}))
    await anext(response.body_iterator)
    seen = len(calls)
    await real_sleep(0.05)  # langsom konsument: ingen læsning
    assert len(calls) == seen
    await response.body_iterator.aclose()
    assert _leases() == 0


async def test_48_revoke_mid_stream_sends_revoked_frame_and_releases(isolated_runtime, monkeypatch):
    from fastapi import HTTPException
    from apps.api.jarvis_api.routes import widgets_live as live
    state = {'revoked': False}

    def authorize(*a):
        if state['revoked']:
            raise HTTPException(status_code=403)
    _pilot(monkeypatch, live, authorize=authorize)
    real_sleep = asyncio.sleep
    monkeypatch.setattr(live.asyncio, 'sleep', lambda s: real_sleep(0))
    response = await live.widgets_live('system', instans='one', attachment='a', request=SimpleNamespace(headers={}))
    assert 'load1' in await anext(response.body_iterator)
    assert _leases() == 1
    state['revoked'] = True
    frame = await anext(response.body_iterator)
    assert json.loads(frame[6:])['type'] == 'revoked'
    assert 'data' not in json.loads(frame[6:])  # ingen data i revoked-rammen
    with pytest.raises(StopAsyncIteration):
        await anext(response.body_iterator)
    assert _leases() == 0


async def test_49_workspace_switch_mid_stream_revokes_and_releases(isolated_runtime, monkeypatch):
    """Skift af workspace efter åbning: authorize får ny workspace → 403 → revoked + release."""
    from fastapi import HTTPException
    from apps.api.jarvis_api.routes import widgets_live as live
    bound = {'ws-a'}

    def authorize(credential, principal, workspace, *rest):
        if workspace not in bound:
            raise HTTPException(status_code=403)
    _pilot(monkeypatch, live, authorize=authorize)
    real_sleep = asyncio.sleep
    monkeypatch.setattr(live.asyncio, 'sleep', lambda s: real_sleep(0))
    response = await live.widgets_live('system', instans='one', attachment='a', request=SimpleNamespace(headers={}))
    await anext(response.body_iterator)
    bound.clear()  # kontoen/bindingen hører ikke længere til workspace
    assert json.loads((await anext(response.body_iterator))[6:])['type'] == 'revoked'
    with pytest.raises(StopAsyncIteration):
        await anext(response.body_iterator)
    assert _leases() == 0


async def test_47_wrong_workspace_is_403_through_route(isolated_runtime, monkeypatch, tmp_path):
    from fastapi import HTTPException, Request
    from core.identity import user_db
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime.db_core import set_runtime_state_value
    from core.runtime.jarvisx_auth import issue_token
    from core.services.chat_sessions import create_chat_session
    from core.tools import widget_tools
    from apps.api.jarvis_api.routes import widgets_live as live

    user = user_db.create_user(email='ws-owner@example.test', name='Owner', password='password123', role='owner')
    uid = user['user_id']
    ctx = set_context(workspace_name=user['workspace'], user_id=uid, role='owner')
    try:
        sid = create_chat_session()['id']
    finally:
        reset_context(ctx)
    set_runtime_state_value('widget_live_scope_pilot', True)
    monkeypatch.setattr(widget_tools, '_widget_dir', lambda: tmp_path)
    ctx = set_context(workspace_name=user['workspace'], user_id=uid, role='owner', session_id=sid)
    try:
        result = widget_tools._exec_vis_widget({'html': '<p>Hi</p>', 'live': {'kilde': 'system'}})
        html = (tmp_path / result['path'].split('/')[-1]).read_text()
        inst = json.loads(re.search(r'id="jarvis-live">([^<]*)</script>', html).group(1))['instans']
        auth = 'Bearer ' + issue_token(user_id=uid, role='owner')['token']
        request = Request({'type': 'http', 'method': 'GET', 'path': '/', 'headers': [(b'authorization', auth.encode())]})
        request.state.jarvis_user_id = uid
        request.state.jarvis_token_metadata = {'status': 'verified', 'principal': uid}
        monkeypatch.setattr(live, '_pilot_system_snapshot', lambda: {'load1': 1})
        ok = await live.widgets_live('system', instans=inst, attachment=result['attachment_id'], request=request)
        await anext(ok.body_iterator)
        await ok.body_iterator.aclose()
        monkeypatch.setattr('core.identity.workspace_context.current_workspace_name', lambda: 'forkert-workspace')
        with pytest.raises(HTTPException) as err:
            await live.widgets_live('system', instans=inst, attachment=result['attachment_id'], request=request)
        assert err.value.status_code == 403
        assert _leases() == 0
    finally:
        reset_context(ctx)


async def test_47_pilot_off_gives_no_binding(isolated_runtime, monkeypatch):
    """Dokumenterer default: uden flag kaldes authorize aldrig (ingen binding)."""
    from apps.api.jarvis_api.routes import widgets_live as live
    monkeypatch.setattr(live, '_require_owner', lambda: None)
    monkeypatch.setattr('core.services.widget_live_authority.enabled', lambda: False)
    called = []
    monkeypatch.setattr('core.services.widget_live_authority.authorize', lambda *a: called.append(a))
    monkeypatch.setitem(live._KILDER, 'system', lambda: {'load1': 1})
    r = await live.widgets_live('system', instans='one', attachment='whatever', request=SimpleNamespace(headers={}))
    await anext(r.body_iterator)
    await r.body_iterator.aclose()
    assert called == []
