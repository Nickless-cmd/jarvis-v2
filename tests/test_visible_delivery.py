import threading
from types import SimpleNamespace

import pytest

from core.services.visible_delivery import DeliveryCommit, DeliveryResult, stream_delivery
from core.services.visible_followup_events import FollowupDelta, FollowupDone, FollowupToolCalls


def run():
    return SimpleNamespace(run_id='r', session_id='s', provider='ollama', model='visible-model',
                           thinking_mode='think', autonomous=False)


@pytest.mark.asyncio
async def test_delivery_requires_runtime_commit_and_does_not_buffer_provider_text():
    release = threading.Event()
    seen = []
    def provider(**kwargs):
        assert kwargs['tool_definitions'] is None
        assert kwargs['provider'] == 'ollama' and kwargs['model'] == 'visible-model'
        yield FollowupDelta('First ')
        assert release.wait(2)
        assert ''.join(seen) == 'First', 'provider advanced before its first token reached the consumer'
        yield FollowupDelta('answer.')
        yield FollowupDone('First answer.')
    commit = DeliveryCommit.close_work(reason='continuation-policy-finished')
    async for item in stream_delivery(run(), commit=commit, base_messages=[], exchanges=[],
                                      provider_stream=provider):
        if isinstance(item, DeliveryResult):
            assert item.text == 'First answer.'
        else:
            seen.append(item.text)
            release.set()
    assert ''.join(seen) == 'First answer.'
    assert len(seen) >= 2


@pytest.mark.asyncio
async def test_delivery_rejects_unexpected_tool_calls_instead_of_reopening_work():
    def provider(**kwargs):
        yield FollowupToolCalls([{'id': 'unexpected', 'name': 'bash'}])
    with pytest.raises(RuntimeError, match='tool'):
        async for _ in stream_delivery(run(), commit=DeliveryCommit.close_work(reason='finished'),
                                        base_messages=[], exchanges=[], provider_stream=provider):
            pass


@pytest.mark.asyncio
async def test_delivery_without_provider_done_fails_and_keeps_the_prefix():
    seen = []
    def provider(**kwargs):
        yield FollowupDelta('Partial delivered text.')
    with pytest.raises(RuntimeError, match='without.*completion'):
        async for item in stream_delivery(run(), commit=DeliveryCommit.close_work(reason='finished'),
                                          base_messages=[], exchanges=[], provider_stream=provider):
            if hasattr(item, 'text'):
                seen.append(item.text)
    assert ''.join(seen) == 'Partial delivered text.'


@pytest.mark.asyncio
async def test_delivery_forwards_a_done_only_suffix_without_replacing_visible_text():
    def provider(**kwargs):
        yield FollowupDelta('Visible prefix. ')
        yield FollowupDone('Visible prefix. Final suffix.')
    seen = []
    async for item in stream_delivery(run(), commit=DeliveryCommit.close_work(reason='finished'),
                                      base_messages=[], exchanges=[], provider_stream=provider):
        if not isinstance(item, DeliveryResult):
            seen.append(item.text)
    assert ''.join(seen) == 'Visible prefix. Final suffix.'


@pytest.mark.asyncio
async def test_delivery_live_and_canonical_text_drop_the_same_tool_echo():
    def provider(**kwargs):
        yield FollowupDelta('[read_file]: internal output\nVisible answer.')
        yield FollowupDone('[read_file]: internal output\nVisible answer.')
    items = [item async for item in stream_delivery(run(),
        commit=DeliveryCommit.close_work(reason='finished'), base_messages=[], exchanges=[], provider_stream=provider)]
    assert items[-1].text == 'Visible answer.'
    assert ''.join(item.text for item in items if not isinstance(item, DeliveryResult)) == 'Visible answer.'


