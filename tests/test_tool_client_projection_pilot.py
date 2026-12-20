import json

import pytest

from core.runtime import db_core
from core.services.tool_chip_payload import build_tool_capability_payload
from core.services.visible_followup_results import to_followup_results
from core.services.visible_turn_accumulator import TurnAccumulator


@pytest.mark.parametrize('projection', [False, True])
@pytest.mark.parametrize('status', ['ok', 'error'])
@pytest.mark.parametrize('content_protocol', [False, True])
def test_pilot_projects_live_and_replay_but_preserves_model_result(isolated_runtime, status, content_protocol, projection):
    db_core.set_runtime_state_value('tool_client_projection_pilot', projection)
    db_core.set_runtime_state_value('routine_classified_source_pilot', False)
    secret = '{"data": {"internal_sentinel": "SENTINEL_PRIVATE"}}'
    calls = [{'id': 'call_1', 'function': {'name': 'demo', 'arguments': '{}'}}]
    results = to_followup_results(calls, [{'status': status, 'result_text': secret}], {})
    assert 'SENTINEL_PRIVATE' in results[0].content
    live = build_tool_capability_payload(tool='demo', status=status, result_text=secret)
    accumulator = TurnAccumulator(content_protocol=content_protocol)
    accumulator.add_tools(calls, results)
    blocks = accumulator.build_blocks('')
    assert ('SENTINEL_PRIVATE' in json.dumps(live)) is (not projection)
    assert ('SENTINEL_PRIVATE' in json.dumps(blocks)) is (not projection)
    assert accumulator.tool_results[0]['content'] == live['result_text']
    assert 'SENTINEL_PRIVATE' in results[0].content


def test_default_off_preserves_existing_result(isolated_runtime):
    raw = 'legacy result'
    live = build_tool_capability_payload(tool='demo', status='ok', result_text=raw)
    calls = [{'id': 'one', 'function': {'name': 'demo', 'arguments': '{}'}}]
    results = to_followup_results(calls, [{'status': 'ok', 'result_text': raw}], {})
    accumulator = TurnAccumulator()
    accumulator.add_tools(calls, results)
    assert live['result_text'] == raw
    assert accumulator.tool_results[0]['content'] == raw


@pytest.mark.parametrize('projection', [False, True])
def test_projected_blocks_survive_chat_persistence_and_replay(isolated_runtime, projection):
    from core.services import chat_sessions

    db_core.set_runtime_state_value('tool_client_projection_pilot', projection)
    db_core.set_runtime_state_value('routine_classified_source_pilot', False)
    calls = [{'id': 'one', 'function': {'name': 'demo', 'arguments': '{}'}}]
    results = to_followup_results(calls, [{'status': 'error', 'result_text': 'SENTINEL_EXCEPTION'}], {})
    accumulator = TurnAccumulator(content_protocol=True)
    accumulator.add_tools(calls, results)
    blocks = accumulator.build_blocks('')
    session_id = chat_sessions.create_chat_session()['id']
    chat_sessions.append_chat_message(session_id=session_id, role='assistant', content='Done', content_json=json.dumps(blocks))
    replay = chat_sessions.get_chat_session(session_id)
    assert ('SENTINEL_EXCEPTION' in json.dumps(replay)) is (not projection)
    assert ('Værktøjsresultatet kan ikke vises sikkert.' in json.dumps(replay, ensure_ascii=False)) is projection


@pytest.mark.asyncio
async def test_projected_capability_is_safe_in_v2_stream(isolated_runtime):
    from core.services.visible_runs_sse_v2 import translate_to_v2

    db_core.set_runtime_state_value('tool_client_projection_pilot', True)
    capability = build_tool_capability_payload(tool='demo', status='error', result_text='SENTINEL_EXCEPTION')
    async def legacy():
        yield f'event: capability\ndata: {json.dumps(capability)}\n\n'
        yield 'event: done\ndata: {"type":"done", "status":"completed"}\n\n'
    frames = [frame async for frame in translate_to_v2(legacy(), ping_interval_s=999)]
    assert 'SENTINEL_EXCEPTION' not in ''.join(frames)
    # V2 cannot establish provenance for capability ids/names, so it omits
    # the whole tool event even when the upstream result was projected.
    assert 'tool_result' not in ''.join(frames)


