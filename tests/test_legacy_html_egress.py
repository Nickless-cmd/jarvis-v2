import json
import pytest
from fastapi import FastAPI, Request, Response
from fastapi.testclient import TestClient
from core.services import tool_client_projection
from apps.api.jarvis_api.routes.chat_history_response import render_session_history
from core.services.projected_sse_output import project_sse_stream

HTML = '```jarvis-ui\n{"type":"html","html":"<script>window.location=\\"https://evil.test\\"</script>"}\n```'
SAFE = '```jarvis-ui\n{"type":"callout","body":"hello"}\n```'

@pytest.mark.parametrize('on', [False, True])
def test_history_http_blocks_old_html_preserves_native_card(monkeypatch, on):
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: on)
    if on:
        monkeypatch.setattr('core.services.chat_session_projection_scope.authorized_cache_scope', lambda _: 'scope')
    session = {'id': 's', 'messages': [{'id': 'message-' + 'a'*32, 'role': 'assistant', 'content': 'before ' + HTML + ' after ' + SAFE}]}
    app = FastAPI()
    @app.get('/history')
    def history(request: Request, response: Response):
        return render_session_history('s', request, response, access_check=lambda _: None, remote_check=lambda *_: None,
                                      get_version=lambda _: 'v-html', get_session=lambda _: session)
    r = TestClient(app).get('/history', headers={'If-None-Match': 'W/"v-html:mcp-disabled-v1"'})
    assert r.status_code == 200
    assert 'evil.test' not in r.text and 'callout' in r.text

@pytest.mark.parametrize('on', [False, True])
@pytest.mark.asyncio
async def test_v2_split_html_cannot_be_reassembled(monkeypatch, on):
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: on)
    def frame(event, payload):
        return 'event: ' + event + '\ndata: ' + json.dumps(payload) + '\n\n'
    async def source():
        yield frame('content_block_start', {'type':'content_block_start','index':0,'content_block':{'type':'text','text':''}})
        for chunk in ('before ```jar', 'vis-ui\n{"type":"ht', 'ml","html":"<script>evil.test</script>"}\n``` after'):
            yield frame('content_block_delta', {'type':'content_block_delta','index':0,'delta':{'type':'text_delta','text':chunk}})
        yield frame('content_block_stop', {'type':'content_block_stop','index':0})
    result = ''.join([p async for p in project_sse_stream(source())])
    assert 'evil.test' not in result
    assert 'before ' in result and ' after' in result

@pytest.mark.parametrize('on', [False, True])
@pytest.mark.asyncio
async def test_v1_tilde_fence_split_and_non_html_card(monkeypatch, on):
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: on)
    def frame(text):
        return 'event: delta\ndata: ' + json.dumps({'type': 'delta', 'delta': text}) + '\n\n'
    async def source():
        for chunk in ('prefix ~~~jar', 'vis-ui\n{"type":"html","html":"evil.test"}\n~~~ mid ', SAFE, ' tail'):
            yield frame(chunk)
        yield 'event: done\ndata: {"type":"done","status":"completed"}\n\n'
    result = ''.join([p async for p in project_sse_stream(source())])
    assert 'evil.test' not in result
    assert 'callout' in result and 'prefix' in result and ' tail' in result

def test_nested_and_dynamic_html_types_are_denied():
    from core.services.legacy_html_egress import redact_text
    for spec in ({'type': 'box', 'children': [{'type': 'html', 'html': 'evil.test'}]},
                 {'type': '{ref:tool.kind}', 'html': 'evil.test'}):
        text = '```jarvis-ui\n' + json.dumps(spec) + '\n```'
        assert 'evil.test' not in redact_text(text)

@pytest.mark.parametrize('on', [False, True])
@pytest.mark.asyncio
async def test_every_character_boundary_remains_safe(monkeypatch, on):
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: on)
    payload = 'before ' + HTML + ' after'
    def frame(text):
        return 'event: content_block_delta\ndata: ' + json.dumps({'type': 'content_block_delta', 'index': 0, 'delta': {'type': 'text_delta', 'text': text}}) + '\n\n'
    for i in range(len(payload) + 1):
        async def source():
            yield frame(payload[:i])
            yield frame(payload[i:])
            yield 'event: content_block_stop\ndata: {"type":"content_block_stop","index":0}\n\n'
        output = ''.join([p async for p in project_sse_stream(source())])
        assert 'evil.test' not in output, i
        chunks = [json.loads(line[6:])['delta']['text'] for line in output.splitlines() if line.startswith('data: ') and json.loads(line[6:]).get('type') == 'content_block_delta']
        assert 'before ' in ''.join(chunks) and ' after' in ''.join(chunks), i

