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


def test_model_channel_refuses_every_link_of_the_real_producer_chain(isolated_runtime, monkeypatch):
    """Ægte kæde: værktøj → take_source → claim_bound_source → modelkanalen.

    Intet led må give modellen rå data eller projiceret tekst. Det native
    resultat er selv et dict med præcis registrets konvolut, så en genindført
    dict-genvej til projektoren får testen til at fejle.
    """
    import secrets
    from core.identity import user_db, workspace_context
    from core.runtime import db_core, db_routines
    from core.runtime.jarvisx_auth import issue_token
    from core.services import attachment_authorization, chat_sessions, keyring_store, routine_mutation_generation
    from core.services import routine_pause_transaction as pause
    from core.services.flade_surface_provenance import stream_capability
    from core.services.routine_classified_producer import claim_bound_source, take_source
    from core.services.tool_execution_trace import bind_execution
    from core.services.visible_followup_events import ToolResult
    from core.services.visible_followup_results import to_followup_results
    from core.tools import simple_tools
    from core.tools.tool_scoping import tool_scope

    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'z' * 64)
    monkeypatch.setenv('JARVISX_AUTH_REQUIRED', '1')
    monkeypatch.setattr(keyring_store, 'get_user_key', lambda owner: b'x' * 32)
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    monkeypatch.setattr(keyring_store, 'read_existing_headless_user_key', lambda *a, **kw: b'x' * 32)
    user = user_db.create_user(email='gate-owner@example.test', name='A',
                               password=secrets.token_hex(16), role='owner')
    with db_core.connect() as conn:
        generation = int(conn.execute('SELECT id FROM users WHERE user_id=?', (user['user_id'],)).fetchone()[0])
    ctx = workspace_context.set_context(user_id=user['user_id'], workspace_name=user['workspace'], role='owner')
    credential = attachment_authorization.bind_verified_principal(
        issue_token(user_id=user['user_id'], role='owner', canonical_generation=generation)['token'])
    capability = stream_capability.set(object())
    try:
        sid = chat_sessions.create_chat_session()['id']
        db_routines.create_routine(owner_user_id=user['user_id'], access_scope='user_private', name='Synlig rutine',
            instruction=b'RAW_FIELD_SENTINEL', capability_scope='chat', trigger_kind='manual', trigger_config={},
            permission_policy={}, delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={},
            workspace_name=user['workspace'])
        routine_mutation_generation.install()
        pause.install()
        for flag in ('routine_pause_approval_pilot', 'tool_client_projection_pilot', 'routine_card_pilot',
                     'routine_classified_source_pilot'):
            db_core.set_runtime_state_value(flag, True)
        run = 'visible-' + 'a' * 32
        with tool_scope('chat'), bind_execution('call', None, run_id=run, session_id=sid, tool_name='list_my_routines'):
            native = simple_tools.execute_tool('list_my_routines', {})
            followup = to_followup_results([{'id': 'call', 'name': 'list_my_routines'}],
                [{'tool_name': 'list_my_routines', 'status': 'ok', 'result': native,
                  'result_text': 'Synlig rutine RAW_FIELD_SENTINEL'}], {},
                source_run_id=run, source_session_id=sid)
        bound = followup[0].source_ref
        # Producenten skal faktisk have leveret; ellers beviser testen intet.
        assert bound is not None and not isinstance(bound, dict)
        assert native['items'][0]['name'] == 'Synlig rutine'
        assert take_source(session_id=sid, run_id=run, call_id='call', result=native) is None

        def assert_refused(source_ref):
            content = med_react_nudge([ToolResult(tool_call_id='call', tool_name='list_my_routines',
                content=followup[0].content, source_ref=source_ref)])[0].content
            assert content.startswith('Resultatet kan ikke bruges i et synligt svar.')
            assert 'RAW_FIELD_SENTINEL' not in content and 'Synlig rutine' not in content

        assert_refused(bound)
        # Modelkanalen må ikke have forbrugt engangsbeviset.
        claimed = claim_bound_source(bound, session_id=sid, run_id=run)
        with pytest.raises(PermissionError):
            claim_bound_source(bound, session_id=sid, run_id=run)
        for source_ref in (bound, claimed, native, dict(native), None):
            assert_refused(source_ref)
    finally:
        stream_capability.reset(capability)
        attachment_authorization.reset_verified_principal(credential)
        workspace_context.reset_context(ctx)


def test_classified_source_pilot_is_off_by_default(isolated_runtime):
    from core.services import agentic_checkpoints, routine_classified_producer

    assert routine_classified_producer._enabled() is False
    assert agentic_checkpoints._classified_source_restricted() is False
