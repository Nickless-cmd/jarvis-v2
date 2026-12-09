from tests.test_prompt_request_capture import armed, records, payload
import pytest
import json


def test_followup_real_transport_body_unchanged_when_armed(armed, monkeypatch):
    from core.services import cheap_provider_runtime as cheap
    from core.services import visible_followup_adapters as adapters
    monkeypatch.setattr(cheap,'_require_credentials',lambda **kw:{'api_key':'fixture-only'})  # pragma: allowlist secret — synthetic fixture
    monkeypatch.setattr(cheap,'provider_runtime_defaults',lambda p:{'base_url':'https://fixture.invalid'})
    monkeypatch.setattr('core.runtime.provider_router.load_provider_router_registry',lambda:{'providers':[]})
    bodies=[]
    class Stop(BaseException): pass
    def intercept(req, **kw):
        bodies.append(req.data)
        raise Stop()
    monkeypatch.setattr(adapters.urllib_request,'urlopen',intercept)
    for rid in ['not-allowed','audit-a']:
        with pytest.raises(Stop):
            list(adapters.OpenAICompatFollowupAdapter(provider_id='deepseek').stream_followup(
                model='deepseek-v4-flash',base_messages=payload()['messages'],exchanges=[],
                tool_definitions=payload()['tools'],run_id=rid))
    assert bodies[0]==bodies[1]
    request=next(r for r in records(armed[1]) if r['kind']=='request')
    assert request['wire_body_utf8'].encode()==bodies[1]