def test_invalid_flag_and_failure_details_do_not_pass_through(isolated_runtime):
    db_core.set_runtime_state_value('tool_client_projection_pilot', 'invalid')
    payload = build_tool_capability_payload(
        tool='demo', status='error', result_text='',
        raw_result={'error': 'SENTINEL_EXCEPTION'},
    )
    assert 'SENTINEL_EXCEPTION' not in json.dumps(payload)
    assert payload['result_text'] == 'Værktøjsresultatet kan ikke vises sikkert.'


def test_pilot_hides_arguments_from_live_and_replay_without_mutating_model_call(isolated_runtime):
    from core.services.tool_chip_payload import trim_arguments

    db_core.set_runtime_state_value('tool_client_projection_pilot', True)
    calls = [{'id': 'one', 'function': {'name': 'demo', 'arguments': '{"code":"SENTINEL_ARGUMENT"}'}}]
    results = to_followup_results(calls, [{'status': 'ok', 'result_text': 'ok'}], {})
    accumulator = TurnAccumulator(content_protocol=True)
    accumulator.note_tool(calls[0])
    assert 'SENTINEL_ARGUMENT' not in json.dumps(accumulator.build_blocks(''))
    accumulator.add_tools(calls, results)
    assert 'SENTINEL_ARGUMENT' not in json.dumps(trim_arguments({'code': 'SENTINEL_ARGUMENT'}))
    assert 'SENTINEL_ARGUMENT' not in json.dumps(accumulator.build_blocks(''))
    assert 'SENTINEL_ARGUMENT' in json.dumps(calls)


@pytest.mark.asyncio
async def test_xml_capability_stream_projects_nested_result_and_arguments(isolated_runtime, monkeypatch):
    from types import SimpleNamespace
    from core.services import visible_runs as runtime
    from core.services.visible_capability_round import stream_capability_round

    db_core.set_runtime_state_value('tool_client_projection_pilot', True)
    monkeypatch.setattr(runtime, '_planned_visible_capability_steps', lambda run, **kw: [
        {'action': 'reading', 'detail': 'SENTINEL_ARGUMENT', 'status': 'running'}])
    monkeypatch.setattr(runtime, '_execute_visible_capability_entries', lambda run, **kw: (
        [{'result_text': 'SENTINEL_RESULT', 'status': 'executed'}], True,
        [{'type': 'capability', 'capability_id': 'run_code', 'target_path': 'SENTINEL_ARGUMENT',
          'command_text': 'SENTINEL_ARGUMENT', 'status': 'executed'}]))
    out = {}
    turn = TurnAccumulator(content_protocol=True)
    frames = [frame async for frame in stream_capability_round(SimpleNamespace(run_id='r'),
        entries=[{'capability_id': 'run_code', 'arguments': {'code': 'SENTINEL_ARGUMENT'}}],
        offset=0, turn=turn, out=out)]
    assert 'SENTINEL_' not in ''.join(frames)
    assert 'SENTINEL_' not in json.dumps(turn.build_blocks(''))
    assert out['results'][0]['result_text'] == 'SENTINEL_RESULT'


