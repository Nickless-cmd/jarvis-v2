'''Focused real-SQLite tests for M3 native routine adapters (no legacy engine, no providers).'''
import types
from uuid import uuid4

import pytest

LEGACY_ENGINE = ('create_recurring_task', 'cancel_recurring_task', 'set_channel', 'set_weekdays',
                 'set_weekday_times', 'list_recurring_tasks')


def _args(**kw):
    a = {'purpose': 'Check the fixture', 'schedule': {'every': 1, 'unit': 'hours'},
         'timezone': 'Europe/Copenhagen', 'target': 'current_session', 'delivery': 'home_session',
         'wake_allowed': True, 'booking_key': 'op-key-1'}
    a.update(kw)
    return a


@pytest.fixture
def w(isolated_runtime, monkeypatch):
    from core.runtime import db_inbox
    monkeypatch.setattr(db_inbox, '_skema_klar', False)
    from core.identity import user_db, workspace_context as ctx
    from core.services import chat_sessions, keyring_store, attachment_authorization, recurring_tasks
    from core.services.routine_types import RoutinePrincipal
    from core.services.routine_service import RoutineService
    from core.tools import tool_scoping, routine_readonly_tool
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    owner = user_db.create_user(email='op-owner@example.test', name='Owner', password=uuid4().hex, role='owner')
    other = user_db.create_user(email='op-other@example.test', name='Other', password=uuid4().hex, role='member')
    token = ctx.set_context(workspace_name=owner['workspace'], user_id=owner['user_id'], role='owner', channel='desk')
    chat = chat_sessions.create_chat_session(kind='chat')['id']
    chat2 = chat_sessions.create_chat_session(kind='chat')['id']
    code = chat_sessions.create_chat_session(kind='code', workspace_kind='container', workspace_root='/fixture/X')['id']
    t2 = ctx.set_context(workspace_name=other['workspace'], user_id=other['user_id'], role='member', channel='desk')
    other_chat = chat_sessions.create_chat_session(kind='chat')['id']
    ctx.reset_context(t2)
    state = {'mode': 'chat'}
    # Runtime binding helpers only; users, sessions, routines and homes are real SQLite rows.
    monkeypatch.setattr(attachment_authorization, 'current_verified_principal', lambda: ctx.current_user_id())
    monkeypatch.setattr(tool_scoping, 'current_tool_scope', lambda: state['mode'])
    monkeypatch.setattr(routine_readonly_tool, 'enabled', lambda: True)
    monkeypatch.setattr(RoutineService, '_project', staticmethod(lambda view, event: None))
    calls = []
    for name in LEGACY_ENGINE:
        monkeypatch.setattr(recurring_tasks, name, lambda *a, _n=name, **k: calls.append(_n), raising=False)
    from core.services import routine_pause_run_scope, routine_pause_transaction
    prepared = []
    monkeypatch.setattr(routine_pause_run_scope, 'enabled', lambda: True)
    monkeypatch.setattr(routine_pause_transaction, 'prepare_from_tool', lambda rid, **kwargs: prepared.append(rid), raising=False)
    svc = RoutineService(RoutinePrincipal(owner['user_id'], role='owner'))
    yield types.SimpleNamespace(owner=owner, other=other, chat=chat, chat2=chat2, code=code,
                                other_chat=other_chat, ctx=ctx, state=state, svc=svc,
                                legacy_calls=calls, prepared=prepared)
    ctx.reset_context(token)


def _call(w, mode, sid, fn, args):
    w.state['mode'] = mode
    t = w.ctx.set_session_id(sid)
    try:
        return fn(dict(args))
    finally:
        w.ctx.reset_context(t)


def _tools():
    from core.tools import routine_operation_tools as t
    return t


def _rows():
    from core.runtime.db_core import connect
    with connect() as conn:
        if not conn.execute('SELECT 1 FROM sqlite_master WHERE name=?', ('routines',)).fetchone():
            return []
        return [dict(r) for r in conn.execute('SELECT routine_id,owner_user_id FROM routines')]


@pytest.mark.parametrize('key,value', [
    ('target', None), ('target', 'adaptive'), ('target', 'background'), ('target', 'initiative'),
    ('target', 'workspace'), ('timezone', None), ('wake_allowed', None), ('wake_allowed', 'yes'),
    ('booking_key', None), ('delivery', 'background'), ('schedule', {'every': 1}), ('focus', 'legacy'),
    ('purpose', None),
])
def test_invalid_or_legacy_requests_persist_nothing(w, key, value):
    a = _args()
    if value is None:
        a.pop(key)
    else:
        a[key] = value
    res = _call(w, 'chat', w.chat, _tools().schedule_recurring, a)
    assert res['status'] == 'error'
    assert _rows() == [] and w.legacy_calls == []


