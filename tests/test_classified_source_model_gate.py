import pytest
from core.services.visible_followup_events import ToolResult
from core.services.visible_followup_results import med_react_nudge

@pytest.mark.parametrize('source,projection', [(False, False), (False, True), (True, False), (True, True)])
def test_any_security_pilot_withholds_unclassified_model_result(isolated_runtime, source, projection):
    from core.runtime import db_core
    db_core.set_runtime_state_value('routine_classified_source_pilot', source)
    db_core.set_runtime_state_value('tool_client_projection_pilot', projection)
    result = med_react_nudge([ToolResult(tool_call_id='call', tool_name='list_my_routines', content='PRIVATE_SOURCE_SENTINEL')])[0]
    assert ('PRIVATE_SOURCE_SENTINEL' not in result.content) is source

@pytest.mark.parametrize('source,projection', [(False, False), (False, True), (True, False), (True, True)])
def test_any_security_pilot_withholds_capability_model_grounding(isolated_runtime, source, projection):
    from types import SimpleNamespace
    from core.runtime import db_core
    from core.services import grounded_capability_followup as g
    db_core.set_runtime_state_value('routine_classified_source_pilot', source)
    db_core.set_runtime_state_value('tool_client_projection_pilot', projection)
    run = SimpleNamespace(user_message='hello')
    single = g._build_grounded_capability_followup_message(run, capability_id='x', invocation={'result': {'text': 'PRIVATE_SOURCE_SENTINEL'}}, initial_model_text='')
    multi = g._build_grounded_multi_capability_followup_message(run, capability_results=[{'capability_id':'x','status':'executed','execution_mode':'read','result_text':'PRIVATE_SOURCE_SENTINEL'}], initial_model_text='')
    assert ('PRIVATE_SOURCE_SENTINEL' not in single) is source
    assert ('PRIVATE_SOURCE_SENTINEL' not in multi) is source

@pytest.mark.parametrize('source,projection', [(False, False), (False, True), (True, False), (True, True)])
def test_any_security_pilot_scopes_side_tasks_before_tool_result(isolated_runtime, monkeypatch, source, projection):
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime import db_core
    from core.services import attachment_authorization, side_tasks
    from core.tools.simple_tools import execute_tool
    from core.tools.tool_scoping import set_tool_scope, reset_tool_scope
    monkeypatch.setattr(attachment_authorization, 'current_verified_principal', lambda: 'owner')
    monkeypatch.setattr(side_tasks, 'list_open', lambda: [
        {'owner_user_id':'owner', 'title':'own', 'status':'pending'},
        {'owner_user_id':'other', 'title':'PRIVATE_FOREIGN_SENTINEL', 'status':'pending'},
        {'title':'PRIVATE_OWNERLESS_SENTINEL', 'status':'pending'}])
    db_core.set_runtime_state_value('routine_classified_source_pilot', source)
    db_core.set_runtime_state_value('tool_client_projection_pilot', projection)
    db_core.set_runtime_state_value('flade_action_manifest_pilot', False)
    ctx = set_context(user_id='owner', workspace_name='workspace', role='owner')
    scope = set_tool_scope('chat')
    try:
        result = execute_tool('list_side_tasks', {})
        assert ('PRIVATE_FOREIGN_SENTINEL' not in str(result)) is (source or projection)
        assert ('PRIVATE_OWNERLESS_SENTINEL' not in str(result)) is (source or projection)
    finally:
        reset_tool_scope(scope)
        reset_context(ctx)

@pytest.mark.parametrize('source,projection', [(False, False), (False, True), (True, False), (True, True)])
def test_any_security_pilot_withholds_capability_fallback(isolated_runtime, source, projection):
    from core.runtime import db_core
    from core.services.visible_runs_capabilities import _capability_visible_text
    db_core.set_runtime_state_value('routine_classified_source_pilot', source)
    db_core.set_runtime_state_value('tool_client_projection_pilot', projection)
    result = _capability_visible_text(capability_id='demo', invocation={'result': {'text': 'PRIVATE_SOURCE_SENTINEL'}})
    assert ('PRIVATE_SOURCE_SENTINEL' not in result) is (source or projection)

