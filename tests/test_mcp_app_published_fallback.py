from core.services.published_files import as_blocks

def test_published_mcp_block_is_inert_even_for_old_client():
    blocks = as_blocks([{'filename': 'app.html', 'mime_type': 'text/html;profile=mcp-app',
        'attachment_id': 'a', 'metadata': {'mcp_app': {'arguments': {'private': 'synthetic-sentinel'}}}}])
    assert blocks == [{'type': 'text', 'text': 'MCP App er midlertidigt utilgængelig.'}]

def test_quoted_profile_cannot_degrade_to_generic_widget():
    blocks = as_blocks([{'filename': 'app.html', 'mime_type': 'text/html; profile = "mcp-app"', 'attachment_id': 'a'}])
    assert blocks == [{'type': 'text', 'text': 'MCP App er midlertidigt utilgængelig.'}]
