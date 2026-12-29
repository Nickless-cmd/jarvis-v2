"""Drive the actual visible runtime, provider seam, phase projection and v2 relay."""
import json
from uuid import uuid4

import pytest

from core.services import visible_runs as vr, visible_followup as vf
from core.services.visible_model_types import VisibleModelDelta, VisibleModelResult, VisibleModelStreamDone, VisibleModelToolCalls
from core.services.visible_followup_events import FollowupDelta, FollowupDone, FollowupToolCalls
from core.services.visible_runs_sse_v2 import translate_to_v2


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


def parse(frame):
    lines = frame.splitlines()
    return lines[0][7:], json.loads(lines[1][6:])


def test_pause_producer_actual_chat_gateway_and_history(runtime, isolated_runtime, monkeypatch):
    from dataclasses import replace
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes import chat_stream_v2
    from apps.api.jarvis_api.routes.chat import router as chat_router
    from core.identity import user_db, workspace_context
    from core.runtime import db_core
    from core.services.routine_identity import resolve_principal
    from core.services.routine_service import RoutineService
    from core.services.routine_types import RoutineCreate
    issue_token = _canonical_test_token
    from core.services import chat_sessions, keyring_store, routine_mutation_generation, routine_pause_transaction, visible_runs_outcomes
    from core.services.visible_stream_gate_wrapper import gate_visible_stream
    monkeypatch.setenv('JARVISX_AUTH_REQUIRED', '1')
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'z' * 64)
    monkeypatch.setattr(keyring_store, 'get_user_key', lambda owner: b'x' * 32)
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    monkeypatch.setattr(keyring_store, 'read_existing_headless_user_key', lambda *args, **kwargs: b'x' * 32)
    user = user_db.create_user(email='pause-stream@example.test', name='A', password='password123', role='owner')
    context = workspace_context.set_context(user_id=user['user_id'], workspace_name=user['workspace'], role='owner')
    try:
        sid = chat_sessions.create_chat_session()['id']
        rid = RoutineService(resolve_principal(user['user_id'])).create_and_activate(RoutineCreate(
            name='Daglig plan', instruction=b'PRIVATE_TOOL_SENTINEL', capability_scope='chat',
            trigger_kind='manual', trigger_config={}, home_choice='CURRENT_SESSION',
            origin_session_id=sid, booking_key='pause-visible-delivery', wake_allowed=False,
            delivery_policy={'channel': 'home_session'},
        )).routine_id
    finally:
        workspace_context.reset_context(context)
    routine_mutation_generation.install()
    routine_pause_transaction.install()
    actual_has_surface = routine_pause_transaction.has_live_tool_surface
    observed_surface_checks = []
    def observe_surface(**kwargs):
        value = actual_has_surface(**kwargs)
        observed_surface_checks.append((kwargs, value))
        return value
    monkeypatch.setattr(routine_pause_transaction, 'has_live_tool_surface', observe_surface)
    db_core.set_runtime_state_value('routine_pause_approval_pilot', True)
    db_core.set_runtime_state_value('tool_client_projection_pilot', True)
    def first_pass(**kw):
        yield VisibleModelToolCalls([{'id': 'pause-call', 'type': 'function', 'function': {
            'name': 'prepare_routine_pause', 'arguments': json.dumps({'routine_id': rid})}}])
        yield VisibleModelStreamDone(VisibleModelResult('', 10, 5, 0))
    exchanges = []
    def followup(**kw):
        exchanges.append(kw['exchanges'][0].results[0].content)
        yield FollowupDelta('Afventer godkendelse.')
        yield FollowupDone('Afventer godkendelse.')
    monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
    monkeypatch.setattr(vf, 'stream_visible_followup', followup)
    monkeypatch.setattr(vr, '_persist_session_assistant_message', visible_runs_outcomes._persist_session_assistant_message)
    monkeypatch.setattr(vr, 'append_chat_message', chat_sessions.append_chat_message)
    monkeypatch.setattr(vr, '_update_cognitive_systems_async', lambda *args, **kwargs: None)
    monkeypatch.setattr(visible_runs_outcomes, '_persist_visible_run_outcome', lambda *args, **kwargs: None)
    settings = chat_stream_v2.load_settings()
    monkeypatch.setattr(chat_stream_v2, 'load_settings', lambda: replace(settings, server_authoritative_runs=False))
    def source(**kw):
        run = vr.VisibleRun(run_id='visible-' + 'e' * 32, session_id=sid, user_id=user['user_id'], lane='primary',
                            provider='deepseek', model='visible-model', user_message='pause')
        return gate_visible_stream(vr._stream_visible_run(run, force_user_id=user['user_id'], tool_scope='chat'))
    monkeypatch.setattr(chat_stream_v2, 'start_visible_run', source)
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(chat_stream_v2.router)
    app.include_router(chat_router)
    headers = {'Authorization': 'Bearer ' + issue_token(user_id=user['user_id'], role='owner')['token']}
    with TestClient(app) as client:
        stream = client.post('/chat/stream/v2', headers=headers, json={'session_id': sid, 'message': 'Sæt min rutine på pause'})
        history = client.get('/chat/sessions/' + sid, headers=headers)
    assert stream.status_code == history.status_code == 200
    blocks = [b for m in history.json()['session']['messages'] for b in m.get('content_json', [])]
    approvals = [b for b in blocks if b.get('type') == 'routine_pause_approval']
    assert len(approvals) == 1 and approvals[0]['name'] == 'Daglig plan'
    assert observed_surface_checks and observed_surface_checks[0][1] is True
    assert 'routine_pause_available' in stream.text
    assert exchanges and all(approvals[0]['approval_id'] not in item and rid not in item and 'PRIVATE_TOOL_SENTINEL' not in item for item in exchanges)
    assert approvals[0]['approval_id'] not in stream.text and rid not in stream.text and 'PRIVATE_TOOL_SENTINEL' not in history.text


@pytest.mark.asyncio
@pytest.mark.parametrize('provider', ['deepseek', 'ollama'])
@pytest.mark.parametrize('with_tools', [False, True])
async def test_declared_closing_answer_is_confirmed_without_a_second_model_call(runtime, monkeypatch, with_tools, provider):
    await _check_declared_delivery(runtime, monkeypatch, with_tools, provider)


async def _check_declared_delivery(runtime, monkeypatch, with_tools, provider, *, hook_stop=False):
    calls = []
    first_pass_costs = []
    monkeypatch.setattr('core.services.visible_run_cost.bogfoer_koerslens_omkostning',
                        lambda run, **usage: first_pass_costs.append(usage))
    hook_calls = []
    if hook_stop:
        monkeypatch.setattr('core.services.lifecycle_hooks.hooks_for',
                            lambda event, **kw: [object()] if event == 'Stop' else [])
        async def fire(event, payload, **kw):
            if event == 'Stop':
                hook_calls.append(payload)
                assert not any(call['round_index'] == 903 for call in calls)
                return {'action': 'block', 'message': 'Check one more finding.'}
            return {'action': 'allow'}
        monkeypatch.setattr('core.services.lifecycle_hooks.fire_async', fire)
    # Stop-hooken må kun fortsætte før den første svarmarkør.
    first = 'Looking.' if with_tools else 'Looking.\n[[jarvis:answer]]Partial A.'

    def first_pass(**kw):
        yield VisibleModelDelta(first)
        if with_tools:
            yield VisibleModelToolCalls([{'id': 'a', 'type': 'function',
                'function': {'name': 'read_file', 'arguments': '{"path":"x"}'}}])
        yield VisibleModelStreamDone(VisibleModelResult(first, 10, 5, 0))
    def followup(**kw):
        calls.append(kw)
        if kw['round_index'] == 903:
            assert kw['tool_definitions'] is None
            yield FollowupDelta('Final answer.')
            yield FollowupDone('Final answer.')
        elif len([call for call in calls if call['round_index'] != 903]) == 1:
            yield FollowupDelta('Findings are ready.')
            yield FollowupToolCalls([{'id': 'b', 'type': 'function',
                'function': {'name': 'read_file', 'arguments': '{"path":"y"}'}}])
            yield FollowupDone('Findings are ready.')
        elif hook_stop and len(calls) == 2:
            yield FollowupDelta('Check pending.')
            yield FollowupDone('Check pending.')
        else:
            yield FollowupDelta('More findings.\n[[jarvis:answer]]Partial A.')
            yield FollowupDone('More findings.\n[[jarvis:answer]]Partial A.')
    monkeypatch.setattr('core.services.visible_delivery_adapters.stream_openai_delivery', followup)
    monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
    monkeypatch.setattr(vf, 'stream_visible_followup', followup)
    run = vr.VisibleRun(run_id='r-delivery', session_id='s-delivery', lane='primary',
                       provider=provider, model='visible-model', user_message='task')
    frames = [parse(frame) async for frame in translate_to_v2(
        vr._stream_visible_run(run), run_id=run.run_id, session_id=run.session_id)]
    text = ''.join(data['delta']['text'] for kind, data in frames
                   if kind == 'content_block_delta' and data['delta']['type'] == 'text_delta')
    closing = 'Partial A.'
    assert closing in text and 'Final answer.' not in text
    assert '[[jarvis:' not in text
    starts = [(i, d) for i, (k, d) in enumerate(frames) if k == 'system_event' and d['kind'] == 'final_answer_start']
    assert len(starts) == 1
    commits = [(i, d) for i, (k, d) in enumerate(frames) if k == 'system_event' and d['kind'] == 'delivery_committed']
    assert len(commits) == 1 and commits[0][1]['payload']['source'] == 'declared'
    assert commits[0][0] < starts[0][0]
    closing_delta = max(i for i, (k, d) in enumerate(frames)
                        if k == 'content_block_delta' and closing in d['delta'].get('text', ''))
    assert closing_delta < commits[0][0]
    assert not any(k == 'system_event' and d['kind'] == 'provisional_text_delta' for k, d in frames)
    assert [kw for kw in calls if kw['round_index'] == 903] == []
    expected_rounds = 0
    if with_tools:
        expected_rounds = 2 + int(hook_stop)
    assert [call['round_index'] for call in calls] == list(range(expected_rounds))
    if hook_stop:
        assert hook_calls == [{'session_id': run.session_id, 'rounds': 2, 'text': 'Check pending.'}]
        assert text.index('Check pending.') < text.index(closing)
    assert runtime[-1][0] == closing
    # Follow-up/finalization adapters book their own usage. Never estimate
    # the delivered answer again on the first-pass cost row.
    assert first_pass_costs[-1]['output_tokens'] == 5
    blocks = runtime[-1][1]['blocks']
    # Det bekræftede svar er runtime'ens terminale grænse: ÉN blok bærer den (ingen ekstra blok).
    # Uden den læser klienten hele turen som arbejde og folder alt ind i hovedet.
    terminals = [b for b in blocks if b.get('delivery') == 'terminal']
    assert len(terminals) == 1 and closing in terminals[0]['text']
    assert terminals[0]['delivery_status'] == 'completed' and terminals[0]['phase'] == 'final_answer'
    assert [b['text'] for b in blocks if b.get('type') == 'text' and closing in b.get('text', '')] == [closing]
    trace = vr.get_last_visible_execution_trace()
    assert trace['delivery_phase'] == 'completed' and trace['delivery_source'] == 'declared'
    assert trace['delivery_model_calls'] == 0
    assert any(b.get('phase') == 'final_answer' and 'Partial A.' in b.get('text', '') for b in blocks)

    if with_tools:
        assert any(b.get('phase') == 'commentary' and 'Findings are ready.' in b.get('text', '') for b in blocks)
        assert [b['id'] for b in blocks if b['type'] == 'tool_use'] == ['a', 'b']
        assert [b['tool_use_id'] for b in blocks if b['type'] == 'tool_result'] == ['a', 'b']
        assert text.index('Findings are ready.') < text.index(closing)
    if hook_stop:
        return
    # Optional export is consumed by the Chromium audit; it does not invent phases.
    import os
    from pathlib import Path
    destination = os.environ.get('JARVIS_LIFECYCLE_FIXTURE_DIR')
    if destination:
        path = Path(destination)
        path.mkdir(parents=True, exist_ok=True)
        (path / f'{provider}-{"tools" if with_tools else "plain"}.json').write_text(
            json.dumps({'provider': provider, 'with_tools': with_tools,
                        'frames': [data for _, data in frames], 'persisted_blocks': blocks}), encoding='utf-8')


