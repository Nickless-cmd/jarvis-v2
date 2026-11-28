import json
from contextlib import nullcontext

from core.services.visible_delivery_adapters import stream_openai_delivery
from core.services.visible_followup_events import FollowupDelta, FollowupDone


def test_native_openai_delivery_uses_responses_and_has_no_tools(monkeypatch):
    from core.services import visible_model as vm
    requests = []
    monkeypatch.setattr(vm, '_load_openai_api_key', lambda: 'test-value')
    def open_request(request, **kw):
        requests.append(json.loads(request.data))
        return nullcontext(object())
    monkeypatch.setattr(vm.urllib_request, 'urlopen', open_request)
    monkeypatch.setattr(vm, '_iter_sse_events', lambda *a, **kw: iter([
        {'type': 'response.output_text.delta', 'delta': 'Hello '},
        {'type': 'response.output_text.delta', 'delta': 'there.'},
        {'type': 'response.completed', 'response': {'usage': {'input_tokens': 12, 'output_tokens': 4}}},
    ]))
    costs = []
    monkeypatch.setattr('core.costing.ledger.record_cost', lambda **kw: costs.append(kw))
    events = list(stream_openai_delivery(model='visible-model', base_messages=[{'role':'user','content':'Hi'}],
        exchanges=[], trailing_messages=[{'role':'system','content':'Deliver now'}],
        tool_definitions=None, run_id='r', session_id='s'))
    assert [e.delta for e in events if isinstance(e, FollowupDelta)] == ['Hello ', 'there.']
    assert isinstance(events[-1], FollowupDone)
    assert requests[0]['model'] == 'visible-model'
    assert requests[0]['input'][-1]['content'] == 'Deliver now'
    assert 'tools' not in requests[0]
    assert costs and costs[0]['input_tokens'] == 12


def test_user_lanes_have_followup_without_activating_the_cheap_catalogue():
    from core.services.cheap_provider_catalogue import _OPENAI_COMPATIBLE_PROVIDERS
    from core.services.visible_followup import supported_followup_providers
    assert {'ollama', 'deepseek'} <= set(supported_followup_providers())
    assert _OPENAI_COMPATIBLE_PROVIDERS - set(supported_followup_providers())
