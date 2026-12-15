import pytest


@pytest.mark.parametrize('invocation', [
    {'status': 'executed', 'execution_mode': 'native', 'result': {'text': 'PRIVATE_SENTINEL'}},
    {'status': 'error', 'execution_mode': 'native', 'detail': 'PRIVATE_SENTINEL'},
    {'result': {'type': 'workspace-search-read', 'path': 'PRIVATE_SENTINEL', 'query': 'PRIVATE_SENTINEL'}},
])
def test_capability_fallback_does_not_expose_unclassified_results(monkeypatch, invocation):
    from core.services import tool_client_projection, visible_runs_capabilities
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: True)
    result = visible_runs_capabilities._capability_visible_text(capability_id='example', invocation=invocation)
    assert 'PRIVATE_SENTINEL' not in result
    assert result == tool_client_projection.REDACTED_RESULT


def test_capability_fallback_preserves_legacy_when_projection_is_off(monkeypatch):
    from core.services import tool_client_projection, visible_runs_capabilities
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: False)
    result = visible_runs_capabilities._capability_visible_text(
        capability_id='example', invocation={'result': {'text': 'legacy result'}})
    assert 'legacy result' in result


def test_visible_trace_projection_is_deny_by_default_and_off_is_unchanged(monkeypatch):
    from core.services import tool_client_projection as projection
    trace = {'type': 'trace', 'parsed_target_path': 'PRIVATE_SENTINEL', 'unknown': {'nested': 'PRIVATE_SENTINEL'}}
    monkeypatch.setattr(projection, '_enabled', lambda: True)
    assert projection.project_visible_trace(trace) == {'type': 'trace'}
    monkeypatch.setattr(projection, '_enabled', lambda: False)
    assert projection.project_visible_trace(trace) is trace
