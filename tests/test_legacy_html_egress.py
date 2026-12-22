"""HTML-fladen passerer historik og SSE igen (åbnet 22/12-2026)."""
import json

import pytest
from fastapi import FastAPI, Request, Response
from fastapi.testclient import TestClient
from core.services import tool_client_projection
from apps.api.jarvis_api.routes.chat_history_response import render_session_history
from core.services.projected_sse_output import project_sse_stream

HTML = '```jarvis-ui\n{"type":"html","html":"<p>hello</p>"}\n```'
SAFE = '```jarvis-ui\n{"type":"callout","body":"hello"}\n```'


@pytest.mark.parametrize('on', [False, True])
def test_history_http_keeps_html_surface(monkeypatch, on):
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: on)
    if on:
        monkeypatch.setattr('core.services.chat_session_projection_scope.authorized_cache_scope', lambda _: 'scope')
    session = {'id': 's', 'messages': [{'id': 'message-' + 'a'*32, 'role': 'assistant', 'content': 'before ' + HTML + ' after ' + SAFE}]}
    app = FastAPI()

    @app.get('/history')
    def history(request: Request, response: Response):
        return render_session_history('s', request, response, access_check=lambda _: None, remote_check=lambda *_: None,
                                      get_version=lambda _: 'v-html', get_session=lambda _: session)
    r = TestClient(app).get('/history', headers={})
    assert r.status_code == 200
    assert 'html' in r.text and 'callout' in r.text


@pytest.mark.parametrize('on', [False, True])
@pytest.mark.asyncio
async def test_v2_split_html_is_reassembled(monkeypatch, on):
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: on)

    def frame(event, payload):
        return 'event: ' + event + '\ndata: ' + json.dumps(payload) + '\n\n'

    async def source():
        yield frame('content_block_start', {'type': 'content_block_start', 'index': 0, 'content_block': {'type': 'text', 'text': ''}})
        for chunk in ('before ```jar', 'vis-ui\n{"type":"ht', 'ml","html":"<p>hello</p>"}\n``` after'):
            yield frame('content_block_delta', {'type': 'content_block_delta', 'index': 0, 'delta': {'type': 'text_delta', 'text': chunk}})
        yield frame('content_block_stop', {'type': 'content_block_stop', 'index': 0})
    result = ''.join([p async for p in project_sse_stream(source())])
    assert 'before ' in result and ' after' in result
    assert 'html' in result


def test_nested_dynamic_html_types_are_still_denied():
    from core.services.legacy_html_egress import redact_text
    spec = {'type': '{ref:tool.kind}', 'html': 'evil.test'}
    text = '```jarvis-ui\n' + json.dumps(spec) + '\n```'
    assert 'evil.test' not in redact_text(text)
