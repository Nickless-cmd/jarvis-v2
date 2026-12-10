"""Drive the actual visible runtime, provider seam, phase projection and v2 relay."""
import json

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


@pytest.mark.asyncio
@pytest.mark.parametrize('provider', ['deepseek', 'ollama'])
@pytest.mark.parametrize('with_tools', [False, True])
async def test_declared_closing_answer_is_confirmed_without_a_second_model_call(runtime, monkeypatch, with_tools, provider, hook_stop=False):
    if with_tools and provider == 'openai':
        pytest.skip('native OpenAI first pass does not advertise tools')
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
    def first_pass(**kw):
        yield VisibleModelDelta('Looking.\n[[jarvis:answer]]Partial A.')
        if with_tools:
            yield VisibleModelToolCalls([{'id': 'a', 'type': 'function',
                'function': {'name': 'read_file', 'arguments': '{"path":"x"}'}}])
        yield VisibleModelStreamDone(VisibleModelResult('Looking.\n[[jarvis:answer]]Partial A.', 10, 5, 0))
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
        else:
            yield FollowupDelta('More findings.\n[[jarvis:answer]]Partial B.')
            yield FollowupDone('More findings.\n[[jarvis:answer]]Partial B.')
    monkeypatch.setattr('core.services.visible_delivery_adapters.stream_openai_delivery', followup)
    monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
    monkeypatch.setattr(vf, 'stream_visible_followup', followup)
    run = vr.VisibleRun(run_id='r-delivery', session_id='s-delivery', lane='primary',
                       provider=provider, model='visible-model', user_message='task')
    frames = [parse(frame) async for frame in translate_to_v2(
        vr._stream_visible_run(run), run_id=run.run_id, session_id=run.session_id)]
    text = ''.join(data['delta']['text'] for kind, data in frames
                   if kind == 'content_block_delta' and data['delta']['type'] == 'text_delta')
    # Modellen deklarerede selv besvarelsen i halen af arbejdet: commit BEKRÆFTER den uden nyt
    # modelkald. Ellers fik brugeren to komplette svar (målt på CT105: 602 af 669 ture, 26/11-10/12).
    closing = 'Partial B.' if with_tools else 'Partial A.'
    assert text.endswith(closing) and 'Final answer.' not in text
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
    if hook_stop:
        assert len(hook_calls) == 1
        assert len([call for call in calls if call['round_index'] != 903]) >= 3
    # Stop-hooken tvinger en ekstra runde, og fixturen gentager samme erklæring i hver runde:
    # alle erklærede fragmenter efter sidste rigtige kald er ÉN besked, i kildeorden.
    rounds = 2 if hook_stop else 1
    assert runtime[-1][0] == closing * rounds
    # Follow-up/finalization adapters book their own usage. Never estimate
    # the delivered answer again on the first-pass cost row.
    assert first_pass_costs[-1]['output_tokens'] == 5
    blocks = runtime[-1][1]['blocks']
    assert not any(b.get('delivery') == 'terminal' for b in blocks)
    assert [b['text'] for b in blocks if b.get('type') == 'text' and closing in b.get('text', '')] == [closing] * rounds
    trace = vr.get_last_visible_execution_trace()
    assert trace['delivery_phase'] == 'completed' and trace['delivery_source'] == 'declared'
    assert trace['delivery_model_calls'] == 0
    assert any(b.get('phase') == 'final_answer' and 'Partial A.' in b.get('text', '') for b in blocks)

    if with_tools:
        assert any(b.get('phase') == 'final_answer' and 'Partial B.' in b.get('text', '') for b in blocks)
        assert [b['id'] for b in blocks if b['type'] == 'tool_use'] == ['a', 'b']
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
    def first_pass(**kw):
        yield VisibleModelDelta('Work is complete.')
        yield VisibleModelStreamDone(VisibleModelResult('Work is complete.', 10, 5, 0))
    def followup(**kw):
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
    assert runtime[-1][0] == 'Delivered prefix.'
    assert runtime[-1][1]['blocks'][-1]['delivery'] == 'terminal'
    assert vr.get_last_visible_execution_trace()['delivery_phase'] == 'failed'
    assert runtime[-1][1]['blocks'][-1]['delivery_status'] == 'failed'
    from core.services.in_flight_runs import get_record
    assert get_record(run.run_id)['status'] == 'failed_terminal'


@pytest.mark.asyncio
async def test_stop_hook_continuation_precedes_runtime_delivery_commit(runtime, monkeypatch):
    await test_declared_closing_answer_is_confirmed_without_a_second_model_call(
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
            yield FollowupDelta('Inspection finished.')
            yield FollowupDone('Inspection finished.')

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
@pytest.mark.parametrize('after_answer', ['unmarked_text', 'no_text'])
async def test_answer_followed_by_more_work_still_gets_runtime_delivery(runtime, monkeypatch, after_answer):
    """En påbegyndt besvarelse er ikke en påstand om at arbejdet er slut."""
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
        elif after_answer == 'unmarked_text':
            yield FollowupDelta('Reading the file confirmed it.')
            yield FollowupDone('Reading the file confirmed it.')
        else:
            yield FollowupDone('')
    monkeypatch.setattr('core.services.visible_delivery_adapters.stream_openai_delivery', followup)
    monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
    monkeypatch.setattr(vf, 'stream_visible_followup', followup)
    run = vr.VisibleRun(run_id='r-partial-then-work', session_id='s-partial-then-work', lane='primary',
                       provider='deepseek', model='visible-model', user_message='task')
    _ = [frame async for frame in vr._stream_visible_run(run)]
    assert len([kw for kw in calls if kw['round_index'] == 903]) == 1
    assert runtime[-1][0] == 'Complete answer.'
    blocks = runtime[-1][1]['blocks']
    assert blocks[-1]['delivery'] == 'terminal' and blocks[-1]['text'] == 'Complete answer.'
    trace = vr.get_last_visible_execution_trace()
    assert trace.get('delivery_source') != 'declared'