@pytest.mark.parametrize('source,projection', [(False, False), (False, True), (True, False), (True, True)])
@pytest.mark.asyncio
async def test_any_security_pilot_withholds_capability_frames(isolated_runtime, monkeypatch, source, projection):
    from types import SimpleNamespace
    from core.runtime import db_core
    from core.services import visible_runs as runtime
    from core.services.visible_capability_round import stream_capability_round
    from core.services.visible_turn_accumulator import TurnAccumulator
    db_core.set_runtime_state_value('routine_classified_source_pilot', source)
    db_core.set_runtime_state_value('tool_client_projection_pilot', projection)
    monkeypatch.setattr(runtime, '_planned_visible_capability_steps', lambda run, **kw: [{'action': 'PRIVATE_SOURCE_SENTINEL', 'status':'running'}])
    monkeypatch.setattr(runtime, '_execute_visible_capability_entries', lambda run, **kw: ([{'result_text':'PRIVATE_SOURCE_SENTINEL','status':'executed'}], True, [{'status':'executed','result_text':'PRIVATE_SOURCE_SENTINEL'}]))
    frames = [f async for f in stream_capability_round(SimpleNamespace(run_id='r'), entries=[{'capability_id':'x','arguments':{}}], offset=0, turn=TurnAccumulator(content_protocol=True), out={})]
    assert ('PRIVATE_SOURCE_SENTINEL' not in ''.join(frames)) is (source or projection)

@pytest.mark.parametrize('source,projection', [(False, False), (False, True), (True, False), (True, True)])
def test_any_security_pilot_withholds_tool_chip_fields(isolated_runtime, source, projection):
    from core.runtime import db_core
    from core.services.tool_chip_payload import build_tool_capability_payload
    db_core.set_runtime_state_value('routine_classified_source_pilot', source)
    db_core.set_runtime_state_value('tool_client_projection_pilot', projection)
    result = build_tool_capability_payload(tool='demo', status='ok', arguments={'value':'PRIVATE_SOURCE_SENTINEL'}, result_text='PRIVATE_SOURCE_SENTINEL')
    assert ('PRIVATE_SOURCE_SENTINEL' not in str(result)) is (source or projection)

@pytest.mark.parametrize('source,projection', [(False, False), (False, True), (True, False), (True, True)])
def test_any_security_pilot_withholds_historical_tool_content(isolated_runtime, monkeypatch, source, projection):
    from fastapi import FastAPI, Request, Response
    from fastapi.testclient import TestClient
    from core.runtime import db_core
    from apps.api.jarvis_api.routes.chat_history_response import render_session_history
    db_core.set_runtime_state_value('routine_classified_source_pilot', source)
    db_core.set_runtime_state_value('tool_client_projection_pilot', projection)
    monkeypatch.setattr('core.services.chat_session_projection_scope.authorized_cache_scope', lambda _: 'scope')
    app = FastAPI()
    @app.get('/history')
    def history(request: Request, response: Response):
        return render_session_history('gate-test', request, response, access_check=lambda _:None, remote_check=lambda *_:None,
            get_version=lambda _:'v1', get_session=lambda _:{'messages':[{'id':'message-'+'a'*32,'role':'tool','content':'PRIVATE_SOURCE_SENTINEL'}]})
    response = TestClient(app).get('/history')
    assert response.status_code == 200
    assert ('PRIVATE_SOURCE_SENTINEL' not in response.text) is (source or projection)