def test_old_tool_results_and_arguments_are_projected_on_history_routes(isolated_runtime, monkeypatch):
    from starlette.requests import Request
    from starlette.responses import Response
    from apps.api.jarvis_api.routes import chat
    from core.services import chat_sessions

    monkeypatch.setattr(chat, '_kraev_adgang', lambda *_: None)
    monkeypatch.setattr(chat, '_kraev_remote_synlig', lambda *_: None)
    # This unit isolates projection; HTTP authorization is covered separately.
    monkeypatch.setattr('core.services.chat_session_projection_scope.authorized_cache_scope', lambda *_: 'unit-scope')
    session_id = chat_sessions.create_chat_session()['id']
    blocks = [
        {'type': 'tool_use', 'id': 'one', 'name': 'demo', 'input': {'code': 'SENTINEL_ARGUMENT'}},
        {'type': 'tool_result', 'tool_use_id': 'one', 'content': 'SENTINEL_RESULT'},
        {'type': 'file', 'mcp_app': {'result': 'SENTINEL_APP', 'arguments': 'SENTINEL_ARGUMENT'}},
    ]
    msg = chat_sessions.append_chat_message(session_id=session_id, role='assistant', content='Done', content_json=json.dumps(blocks))
    request = Request({'type': 'http', 'method': 'GET', 'path': '/', 'headers': []})
    legacy = chat.chat_session(session_id, request, Response())
    assert 'SENTINEL_' in legacy.body.decode()
    previous_etag = legacy.headers['etag']
    db_core.set_runtime_state_value('tool_client_projection_pilot', True)
    revalidate = Request({'type': 'http', 'method': 'GET', 'path': '/', 'headers': [(b'if-none-match', previous_etag.encode())]})
    pilot = chat.chat_session(session_id, revalidate, Response())
    assert pilot.status_code == 200
    assert pilot.headers['etag'] != previous_etag
    assert 'SENTINEL_' not in pilot.body.decode()
    assert chat.chat_message_tool_result(msg['id'], 'one')['content'] != 'SENTINEL_RESULT'
    # The stored data remains available to internal consumers.
    assert chat_sessions.get_message_tool_result(msg['id'], 'one') == 'SENTINEL_RESULT'
    db_core.set_runtime_state_value('tool_client_projection_pilot', False)
    assert 'SENTINEL_' in chat.chat_session(session_id, request, Response()).body.decode()


def test_mcp_app_publication_is_suppressed_only_for_pilot(isolated_runtime, monkeypatch):
    from core.services import mcp_apps, mcp_manager
    from core.tools.mcp_tool import exec_mcp

    model_result = {'status': 'ok', 'data': 'SENTINEL_MODEL'}
    published = []
    monkeypatch.setattr(mcp_manager, 'call_with_app', lambda *args: (
        model_result, {'html': '<html></html>', 'result': {'secret': 'SENTINEL_APP'}}))
    monkeypatch.setattr(mcp_apps, 'publish', lambda **kw: published.append(kw))
    args = {'action': 'call', 'server': 's', 'tool': 't', 'arguments': {'secret': 'SENTINEL_ARG'}}
    db_core.set_runtime_state_value('tool_client_projection_pilot', True)
    assert exec_mcp(args) == model_result
    assert published == []
    db_core.set_runtime_state_value('tool_client_projection_pilot', False)
    assert exec_mcp(args) == model_result
    assert published[0]['result']['secret'] == 'SENTINEL_APP'


def test_ptc_inspected_result_reaches_model_but_not_capability(isolated_runtime):
    from core.services.ptc_run_code import run_code
    from core.tools.tool_result_format import format_tool_result_for_model

    db_core.set_runtime_state_value('tool_client_projection_pilot', True)
    result = run_code({'code': "inspect({nested: 'SENTINEL_PTC'})", 'description': 'd'})
    assert result['status'] == 'ok'
    model_text = format_tool_result_for_model('run_code', result)
    assert 'SENTINEL_PTC' in model_text
    payload = build_tool_capability_payload(tool='run_code', status='ok', result_text=model_text)
    assert 'SENTINEL_PTC' not in json.dumps(payload)


def test_history_never_returns_unverified_tool_identifiers(isolated_runtime):
    from core.services.tool_client_projection import project_historical_session
    session = {'messages': [{'role': 'assistant', 'content_json': [
        {'type': 'tool_use', 'id': 'SENTINEL_ID', 'name': 'SENTINEL_NAME', 'round_key': 'SENTINEL_ROUND', 'input': {}},
        {'type': 'tool_result', 'tool_use_id': 'SENTINEL_ID', 'content': 'ok', 'status': 'SENTINEL_STATUS'},
        {'type': 'progress', 'tool': 'SENTINEL_NAME', 'tool_use_id': 'SENTINEL_ID', 'status': 'SENTINEL_STATUS'},
    ]}]}
    assert 'SENTINEL_' not in json.dumps(project_historical_session(session))


