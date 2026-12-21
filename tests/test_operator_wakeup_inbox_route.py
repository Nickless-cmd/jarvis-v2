"""The actual authenticated callback route only registers a persisted booking."""
from tests.inbox_admission_support import world
from core.identity.workspace_context import set_context, reset_context


def test_callback_requires_verified_current_owner_and_exact_booking(world, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.routes.jarvisx_processes import router
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from core.runtime.jarvisx_auth import issue_token
    from core.services import self_wakeup, visible_runs
    app=FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(router)
    token=set_context(workspace_name='owner',user_id='owner',role='owner',session_id=world[3])
    try:
        booking=self_wakeup.schedule_self_wakeup(delay_seconds=120,prompt='callback fixture')
        wid=booking['wakeup']['wakeup_id']
    finally: reset_context(token)
    calls=[]
    monkeypatch.setattr(visible_runs,'start_autonomous_run',lambda *a,**k:calls.append((a,k)))
    headers={'Authorization':'Bearer '+issue_token(user_id='owner',role='owner')['token']}
    forged_role={'Authorization':'Bearer '+issue_token(user_id='other',role='owner')['token']}
    with TestClient(app) as client:
        assert client.post('/api/operator/wakeup-fired',json={'wakeup_id':wid}).status_code==401
        assert client.post('/api/operator/wakeup-fired',headers=forged_role,json={'wakeup_id':wid}).status_code==403
        wrong=client.post('/api/operator/wakeup-fired',headers=headers,json={'wakeup_id':wid,'session_id':world[4]})
        assert wrong.status_code==200 and wrong.json()['registered'] is False
        good=client.post('/api/operator/wakeup-fired',headers=headers,json={'wakeup_id':wid,'session_id':world[3]})
        assert good.status_code==200,good.text
        assert good.json()['registered'] is True,good.json()
        assert good.json()['re_engaged'] is False
    assert calls==[]
    records=self_wakeup._load()
    assert len(records)==1 and not records[0].get('dispatched', False)
