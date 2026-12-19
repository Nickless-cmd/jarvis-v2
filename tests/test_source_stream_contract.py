import json
from dataclasses import replace
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from core.services import visible_runs as vr
from core.services.visible_model_types import VisibleModelDelta, VisibleModelResult, VisibleModelStreamDone


@pytest.fixture
def runtime(monkeypatch):
    persisted = []
    monkeypatch.setattr(vr, '_visible_run_cancelled', lambda _: False)
    monkeypatch.setattr(vr, '_build_visible_input', lambda *a, **k: [{'role': 'user', 'content': 'task'}])
    monkeypatch.setattr(vr, '_persist_session_assistant_message', lambda run, text, **kw: persisted.append((text, kw)))
    monkeypatch.setattr(vr, 'append_chat_message', lambda **kw: {'id': 'tool-msg'})
    monkeypatch.setattr(vr, '_execute_simple_tool_calls', lambda calls, **kw: [
        {'tool_name': 'read_file', 'tool_call_id': call['id'], 'status': 'completed',
         'arguments': {'path': 'x'}, 'result_text': 'file contents', 'result': {'ok': True}} for call in calls])
    monkeypatch.setattr(vr.event_bus, 'publish', lambda *a, **k: None)
    monkeypatch.setattr('core.costing.ledger.record_cost', lambda **kw: None)
    for name in ('_run_memory_postprocess', '_track_runtime_candidates', 'write_private_terminal_layers'):
        monkeypatch.setattr(vr, name, lambda *a, **k: None)
    monkeypatch.setattr('core.runtime.process_lifecycle.lukker_ned', lambda: False)
    monkeypatch.setattr('core.services.hollow_promise_guard.hollow_promise_guard_enabled', lambda: False)
    monkeypatch.setattr('core.services.repetition_guard.should_nudge', lambda *a, **k: False)
    monkeypatch.setattr('core.services.suggest_standing_guard.suggest_standing_guard_enabled', lambda: False)
    monkeypatch.setattr('core.services.background_resume.poll_async', no_background)
    monkeypatch.setattr('core.services.lifecycle_hooks.hooks_for', lambda *a, **k: [])
    return persisted


async def no_background(*a, **k):
    return None


def _canonical_test_token(*, user_id, **kwargs):
    from core.runtime.db_core import connect
    from core.runtime.jarvisx_auth import issue_token
    with connect() as conn:
        row = conn.execute('SELECT id FROM users WHERE user_id=? AND deleted_at IS NULL', (user_id,)).fetchone()
    if not row:
        raise ValueError('test account unavailable')
    return issue_token(user_id=user_id, canonical_generation=int(row[0]), **kwargs)


def test_source_pilot_direct_stream_has_verified_run_identity(runtime, isolated_runtime, monkeypatch):
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes import chat_stream_v2
    from core.identity import user_db, users, workspace_context
    from core.runtime import db_core
    from core.services import chat_sessions, flade_render_ack_state as ack, visible_runs_outcomes
    db_core.set_runtime_state_value('routine_classified_source_pilot', True)
    db_core.set_runtime_state_value('tool_client_projection_pilot', False)
    uidata = user_db.create_user(email='source-stream@example.test', name='render', password='password123')
    uid = uidata['user_id']
    users.add_user(discord_id=uid, name='render', workspace=uidata['workspace'])
    ctx = workspace_context.set_context(workspace_name=uidata['workspace'], user_id=uid, role='member')
    try:
        sid = chat_sessions.create_chat_session(title='render')['id']
    finally:
        workspace_context.reset_context(ctx)
    token = _canonical_test_token(user_id=uid, role='member')['token']
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    monkeypatch.setattr(visible_runs_outcomes, '_persist_visible_run_outcome', lambda *args, **kwargs: None)
    settings = chat_stream_v2.load_settings()
    monkeypatch.setattr(chat_stream_v2, 'load_settings', lambda: replace(settings, server_authoritative_runs=False))
    run_id = 'visible-' + 'e'*32
    text = '```jarvis-ui\n{"type":"stats","title":"T","items":[{"label":"a","value":"b"}]}\n```'
    def first_pass(**kw):
        yield VisibleModelDelta(text)
        yield VisibleModelStreamDone(VisibleModelResult(text, 10, 5, 0))
    monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
    def source(**kw):
        from core.services.visible_stream_gate_wrapper import gate_visible_stream
        return gate_visible_stream(vr._stream_visible_run(vr.VisibleRun(run_id=run_id, session_id=sid,
            lane='primary', provider='deepseek', model='visible-model', user_message='task', user_id=uid)))
    monkeypatch.setattr(chat_stream_v2, 'start_visible_run', source)
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(chat_stream_v2.router)
    response = TestClient(app).post('/chat/stream/v2', headers={'Authorization':'Bearer '+token,'X-Jarvis-Render-Ack':'v1'}, json={'session_id':sid,'message':'hello'})
    assert response.status_code == 200
    starts = [json.loads(chunk.split('data: ', 1)[1]) for chunk in response.text.split('\n\n') if chunk.startswith('event: message_start\n')]
    assert starts and starts[0]['message']['id'] == run_id
    blocks = [json.loads(chunk.split('data: ', 1)[1])['content_block'] for chunk in response.text.split('\n\n') if chunk.startswith('event: content_block_start\n')]
    assert any(b.get('phase') in ('commentary', 'final_answer') for b in blocks)
    assert any(b.get('code_answer_protocol') == 1 for b in blocks)
    assert 'flade_surface_release' in response.text
    assert 'event: flade_ack_offer' in response.text
