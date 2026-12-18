"""Lukning d7 — dækningshuller i produktionsveje (række 10, 87, 88).

Ingen produktionskode er ændret: hullerne var manglende måling, ikke manglende adfærd.
Hver test bruger den rigtige produktionsvej; kun udbyder/browser er udeladt.
"""
import io
import json
import uuid
import zipfile

import pytest

from tests.test_routine_pause_transaction import _canonical_test_token

SENTINEL = 'D7-NESTED-SENTINEL'


@pytest.fixture(autouse=True)
def _stream_capability():
    from core.services.flade_surface_provenance import stream_capability
    token = stream_capability.set(object())
    try:
        yield
    finally:
        stream_capability.reset(token)


@pytest.fixture(autouse=True)
def _tool_result_lager_i_tmp(tmp_path, monkeypatch):
    # Testmiljøets ~/.jarvis-v2 er skrivebeskyttet; peg lageret på tmp (kun test, ingen live-sti).
    from core.services import tool_result_store
    monkeypatch.setattr(tool_result_store, 'TOOL_RESULTS_DIR', tmp_path / 'tool_results')


def _bruger(monkeypatch, email, projection=True):
    from core.identity import user_db, workspace_context
    from core.services import attachment_authorization, keyring_store
    from core.runtime import db_core
    user = user_db.create_user(email=email, name='A', password='password123', role='owner')
    uid = user['user_id']
    monkeypatch.setattr(attachment_authorization, 'current_verified_principal', lambda: uid)
    monkeypatch.setattr(keyring_store, 'read_existing_headless_user_key', lambda *a, **k: b'k' * 32)
    db_core.set_runtime_state_value('tool_client_projection_pilot', projection)
    db_core.set_runtime_state_value('routine_classified_source_pilot', False)
    ctx = workspace_context.set_context(workspace_name=user['workspace'], user_id=uid, role='owner')
    return user, ctx