@pytest.mark.asyncio
@pytest.mark.parametrize('failure_mode', ['transport', 'tool_intent'])
async def test_delivery_transport_failure_preserves_visible_prefix_without_replaying_it(runtime, monkeypatch, failure_mode):
    # Et HULT slutsvar («Done.») efter værktøjer er ikke et svar — så leverer runtime. (Et ægte,
    # umarkeret slutsvar bekræftes i stedet; se test_unmarked_closing_round_is_the_answer.)
    def first_pass(**kw):
        yield VisibleModelToolCalls([{'id': 'a', 'type': 'function',
            'function': {'name': 'read_file', 'arguments': '{"path":"x"}'}}])
        yield VisibleModelStreamDone(VisibleModelResult('', 10, 5, 0))
    def followup(**kw):
        if kw['round_index'] != 903:
            yield FollowupDelta('Done.')
            yield FollowupDone('Done.')
            return
        yield FollowupDelta('Delivered prefix.')
        if failure_mode == 'tool_intent':
            yield FollowupDone('Delivered prefix.', pending_tool_intent=True)
        else:
            raise ConnectionError('delivery transport dropped')
    monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
    monkeypatch.setattr(vf, 'stream_visible_followup', followup)
    run = vr.VisibleRun(run_id='r-delivery-drop', session_id='s-delivery-drop', lane='primary',
                       provider='deepseek', model='visible-model', user_message='task')
    frames = [parse(frame) async for frame in translate_to_v2(
        vr._stream_visible_run(run), run_id=run.run_id, session_id=run.session_id)]
    text = ''.join(data['delta']['text'] for kind, data in frames
                   if kind == 'content_block_delta' and data['delta']['type'] == 'text_delta')
    assert text.count('Delivered prefix.') == 1
    assert any(kind == 'message_delta' and data['delta']['stop_reason'] == 'failed' for kind, data in frames)
    assert runtime[-1][0].endswith('Delivered prefix.')
    assert runtime[-1][1]['blocks'][-1]['delivery'] == 'terminal'
    assert vr.get_last_visible_execution_trace()['delivery_phase'] == 'failed'
    assert runtime[-1][1]['blocks'][-1]['delivery_status'] == 'failed'
    from core.services.in_flight_runs import get_record
    assert get_record(run.run_id)['status'] == 'failed_terminal'


@pytest.mark.asyncio
async def test_stop_hook_continuation_precedes_runtime_delivery_commit(runtime, monkeypatch):
    await _check_declared_delivery(
        runtime, monkeypatch, with_tools=True, provider='deepseek', hook_stop=True)


@pytest.mark.asyncio
@pytest.mark.parametrize('scenario', ['recovery', 'cancel'])
async def test_nonterminal_segment_outcome_never_invents_terminal_delivery(runtime, monkeypatch, scenario):
    import threading
    release = threading.Event()
    run = vr.VisibleRun(run_id=f'r-{scenario}', session_id=f's-{scenario}', lane='primary',
                       provider='deepseek', model='visible-model', user_message='task')
    def first_pass(**kw):
        yield VisibleModelDelta('Looking.\n[[jarvis:answer]]Partial A.')
        if scenario == 'cancel':
            assert release.wait(2)
            vr.get_visible_run_controller(run.run_id).cancel()
        yield VisibleModelStreamDone(VisibleModelResult('Looking.\n[[jarvis:answer]]Partial A.', 10, 5, 0))
    monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
    monkeypatch.setattr('core.runtime.process_lifecycle.lukker_ned', lambda: scenario == 'recovery')
    frames = []
    async for frame in translate_to_v2(vr._stream_visible_run(run), run_id=run.run_id, session_id=run.session_id):
        kind, data = parse(frame)
        frames.append((kind, data))
        if kind == 'content_block_delta' and 'Partial A.' in data['delta'].get('text', ''):
            release.set()
    assert not any(kind == 'system_event' and data['kind'] in ('delivery_committed', 'final_answer_start') for kind, data in frames)
    stop = next(data['delta']['stop_reason'] for kind, data in frames if kind == 'message_delta')
    assert stop == ('recovering' if scenario == 'recovery' else 'cancelled')
    assert any(kind == 'content_block_delta' and 'Partial A.' in data['delta'].get('text', '') for kind, data in frames)
    assert runtime and any('Partial A.' in block.get('text', '') for block in runtime[-1][1].get('blocks', []))
    import os
    from pathlib import Path
    destination = os.environ.get('JARVIS_LIFECYCLE_FIXTURE_DIR')
    if destination:
        path = Path(destination).parent / 'jarvis-runtime-lifecycle-outcomes'
        path.mkdir(parents=True, exist_ok=True)
        (path / f'{scenario}.json').write_text(json.dumps({
            'scenario': scenario, 'expected_status': stop, 'frames': [data for _, data in frames]}))


@pytest.mark.asyncio
async def test_recovered_hollow_nudge_records_clean_trust_in_real_loop(runtime, monkeypatch):
    import asyncio
    import threading
    recorded = []
    recorded_event = threading.Event()
    def record(model, **kw):
        recorded.append((model, kw['degenerated']))
        recorded_event.set()
    monkeypatch.setattr('core.services.model_trust.record_run_outcome', record)
    monkeypatch.setattr(vr, 'set_last_visible_run_outcome', lambda *a, **kw: None)
    monkeypatch.setattr('core.services.hollow_promise_guard.hollow_promise_guard_enabled', lambda: True)
    monkeypatch.setattr('core.services.hollow_promise_guard.is_hollow_promise',
                        lambda **kw: kw['final_text'] == 'I will inspect next.')
    tool = lambda ident: {'id': ident, 'type': 'function',
        'function': {'name': 'read_file', 'arguments': '{"path":"x"}'}}

    def first_pass(**kw):
        yield VisibleModelToolCalls([tool('initial')])
        yield VisibleModelStreamDone(VisibleModelResult('Initial inspection.', 10, 5, 0))

    rounds = []
    def followup(**kw):
        if kw['round_index'] == 903:
            yield FollowupDelta('Verified answer.')
            yield FollowupDone('Verified answer.')
            return
        rounds.append(kw)
        if len(rounds) == 1:
            yield FollowupDelta('I will inspect next.')
            yield FollowupDone('I will inspect next.')
        elif len(rounds) == 2:
            assert kw.get('tool_choice') == 'required'
            yield FollowupToolCalls([tool('followthrough')])
            yield FollowupDone('')
        else:
            yield FollowupDelta('Done.')
            yield FollowupDone('Done.')

    monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
    monkeypatch.setattr(vf, 'stream_visible_followup', followup)
    run = vr.VisibleRun(run_id='r-trust', session_id='s-trust', lane='primary',
                       provider='deepseek', model='trust-model', user_message='inspect')
    _ = [frame async for frame in vr._stream_visible_run(run)]
    assert await asyncio.to_thread(recorded_event.wait, 2)
    assert len(rounds) == 3
    assert recorded == [('trust-model', False)]
    assert runtime[-1][0].endswith('Verified answer.')