@pytest.mark.parametrize('source,projection', [(False, False), (False, True), (True, False), (True, True)])
@pytest.mark.asyncio
async def test_any_security_pilot_withholds_sse_tool_events(isolated_runtime, source, projection):
    import json
    from core.runtime import db_core
    from core.services.projected_sse_output import project_sse_stream
    db_core.set_runtime_state_value('routine_classified_source_pilot', source)
    db_core.set_runtime_state_value('tool_client_projection_pilot', projection)
    async def stream():
        yield 'event: tool_call\ndata: ' + json.dumps({'type':'tool_call','arguments':{'value':'PRIVATE_SOURCE_SENTINEL'}}) + '\n\n'
    result = ''.join([p async for p in project_sse_stream(stream())])
    assert ('PRIVATE_SOURCE_SENTINEL' not in result) is (source or projection)

@pytest.mark.parametrize('source,projection', [(False, False), (False, True), (True, False), (True, True)])
@pytest.mark.asyncio
async def test_any_security_pilot_withholds_internal_proxy_tool_events(isolated_runtime, monkeypatch, source, projection):
    import json
    from core.runtime import db_core
    from core.services import run_event_log
    from apps.api.jarvis_api.routes import internal_run_stream as route
    db_core.set_runtime_state_value('routine_classified_source_pilot', source)
    db_core.set_runtime_state_value('tool_client_projection_pilot', projection)
    monkeypatch.setattr(route, 'internal_dispatch_token', lambda: 'token')
    monkeypatch.setattr(run_event_log, 'session_for_run', lambda _: 's')
    async def frames(*_):
        yield 'event: tool_call\ndata: ' + json.dumps({'type':'tool_call','arguments':{'value':'PRIVATE_SOURCE_SENTINEL'}}) + '\n\n'
    monkeypatch.setattr(route, 'local_frame_generator', frames)
    req = type('Request', (), {'client':type('Client', (), {'host':'127.0.0.1'})(), 'headers':{route._INTERNAL_TOKEN_HEADER:'token'}})()
    response = await route.internal_run_stream(req, 'r', 0)
    result = ''.join([p async for p in response.body_iterator])
    assert ('PRIVATE_SOURCE_SENTINEL' not in result) is (source or projection)

@pytest.mark.parametrize('source,projection', [(False, False), (False, True), (True, False), (True, True)])
def test_any_security_pilot_blocks_unclassified_ui_reference(isolated_runtime, source, projection):
    import json
    from core.runtime import db_core
    from core.services.jarvis_ui_binding import _bind_refs
    db_core.set_runtime_state_value('routine_classified_source_pilot', source)
    db_core.set_runtime_state_value('tool_client_projection_pilot', projection)
    result, errors = _bind_refs(json.dumps({'type':'callout','body':'{ref:tool.nested.internal}'}), tool_results={'tool': {'nested': {'internal': 'PRIVATE_SOURCE_SENTINEL'}}}, run_id='r')
    assert ('PRIVATE_SOURCE_SENTINEL' not in result) is (source or projection)
    assert bool(errors) is (source or projection)

@pytest.mark.parametrize('source,projection', [(False, False), (False, True), (True, False), (True, True)])
def test_any_security_pilot_blocks_unclassified_widget_before_binding(isolated_runtime, monkeypatch, source, projection):
    from core.runtime import db_core
    from core.services import session_context_resolve
    from core.tools.widget_tools import _exec_vis_widget
    db_core.set_runtime_state_value('routine_classified_source_pilot', source)
    db_core.set_runtime_state_value('tool_client_projection_pilot', projection)
    monkeypatch.setattr(session_context_resolve, 'aktiv_session_id', lambda _: '')
    result = _exec_vis_widget({'html':'PRIVATE_SOURCE_SENTINEL'})
    assert ('sikkert' in result['error']) is (source or projection)
    assert 'PRIVATE_SOURCE_SENTINEL' not in str(result)