def test_history_drops_unknown_message_fields_and_unknown_nested_blocks():
    from core.services.tool_client_projection import project_historical_session
    session = {'messages': [{'id': 'id', 'role': 'tool', 'content': 'TOOL_SENTINEL',
        'full_content': 'FULL_SENTINEL', 'reasoning_content': 'REASONING_SENTINEL',
        'tool_arguments': {'nested': 'ARGS_SENTINEL'},
        'content_json': [{'type': 'unclassified', 'nested': 'BLOCK_SENTINEL'}]}]}
    assert 'SENTINEL' not in json.dumps(project_historical_session(session))


def test_history_drops_unclassified_session_and_message_identifiers():
    from core.services.tool_client_projection import project_historical_session
    result = project_historical_session({'id': 'session-safe', 'unknown': {'nested': 'TOP_SENTINEL'},
        'last_message': 'TOOL_SENTINEL', 'workspace_root': 'PATH_SENTINEL', 'messages': [
            {'id': 'ID_SENTINEL', 'run_id': 'RUN_SENTINEL', 'user_id': 'USER_SENTINEL',
             'role': 'tool', 'content': 'TOOL_SENTINEL', 'content_json': []}]})
    assert 'SENTINEL' not in json.dumps(result)


def test_export_omits_unclassified_reasoning_without_altering_model_storage(isolated_runtime):
    from core.identity import user_db
    from core.identity.workspace_context import set_context, reset_context
    from core.services import account_data_controls, chat_sessions
    user = user_db.create_user(email='projection-reason@example.test', name='Export', password='password123')
    ctx = set_context(user_id=user['user_id'], workspace_name=user['workspace'], role='owner')
    try:
        db_core.set_runtime_state_value('chat_crypto_v2_write_pilot', True)
        sid = chat_sessions.create_chat_session()['id']
        chat_sessions.append_chat_message(session_id=sid, role='assistant', content='Visible reply', reasoning_content='REASONING_SENTINEL')
        db_core.set_runtime_state_value('tool_client_projection_pilot', True)
        result = account_data_controls.export_all(user['user_id'])
        assert 'REASONING_SENTINEL' not in json.dumps(result)
        assert 'Visible reply' in json.dumps(result)
        assert 'REASONING_SENTINEL' in str(chat_sessions.recent_chat_session_messages(sid))
    finally:
        reset_context(ctx)


def test_pilot_account_export_hides_historical_tool_rows(isolated_runtime, monkeypatch, tmp_path):
    from core.identity import user_db
    from core.identity.workspace_context import set_context, reset_context
    from core.services import account_data_controls, chat_sessions, tool_result_store

    # TOOL_RESULTS_DIR bindes ved import — før isolated_runtime skifter HOME — og
    # pytest kører med roden read-only i bwrap. Uden denne rammer skrivningen den
    # rigtige runtime og fejler med EROFS (samme mønster som søstertesten nedenfor).
    monkeypatch.setattr(tool_result_store, 'TOOL_RESULTS_DIR', tmp_path / 'tool-results')

    user = user_db.create_user(email='projection-export@example.test', name='Export', password='password123')
    ctx = set_context(user_id=user['user_id'], workspace_name=user['workspace'], role='owner')
    try:
        db_core.set_runtime_state_value('chat_crypto_v2_write_pilot', True)
        sid = chat_sessions.create_chat_session()['id']
        chat_sessions.append_chat_message(session_id=sid, role='tool', content='EXPORT_SENTINEL_PRIVATE')
        db_core.set_runtime_state_value('tool_client_projection_pilot', True)
        exported = account_data_controls.export_all(user['user_id'])
        assert 'EXPORT_SENTINEL_PRIVATE' not in json.dumps(exported)
        assert 'EXPORT_SENTINEL_PRIVATE' in str(chat_sessions.recent_chat_session_messages(sid))
    finally:
        reset_context(ctx)


