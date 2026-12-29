"""Authenticated exact-home booking, using real isolated SQLite/encrypted records."""
from dataclasses import replace
from uuid import uuid4
import importlib
import pytest

@pytest.fixture
def booking_world(isolated_runtime, monkeypatch):
    from core.runtime import db_inbox
    monkeypatch.setattr(db_inbox, "_skema_klar", False)
    from core.identity import user_db, workspace_context as ctx
    from core.services import chat_sessions, keyring_store
    from core.services.routine_types import RoutinePrincipal, RoutineCreate
    from core.services.routine_service import RoutineService
    # Keep the real wrapped keystore inside isolated_runtime; never host OS keyring.
    monkeypatch.setattr(keyring_store,'_keyring',lambda:None)
    owner=user_db.create_user(email='booking-owner@example.test',name='Owner',password=uuid4().hex,role='owner')
    other=user_db.create_user(email='booking-other@example.test',name='Other',password=uuid4().hex,role='member')
    token=ctx.set_context(workspace_name=owner['workspace'],user_id=owner['user_id'],role='owner',channel='desk')
    chat=chat_sessions.create_chat_session(kind='chat')['id']
    code=chat_sessions.create_chat_session(kind='code',workspace_kind='container',workspace_root='/fixture/X')['id']
    ctx.reset_context(ctx.set_session_id(chat))
    def command(**kw):
        values=dict(name='Explicit routine',instruction=b'Read the fixture',capability_scope='chat',trigger_kind='interval',trigger_config={'seconds':600,'timezone':'Europe/Copenhagen'},home_choice='CURRENT_SESSION',booking_key='key-1',wake_allowed=True,origin_session_id=chat)
        values.update(kw);return RoutineCreate(**values)
    service=RoutineService(RoutinePrincipal(owner['user_id'],role='owner'))
    service._test_original_project = RoutineService._project
    monkeypatch.setattr(RoutineService,'_project',staticmethod(lambda view,event:None))
    yield owner,other,chat,code,ctx,service,command
    ctx.reset_context(token)

def _rows():
    from core.runtime.db_core import connect
    with connect() as conn:
        return [dict(r) for r in conn.execute('SELECT routine_id,owner_user_id FROM routines')] if conn.execute("SELECT 1 FROM sqlite_master WHERE name='routines'").fetchone() else []

def test_current_chat_home_is_persisted_and_never_latest(booking_world):
    owner,_,chat,code,ctx,service,command=booking_world
    with pytest.raises((ValueError,PermissionError)):
        service.create_and_activate(command(home_choice=''))
    view=service.create_and_activate(command())
    home=view.delivery_policy['booking']['scope']
    assert (home['owner_id'],home['domain'],home['session_id'])==(owner['user_id'],'chat',chat)
    t=ctx.set_session_id(code)
    try:
        assert service.get(view.id).delivery_policy['booking']['scope']==home
    finally:ctx.reset_context(t)

@pytest.mark.parametrize('mode',['chat','code'])
def test_dedicated_home_real_once_after_restart(booking_world,mode):
    owner,_,chat,code,ctx,service,command=booking_world
    sid=code if mode=='code' else chat
    t=ctx.set_session_id(sid)
    try:
        cmd=command(home_choice='NEW_DEDICATED_SESSION',capability_scope=mode,origin_session_id=sid)
        first=service.create_and_activate(cmd)
        module=importlib.reload(importlib.import_module('core.services.routine_service'))
        second=module.RoutineService(service.principal).create_and_activate(cmd)
        assert first.id==second.id
        home=first.delivery_policy['booking']['scope'];assert home==second.delivery_policy['booking']['scope']
        assert home['session_id']!=sid and home['domain']==mode
        from core.runtime.db_core import connect
        with connect() as conn:
            row=conn.execute('SELECT owner_user_id,kind,workspace_kind,workspace_root FROM chat_sessions WHERE session_id=?',(home['session_id'],)).fetchone()
            assert row and row['owner_user_id']==owner['user_id'] and row['kind']==mode
            assert conn.execute('SELECT count(*) FROM routines').fetchone()[0]==1
            assert conn.execute('SELECT count(*) FROM chat_sessions').fetchone()[0]==3
        if mode=='code':assert (row['workspace_kind'],row['workspace_root'])==('container','/fixture/X')
    finally:ctx.reset_context(t)

def test_changed_payload_conflicts_distinct_key_intentionally_books_twice(booking_world):
    *_,service,command=booking_world
    a=service.create_and_activate(command())
    with pytest.raises(ValueError,match='(?i)conflict'):
        service.create_and_activate(command(instruction=b'Changed instruction'))
    b=service.create_and_activate(command(booking_key='deliberate-second'))
    assert a.id!=b.id and len(_rows())==2