@pytest.mark.asyncio
@pytest.mark.parametrize('after_answer', ['hollow_text', 'no_text', 'text_with_a_call_then_empty'])
async def test_answer_followed_by_more_work_still_gets_runtime_delivery(runtime, monkeypatch, after_answer):
    """Grænsen er den FØRSTE markør — arbejdet efter den er syntese, ikke et nyt svar.

    Den gamle kontrakt krævede et leverance-kald (runde 903) når arbejdet fortsatte
    efter en markør, så brugeren fik to komplette svar. Med en uforanderlig grænse
    bekræftes det deklarerede svar uden nyt modelkald, og det efterfølgende arbejde
    læses uden for hovedfoldet som samme besvarelse.
    """
    calls = []
    def first_pass(**kw):
        yield VisibleModelDelta('Looking.\n[[jarvis:answer]]Early partial.')
        yield VisibleModelToolCalls([{'id': 'a', 'type': 'function',
            'function': {'name': 'read_file', 'arguments': '{"path":"x"}'}}])
        yield VisibleModelStreamDone(VisibleModelResult('Looking.\n[[jarvis:answer]]Early partial.', 10, 5, 0))
    def followup(**kw):
        calls.append(kw)
        if kw['round_index'] == 903:
            yield FollowupDelta('Complete answer.')
            yield FollowupDone('Complete answer.')
        elif after_answer == 'hollow_text':
            yield FollowupDelta('Done.')
            yield FollowupDone('Done.')
        elif after_answer == 'text_with_a_call_then_empty':
            if len([c for c in calls if c['round_index'] != 903]) == 1:
                yield FollowupDelta('Reading the file confirmed it.')
                yield FollowupToolCalls([{'id': 'b', 'type': 'function',
                    'function': {'name': 'read_file', 'arguments': '{"path":"y"}'}}])
                yield FollowupDone('Reading the file confirmed it.')
            else:
                yield FollowupDone('')
        else:
            yield FollowupDone('')
    monkeypatch.setattr('core.services.visible_delivery_adapters.stream_openai_delivery', followup)
    monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
    monkeypatch.setattr(vf, 'stream_visible_followup', followup)
    run = vr.VisibleRun(run_id='r-partial-then-work', session_id='s-partial-then-work', lane='primary',
                       provider='deepseek', model='visible-model', user_message='task')
    _ = [frame async for frame in vr._stream_visible_run(run)]
    assert [kw for kw in calls if kw['round_index'] == 903] == []
    assert runtime[-1][0] == 'Early partial.'
    blocks = runtime[-1][1]['blocks']
    terminal = [b for b in blocks if b.get('delivery') == 'terminal']
    assert len(terminal) == 1 and terminal[0]['text'] == 'Early partial.'
    trace = vr.get_last_visible_execution_trace()
    assert trace.get('delivery_source') == 'declared'


@pytest.mark.asyncio
@pytest.mark.parametrize('with_tools', [True, False])
async def test_unmarked_closing_round_is_the_answer(runtime, monkeypatch, with_tools):
    """Målt på CT105 (26/11-10/12): 86 af 678 ture havde et komplet slutsvar UDEN markør, og
    runtime genererede et nyt oven på. Modellens værktøjsfri slutrunde er svaret."""
    calls = []
    closing = 'The file says X. Nothing else needs doing.'
    def first_pass(**kw):
        if with_tools:
            yield VisibleModelToolCalls([{'id': 'a', 'type': 'function',
                'function': {'name': 'read_file', 'arguments': '{"path":"x"}'}}])
            yield VisibleModelStreamDone(VisibleModelResult('', 10, 5, 0))
        else:
            yield VisibleModelDelta(closing)
            yield VisibleModelStreamDone(VisibleModelResult(closing, 10, 5, 0))
    def followup(**kw):
        calls.append(kw)
        if kw['round_index'] == 903:
            yield FollowupDelta('A second, generated answer.')
            yield FollowupDone('A second, generated answer.')
        else:
            yield FollowupDelta(closing)
            yield FollowupDone(closing)
    monkeypatch.setattr('core.services.visible_delivery_adapters.stream_openai_delivery', followup)
    monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
    monkeypatch.setattr(vf, 'stream_visible_followup', followup)
    run = vr.VisibleRun(run_id='r-unmarked', session_id='s-unmarked', lane='primary',
                       provider='deepseek', model='visible-model', user_message='task')
    frames = [parse(frame) async for frame in translate_to_v2(
        vr._stream_visible_run(run), run_id=run.run_id, session_id=run.session_id)]
    assert [kw for kw in calls if kw['round_index'] == 903] == []
    assert runtime[-1][0] == closing
    blocks = runtime[-1][1]['blocks']
    texts = [b for b in blocks if b.get('type') == 'text']
    assert [b['text'] for b in texts] == [closing]
    assert texts[0]['phase'] == 'final_answer'
    assert [b['text'] for b in blocks if b.get('delivery') == 'terminal'] == [closing]   # svargrænsen, ingen ekstra blok
    trace = vr.get_last_visible_execution_trace()
    assert trace['delivery_source'] == 'closing-round' and trace['delivery_model_calls'] == 0
    starts = [d for k, d in frames if k == 'system_event' and d['kind'] == 'final_answer_start']
    assert len(starts) == 1


@pytest.mark.asyncio
async def test_terminal_synthesis_bad_split_fence_matches_persisted_answer(runtime, monkeypatch):
    from core.services.flade_stream_gate import _DEGRADERET

    def first_pass(**kw):
        yield VisibleModelToolCalls([{'id': 'a', 'type': 'function',
            'function': {'name': 'read_file', 'arguments': '{"path":"x"}'}}])
        yield VisibleModelStreamDone(VisibleModelResult('', 10, 5, 0))

    def followup(**kw):
        if kw['round_index'] != 903:
            yield FollowupDelta('Done.')
            yield FollowupDone('Done.')
            return
        pieces = ['Result.\n```jar', 'vis-ui\n{"type":"stats","items":[}\n```', '\nEnd.']
        for part in pieces:
            yield FollowupDelta(part)
        yield FollowupDone(''.join(pieces))

    monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
    monkeypatch.setattr(vf, 'stream_visible_followup', followup)
    run = vr.VisibleRun(run_id='r-delivery-flade', session_id='s-delivery-flade', lane='primary',
                        provider='deepseek', model='visible-model', user_message='task')
    frames = [parse(frame) async for frame in translate_to_v2(
        vr._stream_visible_run(run), run_id=run.run_id, session_id=run.session_id)]
    delivered = ''.join(data['delta']['text'] for kind, data in frames
                        if kind == 'content_block_delta' and data['delta']['type'] == 'text_delta')
    expected = 'Result.\n' + _DEGRADERET + '\nEnd.'
    assert expected in delivered
    assert '"items"' not in delivered
    assert runtime[-1][0] == expected
    assert [b['text'] for b in runtime[-1][1]['blocks'] if b.get('delivery') == 'terminal'] == [expected]
    assert sum(kind == 'message_stop' for kind, _ in frames) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize('path', ['first_pass', 'followup'])
@pytest.mark.parametrize('failure', ['empty', 'guard_error'])
async def test_work_stream_gate_fails_closed_for_empty_or_guard_failure(runtime, monkeypatch, path, failure):
    from core.services import jarvis_ui_guard
    from core.services.flade_stream_gate import _DEGRADERET
    surface = ('```jarvis-ui\n```' if failure == 'empty' else
               '```jarvis-ui\n{"type":"stats","title":"T","items":[{"label":"a","value":"b"}]}\n```')
    if failure == 'guard_error':
        def fail(*args, **kwargs):
            raise RuntimeError('synthetic guard failure')
        monkeypatch.setattr(jarvis_ui_guard, '_normalisér_indre', fail)
    source = 'Før\n' + surface + '\nEfter'
    def first_pass(**kw):
        if path == 'followup':
            yield VisibleModelToolCalls([{'id': 'a', 'type': 'function',
                'function': {'name': 'read_file', 'arguments': '{"path":"x"}'}}])
            yield VisibleModelStreamDone(VisibleModelResult('', 10, 5, 0))
        else:
            yield VisibleModelDelta('Før\n```jar')
            yield VisibleModelDelta(source[len('Før\n```jar'):])
            yield VisibleModelStreamDone(VisibleModelResult(source, 10, 5, 0))
    def followup(**kw):
        assert kw['round_index'] != 903
        yield FollowupDelta('Før\n```jar')
        yield FollowupDelta(source[len('Før\n```jar'):])
        yield FollowupDone(source)
    monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
    monkeypatch.setattr(vf, 'stream_visible_followup', followup)
    run = vr.VisibleRun(run_id='r-work-flade', session_id='s-work-flade', lane='primary',
                        provider='deepseek', model='visible-model', user_message='task')
    frames = [parse(frame) async for frame in translate_to_v2(
        vr._stream_visible_run(run), run_id=run.run_id, session_id=run.session_id)]
    text = ''.join(data['delta']['text'] for kind, data in frames
                   if kind == 'content_block_delta' and data['delta']['type'] == 'text_delta')
    expected = 'Før\n' + _DEGRADERET + '\nEfter'
    assert expected in text
    assert '```jarvis-ui' not in text
    assert runtime[-1][0] == expected


@pytest.mark.asyncio
@pytest.mark.parametrize('path', ['first_pass', 'followup', 'terminal'])
@pytest.mark.parametrize('oversized', [False, True])
async def test_bad_fence_real_isolated_db_reload_matches_stream(runtime, monkeypatch, tmp_path, path, oversized):
    import sqlite3
    from core.runtime import db_core
    from core.runtime.db import init_db
    from core.services import chat_sessions, visible_runs_outcomes
    from core.services.flade_stream_gate import _DEGRADERET

    db_path = tmp_path / 'isolated.sqlite3'
    monkeypatch.setattr(db_core, 'DB_PATH', db_path)
    init_db()
    session = chat_sessions.create_chat_session(title='synthetic')
    session_id = str(session.get('session_id') or session['id'])
    with db_core.connect() as conn:
        assert conn.execute('PRAGMA database_list').fetchone()[2] == str(db_path)
    monkeypatch.setattr(vr, 'append_chat_message', chat_sessions.append_chat_message)
    monkeypatch.setattr(vr, '_persist_session_assistant_message', visible_runs_outcomes._persist_session_assistant_message)
    monkeypatch.setattr(vr, '_update_cognitive_systems_async', lambda *args, **kwargs: None)
    monkeypatch.setattr('core.services.inner_voice_shadow._persist', lambda *args, **kwargs: None)
    monkeypatch.setattr('core.services.structured_content_flag.structured_content_v2_enabled', lambda: True)

    malformed = ('Før\n```jarvis-ui\n' + 'x'*20001 + 'SENTINEL```\nEfter' if oversized
                 else 'Før\n```jarvis-ui\n{"type":"stats","items":[}\n```\nEfter')
    chunks = (['Før\n```jarvis-ui\n' + 'x'*20001, 'SENTINEL`', '``\nEfter'] if oversized
              else ['Før\n```jar', malformed[len('Før\n```jar'):]])
    def first_pass(**kw):
        if path != 'first_pass':
            yield VisibleModelToolCalls([{'id': 'a', 'type': 'function',
                'function': {'name': 'read_file', 'arguments': '{"path":"x"}'}}])
            yield VisibleModelStreamDone(VisibleModelResult('', 10, 5, 0))
        else:
            for part in chunks:
                yield VisibleModelDelta(part)
            yield VisibleModelStreamDone(VisibleModelResult(malformed, 10, 5, 0))
    def followup(**kw):
        if path == 'terminal' and kw['round_index'] != 903:
            yield FollowupDelta('Done.')
            yield FollowupDone('Done.')
            return
        assert (kw['round_index'] == 903) == (path == 'terminal')
        for part in chunks:
            yield FollowupDelta(part)
        yield FollowupDone(malformed)
    monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
    monkeypatch.setattr(vf, 'stream_visible_followup', followup)
    run = vr.VisibleRun(run_id='r-isolated-' + path, session_id=session_id, lane='primary',
                        provider='deepseek', model='visible-model', user_message='task')
    frames = [parse(frame) async for frame in translate_to_v2(
        vr._stream_visible_run(run), run_id=run.run_id, session_id=session_id)]
    streamed = ''.join(d['delta']['text'] for k, d in frames
                       if k == 'content_block_delta' and d['delta']['type'] == 'text_delta')
    expected = 'Før\n' + _DEGRADERET + '\nEfter'
    assert expected in streamed
    assert '"items"' not in streamed
    assert 'SENTINEL' not in streamed
    assert sum(k == 'message_stop' for k, _ in frames) == 1
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute('SELECT content, content_json FROM chat_messages WHERE session_id=? AND role=?',
                            (session_id, 'assistant')).fetchall()
    assert len(rows) == 1
    content, content_json = rows[0]
    assert content.endswith(expected)
    if path != 'terminal':
        assert content == expected
    assert any(block.get('text') == expected for block in json.loads(content_json) if block.get('type') == 'text')