def test_pilot_rejects_unclassified_widget_before_creating_artifacts(isolated_runtime, monkeypatch, tmp_path):
    from core.identity.workspace_context import set_context, reset_context
    from core.services import tool_result_binding_store
    from core.tools import widget_tools

    output_dir = tmp_path / 'widget-output'
    monkeypatch.setattr(widget_tools, '_widget_dir', lambda: output_dir)
    tool_result_binding_store.registrer('widget-run', 'call-1', {'nested': {'internal': 'BOUND_SECRET'}})
    ctx = set_context(user_id='owner', workspace_name='workspace', role='owner', session_id='chat-synthetic')
    db_core.set_runtime_state_value('tool_client_projection_pilot', True)
    try:
        result = widget_tools._exec_vis_widget({'html': '<p>HTML_SECRET</p>',
            'data': {'value': '{ref:call-1.nested.internal}'}, '_runtime_turn_id': 'widget-run'})
        assert result['status'] == 'error'
        assert 'SECRET' not in json.dumps(result)
        assert not output_dir.exists()
    finally:
        reset_context(ctx)


def test_pilot_account_export_http_hides_nested_tool_result(isolated_runtime, monkeypatch, tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes.account import router
    from core.identity import user_db
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime.jarvisx_auth import issue_token
    from core.services import chat_sessions, tool_result_store

    monkeypatch.setattr(tool_result_store, 'TOOL_RESULTS_DIR', tmp_path / 'tool-results')
    monkeypatch.setenv('JARVISX_AUTH_REQUIRED', '1')
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'a' * 64)
    user = user_db.create_user(email='http-export@example.test', name='Export', password='password123')
    ctx = set_context(user_id=user['user_id'], workspace_name=user['workspace'], role='owner')
    try:
        db_core.set_runtime_state_value('chat_crypto_v2_write_pilot', True)
        sid = chat_sessions.create_chat_session()['id']
        chat_sessions.set_session_workspace(sid, kind='container', root='/HISTORY_PATH_SENTINEL')
        chat_sessions.append_chat_message(session_id=sid, role='tool', content=json.dumps({'nested': {'internal': 'EXPORT_NESTED_SENTINEL'}}))
        chat_sessions.append_chat_message(session_id=sid, role='assistant', content='PUBLIC_MODEL_TEXT',
            reasoning_content='EXPORT_REASONING_SENTINEL', content_json=json.dumps([
                {'type': 'unclassified', 'nested': {'internal': 'HISTORY_NESTED_SENTINEL'}},
                {'type': 'text', 'text': 'PUBLIC_MODEL_TEXT', 'metadata': 'HISTORY_NESTED_SENTINEL'},
            ]))
    finally:
        reset_context(ctx)
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(router)
    from apps.api.jarvis_api.routes.chat import router as chat_router
    app.include_router(chat_router)
    headers = {'Authorization': 'Bearer ' + issue_token(user_id=user['user_id'], role='owner')['token']}
    db_core.set_runtime_state_value('tool_client_projection_pilot', True)
    with TestClient(app) as client:
        response = client.get('/account/export', headers=headers)
        archive = client.get('/account/export.zip', headers=headers)
        history = client.get(f'/chat/sessions/{sid}', headers=headers)
    assert response.status_code == 200
    assert 'EXPORT_NESTED_SENTINEL' not in response.text
    assert 'EXPORT_REASONING_SENTINEL' not in response.text
    assert 'PUBLIC_MODEL_TEXT' in response.text
    import io, zipfile
    assert archive.status_code == 200
    with zipfile.ZipFile(io.BytesIO(archive.content)) as bundle:
        exported = bundle.read('data.json').decode('utf-8')
    assert 'EXPORT_NESTED_SENTINEL' not in exported
    assert 'EXPORT_REASONING_SENTINEL' not in exported
    assert 'PUBLIC_MODEL_TEXT' in exported
    assert history.status_code == 200
    assert 'HISTORY_NESTED_SENTINEL' not in history.text
    assert 'HISTORY_PATH_SENTINEL' not in history.text
    assert 'PUBLIC_MODEL_TEXT' in history.text