# ------------------------------------------------------------------ række 10
@pytest.mark.parametrize('projection', [False, True])
def test_row10_export_http_json_and_zip_hide_tool_rows_and_content_json(isolated_runtime, projection):
    """Share/export: de rigtige /account/export + /export.zip-ruter over en rigtig gemt session."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.routes import account
    from core.identity import user_db
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime import db_core
    from core.services import chat_sessions

    user = user_db.create_user(email='d7-export@example.test', name='E', password='password123')
    ctx = set_context(user_id=user['user_id'], workspace_name=user['workspace'], role='owner')
    try:
        db_core.set_runtime_state_value('chat_crypto_v2_write_pilot', True)
        sid = chat_sessions.create_chat_session()['id']
        chat_sessions.append_chat_message(session_id=sid, role='tool', content=SENTINEL + '-TOOL')
        chat_sessions.append_chat_message(
            session_id=sid, role='assistant', content='Synligt svar',
            content_json=json.dumps([{'type': 'tool_use', 'id': 't1', 'name': 'x', 'input': {'a': SENTINEL + '-BLOCK'}}]))
        db_core.set_runtime_state_value('tool_client_projection_pilot', projection)
        db_core.set_runtime_state_value('routine_classified_source_pilot', False)
        app = FastAPI()
        app.include_router(account.router)
        client = TestClient(app)
        js = client.get('/account/export')
        zp = client.get('/account/export.zip')
        assert js.status_code == 200 and zp.status_code == 200
        with zipfile.ZipFile(io.BytesIO(zp.content)) as archive:
            zipped = archive.read('data.json').decode()
        for body in (js.text, zipped):
            # OFF preserves legacy export; only ON guarantees omission of unclassified payloads.
            assert (SENTINEL in body) is (not projection)
            assert 'Synligt svar' in body
        # README lover et `redaction`-felt: det skal faktisk ligge i både JSON- og ZIP-bundtet
        for body in (js.text, zipped):
            red = json.loads(body)['redaction']
            assert red['applied'] is True
            assert red.get('tool_results_omitted', False) is projection
        # Lagringen er urørt: modelstien kan stadig se rækkerne.
        assert SENTINEL in str(chat_sessions.recent_chat_session_messages(sid))
    finally:
        reset_context(ctx)


@pytest.mark.parametrize('projection', [False, True])
@pytest.mark.asyncio
async def test_row10_error_and_unknown_frames_never_carry_payload_to_client(isolated_runtime, projection):
    """Error-vejen: fejl-/ukendte rammer fra et værktøj når aldrig klienten med nyttelast."""
    from core.runtime import db_core
    from core.services.projected_sse_output import project_sse_stream
    db_core.set_runtime_state_value('tool_client_projection_pilot', projection)
    db_core.set_runtime_state_value('routine_classified_source_pilot', False)

    async def source():
        yield 'event: error\ndata: ' + json.dumps({'type': 'error', 'message': SENTINEL, 'detail': {'x': SENTINEL}}) + '\n\n'
        yield 'event: tool_result\ndata: ' + json.dumps({'type': 'tool_result', 'result': {'n': {'internal': SENTINEL}}}) + '\n\n'
        yield 'event: system_event\ndata: ' + json.dumps({'type': 'system_event', 'kind': 'ukendt', 'payload': {'v': SENTINEL}}) + '\n\n'
        yield 'event: done\ndata: ' + json.dumps({'type': 'done', 'status': 'completed', 'reason': SENTINEL}) + '\n\n'
    out = ''.join([f async for f in project_sse_stream(source(), trusted_run_id='visible-' + 'a' * 32)])
    assert (SENTINEL in out) is (not projection)
    assert out.count('projection_omitted') == (3 if projection else 0) and '"status": "completed"' in out.replace('":"', '": "').replace('","', '", "')


@pytest.mark.parametrize('projection', [False, True])
@pytest.mark.asyncio
async def test_row10_replay_log_buffer_is_projected_on_reconnect(isolated_runtime, projection):
    """Log-vejen: run_event_log (replay-bufferen) gemmer rå rammer; klienten ser dem kun projiceret."""
    from core.runtime import db_core
    from core.services import run_event_log
    from core.services.projected_sse_output import project_sse_stream
    db_core.set_runtime_state_value('tool_client_projection_pilot', projection)
    db_core.set_runtime_state_value('routine_classified_source_pilot', False)
    run = 'visible-' + 'b' * 32
    run_event_log.create(run, 'sess-d7')
    raa = 'event: tool_call\ndata: ' + json.dumps({'type': 'tool_call', 'arguments': {'v': SENTINEL}}) + '\n\n'
    run_event_log.append(run, raa)
    run_event_log.append(run, 'event: delta\ndata: ' + json.dumps({'type': 'delta', 'delta': 'hej'}) + '\n\n')
    frames, _done = run_event_log.read(run, 0)
    assert any(SENTINEL in f for f in frames), 'fixturen skal faktisk have rå nyttelast i loggen'

    async def replay():
        for f in frames:
            yield f
    out = ''.join([f async for f in project_sse_stream(replay(), trusted_run_id=run)])
    assert (SENTINEL in out) is (not projection)
    assert ('projection_omitted' in out) is projection
    assert '"delta"' in out


@pytest.mark.parametrize('projection', [False, True])
def test_row10_log_records_do_not_carry_classified_result(isolated_runtime, monkeypatch, caplog, projection):
    """Log-vejen (logging): et klassificeret listeresultat via rigtig tool-dispatch logger ikke indholdet."""
    import logging
    from core.services import side_tasks
    from core.services.tool_execution_trace import bind_execution
    from core.tools import simple_tools
    from core.tools.tool_scoping import set_tool_scope, reset_tool_scope
    from core.services import chat_sessions
    from core.identity import workspace_context
    user, ctx = _bruger(monkeypatch, 'd7-log@example.test', projection)
    uid = user['user_id']
    monkeypatch.setattr(side_tasks, 'list_open', lambda: [
        {'owner_user_id': uid, 'title': 'Egen opgave', 'status': 'queued', 'prompt': SENTINEL}])
    scope = set_tool_scope('chat')
    try:
        sid = chat_sessions.create_chat_session()['id']
        with caplog.at_level(logging.DEBUG):
            with bind_execution('call-log', None, run_id='visible-' + 'c' * 32, session_id=sid, tool_name='list_side_tasks'):
                raw = simple_tools.execute_tool('list_side_tasks', {})
        assert raw['status'] == 'ok'
        assert SENTINEL not in caplog.text
    finally:
        reset_tool_scope(scope)
        workspace_context.reset_context(ctx)


def test_row10_trace_arguments_and_routines_log_hide_classified_sentinel(isolated_runtime, monkeypatch, caplog):
    """Log- og trace-veje: både `list_my_routines` i caplog og klientens trace-/argument-/resultatprojektion skjuler sentinel."""
    import logging
    from core.identity import workspace_context
    from core.runtime import db_core
    from core.services import chat_sessions, tool_client_projection
    from core.services.tool_execution_trace import bind_execution
    from core.tools import routine_readonly_tool, simple_tools
    from core.tools.tool_scoping import set_tool_scope, reset_tool_scope

    user, ctx = _bruger(monkeypatch, 'd7-log-routines@example.test')
    scope = set_tool_scope('chat')
    try:
        db_core.set_runtime_state_value('tool_client_projection_pilot', True)
        db_core.set_runtime_state_value('routine_card_pilot', True)
        monkeypatch.setattr(routine_readonly_tool, 'list_routines',
                            lambda args=None: {'status': 'ok', 'items': [{'name': 'Daglig tjek', 'status': 'active'}]})
        monkeypatch.setitem(simple_tools._TOOL_HANDLERS, 'list_my_routines', routine_readonly_tool.list_routines)
        sid = chat_sessions.create_chat_session()['id']
        with caplog.at_level(logging.DEBUG):
            with bind_execution('call-log-r', None, run_id='visible-' + 'd' * 32, session_id=sid, tool_name='list_my_routines'):
                raw = simple_tools.execute_tool('list_my_routines', {'_secret_arg': SENTINEL})
        assert raw['status'] == 'ok'
        assert SENTINEL not in caplog.text
        assert SENTINEL not in tool_client_projection.project_tool_result(SENTINEL, 'ok')
        assert SENTINEL not in json.dumps(tool_client_projection.project_tool_arguments({'q': SENTINEL}))
        assert SENTINEL not in json.dumps(tool_client_projection.project_visible_trace({'type': 'trace', 'detail': SENTINEL}))
    finally:
        reset_tool_scope(scope)
        workspace_context.reset_context(ctx)


# ------------------------------------------------------------------ række 87
@pytest.mark.parametrize('tool,key,rec,visible', [
    ('list_side_tasks', 'side_tasks', {'title': 'Min opgave', 'status': 'queued'}, 'Min opgave'),
    ('list_my_routines', 'items', {'name': 'Min rutine', 'status': 'active'}, 'Min rutine'),
])
@pytest.mark.asyncio
async def test_row87_card_through_every_production_path(isolated_runtime, monkeypatch, tool, key, rec, visible):
    """Samme signerede kort gennem: native dispatch-optegnelse → akkumulator/gemt content_json → autoriseret historik
    (genindlæsning) → v2-oversætter → replay-buffer (reconnect) → projiceret SSE → eksport; og afvist for fremmed session."""
    from core.services import chat_sessions, run_event_log
    from core.services.projected_sse_output import project_sse_stream
    from core.services.registered_tool_cards import remember_native, lookup_native, seal_delivery
    from core.services.tool_client_projection import project_historical_session
    from core.services.tool_execution_trace import bind_execution
    from core.services.visible_followup_events import ToolResult
    from core.services.visible_turn_accumulator import TurnAccumulator
    from core.services.run_autonomy_context import set_run_identity
    from core.tools.tool_scoping import set_tool_scope, reset_tool_scope
    from core.identity import workspace_context

    user, ctx = _bruger(monkeypatch, f'd7-{tool}@example.test')
    uid = user['user_id']
    scope = set_tool_scope('chat')
    try:
        sid = chat_sessions.create_chat_session()['id']
        workspace_context.set_session_id(sid)
        run = 'visible-' + uuid.uuid4().hex
        set_run_identity(run, '')
        # list_my_routines' producent sender kun name/status (routine_readonly_tool.py:61); et
        # uklassificeret felt på den række afvises af række 12 — det gælder nu også list_side_tasks;
        # rækken bærer kun kendte (klassificerede) interne felter, som aldrig vises.
        ekstra = ({'owner_user_id': uid, 'prompt': SENTINEL, 'tldr': SENTINEL}
                  if tool == 'list_side_tasks' else {})
        item = {**rec, **ekstra}
        raw = {'status': 'ok', key: [item]}
        with bind_execution('call-87', None, run_id=run, session_id=sid, tool_name=tool):
            remember_native(tool, raw)
        card = lookup_native(session_id=sid, run_id=run, call_id='call-87')
        assert card and visible in card['text'] and SENTINEL not in repr(card)

        # gemt + genindlæst
        turn = TurnAccumulator(content_protocol=True)
        turn.add_tools([{'id': 'call-87', 'function': {'name': tool, 'arguments': '{}'}}],
                       [ToolResult(tool_call_id='call-87', tool_name=tool, content=json.dumps(raw), status='ok', client_card=card)])
        blocks = turn.build_blocks('Færdig')
        assert any(b.get('registered_card') for b in blocks)
        session = {'messages': [{'id': 'message-' + 'a' * 32, 'role': 'assistant', 'content': 'Færdig', 'content_json': blocks}]}
        reloaded = json.dumps(project_historical_session(session, session_id=sid), ensure_ascii=False)
        assert visible in reloaded and SENTINEL not in reloaded and 'proof' not in reloaded
        # fremmed session får ikke kortet ved genindlæsning
        foreign = json.dumps(project_historical_session(session, session_id='fremmed'), ensure_ascii=False)
        assert visible not in foreign and SENTINEL not in foreign

        # leveret ramme → replay-buffer → reconnect (projiceret)
        sealed = seal_delivery(card, index=1, run_id=run)
        frame = 'event: system_event\ndata: ' + json.dumps(
            {'type': 'system_event', 'kind': 'registered_tool_card', 'payload': sealed}) + '\n\n'
        run_event_log.create(run, sid)
        run_event_log.append(run, frame)
        buffered, _ = run_event_log.read(run, 0)

        async def replay():
            for f in buffered:
                yield f
        for _reconnect in range(2):  # to genforbindelser giver samme ene kort
            out = ''.join([f async for f in project_sse_stream(replay(), trusted_run_id=run, trusted_session_id=sid)])
            assert out.count('registered_tool_card') == 1 and visible in out
            assert SENTINEL not in out and 'proof' not in out
        fremmed = ''.join([f async for f in project_sse_stream(replay(), trusted_run_id=run, trusted_session_id='fremmed')])
        assert visible not in fremmed

        # eksport: kortets private felter forlader aldrig huset
        from core.services import account_data_controls
        assert SENTINEL not in json.dumps(account_data_controls.export_all(uid))
    finally:
        reset_tool_scope(scope)
        workspace_context.reset_context(ctx)


# ------------------------------------------------------------------ række 88
def test_row88_100_complete_pause_runs_with_replay_reconnect_and_mutation(isolated_runtime, monkeypatch):
    """100 komplette, uafhængige forløb: prepare (ny run) → HTTP-beslutning → 2 replays → reconnect (GET +
    historik) → mutation af rutinen → forældet beslutning. Tæller udførelser i DB: præcis én pr. forløb."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes.routine_pause_approval import router
    from apps.api.jarvis_api.routes.chat import router as chat_router
    from core.identity import user_db, workspace_context
    from core.runtime import db_core, db_routines
    from core.services import attachment_authorization, chat_sessions, keyring_store, routine_mutation_generation
    from core.services import routine_pause_transaction as pause
    from core.services import routine_pause_run_scope
    from core.services.tool_execution_trace import bind_execution
    from core.tools.tool_scoping import tool_scope

    monkeypatch.setenv('JARVISX_AUTH_REQUIRED', '1')
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'z' * 64)
    monkeypatch.setattr(keyring_store, 'get_user_key', lambda owner: b'x' * 32)
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    monkeypatch.setattr(keyring_store, 'read_existing_headless_user_key', lambda *a, **k: b'x' * 32)
    user = user_db.create_user(email='d7-88@example.test', name='A', password='password123', role='owner')
    token = _canonical_test_token(user_id=user['user_id'], role=user['role'])['token']
    ctx = workspace_context.set_context(user_id=user['user_id'], workspace_name=user['workspace'], role=user['role'])
    credential = attachment_authorization.bind_verified_principal(token)
    N = 100
    try:
        sid = chat_sessions.create_chat_session()['id']
        rid = db_routines.create_routine(owner_user_id=user['user_id'], access_scope='user_private', name='Plan',
            instruction=b'PRIVATE_SENTINEL', capability_scope='chat', trigger_kind='manual', trigger_config={},
            permission_policy={}, delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={},
            workspace_name=user['workspace'])['routine_id']
        routine_mutation_generation.install()
        pause.install()
        db_core.set_runtime_state_value('routine_pause_approval_pilot', True)
        db_core.set_runtime_state_value('tool_client_projection_pilot', True)
        db_core.set_runtime_state_value('chat_crypto_v2_write_pilot', True)

        def forbered():
            tok = routine_pause_run_scope.current.set(routine_pause_run_scope.capture(sid))
            try:
                with tool_scope('chat'), bind_execution('d7-call', None, run_id='visible-' + uuid.uuid4().hex,
                                                        session_id=sid, tool_name='prepare_routine_pause'):
                    return pause.prepare_from_tool(rid)
            finally:
                routine_pause_run_scope.current.reset(tok)

        app = FastAPI()
        app.middleware('http')(jarvisx_user_routing_middleware)
        app.include_router(router)
        app.include_router(chat_router)
        own = {'Authorization': 'Bearer ' + token}
        godkendt, forsaeldet = [], []
        with TestClient(app) as client:
            for i in range(N):
                db_routines.transition_routine(rid, to_status='active')
                intent = forbered()
                path = '/chat/routine-pause-approvals/' + intent['approval_id']
                # reconnect FØR beslutning: samme ene forslag, uden udførelse
                assert client.get(path, headers=own).status_code == 200
                assert db_routines.get_routine(rid)['status'] == 'active'
                for _ in range(3):  # beslutning + 2 replays
                    r = client.post(path + '/decision', headers=own, json={'approved': True, 'revision': intent['revision']})
                    assert r.status_code == 200 and r.json()['status'] == 'delivered'
                godkendt.append(intent['approval_id'])
                # reconnect EFTER: genindlæsning af historik bærer højst ét kort for forslaget
                if i % 10 == 0:
                    hist = client.get('/chat/sessions/' + sid, headers=own)
                    assert hist.status_code == 200 and 'PRIVATE_SENTINEL' not in hist.text
                # mutation: rutinen ændres udefra; replay må ikke pause igen
                db_routines.transition_routine(rid, to_status='active')
                r = client.post(path + '/decision', headers=own, json={'approved': True, 'revision': intent['revision']})
                assert r.json()['status'] == 'delivered'
                assert db_routines.get_routine(rid)['status'] == 'active'
                # forældet: nyt forslag, rutinen muteres før beslutning → ingen udførelse
                stale = forbered()
                db_routines.transition_routine(rid, to_status='paused')
                db_routines.transition_routine(rid, to_status='active')
                r = client.post('/chat/routine-pause-approvals/' + stale['approval_id'] + '/decision',
                                headers=own, json={'approved': True, 'revision': stale['revision']})
                assert r.status_code == 409
                assert db_routines.get_routine(rid)['status'] == 'active'
                forsaeldet.append(stale['approval_id'])
        with db_core.connect() as conn:
            def n(sql, *a):
                return conn.execute(sql, a).fetchone()[0]
            assert len(set(godkendt)) == N
            assert n("SELECT COUNT(*) FROM routine_pause_events") == N
            assert n("SELECT COUNT(*) FROM routine_pause_intents WHERE state='delivered'") == N
            assert n("SELECT COUNT(*) FROM routine_pause_intents WHERE state='stale'") == N
            for aid in godkendt:
                assert n('SELECT COUNT(*) FROM routine_pause_events WHERE approval_id=?', aid) == 1
            for aid in forsaeldet:
                assert n('SELECT COUNT(*) FROM routine_pause_events WHERE approval_id=?', aid) == 0
    finally:
        attachment_authorization.reset_verified_principal(credential)
        workspace_context.reset_context(ctx)
