"""The live source must belong to the server-created widget attachment."""


def test_widget_creation_persists_instance_source_and_attachment(isolated_runtime, monkeypatch, tmp_path):
    import json
    import re
    from core.identity import user_db
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime.db_core import set_runtime_state_value, connect
    from core.services.chat_sessions import create_chat_session
    from core.tools import widget_tools

    user = user_db.create_user(email='live-owner@example.test', name='Owner', password='password123', role='owner')
    context = set_context(workspace_name=user['workspace'], user_id=user['user_id'], role='owner')
    try:
        sid = create_chat_session()['id']
    finally:
        reset_context(context)
    set_runtime_state_value('widget_live_scope_pilot', True)
    monkeypatch.setattr(widget_tools, '_widget_dir', lambda: tmp_path)
    context = set_context(workspace_name=user['workspace'], user_id=user['user_id'], role='owner', session_id=sid)
    try:
        forbidden = widget_tools._exec_vis_widget({'html': '<p>Hi</p>', 'live': {'kilde': 'visible_runs'}})
        assert forbidden['status'] == 'error'
        result = widget_tools._exec_vis_widget({'html': '<p>Hi</p>', 'live': {'kilde': 'system'}})
    finally:
        reset_context(context)
    assert result['status'] == 'ok'
    html = (tmp_path / result['path'].split('/')[-1]).read_text()
    descriptor = json.loads(re.search(r'<script type="application/json" id="jarvis-live">([^<]*)</script>', html).group(1))
    with connect() as conn:
        row = conn.execute('SELECT attachment_id, session_id, workspace, source FROM widget_live_bindings WHERE instance_id=?', (descriptor['instans'],)).fetchone()
    assert tuple(row) == (result['attachment_id'], sid, user['workspace'], 'system')
    with connect() as conn:
        conn.execute('DELETE FROM chat_sessions WHERE session_id=?', (sid,))
        assert conn.execute('SELECT 1 FROM widget_live_bindings WHERE instance_id=?', (descriptor['instans'],)).fetchone() is None


import pytest