def test_projection_failure_is_durably_repaired_without_second_home(booking_world,monkeypatch):
    *_,service,command=booking_world
    def fail(*args):raise RuntimeError('projection unavailable')
    monkeypatch.setattr(type(service),'_project',staticmethod(fail))
    with pytest.raises(RuntimeError,match='projection unavailable'):
        service.create_and_activate(command(home_choice='NEW_DEDICATED_SESSION'))
    assert len(_rows())==1
    from core.runtime.db_core import connect
    with connect() as conn:
        assert conn.execute('SELECT booking_projection_pending FROM routines').fetchone()[0]==1
        homes=conn.execute('SELECT count(*) FROM chat_sessions').fetchone()[0]
    seen=[];monkeypatch.setattr(type(service),'_project',staticmethod(lambda v,e:seen.append((v.id,e))))
    view=service.create_and_activate(command(home_choice='NEW_DEDICATED_SESSION'))
    assert seen==[(view.id,'created')]
    with connect() as conn:
        assert conn.execute('SELECT booking_projection_pending FROM routines').fetchone()[0]==0
        assert conn.execute('SELECT count(*) FROM chat_sessions').fetchone()[0]==homes

def test_failed_dedicated_create_rolls_back_definition(booking_world,monkeypatch):
    *_,service,command=booking_world
    from core.services import routine_session
    def fail(*a,**kw):raise RuntimeError('session create failed')
    monkeypatch.setattr(routine_session,'create_routine_home',fail)
    with pytest.raises(RuntimeError,match='session create failed'):
        service.create_and_activate(command(home_choice='NEW_DEDICATED_SESSION'))
    assert _rows()==[]

@pytest.mark.parametrize('change',['wrong_mode','other_owner','no_auth','role_loss','fake_booking'])
def test_invalid_origin_or_authority_never_creates_definition(booking_world,change):
    owner,other,chat,code,ctx,service,command=booking_world
    from core.runtime.db_core import connect
    kwargs={};token=None
    if change=='wrong_mode':kwargs['capability_scope']='code'
    elif change=='other_owner':token=ctx.set_context(workspace_name=other['workspace'],user_id=other['user_id'],role='member',session_id=chat)
    elif change=='no_auth':token=ctx.set_context(workspace_name=owner['workspace'],session_id=chat)
    elif change=='role_loss':
        with connect() as conn:conn.execute("UPDATE users SET role='guest' WHERE user_id=?",(owner['user_id'],))
    else:kwargs['delivery_policy']={'booking':{'scope':{'session_id':code}}}
    try:
        with pytest.raises((ValueError,PermissionError)):
            service.create_and_activate(command(**kwargs))
        assert _rows()==[]
    finally:
        if token:ctx.reset_context(token)

def test_alias_owner_retries_same_canonical_booking(booking_world):
    owner,_,chat,_,ctx,service,command=booking_world
    from core.identity import user_db
    from core.runtime import db
    from core.services.routine_service import RoutineService
    from core.services.routine_types import RoutinePrincipal
    db.update_user_row(owner['user_id'],{'discord_id_enc':user_db._enc(owner['user_id'],'123456789')})
    first=service.create_and_activate(command())
    token=ctx.set_context(workspace_name=owner['workspace'],user_id='123456789',role='owner',session_id=chat)
    try:
        second=RoutineService(RoutinePrincipal('123456789',role='owner')).create_and_activate(command())
        assert second.id==first.id and second.owner_user_id==owner['user_id'] and len(_rows())==1
    finally:ctx.reset_context(token)

def test_concurrent_same_key_has_one_definition_and_one_real_home(booking_world):
    owner,_,chat,_,ctx,service,command=booking_world
    from concurrent.futures import ThreadPoolExecutor
    def book(_):
        token=ctx.set_context(workspace_name=owner['workspace'],user_id=owner['user_id'],role='owner',session_id=chat)
        try:return service.create_and_activate(command(home_choice='NEW_DEDICATED_SESSION'))
        finally:ctx.reset_context(token)
    with ThreadPoolExecutor(max_workers=2) as pool:a,b=list(pool.map(book,range(2)))
    assert a.id==b.id and a.delivery_policy['booking']['scope']==b.delivery_policy['booking']['scope']
    from core.runtime.db_core import connect
    with connect() as conn:
        assert conn.execute('SELECT count(*) FROM routines').fetchone()[0]==1
        assert conn.execute('SELECT count(*) FROM routine_versions').fetchone()[0]==1
        assert conn.execute('SELECT count(*) FROM chat_sessions').fetchone()[0]==3