@pytest.mark.asyncio
async def test_real_runtime_terminal_surface_identity_pilot(runtime, monkeypatch):
    from core.services import flade_render_ack_state as ack
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    surface = '```jarvis-ui\n{"type":"stats","title":"T","items":[{"label":"a","value":"b"}]}\n```'
    def first_pass(**kw):
        yield VisibleModelToolCalls([{'id': 'a', 'type': 'function',
            'function': {'name': 'read_file', 'arguments': '{"path":"x"}'}}])
        yield VisibleModelStreamDone(VisibleModelResult('', 10, 5, 0))
    def followup(**kw):
        if kw['round_index'] != 903:
            yield FollowupDelta('Done.')
            yield FollowupDone('Done.')
            return
        yield FollowupDelta('😀\n```jar')
        yield FollowupDelta(surface[len('```jar'):])
        yield FollowupDone('😀\n' + surface)
    monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
    monkeypatch.setattr(vf, 'stream_visible_followup', followup)
    run = vr.VisibleRun(run_id='r-identity', session_id='s-identity', lane='primary',
                        provider='deepseek', model='visible-model', user_message='task')
    frames = [parse(frame) async for frame in translate_to_v2(
        vr._stream_visible_run(run), run_id=run.run_id, session_id=run.session_id)]
    events = [d for k, d in frames if k == 'system_event' and d['kind'] == 'flade_surface_release']
    assert len(events) == 1
    surface_event = events[0]['payload']['surfaces'][0]
    assert surface_event['surface_id'] and surface_event['revision'] == 1
    index = surface_event['block_index']
    text = ''.join(d['delta']['text'] for k, d in frames if k == 'content_block_delta'
                   and d['index'] == index and d['delta']['type'] == 'text_delta')
    start_bytes = surface_event['start'] * 2
    end_bytes = surface_event['end'] * 2
    assert text.encode('utf-16-le')[start_bytes:end_bytes].decode('utf-16-le') == surface
    assert 'Fladen kunne ikke tegnes i den tilsluttede klient.' not in text
    assert sum(k == 'message_stop' for k, _ in frames) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize('path', ['first_pass', 'followup'])
async def test_real_runtime_work_surface_identity_pilot(runtime, monkeypatch, path):
    from core.services import flade_render_ack_state as ack
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    surface = '```jarvis-ui\n{"type":"stats","title":"T","items":[{"label":"a","value":"b"}]}\n```'
    text = '😀\n' + surface
    def first_pass(**kw):
        if path == 'followup':
            yield VisibleModelToolCalls([{'id': 'a', 'type': 'function',
                'function': {'name': 'read_file', 'arguments': '{"path":"x"}'}}])
            yield VisibleModelStreamDone(VisibleModelResult('', 10, 5, 0))
        else:
            yield VisibleModelDelta('😀\n```jar')
            yield VisibleModelDelta(surface[len('```jar'):])
            yield VisibleModelStreamDone(VisibleModelResult(text, 10, 5, 0))
    def followup(**kw):
        assert kw['round_index'] != 903
        yield FollowupDelta('😀\n```jar')
        yield FollowupDelta(surface[len('```jar'):])
        yield FollowupDone(text)
    monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
    monkeypatch.setattr(vf, 'stream_visible_followup', followup)
    run = vr.VisibleRun(run_id='r-work-identity', session_id='s-work-identity', lane='primary',
                        provider='deepseek', model='visible-model', user_message='task')
    frames = [parse(frame) async for frame in translate_to_v2(
        vr._stream_visible_run(run), run_id=run.run_id, session_id=run.session_id)]
    events = [d for k, d in frames if k == 'system_event' and d['kind'] == 'flade_surface_release']
    assert len(events) == 1
    item = events[0]['payload']['surfaces'][0]
    block = ''.join(d['delta']['text'] for k, d in frames if k == 'content_block_delta'
                    and d['index'] == item['block_index'] and d['delta']['type'] == 'text_delta')
    assert block.encode('utf-16-le')[item['start'] * 2:item['end'] * 2].decode('utf-16-le') == surface
    assert 'Fladen kunne ikke tegnes i den tilsluttede klient.' not in block
    assert sum(k == 'message_stop' for k, _ in frames) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize('path', ['first_pass', 'followup'])
async def test_active_render_failure_degrades_once_with_stream_persist_parity(runtime, monkeypatch, path):
    from core.services import flade_render_ack_state as ack
    from core.services.flade_ack_connections import AckConnections, connections
    from core.identity import workspace_context
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    monkeypatch.setattr(workspace_context, 'current_workspace_name', lambda: 'ws')
    broker = AckConnections()
    observed = []
    def failure_before_checkpoint(scope, ids, *, final=False):
        observed.append((scope, ids))
        connection = broker.open(scope)
        ticket = broker.offer(connection, next(iter(ids)), 1)
        assert broker.record(scope, connection, ticket, 'render_failed') == 'accepted'
        return broker.consume_failure(scope, ids, final=final)
    monkeypatch.setattr(connections, 'consume_failure', failure_before_checkpoint, raising=False)
    surface = '```jarvis-ui\n{"type":"stats","title":"T","items":[{"label":"a","value":"b"}]}\n```'
    def first_pass(**kw):
        if path == 'followup':
            yield VisibleModelToolCalls([{'id':'a','type':'function','function':{'name':'read_file','arguments':'{"path":"x"}'}}])
            yield VisibleModelStreamDone(VisibleModelResult('', 10, 5, 0))
        else:
            yield VisibleModelDelta(surface)
            yield VisibleModelStreamDone(VisibleModelResult(surface, 10, 5, 0))
    def followup(**kw):
        assert kw['round_index'] != 903
        yield FollowupDelta(surface)
        yield FollowupDone(surface)
    monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
    monkeypatch.setattr(vf, 'stream_visible_followup', followup)
    run = vr.VisibleRun(run_id='r-ack-recovery', session_id='s-ack-recovery', user_id='user', lane='primary',
                        provider='deepseek', model='visible-model', user_message='task')
    frames = [parse(f) async for f in translate_to_v2(vr._stream_visible_run(run), run_id=run.run_id, session_id=run.session_id)]
    text = ''.join(d['delta']['text'] for k, d in frames if k == 'content_block_delta' and d['delta']['type'] == 'text_delta')
    notice = 'Fladens visning kan ikke bekræftes.'
    assert len(observed) == 1 and text.count(notice) == 1
    assert 'Data fra fladen:' not in text
    assert runtime[-1][0].count(notice) == 1
    assert notice in ''.join(b.get('text','') for b in runtime[-1][1]['blocks'])
    assert sum(k == 'message_stop' for k, _ in frames) == 1


@pytest.mark.asyncio
async def test_unscoped_stream_does_not_offer_active_recovery(runtime, monkeypatch):
    import asyncio
    import threading
    from apps.api.jarvis_api.routes.flade_ack_stream import with_private_offers
    from core.services import flade_render_ack_state as ack, flade_ack_connections as connections
    from core.identity import workspace_context
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    monkeypatch.setattr(workspace_context, 'current_workspace_name', lambda: 'ws')
    broker = connections.AckConnections()
    monkeypatch.setattr(connections, 'connections', broker)
    release_provider = threading.Event()
    surface = '```jarvis-ui\n{"type":"stats","title":"T","items":[{"label":"a","value":"b"}]}\n```'
    def first_pass(**kw):
        yield VisibleModelDelta(surface)
        release_provider.wait(.2)
        yield VisibleModelStreamDone(VisibleModelResult(surface, 10, 5, 0))
    monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
    run = vr.VisibleRun(run_id='r-ack-live', session_id='s-ack-live', user_id='user', lane='primary',
                        provider='deepseek', model='visible-model', user_message='task')
    scope = ack.RunScope('user', 'ws', run.session_id, run.run_id)
    source = translate_to_v2(vr._stream_visible_run(run), run_id=run.run_id, session_id=run.session_id)
    frames = []
    async def consume():
        async for frame in with_private_offers(source, scope, broker):
            kind, data = parse(frame)
            if kind == 'flade_ack_offer':
                ticket = ack.Ticket(data['surface_id'], data['revision'], data['nonce'])
                assert broker.record(scope, data['connection_id'], ticket, 'render_failed') == 'accepted'
                release_provider.set()
            else:
                frames.append((kind, data))
    try:
        await asyncio.wait_for(consume(), timeout=12)
    finally:
        release_provider.set()
    notice = 'Fladens visning kan ikke bekræftes.'
    text = ''.join(d['delta']['text'] for k, d in frames if k == 'content_block_delta' and d['delta']['type'] == 'text_delta')
    assert text.count(notice) == 0
    assert 'Data fra fladen:' not in text
    assert runtime[-1][0].count(notice) == 0
    assert sum(k == 'message_stop' for k, _ in frames) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize('path', ['first_pass', 'followup'])