@pytest.mark.asyncio
@pytest.mark.parametrize('reason', ['shutdown', 'pending-tool-intent'])
async def test_recovery_policy_prevents_delivery_commit_before_any_terminal_token(monkeypatch, reason):
    from core.services.visible_delivery import complete_delivery
    from core.services.visible_run_outcome_state import RunOutcomeState
    from core.services.visible_turn_accumulator import TurnAccumulator
    decisions = []
    def settle(**kwargs):
        decisions.append(kwargs)
        return SimpleNamespace(decision=SimpleNamespace(should_continue=True),
            exit_reason=reason, event_name='run_recovery', event_payload={'continuing': True})
    monkeypatch.setattr('core.services.visible_run_segment_exit.afgoer_segment_udfald', settle)
    monkeypatch.setattr('core.runtime.process_lifecycle.lukker_ned', lambda: reason == 'shutdown')
    monkeypatch.setattr('core.services.unfinished_intent.detect_unfinished_intent', lambda text: object())
    outcome = RunOutcomeState()
    frames = [frame async for frame in complete_delivery(run(),
        turn=TurnAccumulator(content_protocol=True), outcome=outcome,
        controller=SimpleNamespace(is_cancelled=lambda: False), work_text='Work remains.', reason='policy-closed')]
    assert outcome.status == 'recovering'
    assert len(decisions) == 1 and decisions[0]['exit_reason'] == reason
    assert frames and all('delivery_committed' not in frame and '"delivery": "terminal"' not in frame for frame in frames)


@pytest.mark.asyncio
async def test_cancellation_before_commit_never_starts_delivery(monkeypatch):
    from core.services.visible_delivery import complete_delivery
    from core.services.visible_run_outcome_state import RunOutcomeState
    from core.services.visible_turn_accumulator import TurnAccumulator
    from core.services.visible_model_types import VisibleModelStreamCancelled
    with pytest.raises(VisibleModelStreamCancelled):
        async for _ in complete_delivery(run(), turn=TurnAccumulator(content_protocol=True),
            outcome=RunOutcomeState(), controller=SimpleNamespace(is_cancelled=lambda: True),
            work_text='Visible partial.', reason='policy-closed'):
            pytest.fail('cancellation emitted a delivery frame')


@pytest.mark.asyncio
@pytest.mark.parametrize('completion', [
    FollowupDone('Visible prefix.', pending_tool_intent=True),
    FollowupDone('Visible prefix.', finish_reason='tool_calls'),
])
async def test_delivery_rejects_unstructured_tool_intent_after_commit(completion):
    def provider(**kwargs):
        yield FollowupDelta('Visible prefix.')
        yield completion
    seen = []
    with pytest.raises(RuntimeError, match='tool'):
        async for item in stream_delivery(run(), commit=DeliveryCommit.close_work(reason='finished'),
                                          base_messages=[], exchanges=[], provider_stream=provider):
            if not isinstance(item, DeliveryResult):
                seen.append(item.text)
    assert ''.join(seen) == 'Visible prefix.'


@pytest.mark.asyncio
async def test_governed_compatible_fallback_delivers_without_activating_more_work_lanes(monkeypatch):
    from core.services import visible_followup as followup
    calls = []
    def transport(self, **kwargs):
        calls.append((self.provider_id, kwargs))
        yield FollowupDelta('Grounded result.')
        yield FollowupDone('Grounded result.')
    monkeypatch.setattr(followup.OpenAICompatFollowupAdapter, 'stream_followup', transport)
    target = run()
    target.provider = 'alibaba'
    items = [item async for item in stream_delivery(target,
        commit=DeliveryCommit.close_work(reason='governed-fallback-work-closed'),
        base_messages=[], exchanges=[])]
    assert items[-1] == DeliveryResult('Grounded result.')
    assert len(calls) == 1 and calls[0][0] == 'alibaba'
    assert calls[0][1]['tool_definitions'] is None and calls[0][1]['tool_choice'] == 'none'
    assert 'alibaba' not in followup.supported_followup_providers()


