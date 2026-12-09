"""Warmer request ownership and context boundaries; no provider calls."""
import sqlite3
from contextlib import contextmanager
from types import SimpleNamespace


def test_global_session_is_owned_and_mode_scoped(monkeypatch):
    import scripts.primary_cache_warmer as w
    from core.runtime import db
    c=sqlite3.connect(':memory:')
    c.executescript('''CREATE TABLE chat_sessions(id INTEGER,session_id TEXT,kind TEXT,archived INT,updated_at INT);
CREATE TABLE chat_messages(session_id TEXT,user_id TEXT,workspace_name TEXT);
INSERT INTO chat_sessions VALUES(1,'own-chat','chat',0,1),(2,'own-code','code',0,2),(3,'foreign','chat',0,3),(4,'archived','chat',1,4);
INSERT INTO chat_messages VALUES('own-chat','u','w'),('own-code','u','w'),('foreign','other','other'),('archived','u','w');''')
    @contextmanager
    def connect():yield c
    monkeypatch.setattr(db,'connect',connect)
    assert w._nyeste_session_id(workspace_name='w',user_id='u',tool_scope='chat')=='own-chat'
    assert w._nyeste_session_id(workspace_name='w',user_id='u',tool_scope='code')=='own-code'
    assert w._nyeste_session_id(workspace_name='other',user_id='u',tool_scope='chat') is None
    assert w._nyeste_session_id(workspace_name='w',user_id='',tool_scope='chat') is None


def test_global_context_preserves_actual_role_session_and_cleanup(monkeypatch):
    import scripts.primary_cache_warmer as w
    from core.identity import users,workspace_context as ctx
    monkeypatch.setattr(users,'find_user_by_discord_id',lambda uid:SimpleNamespace(workspace='w',role='member'))
    outer=ctx.set_context(workspace_name='outer',user_id='outer',role='owner',session_id='outer')
    try:
        t=w._sæt_warmer_kontekst('w',user_id='u',session_id='owned')
        assert (ctx.current_user_id(),ctx.current_session_id(),ctx.current_role())==('u','owned','member')
        w._nulstil_warmer_kontekst(t)
        assert ctx.current_session_id()=='outer'
        assert w._sæt_warmer_kontekst('foreign',user_id='u',session_id='owned') is None
    finally:ctx.reset_context(outer)


def test_session_schemas_and_messages_share_context(monkeypatch):
    from core.services import session_prewarm as sp,visible_model as vm
    from core.identity import workspace_context as ctx
    from core.tools import simple_tools
    from core.services import turens_vaerktoejer as pin
    seen=[]
    def snapshot():return (ctx.current_user_id(),ctx.current_session_id(),ctx.current_role())
    def messages(*a,**kw):
        seen.append(snapshot());return [{'role':'system','content':'fixture'}]
    def tools(**kw):
        seen.append(snapshot());return [{'type':'function','function':{'name':'scoped_tool','parameters':{'type':'object'}}}]
    monkeypatch.setattr(sp,'session_prewarm_enabled',lambda:True)
    monkeypatch.setattr(sp,'_deepseek_key',lambda:'fixture')
    monkeypatch.setattr(vm,'_build_visible_chat_messages_for_github',messages)
    monkeypatch.setattr(simple_tools,'get_tool_definitions',tools)
    monkeypatch.setattr(pin,'vaerktoejer_for_session',lambda all_tools,**kw:all_tools)
    payloads=[]
    monkeypatch.setattr(sp,'_post_deepseek',lambda key,payload:payloads.append(payload) or None)
    t=ctx.set_context(workspace_name='outer',user_id='outer',session_id='outer')
    try:
        sp.warm_session_prefix('owned',user_id='u',workspace_name='w',role='member',force=True)
        assert seen==[('u','owned','member')]*2
        assert ctx.current_session_id()=='outer'
        assert payloads[0]['tools'][0]['function']['name']=='scoped_tool'
    finally:ctx.reset_context(t)


def test_missing_owned_session_does_not_warm_speculative_tools(monkeypatch):
    import scripts.primary_cache_warmer as w
    monkeypatch.setenv('DEEPSEEK_API_KEY','fixture')
    monkeypatch.setattr(w,'_discover_active_workspaces',lambda:['w'])
    monkeypatch.setattr(w,'_brugere_pr_workspace',lambda:{'w':'u'})
    monkeypatch.setattr(w,'_nyeste_session_id',lambda **kw:None)
    monkeypatch.setattr(w,'_touch_last_run',lambda:None)
    calls=[]
    monkeypatch.setattr(w,'_warm_one_workspace',lambda *a,**kw:calls.append(kw))
    assert w.main(['--dry-run'])==0
    assert not calls