async def test_active_render_failure_real_db_reload(runtime, monkeypatch, tmp_path, path):
    import sqlite3
    from core.runtime import db_core
    from core.runtime.db import init_db
    from core.services import chat_sessions, visible_runs_outcomes, flade_render_ack_state as ack
    from core.services.flade_ack_connections import AckConnections, connections
    from core.identity import workspace_context
    db_path = tmp_path / 'isolated-recovery.sqlite3'
    monkeypatch.setattr(db_core, 'DB_PATH', db_path)
    init_db()
    session = chat_sessions.create_chat_session(title='synthetic')
    session_id = str(session.get('session_id') or session['id'])
    monkeypatch.setattr(vr, 'append_chat_message', chat_sessions.append_chat_message)
    monkeypatch.setattr(vr, '_persist_session_assistant_message', visible_runs_outcomes._persist_session_assistant_message)
    monkeypatch.setattr(vr, '_update_cognitive_systems_async', lambda *args, **kwargs: None)
    monkeypatch.setattr('core.services.inner_voice_shadow._persist', lambda *args, **kwargs: None)
    monkeypatch.setattr('core.services.structured_content_flag.structured_content_v2_enabled', lambda: True)
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    monkeypatch.setattr(workspace_context, 'current_workspace_name', lambda: 'ws')
    broker = AckConnections()
    def failure_before_checkpoint(scope, ids, *, final=False):
        conn = broker.open(scope)
        ticket = broker.offer(conn, next(iter(ids)), 1)
        assert broker.record(scope, conn, ticket, 'render_failed') == 'accepted'
        return broker.consume_failure(scope, ids, final=final)
    monkeypatch.setattr(connections, 'consume_failure', failure_before_checkpoint)
    surface = '```jarvis-ui\n{"type":"stats","title":"T","items":[{"label":"a","value":"b"}]}\n```'
    def first_pass(**kw):
        if path == 'followup':
            yield VisibleModelToolCalls([{'id':'a','type':'function','function':{'name':'read_file','arguments':'{"path":"x"}'}}])
            yield VisibleModelStreamDone(VisibleModelResult('', 10, 5, 0))
        else:
            yield VisibleModelDelta(surface)
            yield VisibleModelStreamDone(VisibleModelResult(surface, 10, 5, 0))
    def followup(**kw):
        assert kw['round_index'] != 903
        yield FollowupDelta(surface)
        yield FollowupDone(surface)
    monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
    monkeypatch.setattr(vf, 'stream_visible_followup', followup)
    run = vr.VisibleRun(run_id='r-ack-db', session_id=session_id, user_id='user', lane='primary',
                        provider='deepseek', model='visible-model', user_message='task')
    frames = [parse(f) async for f in translate_to_v2(vr._stream_visible_run(run), run_id=run.run_id, session_id=run.session_id)]
    text = ''.join(d['delta']['text'] for k, d in frames if k == 'content_block_delta' and d['delta']['type'] == 'text_delta')
    notice = 'Fladens visning kan ikke bekræftes.'
    assert text.count(notice) == 1 and sum(k == 'message_stop' for k, _ in frames) == 1
    assert 'Data fra fladen:' not in text
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute('SELECT content, content_json FROM chat_messages WHERE session_id=? AND role=?', (session_id, 'assistant')).fetchall()
    assert len(rows) == 1
    content, content_json = rows[0]
    assert content == text
    assert ''.join(b.get('text','') for b in json.loads(content_json) if b.get('type') == 'text') == text


@pytest.mark.asyncio
@pytest.mark.parametrize('identity_on', [False, True])
@pytest.mark.parametrize('projection_on', [False, True])
async def test_real_surface_release_through_projection(runtime, monkeypatch, identity_on, projection_on):
    from core.services import flade_render_ack_state as ack, tool_client_projection
    from core.services.projected_sse_output import project_sse_stream
    monkeypatch.setattr(ack, 'enabled', lambda: identity_on)
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: projection_on)
    surface = '```jarvis-ui\n{"type":"stats","title":"T","items":[{"label":"a","value":"b"}]}\n```'
    def first_pass(**kw):
        yield VisibleModelDelta(surface)
        yield VisibleModelStreamDone(VisibleModelResult(surface, 10, 5, 0))
    monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
    run = vr.VisibleRun(run_id=f'projection-combination-{identity_on}-{projection_on}',
                        session_id='projection-combination-session', lane='primary',
                        provider='deepseek', model='visible-model', user_message='task')
    source = translate_to_v2(vr._stream_visible_run(run), run_id=run.run_id, session_id=run.session_id)
    frames = [parse(f) async for f in project_sse_stream(source, trusted_run_id=run.run_id)]
    releases = [d for k, d in frames if k == 'system_event' and d['kind'] == 'flade_surface_release']
    assert len(releases) == int(identity_on)
    if releases:
        assert releases[0]['payload']['run_id'] == run.run_id
        assert releases[0]['payload']['surfaces'][0]['revision'] == 1


@pytest.mark.parametrize('identity_on', [False, True])
@pytest.mark.parametrize('projection_on', [False, True])
def test_direct_http_surface_and_private_offer(runtime, isolated_runtime, monkeypatch, identity_on, projection_on):
    from dataclasses import replace
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes import chat_stream_v2
    from core.identity import user_db, users, workspace_context
    issue_token = _canonical_test_token
    from core.services import chat_sessions, flade_render_ack_state as ack, tool_client_projection
    from core.services import visible_runs_outcomes

    run_id = 'visible-' + f'{int(identity_on) * 2 + int(projection_on):032x}'
    user = user_db.create_user(email='render@test.example', name='render', password='password123')
    uid = user['user_id']
    users.add_user(discord_id=uid, name='render', workspace=user['workspace'])
    context = workspace_context.set_context(workspace_name=user['workspace'], user_id=uid, role='member')
    try:
        sid = chat_sessions.create_chat_session(title='render')['id']
    finally:
        workspace_context.reset_context(context)
    auth = issue_token(user_id=uid, role='member')['token']
    monkeypatch.setattr(ack, 'enabled', lambda: identity_on)
    monkeypatch.setattr(visible_runs_outcomes, '_persist_visible_run_outcome', lambda *args, **kwargs: None)
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: projection_on)
    settings = chat_stream_v2.load_settings()
    monkeypatch.setattr(chat_stream_v2, 'load_settings', lambda: replace(settings, server_authoritative_runs=False))
    surface = '```jarvis-ui\n{"type":"stats","title":"T","items":[{"label":"a","value":"b"}]}\n```'
    def first_pass(**kw):
        yield VisibleModelDelta(surface)
        yield VisibleModelStreamDone(VisibleModelResult(surface, 10, 5, 0))
    monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
    def source(**kw):
        from core.services.visible_stream_gate_wrapper import gate_visible_stream
        run = vr.VisibleRun(run_id=run_id, session_id=sid,
                            lane='primary', provider='deepseek', model='visible-model',
                            user_message='task', user_id=uid)
        return gate_visible_stream(vr._stream_visible_run(run))
    monkeypatch.setattr(chat_stream_v2, 'start_visible_run', source)
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(chat_stream_v2.router)
    response = TestClient(app).post('/chat/stream/v2', headers={
        'Authorization': 'Bearer ' + auth, 'X-Jarvis-Render-Ack': 'v1'},
        json={'session_id': sid, 'message': 'hello'})
    assert response.status_code == 200
    starts = [parse(chunk + '\n\n')[1] for chunk in response.text.split('\n\n')
              if chunk.startswith('event: message_start\n')]
    assert starts and starts[0]['message']['id'] == run_id
    blocks = [parse(chunk + '\n\n')[1]['content_block'] for chunk in response.text.split('\n\n')
              if chunk.startswith('event: content_block_start\n')]
    text_blocks = [block for block in blocks if block.get('type') == 'text']
    assert text_blocks and text_blocks[0].get('code_answer_protocol') == 1
    assert any(block.get('phase') in {'commentary', 'final_answer'} for block in text_blocks)
    assert ('flade_surface_release' in response.text) == identity_on
    assert ('event: flade_ack_offer' in response.text) == identity_on


def test_terminal_surface_release_replays_through_http_after_process_restart(
    runtime, isolated_runtime, monkeypatch,
):
    """The restart proof must consume producer frames, never make its own frame."""
    import asyncio
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.routes import chat_run_streams
    from core.services import flade_render_ack_state as ack
    from core.services import flade_surface_provenance as surface_provenance
    from core.services import in_flight_runs as ifr
    from core.services import run_event_log as relay

    monkeypatch.setattr(ack, 'enabled', lambda: True)
    monkeypatch.setattr(chat_run_streams, 'kraev_adgang', lambda _: None)
    monkeypatch.setattr('core.services.agentic_checkpoints._unclassified_checkpoint_restricted',
                        lambda: True)
    monkeypatch.setattr('core.services.visible_outcome_persist._persist_visible_run_outcome',
                        lambda *args, **kwargs: None)
    monkeypatch.setattr('core.services.visible_runs_outcomes._persist_visible_run_outcome',
                        lambda *args, **kwargs: None)
    surface = '```jarvis-ui\n{"type":"stats","title":"T","items":[{"label":"a","value":"b"}]}\n```'

    def first_pass(**kw):
        yield VisibleModelDelta(surface)
        yield VisibleModelStreamDone(VisibleModelResult(surface, 10, 5, 0))

    monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
    run_id, inner_run_id = 'visible-' + 'd' * 32, 'visible-' + 'e' * 32
    session_id = 'restart-surface-session'
    ifr.mark_started(run_id=inner_run_id, session_id=session_id, user_message='surface')
    relay.create(run_id, session_id)

    async def produce():
        run = vr.VisibleRun(run_id=inner_run_id, session_id=session_id, lane='primary',
                            provider='deepseek', model='visible-model', user_message='surface')
        async for produced in translate_to_v2(
            vr._stream_visible_run(run), run_id=run_id, session_id=session_id,
        ):
            relay.append(run_id, produced)
            own_id = relay.run_id_fra_ramme(produced)
            if own_id:
                from core.runtime.db_run_alias import gem_alias
                relay.alias(own_id, run_id)
                assert gem_alias(run_id, own_id)

    asyncio.run(produce())
    relay.mark_done(run_id)
    ifr.settle_terminal(inner_run_id, status='completed', reason='completed')
    produced_frames, produced_done, _ = relay.read_from(run_id, 0)
    assert produced_done is True
    assert any('flade_surface_release' in item for item in produced_frames)

    # A new process has neither replay frames nor provenance in memory.
    relay._RUNS.clear()
    relay._DURABLE_PENDING.clear()
    relay._ALIASER.clear()
    relay._ALIASER_OMVENDT.clear()
    monkeypatch.setattr(surface_provenance, 'provenance', surface_provenance.SurfaceProvenance())

    app = FastAPI()
    app.include_router(chat_run_streams.router)
    response = TestClient(app).get(f'/chat/runs/{run_id}/subscribe')

    assert response.status_code == 200
    assert 'flade_surface_release' in response.text
    assert 'message_stop' in response.text


