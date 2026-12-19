from __future__ import annotations

import copy
import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from core.services import prompt_capture_store as store
from core.services import prompt_request_capture as capture
from core.services.run_autonomy_context import run_identity_scope


@pytest.fixture
def armed(tmp_path, monkeypatch):
    config = tmp_path / 'capture.json'
    root = tmp_path / 'captures'
    config.write_text(json.dumps({'enabled': True, 'run_ids': ['audit-a', 'audit-b'],
        'expires_at': (datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()}))
    config.chmod(0o600)
    monkeypatch.setattr(store, '_paths', lambda: (config, root))
    monkeypatch.setattr(capture, 'source_provenance', lambda: {'disk_revision': 'fixture'})
    return config, root


def records(root, suffix='raw'):
    return [json.loads(p.read_text()) for p in root.glob('*.'+suffix+'.json')]


def payload():
    return {'model': 'deepseek-v4-flash', 'messages': [
        {'role': 'system', 'content': 'Stable æøå'},
        {'role': 'user', 'content': 'fixture'}], 'stream': True,
        'tools': [{'type': 'function', 'function': {'name':'fixture', 'parameters': {'type':'object'}}}],
        'thinking': {'type':'enabled'}, 'max_tokens': 100}


def test_wire_bytes_input_immutability_private_storage_and_redaction(armed):
    _, root = armed
    body = payload()
    secret = 'sk-' + 'a1' * 20  # pragma: allowlist secret — synthetic fixture or public revision hash
    body['messages'][1]['content'] = 'fixture\n'+secret
    before = copy.deepcopy(body)
    with run_identity_scope('audit-a'):
        token = capture.capture_request(body, provider='deepseek', phase='first-pass', encoding='httpx-json')
    assert token is not None
    assert body == before
    raw = records(root)[0]
    assert raw['wire_body_utf8'].encode() == httpx.Request('POST','https://fixture.invalid',json=body).content
    assert raw['wire_sha256'] == store.digest(raw['wire_body_utf8'].encode())
    review = records(root, 'review')[0]
    assert secret not in json.dumps(review)
    assert 'wire_body_utf8' not in review
    assert review['redacted_payload_sha256'] == store.digest(store.encoded(review['payload']))
    assert root.stat().st_mode & 0o777 == 0o700
    assert all(p.stat().st_mode & 0o777 == 0o600 for p in root.iterdir())


@pytest.mark.parametrize('change', ['disabled', 'expired', 'wrong-run', 'wildcard', 'public-config', 'malformed'])
def test_grant_fail_closed(armed, change):
    config, root = armed
    data = json.loads(config.read_text())
    if change == 'disabled': data['enabled'] = False
    if change == 'expired': data['expires_at'] = '2000-01-01T00:00:00+00:00'
    if change == 'wrong-run': data['run_ids'] = ['other']
    if change == 'wildcard': data['run_ids'] = ['*', 'audit-a']
    config.write_text('broken' if change == 'malformed' else json.dumps(data))
    if change == 'public-config': config.chmod(0o644)
    assert capture.capture_request(payload(), provider='deepseek', phase='first-pass', encoding='httpx-json', run_id='audit-a') is None
    assert not root.exists()


def test_no_run_cannot_inherit_global_sentinel(armed, monkeypatch):
    from core.services import prompt_dump
    monkeypatch.setattr(prompt_dump, 'is_armed', lambda: True)
    with run_identity_scope(''):
        assert capture.capture_request(payload(),provider='deepseek',phase='first-pass',encoding='httpx-json') is None
    assert not armed[1].exists()


def test_symlink_and_public_directory_refused(armed, tmp_path):
    _, root = armed
    target=tmp_path/'target';target.mkdir()
    root.symlink_to(target, target_is_directory=True)
    assert store.write_record('audit-a','test',{}) is None
    assert not list(target.iterdir())
    root.unlink();root.mkdir(mode=0o755)
    assert store.write_record('audit-a','test',{}) is None
    assert not list(root.iterdir())


def test_concurrent_exact_quota_and_run_attribution(armed):
    config, root = armed
    data=json.loads(config.read_text());data['max_records']=5;config.write_text(json.dumps(data))
    def write(i):
        with run_identity_scope('audit-a' if i%2 else 'audit-b'):
            return capture.capture_request(payload(),provider='deepseek',phase='first-pass',encoding='httpx-json')
    with ThreadPoolExecutor(max_workers=8) as pool:
        tokens=list(pool.map(write,range(20)))
    assert sum(t is not None for t in tokens)==5
    assert len(records(root))==5
    assert len(records(root,'review'))==5
    assert {r['run_id'] for r in records(root)} <= {'audit-a','audit-b'}


def test_redaction_failure_does_not_store_or_mutate(armed, monkeypatch):
    body=payload();before=copy.deepcopy(body)
    def fail(_): raise RuntimeError('redaction unavailable')
    monkeypatch.setattr(store,'redact_review',fail)
    assert capture.capture_request(body,provider='deepseek',phase='first-pass',encoding='httpx-json',run_id='audit-a') is None
    assert body==before and not armed[1].exists()


def test_usage_correlates_to_exact_capture(armed):
    token=capture.capture_request({},provider='deepseek',phase='followup',encoding='urllib-json',
        wire_body=json.dumps(payload()).encode(),run_id='audit-a',round_index=2)
    assert token
    capture.capture_result(token,usage={'prompt_cache_hit_tokens':128,'prompt_cache_miss_tokens':64},observed_model='observed',first_event_ms=15)
    result=next(r for r in records(armed[1]) if r['kind']=='result')
    assert result['request_capture_id']==token.id
    assert result['usage']['prompt_cache_miss_tokens']==64
    assert result['observed_model']=='observed' and result['first_event_ms']==15


def test_exact_utf8_diff_and_credential_keys():
    assert capture.compare_wire('øx'.encode(),'øy'.encode())['first_differing_byte']==2
    assert capture.compare_wire(b'abc',b'abcd')['common_prefix_bytes']==3
    assert capture.compare_wire(b'abc',b'abc')['first_differing_byte'] is None
    assert store.redact_review({'password':'arbitrary-value'})['password']=='[redacted]'  # pragma: allowlist secret — synthetic fixture or public revision hash


def test_firstpass_real_transport_body_unchanged_when_armed(armed, monkeypatch):
    from core.services import cheap_provider_runtime as cheap
    from core.services import cheap_provider_runtime_streaming as stream
    monkeypatch.setattr(cheap,'_require_credentials',lambda **kw:{'api_key':'fixture-only'})  # pragma: allowlist secret — synthetic fixture or public revision hash
    bodies=[]
    class Stop(BaseException): pass
    def intercept(method, url, **kwargs):
        bodies.append(httpx.Request(method,url,json=kwargs['json']).content)
        raise Stop()
    monkeypatch.setattr(stream.httpx,'stream',intercept)
    for rid in ['not-allowed','audit-a']:
        with run_identity_scope(rid), pytest.raises(Stop):
            list(stream._iter_openai_compatible_chat_events(provider='deepseek',model='deepseek-v4-flash',
                auth_profile='fixture',base_url='https://fixture.invalid',messages=payload()['messages'],tools=payload()['tools']))
    assert bodies[0]==bodies[1]
    request=next(r for r in records(armed[1]) if r['kind']=='request')
    assert request['wire_body_utf8'].encode()==bodies[1]






def test_source_pilot_switch_serializes_with_capture_write(armed, isolated_runtime, monkeypatch):
    import threading
    from concurrent.futures import TimeoutError
    from core.runtime import db_core
    db_core.set_runtime_state_value('routine_classified_source_pilot', False)
    started, release = threading.Event(), threading.Event()
    original_write = store._write
    def pause_write(directory, name, data):
        if not started.is_set():
            started.set()
            assert release.wait(5)
        return original_write(directory, name, data)
    monkeypatch.setattr(store, '_write', pause_write)
    with ThreadPoolExecutor(max_workers=2) as pool:
        writing = pool.submit(capture.capture_request, payload(), provider='deepseek',
                              phase='followup', encoding='httpx-json', run_id='audit-a')
        assert started.wait(5)
        switch = pool.submit(db_core.set_runtime_state_value, 'routine_classified_source_pilot', True)
        try:
            with pytest.raises(TimeoutError):
                switch.result(timeout=0.1)
        finally:
            release.set()
        assert writing.result(timeout=5) is not None
        switch.result(timeout=5)
    before = {p.name: p.read_bytes() for p in armed[1].iterdir()}
    assert capture.capture_request(payload(), provider='deepseek', phase='followup',
                                   encoding='httpx-json', run_id='audit-a') is None
    assert {p.name: p.read_bytes() for p in armed[1].iterdir()} == before


def test_source_pilot_malformed_flag_denies_capture_without_files(armed, isolated_runtime):
    from core.runtime import db_core
    db_core.set_runtime_state_value('routine_classified_source_pilot', 'invalid')
    assert capture.capture_request(payload(), provider='deepseek', phase='followup',
                                   encoding='httpx-json', run_id='audit-a') is None
    assert not armed[1].exists()


def test_scoped_model_followup_never_captures_after_flag_is_switched_off(armed, isolated_runtime, monkeypatch):
    from core.runtime import db_core
    from core.services import cheap_provider_runtime, visible_followup_adapters
    from core.services.routine_classified_provider_scope import private_provider_call
    db_core.set_runtime_state_value('routine_classified_source_pilot', False)
    monkeypatch.setattr(cheap_provider_runtime, '_require_credentials', lambda **kw: {'api_key': 'fixture-only'})
    monkeypatch.setattr(cheap_provider_runtime, 'provider_runtime_defaults', lambda p: {'base_url': 'https://fixture.invalid'})
    monkeypatch.setattr('core.runtime.provider_router.load_provider_router_registry', lambda: {'providers': []})
    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def __iter__(self): return iter([b'data: {"choices":[{"delta":{"content":"ok"}}]}\n', b'\n', b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n', b'\n', b'data: [DONE]\n', b'\n'])
    monkeypatch.setattr(visible_followup_adapters.urllib_request, 'urlopen', lambda *args, **kwargs: Response())
    token = private_provider_call.set(True)
    try:
        adapter = visible_followup_adapters.OpenAICompatFollowupAdapter(provider_id='deepseek')
        events = list(adapter.stream_followup(model='deepseek-v4-flash', base_messages=[{'role':'user','content':'PRIVATE_MODEL_INPUT_SENTINEL'}], exchanges=[], run_id='audit-a'))
        assert events
    finally:
        private_provider_call.reset(token)
    assert not armed[1].exists()


def test_scoped_model_followup_does_not_retry_after_exhaustion(armed, isolated_runtime, monkeypatch):
    from core.services import cheap_provider_runtime, visible_followup_adapters
    from core.services.routine_classified_provider_scope import private_provider_call
    monkeypatch.setattr(cheap_provider_runtime, '_require_credentials', lambda **kw: {'api_key': 'fixture-only'})
    monkeypatch.setattr(cheap_provider_runtime, 'provider_runtime_defaults', lambda p: {'base_url': 'https://fixture.invalid'})
    monkeypatch.setattr('core.runtime.provider_router.load_provider_router_registry', lambda: {'providers': []})
    calls = []
    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def __iter__(self): return iter([b'data: {"choices":[{"delta":{"reasoning_content":"thinking"}}]}\n', b'\n', b'data: {"choices":[{"delta":{},"finish_reason":"length"}]}\n', b'\n', b'data: [DONE]\n', b'\n'])
    def urlopen(*args, **kwargs):
        calls.append(1)
        return Response()
    monkeypatch.setattr(visible_followup_adapters.urllib_request, 'urlopen', urlopen)
    token = private_provider_call.set(True)
    try:
        adapter = visible_followup_adapters.OpenAICompatFollowupAdapter(provider_id='deepseek')
        list(adapter.stream_followup(model='deepseek-v4-flash', base_messages=[{'role':'user','content':'private'}], exchanges=[], run_id='audit-a'))
    finally:
        private_provider_call.reset(token)
    assert len(calls) == 1