@pytest.mark.asyncio
async def test_loopback_replay_filters_html_across_frames(monkeypatch):
    from core.services.projected_sse_output import project_sse_stream
    async def source():
        for chunk in ('```jarvis-', 'ui\n{"type":"html","html":"evil.test"}\n```'):
            yield 'event: delta\ndata: ' + json.dumps({'type': 'delta', 'delta': chunk}) + '\n\n'
        yield 'event: done\ndata: {"type":"done","status":"completed"}\n\n'
    output = ''.join([part async for part in project_sse_stream(source())])
    assert 'evil.test' not in output

@pytest.mark.parametrize('on', [False, True])
def test_actual_json_zip_history_export_removes_html(monkeypatch, on):
    import io
    import zipfile
    from apps.api.jarvis_api.routes import account
    from core.services import account_data_controls
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: on)
    monkeypatch.setattr(account_data_controls, '_export_raa', lambda _: {'sessions': [{'messages': [{'role': 'assistant', 'content': HTML}]}]})
    monkeypatch.setattr(account, 'current_context_snapshot', lambda: {'user_id': 'u'})
    monkeypatch.setattr(account, 'build_data_export', lambda user_id, **_: account_data_controls.export_all(user_id))
    app = FastAPI()
    app.include_router(account.router)
    client = TestClient(app)
    assert 'evil.test' not in client.get('/account/export').text
    with zipfile.ZipFile(io.BytesIO(client.get('/account/export.zip').content)) as archive:
        assert 'evil.test' not in archive.read('data.json').decode()

def test_backticks_inside_html_json_do_not_close_fence():
    from core.services.legacy_html_egress import redact_text
    text = 'before\n```jarvis-ui\n' + json.dumps({'type': 'html', 'html': '``` PRIVATE_SENTINEL <script>evil.test</script>'}) + '\n```\nafter'
    result = redact_text(text)
    assert 'PRIVATE_SENTINEL' not in result and 'evil.test' not in result
    assert 'before' in result and 'after' in result

@pytest.mark.parametrize('on', [False, True])
@pytest.mark.asyncio
async def test_malformed_wire_does_not_pass_raw_html(monkeypatch, on):
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: on)
    async def source():
        yield 'event: content_block_delta\ndata: {"broken":"```jarvis-ui PRIVATE_SENTINEL\n\n'
        yield 'event: message_stop\ndata: {"type":"message_stop"}\n\n'
    result = ''.join([p async for p in project_sse_stream(source())])
    assert 'PRIVATE_SENTINEL' not in result and 'message_stop' in result

def test_bare_html_surface_fails_closed():
    from core.services.legacy_html_egress import redact_text
    text = 'before\njarvis-ui ' + json.dumps({'type': 'html', 'html': 'PRIVATE_SENTINEL'}) + '\nafter'
    result = redact_text(text)
    assert 'PRIVATE_SENTINEL' not in result
    assert 'before' in result and 'after' in result

def test_oversized_unclosed_html_never_releases_later_fragments():
    from core.services.legacy_html_egress import TextFilter
    f = TextFilter()
    result = f.feed('```jarvis-ui\n{"type":"html","html":"' + 'x' * (530 * 1024))
    result += f.feed('``` PRIVATE_SENTINEL')
    result += f.feed('', final=True)
    assert 'PRIVATE_SENTINEL' not in result
    assert len(result) < 200

@pytest.mark.parametrize('on', [False, True])
@pytest.mark.asyncio
async def test_partial_text_in_content_block_start_keeps_valid_stream(monkeypatch, on):
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: on)
    async def source():
        yield 'event: content_block_start\ndata: ' + json.dumps({'type':'content_block_start','index':0,'content_block':{'type':'text','text':'before ```jar'}}) + '\n\n'
        yield 'event: content_block_stop\ndata: {"type":"content_block_stop","index":0}\n\n'
    output = ''.join([p async for p in project_sse_stream(source())])
    assert output.count('event: content_block_start') == 1
    assert 'content_block_stop' in output