def test_real_producer_holds_terminal_until_replay_is_durable(
    runtime, isolated_runtime, monkeypatch,
):
    import time
    from core.services import flade_render_ack_state as ack
    from core.services import in_flight_runs as ifr
    from core.services import push_dispatcher
    from core.services import run_event_log as relay
    from core.services import run_stream_replay_store as store
    from core.services.visible_runs_sections.detached_run import start_user_run_detached

    monkeypatch.setattr(ack, 'enabled', lambda: True)
    monkeypatch.setattr('core.services.agentic_checkpoints._unclassified_checkpoint_restricted',
                        lambda: True)
    monkeypatch.setattr('core.services.visible_outcome_persist._persist_visible_run_outcome',
                        lambda *args, **kwargs: None)
    monkeypatch.setattr('core.services.visible_runs_outcomes._persist_visible_run_outcome',
                        lambda *args, **kwargs: None)
    monkeypatch.setattr(relay, '_RETRY_START_S', 0.01)
    monkeypatch.setattr(relay, '_RETRY_MAX_S', 0.02)
    pushed, broken, attempts, inner = [], [True], [], []
    monkeypatch.setattr(push_dispatcher, 'on_run_done', pushed.append)
    real_record = store.record_frame

    def record(*args, **kwargs):
        if kwargs.get('terminal') and broken[0]:
            attempts.append(1)
            raise OSError('disk unavailable')
        return real_record(*args, **kwargs)

    monkeypatch.setattr(store, 'record_frame', record)
    surface = '```jarvis-ui\n{"type":"stats","title":"T","items":[{"label":"a","value":"b"}]}\n```'

    def first_pass(**kw):
        yield VisibleModelDelta(surface)
        yield VisibleModelStreamDone(VisibleModelResult(surface, 10, 5, 0))

    monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
    session_id = 'terminal-fail-real-producer'

    def start(**kw):
        run = vr.VisibleRun(run_id='visible-' + '9' * 32, session_id=session_id, lane='primary',
                            provider='deepseek', model='visible-model', user_message='surface')
        inner.append(run.run_id)
        ifr.mark_started(run_id=run.run_id, session_id=session_id, user_message='surface')
        return vr._stream_visible_run(run)

    monkeypatch.setattr(vr, 'start_visible_run', start)
    run_id = start_user_run_detached(message='surface', session_id=session_id)

    def until(predicate):
        deadline = time.monotonic() + 30
        while not predicate():
            assert time.monotonic() < deadline, relay.read_from(run_id, 0)
            time.sleep(0.01)

    until(lambda: len(attempts) >= 3)
    frames, done, _ = relay.read_from(run_id, 0)
    text = ''.join(frames)
    assert 'flade_surface_release' in text
    assert 'event: message_stop' not in text
    assert done is False and not pushed
    record_now = ifr.get_record(inner[0])
    assert record_now['status'] == 'running' and record_now['completion_pending'] is True

    broken[0] = False
    until(lambda: pushed)
    frames, done, _ = relay.read_from(run_id, 0)
    assert done is True and ''.join(frames).count('event: message_stop') == 1
    assert ifr.get_record(inner[0])['status'] == 'completed'


@pytest.mark.asyncio
@pytest.mark.parametrize('projection_on', [False, True])
@pytest.mark.parametrize('path', ['first_pass', 'followup', 'terminal'])
async def test_native_reference_cannot_bind_raw_tool_result_under_projection(runtime, monkeypatch, projection_on, path):
    from core.services import tool_client_projection, tool_result_binding_store
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: projection_on)
    run_id = 'visible-' + {'first_pass':'a', 'followup':'b', 'terminal':'c'}[path] * 32
    sentinel = 'NESTED_REFERENCE_SENTINEL'
    tool_result_binding_store.registrer(run_id, 'tool', {'nested': {'internal': sentinel}})
    surface = '```jarvis-ui\n{"type":"callout","title":"T","body":"{ref:tool.nested.internal}"}\n```'
    def first_pass(**kw):
        if path == 'first_pass':
            yield VisibleModelDelta(surface)
            yield VisibleModelStreamDone(VisibleModelResult(surface, 10, 5, 0))
        else:
            yield VisibleModelToolCalls([{'id': 'a', 'type': 'function',
                'function': {'name': 'read_file', 'arguments': '{"path":"x"}'}}])
            yield VisibleModelStreamDone(VisibleModelResult('', 10, 5, 0))
    def followup(**kw):
        if path == 'terminal' and kw['round_index'] != 903:
            yield FollowupDelta('Done.')
            yield FollowupDone('Done.')
        else:
            yield FollowupDelta(surface)
            yield FollowupDone(surface)
    monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
    monkeypatch.setattr(vf, 'stream_visible_followup', followup)
    run = vr.VisibleRun(run_id=run_id, session_id='reference-test', lane='primary',
                        provider='deepseek', model='visible-model', user_message='task')
    frames = [parse(f) async for f in translate_to_v2(vr._stream_visible_run(run),
              run_id=run_id, session_id=run.session_id)]
    visible = ''.join(d['delta']['text'] for k, d in frames if k == 'content_block_delta'
                      and d['delta']['type'] == 'text_delta')
    assert (sentinel in visible) is (not projection_on)
    assert runtime and ((sentinel in repr(runtime)) is (not projection_on))
    # The model/tool store keeps its raw result; this is only an audience boundary.
    assert tool_result_binding_store.hent(run_id, 'tool')['nested']['internal'] == sentinel


@pytest.mark.asyncio
async def test_blocked_reference_does_not_enter_real_history_or_exports(runtime, isolated_runtime, monkeypatch):
    import io
    import zipfile
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes.account import router as account_router
    from apps.api.jarvis_api.routes.chat import router as chat_router
    from core.identity import user_db, users, workspace_context
    from core.runtime import db_core
    issue_token = _canonical_test_token
    from core.services import chat_sessions, tool_result_binding_store, visible_runs_outcomes
    monkeypatch.setenv('JARVISX_AUTH_REQUIRED', '1')
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'a' * 64)
    user = user_db.create_user(email='reference-export@example.test', name='A', password='password123')
    uid = user['user_id']
    users.add_user(discord_id=uid, name='A', workspace=user['workspace'])
    db_core.set_runtime_state_value('chat_crypto_v2_write_pilot', True)
    db_core.set_runtime_state_value('tool_client_projection_pilot', True)
    ctx = workspace_context.set_context(workspace_name=user['workspace'], user_id=uid, role='owner')
    try:
        sid = chat_sessions.create_chat_session()['id']
        run_id = 'visible-' + 'd' * 32
        tool_result_binding_store.registrer(run_id, 'tool', {'nested': {'internal': 'HISTORY_REF_SENTINEL'}})
        surface = '```jarvis-ui\n{"type":"callout","title":"T","body":"{ref:tool.nested.internal}"}\n```'
        def first_pass(**kw):
            yield VisibleModelDelta(surface)
            yield VisibleModelStreamDone(VisibleModelResult(surface, 10, 5, 0))
        monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
        monkeypatch.setattr(vr, '_persist_session_assistant_message', visible_runs_outcomes._persist_session_assistant_message)
        monkeypatch.setattr(vr, '_update_cognitive_systems_async', lambda *args, **kwargs: None)
        run = vr.VisibleRun(run_id=run_id, session_id=sid, user_id=uid, lane='primary',
                            provider='deepseek', model='visible-model', user_message='task')
        frames = [f async for f in translate_to_v2(vr._stream_visible_run(run), run_id=run_id, session_id=sid)]
        assert 'HISTORY_REF_SENTINEL' not in ''.join(frames)
        assert 'HISTORY_REF_SENTINEL' not in json.dumps(chat_sessions.get_chat_session(sid))
    finally:
        workspace_context.reset_context(ctx)
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(account_router)
    app.include_router(chat_router)
    headers = {'Authorization': 'Bearer ' + issue_token(user_id=uid, role='owner')['token']}
    with TestClient(app) as client:
        history = client.get(f'/chat/sessions/{sid}', headers=headers)
        export = client.get('/account/export', headers=headers)
        archive = client.get('/account/export.zip', headers=headers)
    assert history.status_code == export.status_code == archive.status_code == 200
    assert 'HISTORY_REF_SENTINEL' not in history.text + export.text
    with zipfile.ZipFile(io.BytesIO(archive.content)) as bundle:
        assert 'HISTORY_REF_SENTINEL' not in bundle.read('data.json').decode('utf-8')