@pytest.mark.asyncio
async def test_widget_live_subscribe_reconnect_and_revocation(isolated_runtime, monkeypatch, tmp_path):
    import json
    import re
    import pytest
    from fastapi import HTTPException, Request
    from core.identity import user_db
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime.db_core import set_runtime_state_value, connect
    from core.runtime.jarvisx_auth import issue_token, verify_token
    from core.services.chat_sessions import create_chat_session
    from core.tools import widget_tools
    from apps.api.jarvis_api.routes import widgets_live as live

    user = user_db.create_user(email='live-test@example.test', name='Owner', password='password123', role='owner')
    uid = user['user_id']
    context = set_context(workspace_name=user['workspace'], user_id=uid, role='owner')
    try:
        sid = create_chat_session()['id']
    finally:
        reset_context(context)
    set_runtime_state_value('widget_live_scope_pilot', True)
    monkeypatch.setattr(widget_tools, '_widget_dir', lambda: tmp_path)
    context = set_context(workspace_name=user['workspace'], user_id=uid, role='owner', session_id=sid)
    try:
        result = widget_tools._exec_vis_widget({'html': '<p>Hi</p>', 'live': {'kilde': 'system'}})
        html = (tmp_path / result['path'].split('/')[-1]).read_text()
        descriptor = json.loads(re.search(r'<script type="application/json" id="jarvis-live">([^<]*)</script>', html).group(1))
        inst = descriptor['instans']
        auth = 'Bearer ' + issue_token(user_id=uid, role='owner')['token']
        claims = verify_token(auth)
        request = Request({'type': 'http', 'method': 'GET', 'path': '/', 'headers': [(b'authorization', auth.encode())]})
        request.state.jarvis_user_id = uid
        request.state.jarvis_token_metadata = {'status': 'verified', 'principal': uid}
        monkeypatch.setattr(live, '_pilot_system_snapshot', lambda: {'load1': 1})
        with pytest.raises(HTTPException):
            await live.widgets_live('system', instans='foreign', attachment=result['attachment_id'], request=request)
        with pytest.raises(HTTPException):
            await live.widgets_live('heartbeat', instans=inst, attachment=result['attachment_id'], request=request)
        with pytest.raises(HTTPException):
            await live.widgets_live('system', instans=inst, attachment='foreign-attachment', request=request)
        other = user_db.create_user(email='other-owner@example.test', name='Other', password='password123', role='owner')
        other_auth = 'Bearer ' + issue_token(user_id=other['user_id'], role='owner')['token']
        other_request = Request({'type': 'http', 'method': 'GET', 'path': '/', 'headers': [(b'authorization', other_auth.encode())]})
        other_request.state.jarvis_user_id = other['user_id']
        other_request.state.jarvis_token_metadata = {'status': 'verified', 'principal': other['user_id']}
        other_context = set_context(workspace_name=other['workspace'], user_id=other['user_id'], role='owner')
        try:
            with pytest.raises(HTTPException):
                await live.widgets_live('system', instans=inst, attachment=result['attachment_id'], request=other_request)
        finally:
            reset_context(other_context)
        response = await live.widgets_live('system', instans=inst, attachment=result['attachment_id'], request=request)
        first = await anext(response.body_iterator)
        assert 'load1' in first
        await response.body_iterator.aclose()
        from core.runtime.db import update_user_row
        update_user_row(uid, {'role': 'member'})
        with pytest.raises(HTTPException):
            await live.widgets_live('system', instans=inst, attachment=result['attachment_id'], request=request)
        update_user_row(uid, {'role': 'owner', 'workspace': 'different-workspace'})
        with pytest.raises(HTTPException):
            await live.widgets_live('system', instans=inst, attachment=result['attachment_id'], request=request)
        update_user_row(uid, {'workspace': user['workspace']})
        again = await live.widgets_live('system', instans=inst, attachment=result['attachment_id'], epoch='older', siden_revision=99, interval_s=60, request=request)
        assert 'load1' in await anext(again.body_iterator)
        with connect() as conn:
            conn.execute('INSERT OR REPLACE INTO runtime_state_kv(key,value_json,updated_at) VALUES (?,?,?)',
                         ('revoked_api_tokens', json.dumps([claims['jti']]), '2026-01-01'))
        sleeps = []
        async def immediate(seconds):
            sleeps.append(seconds)
        monkeypatch.setattr(live.asyncio, 'sleep', immediate)
        assert '"type": "revoked"' in await anext(again.body_iterator)
        assert sleeps == [2]
        with pytest.raises(StopAsyncIteration):
            await anext(again.body_iterator)
        with pytest.raises(HTTPException):
            await live.widgets_live('system', instans=inst, attachment=result['attachment_id'], request=request)
    finally:
        reset_context(context)


@pytest.mark.asyncio
async def test_live_subscriptions_are_bounded_and_release_on_close(isolated_runtime, monkeypatch):
    from apps.api.jarvis_api.routes import widgets_live as live
    monkeypatch.setattr(live, '_require_owner', lambda: None)
    monkeypatch.setattr(live, '_MAX_STREAMS', 1, raising=False)
    from types import SimpleNamespace
    monkeypatch.setattr('core.services.widget_live_authority.enabled', lambda: True)
    monkeypatch.setattr('core.services.widget_live_authority.authorize', lambda *args: None)
    monkeypatch.setattr('core.services.attachment_authorization.verified_principal', lambda request: 'owner')
    monkeypatch.setattr(live, '_pilot_system_snapshot', lambda: {'load1': 1})
    request = SimpleNamespace(headers={})
    first = await live.widgets_live('system', instans='one', request=request)
    from fastapi import HTTPException
    assert 'load1' in await anext(first.body_iterator)
    with pytest.raises(HTTPException) as limited:
        await live.widgets_live('system', instans='two', request=request)
    assert limited.value.status_code == 429
    await first.body_iterator.aclose()
    third = await live.widgets_live('system', instans='three', request=request)
    assert 'load1' in await anext(third.body_iterator)
    await third.body_iterator.aclose()