@pytest.mark.parametrize('change',['kind','workspace','role'])
def test_authority_lost_between_capture_and_commit_rolls_back(booking_world,monkeypatch,change):
    owner,_,chat,_,ctx,service,command=booking_world
    from core.runtime import db_routines
    from core.runtime.db_core import connect
    original=db_routines.create_booked_routine
    def changed(**kw):
        with connect() as conn:
            if change=='kind':conn.execute("UPDATE chat_sessions SET kind='code' WHERE session_id=?",(chat,))
            elif change=='workspace':conn.execute("UPDATE chat_sessions SET workspace_root='/changed' WHERE session_id=?",(chat,))
            else:conn.execute("UPDATE users SET role='guest' WHERE user_id=?",(owner['user_id'],))
        return original(**kw)
    monkeypatch.setattr(db_routines,'create_booked_routine',changed)
    with pytest.raises(PermissionError,match='origin changed'):
        service.create_and_activate(command(home_choice='NEW_DEDICATED_SESSION'))
    assert _rows()==[]

def test_schedule_edit_retains_home_and_rejects_binding_injection(booking_world):
    *_,service,command=booking_world
    first=service.create_and_activate(command(wake_allowed=False))
    binding=first.delivery_policy['booking']
    edit=service.update(first.id,expected_version=1,patch={'trigger_config':{'seconds':1200,'timezone':'Europe/Copenhagen'},'delivery_policy':{'channel':'desk'}})
    assert edit.delivery_policy['booking']['scope']==binding['scope']
    assert edit.delivery_policy['booking']['revision']==binding['revision']+1 and binding['wake_allowed'] is False
    assert edit.trigger_config=={'seconds':1200,'timezone':'Europe/Copenhagen'}
    with pytest.raises(ValueError,match='repair'):
        service.update(first.id,expected_version=2,patch={'delivery_policy':{'booking':binding}})
    with pytest.raises(PermissionError,match='repair'):
        service.update(first.id,expected_version=2,patch={'capability_scope':'code'})

def test_authenticated_api_requires_choice_and_returns_actual_home(booking_world):
    owner,_,chat,_,ctx,service,command=booking_world
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.routes.routines import router
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from core.runtime.jarvisx_auth import issue_token
    app=FastAPI();app.middleware('http')(jarvisx_user_routing_middleware);app.include_router(router)
    headers={'Authorization':'Bearer '+issue_token(user_id=owner['user_id'],role='owner')['token']}
    body={'name':'API booking','instruction':'Read fixture','capability_scope':'chat','trigger_kind':'interval','trigger_config':{'seconds':600},'origin_session_id':chat,'booking_key':'api-book-1','wake_allowed':True}
    context=ctx.set_context(workspace_name=owner['workspace'])
    try:
        with TestClient(app) as client:
            assert client.post('/api/routines',headers=headers,json=body).status_code==422
            good=client.post('/api/routines',headers=headers,json={**body,'home_choice':'NEW_DEDICATED_SESSION'})
            assert good.status_code==200,good.text
            data=good.json();assert data['home']['session_id']!=chat and data['home']['domain']=='chat' and data['status']=='active'
            actual=client.get('/api/routines/'+data['routine_id']+'/chat-session',headers=headers)
            assert actual.status_code==200 and actual.json()['session_id']==data['home']['session_id']
            replay=client.post('/api/routines',headers=headers,json={**body,'home_choice':'NEW_DEDICATED_SESSION'})
            assert replay.status_code==200 and replay.json()['routine_id']==data['routine_id']
            conflict=client.post('/api/routines',headers=headers,json={**body,'home_choice':'NEW_DEDICATED_SESSION','instruction':'Changed'})
            assert conflict.status_code==409
            assert client.post('/api/routines',json={**body,'home_choice':'CURRENT_SESSION'}).status_code in (401,403)
    finally:ctx.reset_context(context)


def test_deleted_dedicated_home_retry_never_recreates_or_relocates(booking_world):
    *_,service,command=booking_world
    cmd=command(home_choice='NEW_DEDICATED_SESSION')
    first=service.create_and_activate(cmd)
    sid=first.delivery_policy['booking']['scope']['session_id']
    from core.runtime.db_core import connect
    with connect() as conn:conn.execute('DELETE FROM chat_sessions WHERE session_id=?',(sid,))
    with pytest.raises(PermissionError,match='explicit repair'):
        service.create_and_activate(cmd)
    with connect() as conn:
        assert conn.execute('SELECT count(*) FROM routines').fetchone()[0]==1
        assert conn.execute('SELECT count(*) FROM chat_sessions').fetchone()[0]==2


