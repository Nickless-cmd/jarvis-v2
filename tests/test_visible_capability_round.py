import json
from types import SimpleNamespace

import pytest


@pytest.mark.asyncio
async def test_capability_round_owns_unique_calls_before_results_and_settles_before_synthesis(monkeypatch):
    from core.services import visible_runs as runtime
    from core.services.visible_capability_round import stream_capability_round
    from core.services.visible_turn_accumulator import TurnAccumulator
    monkeypatch.setattr(runtime, '_planned_visible_capability_steps', lambda run, **kw: [
        {'action': 'read', 'detail': 'Reading', 'status': 'running'} for _ in kw['all_capabilities']])
    monkeypatch.setattr(runtime, '_execute_visible_capability_entries', lambda run, **kw: (
        [{'capability_id': 'read', 'result_text': 'result', 'status': 'executed'}], True,
        [{'type': 'capability', 'capability_id': 'read', 'result_text': 'result', 'status': 'executed'}]))
    turn = TurnAccumulator(content_protocol=True)
    run = SimpleNamespace(run_id='r')
    result = {}
    frames = [frame async for frame in stream_capability_round(run,
        entries=[{'capability_id': 'read', 'arguments': {}}], offset=100, turn=turn, out=result)]
    data = [json.loads(frame.split('data: ')[1]) for frame in frames]
    assert data[0]['tool_id'] == data[1]['tool_use_id'] == data[2]['tool_use_ids'][0]
    assert result['executed'] is True
    first = turn.build_blocks('')
    assert first[0]['id'] == data[0]['tool_id']
    assert first[1]['tool_use_id'] == first[0]['id']
    later = [frame async for frame in stream_capability_round(run,
        entries=[{'capability_id': 'read', 'arguments': {}}], offset=200, turn=turn, out={})]
    assert json.loads(later[0].split('data: ')[1])['tool_id'] != first[0]['id']
