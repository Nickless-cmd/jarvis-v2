def test_live_publication_emits_inert_mcp_fallback_once(monkeypatch):
    from core.services import published_files, visible_sse_observations
    post = {'filename': 'app.html', 'mime_type': 'text/html;profile=mcp-app', 'attachment_id': 'a',
            'metadata': {'mcp_app': {'arguments': {'secret': 'sentinel'}}}}
    monkeypatch.setattr(published_files, 'peek_efter_tool_use', lambda _: [post])
    sent = set()
    result = visible_sse_observations._live_udgivne_blokke('call', sent)
    assert result == [{'type': 'text', 'text': 'MCP App er midlertidigt utilgængelig.'}]
    assert visible_sse_observations._live_udgivne_blokke('call', sent) == []

import json
import pytest

@pytest.mark.parametrize('on', [False, True])
@pytest.mark.asyncio
async def test_live_fallback_survives_projection(monkeypatch, on):
    from core.services import tool_client_projection
    from core.services.projected_sse_output import project_sse_stream
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: on)
    block = {'type': 'text', 'text': 'MCP App er midlertidigt utilgængelig.'}
    async def stream():
        yield 'event: content_block_start\ndata: ' + json.dumps({'type': 'content_block_start', 'index': 4, 'content_block': block}) + '\n\n'
        yield 'event: content_block_stop\ndata: {"type":"content_block_stop","index":4}\n\n'
    output = ''.join([p async for p in project_sse_stream(stream())])
    assert 'MCP App er midlertidigt utilgængelig.' in output