def test_pause_stop_and_same_key_retry_do_not_resurrect_or_change_home(booking_world):
    *_,service,command=booking_world
    cmd=command(home_choice='NEW_DEDICATED_SESSION')
    first=service.create_and_activate(cmd);scope=first.delivery_policy['booking']['scope']
    assert service.pause(first.id).status=='paused'
    assert service.create_and_activate(cmd).status=='paused'
    assert service.resume(first.id).status=='active'
    assert service.stop(first.id).status=='stopped'
    replay=service.create_and_activate(cmd)
    assert replay.status=='stopped' and replay.delivery_policy['booking']['scope']==scope and len(_rows())==1


def test_owned_autonomous_log_is_not_a_user_booking_origin(booking_world):
    owner,_,chat,_,ctx,service,command=booking_world
    from core.runtime.db_core import connect
    sid='auto-fixture-log'
    with connect() as conn:
        conn.execute("INSERT INTO chat_sessions(session_id,title,kind,owner_user_id,created_at,updated_at) VALUES (?,?,?,?,?,?)",(sid,'System log','chat',owner['user_id'],'2026-01-01','2026-01-01'))
    token=ctx.set_session_id(sid)
    try:
        with pytest.raises(PermissionError):service.create_and_activate(command(origin_session_id=sid))
        assert _rows()==[]
    finally:ctx.reset_context(token)


def test_projection_written_then_response_lost_retries_one_durable_event(booking_world,monkeypatch):
    owner,_,_,_,_,service,command=booking_world
    from core.services import inbox_state
    from core.runtime.db_core import connect
    original=inbox_state.registrer_kilde
    calls=[]
    def lose_first_response(**kw):
        calls.append(kw['kilde_id'])
        result=original(**kw)
        if len(calls)==1:raise RuntimeError('response lost after durable inbox write')
        return result
    monkeypatch.setattr(inbox_state,'registrer_kilde',lose_first_response)
    monkeypatch.setattr(type(service),'_project',staticmethod(service._test_original_project))
    cmd=command(home_choice='NEW_DEDICATED_SESSION')
    with pytest.raises(RuntimeError,match='projection remains pending'):
        service.create_and_activate(cmd)
    second=service.create_and_activate(cmd)
    assert len(calls)==2 and len(set(calls))==1
    with connect() as conn:
        assert conn.execute('SELECT count(*) FROM routines').fetchone()[0]==1
        assert conn.execute('SELECT count(*) FROM chat_sessions').fetchone()[0]==3
        assert conn.execute('SELECT booking_projection_pending FROM routines').fetchone()[0]==0
        assert conn.execute('SELECT count(*) FROM inbox_items WHERE bruger_id=? AND kilde_id=?',(owner['user_id'],calls[0])).fetchone()[0]==1

def test_fresh_no_network_process_retries_same_booking_and_home(booking_world):
    owner,_,chat,_,ctx,service,command=booking_world
    import json,os,subprocess,sys
    from dataclasses import asdict
    from pathlib import Path
    cmd=command(home_choice='NEW_DEDICATED_SESSION')
    first=service.create_and_activate(cmd)
    values=asdict(cmd);values['instruction']=cmd.instruction.decode()
    payload={'owner':owner['user_id'],'workspace':owner['workspace'],'session':chat,'command':values}
    script='''
import json,sys,socket
p=json.load(sys.stdin)
def denied(*a,**kw):raise RuntimeError('test network denied')
socket.socket.connect=denied;socket.create_connection=denied
from core.services import keyring_store
keyring_store._keyring=lambda:None
from core.identity.workspace_context import set_context
set_context(workspace_name=p['workspace'],user_id=p['owner'],role='owner',session_id=p['session'])
from core.services.routine_service import RoutineService
from core.services.routine_types import RoutineCreate,RoutinePrincipal
p['command']['instruction']=p['command']['instruction'].encode()
v=RoutineService(RoutinePrincipal(p['owner'],role='owner')).create_and_activate(RoutineCreate(**p['command']))
print(json.dumps({'id':v.id,'home':v.delivery_policy['booking']['scope']['session_id'],'replayed':v.booking_replayed}))
'''
    env={'PATH':os.defpath,'HOME':os.environ['HOME'],'JARVIS_WORKSPACES_DIR':os.environ['JARVIS_WORKSPACES_DIR'],'LANG':'C.UTF-8'}
    result=subprocess.run([sys.executable,'-c',script],input=json.dumps(payload),text=True,capture_output=True,env=env,cwd=Path(__file__).resolve().parents[1],timeout=20)
    assert result.returncode==0,result.stderr
    replay=json.loads(result.stdout)
    assert replay=={'id':first.id,'home':first.delivery_policy['booking']['scope']['session_id'],'replayed':True}
    from core.runtime.db_core import connect
    with connect() as conn:
        assert conn.execute('SELECT count(*) FROM routines').fetchone()[0]==1
        assert conn.execute('SELECT count(*) FROM chat_sessions').fetchone()[0]==3