@pytest.mark.parametrize('mode', ['chat', 'code'])
@pytest.mark.parametrize('target', ['current_session', 'new_dedicated_session'])
def test_current_and_new_homes_and_replay(w, mode, target):
    sid = w.code if mode == 'code' else w.chat
    t = _tools()
    first = _call(w, mode, sid, t.schedule_recurring, _args(target=target))
    assert first['status'] == 'ok' and first['verified'] is True and first['replayed'] is False
    row = w.svc.get(first['routine_id'])
    home = row.delivery_policy['booking']['scope']
    assert home['domain'] == mode and first['home']['session_id'] == home['session_id']
    assert first['schedule'] == {'every': 1, 'unit': 'hours', 'timezone': 'Europe/Copenhagen'}
    if target == 'current_session':
        assert home['session_id'] == sid
    else:
        assert home['session_id'] != sid
        from core.runtime.db_core import connect
        with connect() as conn:
            kind = conn.execute('SELECT kind FROM chat_sessions WHERE session_id=?', (home['session_id'],)).fetchone()[0]
        assert kind == mode
    again = _call(w, mode, sid, t.schedule_recurring, _args(target=target))  # lost response -> same key
    assert again['routine_id'] == first['routine_id'] and again['home'] == first['home']
    assert again['replayed'] is True and len(_rows()) == 1
    changed = _call(w, mode, sid, t.schedule_recurring, _args(target=target, purpose='Different'))
    assert changed['code'] == 'booking_conflict' and len(_rows()) == 1
    assert w.legacy_calls == []


def test_foreign_and_other_home_denied_uniformly(w):
    t = _tools()
    rid = _call(w, 'chat', w.chat, t.schedule_recurring, _args())['routine_id']
    missing = _call(w, 'chat', w.chat2, t.routine_change, {'action': 'cancel', 'routine_id': 'no-such-id'})
    other_home = _call(w, 'chat', w.chat2, t.routine_change, {'action': 'cancel', 'routine_id': rid})
    code_home = _call(w, 'code', w.code, t.routine_change, {'action': 'rename', 'routine_id': rid, 'name': 'X'})
    assert other_home == missing and code_home['code'] == 'denied'
    t_other = w.ctx.set_context(workspace_name=w.other['workspace'], user_id=w.other['user_id'],
                                role='member', session_id=w.other_chat)
    try:
        w.state['mode'] = 'chat'
        foreign = t.routine_change({'action': 'cancel', 'routine_id': rid})
    finally:
        w.ctx.reset_context(t_other)
    assert foreign == missing
    row = w.svc.get(rid)
    assert row.status == 'active' and row.name != 'X'


def test_five_actions_preserve_home_and_report_verified_state(w):
    t = _tools()
    rid = _call(w, 'chat', w.chat, t.schedule_recurring, _args())['routine_id']
    home = w.svc.get(rid).delivery_policy['booking']['scope']
    rev = w.svc.get(rid).delivery_policy['booking']['revision']
    ren = _call(w, 'chat', w.chat, t.routine_change, {'action': 'rename', 'routine_id': rid, 'name': '  New   name '})
    assert ren['status'] == 'ok' and ren['name'] == 'New name' and ren['verified'] is True
    assert w.svc.get(rid).name == 'New name'
    alias = _call(w, 'chat', w.chat, t.routine_change, {'routine_id': rid, 'name': 'Alias name'})
    assert alias['status'] == 'ok' and w.svc.get(rid).name == 'Alias name'
    bad = _call(w, 'chat', w.chat, t.routine_change, {'action': 'reschedule', 'routine_id': rid,
                                                       'schedule': {'every': 2, 'unit': 'hours'}})
    assert bad['status'] == 'error' and w.svc.get(rid).trigger_config['seconds'] == 3600
    res = _call(w, 'chat', w.chat, t.routine_change, {'action': 'reschedule', 'routine_id': rid,
                'schedule': {'every': 2, 'unit': 'hours'}, 'timezone': 'Europe/London'})
    assert res['status'] == 'ok' and res['schedule'] == {'every': 2, 'unit': 'hours', 'timezone': 'Europe/London'}
    row = w.svc.get(rid)
    assert row.trigger_config['seconds'] == 7200 and row.delivery_policy['booking']['scope'] == home
    assert row.delivery_policy['booking']['revision'] == rev + 3
    stale = _call(w, 'chat', w.chat, t.routine_change, {'action': 'cancel', 'routine_id': rid, 'expected_version': 1})
    assert stale['code'] == 'stale_version' and w.svc.get(rid).status == 'active'
    pause = _call(w, 'chat', w.chat, t.routine_change, {'action': 'pause', 'routine_id': rid})
    assert pause['status'] == 'approval_pending' and pause['verified'] is False
    assert w.prepared == [rid] and w.svc.get(rid).status == 'active'
    w.svc.pause(rid)
    resumed = _call(w, 'chat', w.chat, t.routine_change, {'action': 'resume', 'routine_id': rid})
    assert resumed['status'] == 'ok' and w.svc.get(rid).status == 'active'
    cancelled = _call(w, 'chat', w.chat, t.routine_change, {'action': 'cancel', 'routine_id': rid})
    assert cancelled['status'] == 'ok' and cancelled['routine_status'] == 'stopped'
    assert w.svc.get(rid).status == 'stopped' and w.svc.get(rid).delivery_policy['booking']['scope'] == home
    assert w.legacy_calls == []