@pytest.mark.parametrize(('tool', 'tool_scope'), [('list_side_tasks', 'chat'), ('list_side_tasks', 'code'), ('list_my_routines', 'chat'), ('list_my_routines', 'code')])
def test_registered_card_real_chat_stream_and_history(runtime, isolated_runtime, monkeypatch, tool, tool_scope):
    from dataclasses import replace
    import io, zipfile
    from apps.api.jarvis_api.routes.account import router as account_router
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes import chat_stream_v2
    from apps.api.jarvis_api.routes.chat import router as chat_router
    from core.identity import user_db, users, workspace_context
    from core.runtime import db_core, db_routines
    issue_token = _canonical_test_token
    from core.services import chat_sessions, keyring_store, side_tasks, simple_tool_executor, visible_runs_outcomes
    from core.services import registered_tool_cards, attachment_authorization
    from core.services.visible_stream_gate_wrapper import gate_visible_stream
    monkeypatch.setenv('JARVISX_AUTH_REQUIRED', '1')
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'a' * 64)
    user = user_db.create_user(email='card-e2e@example.test', name='A', password='password123', role='owner')
    other = user_db.create_user(email='card-e2e-other@example.test', name='B', password='password123')
    uid = user['user_id']
    users.add_user(discord_id=uid, name='A', workspace=user['workspace'])
    users.add_user(discord_id=other['user_id'], name='B', workspace=other['workspace'])
    monkeypatch.setattr(keyring_store, 'get_user_key', lambda owner: (owner.encode() + b'x' * 32)[:32])
    monkeypatch.setattr(keyring_store, 'read_existing_headless_user_key', lambda owner, **kw: (owner.encode() + b'x' * 32)[:32])
    db_core.set_runtime_state_value('chat_crypto_v2_write_pilot', True)
    db_core.set_runtime_state_value('tool_client_projection_pilot', True)
    # The model copy and the client projection are governed independently.
    db_core.set_runtime_state_value('routine_classified_source_pilot', True)
    db_core.set_runtime_state_value('routine_card_pilot', True)
    db_core.set_runtime_state_value('routine_pause_approval_pilot', True)
    monkeypatch.setattr(side_tasks, 'list_open', lambda: [
        {'owner_user_id': uid, 'title': 'Min opgave', 'status': 'queued', 'prompt': 'NATIVE_INTERNAL_SENTINEL'},
        {'owner_user_id': other['user_id'], 'title': 'FOREIGN_TASK_SENTINEL', 'status': 'queued'},
        {'title': 'OWNERLESS_TASK_SENTINEL', 'status': 'queued'}])
    def create(owner, workspace, name):
        return db_routines.create_routine(owner_user_id=owner, access_scope='user_private', name=name,
            instruction=b'ROUTINE_INTERNAL_SENTINEL', capability_scope='chat', trigger_kind='manual',
            trigger_config={}, permission_policy={}, delivery_policy={}, inbox_policy={}, retention_policy={},
            failure_policy={}, workspace_name=workspace)
    create(uid, user['workspace'], 'Daglig plan')
    create(other['user_id'], other['workspace'], 'FOREIGN_ROUTINE_SENTINEL')
    create(uid, '', 'OWNERLESS_WORKSPACE_SENTINEL')
    observed_classified_sources = []
    from core.services import routine_mutation_generation, routine_pause_transaction
    routine_mutation_generation.install()
    routine_pause_transaction.install()
    if tool == 'list_my_routines' and tool_scope == 'chat':
        from core.services import visible_followup_results
        monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
        original_conversion = visible_followup_results.to_followup_results
        def observe_conversion(*args, **kwargs):
            converted = original_conversion(*args, **kwargs)
            observed_classified_sources.extend(item.source_ref for item in converted if item.source_ref)
            return converted
        monkeypatch.setattr(visible_followup_results, 'to_followup_results', observe_conversion)
    ctx = workspace_context.set_context(workspace_name=user['workspace'], user_id=uid, role='owner')
    try:
        sid = chat_sessions.create_chat_session(kind=tool_scope)['id']
    finally:
        workspace_context.reset_context(ctx)
    run_id = 'visible-' + ('8' if tool == 'list_side_tasks' else '9') * 32
    def first_pass(**kw):
        yield VisibleModelToolCalls([{'id': 'native-call', 'type': 'function',
                                     'function': {'name': tool, 'arguments': '{}'}}])
        yield VisibleModelStreamDone(VisibleModelResult('', 10, 5, 0))
    model_inputs = []
    def followup(**kw):
        content = kw['exchanges'][0].results[0].content
        model_inputs.append(content)
        # Simulate a model that repeats a private field if it is in its input.
        # Its public response is independent of the separately revocable card.
        visible = content.split('\n\n(⟳', 1)[0]
        yield FollowupDelta(visible)
        yield FollowupDone(visible)
    monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
    monkeypatch.setattr(vf, 'stream_visible_followup', followup)
    from core.services import routine_pause_run_scope
    observed_scopes = []
    actual_executor = simple_tool_executor._execute_simple_tool_calls
    def observe_executor(*args, **kwargs):
        observed_scopes.append(routine_pause_run_scope.current.get())
        return actual_executor(*args, **kwargs)
    monkeypatch.setattr(vr, '_execute_simple_tool_calls', observe_executor)
    monkeypatch.setattr(simple_tool_executor, '_execute_simple_tool_calls', observe_executor)
    monkeypatch.setattr(vr, '_persist_session_assistant_message', visible_runs_outcomes._persist_session_assistant_message)
    monkeypatch.setattr(vr, 'append_chat_message', chat_sessions.append_chat_message)
    monkeypatch.setattr(vr, '_update_cognitive_systems_async', lambda *args, **kwargs: None)
    monkeypatch.setattr(visible_runs_outcomes, '_persist_visible_run_outcome', lambda *args, **kwargs: None)
    settings = chat_stream_v2.load_settings()
    monkeypatch.setattr(chat_stream_v2, 'load_settings', lambda: replace(settings, server_authoritative_runs=False))
    def source(**kw):
        run = vr.VisibleRun(run_id=run_id, session_id=sid, user_id=uid, lane='primary',
                            provider='deepseek', model='visible-model', user_message='task')
        return gate_visible_stream(vr._stream_visible_run(run, force_user_id=uid, tool_scope=tool_scope))
    monkeypatch.setattr(chat_stream_v2, 'start_visible_run', source)
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(chat_stream_v2.router)
    app.include_router(chat_router)
    app.include_router(account_router)
    headers = {'Authorization': 'Bearer ' + issue_token(user_id=uid, role='owner')['token'], 'X-Jarvis-Klient': 'desk'}
    with TestClient(app) as client:
        response = client.post('/chat/stream/v2', headers=headers, json={'session_id': sid, 'message': 'Vis mine ting'})
        if tool == 'list_my_routines' and tool_scope == 'chat':
            assert len(observed_classified_sources) == 1
        assert observed_scopes and all(scope and scope.principal == uid and scope.session_id == sid and scope.session_epoch > 0 for scope in observed_scopes)
        history = client.get(f'/chat/sessions/{sid}', headers=headers)
        export = client.get('/account/export', headers=headers)
        archive = client.get('/account/export.zip', headers=headers)
        other_headers = {'Authorization': 'Bearer ' + issue_token(user_id=other['user_id'], role='owner')['token'], 'X-Jarvis-Klient': 'desk'}
        foreign_history = client.get(f'/chat/sessions/{sid}', headers=other_headers)
        # OFF retains the documented global-owner behavior; this is not P0 isolation.
        db_core.set_runtime_state_value('tool_client_projection_pilot', False)
        still_restricted = client.get(f'/chat/sessions/{sid}', headers=other_headers)
        assert still_restricted.status_code in (403, 404)
        db_core.set_runtime_state_value('routine_classified_source_pilot', False)
        legacy_owner = client.get(f'/chat/sessions/{sid}', headers=other_headers)
        assert legacy_owner.status_code == 200
        assert 'presentation_contract' not in legacy_owner.json()
        assert history.json()['presentation_contract'] == 'registered_cards_v1'
        db_core.set_runtime_state_value('tool_client_projection_pilot', True)
        db_core.set_runtime_state_value('routine_classified_source_pilot', True)
        cached = client.get(f'/chat/sessions/{sid}', headers=headers)
        assert cached.status_code == 200 and cached.text == history.text
        read_key = keyring_store.read_existing_headless_user_key
        monkeypatch.setattr(keyring_store, 'read_existing_headless_user_key', lambda *args, **kwargs: None)
        key_revoked = client.get(f'/chat/sessions/{sid}', headers={**headers, 'If-None-Match': history.headers['etag']})
        assert key_revoked.status_code == 200
        assert ('Min opgave' if tool == 'list_side_tasks' else 'Daglig plan') not in key_revoked.text
        monkeypatch.setattr(keyring_store, 'read_existing_headless_user_key', read_key)
        with db_core.connect() as conn:
            conn.execute('UPDATE chat_sessions SET owner_user_id=? WHERE session_id=?', (other['user_id'], sid))
        switched = client.get(f'/chat/sessions/{sid}', headers={**headers, 'If-None-Match': history.headers['etag']})
        assert switched.status_code == 403
        new_owner = client.get(f'/chat/sessions/{sid}', headers=other_headers)
        assert new_owner.status_code == 200
        assert ('Min opgave' if tool == 'list_side_tasks' else 'Daglig plan') not in new_owner.text
        with db_core.connect() as conn:
            conn.execute('UPDATE chat_sessions SET owner_user_id=? WHERE session_id=?', (uid, sid))
        assert chat_sessions.delete_chat_session(sid)
        context = workspace_context.set_context(workspace_name=user['workspace'], user_id=uid, role='owner')
        try:
            replacement_id = chat_sessions.create_chat_session()['id']
        finally:
            workspace_context.reset_context(context)
        with db_core.connect() as conn:
            conn.execute('UPDATE chat_sessions SET session_id=? WHERE session_id=?', (sid, replacement_id))
        recreated = client.get(f'/chat/sessions/{sid}', headers={**headers, 'If-None-Match': history.headers['etag']})
        assert recreated.status_code == 200 and recreated.headers['etag'] != history.headers['etag']
        assert 'Vis mine ting' not in recreated.text
        from core.runtime.token_renewal import revoke_user_tokens
        revoke_user_tokens(uid)
        revoked = client.get(f'/chat/sessions/{sid}', headers={**headers, 'If-None-Match': history.headers['etag']})
        assert revoked.status_code in (401, 403)
    assert response.status_code == history.status_code == export.status_code == archive.status_code == 200
    assert foreign_history.status_code in (403, 404)
    with zipfile.ZipFile(io.BytesIO(archive.content)) as bundle:
        exported_zip = bundle.read("data.json").decode("utf-8")
    expected = 'Min opgave' if tool == 'list_side_tasks' else 'Daglig plan'
    assert model_inputs and expected not in model_inputs[0]
    assert 'Resultatet kan ikke bruges' in model_inputs[0]
    assert 'INTERNAL_SENTINEL' not in model_inputs[0]
    assert 'FOREIGN_' not in model_inputs[0] and 'OWNERLESS_' not in model_inputs[0]
    assert 'registered_tool_card' in response.text and expected in response.text
    assert expected in history.text
    output = response.text + history.text + export.text + exported_zip
    assert 'NATIVE_INTERNAL_SENTINEL' not in output
    assert 'ROUTINE_INTERNAL_SENTINEL' not in output
    assert 'FOREIGN_' not in output and 'OWNERLESS_' not in output