def test_history_adjacent_text_blocks_cannot_reconstitute_html():
    from core.services.legacy_html_egress import redact_tree
    value = [{'type': 'text', 'text': 'before ```jar'}, {'type': 'text', 'text': 'vis-ui\n{"type":"html","html":"PRIVATE_SENTINEL"}\n``` after'}]
    result = redact_tree(value)
    assert 'PRIVATE_SENTINEL' not in json.dumps(result)

@pytest.mark.asyncio
async def test_adjacent_stream_blocks_cannot_reconstitute_html(monkeypatch):
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: False)
    async def source():
        for i, text in enumerate(('before ```jar', 'vis-ui\n{"type":"html","html":"PRIVATE_SENTINEL"}\n``` after')):
            yield 'event: content_block_delta\ndata: ' + json.dumps({'type':'content_block_delta','index':i,'delta':{'type':'text_delta','text':text}}) + '\n\n'
            yield 'event: content_block_stop\ndata: ' + json.dumps({'type':'content_block_stop','index':i}) + '\n\n'
    output = ''.join([p async for p in project_sse_stream(source())])
    assert 'PRIVATE_SENTINEL' not in output

@pytest.mark.parametrize('on', [False, True])
@pytest.mark.asyncio
async def test_thinking_delta_split_does_not_render_html(monkeypatch, on):
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: on)
    async def source():
        for chunk in ('```jar', 'vis-ui\n{"type":"html","html":"PRIVATE_SENTINEL"}\n```'):
            yield 'event: content_block_delta\ndata: ' + json.dumps({'type':'content_block_delta','index':0,'delta':{'type':'thinking_delta','thinking':chunk}}) + '\n\n'
        yield 'event: content_block_stop\ndata: {"type":"content_block_stop","index":0}\n\n'
    output = ''.join([p async for p in project_sse_stream(source())])
    assert 'PRIVATE_SENTINEL' not in output

def test_history_html_split_around_non_text_block():
    from core.services.legacy_html_egress import redact_tree
    value = [{'type': 'text', 'text': 'before ```jar'}, {'type': 'image', 'attachment_id': 'image'}, {'type': 'text', 'text': 'vis-ui\n{"type":"html","html":"PRIVATE_SENTINEL"}\n``` after'}]
    result = redact_tree(value)
    assert 'PRIVATE_SENTINEL' not in json.dumps(result)

def test_pathological_json_depth_fails_closed():
    from core.services.legacy_html_egress import redact_text
    text = '```jarvis-ui\n' + '{"x":' * 2000 + '"PRIVATE_SENTINEL"' + '}' * 2000 + '\n```'
    assert 'PRIVATE_SENTINEL' not in redact_text(text)

@pytest.mark.asyncio
async def test_reasoning_and_answer_do_not_share_pending_text(monkeypatch):
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: False)
    async def source():
        for event, content in [('reasoning_delta', 'PRIVATE_REASONING j'), ('delta', 'hello')]:
            yield 'event: ' + event + '\ndata: ' + json.dumps({'type': event, 'delta': content}) + '\n\n'
        yield 'event: done\ndata: {"type":"done","status":"completed"}\n\n'
    output = ''.join([p async for p in project_sse_stream(source())])
    for frame in output.split('\n\n'):
        if frame.startswith('event: delta\n'):
            assert json.loads(frame.split('data: ', 1)[1])['delta'] == 'hello'

@pytest.mark.parametrize('prefix', ['> ', '- ', '    '])
def test_nested_markdown_html_is_conservatively_withheld(prefix):
    from core.services.legacy_html_egress import redact_text
    text = prefix + '~~~jarvis-ui\n' + prefix + '{"type":"html","html":"PRIVATE_SENTINEL"}\n' + prefix + '~~~'
    assert 'PRIVATE_SENTINEL' not in redact_text(text)

@pytest.mark.asyncio
async def test_json_event_type_cannot_bypass_text_filter(monkeypatch):
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: False)
    async def source():
        for chunk in ('```jar', 'vis-ui\n{"type":"html","html":"PRIVATE_SENTINEL"}\n```'):
            yield 'event: unrelated\ndata: ' + json.dumps({'type':'content_block_delta','index':0,'delta':{'type':'text_delta','text':chunk}}) + '\n\n'
        yield 'event: content_block_stop\ndata: {"type":"content_block_stop","index":0}\n\n'
    output = ''.join([p async for p in project_sse_stream(source())])
    assert 'PRIVATE_SENTINEL' not in output