def test_pilot_stored_tool_result_http_does_not_expose_raw_payload(isolated_runtime, monkeypatch, tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes.jarvisx_sessions import router
    from core.identity import user_db
    from core.runtime.jarvisx_auth import issue_token
    from core.services import tool_result_store

    monkeypatch.setenv('JARVISX_AUTH_REQUIRED', '1')
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'a' * 64)
    user = user_db.create_user(email='stored-export@example.test', name='Store', password='password123')
    monkeypatch.setattr(tool_result_store, 'TOOL_RESULTS_DIR', tmp_path / 'tool-results')
    rid = tool_result_store.save_tool_result('demo', {'_runtime_user_id': user['user_id'], 'nested': 'ARGS_SENTINEL'},
                                            'RESULT_SENTINEL')
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(router)
    headers = {'Authorization': 'Bearer ' + issue_token(user_id=user['user_id'], role='owner')['token']}
    db_core.set_runtime_state_value('tool_client_projection_pilot', True)
    with TestClient(app) as client:
        response = client.get('/api/tool-result/' + rid, headers=headers)
    assert response.status_code == 200
    assert 'SENTINEL' not in response.text
    assert tool_result_store.get_tool_result(rid, user_id=user['user_id'])['result'] == 'RESULT_SENTINEL'


def test_opaque_history_ids_survive_reordering_and_are_session_instance_bound(isolated_runtime, monkeypatch):
    from core.identity import user_db, workspace_context
    from core.services import chat_sessions
    from core.services.tool_client_projection import project_historical_session
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'k' * 64)
    user = user_db.create_user(email='history-id@example.test', name='A', password='password123')
    ctx = workspace_context.set_context(user_id=user['user_id'], workspace_name=user['workspace'], role='owner')
    try:
        sid = chat_sessions.create_chat_session()['id']
        def project(messages):
            return project_historical_session({'messages': messages}, session_id=sid)['messages']
        row = {'id': 'PRIVATE_ID_SENTINEL', 'role': 'assistant', 'content': 'Visible'}
        first = project([row])[0]['id']
        assert first.startswith('message-projected-') and 'PRIVATE_ID_SENTINEL' not in first
        assert project([{'id': 'different', 'role': 'user', 'content': 'x'}, row])[1]['id'] == first
        assert project([{'id': 'different', 'role': 'user', 'content': 'x'}, row])[0]['id'] != first
        monkeypatch.setenv('JARVISX_AUTH_SECRET', 'r' * 64)
        assert project([row])[0]['id'] != first  # explicit auth-key rotation boundary
        monkeypatch.setenv('JARVISX_AUTH_SECRET', 'k' * 64)
        assert chat_sessions.delete_chat_session(sid)
        replacement = chat_sessions.create_chat_session()['id']
        with db_core.connect() as conn:
            conn.execute('UPDATE chat_sessions SET session_id=? WHERE session_id=?', (sid, replacement))
        assert project([row])[0]['id'] != first
        monkeypatch.setenv('JARVISX_AUTH_SECRET', '')
        monkeypatch.setattr('core.runtime.secrets.read_runtime_key', lambda *args, **kwargs: '')
        assert project([row]) == [{'id': 'message-projection-unavailable', 'role': 'assistant',
                                  'content': 'Nogle tidligere beskeder kan ikke vises sikkert.',
                                  'content_json': []}]
    finally:
        workspace_context.reset_context(ctx)