def _canonical_test_token(*, user_id, **kwargs):
    from core.runtime.db_core import connect
    from core.runtime.jarvisx_auth import issue_token
    with connect() as conn:
        row = conn.execute('SELECT id FROM users WHERE user_id=? AND deleted_at IS NULL', (user_id,)).fetchone()
    if not row:
        raise ValueError('test account unavailable')
    return issue_token(user_id=user_id, canonical_generation=int(row[0]), **kwargs)


@pytest.mark.asyncio
@pytest.mark.parametrize('path', ['first_pass', 'followup', 'terminal'])
@pytest.mark.parametrize('marker', ['```', '~~~', '````'])
@pytest.mark.parametrize('prefix', ['', '> '])
@pytest.mark.parametrize('kind', ['html', '{kind}'])
async def test_nested_html_never_persists_unpacked(runtime, monkeypatch, path, marker, prefix, kind):
    sentinel = 'NATIVE_HTML_PRIVATE_SENTINEL'
    surface = prefix + marker + 'jarvis-ui\n' + prefix + json.dumps({'type':'box', 'children':[{'type':kind, 'html':'<script>navigate()</script>' + sentinel}]}) + '\n' + prefix + marker
    def parts(value):
        n = len(value) // 2
        return (value[:n], value[n:])
    def first_pass(**kw):
        if path == 'first_pass':
            for part in parts(surface):
                yield VisibleModelDelta(part)
            yield VisibleModelStreamDone(VisibleModelResult(surface, 10, 5, 0))
        else:
            yield VisibleModelToolCalls([{'id':'a','type':'function','function':{'name':'read_file','arguments':'{"path":"x"}'}}])
            yield VisibleModelStreamDone(VisibleModelResult('', 10, 5, 0))
    def followup(**kw):
        if path == 'terminal' and kw['round_index'] != 903:
            yield FollowupDelta('Done.')
            yield FollowupDone('Done.')
        else:
            for part in parts(surface):
                yield FollowupDelta(part)
            yield FollowupDone(surface)
    monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
    monkeypatch.setattr(vf, 'stream_visible_followup', followup)
    run = vr.VisibleRun(run_id='visible-' + 'f' * 32, session_id='html-test', lane='primary',
                        provider='deepseek', model='visible-model', user_message='task')
    frames = [f async for f in translate_to_v2(vr._stream_visible_run(run), run_id=run.run_id, session_id=run.session_id)]
    stream_text = ''.join(d['delta']['text'] for k, d in map(parse, frames)
                          if k == 'content_block_delta' and d['delta']['type'] == 'text_delta')
    if prefix or kind != 'html':
        assert sentinel not in ''.join(frames)
        assert sentinel not in stream_text
        assert sentinel not in repr(runtime)
    else:
        # Static HTML is supported. Both the text and saved block must carry the server document.
        from core.services.widget_dokument import er_vores_pakning
        text, metadata = runtime[0]
        saved = [b['text'] for b in metadata['blocks'] if b['type'] == 'text' and sentinel in b['text']]
        assert len(saved) == 1
        values = [text, *saved]
        if path != 'terminal' or sentinel in stream_text:
            values.append(stream_text)
        else:
            assert sentinel not in ''.join(frames)
        for value in values:
            node = json.loads(value.split('jarvis-ui', 1)[1].splitlines()[1])
            document = node['children'][0]['html']
            assert value.count(sentinel) == 1
            assert sentinel in document and er_vores_pakning(document)
    assert sum(parse(f)[0] == 'message_stop' for f in frames) == 1


def _call(cid, name, arguments):
    return {'id': cid, 'type': 'function', 'function': {'name': name, 'arguments': arguments}}


async def _run_rounds(monkeypatch, first, followups, *, message='giv mig lidt en status for dag', run_id='r-decl'):
    """Drive (text, calls) rounds through the real loop, lifecycle gate and v2 relay."""
    asked, executed = [], []
    def execute(calls, **kw):
        executed.extend(call['id'] for call in calls)
        return [{'tool_name': call['function']['name'], 'tool_call_id': call['id'], 'status': 'completed',
                 'arguments': {}, 'result_text': 'file contents', 'result': {'ok': True}} for call in calls]
    monkeypatch.setattr('core.services.simple_tool_executor._execute_simple_tool_calls', execute)
    def first_pass(**kw):
        text, calls = first
        yield VisibleModelDelta(text)
        if calls:
            yield VisibleModelToolCalls(calls)
        yield VisibleModelStreamDone(VisibleModelResult(text, 10, 5, 0))
    def followup(**kw):
        if kw['round_index'] == 903:
            yield FollowupDelta('Runtime delivery.')
            yield FollowupDone('Runtime delivery.')
            return
        asked.append(kw)
        text, calls = followups[min(len(asked), len(followups)) - 1]
        yield FollowupDelta(text)
        if calls:
            yield FollowupToolCalls(calls)
        yield FollowupDone(text)
    monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
    monkeypatch.setattr(vf, 'stream_visible_followup', followup)
    monkeypatch.setattr('core.services.visible_delivery_adapters.stream_openai_delivery', followup)
    run_id = f'{run_id}-{uuid4().hex}'
    run = vr.VisibleRun(run_id=run_id, session_id='s-' + run_id, lane='primary',
                        provider='deepseek', model='visible-model', user_message=message)
    frames = [parse(frame) async for frame in translate_to_v2(
        vr._stream_visible_run(run), run_id=run.run_id, session_id=run.session_id)]
    text = ''.join(data['delta']['text'] for kind, data in frames
                   if kind == 'content_block_delta' and data['delta']['type'] == 'text_delta')
    trace = vr.get_last_visible_execution_trace()
    starts = [d for k, d in frames if k == 'system_event' and d['kind'] == 'final_answer_start']
    _run_rounds.frames = [data for _, data in frames]
    return text, executed, asked, trace, starts


M = '[[jarvis:answer]]'


@pytest.mark.asyncio
@pytest.mark.parametrize('opening', [
    'Lad mig hive dagens log frem — jeg kigger i dagbogen.',   # 29/12, run a54a96df
    'Her kommer din status.',                                  # markør uden løftesprog
])
async def test_a_proposed_call_wins_over_the_declaration(runtime, monkeypatch, opening):
    text, executed, asked, trace, starts = await _run_rounds(
        monkeypatch, (M + '\n' + opening, [_call('a', 'read_file', '{"path":"a"}')]), [
            ('Lad mig se resten af dagens dagbog og side-opgaverne, så status bliver komplet.',
             [_call('b', 'read_file', '{"path":"y"}')]),
            (M + 'Dagen i dag: tre ting er landet.', []),
        ])
    assert executed == ['a', 'b'] and len(asked) == 2
    assert trace.get('agentic_loop_terminated_reason') != 'answer-declared-tool-call'
    assert text.count('Dagen i dag') == 1 and len(starts) == 1


@pytest.mark.asyncio
async def test_a_declared_empty_promise_reaches_the_hollow_guard(runtime, monkeypatch):
    monkeypatch.setattr('core.services.hollow_promise_guard.hollow_promise_guard_enabled', lambda: True)
    text, executed, asked, trace, starts = await _run_rounds(
        monkeypatch, ('', [_call('a', 'read_file', '{"path":"a"}')]), [
            (M + 'Status er næsten klar. Nu henter jeg resten.', []),
            ('', [_call('b', 'read_file', '{"path":"y"}')]),
            ('Alt er læst: tre ting er landet.', []),
        ])
    assert executed == ['a', 'b'] and len(asked) == 3
    assert 'tre ting er landet' in text and len(starts) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize('answer', [
    'Lad mig se. Svaret er tre.', 'Jeg har læst filen. Svaret er tre.', 'Lad mig forklare: svaret er tre.',
])
async def test_a_short_declared_answer_is_not_reopened(runtime, monkeypatch, answer):
    monkeypatch.setattr('core.services.hollow_promise_guard.hollow_promise_guard_enabled', lambda: True)
    text, executed, asked, trace, starts = await _run_rounds(
        monkeypatch, ('', [_call('a', 'read_file', '{"path":"a"}')]), [(M + answer, [])])
    assert executed == ['a'] and len(asked) == 1
    assert text.count(answer) == 1 and len(starts) == 1


@pytest.mark.asyncio
async def test_a_closing_call_after_the_answer_runs_without_another_answer_round(runtime, monkeypatch):
    text, executed, asked, trace, starts = await _run_rounds(
        monkeypatch, ('', [_call('a', 'read_file', '{"path":"a"}')]), [
            (M + 'Svaret er tre.', [_call('s', 'suggest_next_task', '{"title":"x"}')]),
            (M + 'Svaret er tre.', []),
        ])
    assert executed == ['a', 's'] and len(asked) == 1
    assert text.count('Svaret er tre.') == 1 and 'Runtime delivery.' not in text and len(starts) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize('second', [
    (M + 'Svaret er tre.', [_call('c', 'read_file', '{"path":"z"}')]),      # samme svar igen
    ('Jeg samler op.', [_call('c', 'read_file', '{"path":"y"}')]),          # samme kald igen
])
async def test_a_repeating_turn_is_still_stopped(runtime, monkeypatch, second):
    """22/12: markør + kald, og derefter det samme igen og igen."""
    text, executed, asked, trace, starts = await _run_rounds(
        monkeypatch, ('', [_call('a', 'read_file', '{"path":"a"}')]), [
            (M + 'Svaret er tre.', [_call('b', 'read_file', '{"path":"y"}')]), second,
        ])
    assert executed == ['a', 'b'] and len(asked) == 2
    assert trace['agentic_loop_terminated_reason'] == 'answer-declared-tool-call'
    assert len(starts) == 1
