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
