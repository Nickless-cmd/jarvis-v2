"""Synthetic terminal-result regressions; no CLI/provider invocation."""
import json

import pytest

from core.services.agent_cli_backend import CliBackendError, _claude_parse


@pytest.mark.parametrize('subtype', [
    'error_max_turns', 'error_during_execution', 'error_max_budget_usd',
    'error_max_structured_output_retries',
])
@pytest.mark.parametrize('stream', [False, True])
@pytest.mark.parametrize('flag', [None, False, True])
def test_error_subtype_cannot_become_delivery(subtype, stream, flag):
    result = {'type': 'result', 'subtype': subtype, 'errors': ['Synthetic terminal limit']}
    if flag is not None:
        result['is_error'] = flag
    # Stream path previously promoted earlier assistant text to final delivery.
    raw = json.dumps(result)
    if stream:
        raw = json.dumps({'type': 'assistant', 'message': {'content': [
            {'type': 'text', 'text': 'I have only done the first requirement'}]}}) + '\n' + raw
    with pytest.raises(CliBackendError) as caught:
        _claude_parse(raw)
    assert subtype in str(caught.value)
    assert 'Synthetic terminal limit' in str(caught.value)


def test_recovered_tool_failure_does_not_override_successful_terminal():
    events = [
        {'type': 'user', 'message': {'content': [{'type': 'tool_result',
         'tool_use_id': 'first', 'is_error': True, 'content': 'intermediate failure'}]}},
        {'type': 'result', 'subtype': 'success', 'is_error': False, 'result': 'repaired'},
    ]
    assert _claude_parse('\n'.join(map(json.dumps, events)))['text'] == 'repaired'


def test_legacy_result_without_subtype_remains_supported():
    assert _claude_parse(json.dumps({'result': 'legacy delivery'}))['text'] == 'legacy delivery'


def test_success_subtype_does_not_hide_error_flag():
    with pytest.raises(CliBackendError):
        _claude_parse(json.dumps({'type': 'result', 'subtype': 'success',
                                 'is_error': True, 'result': 'API failure'}))