@pytest.mark.parametrize('source,projection', [(False, False), (False, True), (True, False), (True, True)])
@pytest.mark.parametrize('multi', [False, True])
def test_any_security_pilot_withholds_capability_exception(isolated_runtime, monkeypatch, source, projection, multi):
    from types import SimpleNamespace
    from core.runtime import db_core
    from core.services import grounded_capability_followup as g
    db_core.set_runtime_state_value('routine_classified_source_pilot', source)
    db_core.set_runtime_state_value('tool_client_projection_pilot', projection)
    traces = []
    def fail(**_):
        raise ValueError('PRIVATE_SOURCE_SENTINEL')
    monkeypatch.setattr(g, '_visible_runs', lambda: SimpleNamespace(execute_visible_model=fail, _update_visible_execution_trace=lambda _, data: traces.append(data)))
    run = SimpleNamespace(user_message='hello', provider='test', model='test', session_id='s')
    if multi:
        g._run_grounded_multi_capability_followup(run, capability_results=[], initial_model_text='')
    else:
        g._run_grounded_capability_followup(run, capability_id='x', invocation={}, initial_model_text='')
    assert ('PRIVATE_SOURCE_SENTINEL' not in str(traces)) is (source or projection)


def test_registered_tool_gets_authorized_model_projection(isolated_runtime, monkeypatch):
    """Klassificeret kilde + registreret værktøj: modellen får den PROJICEREDE tekst.

    Det er ikke en afvisning — det er den autoriserede dataprojektion, bygget af
    registrets projektor med en verificeret principal. Rå felter må ikke passere.
    """
    from core.runtime import db_core
    from core.services import attachment_authorization
    from core.services.visible_followup_events import ToolResult

    db_core.set_runtime_state_value('routine_classified_source_pilot', True)
    monkeypatch.setattr(attachment_authorization, 'current_verified_principal', lambda: 'owner')

    raw = {'status': 'ok', 'items': [
        {'name': 'Morgenrutine', 'status': 'active', 'unlisted_field': 'RAW_FIELD_SENTINEL'},
    ]}
    result = med_react_nudge([ToolResult(tool_call_id='call', tool_name='list_my_routines',
                                         content='RAW_FIELD_SENTINEL', source_ref=raw)])[0]

    assert 'Morgenrutine' in result.content
    assert 'RAW_FIELD_SENTINEL' not in result.content


def test_unregistered_tool_gets_no_projection_even_with_principal(isolated_runtime, monkeypatch):
    """Uregistreret værktøj har ingen projektor — og får derfor afvisningen."""
    from core.runtime import db_core
    from core.services import attachment_authorization
    from core.services.visible_followup_events import ToolResult

    db_core.set_runtime_state_value('routine_classified_source_pilot', True)
    monkeypatch.setattr(attachment_authorization, 'current_verified_principal', lambda: 'owner')

    result = med_react_nudge([ToolResult(tool_call_id='call', tool_name='some_unregistered_tool',
                                         content='RAW_FIELD_SENTINEL',
                                         source_ref={'status': 'ok', 'items': []})])[0]

    assert 'RAW_FIELD_SENTINEL' not in result.content
    assert 'kan ikke bruges' in result.content


def test_projection_without_verified_principal_is_refused(isolated_runtime, monkeypatch):
    """Uden verificeret principal er der ingen autorisation — selv for et registreret værktøj."""
    from core.runtime import db_core
    from core.services import attachment_authorization
    from core.services.visible_followup_events import ToolResult

    db_core.set_runtime_state_value('routine_classified_source_pilot', True)
    monkeypatch.setattr(attachment_authorization, 'current_verified_principal', lambda: '')

    raw = {'status': 'ok', 'items': [{'name': 'Morgenrutine', 'status': 'active'}]}
    result = med_react_nudge([ToolResult(tool_call_id='call', tool_name='list_my_routines',
                                         content='RAW_FIELD_SENTINEL', source_ref=raw)])[0]

    assert 'Morgenrutine' not in result.content
    assert 'kan ikke bruges' in result.content