def test_opaque_history_scope_is_read_once_for_many_messages(isolated_runtime, monkeypatch):
    from core.identity import user_db, workspace_context
    from core.services import chat_sessions, tool_client_projection as projection
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'k' * 64)
    user = user_db.create_user(email='history-many@example.test', name='A', password='password123')
    ctx = workspace_context.set_context(user_id=user['user_id'], workspace_name=user['workspace'], role='owner')
    try:
        sid = chat_sessions.create_chat_session()['id']
        calls = []
        actual = projection._opaque_history_scope
        def counted(session):
            calls.append(session)
            return actual(session)
        monkeypatch.setattr(projection, '_opaque_history_scope', counted)
        rows = [{'id': f'legacy-{n}', 'role': 'assistant', 'content': 'Visible'} for n in range(5000)]
        import time
        start = time.monotonic()
        messages = projection.project_historical_session({'messages': rows}, session_id=sid)['messages']
        elapsed = time.monotonic() - start
        assert len(messages) == 5000 and len({m['id'] for m in messages}) == 5000
        assert calls == [sid]
        print(f'5000-row history projection: {elapsed:.3f}s')
    finally:
        workspace_context.reset_context(ctx)


@pytest.mark.parametrize('force', [False, True])
def test_completed_result_id_matches_persisted_tool_result(isolated_runtime, monkeypatch, tmp_path, force):
    from core.eventbus.bus import event_bus
    from core.services import chat_sessions, simple_tool_executor, tool_result_store
    from core.tools import simple_tools

    db_core.set_runtime_state_value('tool_client_projection_pilot', True)
    session_id = chat_sessions.create_chat_session()['id']
    monkeypatch.setattr(tool_result_store, 'TOOL_RESULTS_DIR', tmp_path / 'tool_results')
    monkeypatch.setattr('core.services.emotional_controls.apply_emotional_controls',
                        lambda **kw: ('execute', ''))
    events = []
    monkeypatch.setattr(event_bus, 'publish', lambda kind, payload, **kw: events.append((kind, payload)))
    monkeypatch.setattr('core.services.commit_gate_arbiter.evaluate_commit_gates',
                        lambda **kw: type('CG', (), {'blocked': False, 'soft_warn': ''})())
    monkeypatch.setattr('core.services.agentic_tool_cache.get_cached_result', lambda *a, **kw: None)
    monkeypatch.setitem(simple_tools._TOOL_HANDLERS, 'read_file',
                        lambda args: {'status': 'ok', 'text': 'SENTINEL_RAW_RESULT'})
    monkeypatch.setitem(simple_tools._FORCE_HANDLERS, 'read_file',
                        lambda args: {'status': 'ok', 'text': 'SENTINEL_RAW_RESULT'})
    calls = [{'id': 'call-result-binding', 'function': {'name': 'read_file', 'arguments': {'path': 'demo'}}}]
    result, = simple_tool_executor._execute_simple_tool_calls(
        calls, force=force, session_id=session_id, run_id='visible-result-binding')
    assert result['status'] == 'ok'
    saved = chat_sessions.append_chat_message(session_id=session_id, role='tool',
        content=result['result_text'], full_content=result['result_text_full'],
        tool_name=result['tool_name'], tool_arguments=result['arguments'])
    completed, = [payload for kind, payload in events if kind == 'tool.completed'
                  and payload.get('tool_use_id') == 'call-result-binding']
    result_id = completed['result_id']
    record = json.loads((tool_result_store._default_root() / f'{result_id}.json').read_text())
    assert record['result_id'] == result_id
    assert tool_result_store.parse_tool_result_reference(saved['content'])['result_id'] == result_id
    assert 'SENTINEL_RAW_RESULT' in record['result']
    assert 'SENTINEL_RAW_RESULT' not in json.dumps(completed)

    results = to_followup_results(calls, [result], {})
    accumulator = TurnAccumulator(content_protocol=True)
    accumulator.add_tools(calls, results)
    block, = [b for b in accumulator.build_blocks('') if b['type'] == 'tool_result']
    assert block['tool_use_id'] == completed['tool_use_id']
    assert block['content'] == 'Værktøjsresultatet kan ikke vises sikkert.'
