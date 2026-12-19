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



def test_source_pilot_blocks_actual_adapter_captures_without_touching_existing_files(armed, isolated_runtime, monkeypatch, tmp_path):
    from core.runtime import db_core
    from core.services import cheap_provider_runtime as cheap
    from core.services import prompt_dump, prompt_request_capture as capture
    from core.services import visible_followup_adapters as adapters
    monkeypatch.setattr(cheap, '_require_credentials', lambda **kw: {'api_key': 'fixture-only'})
    monkeypatch.setattr(cheap, 'provider_runtime_defaults', lambda p: {'base_url': 'https://fixture.invalid'})
    monkeypatch.setattr('core.runtime.provider_router.load_provider_router_registry', lambda: {'providers': []})
    dump = tmp_path / 'legacy-dump'
    dump.mkdir()
    (dump / 'latest.json').write_text('KEEP_LATEST')
    (dump / 'prev.json').write_text('KEEP_PREVIOUS')
    monkeypatch.setattr(prompt_dump, '_DUMP_DIR', str(dump))
    monkeypatch.setattr(prompt_dump, 'is_armed', lambda: True)
    db_core.set_runtime_state_value('routine_classified_source_pilot', False)
    existing = capture.capture_request(payload(), provider='deepseek', phase='followup',
                                       encoding='httpx-json', run_id='audit-a')
    assert existing is not None
    before = {p.name: p.read_bytes() for p in armed[1].iterdir()}
    db_core.set_runtime_state_value('routine_classified_source_pilot', True)
    bodies = []
    class Stop(BaseException):
        pass
    def intercept(req, **kw):
        bodies.append(req.data)
        raise Stop()
    monkeypatch.setattr(adapters.urllib_request, 'urlopen', intercept)
    body = payload()
    body['messages'][1]['content'] = 'SENSITIVE_SOURCE_SENTINEL'
    with pytest.raises(Stop):
        list(adapters.OpenAICompatFollowupAdapter(provider_id='deepseek').stream_followup(
            model='deepseek-v4-flash', base_messages=body['messages'], exchanges=[],
            tool_definitions=body['tools'], run_id='audit-a'))
    assert b'SENSITIVE_SOURCE_SENTINEL' in bodies[0]
    capture.capture_result(existing, usage={'response': 'SENSITIVE_SOURCE_SENTINEL'})
    assert {p.name: p.read_bytes() for p in armed[1].iterdir()} == before
    assert (dump / 'latest.json').read_text() == 'KEEP_LATEST'
    assert (dump / 'prev.json').read_text() == 'KEEP_PREVIOUS'