@pytest.mark.asyncio
async def test_live_payload_is_bounded_for_pilot(monkeypatch):
    from types import SimpleNamespace
    from apps.api.jarvis_api.routes import widgets_live as live
    monkeypatch.setattr(live, '_require_owner', lambda: None)
    monkeypatch.setattr('core.services.widget_live_authority.enabled', lambda: True)
    monkeypatch.setattr('core.services.widget_live_authority.authorize', lambda *args: None)
    monkeypatch.setattr('core.services.attachment_authorization.verified_principal', lambda request: 'owner')
    monkeypatch.setattr(live, '_pilot_system_snapshot', lambda: {'huge': 'x' * 100000})
    response = await live.widgets_live('system', instans='one', request=SimpleNamespace(headers={}))
    frame = await anext(response.body_iterator)
    await response.body_iterator.aclose()
    assert len(frame.encode()) <= 65536
    assert 'x' * 1000 not in frame


def test_pilot_revisions_are_isolated_by_owner_and_workspace():
    from apps.api.jarvis_api.routes import widgets_live as live
    a_epoch, a1 = live._pilot_revision_for('owner-a', 'workspace-a', 'system', {'load1': 1})
    _, a2 = live._pilot_revision_for('owner-a', 'workspace-a', 'system', {'load1': 2})
    b_epoch, b1 = live._pilot_revision_for('owner-b', 'workspace-b', 'system', {'load1': 100})
    again_epoch, again = live._pilot_revision_for('owner-a', 'workspace-a', 'system', {'load1': 2})
    assert (a1, a2, b1, again) == (1, 2, 1, 2)
    assert a_epoch == again_epoch and a_epoch != b_epoch


def test_stream_capacity_is_shared_between_processes(isolated_runtime):
    import multiprocessing as mp
    from core.services import widget_live_authority as authority
    from fastapi import HTTPException
    ctx = mp.get_context('fork')
    start = ctx.Event()
    results = ctx.Queue()

    def worker():
        start.wait(5)
        try:
            results.put(('ok', authority.acquire('owner', capacity=1, per_principal=1)))
        except HTTPException as error:
            results.put(('denied', error.status_code))

    workers = [ctx.Process(target=worker) for _ in range(2)]
    for worker in workers:
        worker.start()
    start.set()
    outcomes = [results.get(timeout=10) for _ in workers]
    for worker in workers:
        worker.join(timeout=10)
        assert worker.exitcode == 0
    assert sorted(result[0] for result in outcomes) == ['denied', 'ok']
    assert next(value for status, value in outcomes if status == 'denied') == 429
    authority.release(next(value for status, value in outcomes if status == 'ok'))


def test_stream_lease_fairness_and_expired_cleanup(isolated_runtime):
    from fastapi import HTTPException
    from core.runtime.db_core import connect
    from core.services import widget_live_authority as authority
    first = authority.acquire('owner-a', capacity=2, per_principal=1)
    with pytest.raises(HTTPException) as limited:
        authority.acquire('owner-a', capacity=2, per_principal=1)
    assert limited.value.status_code == 429
    second = authority.acquire('owner-b', capacity=2, per_principal=1)
    with pytest.raises(HTTPException):
        authority.acquire('owner-c', capacity=2, per_principal=1)
    with connect() as conn:
        conn.execute('UPDATE widget_live_leases SET expires=0 WHERE ticket=?', (first,))
    assert not authority.renew(first)
    third = authority.acquire('owner-c', capacity=2, per_principal=1)
    authority.release(second)
    authority.release(third)