def test_code_home_actions_require_that_exact_code_session(w):
    t = _tools()
    rid = _call(w, 'code', w.code, t.schedule_recurring, _args(target='new_dedicated_session'))['routine_id']
    home_sid = w.svc.get(rid).delivery_policy['booking']['scope']['session_id']
    assert _call(w, 'code', w.code, t.routine_change, {'action': 'cancel', 'routine_id': rid})['code'] == 'denied'
    ok = _call(w, 'code', home_sid, t.routine_change, {'action': 'cancel', 'routine_id': rid})
    assert ok['status'] == 'ok' and w.svc.get(rid).status == 'stopped'


def test_revocation_between_preview_and_effect_denies(w):
    from core.runtime.db_core import connect
    t = _tools()
    rid = _call(w, 'chat', w.chat, t.schedule_recurring, _args())['routine_id']
    with connect() as conn:
        conn.execute('UPDATE chat_sessions SET archived=1 WHERE session_id=?', (w.chat,))
    res = _call(w, 'chat', w.chat, t.routine_change, {'action': 'rename', 'routine_id': rid, 'name': 'Late'})
    assert res['status'] == 'error' and w.svc.get(rid).name != 'Late'


def test_role_loss_denies_booking_and_change(w):
    from core.runtime.db_core import connect
    t = _tools()
    rid = _call(w, 'chat', w.chat, t.schedule_recurring, _args())['routine_id']
    with connect() as conn:
        conn.execute("UPDATE users SET role='guest' WHERE user_id=?", (w.owner['user_id'],))
    assert _call(w, 'chat', w.chat, t.routine_change, {'action': 'cancel', 'routine_id': rid})['status'] == 'error'
    assert _call(w, 'chat', w.chat, t.schedule_recurring, _args(booking_key='after-loss'))['status'] == 'error'
    assert len(_rows()) == 1


def test_unauthenticated_binding_denied(w, monkeypatch):
    from core.services import attachment_authorization
    monkeypatch.setattr(attachment_authorization, 'current_verified_principal', lambda: '')
    assert _call(w, 'chat', w.chat, _tools().schedule_recurring, _args())['code'] == 'denied'
    assert _rows() == []


def test_legacy_public_routes_use_canonical_service_only(w):
    from core.tools import recurring_scheduler_tools as old
    res = _call(w, 'chat', w.chat, old._exec_schedule_recurring, _args())
    assert res['status'] == 'ok' and len(_rows()) == 1
    rid = res['routine_id']
    listed = _call(w, 'chat', w.chat, old._exec_list_recurring, {})
    assert [r['routine_id'] for r in listed['routines']] == [rid]
    assert _call(w, 'chat', w.chat2, old._exec_list_recurring, {})['routines'] == []
    for name, extra in [('_exec_set_recurring_channel', {'channel': 'push'}),
                        ('_exec_set_recurring_weekdays', {'weekdays': 'man-fre'}),
                        ('_exec_set_recurring_weekday_times', {'weekday_times': {}})]:
        out = getattr(old, name)({'task_id': rid, **extra})
        assert out['status'] == 'retired'
    for definition in old.RECURRING_TOOL_DEFINITIONS:
        assert definition['function']['name'] in {'schedule_recurring', 'list_recurring', 'cancel_recurring'}
        assert 'initiative' not in definition['function']['description']
    cancelled = _call(w, 'chat', w.chat, old._exec_cancel_recurring, {'task_id': rid})
    assert cancelled['status'] == 'ok' and w.svc.get(rid).status == 'stopped'
    assert _call(w, 'chat', w.chat, old._exec_cancel_recurring, {'task_id': 'legacy-task-1'})['code'] == 'denied'
    assert w.legacy_calls == []