@pytest.mark.asyncio
@pytest.mark.parametrize('text', [
    '\nAnswer.', '  Answer.', '[[jarvis:answer]] Answer.',
    '[[jarvis:answer]]\nAnswer.', '[decision-signal: note]\n\nAnswer.',
])
@pytest.mark.parametrize('chunk_size', [1, 5, 1000])
async def test_delivery_identical_delta_and_done_keep_identical_normalization(text, chunk_size):
    """Same provider text must not fail solely because streaming preserves leading whitespace."""
    def provider(**kwargs):
        for start in range(0, len(text), chunk_size):
            yield FollowupDelta(text[start:start + chunk_size])
        yield FollowupDone(text)

    items = [item async for item in stream_delivery(
        run(), commit=DeliveryCommit.close_work(reason='finished'),
        base_messages=[], exchanges=[], provider_stream=provider)]
    assert isinstance(items[-1], DeliveryResult)
    streamed = ''.join(item.text for item in items[:-1])
    assert streamed == items[-1].text
    assert streamed.strip() == 'Answer.'


@pytest.mark.asyncio
async def test_delivery_identical_raw_text_survives_chunk_boundary_normalization():
    # A partial internal marker split across deltas makes the streaming scrubber
    # settle its trailing whitespace differently from one-shot normalization.
    text = '2026-12-07T16:19:46Z\n[[jarvis:commentary]][[decision-signal: note]'
    sizes = [9, 2, 11, 10, 8, 4, 10, 3, 8, 1]
    chunks = []
    cursor = 0
    for size in sizes:
        chunks.append(text[cursor:cursor + size])
        cursor += size

    def provider(**kwargs):
        for chunk in chunks:
            yield FollowupDelta(chunk)
        yield FollowupDone(text)

    items = [item async for item in stream_delivery(
        run(), commit=DeliveryCommit.close_work(reason='finished'),
        base_messages=[], exchanges=[], provider_stream=provider,
    )]
    assert isinstance(items[-1], DeliveryResult)
    streamed = ''.join(item.text for item in items[:-1])
    assert items[-1].text == streamed



@pytest.mark.asyncio
@pytest.mark.parametrize('done, expected_error', [
    (FollowupDone('Different answer.'), 'delivery-provider-prefix-mismatch'),
    (FollowupDone('Actual', finish_reason='length'), 'delivery-provider-truncated'),
])
async def test_delivery_normalization_keeps_mismatch_and_truncation_distinct(done, expected_error):
    def provider(**kwargs):
        yield FollowupDelta('Actual answer.')
        yield done

    seen = []
    with pytest.raises(RuntimeError, match=expected_error):
        async for item in stream_delivery(
            run(), commit=DeliveryCommit.close_work(reason='finished'),
            base_messages=[], exchanges=[], provider_stream=provider):
            if hasattr(item, 'text'):
                seen.append(item.text)
    assert ''.join(seen) == 'Actual answer.'


@pytest.mark.asyncio
@pytest.mark.parametrize('case,error', [
    ('no-note', 'provider-empty'),
    ('no-done', 'without-completion'),
    ('truncated', 'truncated'),
    ('filtered', 'provider-empty'),
    ('failed', 'provider-failed'),
    ('tool', 'tool intent'),
    ('cancel', 'cancelled'),
])
async def test_empty_note_never_masks_delivery_failure(case, error):
    from core.services.visible_followup_events import FollowupFailed

    def provider(**kwargs):
        if case == 'failed':
            yield FollowupFailed(903, 'failed', 'failed')
        elif case != 'no-done':
            reason = {'truncated': 'length', 'filtered': 'content_filter', 'tool': 'tool_calls'}
            yield FollowupDone('', finish_reason=reason.get(case, 'stop'))

    with pytest.raises(RuntimeError, match=error):
        async for event in stream_delivery(
            run(), commit=DeliveryCommit.close_work(reason='finished'),
            base_messages=[], exchanges=[], provider_stream=provider,
            empty_fallback='' if case == 'no-note' else 'Reserved note.',
            controller=SimpleNamespace(is_cancelled=lambda: case == 'cancel'),
        ):
            pytest.fail(f'Unexpected delivery event {event!r}')
